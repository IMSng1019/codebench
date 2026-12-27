"""Trusted operator only. Consistent SQLite copies, including database-backed images.

Backups are independent from the user's portable archive. They contain password
hashes and private material, so they belong on restricted, encrypted storage.
"""

import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from django.core.management.base import CommandError

FORMAT = "codebench-site-1"
REQUIRED = {
    "auth_user",
    "django_migrations",
    "core_snapshot",
    "core_statement",
    "core_illustration",
    "core_attempt",
    "core_reward",
    "runs_run",
    "tutor_usage",
    "tutor_memory",
}


def _sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _check(db):
    db.execute("PRAGMA trusted_schema=OFF")
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if not REQUIRED.issubset(names):
        raise CommandError("备份缺少必要的数据表，请使用对应版本的恢复工具。")
    if (
        db.execute("PRAGMA integrity_check").fetchone() != ("ok",)
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise CommandError("数据库完整性或外键检查未通过。")
    return {k: db.execute("SELECT COUNT(*) FROM " + k).fetchone()[0] for k in sorted(REQUIRED)}


def _sanitize(db):
    # A recovered installation starts with no authenticated devices or pending
    # commands. The accounting reservation survives a missing provider result.
    db.execute("PRAGMA secure_delete=ON")
    with db:
        for name in (
            "django_session",
            "core_device",
            "core_credential",
            "core_loginbucket",
            "runs_workerpulse",
        ):
            db.execute("DELETE FROM " + name)
        db.execute(
            "UPDATE runs_run SET state='cancelled', verdict='CANCELLED', "
            "message='备份恢复未重启旧任务', finished_at=CURRENT_TIMESTAMP "
            "WHERE state IN ('queued','compiling','running','cancelling')"
        )
        db.execute(
            "UPDATE tutor_usage SET status='interrupted',finished=CURRENT_TIMESTAMP WHERE status='running'"
        )
    db.execute("VACUUM")


def _open_existing(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)


def _write_new(path, contents):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(contents)
        out.flush()
        os.fsync(out.fileno())


def backup(source: Path, directory: Path):
    """Use a fresh, timestamped directory. Never mutate the live database."""
    source = source.resolve()
    if not source.is_file():
        raise CommandError("没有找到本站数据库。")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = Path(
        tempfile.mkdtemp(
            prefix="codebench-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-"), dir=directory
        )
    )
    path = target / "site.sqlite3"
    try:
        with closing(_open_existing(source)) as src, closing(sqlite3.connect(path)) as dest:
            src.backup(dest, pages=1024, sleep=0.05)
            os.chmod(path, 0o600)
            _check(dest)
            _sanitize(dest)
            counts = _check(dest)
        meta = {
            "format": FORMAT,
            "created": datetime.now(UTC).isoformat(),
            "counts": counts,
            "sha256": _sha(path),
            "bytes": path.stat().st_size,
        }
        _write_new(
            target / "manifest.json",
            json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        )
        return target
    except (sqlite3.Error, OSError) as exc:
        raise CommandError("未完成备份，请检查空间、权限和数据库。没有清单的目录不可恢复。") from exc


def verify_backup(directory: Path):
    path = directory / "site.sqlite3"
    manifest = directory / "manifest.json"
    try:
        if path.is_symlink() or manifest.is_symlink() or manifest.stat().st_size > 16384:
            raise CommandError("备份文件必须是普通文件。")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if (
            data["format"] != FORMAT
            or data["bytes"] != path.stat().st_size
            or not hmac.compare_digest(data["sha256"], _sha(path))
        ):
            raise CommandError("备份摘要或格式不匹配。")
        with closing(_open_existing(path)) as db:
            if _check(db) != data["counts"]:
                raise CommandError("备份记录数量与清单不一致。")
        return data
    except (KeyError, TypeError, ValueError, OSError, sqlite3.Error) as exc:
        raise CommandError("无法验证备份，请检查清单和数据库。") from exc


def restore(directory: Path, destination: Path):
    counts = verify_backup(directory)["counts"]
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = destination / "codebench.sqlite3"
    if path.exists() or any(destination.glob("codebench.sqlite3-*")):
        raise CommandError("目标已有数据库或日志。请恢复到全新的数据目录，不会覆盖现有进度。")
    # Stage on the same filesystem and publish by exclusive hardlink. No partial
    # database becomes visible to a concurrent startup, and no clobber is possible.
    try:
        with tempfile.TemporaryDirectory(dir=destination, prefix="restore-") as temp:
            staging = Path(temp) / "restore.sqlite3"
            with (
                closing(_open_existing(directory / "site.sqlite3")) as src,
                closing(sqlite3.connect(staging)) as dest,
            ):
                src.backup(dest)
                if _check(dest) != counts:
                    raise CommandError("还原内容不一致。")
            os.chmod(staging, 0o600)
            os.link(staging, path)
    except (OSError, sqlite3.Error) as exc:
        raise CommandError("无法还原。请确认目标文件系统有足够空间、支持硬链接且没有同名库。") from exc
    return path
