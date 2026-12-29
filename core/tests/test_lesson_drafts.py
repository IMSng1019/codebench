"""Only the current account can restore or replace an in-progress example."""

from django.contrib.auth.models import User
from django.test import Client, TestCase, TransactionTestCase

from core.models import Evidence, Reward

from .test_auth import send
from .test_concurrency import race

PREFIX = {"left": 1, "right": 3, "pos": 2}
BINARY = {"target": 3, "last": True, "pos": 2}


def save(client, ref="prefix", **data):
    fields = {"step": 0, "prediction": "手算答案是 6", "revision": 0}
    return send(client, "lesson/step", ref=ref, **{**fields, **data})


class LessonDraftTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("alex")
        self.client.force_login(self.owner)
        self.peer = Client()
        self.peer.force_login(User.objects.create_user("staff", is_staff=True))

    def test_examples_resume_without_changing_checks_or_exposing_text(self):
        for key, demo in (("prefix", PREFIX), ("binary", BINARY)):
            start = send(self.client, "lesson", ref=key).json()
            self.assertEqual(start["progressRevision"], 0)
            data = save(self.client, key, demo=demo, section="demo").json()
            self.assertEqual(data["revision"], 1)
            got = send(self.client, "lesson", ref=key).json()
            self.assertEqual(got["progress"]["demo"], demo)
            self.assertEqual(got["progress"]["section"], "demo")
            self.assertEqual(got["progress"]["prediction"], "手算答案是 6")
            self.assertFalse(got["completed"])
            self.assertEqual(save(self.peer, key, demo=demo).status_code, 404)
            self.assertEqual(send(self.peer, "lesson", ref=key).json()["progress"], {})
            self.assertNotIn(
                "手算答案是 6", self.client.get("/api/dashboard?compact=1").content.decode()
            )
        self.assertFalse(Reward.objects.exists())

    def test_existing_content_version_is_not_the_edit_revision(self):
        row = Evidence.objects.create(
            user=self.owner,
            key="visit:prefix",
            kind="visit",
            ref="prefix",
            version=7,
            detail={"step": 1, "prediction": "旧稿"},
        )
        got = send(self.client, "lesson", ref="prefix").json()
        self.assertEqual(got["progressRevision"], 0)
        self.assertEqual(got["progress"], row.detail)
        self.assertEqual(save(self.client, step=1).status_code, 200)
        stale = send(self.client, "lesson/step", ref="prefix", step=0, prediction="旧标签尝试覆盖")
        self.assertEqual(stale.status_code, 409)
        row.refresh_from_db()
        self.assertEqual(row.version, 7)
        self.assertEqual(row.detail["prediction"], "手算答案是 6")

    def test_stale_edit_rejected_and_retried_payload_does_not_advance_version(self):
        send(self.client, "lesson", ref="prefix")
        for _ in range(2):
            self.assertEqual(save(self.client, demo=PREFIX).json()["revision"], 1)
        stale = save(self.client, prediction="不一样")
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["code"], "stale")
        self.assertNotIn("手算答案", stale.content.decode())
        new = save(self.client, revision=1, prediction="更新", section="proof")
        self.assertEqual(new.json()["revision"], 2)
        latest = send(self.client, "lesson", ref="prefix", remember=False).json()
        self.assertEqual(latest["progress"]["prediction"], "更新")
        self.assertEqual(latest["progressRevision"], 2)

    def test_invalid_or_cross_lesson_states_leave_draft_intact(self):
        for key in ("prefix", "binary", "io"):
            send(self.client, "lesson", ref=key)
        for key, patch in (
            ("prefix", {"demo": {"left": 4, "right": 1, "pos": 0}}),
            ("prefix", {"demo": {**PREFIX, "pos": 5}}),
            ("prefix", {"demo": {**PREFIX, "left": 0}}),
            ("prefix", {"demo": {**PREFIX, "extra": 1}}),
            ("prefix", {"demo": BINARY}),
            ("prefix", {"demo": []}),
            ("binary", {"demo": {**BINARY, "last": 1}}),
            ("binary", {"demo": {**BINARY, "pos": 4}}),
            ("binary", {"demo": {**BINARY, "target": -1}}),
            ("io", {"demo": PREFIX}),
            ("io", {"section": "demo"}),
            ("io", {"section": "no-such-section"}),
            ("io", {"revision": False}),
            ("io", {"prediction": "x" * 1001}),
        ):
            with self.subTest(patch=patch):
                self.assertEqual(save(self.client, key, **patch).status_code, 400)
        self.assertFalse(Evidence.objects.filter(user=self.owner).exclude(detail={}).exists())

    def test_formal_or_independent_sessions_keep_drafts_closed(self):
        for client in (self.client, self.peer):
            send(client, "lesson", ref="prefix")
        send(self.client, "check", ref="cooling", action="begin")
        send(self.peer, "contests/start", name="校赛", problems=["library"], mode="formal")
        for client in (self.client, self.peer):
            self.assertEqual(save(client).status_code, 403)
            self.assertEqual(send(client, "lesson", ref="prefix", remember=False).status_code, 403)


class LessonDraftRace(TransactionTestCase):
    def test_two_tabs_with_different_text_cannot_both_win(self):
        owner = User.objects.create_user("same")
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(owner)
            send(client, "lesson", ref="prefix")
        codes = race(lambda i: save(clients[i], prediction=str(i)).status_code)
        self.assertEqual(sorted(codes), [200, 409])
        self.assertEqual(
            send(clients[0], "lesson", ref="prefix").json()["progress"]["prediction"],
            str(codes.index(200)),
        )
