"""Signed, user-bound personal archives.

The browser receives readable UTF-8 JSON. Only data created by this site for the
same account can be merged. The file never supplies a model name, SQL expression,
runnable task, destination path, privilege, session or external navigation URL.
"""

import base64
import hashlib
import io
import json
import os
import re
import tempfile
import uuid
from collections import defaultdict
from datetime import date, datetime

from django.conf import settings
from django.core import signing
from django.db import IntegrityError, transaction
from django.http import FileResponse
from django.utils import timezone
from PIL import Image

from runs import services as run_archive
from tutor import services as teacher_archive
from tutor.checks import SECRET
from tutor.models import Memory, Thread

from . import contests, personal, problems, workspaces
from .http import Error, api, audit, check_int, check_string, choice
from .models import (
    Attempt,
    Contest,
    ContestEvent,
    Evidence,
    Illustration,
    Notebook,
    PersonalProblem,
    Plan,
    Profile,
    Reward,
    Snapshot,
    Statement,
    Workspace,
)
from .policy import study_allowed

MAX_BYTES = 128 * 1024 * 1024
BUFFER = 64 * 1024
FORMAT = "CodeBench-1"
HEADER = b'{\n  "format": "' + FORMAT.encode("ascii") + b'",\n  "signature": "'
SEPARATOR = b'",\n  "data": '
FOOTER = b"\n}\n"

# Explicit allowlists. New database fields are private by default.
TABLES = {
    "problems": (PersonalProblem, "problem_id platform title skills revision updated_at"),
    "statements": (Statement, "problem_id version original content"),
    "contests": (Contest, "name mode problems rules board focus ends_at finished_at review"),
    "events": (ContestEvent, "contest_id problem_id kind minute detail"),
    "attempts": (
        Attempt,
        "problem_id content_version mode finished_at status help_level help_log verified_at "
        "verified_by answer failed_groups skill_ids dimensions cause method reflection elapsed breaks "
        "self_rating external revisited source",
    ),
    "workspaces": (Workspace, "problem_id contest_id slot language head updated_at view"),
    "snapshots": (
        Snapshot,
        "workspace_id attempt_id version language files targets cases folders reason",
    ),
    "evidence": (Evidence, "key kind ref version attempt_id snapshot_id detail"),
    "rewards": (Reward, "event rule rule_version ref amount attempt_id valid"),
    "plans": (Plan, "ref kind intent pinned postponed_until done reason"),
    "notebook": (
        Notebook,
        "category title body problem_id lesson snapshot_id template_id language updated_at version",
    ),
}
LINKS = {
    "statements": {"problem_id": "problems"},
    "events": {"contest_id": "contests"},
    "workspaces": {"contest_id": "contests"},
    "snapshots": {"workspace_id": "workspaces", "attempt_id": "attempts"},
    "evidence": {"attempt_id": "attempts", "snapshot_id": "snapshots"},
    "rewards": {"attempt_id": "attempts"},
    "notebook": {"snapshot_id": "snapshots", "template_id": "notebook"},
}
PROFILE_FIELDS = ("goal", "focus", "language", "intervals", "minutes", "prefs", "last_kind", "last_ref")
DATE_FIELDS = {"created_at", "updated_at", "finished_at", "verified_at", "ends_at"}
LABELS = {
    "profile": "个人设置",
    "problems": "私人题目",
    "statements": "题面版本",
    "images": "私人插图",
    "contests": "比赛",
    "events": "比赛时间轴",
    "attempts": "练习与复盘",
    "workspaces": "工作区",
    "snapshots": "文件快照与自测",
    "evidence": "学习证据",
    "rewards": "成长明细",
    "plans": "个人计划",
    "notebook": "笔记与模板",
    "runs": "反例与模板验证",
    "tutor": "AI 会话与记忆",
}


def _check(condition, message="归档结构无效，未进行合并。"):
    if not condition:
        raise Error(message, 400, "archive")


def _iso(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    raise TypeError("unsupported archive value")


def _digest(obj):
    payload = json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, default=_iso, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _salt(user):
    return f"codebench.archive.v1.{user.pk}.{user.date_joined.isoformat()}"


def _keys(table):
    return ("id", "created_at", *TABLES[table][1].split())


def _check_relations(data):
    ids = {}
    for table in TABLES:
        records = data[table]
        _check(isinstance(records, list))
        columns = set(_keys(table))
        ids[table] = set()
        for record in records:
            if table == "plans" and isinstance(record, dict):
                record.setdefault("intent", "")
            _check(isinstance(record, dict) and set(record) == columns)
            key = check_int(record["id"])
            _check(key not in ids[table])
            ids[table].add(key)
    for table, links in LINKS.items():
        for record in data[table]:
            for name, related in links.items():
                key = record[name]
                _check(key is None or key in ids[related], "归档中有不属于本人的引用，无法安全合并。")


def _portable(user, chats, memories):
    profile = Profile.objects.filter(user=user).values(*PROFILE_FIELDS).first()
    data = {
        "created": timezone.now(),
        "profile": profile,
        "tutor": teacher_archive.export_data(user, chats=chats, memories=memories),
        "runs": run_archive.export_data(user),
    }
    total = 0
    blobs = {}
    for table, (model, _) in TABLES.items():
        records = data[table] = []
        for row in (
            model.objects.filter(user=user).order_by("pk").values(*_keys(table)).iterator(chunk_size=32)
        ):
            if table == "snapshots":
                # Store identical file bodies only once, while retaining all historical file maps.
                names = {}
                for path, contents in row["files"].items():
                    raw = contents.encode()
                    digest = hashlib.sha256(raw).hexdigest()
                    if digest not in blobs:
                        total += len(raw)
                        blobs[digest] = contents
                    names[path] = digest
                row["files"] = names
            records.append(row)
            if total > MAX_BYTES:
                raise Error("个人档案超过 128 MiB。请联系管理员作服务器级备份。", 413)
    data["fileBodies"] = blobs
    _check_relations(data)
    if profile:
        owned = {row["id"] for row in data["workspaces"]}
        if "lastTabs" in profile["prefs"]:
            profile["prefs"]["lastTabs"] = [pk for pk in profile["prefs"]["lastTabs"] if pk in owned]

    _check_secrets(data)
    data["images"] = []
    for image in Illustration.objects.filter(user=user).order_by("id").iterator(chunk_size=4):
        total += len(image.data) * 4 // 3
        if total > MAX_BYTES:
            raise Error("个人档案超过 128 MiB。请联系管理员作服务器级备份。", 413)
        data["images"].append(
            {
                "id": str(image.pk),
                "created_at": image.created_at,
                "digest": image.digest,
                "png": base64.b64encode(bytes(image.data)).decode("ascii"),
            }
        )
    return data


def _check_secrets(data):
    # Reject at both boundaries. Do not rewrite source code or split a signed file.
    secrets = [
        settings.SECRET_KEY,
        *(
            v
            for k, v in os.environ.items()
            if k.startswith("CB_AI_") and k.endswith("_KEY") and len(v) >= 8
        ),
    ]
    for field, value in data.items():
        if field != "images":
            _reject_credentials(value, field, secrets)


def _reject_credentials(value, field, secrets):
    if isinstance(value, dict):
        for key, part in value.items():
            _reject_credentials(key, field, secrets)
            _reject_credentials(part, field, secrets)
    elif isinstance(value, list):
        for part in value:
            _reject_credentials(part, field, secrets)
    elif isinstance(value, str) and (
        SECRET.search(value) or any(secret and secret in value for secret in secrets)
    ):
        section = LABELS.get(field, "工作区文件" if field == "fileBodies" else "个人记录")
        raise Error(f"{section}含疑似凭据。本站已中止归档操作，未改写原文件。", 400, "secret")


def _make_download(user, data):
    signer = signing.Signer(salt=_salt(user))
    signature_size = len(signer.signature(""))
    disk = tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b")
    start = HEADER + b"0" * signature_size + SEPARATOR
    digest = hashlib.sha256()
    try:
        disk.write(start)
        encoder = json.JSONEncoder(
            ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2, default=_iso
        )
        for part in encoder.iterencode(data):
            raw = part.encode()
            if disk.tell() + len(raw) + len(FOOTER) > MAX_BYTES:
                raise Error("个人档案超过 128 MiB。可单独导出 AI 内容或请管理员作服务器级备份。", 413)
            digest.update(raw)
            disk.write(raw)
        disk.write(FOOTER)
        disk.seek(len(HEADER))
        disk.write(signer.signature(digest.hexdigest()).encode("ascii"))
        disk.seek(0)
        name = f"CodeBench-{timezone.localdate().isoformat()}.json"
        return FileResponse(disk, as_attachment=True, filename=name, content_type="application/json")
    except BaseException:
        disk.close()
        raise


@api("POST")
def export_archive(request):
    data = request.data
    _check(set(data) <= {"chats", "memories"})
    chats, memories = data.get("chats", False), data.get("memories", False)
    _check(type(chats) is bool and type(memories) is bool)
    with transaction.atomic():
        study_allowed(request.user)
        snapshot = _portable(request.user, chats, memories)
    response = _make_download(request.user, snapshot)
    audit(request.user, "archive.export", f"chats={int(chats)},memories={int(memories)}")
    return response


def _read_upload(request):
    """Authenticate raw bytes before parsing or interpreting any restored identifiers."""
    if request.content_type != "application/octet-stream" or request.headers.get("Content-Encoding"):
        raise Error("请上传未改写的 CodeBench JSON 文件。", 415)
    header = request.headers.get("Content-Length", "")
    if not header.isascii() or not header.isdigit() or len(header) > 12:
        raise Error("需要提供完整的文件长度。", 411)
    length = int(header)
    if length > MAX_BYTES:
        raise Error("归档文件上限为 128 MiB。", 413)
    signer = signing.Signer(salt=_salt(request.user))
    size = len(signer.signature(""))
    _check(request.read(len(HEADER)) == HEADER)
    signature = request.read(size)
    _check(re.fullmatch(rb"[a-zA-Z0-9_-]+", signature))
    _check(request.read(len(SEPARATOR)) == SEPARATOR)
    remaining = length - len(HEADER) - size - len(SEPARATOR) - len(FOOTER)
    _check(remaining > 0)
    digest = hashlib.sha256()
    with tempfile.SpooledTemporaryFile(max_size=1024 * 1024, mode="w+b") as stream:
        while remaining:
            part = request.read(min(BUFFER, remaining))
            _check(0 < len(part) <= remaining)
            digest.update(part)
            stream.write(part)
            remaining -= len(part)
        _check(request.read(len(FOOTER)) == FOOTER)
        try:
            signer.unsign(digest.hexdigest() + signer.sep + signature.decode("ascii"))
        except signing.BadSignature:
            raise Error(
                "文件已被修改、来自其他账号或来自其他站点。无法验证，未进行导入。", 403, "signature"
            ) from None
        stream.seek(0)
        try:
            data = json.load(stream)
        except (RecursionError, ValueError) as exc:
            raise Error("归档 JSON 无效。") from exc
    _check(
        isinstance(data, dict)
        and set(data) == {"profile", "images", "created", "runs", "tutor", "fileBodies", *TABLES}
    )
    _check_relations(data)
    _check_secrets(data)
    return data, digest.hexdigest()


def _datetime(value):
    if value is None:
        return None
    dt = datetime.fromisoformat(check_string(value, 48))
    _check(timezone.is_aware(dt))
    return dt


def _restore_dates(values):
    for name in DATE_FIELDS.intersection(values):
        values[name] = _datetime(values[name])
    if values.get("postponed_until"):
        values["postponed_until"] = date.fromisoformat(values["postponed_until"])


def _url_for(row):
    key = row["problem_id"]
    if row["platform"] in {"blank", "private", "lab"}:
        _check(re.fullmatch(r"(?:private|blank|lab:[a-zA-Z0-9_-]+):[0-9a-f]{32}", key))
        return ""
    identity = problems.identify(key)
    _check(identity["id"] == key and identity["platform"] == row["platform"])
    return identity["url"]


def _check_image(item):
    raw = base64.b64decode(check_string(item["png"], 4_000_000), validate=True)
    _check(len(raw) <= 3_000_000 and hashlib.sha256(raw).hexdigest() == item["digest"])
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as picture:
        _check(picture.width * picture.height <= 6_000_000 and max(picture.size) <= 6000)
        _check(not getattr(picture, "is_animated", False))
        picture.verify()
    return raw


def _pair_rows(source_keys, existing_keys):
    """Resolve ties inside immutable identity groups before any rows are inserted.

    Several timeline actions can share a clock tick. Prefer surviving IDs only
    within the same owned group, then pair by original insertion order after a
    restore renumbered the rows. Each existing record can match at most once.
    """
    incoming = defaultdict(list)
    existing = defaultdict(list)
    for pk, key in source_keys:
        incoming[key].append(pk)
    for pk, key in existing_keys:
        if key in incoming:
            existing[key].append(pk)
    pairs = {}
    for key, ids in incoming.items():
        local = existing[key]
        direct = set(ids).intersection(local)
        remaining = iter(pk for pk in local if pk not in direct)
        for pk in ids:
            pairs[pk] = pk if pk in direct else next(remaining, None)
    return pairs


def _event_key(contest, problem, created, kind):
    # A void is a state of an earlier verdict. The minute and result can also be
    # corrected, so none of these three editable fields identify a new submission.
    action = "verdict" if kind in ("verdict", "voided") else kind
    return contest, problem, created, action


class Merge:
    """One merge path for the rollback-only preview and the final transaction.

    Foreign keys are assigned from owned objects in this transaction. Original numeric
    IDs are used only as temporary lookup keys and are never inserted verbatim.
    """

    def __init__(self, user, data, restore_settings):
        self.user = user
        self.data = data
        self.restore_settings = restore_settings
        self.created = _datetime(data["created"])
        self.local = {name: {} for name in TABLES}
        self.sections = {
            key: {"title": name, "inserted": 0, "kept": 0, "conflicts": 0}
            for key, name in LABELS.items()
        }
        self.messages = []
        self.states = hashlib.sha256()

    def mark(self, group, key, description="", amount=1):
        self.sections[group][key] += amount
        if key == "conflicts" and len(self.messages) < 100 and description:
            self.messages.append(f"{LABELS[group]} · {description}")

    def fields(self, group, source, *, defer=()):
        values = {key: value for key, value in source.items() if key != "id"}
        _restore_dates(values)
        for field, target in LINKS.get(group, {}).items():
            if values[field] is not None:
                values[field] = None if field in defer else self.local[target][values[field]].pk
        return values

    def save(self, group, source, values, existing=None, *, description="", ignore=()):
        model = TABLES[group][0]
        if existing is None:
            row = model.objects.create(user=self.user, **values)
            if "updated_at" in values:
                row.updated_at = values["updated_at"]
                model.objects.filter(user=self.user, pk=row.pk).update(updated_at=row.updated_at)
            self.mark(group, "inserted")
        else:
            row = existing
            fields = {name: getattr(row, name) for name in values if name not in ignore}
            self.states.update(_digest(fields).encode())
            if any(value != values[name] for name, value in fields.items()):
                self.mark(
                    group,
                    "conflicts",
                    description or f"第 {source['id']} 条已有不同内容，保留站内记录。",
                )
            else:
                self.mark(group, "kept")
        self.local[group][source["id"]] = row
        return row

    def pictures(self):
        for item in self.data["images"]:
            image_id = uuid.UUID(item["id"])
            existing = Illustration.objects.filter(user=self.user, pk=image_id).first()
            if existing:
                _check(existing.digest == item["digest"], "同一插图标识已有不同内容，无法安全合并。")
                self.mark("images", "kept")
                continue
            if Illustration.objects.filter(pk=image_id).exists():
                raise Error("插图标识冲突，无法安全合并。", 409, "conflict")
            raw = _check_image(item)
            Illustration.objects.create(
                pk=image_id,
                user=self.user,
                created_at=_datetime(item["created_at"]),
                digest=item["digest"],
                data=raw,
            )
            self.mark("images", "inserted")

    def problems(self):
        grouped = defaultdict(dict)
        for revision in self.data["statements"]:
            grouped[revision["problem_id"]][revision["version"]] = revision
        for item in self.data["problems"]:
            values = self.fields("problems", item)
            values["url"] = _url_for(item)
            current = PersonalProblem.objects.filter(
                user=self.user, problem_id=item["problem_id"]
            ).first()
            revisions = grouped[item["id"]]
            _check(not item["revision"] or item["revision"] in revisions)
            if current and current.revision < item["revision"]:
                # An existing index link has no statement to protect. A shared prefix of
                # identical, immutable revisions can also be extended without overwriting it.
                shared = current.statements.filter(user=self.user, version__lte=current.revision)
                diverged = any(
                    old.version not in revisions
                    or revisions[old.version]["original"] != old.original
                    or revisions[old.version]["content"] != old.content
                    for old in shared
                )
                if not diverged:
                    current.revision = item["revision"]
                    current.save(update_fields=["revision"])
            self.save(
                "problems",
                item,
                values,
                current,
                description=f"{item['problem_id']} 已存在，保留站内题目。",
            )
        for item in self.data["statements"]:
            values = self.fields("statements", item)
            target = self.local["problems"][item["problem_id"]]
            current = Statement.objects.filter(
                user=self.user, problem=target, version=item["version"]
            ).first()
            values["content"] = problems.check_content(values["content"])
            if item["version"] > target.revision:
                self.mark(
                    "statements",
                    "conflicts",
                    f"{target.problem_id} v{item['version']} 未替换现有题面。",
                )
                continue
            self.save(
                "statements",
                item,
                values,
                current,
                description=f"{target.problem_id} v{item['version']} 有分歧，保留站内题面。",
            )

    def contests(self):
        for item in self.data["contests"]:
            values = self.fields("contests", item)
            # An expired record may be pending lazy closure. Never reopen its timer.
            if not values["finished_at"]:
                _check(values["ends_at"] <= self.created)
                values["finished_at"] = values["ends_at"]
            values["rules"] = contests.clean_rules(item["rules"], item["mode"])
            current = Contest.objects.filter(user=self.user, created_at=values["created_at"]).first()
            self.save("contests", item, values, current)
        events = self.data["events"]
        local = ContestEvent.objects.filter(user=self.user, contest__user=self.user)
        matches = _pair_rows(
            (
                (
                    item["id"],
                    _event_key(
                        self.local["contests"][item["contest_id"]].pk,
                        item["problem_id"],
                        _datetime(item["created_at"]),
                        item["kind"],
                    ),
                )
                for item in events
            ),
            (
                (pk, _event_key(contest, problem, created, kind))
                for pk, contest, problem, created, kind in local.order_by("pk")
                .values_list("id", "contest_id", "problem_id", "created_at", "kind")
                .iterator()
            ),
        )
        for item in events:
            values = self.fields("events", item)
            pk = matches[item["id"]]
            current = local.get(pk=pk) if pk else None
            self.save(
                "events",
                item,
                values,
                current,
                description=f"{item['problem_id']} 的比赛记录已更正，保留站内结果与撤回状态。",
            )

    def attempts(self):
        for item in self.data["attempts"]:
            values = self.fields("attempts", item)
            pid = values["problem_id"]
            current = Attempt.objects.filter(
                user=self.user, problem_id=pid, created_at=values["created_at"], mode=values["mode"]
            ).first()
            if not current and values["finished_at"] is None:
                _check(values["mode"] != "independent", "不能从归档启动独立检测。")
                if Attempt.objects.filter(user=self.user, problem_id=pid, finished_at=None).exists():
                    values.update(finished_at=self.created, status="paused")
                    self.mark(
                        "attempts", "conflicts", f"{pid} 已有未结束练习，归档中的练习另存为暂停。"
                    )
            if values["source"].startswith("continued:"):
                old = int(values["source"].split(":", 1)[1])
                previous = self.local["attempts"].get(old)
                values["source"] = "continued:" + str(previous.pk) if previous else ""
            if current and values["verified_by"] == "quiz:" + str(item["id"]):
                values["verified_by"] = "quiz:" + str(current.pk)
            row = self.save(
                "attempts",
                item,
                values,
                current,
                description=f"{pid} 已有修订过的练习，保留站内记录。",
            )
            if not current and row.verified_by == "quiz:" + str(item["id"]):
                row.verified_by = "quiz:" + str(row.pk)
                row.save(update_fields=["verified_by"])

    def _slot(self, slot):
        if re.fullmatch(r"check-[0-9]+", slot):
            old = self.local["attempts"].get(int(slot[6:]))
            if old:
                return "check-" + str(old.pk)
        return slot

    @staticmethod
    def _choose_workspace(existing, records, head):
        if not existing:
            return False
        if existing.head < head:
            return True
        for item, values in records:
            version = item["version"]
            local = Snapshot.objects.filter(
                user_id=existing.user_id,
                workspace=existing,
                version=version,
            ).first()
            if local and any(
                getattr(local, field) != values[field]
                for field in (
                    "language",
                    "files",
                    "targets",
                    "cases",
                    "folders",
                    "created_at",
                )
            ):
                return True
        return False

    def projects(self):
        bodies = self.data["fileBodies"]
        for key, body in bodies.items():
            _check(isinstance(body, str) and hashlib.sha256(body.encode()).hexdigest() == key)
        grouped = defaultdict(list)
        for item in self.data["snapshots"]:
            grouped[item["workspace_id"]].append(item)
        for item in self.data["workspaces"]:
            values = self.fields("workspaces", item)
            values["slot"] = self._slot(values["slot"])
            records = []
            versions = sorted(grouped[item["id"]], key=lambda s: s["version"])
            _check(not values["head"] or versions and versions[-1]["version"] == values["head"])
            for snap in versions:
                row = self.fields("snapshots", snap, defer=("workspace_id",))
                _check(row["language"] == values["language"])
                row["files"] = {path: bodies[key] for path, key in row["files"].items()}
                row.update(workspaces.validate_project(row))
                records.append((snap, row))
            if records:
                values["view"] = workspaces.check_view(values["view"], records[-1][1]["files"])
            identity = {k: values[k] for k in ("problem_id", "slot", "language", "contest_id")}
            work = Workspace.objects.filter(user=self.user)
            current = work.filter(**identity).first()
            if current:
                self.states.update(_digest([current.pk, current.head, current.updated_at]).encode())
            if self._choose_workspace(current, records, values["head"]):
                # Keep the live workspace intact. A stable slot makes re-import idempotent.
                # Numeric IDs may be different after a restore followed by a new export.
                history = [
                    {k: v for k, v in s.items() if k not in ("id", "workspace_id", "attempt_id")}
                    for s in versions
                ]
                clone = "archive-" + _digest([item["created_at"], item["slot"], history])[:40]
                values["slot"] = identity["slot"] = clone
                current = work.filter(**identity).first()
                if self._choose_workspace(current, records, values["head"]):
                    raise Error("归档副本已分叉，无法可靠合并。", 409, "conflict")
                if not current:
                    self.mark(
                        "workspaces",
                        "conflicts",
                        f"{values['problem_id']} · {values['language']} 与现有版本冲突，完整另存为副本。",
                    )
            ws = self.save("workspaces", item, values, current, ignore=("updated_at", "view", "head"))
            for old, row in records:
                row["workspace_id"] = ws.pk
                existing = Snapshot.objects.filter(
                    user=self.user, workspace=ws, version=row["version"]
                ).first()
                self.save("snapshots", old, row, existing, ignore=("attempt_id",))

    def progress(self):
        for table, key in (("evidence", "key"), ("rewards", "event")):
            model = TABLES[table][0]
            for item in self.data[table]:
                values = self.fields(table, item)
                current = model.objects.filter(user=self.user, **{key: values[key]}).first()
                if (
                    table == "rewards"
                    and not current
                    and values["valid"]
                    and values["rule"] in ("independent", "recall")
                ):
                    attempt = self.local["attempts"].get(item["attempt_id"])
                    if (
                        not attempt
                        or attempt.status != "independent"
                        or not attempt.verified_at
                        or attempt.problem_id != values["ref"]
                    ):
                        self.mark(table, "conflicts", "相关练习已更正，未恢复不再有效的奖励。")
                        continue
                self.save(table, item, values, current)
        for item in self.data["plans"]:
            values = self.fields("plans", item)
            current = Plan.objects.filter(
                user=self.user, kind=values["kind"], ref=values["ref"]
            ).first()
            self.save(
                "plans", item, values, current, description=f"{item['ref']} 已有计划，保留站内安排。"
            )

    def notes(self):
        links = []
        # Category, title, body and associations are all editable fields.
        owned = Notebook.objects.filter(user=self.user)
        matches = _pair_rows(
            ((item["id"], _datetime(item["created_at"])) for item in self.data["notebook"]),
            owned.order_by("pk").values_list("id", "created_at").iterator(),
        )
        for item in self.data["notebook"]:
            values = self.fields("notebook", item, defer=("template_id",))
            choice(values["category"], personal.CATEGORIES)
            pk = matches[item["id"]]
            current = owned.get(pk=pk) if pk else None
            note = self.save(
                "notebook",
                item,
                values,
                current,
                ignore=("template_id",),
                description=f"笔记 {item['id']} 已修改，保留站内版本。",
            )
            if current is None and item["template_id"] is not None:
                links.append((note, item["template_id"]))
        for note, key in links:
            template = self.local["notebook"][key]
            if template.category not in ("template", "snippet"):
                self.mark("notebook", "conflicts", "原模板已更改类型，保留笔记正文，不恢复旧模板关联。")
                continue
            note.template = template
            note.save(update_fields=["template"])

    def preferences(self):
        profile = self.data["profile"]
        if not profile:
            return
        _check(set(profile) == set(PROFILE_FIELDS))
        values = dict(profile)
        prefs = dict(values["prefs"])
        if "lastTabs" in prefs:
            refs = self.local["workspaces"]
            prefs["lastTabs"] = [refs[k].pk for k in prefs["lastTabs"] if k in refs]
        values["prefs"] = prefs
        current = Profile.objects.filter(user=self.user).values(*PROFILE_FIELDS).first()
        self.states.update(_digest(current).encode())
        if current == values:
            self.mark("profile", "kept")
        elif current is None:
            Profile.objects.create(user=self.user, **values)
            self.mark("profile", "inserted")
        elif self.restore_settings:
            Profile.objects.filter(user=self.user).update(**values)
            self.mark("profile", "conflicts", "按你的选择恢复归档中的显示、语言和路线偏好。")
        else:
            self.mark("profile", "conflicts", "保留本站现有的显示、语言和路线偏好。")

    def companion_data(self):
        runs = self.data["runs"]
        for start in range(0, len(runs), 512):
            result = run_archive.import_data(self.user, runs[start : start + 512], preview=False)
            self.mark("runs", "inserted", amount=result["inserted"])
            if result["conflicts"]:
                self.mark(
                    "runs",
                    "conflicts",
                    f"{result['conflicts']} 条同题反例或同名模板已存在，保留站内版本。",
                    amount=result["conflicts"],
                )
        data = self.data["tutor"]
        if data.get("chats") or data.get("memories"):
            # The archive cannot re-create provider settings, metering or account grants.
            result = teacher_archive.import_data(self.user, data, preview=False)
            self.mark("tutor", "inserted", amount=result["chats"] + result["memories"])
            self.mark("tutor", "conflicts", amount=result["skipped"])
            self.messages.extend(result["conflicts"][: max(0, 100 - len(self.messages))])
            self.states.update(
                _digest(
                    [
                        list(
                            Thread.objects.filter(user=self.user)
                            .order_by("external_id")
                            .values_list("external_id", "revision")
                        ),
                        list(
                            Memory.objects.filter(user=self.user)
                            .order_by("external_id")
                            .values_list("external_id", "state", "text", "pinned")
                        ),
                    ]
                ).encode()
            )

    def run(self):
        self.pictures()
        self.problems()
        self.contests()
        self.attempts()
        self.projects()
        self.progress()
        self.notes()
        self.preferences()
        self.companion_data()
        return {
            "created": self.created.isoformat(),
            "sections": self.sections,
            "messages": self.messages,
            "inserted": sum(row["inserted"] for row in self.sections.values()),
            "kept": sum(row["kept"] for row in self.sections.values()),
            "conflicts": sum(row["conflicts"] for row in self.sections.values()),
        }


def _preview_ticket(request, digest, restore_settings):
    ticket = check_string(request.headers.get("X-CodeBench-Preview"), 1024, name="预览凭证")
    try:
        proof = signing.loads(ticket, salt=_salt(request.user) + ".preview", max_age=900)
    except signing.BadSignature:
        raise Error("归档预览凭证已过期或不正确，请重新预览。", 409, "stale") from None
    if proof[0] != digest or proof[1] != restore_settings:
        raise Error("归档文件或合并选项已改变，请重新预览。", 409, "stale")
    return proof[2]


@api("POST", stream=True)
def import_archive(request):
    study_allowed(request.user)
    action = choice(request.GET.get("action", "preview"), ("preview", "merge"), "归档操作")
    update = choice(request.GET.get("settings", "keep"), ("keep", "restore"), "个人设置") == "restore"
    data, digest = _read_upload(request)
    proof = _preview_ticket(request, digest, update) if action == "merge" else None
    try:
        with transaction.atomic():
            study_allowed(request.user)
            # Use the same ownership, path, image and constraint checks in both phases.
            # The preview rolls back everything, including application-specific imports.
            operation = Merge(request.user, data, update)
            report = operation.run()
            projected = _digest([report, operation.states.hexdigest()])
            if action == "preview":
                report["ticket"] = signing.dumps(
                    [digest, update, projected],
                    salt=_salt(request.user) + ".preview",
                )
                transaction.set_rollback(True)
            else:
                if proof != projected:
                    raise Error("预览后站内数据发生变化，请重新核对冲突。", 409, "stale")
                audit(
                    request.user,
                    "archive.merge",
                    f"inserted={report['inserted']},conflicts={report['conflicts']}",
                )
            report["preview"] = action == "preview"
            return report
    except (
        ValueError,
        TypeError,
        KeyError,
        IntegrityError,
        OverflowError,
        Image.DecompressionBombError,
        OSError,
    ) as exc:
        raise Error("归档中的版本、附件或关联记录无效。本次合并已全部撤回。", 400, "archive") from exc
