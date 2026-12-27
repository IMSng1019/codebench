import json

from core.http import Error
from core.models import Attempt, Snapshot
from tutor.models import Edit, Turn
from tutor.patching import edits, locate, replace

from .support import CODE, FIXED, TutorCase, get, post


class PatchTests(TutorCase):
    def proposal(self):
        turn = self.turn(snapshotId=self.snapshot.pk, files=["main.cpp"])
        path = f"turns/{turn}"
        params = {"snapshotId": self.snapshot.pk, "selected": [1]}
        reply = post(self.client, path, action="preview", **params)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(reply.json()["files"], {"main.cpp": FIXED})
        return path, {**params, "ticket": reply.json()["ticket"], "confirmed": True}

    def test_selected_change_copy_apply_and_undo(self):
        path, params = self.proposal()
        self.assertEqual(Snapshot.objects.count(), 1)
        self.assertEqual(post(self.other, path, action="apply", **params).status_code, 404)
        r = post(self.client, path, action="copy", **params)
        self.assertEqual(r.status_code, 200, r.content)
        duplicate = Snapshot.objects.get(pk=r.json()["snapshotId"])
        self.assertEqual(duplicate.files["main.cpp"], FIXED)
        self.assertNotEqual(duplicate.workspace_id, self.workspace.pk)
        self.workspace.refresh_from_db()
        self.assertEqual(self.workspace.head, 1)
        r = post(self.client, path, action="apply", **params)
        self.assertEqual(r.status_code, 200, r.content)
        current = Snapshot.objects.get(pk=r.json()["snapshotId"])
        self.assertEqual(current.version, 2)
        self.assertEqual(current.files, self.snapshot.files | {"main.cpp": FIXED})
        self.assertEqual(Attempt.objects.get().help_level, 7)
        self.assertEqual(post(self.client, path, action="apply", **params).status_code, 409)
        edit = Edit.objects.get()
        r = post(self.client, path, action="undo", edit=edit.pk, confirmed=True)
        self.assertEqual(r.status_code, 200, r.content)
        reverted = Snapshot.objects.get(pk=r.json()["snapshotId"])
        self.assertEqual(reverted.files, self.snapshot.files)
        self.assertEqual(reverted.version, 3)
        self.assertEqual(
            post(self.client, path, action="undo", edit=edit.pk, confirmed=True).status_code, 404
        )

    def test_patching_needs_exact_preview_and_explicit_confirmation(self):
        path, params = self.proposal()
        denied = post(self.client, path, action="apply", **(params | {"confirmed": False}))
        self.assertEqual(denied.status_code, 400)
        stale = post(self.client, path, action="apply", **(params | {"ticket": "invalid-token"}))
        self.assertEqual(stale.status_code, 409)
        self.workspace.head += 1
        self.workspace.save()
        self.assertEqual(post(self.client, path, action="apply", **params).status_code, 409)
        self.assertEqual(Snapshot.objects.count(), 1)

    def test_only_exact_authorized_nonoverlapping_changes(self):
        files = {"main.cpp": CODE, "common.hpp": "int x=0;\n"}
        first = {"file": "main.cpp", "line": 10, "old": "s[r] - s[l-1]", "new": "s[r] - s[l]"}
        second = {"file": "common.hpp", "line": 1, "old": "int x=0;", "new": "int x=2;"}
        a, b = locate(first, files), locate(second, files)
        self.assertEqual(replace(files, [a, b], [2])["main.cpp"], CODE)
        self.assertEqual(
            replace(files, [a, b], [1, 2]), {"main.cpp": FIXED, "common.hpp": "int x=2;\n"}
        )
        self.assertIsNone(locate(first | {"line": 9}, files))
        self.assertIsNone(locate(first | {"file": "other.cpp"}, files))
        self.assertIsNone(locate(first | {"old": "s["}, files))
        overlap = locate(first | {"old": "s[l-1]", "new": "s[l]"}, files)
        with self.assertRaises(Error):
            replace(files, [a, overlap], [1, 2])
        for invalid in ([-1], [2], [1, 1], [], ["1"], [True]):
            with self.assertRaises(Error):
                replace(files, [a], invalid)

    def test_missing_file_only_shows_suggestion(self):
        self.turn()
        data = get(self.client, f"threads/{self.thread.pk}").json()["turns"][0]
        self.assertEqual(data["changes"], [])
        self.assertEqual(data["rejected"], 1)
        self.assertIsNone(Turn.objects.get().snapshot)

    def test_malformed_structured_advice_ignored(self):
        for value in ("not json", '{"new":["bad"]}', json.dumps({"file": "../other"})):
            body = f"```cb-patch\n{value}\n```"
            self.assertEqual(edits(body, {"main.cpp": CODE})[0], [])
