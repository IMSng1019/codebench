"""Browser workspaces never map to host paths. Writes are append-only and CAS-guarded."""

import base64
import binascii
import io
import stat
import uuid
import zipfile
from pathlib import PurePosixPath

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from curriculum import PROBLEMS
from runner import protocol
from runner.lesson import lessons
from runs.services import languages

from .http import Error, api, check_int, check_string, choice
from .models import Attempt, Evidence, PersonalProblem, Profile, Snapshot, Statement, Workspace
from .policy import (
    active_check,
    active_contest,
    current_attempt,
    quiz_response,
    record_help,
    study_allowed,
)
from .problems import INDEX, statement_for

MAX_FILES = 128
MAX_TOTAL = 12 * protocol.MIB
EXTRA_TYPES = (".in", ".out", ".ans", ".txt", ".md", ".json", ".IN", ".ANS", ".OUT")
TYPES = protocol.SOURCE_SUFFIXES + EXTRA_TYPES
DEFAULT_CPP = """#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    return 0;
}
"""
DEFAULT_PYTHON = "import sys\n\n\ndef main():\n    pass\n\n\nif __name__ == '__main__':\n    main()\n"


def initial(language, source=None):
    python = language == "python3"
    entry = "main.py" if python else "main.cpp"
    code = (DEFAULT_PYTHON if python else DEFAULT_CPP) if source is None else source
    return {
        "files": {entry: code},
        "folders": [],
        "targets": [
            {"id": "main", "role": "main", "entry": entry, "sources": [entry], "language": language}
        ],
        "cases": [],
    }


def _paths(files, folders):
    if (
        not isinstance(files, dict)
        or not isinstance(folders, list)
        or not 1 <= len(files) <= MAX_FILES
        or len(folders) > 64
    ):
        raise Error("工作区需要 1–128 个文本文件，目录上限为 64。")
    size = 0
    for name, content in files.items():
        protocol.safe_path(name, TYPES)
        limit = (
            protocol.MAX_SOURCE
            if PurePosixPath(name).suffix in protocol.SOURCE_SUFFIXES
            else protocol.MAX_INPUT
        )
        size += len(protocol.text(content, limit, "文件内容").encode())
    if size > MAX_TOTAL:
        raise Error("文件总大小超过 12 MiB。")
    for folder in folders:
        protocol.text(folder, 180, "目录")
        protocol.safe_path(folder + "/entry.cpp")
    paths = [*files, *folders]
    folded = {p.casefold() for p in paths}
    dirs = {str(directory).casefold() for p in paths for directory in PurePosixPath(p).parents}
    if len(folded) != len(paths) or any(p.casefold() in dirs for p in files):
        raise Error("目录与文件冲突或存在重名。")
    # Reject aliases which would be merged on case-insensitive systems.
    spellings = {}
    for p in paths:
        for component in [PurePosixPath(p), *PurePosixPath(p).parents]:
            if spellings.setdefault(str(component).casefold(), str(component)) != str(component):
                raise Error("同一目录的大小写不一致。")


def validate_project(data):
    files = data.get("files")
    folders = data.get("folders", [])
    try:
        _paths(files, folders)
        targets = data.get("targets")
        if not isinstance(targets, list) or len(targets) > 16:
            raise Error("运行目标上限为 16。")
        clean = [protocol.validate_target(t, files) for t in targets]
        if len({t["id"] for t in clean}) != len(clean):
            raise Error("运行目标标识重复。")
        if len([t for t in clean if t["role"] == "main"]) > 1:
            raise Error("请只指定一个主解。")
        cases = protocol.validate_cases(data.get("cases", []), empty=True)
    except protocol.Invalid as exc:
        raise Error(str(exc)) from exc
    return {"files": files, "folders": folders, "targets": clean, "cases": cases}


@api("POST")
def validate(request):
    validate_project(request.data)
    return {"ok": True}


def check_view(data, files):
    if not isinstance(data, dict):
        raise Error("编辑位置无效。")
    view = {"positions": {}}
    active = data.get("active")
    if isinstance(active, str) and active in files:
        view["active"] = active
    tabs = data.get("tabs", [])
    if isinstance(tabs, list):
        view["tabs"] = list(dict.fromkeys(t for t in tabs if isinstance(t, str) and t in files))
    positions = data.get("positions", {})
    if isinstance(positions, dict):
        for key, state in positions.items():
            if key in files and isinstance(state, dict):
                view["positions"][key] = {
                    field: check_int(state[field], 0, 100_000_000)
                    for field in ("line", "column", "scroll", "left")
                    if field in state
                }
    return view


def _access(user, ws):
    if ws.user_id != user.pk:
        raise Error("找不到工作区。", 404)
    contest = active_contest(user)
    if contest and (ws.contest_id != contest.pk or ws.problem_id not in contest.problems):
        raise Error("比赛期间只能进入本场工作区。", 403)
    check = active_check(user)
    if check and (ws.problem_id != check.problem_id or ws.slot != f"check-{check.pk}"):
        raise Error("独立检测期间不能读取其他草稿。", 403)
    return contest, check


def _conflict():
    raise Error("另一设备或标签页已更新此版本。当前改动仍保留，请先比较。", 409, "conflict")


def _append(ws, base, project, reason, attempt=None):
    """Must run in the same transaction as the permission and validation checks."""
    if ws.head != base:
        _conflict()
    now = timezone.now()
    updated = Workspace.objects.filter(pk=ws.pk, user=ws.user, head=base).update(
        head=base + 1, updated_at=now
    )
    if updated != 1:
        _conflict()
    ws.head, ws.updated_at = base + 1, now
    return Snapshot.objects.create(
        user=ws.user,
        workspace=ws,
        version=base + 1,
        language=ws.language,
        attempt=attempt,
        reason=reason,
        **project,
    )


def project_at(s):
    return {"files": s.files, "folders": s.folders, "targets": s.targets, "cases": s.cases}


def serialize(s):
    ws = s.workspace
    return {
        "id": s.pk,
        "version": s.version,
        "reason": s.reason,
        "created": s.created_at,
        "workspace": s.workspace_id,
        "problemId": ws.problem_id,
        "language": s.language,
        "slot": ws.slot,
        "contest": ws.contest_id,
        "attempt": s.attempt_id,
        "view": ws.view,
        **project_at(s),
    }


def latest(ws):
    return Snapshot.objects.get(user_id=ws.user_id, workspace=ws, version=ws.head)


def _initialize_external(user, ref):
    if ref in INDEX:
        row = INDEX[ref]
        PersonalProblem.objects.get_or_create(
            user=user,
            problem_id=ref,
            defaults={
                "platform": row["platform"],
                "title": row["title"],
                "url": row["url"],
                "skills": row["skills"],
            },
        )


def restore_recent(user, limit=24):
    rows = Workspace.objects.filter(user=user, head__gt=0).order_by("-updated_at")
    contest, exam = active_contest(user), active_check(user)
    if contest:
        rows = rows.filter(contest=contest)
    elif exam:
        rows = rows.filter(slot=f"check-{exam.pk}")
    items = list(rows[:limit])
    names = dict(
        PersonalProblem.objects.filter(
            user=user, problem_id__in=[w.problem_id for w in items]
        ).values_list("problem_id", "title")
    )
    return [
        {
            "workspace": w.pk,
            "problemId": w.problem_id,
            "slot": w.slot,
            "language": w.language,
            "title": PROBLEMS.get(w.problem_id, {}).get("title", names.get(w.problem_id, w.problem_id)),
            "kind": PROBLEMS.get(w.problem_id, {}).get("kind", "code"),
            "version": w.head,
            "updated": w.updated_at,
            "contest": w.contest_id,
        }
        for w in items
    ]


@api("GET")
def recent(request):
    return {"items": restore_recent(request.user)}


@api("POST")
@transaction.atomic
def open_project(request):
    data, user = request.data, request.user
    profile, _ = Profile.objects.get_or_create(user=user)
    contest, exam = active_contest(user), active_check(user)
    if data.get("lab") is not None:
        study_allowed(user)
        labs = lessons()
        lab_key = choice(data["lab"], labs)
        lab = labs[lab_key]
        ref = "lab:" + lab_key + ":" + uuid.uuid4().hex
        entry = PersonalProblem.objects.create(
            user=user, problem_id=ref, platform="lab", title=lab["title"], revision=1
        )
        Statement.objects.create(
            user=user,
            problem=entry,
            version=1,
            original=lab["instructions"],
            content={"statement": lab["instructions"], "samples": lab["cases"]},
        )
        ws = Workspace.objects.create(user=user, problem_id=ref, language="cpp17")
        _append(ws, 0, validate_project(lab), "实战实验", current_attempt(user, ref))
        if lab_key in {"single", "multi"}:
            record_help(user, "problem", "cooling", 5, "lab:" + lab_key)
        data["workspace"] = ws.pk
    if data.get("workspace") is not None:
        base = Workspace.objects.get(pk=check_int(data["workspace"]), user=user)
        _access(user, base)
        ref = base.problem_id
        slot = base.slot
        selected = data.get("language") or base.language
        cid = base.contest_id
    else:
        ref = check_string(data.get("ref"), 240)
        if (contest and ref not in contest.problems) or (exam and ref != exam.problem_id):
            raise Error("当前训练未包含这道题。", 403)
        _initialize_external(user, ref)
        cid = contest.pk if contest else None
        slot = f"check-{exam.pk}" if exam else "main"
        if not contest and not exam and not data.get("fresh"):
            active = Attempt.objects.filter(user=user, problem_id=ref, finished_at=None).first()
            if active and active.source.startswith("continued:"):
                slot = "check-" + active.source.split(":")[1]
        prev = (
            Workspace.objects.filter(user=user, problem_id=ref, contest_id=cid, slot=slot)
            .order_by("-updated_at")
            .first()
        )
        selected = data.get("language") or (prev.language if prev else profile.language)
    starter = None
    is_sample = data.get("example") is True
    if is_sample:
        study_allowed(user)
        if ref not in PROBLEMS or not PROBLEMS[ref].get("code") or PROBLEMS[ref]["independent"]:
            raise Error("这道题没有可直接载入的教学示例。")
        slot, selected, cid = "example-" + uuid.uuid4().hex, "cpp17", None
        starter = PROBLEMS[ref]["code"]
        record_help(user, "problem", ref, 6, "example")
    question = statement_for(user, ref, blind=bool(contest or exam))
    if contest and not contest.rules.get("external"):
        question["url"] = ""
    ws = Workspace.objects.filter(
        user=user,
        problem_id=ref,
        contest_id=cid,
        slot=slot,
        language=choice(selected, protocol.LANGUAGES),
    ).first()
    if not ws:
        allowed = languages()
        if selected not in allowed and selected != "cpp17":
            if data.get("language"):
                raise Error("没有安装或启用该语言。", 409, "unavailable")
            selected = "cpp17"
        ws, _ = Workspace.objects.get_or_create(
            user=user, problem_id=ref, contest_id=cid, slot=slot, language=selected
        )
    _access(user, ws)
    attempt = None if cid else current_attempt(user, ref)
    if not ws.head:
        project = initial(selected, starter)
        project["cases"] = question["samples"]
        snap = _append(ws, 0, project, "教学副本" if is_sample else "初稿", attempt)
    else:
        snap = latest(ws)
        if attempt and snap.attempt_id != attempt.pk:
            snap = _append(ws, ws.head, project_at(snap), "继续练习", attempt)
    # Restore the most recently opened language even when that tab had no new edits.
    Workspace.objects.filter(pk=ws.pk, user=user).update(updated_at=timezone.now())
    if not cid and not is_sample:
        profile.last_ref, profile.last_kind = ref, "problem"
        profile.save(update_fields=["last_ref", "last_kind"])
    return {
        "snapshot": serialize(snap),
        "problem": question,
        "quizResponse": quiz_response(attempt),
        "independent": bool(exam),
        "experiment": lessons().get(ref.split(":")[1]) if ref.startswith("lab:") else None,
        "contest": cid,
        "rules": contest.rules if contest else {},
        "help": attempt.help_level if attempt else 0,
        "verified": bool(
            attempt
            and attempt.verified_at
            and (
                attempt.verified_by.startswith("quiz:")
                or Evidence.objects.filter(
                    user=user, attempt=attempt, kind="test", snapshot=snap, detail__passed=True
                ).exists()
            )
        ),
    }


@api("POST")
@transaction.atomic
def save(request):
    data = request.data
    ws = Workspace.objects.get(pk=check_int(data.get("workspace")), user=request.user)
    _access(request.user, ws)
    base = check_int(data.get("version"))
    if base != ws.head:
        _conflict()
    prev = latest(ws)
    project = validate_project(data)
    if ws.contest_id and not ws.contest.rules.get("import", False) and data.get("import") is True:
        raise Error("本场比赛不允许导入文件。", 403)
    if "view" in data:
        ws.view = check_view(data["view"], project["files"])
        ws.save(update_fields=["view"])
    attempt = None if ws.contest_id else current_attempt(request.user, ws.problem_id)
    if attempt and prev.attempt_id != attempt.pk:
        _conflict()
    snap = prev
    if project != project_at(prev):
        label = "导入文件" if data.get("import") else "编辑"
        if ws.contest_id and (ws.contest.finished_at or ws.contest.ends_at <= timezone.now()):
            # A late autosave is recoverable but never replaces the immutable
            # snapshot at the competition cut-off.
            label = "赛后补存"
        snap = _append(ws, base, project, label, attempt)
    return {"id": snap.pk, "version": snap.version, "created": snap.created_at}


@api("POST")
@transaction.atomic
def save_view(request):
    """Do not upload a whole project or mint a version for cursor-only changes."""
    data = request.data
    ws = Workspace.objects.get(user=request.user, pk=check_int(data.get("workspace")))
    _access(request.user, ws)
    if ws.head != check_int(data.get("version")):
        return {"updated": False}
    # Validation uses the live file names. This endpoint cannot write source.
    files = (
        ws.snapshots.filter(user=request.user, version=ws.head).values_list("files", flat=True).get()
    )
    view = check_view(data.get("view"), files)
    if ws.view != view:
        ws.view = view
        ws.save(update_fields=["view"])
    return {"updated": True}


@api("GET")
def versions(request, workspace):
    ws = Workspace.objects.get(user=request.user, pk=workspace)
    _access(request.user, ws)
    before = request.GET.get("before")
    chain = ws.snapshots.filter(user=request.user)
    if before is not None:
        if not before.isascii() or not before.isdigit() or len(before) > 14:
            raise Error("请核对版本号。")
        chain = chain.filter(version__lt=int(before))
    entries = list(
        chain.order_by("-version").values("id", "version", "created_at", "reason", "language")[:101]
    )
    return {"versions": entries[:100], "more": len(entries) > 100, "head": ws.head}


@api("GET")
def snapshot(request, pk):
    snap = Snapshot.objects.select_related("workspace").get(user=request.user, pk=pk)
    _access(request.user, snap.workspace)
    return serialize(snap)


@api("POST")
@transaction.atomic
def restore(request):
    data = request.data
    ws = Workspace.objects.get(pk=check_int(data.get("workspace")), user=request.user)
    _access(request.user, ws)
    saved = ws.snapshots.get(user=request.user, pk=check_int(data.get("snapshot")))
    attempt = None if ws.contest_id else current_attempt(request.user, ws.problem_id)
    restored = project_at(saved)
    reason = f"恢复 v{saved.version}"
    if "paths" in data:
        paths = data["paths"]
        if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_FILES + 64:
            raise Error("请选择要恢复的文件或目录。")
        old_dirs = set(saved.folders)
        old_dirs.update(
            str(p)
            for name in [*saved.files, *saved.folders]
            for p in PurePosixPath(name).parents
            if str(p) != "."
        )
        if any(not isinstance(p, str) or p not in saved.files and p not in old_dirs for p in paths):
            raise Error("所选文件或目录不属于这个版本。")
        current = latest(ws)

        def taken(key):
            return key in paths or any(key.startswith(p + "/") for p in paths)

        files = {**current.files, **{k: v for k, v in saved.files.items() if taken(k)}}
        folders = list(dict.fromkeys([*current.folders, *(d for d in saved.folders if taken(d))]))
        restored = validate_project({**project_at(current), "files": files, "folders": folders})
        reason = f"部分恢复 v{saved.version}"
    ws.view = check_view(ws.view, restored["files"])
    ws.save(update_fields=["view"])
    snap = _append(ws, check_int(data.get("version")), restored, reason, attempt)
    return serialize(snap)


@transaction.atomic
def apply_change(user, snapshot, files, copy=False):
    study_allowed(user)
    ws = Workspace.objects.get(pk=snapshot.workspace_id, user=user)
    if snapshot.user_id != user.pk or set(files) != set(snapshot.files):
        raise Error("只允许修改授权文件。", 403)
    if ws.head != snapshot.version:
        _conflict()
    project = validate_project({**project_at(snapshot), "files": files})
    if copy:
        ws = Workspace.objects.create(
            user=user, problem_id=ws.problem_id, language=ws.language, slot="copy-" + uuid.uuid4().hex
        )
    return _append(
        ws,
        ws.head,
        project,
        "老师修改副本" if copy else "确认老师修改",
        current_attempt(user, ws.problem_id),
    )


def read_archive(raw):
    """Bounded in-memory decoding. No filenames or symlinks are materialized on disk."""
    try:
        archive = base64.b64decode(check_string(raw, 19_000_000), validate=True)
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            files, folders = {}, []
            if len(zf.infolist()) > MAX_FILES + 64:
                raise Error("压缩包包含过多条目。")
            total = 0
            for entry in zf.infolist():
                path = entry.filename
                kind = stat.S_IFMT(entry.external_attr >> 16)
                if (
                    entry.orig_filename != path
                    or kind not in (0, stat.S_IFDIR, stat.S_IFREG)
                    or entry.flag_bits & 1
                ):
                    raise Error("不接受链接、设备或加密条目。")
                if entry.is_dir():
                    folders.append(path.rstrip("/"))
                    continue
                total += entry.file_size
                if (
                    total > MAX_TOTAL
                    or entry.file_size > protocol.MAX_INPUT
                    or path in files
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                ):
                    raise Error("压缩包过大、包含重复路径或压缩格式不支持。")
                protocol.safe_path(path, TYPES)
                files[path] = zf.read(entry).decode("utf-8-sig")
            _paths(files, folders)
            return {"files": files, "folders": folders}
    except (
        ValueError,
        UnicodeDecodeError,
        zipfile.BadZipFile,
        RuntimeError,
        binascii.Error,
        NotImplementedError,
    ) as exc:
        raise Error("压缩文件无效，请使用无加密的 UTF-8 文本 ZIP。") from exc


@api("POST")
def import_zip(request):
    contest = active_contest(request.user)
    if active_check(request.user) or (contest and not contest.rules.get("import", False)):
        raise Error("当前训练已关闭文件导入。", 403)
    return read_archive(request.data.get("archive"))


@api("GET")
def export_zip(request, pk):
    snap = Snapshot.objects.select_related("workspace").get(user=request.user, pk=pk)
    _access(request.user, snap.workspace)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as out:
        for name, content in snap.files.items():
            out.writestr(name, content.encode())
        for folder in snap.folders:
            out.writestr(folder + "/", b"")
    response = HttpResponse(buf.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="codebench-{snap.pk}.zip"'
    return response
