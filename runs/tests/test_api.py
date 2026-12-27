import json
import os
import time
import unittest
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from core.models import Contest, Evidence, Snapshot, Workspace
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
        self.assertEqual(details["state"], "finished", details)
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
