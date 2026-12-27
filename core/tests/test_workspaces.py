import base64
import io
import stat
import zipfile
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, TransactionTestCase

from core.http import Error
from core.models import Snapshot, Workspace
from core.policy import apply_files, record_result
from core.workspaces import read_archive

from .test_auth import send
from .test_concurrency import race


def opened(client, **extra):
    response = send(client, "workspaces/open", ref="library", **extra)
    assert response.status_code == 200, response.content
    return response.json()["snapshot"]


class Workspaces(TestCase):
    def test_recover_one_directory_keep_unrelated_edits_and_targets(self):
        original = opened(self.client)
        original["files"].update({"lib/tool.hpp": "A", "lib/types.hpp": "B"})
        one = send(self.client, "workspaces/save", **original).json()
        latest = opened(self.client)
        latest["files"] = {"main.cpp": "new draft"}
        two = send(self.client, "workspaces/save", **latest).json()
        response = send(
            self.client,
            "workspaces/restore",
            snapshot=one["id"],
            workspace=original["workspace"],
            version=two["version"],
            paths=["lib"],
        )
        self.assertEqual(response.status_code, 200)
        after = response.json()
        self.assertEqual(
            after["files"], {"main.cpp": "new draft", "lib/tool.hpp": "A", "lib/types.hpp": "B"}
        )
        self.assertEqual(after["targets"], original["targets"])
        self.assertEqual(
            send(
                self.client,
                "workspaces/restore",
                snapshot=one["id"],
                workspace=original["workspace"],
                version=after["version"],
                paths=["../"],
            ).status_code,
            400,
        )

    def test_pass_badge_belongs_to_a_snapshot(self):
        original = opened(self.client)
        snapshot = Snapshot.objects.get(pk=original["id"])
        record_result(self.user, snapshot, "aaa", True, [])
        self.assertTrue(send(self.client, "workspaces/open", ref="library").json()["verified"])
        original["files"]["main.cpp"] = "int main() { return 1; }"
        self.assertEqual(send(self.client, "workspaces/save", **original).status_code, 200)
        self.assertFalse(send(self.client, "workspaces/open", ref="library").json()["verified"])
        self.assertEqual(snapshot.attempt.pk, opened(self.client)["attempt"])
        record_result(self.user, Snapshot.objects.get(pk=opened(self.client)["id"]), "bbb", True, [])
        self.assertTrue(send(self.client, "workspaces/open", ref="library").json()["verified"])

    def setUp(self):
        self.user = User.objects.create_user("user")
        self.client.force_login(self.user)
        self.other = Client()
        self.other.force_login(User.objects.create_user("admin", is_staff=True))

    def test_position_only_updates_are_private_and_never_touch_source(self):
        draft = opened(self.client)
        pos = {
            "active": "main.cpp",
            "tabs": ["main.cpp", "other.hpp"],
            "positions": {"main.cpp": {"line": 4, "column": 3, "scroll": 72, "left": 0}},
        }
        params = {"workspace": draft["workspace"], "version": draft["version"], "view": pos}
        self.assertEqual(send(self.other, "workspaces/view", **params).status_code, 404)
        self.assertTrue(send(self.client, "workspaces/view", **params).json()["updated"])
        seen = opened(self.client)
        self.assertEqual(seen["files"], draft["files"])
        self.assertEqual(seen["view"]["tabs"], ["main.cpp"])
        self.assertEqual(seen["view"]["positions"]["main.cpp"]["line"], 4)
        self.assertEqual(seen["version"], 1)
        seen["files"]["main.cpp"] = "new"
        self.assertEqual(send(self.client, "workspaces/save", **seen).status_code, 200)
        self.assertFalse(send(self.client, "workspaces/view", **params).json()["updated"])

    def test_last_opened_language_without_edits_is_remembered(self):
        with patch("core.workspaces.languages", return_value=["cpp17", "python3"]):
            one = opened(self.client, language="cpp17")
            opened(self.client, language="python3")
            self.assertEqual(opened(self.client)["language"], "python3")
            opened(self.client, language="cpp17")
            self.assertEqual(opened(self.client)["workspace"], one["workspace"])

    def test_multifile_cas_history_and_permissions(self):
        original = opened(self.client)
        self.assertEqual(len(original["cases"]), 2)
        original["files"].update(
            {"main.cpp": '#include "inc/a.hpp"', "inc/a.hpp": "int a=7;", "brute.cpp": "int main() {}"}
        )
        original["targets"][0]["sources"].append("inc/a.hpp")
        original["targets"].append(
            {
                "id": "slow",
                "entry": "brute.cpp",
                "language": "cpp17",
                "role": "brute",
                "sources": ["brute.cpp"],
            }
        )
        self.assertEqual(send(self.client, "workspaces/save", **original).json()["version"], 2)
        self.assertEqual(send(self.client, "workspaces/save", **original).status_code, 409)
        after = opened(self.client)
        self.assertEqual(after["files"], original["files"])
        self.assertNotEqual(opened(self.other)["files"], original["files"])
        self.assertEqual(send(self.other, "workspaces/save", **original).status_code, 404)
        for path in [
            f"snapshots/{after['id']}",
            f"snapshots/{after['id']}/zip",
            f"workspaces/{after['workspace']}/versions",
        ]:
            self.assertEqual(self.other.get("/api/" + path).status_code, 404)
        restored = send(
            self.client,
            "workspaces/restore",
            workspace=after["workspace"],
            snapshot=original["id"],
            version=2,
        ).json()
        self.assertEqual(restored["version"], 3)
        self.assertNotIn("brute.cpp", restored["files"])
        archive = self.client.get(f"/api/snapshots/{after['id']}/zip")
        self.assertEqual(
            read_archive(base64.b64encode(archive.content).decode())["files"], after["files"]
        )

    def test_projects_do_not_overwrite_main(self):
        original = opened(self.client)
        example = opened(self.client, example=True)
        self.assertNotEqual(original["files"], example["files"])
        self.assertNotEqual(original["workspace"], example["workspace"])
        lab = opened(self.client, lab="multi")
        self.assertIn("brute.cpp", lab["files"])
        self.assertEqual(opened(self.client)["id"], original["id"])
        self.assertEqual(
            send(self.client, "workspaces/open", ref="cooling", example=True).status_code, 400
        )
        self.assertEqual(
            send(self.client, "workspaces/open", ref="library", language="python3").status_code, 409
        )
        with patch("core.workspaces.languages", return_value=["cpp17", "python3"]):
            self.assertIn("main.py", opened(self.client, language="python3")["files"])
            self.assertEqual(opened(self.client, language="cpp17")["files"], original["files"])

    def test_authorized_edit_rejects_stale_and_cross_user(self):
        base = Snapshot.objects.get(pk=opened(self.client)["id"])
        changed = {"main.cpp": "int main() {}"}
        updated = apply_files(self.user, base, changed, copy=True)
        self.assertNotEqual(updated.workspace_id, base.workspace_id)
        with self.assertRaises(Workspace.DoesNotExist):
            apply_files(User.objects.get(username="admin"), base, changed)
        edited = apply_files(self.user, base, changed)
        self.assertEqual(edited.version, 2)
        with self.assertRaises(Error):
            apply_files(self.user, base, changed)
        self.assertEqual(Snapshot.objects.get(pk=base.pk).files, base.files)

    def test_bad_paths_and_overflow(self):
        source = opened(self.client)
        for path in [
            "../x.cpp",
            "/a.cpp",
            "C:\\x.cpp",
            "A/../../../main.cpp",
            "CON.cpp",
            "x.link",
            "a.py/../x.cpp",
            "MAIN.cpp",
            "nul .cpp",
            "x\x00.cpp",
        ]:
            source["files"][path] = "bad"
            self.assertEqual(send(self.client, "workspaces/save", **source).status_code, 400, path)
            del source["files"][path]
        source["files"]["main.cpp"] = "x" * 524289
        self.assertEqual(send(self.client, "workspaces/save", **source).status_code, 400)
        source["files"] = {str(i) + ".cpp": "" for i in range(129)}
        self.assertEqual(send(self.client, "workspaces/save", **source).status_code, 400)

    def test_no_archive_symlinks_or_aliases(self):
        target = zipfile.ZipInfo("evil.cpp")
        target.create_system = 3
        target.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in [target, "../x.cpp", "C:/file.cpp", "a/b.exe"]:
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr(name, b"bad")
            with self.assertRaises(Error):
                read_archive(base64.b64encode(archive.getvalue()).decode())


class SaveRace(TransactionTestCase):
    def test_only_one_writer(self):
        user = User.objects.create_user("owner")
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(user)
        drafts = [opened(c) for c in clients]

        def save(i):
            drafts[i]["files"]["main.cpp"] = str(i)
            return send(clients[i], "workspaces/save", **drafts[i]).status_code

        self.assertEqual(sorted(race(save)), [200, 409])
        self.assertEqual(Snapshot.objects.count(), 2)
