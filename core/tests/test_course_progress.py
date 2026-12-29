"""Course checklists are personal navigation choices, never practice or grades."""

from datetime import timedelta

from django.contrib.auth.models import User
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from core.models import Attempt, Evidence, Plan, Reward, Snapshot
from curriculum import LESSONS

from .test_auth import send
from .test_concurrency import race


def mark(client, *refs, done=True, version=0):
    return send(
        client,
        "lesson/mark",
        items=[{"ref": ref, "version": version} for ref in refs],
        done=done,
    )


class CourseProgress(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("reader")
        self.client.force_login(self.user)
        self.other = Client()
        self.other.force_login(User.objects.create_user("staff", is_staff=True))

    def state(self, compact=True):
        return self.client.get("/api/dashboard", {"compact": int(compact)}).json()

    def test_latest_full_lesson_survives_a_quick_prerequisite_lookup(self):
        send(self.client, "lesson", ref="binary")
        send(self.client, "lesson", ref="prefix")
        send(self.client, "lesson", ref="indices", remember=False)
        send(self.client, "lesson/step", ref="indices", prediction="从 0 数", step=1)
        d = self.state()
        self.assertEqual(d["lastRef"], "prefix")
        self.assertEqual(d["tasks"][0]["ref"], "prefix")
        self.assertNotIn("indices", [t["ref"] for t in d["tasks"]])
        self.assertIn("继续", d["tasks"][0]["reason"])
        mark(self.client, "prefix")
        self.assertEqual(self.state()["tasks"][0]["ref"], "binary")
        opened = send(self.client, "lesson", ref="indices").json()
        self.assertEqual(opened["progress"], {"prediction": "从 0 数", "step": 1})
        self.assertEqual(self.state()["tasks"][0]["ref"], "indices")
        send(self.client, "lesson", ref="binary", remember=False)
        self.assertEqual(self.state()["skills"]["binary"]["status"], "学习中")

    def test_public_intro_and_private_recall_note_are_separate_from_grading(self):
        lessons = self.client.get("/api/catalog").json()["lessons"]
        item = next(lesson for lesson in lessons if lesson["id"] == "prefix")
        self.assertIn("图书馆", item["intro"])
        self.assertNotIn("recall", item)
        full = send(self.client, "lesson", ref="prefix").json()
        self.assertIn("第 1 天", full["recall"])
        note = send(
            self.client,
            "notebook",
            category="note",
            lesson="prefix",
            title="前缀和",
            body="只在我的手册保存",
        ).json()
        self.assertEqual(note["lesson"], "prefix")
        self.assertEqual(
            self.other.get("/api/notebook?lesson=prefix&category=note").json()["items"], []
        )
        self.assertNotIn("只在我的手册保存", str(self.state()))
        self.assertFalse(self.state()["skills"]["prefix"]["lessonDone"])
        self.assertFalse(Reward.objects.exists())

    def test_reason_mentions_the_actual_example_and_respects_short_sessions(self):
        for minutes, example in [(15, "50000"), (45, "借"), (60, "重复"), (90, "装车")]:
            task = self.client.get("/api/dashboard", {"minutes": minutes}).json()["tasks"][0]
            self.assertIn(example, task["reason"])
            self.assertLessEqual(task["minutes"], minutes)
            self.assertNotIn("诊断", task["reason"])

    def test_summary_has_real_practice_estimates_and_keeps_saved_choices_private(self):
        from curriculum import PROBLEMS

        catalog = self.client.get("/api/catalog").json()["lessons"]
        for item in catalog:
            problem = PROBLEMS[item["guided"]]
            self.assertEqual(item["guidedMinutes"], problem["minutes"])
            self.assertEqual(item["guidedKind"], problem["kind"])
            self.assertNotIn("answer", item)
        for key in ("library", "adjacent-pairs"):
            send(self.client, "workspaces/open", ref=key)
        drafts = self.state()["drafts"]
        self.assertEqual(
            {d["problemId"]: d["kind"] for d in drafts}, {"library": "code", "adjacent-pairs": "quiz"}
        )
        self.assertEqual(self.other.get("/api/workspaces").json()["items"], [])
        self.assertTrue(all("answer" not in d for d in drafts))

    def test_marked_lesson_does_not_reappear_as_a_remedial_lesson(self):
        row = send(self.client, "workspaces/open", ref="first-ge").json()["snapshot"]
        send(self.client, "attempts/finish", cause="right", id=row["attempt"])
        self.assertEqual(self.state()["tasks"][0]["focus"], "right")
        mark(self.client, "binary")
        self.assertNotIn("binary", [t["ref"] for t in self.state()["tasks"]])
        mark(self.client, "binary", version=1, done=False)
        self.assertEqual(self.state()["tasks"][0]["focus"], "right")

    def test_real_success_is_not_lost_on_self_assessment(self):
        yesterday = timezone.now() - timedelta(days=1)
        for ref, when in [("library", yesterday), ("cooling", timezone.now())]:
            Attempt.objects.create(
                user=self.user,
                problem_id=ref,
                created_at=when,
                finished_at=when,
                mode="independent",
                verified_at=when,
                status="independent",
                skill_ids=["prefix"],
                dimensions=["explain"],
            )
        before = self.state()
        self.assertIn("prefix", before["growth"]["topics"])
        send(self.client, "assess", ref="prefix", status="学习中")
        self.assertTrue(self.state()["skills"]["prefix"]["mastered"])
        self.assertEqual(self.state()["growth"]["topics"], before["growth"]["topics"])

    def test_skip_without_opening_does_not_read_solutions_or_give_credit(self):
        old = self.state()
        self.assertEqual(old["tasks"][0]["ref"], "prefix")
        result = mark(self.client, "prefix", "icpc-4")
        self.assertEqual(result.status_code, 200)
        new = self.state()
        for key in ("prefix", "icpc-4"):
            skill = new["skills"][key]
            self.assertTrue(skill["lessonDone"])
            self.assertEqual(skill["markVersion"], 1)
            self.assertTrue(skill["marked"])
            self.assertEqual(skill["status"], "未学")
            self.assertFalse(skill["manual"] or skill["checked"] or skill["mastered"])
            self.assertEqual(skill["independent"], 0)
            self.assertNotEqual(skill["gap"], "已能独立做")
            self.assertEqual(skill, self.state(False)["skills"][key])
        self.assertNotIn("prefix", [t["skill"] for t in new["tasks"]])
        for key in ("lastRef", "seen", "growth", "records", "reviews", "challenge"):
            self.assertEqual(old[key], new[key])
        self.assertFalse(Reward.objects.exists())
        self.assertFalse(Attempt.objects.exists())
        self.assertFalse(self.other.get("/api/dashboard").json()["skills"]["prefix"]["lessonDone"])
        self.assertFalse(send(self.client, "lesson", ref="prefix").json()["completed"])

    def test_every_lesson_can_be_marked_and_reopened_without_claiming_mastery(self):
        self.assertEqual(mark(self.client, *LESSONS).status_code, 200)
        d = self.state()
        self.assertTrue(all(s["lessonDone"] for s in d["skills"].values()))
        self.assertFalse(d["goalComplete"] or d["verifiedGoal"])
        self.assertEqual(d["tasks"], [])
        self.assertEqual(mark(self.client, "binary", done=False, version=1).status_code, 200)
        self.assertEqual(self.state()["tasks"][0]["ref"], "binary")
        send(self.client, "preferences", goal="contests")
        self.assertTrue(self.state()["skills"]["icpc-4"]["lessonDone"])
        self.assertEqual(self.state()["tasks"], [])

    def test_check_is_automatic_and_can_be_reopened_without_erasing_quiz_or_prediction(self):
        send(self.client, "lesson", ref="prefix")
        send(self.client, "lesson/step", ref="prefix", prediction="先求和", step=1)
        answer = LESSONS["prefix"]["quiz"]["answer"]
        send(self.client, "quiz", kind="lesson", ref="prefix", answer=answer)
        d = self.state()
        self.assertTrue(d["skills"]["prefix"]["lessonDone"])
        self.assertFalse(d["skills"]["prefix"]["marked"])
        self.assertEqual(d["tasks"][0]["ref"], "library")
        v = d["skills"]["prefix"]["markVersion"]
        self.assertEqual(mark(self.client, "prefix", done=False, version=v).status_code, 200)
        again = self.state()
        self.assertFalse(again["skills"]["prefix"]["lessonDone"])
        self.assertTrue(again["skills"]["prefix"]["checked"])
        self.assertEqual(again["tasks"][0]["ref"], "prefix")
        self.assertEqual(
            send(self.client, "lesson", ref="prefix").json()["progress"]["prediction"], "先求和"
        )
        send(self.client, "quiz", kind="lesson", ref="prefix", answer=answer)
        fresh = self.state()
        self.assertTrue(fresh["skills"]["prefix"]["lessonDone"])
        self.assertEqual(fresh["growth"]["xp"], 5)
        self.assertEqual(fresh["tasks"][0]["ref"], "library")

    def test_preserves_pinned_lessons_focus_and_explicit_exercises(self):
        send(self.client, "preferences", focus="prefix")
        send(self.client, "plan", kind="lesson", ref="prefix", action="pin")
        send(self.client, "plan", kind="problem", ref="library", action="pin")
        initial = self.state()
        mark(self.client, "prefix")
        new = self.state()
        self.assertEqual(new["tasks"][0]["ref"], "library")
        self.assertNotIn("prefix", [t["ref"] for t in new["tasks"]])
        self.assertNotIn("prefix", [p["ref"] for p in new["plan"]])
        self.assertTrue(Plan.objects.get(ref="prefix").pinned)
        mark(self.client, "prefix", done=False, version=1)
        self.assertEqual(self.state()["tasks"], initial["tasks"])
        self.assertEqual(self.state()["plan"], initial["plan"])

    def test_review_draft_and_personal_rating_are_independent(self):
        yesterday = timezone.now() - timedelta(days=2)
        Attempt.objects.create(
            user=self.user,
            problem_id="cooling",
            verified_at=yesterday,
            created_at=yesterday,
            finished_at=yesterday,
            status="assisted",
            skill_ids=["prefix"],
        )
        opened = send(self.client, "workspaces/open", ref="library").json()["snapshot"]
        send(self.client, "assess", ref="prefix", status="练习中")
        before = self.state()
        mark(self.client, "prefix")
        d = self.state()
        self.assertEqual(d["reviews"], before["reviews"])
        self.assertIn("cooling", [t["ref"] for t in d["tasks"] if t["kind"] == "review"])
        self.assertEqual(d["drafts"], before["drafts"])
        self.assertTrue(Snapshot.objects.filter(pk=opened["id"]).exists())
        self.assertTrue(d["skills"]["prefix"]["manual"])
        self.assertEqual(d["skills"]["prefix"]["status"], "练习中")
        self.assertTrue(d["skills"]["prefix"]["lessonDone"])
        mark(self.client, "prefix", done=False, version=1)
        self.assertEqual(self.state()["skills"]["prefix"]["status"], "练习中")

    def test_manual_mastery_is_not_an_independent_pass(self):
        send(self.client, "assess", ref="prefix", status="已掌握")
        d = self.state()
        self.assertEqual(d["skills"]["prefix"]["gap"], "自评已会")
        self.assertFalse(d["skills"]["prefix"]["mastered"])
        self.assertTrue(d["skills"]["prefix"]["lessonDone"])
        self.assertEqual(d["growth"]["topics"], [])

    def test_idempotent_stale_and_mixed_batches_do_not_overwrite_later_changes(self):
        self.assertEqual(mark(self.client, "prefix").status_code, 200)
        self.assertEqual(mark(self.client, "prefix").status_code, 200)
        self.assertEqual(self.state()["skills"]["prefix"]["markVersion"], 1)
        self.assertEqual(mark(self.client, "prefix", done=False, version=1).status_code, 200)
        stale = mark(self.client, "binary", "prefix")
        self.assertEqual(stale.status_code, 409)
        self.assertFalse(self.state()["skills"]["prefix"]["lessonDone"])
        self.assertFalse(Evidence.objects.filter(ref="binary").exists())
        self.assertEqual(self.state()["skills"]["prefix"]["markVersion"], 2)

    def test_rejects_invalid_ids_types_duplicates_and_empty_requests(self):
        for response in (
            mark(self.client),
            mark(self.client, "prefix", "prefix"),
            mark(self.client, "prefix", "unknown"),
            mark(self.client, "prefix", version=True),
            mark(self.client, "prefix", version=-1),
            mark(self.client, "prefix", done="yes"),
            send(self.client, "lesson/mark", items=[None], done=True),
            send(self.client, "lesson/mark", items=[{"ref": "prefix"}], done=True),
            send(
                self.client,
                "lesson/mark",
                items=[{"ref": "prefix", "version": 0, "verified": True}],
                done=True,
            ),
            send(
                self.client,
                "lesson/mark",
                items=[{"ref": "prefix", "version": 0}],
                done=True,
                user=self.user.pk,
            ),
        ):
            self.assertEqual(response.status_code, 400)
        self.assertFalse(Evidence.objects.exists())

    def test_authenticated_csrf_and_study_policy(self):
        self.assertEqual(mark(Client(), "prefix").status_code, 401)
        self.assertEqual(self.client.get("/api/lesson/mark").status_code, 405)
        secured = Client(enforce_csrf_checks=True)
        secured.force_login(self.user)
        self.assertEqual(mark(secured, "prefix").status_code, 403)
        self.assertEqual(send(self.client, "check", ref="cooling", action="begin").status_code, 200)
        self.assertEqual(mark(self.client, "prefix").status_code, 403)
        self.assertEqual(
            send(
                self.other, "contests/start", name="个人训练", problems=["library"], mode="formal"
            ).status_code,
            200,
        )
        self.assertEqual(mark(self.other, "prefix").status_code, 403)
        self.assertFalse(Evidence.objects.filter(kind="completion").exists())

    def test_undo_restores_automatic_progress_and_respects_intervening_changes(self):
        send(
            self.client, "quiz", kind="lesson", ref="prefix", answer=LESSONS["prefix"]["quiz"]["answer"]
        )
        mark(self.client, "prefix", done=False)
        payload = {"items": [{"ref": "prefix", "version": 1}], "undo": True}
        self.assertEqual(send(self.client, "lesson/mark", **payload).status_code, 200)
        d = self.state()
        self.assertTrue(d["skills"]["prefix"]["lessonDone"])
        self.assertFalse(d["skills"]["prefix"]["marked"])
        self.assertEqual(d["tasks"][0]["ref"], "library")
        self.assertEqual(send(self.client, "lesson/mark", **payload).status_code, 409)
        self.assertEqual(
            send(
                self.client, "lesson/mark", items=[{"ref": "io", "version": 0}], undo=True
            ).status_code,
            409,
        )
        self.assertEqual(send(self.other, "lesson/mark", **payload).status_code, 409)
        self.assertEqual(send(self.client, "lesson/mark", done=True, **payload).status_code, 400)
        self.assertEqual(
            send(self.client, "lesson/mark", items=payload["items"], undo=False).status_code, 400
        )


class ChecklistRace(TransactionTestCase):
    def test_same_mark_from_two_devices(self):
        user = User.objects.create_user("student")
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(user)
        self.assertEqual(race(lambda i: mark(clients[i], "prefix").status_code), [200, 200])
        self.assertEqual(Evidence.objects.get(user=user, kind="completion").version, 1)
        self.assertFalse(Reward.objects.exists())
