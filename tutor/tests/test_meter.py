import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

from django.contrib.auth.models import User
from django.db import connections, transaction
from django.test import Client, TransactionTestCase
from django.utils import timezone

from core.http import Error
from core.models import Audit
from tutor import meter
from tutor.models import Grant, Model, Thread, Turn, Usage

from .support import BASE, CODE, KEY, TutorCase, decoded, get, grant_model, post, provider


class AdministrationTests(TutorCase):
    def test_member_cannot_edit_model_or_grants(self):
        self.assertEqual(get(self.client, "admin").status_code, 403)
        for path in ("site", "grant", "model", "probe"):
            self.assertEqual(post(self.client, "admin/" + path, user=self.user.pk).status_code, 403)
        self.assertEqual(get(Client(), "admin").status_code, 401)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin_user)
        self.assertEqual(post(csrf, "admin/site", daily_requests=3).status_code, 403)

    def test_only_model_metadata_visible(self):
        self.turn(snapshotId=self.snapshot.pk, files=["main.cpp"])
        admin = get(self.admin, "admin").json()
        personal = post(self.client, "options", scope="lesson", subject="prefix").json()
        self.assertEqual(admin["used"]["monthly_requests"], 1)
        self.assertEqual(admin["used"]["monthly_tokens"], 137)
        self.assertEqual(admin["breakdown"][0]["user_id"], self.user.pk)
        self.assertEqual(personal["quota"]["used"]["estimated"], 0)
        self.assertNotIn("PUBLIC", str(personal))
        self.assertNotIn(BASE, str(personal))
        self.assertNotIn("错在哪了", str(admin))
        self.assertNotIn(CODE, str(admin))
        logs = list(Audit.objects.values_list("detail", flat=True))
        self.assertNotIn(KEY, str(personal) + str(admin) + str(logs))
        self.assertNotIn("错在哪了", str(logs))
        self.assertNotIn("s[l-1]", str(logs))
        self.assertEqual(get(self.admin, f"threads/{self.thread.pk}").status_code, 404)

    def test_grant_and_switches(self):
        other = Thread.objects.create(
            user=self.other_user, scope="lesson", subject="prefix", title="私有课"
        )
        request = dict(thread=other.pk, mode="full", model=self.model.pk)
        self.assertEqual(post(self.other, "preview", **request).status_code, 403)
        r = post(
            self.admin,
            "admin/grant",
            user=self.other_user.pk,
            enabled=True,
            models=[self.model.pk],
            daily_requests=3,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Grant.objects.get(user=self.other_user).daily_requests, 3)
        ticket = post(self.other, "preview", **request).json()["ticket"]
        post(self.admin, "admin/grant", user=self.other_user.pk, enabled=False)
        self.assertEqual(post(self.other, "send", ticket=ticket, **request).status_code, 403)
        self.assertFalse(Usage.objects.exists())

    def test_changing_host_and_model_revokes_permissions(self):
        data = get(self.admin, "admin").json()["models"][0]
        self.assertEqual(
            post(self.admin, "admin/model", **(data | {"apiKey": "secret"})).status_code, 400
        )
        self.assertEqual(
            post(self.admin, "admin/model", **(data | {"baseURL": "http://127.0.0.1"})).status_code, 400
        )
        self.assertEqual(
            post(self.admin, "admin/model", **(data | {"baseURL": BASE + "/new"})).status_code, 400
        )
        r = post(self.admin, "admin/model", **(data | {"name": "alternate"}))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["reset"])
        self.assertFalse(self.grant.allowed.exists())
        self.assertEqual(post(self.admin, "admin/model", **data).status_code, 409)

    def test_admin_probes_use_only_public_material_and_site_budget(self):
        data = get(self.admin, "admin").json()["models"][0]
        args = dict(
            model=data["id"], updated=data["updated"], purpose="probe", requestId=str(uuid.uuid4())
        )
        self.assertEqual(post(self.admin, "admin/probe", **args).status_code, 400)
        post(self.admin, "admin/site", daily_requests=1)
        with provider("OK", 10) as observed:
            r = post(self.admin, "admin/probe", confirmed=True, **args)
            self.assertEqual(r.status_code, 200, r.content)
            self.assertEqual(r.json()["answer"], "OK")
            self.assertEqual(observed[0]["max_tokens"], 64)
            self.assertNotIn(self.user.username, str(observed))
            self.assertNotIn("s[r]", str(observed))
            self.assertEqual(post(self.admin, "admin/probe", confirmed=True, **args).status_code, 409)
            self.assertEqual(post(self.client, "send", **self.approved()).status_code, 429)
        self.assertFalse(Turn.objects.exists())
        self.assertEqual(Usage.objects.get().tokens, 10)

    def test_invalid_limit_and_per_user_token_budget(self):
        self.assertEqual(post(self.admin, "admin/site", concurrent=0).status_code, 400)
        self.grant.monthly_tokens = 32
        self.grant.save()
        response = post(self.client, "send", **self.approved())
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["code"], "monthly_tokens")
        self.assertFalse(Usage.objects.exists())

    def test_request_limit_and_duplicate_no_dispatch(self):
        self.grant.daily_requests = 1
        self.grant.save()
        data = self.approved(useHistory=False)
        with provider("收到并准备讲解", 9) as observed:
            decoded(post(self.client, "send", **data))
            self.assertEqual(post(self.client, "send", **data).status_code, 409)
            self.assertEqual(post(self.client, "send", **self.approved()).status_code, 429)
            self.assertEqual(len(observed), 1)
        self.thread.delete()
        self.assertEqual(Usage.objects.count(), 1)
        self.assertEqual(Usage.objects.get().tokens, 9)

    def test_stale_run_expires_conservatively(self):
        usage = meter.reserve(self.user, self.model, uuid.uuid4(), 100)
        with self.assertRaisesRegex(Error, "其他请求"):
            meter.reserve(self.user, self.model, uuid.uuid4(), 80)
        Usage.objects.filter(pk=usage.pk).update(deadline=timezone.now() - timedelta(seconds=1))
        meter.reserve(self.user, self.model, uuid.uuid4(), 80)
        usage.refresh_from_db()
        self.assertEqual((usage.status, usage.tokens, usage.estimated), ("timeout", 100, True))

    def test_timezone_boundary_and_throttle(self):
        local = timezone.get_current_timezone()
        midnight = datetime(2026, 12, 31, 23, 59, 59, tzinfo=local)
        usage = meter.reserve(self.user, self.model, uuid.uuid4(), 100)
        with transaction.atomic():
            meter.settle(usage, "done", 11)
        Usage.objects.filter(pk=usage.pk).update(started=midnight)
        stats = meter.stats(Usage.objects, midnight + timedelta(seconds=2))
        self.assertEqual(stats["per_minute"], 1)
        self.assertEqual(stats["monthly_tokens"], 0)
        self.assertEqual(stats["daily_requests"], 0)


class ConcurrentReservations(TransactionTestCase):
    def test_simultaneous_reservations_serialize_per_user_and_site(self):
        owner = User.objects.create_user("sample-a")
        other = User.objects.create_user("sample-b")
        model, grant = grant_model(owner)
        grant.daily_tokens, grant.concurrent = 100, 5
        grant.save()
        other_grant = Grant.objects.create(user=other, enabled=True, concurrent=5)
        other_grant.allowed.add(model)
        site = meter.site_limits()
        site.daily_tokens = 200
        site.save()
        gate = Barrier(6)

        def send(index):
            try:
                user = User.objects.get(pk=owner.pk if index % 2 else other.pk)
                target = Model.objects.get(pk=model.pk)
                gate.wait(timeout=10)
                meter.reserve(user, target, uuid.uuid4(), 100)
                return 200
            except Error as exc:
                return exc.status
            finally:
                connections.close_all()

        with ThreadPoolExecutor(6) as workers:
            statuses = list(workers.map(send, range(6)))
        self.assertEqual(sorted(statuses), [200, 200, 429, 429, 429, 429])
        self.assertEqual(Usage.objects.count(), 2)
        self.assertLessEqual(Usage.objects.filter(user=owner).count(), 1)
