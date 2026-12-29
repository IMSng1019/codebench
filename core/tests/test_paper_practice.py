from django.contrib.auth.models import User
from django.test import Client, TestCase

from core.models import Attempt, Reward
from curriculum import PROBLEMS

from .test_auth import send


class PaperPractice(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("student")
        self.client.force_login(self.owner)
        self.other = Client()
        self.other.force_login(User.objects.create_user("staff", is_staff=True))
        self.ref = "door-state"
        self.question = PROBLEMS[self.ref]["quiz"]

    def opened(self, client=None):
        result = send(client or self.client, "workspaces/open", ref=self.ref)
        self.assertEqual(result.status_code, 200)
        return result.json()

    def respond(self, attempt, answer, client=None):
        return send(
            client or self.client, "quiz", kind="problem", ref=self.ref, attempt=attempt, answer=answer
        )

    def test_wrong_independent_choice_survives_refresh_but_solution_stays_closed(self):
        pk = send(self.client, "check", action="begin", ref=self.ref).json()["attempt"]
        self.assertNotIn("answer", self.opened()["problem"]["quiz"])
        wrong = (self.question["answer"] + 1) % len(self.question["options"])
        self.assertFalse(self.respond(pk, wrong).json()["correct"])
        data = self.opened()
        self.assertEqual(data["quizResponse"]["selected"], wrong)
        self.assertFalse(data["quizResponse"]["correct"])
        self.assertNotIn("answer", data["quizResponse"])
        self.assertNotIn(self.question["explanation"], str(data))
        self.assertIsNone(self.opened(self.other).get("quizResponse"))
        self.assertEqual(self.respond(pk, self.question["answer"]).status_code, 409)
        self.assertFalse(Reward.objects.exists())

    def test_explanation_can_be_revisited_in_practice_without_creating_an_attempt(self):
        first = self.opened()
        pk = first["snapshot"]["attempt"]
        self.assertIsNone(first.get("quizResponse"))
        self.assertEqual(self.respond(pk, 1).status_code, 200)
        data = self.opened()
        self.assertIn(self.question["explanation"], data["quizResponse"]["explanation"])
        self.assertFalse(data["verified"])
        self.assertTrue(self.respond(pk, 0).json()["correct"])
        self.assertTrue(self.opened()["verified"])
        self.assertEqual(self.opened()["quizResponse"]["selected"], 0)
        self.assertEqual(Attempt.objects.count(), 1)
        row = send(self.client, "attempts/finish", id=pk).json()
        self.assertEqual(row["status"], "assisted")
        self.assertFalse(Reward.objects.exists())

    def test_old_tab_cannot_answer_the_next_attempt_or_another_students_attempt(self):
        pk = self.opened()["snapshot"]["attempt"]
        self.assertEqual(self.respond(pk, 0, self.other).status_code, 409)
        self.assertFalse(Attempt.objects.filter(user__is_staff=True).exists())
        send(self.client, "attempts/finish", id=pk, status="paused")
        self.assertEqual(self.respond(pk, 0).status_code, 409)
        self.assertEqual(Attempt.objects.count(), 1)
        new = self.opened()["snapshot"]["attempt"]
        self.assertNotEqual(pk, new)
        self.assertEqual(self.respond(pk, 0).status_code, 409)
        self.assertIsNone(Attempt.objects.get(pk=new).answer)
        self.assertIsNone(self.opened().get("quizResponse"))
        self.assertEqual(self.respond(new, 0).status_code, 200)
        self.assertEqual(send(self.client, "attempts/finish", id=new).json()["status"], "independent")

    def test_first_independent_answer_is_masked_until_review(self):
        pk = send(self.client, "check", action="begin", ref=self.ref).json()["attempt"]
        self.assertTrue(self.respond(pk, 0).json()["correct"])
        self.assertNotIn(self.question["explanation"], str(self.opened()))
        self.assertTrue(self.opened()["quizResponse"]["correct"])
        row = send(self.client, "attempts/finish", id=pk).json()
        self.assertEqual(row["status"], "independent")
        self.assertEqual(Reward.objects.filter(user=self.owner).count(), 1)
        self.assertIsNone(self.opened().get("quizResponse"))
        self.assertEqual(
            send(self.client, "help", ref=self.ref, kind="solution").json()["quiz"]["answer"], 0
        )
