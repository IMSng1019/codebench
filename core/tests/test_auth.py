import json
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase
from django.utils import timezone

from core.models import Credential, Device, LoginBucket

PW = "test suite sample with numbers 6731"


def send(client, path, **data):
    return client.post("/api/" + path, data=json.dumps(data), content_type="application/json")


class AccountTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("operator", is_staff=True)
        self.client.force_login(self.admin)
        self.other = Client()

    def issue(self):
        result = send(self.client, "admin/manage", action="invite")
        self.assertEqual(result.status_code, 200, result.content)
        return result.json()

    def join(self, ticket, name="小明", password=PW):
        return send(self.other, "auth/redeem", username=name, password=password, token=ticket["token"])

    def test_ticket_digest_and_privilege(self):
        ticket = self.issue()
        self.assertNotIn(ticket["token"], str(Credential.objects.values().get()))
        self.assertEqual(self.join(ticket, password="bad").status_code, 400)
        self.assertEqual(self.join(ticket).status_code, 200)
        self.assertTrue(User.objects.get(username="小明").password.startswith("argon2$argon2id$"))
        self.assertEqual(self.join(ticket, name="又一个").status_code, 400)
        self.assertEqual(send(self.other, "admin/manage", action="invite").status_code, 403)
        self.assertEqual(self.other.get("/api/admin/accounts").status_code, 403)
        self.assertNotIn(ticket["token"], str(self.client.get("/api/admin/accounts").content))

    def test_expiry_and_revoke(self):
        ticket = self.issue()
        Credential.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.join(ticket).status_code, 400)
        ticket = self.issue()
        send(self.client, "admin/manage", action="revoke", id=ticket["id"])
        self.assertEqual(self.join(ticket).status_code, 400)

    def test_csrf_and_credentials(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get("/api/session")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(send(client, "auth/login", username="missing", password=PW).status_code, 403)
        for name in ["missing", "operator"]:
            response = client.post(
                "/api/auth/login",
                {"username": name, "password": PW},
                content_type="application/json",
                HTTP_X_CSRFTOKEN=client.cookies["cbcsrf"].value,
            )
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["code"], "credentials")
        LoginBucket.objects.update(attempts=100)
        self.assertEqual(
            send(self.other, "auth/login", username="missing", password=PW).status_code, 429
        )

    @patch("core.auth._cancel")
    def test_devices_disable_and_reset(self, _cancel):
        self.join(self.issue())
        user = User.objects.get(username="小明")
        third = Client()
        self.assertEqual(
            send(third, "auth/login", username=user.username, password=PW).status_code, 200
        )
        devices = third.get("/api/auth/devices").json()["items"]
        self.assertEqual(len(devices), 2)
        self.assertNotIn("session_key", devices[0])
        send(third, "auth/devices", device="others")
        self.assertIsNone(self.other.get("/api/session").json()["user"])
        reset = send(self.client, "admin/manage", action="reset", id=user.id).json()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                send(
                    self.other, "auth/redeem", mode="reset", password=PW + "1", token=reset["token"]
                ).status_code,
                200,
            )
        _cancel.assert_called()
        self.assertEqual(third.get("/api/auth/devices").status_code, 401)
        self.assertEqual(
            send(third, "auth/redeem", mode="reset", password=PW, token=reset["token"]).status_code, 400
        )
        self.assertEqual(
            send(self.client, "admin/manage", action="disable", id=user.id).status_code, 200
        )
        self.assertIsNone(self.other.get("/api/session").json()["user"])
        self.assertEqual(
            send(self.other, "auth/login", username=user.username, password=PW + "1").status_code, 401
        )

    def test_background_poll_does_not_keep_an_idle_device_alive(self):
        prior = timezone.now() - timedelta(minutes=25)
        Device.objects.filter(user=self.admin).update(last_active=prior)
        self.assertEqual(self.client.get("/api/activity").status_code, 200)
        self.assertEqual(self.client.get("/api/runs/status").status_code, 200)
        self.assertEqual(Device.objects.get(user=self.admin).last_active, prior)
        self.client.get("/api/dashboard")
        self.assertGreater(Device.objects.get(user=self.admin).last_active, prior)
        Device.objects.filter(user=self.admin).update(last_active=timezone.now() - timedelta(hours=5))
        self.assertEqual(self.client.get("/api/activity").status_code, 401)

    def test_idle_and_absolute(self):
        for field in ["last_active", "expires_at"]:
            self.client.force_login(self.admin)
            Device.objects.filter(user=self.admin).update(**{field: timezone.now() - timedelta(days=1)})
            self.assertEqual(self.client.get("/api/admin/accounts").status_code, 401)

    def test_password_change_and_logout_rotate(self):
        self.join(self.issue())
        device = Client()
        send(device, "auth/login", username="小明", password=PW)
        old = device.session.session_key
        send(device, "auth/login", username="小明", password=PW)
        self.assertNotEqual(device.session.session_key, old)
        with self.captureOnCommitCallbacks(execute=True):
            res = send(device, "auth/password", current=PW, password=PW + "new")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(self.other.get("/api/session").json()["user"])
        self.assertEqual(send(device, "auth/login", username="小明", password=PW).status_code, 401)
        self.assertEqual(
            send(device, "auth/login", username="小明", password=PW + "new").status_code, 200
        )
        self.assertEqual(send(device, "auth/logout").status_code, 200)
        self.assertIsNone(device.get("/api/session").json()["user"])

    def test_bootstrap_once(self):
        self.admin.delete()
        with patch("sys.stdin", StringIO(PW)):
            call_command("initadmin", "Alice", password_stdin=True, stdout=StringIO())
        self.assertTrue(User.objects.get(username="alice").is_staff)
        with self.assertRaises(CommandError):
            call_command("initadmin", "admin")
