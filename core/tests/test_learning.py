from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from core.models import Attempt, Evidence, Plan, Reward, Snapshot
from core.policy import candidates, record_help, record_regression, record_result
from curriculum import LESSONS, PROBLEMS

from .test_auth import send
from .test_concurrency import race


class Learning(TestCase):
    def test_manual_external_results_only_exclude_the_matching_extension(self):
        from tutor.consent import published_candidates

        def offered():
            return {v["id"] for v in published_candidates(self.a, "problem", "cooling")}

        self.assertIn("313/B", offered())
        row = send(self.client, "workspaces/open", ref="313/B").json()["snapshot"]
        send(self.client, "attempts/finish", id=row["attempt"], external="AC", rating="independent")
        self.assertNotIn("313/B", offered())
        self.assertIn("segments", offered())
        self.assertFalse(Reward.objects.filter(user=self.a).exists())
        send(self.client, "attempts/finish", id=row["attempt"], correct=True, external="WA")
        self.assertIn("313/B", offered())

    def test_review_terms_and_history_size_do_not_change_current_ability(self):
        first = self.grade("library")
        now = timezone.now()
        yesterday = now - timedelta(days=1)
        Attempt.objects.filter(pk=first["id"]).update(
            created_at=yesterday, verified_at=yesterday, finished_at=yesterday
        )
        self.grade("cooling")
        before = self.client.get("/api/dashboard").json()
        self.assertEqual(before["skills"]["prefix"]["status"], "已掌握")
        self.assertEqual(before["reviews"][0]["stage"], 0)
        send(self.client, "preferences", intervals=[3, 6, 12])
        after = self.client.get("/api/dashboard").json()
        self.assertEqual(after["growth"]["xp"], before["growth"]["xp"])
        self.assertEqual(after["reviews"], before["reviews"])

    def test_compact_recommendations_do_not_copy_the_private_journal(self):
        finished = self.grade("library")
        send(
            self.client,
            "attempts/finish",
            id=finished["id"],
            correct=True,
            reflection="只在我的复盘可见",
        )
        compact = self.client.get("/api/dashboard?compact=1").json()
        full = self.client.get("/api/dashboard").json()
        self.assertEqual(full["tasks"], compact["tasks"])
        self.assertTrue(compact["records"][0]["verified"])
        self.assertNotIn("reflection", compact["records"][0])
        self.assertEqual(full["records"][0]["reflection"], "只在我的复盘可见")

    def test_tariff_is_versioned_without_reissuing_existing_awards(self):
        admin = Client()
        admin.force_login(User.objects.create_user("policy-admin", is_staff=True))
        answer = LESSONS["prefix"]["quiz"]["answer"]
        send(self.client, "quiz", kind="lesson", ref="prefix", answer=answer)
        changes = {"lesson": 7, "independent": 12, "recall": 3, "regression": 9}
        self.assertEqual(
            send(self.client, "admin/rewards", version=1, amounts=changes).status_code, 403
        )
        self.assertEqual(send(admin, "admin/rewards", version=1, amounts=changes).json()["version"], 2)
        self.assertEqual(send(admin, "admin/rewards", version=1, amounts=changes).status_code, 409)
        send(self.client, "quiz", kind="lesson", ref="prefix", answer=answer)
        send(
            self.client, "quiz", kind="lesson", ref="binary", answer=LESSONS["binary"]["quiz"]["answer"]
        )
        self.assertEqual(
            list(Reward.objects.order_by("id").values_list("rule_version", "amount")), [(1, 5), (2, 7)]
        )
        self.assertEqual(self.client.get("/api/dashboard").json()["growth"]["xp"], 12)

    def test_goal_transition_keeps_drafts_and_distinguishes_self_ratings(self):
        self.grade("cooling")
        before = Snapshot.objects.count()
        send(self.client, "preferences", goal="fundamentals")
        data = self.client.get("/api/dashboard").json()
        self.assertFalse(data["goalComplete"])
        for ref in data["goalIds"]:
            send(self.client, "assess", ref=ref, status="已掌握")
        changed = self.client.get("/api/dashboard").json()
        self.assertTrue(changed["goalComplete"])
        self.assertFalse(changed["verifiedGoal"])
        self.assertEqual(changed["nextGoal"], "green")
        send(self.client, "preferences", goal="green")
        self.assertEqual(Snapshot.objects.count(), before)
        self.assertEqual(self.client.get("/api/dashboard").json()["skills"]["prefix"]["independent"], 1)

    def test_defer_draft_keeps_content_and_review_mode_survives_pin(self):
        snapshot = send(self.client, "workspaces/open", ref="library").json()["snapshot"]
        self.assertEqual(self.client.get("/api/dashboard").json()["tasks"][0]["kind"], "resume")
        send(self.client, "plan", kind="resume", ref="library", action="defer")
        state = self.client.get("/api/dashboard").json()
        self.assertNotIn("library", [t["ref"] for t in state["tasks"]])
        self.assertEqual(state["drafts"][0]["workspace"], snapshot["workspace"])
        send(self.client, "plan", kind="problem", ref="library", action="remove")
        solved = self.grade("library", independent=False)
        Attempt.objects.filter(pk=solved["id"]).update(finished_at=timezone.now() - timedelta(days=1))
        send(self.client, "plan", kind="review", ref="library", action="pin")
        self.assertEqual(self.client.get("/api/dashboard").json()["tasks"][0]["kind"], "review")
        send(self.client, "plan", kind="review", ref="library", action="defer", days=3)
        self.assertFalse(self.client.get("/api/dashboard").json()["reviews"][0]["ready"])
        self.grade("library")
        state = self.client.get("/api/dashboard").json()
        self.assertEqual(state["growth"]["xp"], 10)
        self.assertFalse(state["reviews"][0]["ready"])

    def test_ordinary_retry_does_not_advance_independent_due_date(self):
        first = self.grade("library")
        yesterday = timezone.now() - timedelta(days=1)
        Attempt.objects.filter(pk=first["id"]).update(
            created_at=yesterday, finished_at=yesterday, verified_at=yesterday
        )
        self.grade("library", independent=False)
        state = self.client.get("/api/dashboard").json()
        self.assertTrue(state["reviews"][0]["ready"])
        self.assertEqual(state["reviews"][0]["stage"], 0)
        self.assertEqual(state["growth"]["xp"], 10)
        self.grade("library")
        state = self.client.get("/api/dashboard").json()
        self.assertEqual(state["growth"]["xp"], 15)
        self.assertEqual(state["reviews"][0]["stage"], 1)
        self.assertEqual(
            state["reviews"][0]["due"], (timezone.localdate() + timedelta(days=3)).isoformat()
        )

    def test_verified_before_later_explanation_keeps_first_success(self):
        s = send(self.client, "workspaces/open", ref="cooling").json()["snapshot"]
        record_result(self.a, Snapshot.objects.get(pk=s["id"]), "first-proof", True, [])
        send(self.client, "lesson", ref="icpc-4")
        result = send(self.client, "attempts/finish", id=s["attempt"], rating="independent")
        self.assertEqual(result.json()["status"], "independent")
        self.assertEqual(Reward.objects.get().amount, 10)
        send(self.client, "help", ref="cooling", kind="solution")
        self.assertFalse(Attempt.objects.filter(user=self.a, finished_at=None).exists())
        self.assertTrue(self.client.get("/api/dashboard").json()["skills"]["prefix"]["transfer"])

    def test_worked_example_prevents_claiming_novel_transfer_in_all_views(self):
        send(self.client, "lesson", ref="icpc-4")
        d = self.client.get("/api/dashboard").json()
        self.assertIn("cooling", d["seen"])
        self.assertNotIn("cooling", [t["id"] for t in candidates(self.a, "lesson", "prefix")])
        self.grade("cooling")
        self.assertFalse(self.client.get("/api/dashboard").json()["skills"]["prefix"]["transfer"])
        self.grade("segments")
        growth = self.client.get("/api/dashboard").json()["growth"]
        self.assertEqual(growth["xp"], 10)
        self.assertEqual(len(growth["week"]["first"]), 1)
        self.assertFalse(next(b["earned"] for b in growth["badges"] if b["name"] == "举一反三"))

    def test_plan_recovers_when_manual_ac_was_incorrect(self):
        send(self.client, "plan", kind="problem", ref="P8218", action="pin")
        pk = send(self.client, "workspaces/open", ref="P8218").json()["snapshot"]["attempt"]
        send(self.client, "attempts/finish", id=pk, external="AC")
        self.assertTrue(Plan.objects.get().done)
        send(self.client, "attempts/finish", id=pk, external="WA", correct=True)
        self.assertFalse(Plan.objects.get().done)
        self.assertTrue(Plan.objects.get().pinned)

    def test_quiz_disclosure_and_same_day_repetition(self):
        send(self.client, "quiz", kind="problem", ref="lab-segments", answer=0)
        self.assertIn("segments", self.client.get("/api/dashboard").json()["seen"])
        send(self.client, "workspaces/open", ref="cooling")
        send(self.client, "help", ref="cooling", kind="solution")
        self.grade("cooling")
        self.assertFalse(self.client.get("/api/dashboard").json()["skills"]["prefix"]["transfer"])
        self.assertEqual(self.client.get("/api/dashboard").json()["growth"]["xp"], 0)

    def setUp(self):
        self.a = User.objects.create_user("alpha")
        self.b = User.objects.create_user("beta")
        self.client.force_login(self.a)
        self.other = Client()
        self.other.force_login(self.b)

    def grade(
        self,
        ref,
        *,
        client=None,
        user=None,
        independent=True,
        cause="",
        verified=True,
        assist=0,
        dims=None,
    ):
        client = client or self.client
        user = user or self.a
        if independent:
            self.assertEqual(send(client, "check", ref=ref, action="begin").status_code, 200)
        snap = send(client, "workspaces/open", ref=ref).json()["snapshot"]
        row = Snapshot.objects.get(pk=snap["id"])
        if assist:
            record_help(user, "problem", ref, assist, "hint")
        record_result(user, row, str(row.pk), verified, [] if verified else ["边界值"])
        response = send(
            client,
            "attempts/finish",
            id=snap["attempt"],
            rating="independent",
            cause=cause,
            dimensions=dims if dims is not None else ["explain", "boundary", "implement"],
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_adaptive_bootstrap_and_privacy(self):
        tasks = [
            self.client.get("/api/dashboard", {"minutes": m}).json()["tasks"] for m in [15, 45, 60]
        ]
        self.assertEqual([t[0]["ref"] for t in tasks], ["integers", "prefix", "binary"])
        self.assertTrue(all(len(t) <= 3 and t[0]["reason"] for t in tasks))
        lesson = send(self.client, "lesson", ref="prefix").json()
        self.assertNotIn("answer", lesson["quiz"])
        self.assertNotIn("explanation", lesson["quiz"])
        self.assertEqual(self.other.get("/api/dashboard").json()["skills"]["prefix"]["status"], "未学")
        self.assertEqual(
            self.client.get("/api/dashboard").json()["skills"]["prefix"]["status"], "学习中"
        )
        for _ in range(2):
            send(
                self.client,
                "quiz",
                kind="lesson",
                ref="prefix",
                answer=LESSONS["prefix"]["quiz"]["answer"],
            )
        self.assertEqual(Reward.objects.get(user=self.a).amount, 5)
        self.assertEqual(self.client.get("/api/dashboard").json()["tasks"][0]["ref"], "library")

    def test_same_total_different_path_and_recalculate(self):
        for ref in ["first-ge", "price-window"]:
            self.grade(ref, verified=False, cause="right")
            self.grade(ref, client=self.other, user=self.b, verified=False, cause="monotonicity")
        alpha = self.client.get("/api/dashboard").json()
        beta = self.other.get("/api/dashboard").json()
        self.assertIn("1, 2, 2, 2, 5", alpha["tasks"][0]["reason"])
        self.assertIn("真假", beta["tasks"][0]["reason"])
        self.assertEqual(alpha["tasks"][1]["ref"], "last-le")
        self.grade("last-le")
        alpha = self.client.get("/api/dashboard").json()
        self.assertNotIn("right", [task["focus"] for task in alpha["tasks"]])
        self.assertTrue(alpha["reviews"][0]["due"])
        self.assertEqual(self.other.get("/api/dashboard").json()["tasks"], beta["tasks"])
        before = beta["records"][0]["id"]
        send(self.other, "attempts/finish", id=before, correct=True, cause="overflow")
        self.assertFalse(
            any(
                "最近 2 次" in task["reason"]
                for task in self.other.get("/api/dashboard").json()["tasks"]
            )
        )

    def test_verification_not_browser_report(self):
        snap = send(self.client, "workspaces/open", ref="library").json()["snapshot"]
        report = send(
            self.client,
            "attempts/finish",
            id=snap["attempt"],
            rating="independent",
            verified=True,
            passed=True,
        )
        self.assertEqual(report.json()["status"], "reported")
        self.assertEqual(Reward.objects.count(), 0)
        self.assertEqual(
            send(self.client, "attempts/finish", id=snap["attempt"], status="independent").json(),
            report.json(),
        )
        self.assertEqual(send(self.other, "attempts/finish", id=snap["attempt"]).status_code, 404)
        self.assertEqual(
            send(
                self.client, "attempts/finish", id=snap["attempt"], correct=True, external="AC"
            ).status_code,
            400,
        )

    def test_independent_retains_pre_help_part_and_masks_history(self):
        old = send(self.client, "workspaces/open", ref="cooling").json()["snapshot"]
        old["files"]["main.cpp"] = "keep my old code"
        send(self.client, "workspaces/save", **old)
        check = send(self.client, "check", action="begin", ref="cooling").json()["attempt"]
        for path in ["dashboard", "catalog", "problems", f"snapshots/{old['id']}"]:
            self.assertEqual(self.client.get("/api/" + path).status_code, 403, path)
        open_exam = send(self.client, "workspaces/open", ref="cooling").json()
        self.assertNotIn("skills", open_exam["problem"])
        self.assertNotIn("solution", open_exam["problem"])
        self.assertNotIn("keep my", open_exam["snapshot"]["files"]["main.cpp"])
        self.assertEqual(send(self.client, "help", ref="cooling", kind="solution").status_code, 403)
        self.assertEqual(send(self.client, "check", action="convert", attempt=check).status_code, 409)
        self.assertEqual(
            send(self.client, "check", action="convert", attempt=check, confirmed=True).status_code, 200
        )
        snapshot = send(self.client, "workspaces/open", ref="cooling").json()["snapshot"]
        self.assertEqual(snapshot["workspace"], open_exam["snapshot"]["workspace"])
        send(self.client, "help", ref="cooling", kind="hint", level=2)
        self.assertEqual(Attempt.objects.get(pk=check).help_level, 0)
        self.assertEqual(Attempt.objects.get(pk=snapshot["attempt"]).help_level, 3)

    def test_multi_context_and_delayed_review(self):
        solved = self.grade("cooling")
        yesterday = timezone.now() - timedelta(days=1)
        Attempt.objects.filter(pk=solved["id"]).update(
            created_at=yesterday, finished_at=yesterday, verified_at=yesterday
        )
        self.assertTrue(self.client.get("/api/dashboard").json()["reviews"][0]["ready"])
        self.grade("segments")
        self.grade("cooling")
        state = self.client.get("/api/dashboard").json()
        self.assertEqual(state["growth"]["xp"], 25)
        self.assertEqual(state["skills"]["prefix"]["status"], "已掌握")
        self.assertTrue(next(b["earned"] for b in state["growth"]["badges"] if b["name"] == "举一反三"))
        self.assertTrue(next(b["earned"] for b in state["growth"]["badges"] if b["name"] == "记得住"))
        self.assertEqual(self.other.get("/api/dashboard").json()["growth"]["xp"], 0)

    def test_help_preserves_scoring_and_candidate_pool(self):
        row = self.grade("cooling", independent=False, assist=6)
        self.assertEqual(row["status"], "assisted")
        self.assertEqual(Reward.objects.count(), 0)
        send(self.client, "plan", ref="segments", kind="problem", action="pin")
        self.assertNotIn("segments", {i["id"] for i in candidates(self.a, "problem", "cooling")})
        self.assertEqual(self.client.get("/api/dashboard").json()["tasks"][0]["ref"], "segments")
        self.grade("segments")
        self.assertEqual(Reward.objects.get().amount, 10)
        self.assertTrue(Plan.objects.get(ref="segments").done)
        record_help(self.a, "problem", "segments", 6, "late-review")
        self.assertEqual(Reward.objects.get().amount, 10)
        self.assertEqual(Attempt.objects.filter(problem_id="segments", status="independent").count(), 1)

    def test_correction_retires_award_and_not_a_second_reward(self):
        row = self.grade("library")
        for rating, amount in [("hint", 0), ("independent", 10), ("independent", 10)]:
            send(self.client, "attempts/finish", id=row["id"], correct=True, rating=rating)
            self.assertEqual(self.client.get("/api/dashboard").json()["growth"]["xp"], amount)
        self.assertEqual(Reward.objects.count(), 1)
        s = Snapshot.objects.get(attempt_id=row["id"])
        for _ in range(2):
            record_regression(self.a, s, "one-counterexample")
        self.assertEqual(Reward.objects.count(), 2)

    def test_quiz_and_paused_do_not_spoil(self):
        ref = next(k for k, v in PROBLEMS.items() if v["kind"] == "quiz" and v["independent"])
        exam = send(self.client, "check", action="begin", ref=ref).json()["attempt"]
        result = send(
            self.client, "quiz", kind="problem", ref=ref, answer=PROBLEMS[ref]["quiz"]["answer"]
        ).json()
        self.assertNotIn("answer", result)
        self.assertTrue(result["correct"])
        self.assertEqual(send(self.client, "quiz", kind="problem", ref=ref, answer=0).status_code, 409)
        send(self.client, "attempts/finish", id=exam)
        interrupted = send(self.client, "workspaces/open", ref="library").json()["snapshot"]["attempt"]
        send(self.client, "attempts/finish", id=interrupted, cause="overflow", status="interrupted")
        self.assertNotIn(
            "overflow", [t["focus"] for t in self.client.get("/api/dashboard").json()["tasks"]]
        )


class GradeRace(TransactionTestCase):
    def test_repeated_check_from_two_devices(self):
        user = User.objects.create_user("one")
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(user)

        def submit(i):
            return send(
                clients[i],
                "quiz",
                kind="lesson",
                ref="prefix",
                answer=LESSONS["prefix"]["quiz"]["answer"],
            ).status_code

        self.assertEqual(race(submit), [200, 200])
        self.assertEqual(Reward.objects.get().amount, 5)
        self.assertEqual(Evidence.objects.filter(kind="lesson").count(), 1)
