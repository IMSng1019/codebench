from django.contrib.auth.models import User
from django.test import Client, TestCase

from core.diagnostics import CHECKS
from core.models import Evidence, Reward
from core.roadmap import RESCUE

from .test_auth import send


class Diagnosis(TestCase):
    def test_diagnosis_removes_resolved_question_and_preserves_privacy(self):
        self.client.force_login(User.objects.create_user("alpha"))
        other = Client()
        other.force_login(User.objects.create_user("beta"))
        self.assertEqual(set(CHECKS), set(RESCUE))
        for ref in ("first-ge", "price-window"):
            row = send(self.client, "workspaces/open", ref=ref).json()["snapshot"]
            send(self.client, "attempts/finish", cause="right", id=row["attempt"])
        task = self.client.get("/api/dashboard").json()["tasks"][0]
        details = {"cause": task["focus"], "attempt": task["evidence"]}
        self.assertNotIn("correct", send(self.client, "diagnose", **details).json())
        self.assertEqual(send(other, "diagnose", **details).status_code, 404)
        self.assertFalse(send(self.client, "diagnose", **details, answer=0).json()["correct"])
        self.assertEqual(self.client.get("/api/dashboard").json()["tasks"][0]["focus"], "right")
        for _ in range(2):
            self.assertTrue(send(self.client, "diagnose", **details, answer=1).json()["correct"])
        self.assertEqual(Evidence.objects.filter(kind="diagnostic").count(), 1)
        self.assertFalse(Reward.objects.exists())
        task = self.client.get("/api/dashboard").json()["tasks"][0]
        self.assertEqual((task["ref"], task["kind"]), ("last-le", "check"))
