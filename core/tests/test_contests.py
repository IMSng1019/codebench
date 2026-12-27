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
