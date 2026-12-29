from django.contrib.auth.models import User
from django.test import Client, TransactionTestCase

from core.models import Attempt, Reward

from .test_auth import send
from .test_concurrency import race


class ReviewEdits(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user("reviewer")
        self.client.force_login(self.owner)
        self.device = Client()
        self.device.force_login(self.owner)
        self.row = send(self.client, "workspaces/open", ref="library").json()["snapshot"]["attempt"]
        self.path = f"/api/attempts/{self.row}"

    def test_two_devices_can_compare_then_save_only_on_the_last_revision(self):
        before = self.client.get(self.path).json()["reviewVersion"]
        success = send(
            self.client, "attempts/finish", id=self.row, reflection="第一稿", baseReview=before
        )
        self.assertEqual(success.status_code, 200)
        version = success.json()["reviewVersion"]
        self.assertNotEqual(version, before)
        self.assertEqual(self.device.get(self.path).json()["reviewVersion"], version)
        late = send(self.device, "attempts/finish", id=self.row, reflection="旧窗口", baseReview=before)
        self.assertEqual(late.status_code, 409)
        self.assertEqual(late.json()["code"], "changed_review")
        self.assertNotIn("第一稿", late.content.decode())
        codes = race(
            lambda i: (
                send(
                    [self.client, self.device][i],
                    "attempts/finish",
                    id=self.row,
                    correct=True,
                    reflection=f"第{i}份",
                    baseReview=version,
                ).status_code
            )
        )
        self.assertEqual(sorted(codes), [200, 409])
        latest = self.device.get(self.path).json()
        self.assertEqual(latest["reflection"], "第" + str(codes.index(200)) + "份")
        corrected = send(
            self.device,
            "attempts/finish",
            id=self.row,
            correct=True,
            baseReview=latest["reviewVersion"],
            reflection="核对后合并",
        )
        self.assertEqual(corrected.status_code, 200)
        self.assertEqual(self.client.get(self.path).json()["reflection"], "核对后合并")
        self.assertFalse(Reward.objects.exists())

    def test_invalid_foreign_or_blocked_edits_do_not_change_the_saved_record(self):
        user = Client()
        user.force_login(User.objects.create_user("admin", is_staff=True))
        version = self.client.get(self.path).json()["reviewVersion"]
        self.assertEqual(
            send(user, "attempts/finish", id=self.row, baseReview=version).status_code, 404
        )
        self.assertEqual(
            send(self.client, "attempts/finish", id=self.row, baseReview=False).status_code, 400
        )
        self.assertNotIn(
            "reviewVersion", self.client.get("/api/dashboard?compact=1").json()["records"][0]
        )
        send(self.client, "check", action="begin", ref="cooling")
        self.assertEqual(
            send(self.client, "attempts/finish", id=self.row, baseReview=version).status_code, 403
        )
        self.assertIsNone(Attempt.objects.get(pk=self.row).finished_at)
