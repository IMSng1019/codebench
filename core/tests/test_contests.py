from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from core.contests import score
from core.http import Error
from core.models import Contest, Snapshot
from core.policy import guard_run

from .test_auth import send
from .test_workspaces import opened


class Training(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.client.force_login(self.owner)
        self.other = Client()
        self.other.force_login(User.objects.create_user("staff", is_staff=True))

    def start(self, **opts):
        return send(
            self.client,
            "contests/start",
            name="90 分钟模拟",
            problems=["library", "cooling", "P8218"],
            **opts,
        )

    def test_retract_and_restore_wrong_manual_ruling_without_deleting_evidence(self):
        row = self.start(mode="mock", rules={"selfTest": False, "debug": True}).json()
        self.assertFalse(row["rules"]["debug"])
        path = f"contests/{row['id']}"
        send(self.client, path, action="verdict", detail="WA")
        incorrect = send(self.client, path, action="verdict", detail="WA").json()
        event = incorrect["events"][-1]["id"]
        data = send(self.client, path, action="verdict", detail="AC").json()
        self.assertEqual(data["score"]["penalty"], 40)
        self.assertEqual(
            send(self.client, path, action="voidVerdict", event=event, before=[0, "TLE"]).status_code,
            409,
        )
        self.assertEqual(
            send(self.client, path, action="voidVerdict", event=event, ref="cooling").status_code, 404
        )
        amended = send(self.client, path, action="voidVerdict", event=event, before=[0, "WA"]).json()
        self.assertEqual(amended["score"]["penalty"], 20)
        self.assertEqual(next(e for e in amended["events"] if e["id"] == event)["kind"], "voided")
        self.assertEqual(
            send(self.client, path, action="voidVerdict", event=event).json()["events"],
            amended["events"],
        )
        send(self.client, path, action="end")
        restored = send(self.client, path, action="restoreVerdict", event=event).json()
        self.assertEqual(restored["score"]["penalty"], 40)
        self.assertIn("恢复", restored["events"][-1]["detail"])

    def test_late_board_recovery_is_separate_from_the_frozen_record(self):
        from unittest.mock import patch

        race = self.start(minutes=2).json()
        path = f"contests/{race['id']}"
        saved = send(
            self.client, path, action="board", ref="library", fields={"reader": "甲", "queue": "先做 A"}
        ).json()
        record = Contest.objects.get(pk=race["id"])
        with patch("core.contests.timezone.now", return_value=record.ends_at + timedelta(seconds=3)):
            data = {
                "action": "board",
                "ref": "library",
                "fields": {"reader": "乙", "checklist": [True]},
                "keepLateNote": True,
            }
            self.assertEqual(send(self.client, path, **data).status_code, 409)
            recovered = send(self.client, path, **data, base=saved["boardVersions"]["library"]).json()
            self.assertTrue(recovered["lateSaved"])
            self.assertEqual(recovered["elapsedSeconds"], 120)
            self.assertEqual(recovered["board"]["library"]["reader"], "甲")
            self.assertEqual(recovered["board"]["library"]["late:reader"], "乙")
            self.assertNotIn("checklist", recovered["board"]["library"])
            self.assertEqual(recovered["board"]["library"]["late:checklist"], [True])
            self.assertEqual(recovered["events"], saved["events"])
            self.assertEqual(recovered["score"], saved["score"])

    def test_manual_penalty_and_self_tests(self):
        results = [
            ("A", "AC", 12),
            ("B", "CE", 25),
            ("B", "WA", 39),
            ("B", "AC", 60),
            ("B", "WA", 61),
            ("C", "WA", 45),
            ("C", "WA", 48),
        ]
        events = [{"ref": k, "kind": "verdict", "detail": v, "minute": t} for k, v, t in results]
        events.append({"ref": "B", "kind": "test", "detail": "WA", "minute": 44})
        total = score(["A", "B", "C"], events)
        self.assertEqual((total["solved"], total["penalty"]), (2, 92))
        self.assertEqual(score(["A", "B", "C"], events, counted=["WA", "CE"])["penalty"], 112)

    def test_contest_visibility_and_closing(self):
        original = opened(self.client)
        data = self.start(mode="formal", rules={"ai": True, "selfTest": False}).json()
        self.assertFalse(data["rules"]["ai"])
        cid = data["id"]
        self.assertEqual(self.other.get(f"/api/contests/{cid}").status_code, 404)
        self.assertEqual(self.other.get("/api/dashboard").status_code, 200)
        self.assertEqual(self.start().status_code, 409)
        for path in [
            "/api/notebook",
            "/api/dashboard",
            "/api/catalog",
            f"/api/snapshots/{original['id']}",
            "/api/tutor/memory",
            "/api/runs/lesson",
        ]:
            self.assertEqual(self.client.get(path).status_code, 403, path)
        self.assertEqual(send(self.client, "tutor/preview", mode="full").status_code, 403)
        self.assertNotEqual(opened(self.client)["workspace"], original["workspace"])
        snap = Snapshot.objects.get(pk=opened(self.client)["id"])
        with self.assertRaises(Error):
            guard_run(self.owner, snap, "cases", "release")
        self.assertEqual(send(self.client, "workspaces/open", ref="P8218").json()["problem"]["url"], "")
        self.assertEqual(send(self.client, "workspaces/open", ref="first-ge").status_code, 403)
        for args in [
            {"action": "focus", "ref": "cooling"},
            {"action": "verdict", "detail": "WA"},
            {"action": "board", "fields": {"reader": "一号", "queue": "B→C"}},
            {"action": "end"},
        ]:
            result = send(self.client, f"contests/{cid}", **args)
            self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(opened(self.client)["workspace"], original["workspace"])
        self.assertEqual(result.json()["score"]["solved"], 0)
        self.assertEqual(result.json()["board"]["cooling"]["reader"], "一号")
        self.assertEqual(send(self.client, f"contests/{cid}", action="plan").status_code, 200)
        redo = send(self.client, "contests/start", retry=cid).json()
        self.assertNotEqual(redo["id"], cid)
        self.assertEqual(redo["board"], {})

    def test_closed_preset_and_timer(self):
        data = self.start(
            mode="closed", rules={"templates": True, "debug": True, "import": True}
        ).json()
        self.assertFalse(data["rules"]["templates"])
        self.assertFalse(data["rules"]["import"])
        self.assertFalse(data["rules"]["debug"])
        self.assertEqual(send(self.client, "workspaces/zip", archive="noop").status_code, 403)
        Contest.objects.update(ends_at=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(self.client.get("/api/activity").json()["contest"])
        self.assertEqual(self.start().status_code, 200)

    def test_switch_and_notes_cas(self):
        self.assertEqual(
            self.client.get("/api/dashboard", HTTP_X_CODEBENCH_ACTOR="1234").status_code, 401
        )
        snap = opened(self.client)
        result = send(
            self.client,
            "notebook",
            title="复习",
            category="note",
            body="我的思路",
            ref="library",
            snapshot=snap["id"],
        ).json()
        self.assertEqual(send(self.other, "notebook", **result).status_code, 404)
        self.assertEqual(self.other.get("/api/notebook").json()["items"], [])
        result["body"] = "更正"
        self.assertEqual(send(self.client, "notebook", **result).json()["version"], 2)
        self.assertEqual(send(self.client, "notebook", **result).status_code, 409)

    def test_manual_ruling_rules_and_order(self):
        events = [
            {"kind": "verdict", "ref": "B", "minute": 60, "detail": "AC"},
            {"kind": "verdict", "ref": "B", "minute": 39, "detail": "WA"},
            {"kind": "verdict", "ref": "B", "minute": 25, "detail": "CE"},
            {"kind": "verdict", "ref": "A", "minute": 12, "detail": "AC"},
            {"kind": "verdict", "ref": "C", "minute": 3, "detail": "TLE"},
            {"kind": "test", "ref": "B", "minute": 58, "detail": "WA"},
        ]
        data = score(["A", "B", "C"], events)
        self.assertEqual((data["solved"], data["penalty"], data["last"]), (2, 92, 60))
        self.assertEqual(data["rows"][2]["penalty"], 0)
        self.assertEqual(score(["A", "B", "C"], events, 5, ["CE", "WA"])["penalty"], 82)
        self.assertEqual(score(["A", "B", "C"], events, 20, [])["penalty"], 72)
        events.append({"kind": "verdict", "ref": "B", "minute": 42, "detail": "WA"})
        self.assertEqual(score(["A", "B", "C"], events)["penalty"], 112)

    def test_board_versions_and_distinct_problems(self):
        data = self.start().json()
        path = f"contests/{data['id']}"
        initial = data["boardVersions"]["library"]
        fields = {
            "reader": "甲",
            "hypothesis": "先试单日",
            "readChecks": [True, False],
            "checklist": [True, True],
            "estimate": "12",
        }
        updated = send(
            self.client, path, ref="library", action="board", fields=fields, base=initial
        ).json()
        self.assertNotEqual(updated["boardVersions"]["library"], initial)
        conflict = send(
            self.client, path, ref="library", action="board", fields={"reader": "乙"}, base=initial
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["code"], "board_conflict")
        # A successful retry of the same write is idempotent.
        repeated = send(self.client, path, ref="library", action="board", fields=fields, base=initial)
        self.assertEqual(repeated.status_code, 200)
        update = send(
            self.client,
            path,
            ref="cooling",
            action="board",
            fields={"reader": "乙"},
            base=data["boardVersions"]["cooling"],
        ).json()
        self.assertEqual(update["board"]["library"], fields)
        self.assertEqual(update["board"]["cooling"]["reader"], "乙")
        self.assertEqual(
            send(self.client, path, action="board", fields={"reviewCause": "禁止提前结算"}).status_code,
            400,
        )
        self.assertEqual(
            send(self.client, path, action="board", fields={"readChecks": [1]}).status_code, 400
        )
        self.assertEqual(
            send(self.client, path, action="board", fields={"hypothesis": "x" * 2001}).status_code, 400
        )

    def test_active_queue_and_timeline_by_server_time(self):
        from unittest.mock import patch

        start = timezone.now()
        with patch("core.contests.timezone.now", return_value=start):
            data = self.start().json()
            path = f"contests/{data['id']}"
            for ref in ["cooling", "P8218", "cooling"]:
                data = send(self.client, path, action="enqueue", ref=ref).json()
            self.assertEqual(data["waiting"], ["cooling", "P8218"])
            data = send(self.client, path, action="promote", ref="P8218").json()
            self.assertEqual(data["waiting"], ["P8218", "cooling"])
        with patch("core.contests.timezone.now", return_value=start + timedelta(seconds=105)):
            data = send(self.client, path, action="focus", ref="cooling", detail="已有思路").json()
            self.assertEqual(data["waiting"], ["P8218"])
            self.assertEqual(data["focusSeconds"]["library"], 105)
            self.assertEqual(data["focus"], "cooling")
            again = send(self.client, path, action="focus", ref="cooling").json()
            self.assertEqual(len(again["events"]), len(data["events"]))
        with patch("core.contests.timezone.now", return_value=start + timedelta(seconds=150)):
            pause = send(self.client, path, action="break").json()
            self.assertTrue(pause["paused"])
            self.assertEqual(pause["focusSeconds"]["cooling"], 45)
        with patch("core.contests.timezone.now", return_value=start + timedelta(seconds=170)):
            data = send(self.client, path, action="focus", ref="cooling").json()
            self.assertFalse(data["paused"])
            self.assertEqual(data["focusSeconds"]["cooling"], 45)
        with patch("core.contests.timezone.now", return_value=start + timedelta(seconds=190)):
            data = send(self.client, path, action="end").json()
            self.assertEqual(data["elapsedSeconds"], 190)
            self.assertEqual(data["focusSeconds"]["cooling"], 65)
            self.assertEqual(data["restSeconds"], 20)

    def test_invalid_contest_problem_types_and_closed_rules(self):
        self.assertEqual(
            send(self.client, "contests/start", name="误选", problems=["ticket-hole"]).status_code, 400
        )
        self.assertEqual(
            send(
                self.client, "contests/start", name="重复", problems=["library", "library"]
            ).status_code,
            400,
        )
        self.assertEqual(
            send(
                self.client,
                "contests/start",
                name="格式",
                problems=["library"],
                rules={"selfTest": "false"},
            ).status_code,
            400,
        )
        self.assertEqual(
            send(
                self.client,
                "contests/start",
                name="格式",
                problems=["library"],
                rules={"counted": ["AC"]},
            ).status_code,
            400,
        )
        data = self.start(mode="formal", rules={"ai": True}).json()
        self.assertFalse(data["rules"]["ai"])
        self.assertFalse(data["rules"]["selfTest"])
        self.assertFalse(data["rules"]["templates"])
        self.assertEqual(self.client.get("/api/contests").json()["history"], [])
        path = f"contests/{data['id']}"
        self.assertEqual(
            send(
                self.client, path, action="board", ref="first-ge", fields={"reader": "甲"}
            ).status_code,
            400,
        )
        self.assertEqual(send(self.client, path, action="practice", snapshot=1).status_code, 409)
        self.assertEqual(send(self.client, path, action="review", review="x").status_code, 409)
        self.assertEqual(
            send(self.client, path, action="reviewProblem", fields={"reviewCause": "x"}).status_code,
            409,
        )
        self.assertEqual(send(self.client, path, action="plan").status_code, 409)

    def test_expiry_post_race_notes_and_retake(self):
        from unittest.mock import patch

        data = self.start(mode="formal", minutes=5).json()
        path = f"contests/{data['id']}"
        row = Contest.objects.get(pk=data["id"])
        with patch("core.contests.timezone.now", return_value=row.ends_at + timedelta(seconds=20)):
            expired = self.client.get("/api/" + path).json()
            self.assertTrue(expired["expired"])
            self.assertEqual(expired["elapsedSeconds"], 300)
            self.assertEqual(expired["focusSeconds"]["library"], 300)
            self.assertEqual(
                send(self.client, path, action="board", fields={"reader": "旧标签"}).status_code, 409
            )
            self.assertEqual(send(self.client, path, action="focus", ref="P8218").status_code, 409)
            self.assertEqual(
                send(self.client, path, action="verdict", detail="AC", minute=1).status_code, 409
            )
            changed = send(
                self.client,
                path,
                action="reviewProblem",
                ref="cooling",
                fields={"reviewCause": "边界", "reviewAction": "复测 [2,2]", "reviewGap": "少一个观察"},
            ).json()
            self.assertEqual(changed["board"]["cooling"]["reviewCause"], "边界")
            self.assertEqual(
                send(
                    self.client, path, action="reviewProblem", fields={"reader": "赛后修改"}
                ).status_code,
                400,
            )
            first = send(
                self.client, path, action="review", review="保留证据", base=expired["reviewVersion"]
            )
            self.assertEqual(first.status_code, 200)
            self.assertEqual(
                send(
                    self.client, path, action="review", review="其他内容", base=expired["reviewVersion"]
                ).status_code,
                409,
            )
            self.assertEqual(
                send(self.client, "contests/start", retry=row.id, problems=["first-ge"]).status_code,
                400,
            )
            new = send(
                self.client, "contests/start", retry=row.id, problems=["cooling"], minutes=15
            ).json()
            self.assertEqual(
                (new["mode"], new["minutes"], new["problems"]), ("closed", 15, ["cooling"])
            )
            self.assertTrue(new["rules"]["selfTest"])
            self.assertFalse(new["rules"]["ai"])
            self.assertEqual(new["board"], {})
            self.assertEqual(new["review"], "")
            self.assertEqual(self.client.get("/api/" + path).status_code, 403)

    def test_post_race_copy_separates_original_and_regular_workspaces(self):
        from core.models import Workspace

        normal = opened(self.client)
        race = self.start().json()
        contest_draft = opened(self.client)
        contest_draft["files"]["main.cpp"] = "int main() {return 9;}"
        contest_draft["files"]["tools.hpp"] = "// personal test helpers"
        saved = send(self.client, "workspaces/save", **contest_draft).json()
        saved = self.client.get(f"/api/snapshots/{saved['id']}").json()
        path = f"contests/{race['id']}"
        self.assertFalse(self.client.get("/api/" + path).json()["drafts"])
        row = send(self.client, path, action="end").json()
        self.assertEqual(row["drafts"]["library"][0]["snapshot"], saved["id"])
        self.assertNotIn("int main()", str(row))
        for other_ref, key in (("cooling", saved["id"]), ("library", normal["id"])):
            bad = send(self.client, path, action="practice", ref=other_ref, snapshot=key)
            self.assertEqual(bad.status_code, 404)
        self.assertEqual(
            send(self.other, path, action="practice", snapshot=saved["id"]).status_code, 404
        )
        copied = send(self.client, path, action="practice", ref="library", snapshot=saved["id"]).json()
        self.assertNotIn(copied["workspace"], [normal["workspace"], saved["workspace"]])
        self.assertIsNone(Workspace.objects.get(pk=copied["workspace"]).contest_id)
        after = opened(self.client, workspace=copied["workspace"])
        self.assertEqual(after["files"], saved["files"])
        self.assertEqual(after["cases"], saved["cases"])
        self.assertEqual(after["targets"], saved["targets"])
        again = send(self.client, path, action="practice", ref="library", snapshot=saved["id"]).json()
        self.assertEqual(again["workspace"], copied["workspace"])
        self.assertEqual(Workspace.objects.get(pk=normal["workspace"]).head, normal["version"])
        self.assertEqual(Workspace.objects.get(pk=saved["workspace"]).head, saved["version"])

    def test_correct_submission_after_end_and_preserve_history(self):
        from unittest.mock import patch

        row = self.start(minutes=90).json()
        path = f"contests/{row['id']}"
        contest = Contest.objects.get(pk=row["id"])
        with patch(
            "core.contests.timezone.now", return_value=contest.created_at + timedelta(minutes=65)
        ):
            self.assertEqual(
                send(
                    self.client, path, action="verdict", ref="library", detail="AC", minute=66
                ).status_code,
                400,
            )
            race = send(
                self.client, path, action="verdict", ref="library", detail="WA", minute=12
            ).json()
            event = race["events"][-1]["id"]
            send(self.client, path, action="verdict", ref="cooling", detail="WA", minute=39)
            send(self.client, path, action="end")
            late = send(
                self.client, path, action="lateVerdict", ref="cooling", minute=60, detail="AC"
            ).json()
            self.assertEqual((late["score"]["solved"], late["score"]["penalty"]), (1, 80))
            self.assertEqual(
                send(
                    self.client, path, action="lateVerdict", ref="cooling", minute=66, detail="WA"
                ).status_code,
                400,
            )
            self.assertEqual(
                send(
                    self.client,
                    path,
                    action="editVerdict",
                    ref="cooling",
                    event=event,
                    minute=12,
                    detail="AC",
                ).status_code,
                404,
            )
            corrected = send(
                self.client,
                path,
                action="editVerdict",
                ref="library",
                event=event,
                minute=12,
                detail="AC",
            ).json()
            self.assertEqual((corrected["score"]["solved"], corrected["score"]["penalty"]), (2, 92))
            self.assertEqual(corrected["events"][-1]["kind"], "correction")
            self.assertIn("WA", corrected["events"][-1]["detail"])
            self.assertEqual(self.other.get("/api/" + path).status_code, 404)

    def test_paper_index_only_has_owned_labels_and_is_hidden_during_race(self):
        from django.contrib.auth import get_user_model

        from core.models import Notebook
        from runs.models import Template

        other = get_user_model().objects.get(username="staff")
        for actor in (self.owner, other):
            Notebook.objects.create(
                user=actor,
                category="template",
                title="速查 " + actor.username,
                body="不能出现在索引中的源代码",
            )
            Notebook.objects.create(
                user=actor, category="note", title="私人笔记", body="不属于资料索引"
            )
        Template.objects.create(
            user=self.owner,
            name="二分检查",
            problem_id="first-ge",
            target="main",
            example={"language": "cpp17", "sources": ["main.cpp"], "files": {"main.cpp": "机密源码"}},
        )
        labels = self.client.get("/api/contests?sheet=1").json()
        self.assertEqual(len(labels["items"]), 2)
        self.assertIn("速查 owner", str(labels))
        self.assertIn("main.cpp", str(labels))
        for secret in ["机密源码", "源代码", "私人笔记", "staff"]:
            self.assertNotIn(secret, str(labels))
        self.start(mode="mock", rules={"templates": True})
        self.assertEqual(self.client.get("/api/contests?sheet=1").status_code, 403)
        self.assertEqual(self.other.get("/api/contests?sheet=1").status_code, 200)

    def test_queue_focus_and_handoff_are_atomic(self):
        row = self.start().json()
        path = f"contests/{row['id']}"
        self.assertEqual(
            send(self.client, path, action="enqueue", ref="library").json()["waiting"], ["library"]
        )
        self.assertEqual(send(self.client, path, action="focus", ref="library").json()["waiting"], [])
        for ref in ["cooling", "P8218"]:
            send(self.client, path, action="enqueue", ref=ref)
        rejected = send(self.client, path, action="focus", ref="cooling", handoff="x" * 601)
        self.assertEqual(rejected.status_code, 400)
        data = self.client.get("/api/" + path).json()
        self.assertEqual(data["focus"], "library")
        self.assertEqual(data["waiting"], ["cooling", "P8218"])
        data = send(self.client, path, action="focus", ref="cooling", handoff="先确认是否溢出").json()
        self.assertEqual(data["waiting"], ["P8218"])
        self.assertEqual(
            [(e["kind"], e["ref"]) for e in data["events"][-2:]],
            [("handoff", "library"), ("focus", "cooling")],
        )
        self.assertEqual(data["events"][-2]["detail"], "先确认是否溢出")
        self.assertEqual(send(self.client, path, action="dequeue", ref="P8218").json()["waiting"], [])

    def test_cannot_copy_newer_than_cutoff_or_records_from_a_different_contest(self):
        from core.models import Workspace

        session1 = self.start().json()
        path = "contests/" + str(session1["id"])
        snap1 = opened(self.client)
        send(self.client, path, action="end")
        race = Contest.objects.get(pk=session1["id"])
        ws = Workspace.objects.get(pk=snap1["workspace"])
        late = Snapshot.objects.create(
            user=self.owner,
            workspace=ws,
            version=2,
            files={"main.cpp": "old tab"},
            created_at=race.finished_at + timedelta(seconds=2),
        )
        self.assertEqual(
            self.client.get("/api/" + path).json()["drafts"]["library"][0]["snapshot"], snap1["id"]
        )
        self.assertEqual(send(self.client, path, action="practice", snapshot=late.pk).status_code, 404)
        session2 = self.start().json()
        snap2 = opened(self.client)
        self.assertEqual(self.client.get("/api/" + path).status_code, 403)
        send(self.client, "contests/" + str(session2["id"]), action="end")
        self.assertEqual(
            send(self.client, path, action="practice", snapshot=snap2["id"]).status_code, 404
        )
