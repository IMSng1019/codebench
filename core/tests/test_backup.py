import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import CommandError
from django.test import TransactionTestCase

from core.backup import backup, restore, verify_backup
from core.models import Credential, Device, Illustration, Notebook

from .test_auth import send
from .test_workspaces import opened


class Recovery(TransactionTestCase):
    def test_restore_data_without_reviving_credentials(self):
        user = User.objects.create_user("student", is_staff=True)
        self.client.force_login(user)
        snap = opened(self.client)
        send(self.client, "admin/manage", action="invite")
        Notebook.objects.create(user=user, category="note", title="备份核对", body="检查第一项")
        Illustration.objects.create(user=user, data=b"protected-image", digest="d" * 64)
        send(self.client, "problems/create", rawId="P8218")
        send(
            self.client,
            "problems/statement",
            ref="P8218",
            revision=0,
            original="私有原文",
            content={"statement": "编辑的版本"},
        )
        send(
            self.client, "attempts/finish", id=snap["attempt"], cause="overflow", reflection="先估总和"
        )
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            folder = backup(Path(settings.DATABASES["default"]["NAME"]), base)
            output = restore(folder, base / "local")
            self.assertEqual(Device.objects.count(), 1)
            self.assertEqual(Credential.objects.count(), 1)
            with closing(sqlite3.connect(output)) as db:
                for table in ["django_session", "core_device", "core_credential"]:
                    self.assertEqual(db.execute("select count(*) from " + table).fetchone()[0], 0)
                self.assertIn("main.cpp", db.execute("select files from core_snapshot").fetchone()[0])
                self.assertEqual(
                    db.execute("select data from core_illustration").fetchone()[0], b"protected-image"
                )
                self.assertEqual(
                    db.execute("select body from core_notebook").fetchone()[0], "检查第一项"
                )
                self.assertEqual(
                    db.execute("select original from core_statement").fetchone()[0], "私有原文"
                )
                self.assertEqual(
                    db.execute("select reflection from core_attempt").fetchone()[0], "先估总和"
                )
            with self.assertRaises(CommandError):
                restore(folder, base / "local")
            with (folder / "site.sqlite3").open("ab") as file:
                file.write(b"changed")
            with self.assertRaises(CommandError):
                verify_backup(folder)
