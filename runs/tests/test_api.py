import json
import os
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from core.http import Error
from core.models import Contest, Evidence, Reward, Snapshot, Workspace
from core.policy import current_attempt
from curriculum import PROBLEMS
from runner.lesson import lessons, target
from runs import dispatcher, services
from runs.models import Regression, Run, Template, WorkerPulse


def send(client, path, **data):
    return client.post("/api/runs/" + path, json.dumps(data), content_type="application/json")


def snapshot(user, source=None, ref="library", experiment=None, workspace=None):
    ws = workspace or Workspace.objects.create(user=user, problem_id=ref)
    ws.head += 1
    ws.save(update_fields=["head"])
    return Snapshot.objects.create(
        user=user,
        workspace=ws,
        version=ws.head,
        attempt=current_attempt(user, ws.problem_id),
        files=experiment["files"]
        if experiment
        else {"main.cpp": source or PROBLEMS["library"]["code"]},
        targets=experiment["targets"] if experiment else [target("main", "main.cpp")],
        cases=experiment["cases"] if experiment else PROBLEMS["library"]["samples"],
    )


def users(client):
    alice = User.objects.create_user("alice")
    client.force_login(alice)
    other = Client()
    bob = User.objects.create_user("bob", is_staff=True)
    other.force_login(bob)
    return alice, bob, other


class RunAPI(TestCase):
    def setUp(self):
        self.alice, self.bob, self.other = users(self.client)
        self.snap = snapshot(self.alice)
        self.alt = snapshot(self.bob)
        worker = patch("runs.transport.configured", return_value=True)
        worker.start()
        self.addCleanup(worker.stop)
        WorkerPulse.objects.create(
            name=services.WORKER, environments={"cpp17": {"image": "v1", "version": "15"}}
        )

    def start(self, **data):
        return send(self.client, "start", snapshot=self.snap.pk, **data)

    def test_no_runtime_fails_closed(self):
        WorkerPulse.objects.all().delete()
        self.assertFalse(self.client.get("/api/runs/status").json()["available"])
        self.assertEqual(services.languages(), ["cpp17"])
        self.assertEqual(self.start().status_code, 503)
        self.assertFalse(Run.objects.exists())
        self.assertEqual(send(self.client, "bundle", snapshot=self.snap.pk).status_code, 200)
        self.assertEqual(self.client.get("/api/runs/lesson").status_code, 200)

    def test_auth_ownership_and_staff(self):
        self.assertEqual(Client().get("/api/runs/status").status_code, 401)
        self.assertEqual(
            send(self.client, "admin", action="install", language="cpp20").status_code, 403
        )
        self.assertEqual(self.client.get("/api/runs/admin").status_code, 403)
        first = self.start().json()
        self.assertEqual(first["state"], "queued")
        self.assertEqual(send(self.other, "start", snapshot=self.snap.pk).status_code, 404)
        for path in [first["id"] + "/cancel", first["id"] + "/save"]:
            self.assertEqual(send(self.other, path).status_code, 404)
        self.assertEqual(self.other.get("/api/runs/" + first["id"]).status_code, 404)
        self.assertEqual(self.other.get("/api/runs/list").json()["runs"], [])
        self.assertEqual(
            self.client.get("/api/runs/list?snapshot=" + str(self.snap.pk)).json()["runs"][0]["id"],
            first["id"],
        )
        self.assertEqual(send(self.other, "bundle", snapshot=self.snap.pk).status_code, 404)
        self.assertEqual(send(self.client, first["id"] + "/cancel").json()["state"], "cancelled")
        self.assertIsNone(dispatcher.claim())

    def test_idempotence_queue_reservation_and_unknown_fields(self):
        for params in [
            {"user": self.bob.pk},
            {"command": "no"},
            {"build": "flag"},
            {"mode": "course", "cases": []},
            {"mode": "course", "compare": {"mode": "strict"}},
            {"mode": "template"},
            {"mode": "compare", "otherSnapshot": -1},
        ]:
            self.assertEqual(self.start(**params).status_code, 400)
        token = str(uuid.uuid4())
        first = self.start(token=token).json()
        self.assertEqual(self.start(token=token).json()["id"], first["id"])
        self.assertEqual(Run.objects.count(), 1)
        for _ in range(2):
            self.assertEqual(self.start().status_code, 200)
        self.assertEqual(self.start().status_code, 429)
        self.assertIsNotNone(dispatcher.claim())
        self.assertIsNone(dispatcher.claim())
        self.assertEqual(send(self.other, "start", snapshot=self.alt.pk).status_code, 200)
        second = Run.objects.get(pk=dispatcher.claim())
        self.assertEqual(second.user, self.bob)
        dispatcher.finish(second.pk, "finished", {"verdict": "PASS", "cases": [{"verdict": "PASS"}]})
        self.assertFalse(Evidence.objects.exists())

    def test_cross_user_version_and_disabled_language(self):
        self.assertEqual(self.start(mode="compare", otherSnapshot=self.alt.pk).status_code, 404)
        self.snap.targets[0]["language"] = "cpp20"
        self.snap.save()
        self.assertEqual(self.start().status_code, 503)
        self.snap.targets[0]["entry"] = "../other.cpp"
        self.snap.save()
        self.assertEqual(self.start().status_code, 400)

    def test_contest_and_independent_guard_again_on_delivery(self):
        row = self.start(mode="course").json()
        dispatcher.claim()
        contest = Contest.objects.create(
            user=self.alice,
            mode="formal",
            name="solo",
            problems=["library"],
            rules={},
            ends_at=timezone.now() + timedelta(hours=1),
        )
        self.assertEqual(self.client.get("/api/runs/" + row["id"]).status_code, 404)
        self.assertEqual(self.client.get("/api/runs/lesson").status_code, 403)
        self.assertEqual(self.start().status_code, 403)
        self.assertEqual(self.client.get("/api/runs/templates").status_code, 403)
        dispatcher.finish(row["id"], "finished", {"verdict": "PASS", "cases": []})
        self.assertEqual(Run.objects.get(pk=row["id"]).state, "cancelled")
        self.assertFalse(Evidence.objects.exists())
        contest.delete()
        attempt = self.snap.attempt
        attempt.mode = "independent"
        attempt.save()
        self.assertEqual(self.start(mode="stress").status_code, 403)
        row = self.start(mode="course").json()
        details = self.client.get("/api/runs/" + row["id"]).json()
        self.assertEqual(details["config"]["cases"], [])

    def test_course_evidence_only_for_complete_server_tests(self):
        response = self.start(mode="course")
        self.assertEqual(response.status_code, 200, response.content)
        run = Run.objects.get(pk=dispatcher.claim())
        self.assertEqual(
            len(run.config["cases"]),
            len(PROBLEMS["library"]["samples"]) + len(PROBLEMS["library"]["tests"]),
        )
        dispatcher.finish(run.pk, "finished", {"verdict": "PASS", "cases": [{"verdict": "PASS"}]})
        self.assertFalse(Evidence.objects.exists())
        self.start(mode="course")
        run = Run.objects.get(pk=dispatcher.claim())
        rows = [{"verdict": "PASS"} for _ in run.config["cases"]]
        rows[-1]["verdict"] = "WA"
        dispatcher.finish(run.pk, "finished", {"verdict": "WA", "cases": rows})
        self.snap.attempt.refresh_from_db()
        self.assertEqual(self.snap.attempt.failed_groups, [run.config["cases"][-1]["name"]])
        self.assertIsNone(self.snap.attempt.verified_at)

    def test_snapshot_integrity(self):
        self.start()
        run = Run.objects.get()
        self.assertEqual(services.restore_plan(run)["programs"]["main"]["files"], self.snap.files)
        Snapshot.objects.filter(pk=self.snap.pk).update(files={"main.cpp": "tampered"})
        with self.assertRaises(ValueError):
            services.restore_plan(Run.objects.get())

    def test_template_dependency_staleness_and_import(self):
        self.snap.files["helper.hpp"] = "#define A 1"
        self.snap.targets[0]["sources"].append("helper.hpp")
        self.snap.save()
        saved = send(self.client, "templates", snapshot=self.snap.pk, name="front").json()
        path = "templates/" + saved["id"] + "/verify"
        self.assertEqual(send(self.other, path, snapshot=self.alt.pk).status_code, 404)
        self.assertEqual(send(self.client, path, snapshot=self.snap.pk).status_code, 200)
        dispatcher.finish(
            dispatcher.claim(),
            "finished",
            {"verdict": "PASS", "compiled": [{"version": "15", "image": "v1"}]},
        )

        def listing():
            return self.client.get("/api/runs/templates").json()["templates"][0]

        self.assertEqual(listing()["status"], "PASS")
        newer = snapshot(self.alice, workspace=self.snap.workspace)
        newer.files["helper.hpp"] = "#define A 2"
        newer.targets = self.snap.targets
        newer.save()
        self.assertEqual(listing()["status"], "stale")
        items = services.export_data(self.alice)
        self.assertEqual(services.import_data(self.bob, items)["inserted"], 1)
        self.assertFalse(Template.objects.filter(user=self.bob).exists())
        services.import_data(self.bob, items, preview=False)
        self.assertEqual(services.import_data(self.bob, items, preview=False)["conflicts"], 1)
        self.assertIsNone(Template.objects.get(user=self.bob).latest)
        self.assertFalse(Evidence.objects.exists())

    def test_regression_import_untrusted(self):
        sample = {
            "kind": "regression",
            "problem": "library",
            "name": "boundary",
            "input": "1\n",
            "expected": "",
        }
        data = [sample, {**sample, "verified": True}]
        self.assertEqual(services.import_data(self.alice, data, preview=False)["conflicts"], 1)
        row = Regression.objects.get()
        self.assertIsNone(row.source_id)
        self.assertIsNone(row.repaired_id)
        self.assertEqual(self.other.get("/api/runs/regressions").json()["regressions"], [])
        self.assertFalse(Evidence.objects.exists())

    def test_labs_are_opt_in_and_records_are_per_user(self):
        listing = self.client.get("/api/runs/lesson").json()["labs"]
        self.assertNotIn("files", listing["multi"])
        self.assertFalse(self.alice.attempt_set.filter(problem_id="cooling").exists())
        for _ in range(2):
            data = send(self.client, "lesson", lab="multi")
            self.assertEqual(data.status_code, 200, data.content)
            self.assertIn("brute.cpp", data.json()["files"])
        attempt = self.alice.attempt_set.get(problem_id="cooling")
        self.assertEqual(attempt.help_level, 5)
        self.assertEqual(len(attempt.help_log), 1)
        self.assertFalse(self.bob.attempt_set.filter(problem_id="cooling").exists())

    def test_storage_limit_and_request_token_are_atomic(self):
        token = str(uuid.uuid4())
        row = self.start(token=token).json()
        self.assertEqual(self.start(token=token, cases=[{"input": "changed"}]).status_code, 400)
        Run.objects.filter(pk=row["id"]).update(storage_bytes=services.DAILY_BYTES, state="finished")
        self.assertEqual(self.start().status_code, 429)
        self.assertEqual(send(self.other, "start", snapshot=self.alt.pk).status_code, 200)

    def test_replay_cannot_replace_original_checker_or_rules(self):
        recipe = lessons()["multi"]
        recipe["files"]["check.cpp"] = "int main(){}"
        recipe["targets"].append(target("checker", "check.cpp"))
        before = snapshot(self.alice, ref="local-counterexample", experiment=recipe)
        trial = services.enqueue(
            self.alice, {"snapshot": before.pk, "mode": "stress", "compare": {"mode": "checker"}}
        )
        # Fixed protocol fixture used only to exercise immutable plan reconstruction.
        trial.state = "finished"
        trial.result = {
            "counterexample": {
                "validated": True,
                "input": "2 1\n0 -1\n2 2\n",
                "slow": {"stdout": "0\n", "verdict": "OK"},
                "verdict": "WA",
            }
        }
        trial.save(update_fields=["state", "result"])
        after = snapshot(self.alice, workspace=before.workspace, source="int main(){return 1;}")
        payload = {"snapshot": after.pk, "mode": "replay", "source": str(trial.pk)}
        replay = services.enqueue(self.alice, payload)
        rebuilt = services.restore_plan(replay)
        self.assertEqual(rebuilt["compare"], {"mode": "checker"})
        self.assertEqual(rebuilt["programs"]["checker"]["files"], {"check.cpp": "int main(){}"})
        self.assertEqual(
            send(self.client, "start", **payload, compare={"mode": "tokens"}).status_code, 400
        )
        self.assertEqual(
            send(self.other, "start", **{**payload, "snapshot": self.alt.pk}).status_code, 404
        )

    def test_private_roles_cannot_include_other_entry_points(self):
        self.snap.files["solution.py"] = "print(1)"
        self.snap.files["checker.py"] = "print(2)"
        self.snap.targets = [
            {
                "id": "main",
                "role": "main",
                "language": "python3",
                "entry": "solution.py",
                "sources": ["solution.py", "checker.py"],
            },
            {
                "id": "verify",
                "role": "checker",
                "language": "python3",
                "entry": "checker.py",
                "sources": ["checker.py"],
            },
        ]
        self.snap.save()
        self.assertEqual(self.start().status_code, 400)

    def test_pause_endpoint_does_not_forward_arbitrary_commands(self):
        with patch("runs.transport.call") as transport:
            for payload in (
                {"command": "stop"},
                {"action": "shell", "ticket": 1},
                {"action": "step", "ticket": 0},
            ):
                self.assertEqual(
                    send(self.client, str(uuid.uuid4()) + "/debug", **payload).status_code, 400
                )
            transport.assert_not_called()

    def test_bounded_material_lists_and_private_details(self):
        for i in range(18):
            Regression.objects.create(
                user=self.alice,
                problem_id="library",
                digest=str(i),
                name=f"case-{i}",
                input=f"private-{i}",
                expected="42",
            )
        page1 = self.client.get("/api/runs/regressions?problem=library").json()
        self.assertEqual((len(page1["regressions"]), page1["count"]), (16, 18))
        self.assertNotIn("private-", str(page1))
        page2 = self.client.get("/api/runs/regressions?problem=library&page=2").json()
        self.assertEqual(len(page2["regressions"]), 2)
        ids = [r["id"] for r in page2["regressions"]]
        self.assertEqual(
            send(self.other, "regressions/cases", problem="library", ids=ids).status_code, 404
        )
        self.assertEqual(
            send(self.client, "regressions/cases", problem="other", ids=ids).status_code, 404
        )
        result = send(self.client, "regressions/cases", problem="library", ids=ids).json()
        self.assertTrue(result["cases"][0]["input"].startswith("private-"))
        with patch("runs.views.MAX_BATCH", 5):
            self.assertEqual(
                send(self.client, "regressions/cases", problem="library", ids=ids).status_code, 400
            )
        template = send(self.client, "templates", snapshot=self.snap.pk, name="test").json()
        preview = self.client.get("/api/runs/templates").json()["templates"][0]
        self.assertNotIn("files", preview["example"])
        self.assertNotIn("cases", preview)
        url = "/api/runs/templates/" + template["id"]
        self.assertEqual(self.other.get(url).status_code, 404)
        self.assertEqual(self.client.get(url).json()["example"]["files"], self.snap.files)

    def test_preparation_forces_sample_and_regression_replay(self):
        original = PROBLEMS["library"]["samples"]
        Regression.objects.create(
            user=self.alice,
            problem_id="library",
            digest="a" * 64,
            name="大整数",
            input="1 1\n-5\n1 1\n",
            expected="-5\n",
        )
        Regression.objects.create(
            user=self.bob,
            problem_id="library",
            digest="b" * 64,
            name="其他账号",
            input="unrelated",
            expected="",
        )
        response = self.start(mode="prepare", cases=[])
        self.assertEqual(response.status_code, 200, response.content)
        run = Run.objects.get(pk=response.json()["id"])
        self.assertEqual(len(run.config["cases"]), len(original) + 1)
        self.assertEqual(
            {c["input"] for c in run.config["cases"]},
            {c["input"] for c in original} | {"1 1\n-5\n1 1\n"},
        )
        self.assertNotIn("unrelated", str(run.config))

    def test_cooling_has_independent_oracle(self):
        services.check_reference("lab:multi:one", "2 1\n0 -1\n2 2\n", "0\n")
        for data, answer in [
            ("2 1\n0 -1\n2 2\n", "1\n"),
            ("1 1\n999\n1 1\n", "0\n"),
            ("2 1\n0 -1\n2 3\n", "0\n"),
        ]:
            with self.assertRaises(ValueError):
                services.check_reference("cooling", data, answer)

    def test_disabled_after_queue_cancels_without_running(self):
        submitted = self.start().json()
        pk = dispatcher.claim()
        self.alice.is_active = False
        self.alice.save(update_fields=["is_active"])
        dispatcher.finish(pk, "finished", {"verdict": "PASS", "cases": [{"verdict": "PASS"}]})
        record = Run.objects.get(pk=submitted["id"])
        self.assertEqual(record.state, "cancelled")
        self.assertNotIn("cases", record.result)
        self.assertFalse(Evidence.objects.exists())


class ConcurrentRunAPI(TransactionTestCase):
    @patch("runs.transport.configured", return_value=True)
    def test_idempotence_and_queue_limits_under_race(self, _configured):
        user = User.objects.create_user("parallel")
        snap = snapshot(user)
        WorkerPulse.objects.create(
            name=services.WORKER, environments={"cpp17": {"image": "v1", "version": "15"}}
        )
        token = str(uuid.uuid4())
        barrier = threading.Barrier(5)

        def enqueue(ident):
            try:
                barrier.wait(timeout=10)
                return services.enqueue(user, {"snapshot": snap.pk, "token": ident}).pk
            except Error as exc:
                self.assertEqual(exc.status, 429)
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(len(set(pool.map(enqueue, [token] * 5))), 1)
            self.assertEqual(Run.objects.count(), 1)
            results = list(pool.map(enqueue, [str(uuid.uuid4()) for _ in range(5)]))
            self.assertEqual(sum(item is not None for item in results), 2)
        self.assertEqual(Run.objects.count(), 3)


@unittest.skipUnless(os.getenv("CB_RUNNER_INTEGRATION") == "1", "requires authenticated local services")
class LivePrivateTransport(TransactionTestCase):
    def setUp(self):
        self.alice, self.bob, self.other = users(self.client)
        services.refresh()
        self.assertTrue(services.health()["available"], services.health())

    def execute(self, snap, **opts):
        services.refresh()
        response = send(self.client, "start", snapshot=snap.pk, **opts)
        self.assertEqual(response.status_code, 200, response.content)
        run = response.json()
        call_command("runworker", once=True)
        details = self.client.get("/api/runs/" + run["id"]).json()
        self.assertEqual(details["state"], "finished", details.get("message", ""))
        return details

    def test_01_course_and_oversized_integer(self):
        source = PROBLEMS["library"]["code"]
        wide = snapshot(self.alice, source=source)
        combined = self.execute(wide)
        self.assertEqual(combined["result"]["passed"], 2)
        self.assertFalse(Evidence.objects.exists())
        report = self.execute(wide, mode="course")
        self.assertEqual(report["verdict"], "PASS", report)
        self.assertTrue(Evidence.objects.filter(user=self.alice, key="run:" + report["id"]).exists())
        self.assertEqual(self.other.get("/api/runs/" + report["id"]).status_code, 404)

    def test_07_full_scale_transport(self):
        from runner.tests.scale import SOLUTION, sample

        source = snapshot(self.alice, source=SOLUTION)
        report = self.execute(source, mode="performance", cases=[sample()], timeMs=5000)
        self.assertEqual(report["verdict"], "PASS", report["message"])
        case = report["result"]["cases"][0]
        self.assertFalse(case["truncated"])
        self.assertEqual(len(case["stdout"]), 3_400_000)
        self.assertEqual(case["stdout"].count("\n"), 200000)
        self.assertFalse(Evidence.objects.exists())

    def test_02_prepare_and_file_scope(self):
        main = '#include "common.hpp"\n#include<iostream>\nint main(){std::cout << constant;}'
        source = snapshot(self.alice, source=main, ref="draft:test")
        source.files.update({"common.hpp": "const int constant=42;\n", "brute.cpp": "private helper"})
        source.targets[0]["sources"].append("common.hpp")
        source.cases = [{"input": "", "expected": "42"}]
        source.save()
        preview = send(self.client, "bundle", snapshot=source.pk).json()["code"]
        self.assertNotIn("private helper", preview)
        self.assertIn("constant=42", preview)
        self.assertEqual(self.execute(source, mode="prepare")["verdict"], "PASS")

    @unittest.skipUnless(os.getenv("CB_TEST_INSTALL") == "1", "dedicated test node only")
    def test_03_installer_and_mixed_languages(self):
        def install(action, lang):
            response = send(self.other, "admin", action=action, language=lang)
            self.assertEqual(response.status_code, 200, response.content)
            for _ in range(150):
                state = self.other.get("/api/runs/admin").json()
                progress = state["progress"]
                self.assertNotIn("error", progress, state)
                if progress.get("percent") == 100:
                    return state["active"].get(lang)
                time.sleep(0.5)
            self.fail("installation timeout")

        before = self.other.get("/api/runs/admin").json()["active"]
        try:
            for lang in ("cpp20", "python3"):
                self.assertTrue(install("install", lang)["enabled"])
            multi = lessons()["multi"]
            multi["targets"][0]["language"] = "cpp20"
            multi["targets"][2] = {
                "role": "generator",
                "id": "generator",
                "language": "python3",
                "entry": "gen.py",
                "sources": ["gen.py"],
            }
            multi["files"]["gen.py"] = 'print("2 1\\n0 -1\\n2 2")'
            snap = snapshot(self.alice, ref="draft:mixed", experiment=multi)
            result = self.execute(snap, mode="stress")
            self.assertEqual(result["verdict"], "WA", result)
            self.assertEqual(result["result"]["counterexample"]["fast"]["stdout"], "1\n")
            self.assertFalse(install("disable", "cpp20")["enabled"])
            services.refresh()
            self.assertEqual(
                send(self.client, "start", snapshot=snap.pk, mode="stress").status_code, 503
            )
        finally:
            for lang in ("cpp20", "python3"):
                current = self.other.get("/api/runs/admin").json()["active"].get(lang)
                if current and lang not in before:
                    self.assertIsNone(install("uninstall", lang))
                elif current and current["enabled"] != before.get(lang, {}).get("enabled", False):
                    install("disable" if current["enabled"] else "enable", lang)

    def test_04_differential_evidence_round_trip(self):
        lab = lessons()["multi"]
        original = snapshot(self.alice, ref="lab:multi:integration", experiment=lab)
        failed = self.execute(original, mode="stress", seed=1, rounds=2)
        self.assertEqual(failed["verdict"], "WA", failed)
        self.assertEqual(send(self.client, failed["id"] + "/save", confirmed=False).status_code, 400)
        saved = send(self.client, failed["id"] + "/save", confirmed=True, name="核对子区间").json()
        self.assertEqual(saved["source"], failed["id"])
        copied = json.loads(json.dumps(lab))
        copied["files"]["main.cpp"] = copied["files"]["main.cpp"].replace("s[l - 1]", "s[l]")
        current = snapshot(self.alice, workspace=original.workspace, experiment=copied)
        for _ in range(2):
            replay = self.execute(current, mode="replay", source=failed["id"])
            self.assertEqual(replay["verdict"], "PASS", replay)
            self.assertEqual(replay["result"]["cases"][0]["other"]["verdict"], "WA")
        self.assertEqual(Evidence.objects.filter(user=self.alice, kind="regression").count(), 1)
        self.assertEqual(Reward.objects.filter(user=self.alice, rule="regression").count(), 1)
        items = services.export_data(self.alice)
        self.assertEqual(items[0]["archive"]["seed"], 1)
        self.assertNotEqual(
            items[0]["archive"]["fast"]["stdout"], items[0]["archive"]["slow"]["stdout"]
        )
        self.assertIn("diff", items[0]["archive"])
        self.assertNotIn("sha256:", json.dumps(items))
        self.assertNotIn("token", items[0]["archive"])
        self.assertEqual(services.import_data(self.bob, items, preview=False)["inserted"], 1)
        self.assertFalse(Reward.objects.filter(user=self.bob).exists())
        self.assertFalse(Run.objects.filter(user=self.bob).exists())
        self.assertEqual(services.export_data(self.bob), items)
        archive_id = Regression.objects.get(user=self.bob).pk
        self.assertEqual(
            self.client.get(f"/api/runs/regressions/{archive_id}/archive").status_code, 404
        )
        imported = self.other.get(f"/api/runs/regressions/{archive_id}/archive").json()
        self.assertFalse(imported["local"])

    def test_05_authenticated_cooperative_debugger(self):
        source = """#include <iostream>
int main(){
    int n;
    std::cin >> n;
    std::cerr << n << '\\n';
    CB_BREAK();
    std::cout << n*n;
    CB_BREAK();
}"""
        snap = snapshot(self.alice, source=source, ref="scratch")
        run = send(
            self.client,
            "start",
            snapshot=snap.pk,
            mode="debugger",
            build="debug",
            cases=[{"input": "4\n"}],
            breakpoints=[{"file": "main.cpp", "line": 6}],
        )
        self.assertEqual(run.status_code, 200, run.content)
        run_id = run.json()["id"]
        pk = dispatcher.claim()
        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(dispatcher.dispatch, pk)
            deadline = time.monotonic() + 24
            completed = set()
            try:
                while time.monotonic() < deadline and not task.done():
                    state = self.client.get(f"/api/runs/{run_id}?progress=1").json()
                    frame = state["result"].get("pause")
                    if frame and frame["ticket"] not in completed:
                        command = {
                            "action": "step" if not completed else "finish",
                            "ticket": frame["ticket"],
                        }
                        self.assertEqual(
                            send(self.other, run_id + "/debug", **command).status_code, 404
                        )
                        self.assertEqual(
                            send(self.client, run_id + "/debug", **command).status_code, 200
                        )
                        # The same command cannot advance the next pause on another tab.
                        self.assertIn(
                            send(self.client, run_id + "/debug", **command).status_code, (400, 404)
                        )
                        completed.add(frame["ticket"])
                    time.sleep(0.12)
            finally:
                if not task.done():
                    send(self.client, run_id + "/cancel")
            task.result(timeout=14)
        item = Run.objects.get(pk=pk)
        self.assertEqual(item.verdict, "OBSERVED", item.message)
        self.assertEqual(item.result["cases"][0]["stdout"], "16")
        self.assertEqual(completed, {1, 2})
        self.assertFalse(Evidence.objects.filter(user=self.alice).exists())

    def test_06_stop_in_flight(self):
        src = snapshot(self.alice, source='int main(){for(;;){asm volatile("");}}')
        submission = send(self.client, "start", snapshot=src.pk, timeMs=5000)
        self.assertEqual(submission.status_code, 200, submission.content)
        pk = dispatcher.claim()
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(dispatcher.dispatch, pk)
            for _ in range(100):
                if Run.objects.filter(pk=pk, state="running").exists():
                    break
                time.sleep(0.12)
            self.assertEqual(send(self.client, str(pk) + "/cancel").status_code, 200)
            result.result(timeout=15)
        item = Run.objects.get(pk=pk)
        self.assertEqual((item.state, item.verdict), ("cancelled", "CANCELLED"))
        self.assertFalse(Evidence.objects.exists())
