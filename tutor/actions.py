"""Every side effect requires a new, explicit, owner-authenticated user action."""

from django.core import signing
from django.db import transaction

from core.http import Error, api, check_int, choice
from core.models import Notebook
from core.personal import note_data
from core.policy import apply_files, confirm_review, guard_ai, plan_problem, record_help

from . import consent, memory, patching
from .chats import authorized_files
from .checks import flag, text
from .models import Edit, Turn

SALT = "tutor.literal-edit.v1"


def _patch(user, turn, data, action):
    original = turn.snapshot
    if not original or not turn.files:
        raise Error("本轮没有获准修改的源码。")
    base = authorized_files(turn)
    if action == "undo":
        edit = Edit.objects.select_for_update().get(
            pk=check_int(data.get("edit")),
            turn=turn,
            result__user=user,
            undone=False,
            result__workspace=original.workspace,
            result__workspace__user=user,
        )
        if original.workspace.head != edit.result.version:
            raise Error("修正版之后已有新版本，请使用版本比较恢复。", 409, "conflict")
        snapshot = apply_files(user, edit.result, dict(original.files))
        edit.undone = True
        edit.save(update_fields=["undone"])
        return {"snapshotId": snapshot.pk, "version": snapshot.version}

    if original.workspace.head != original.version or check_int(data.get("snapshotId")) != original.pk:
        raise Error("原稿已经变化，请用当前版本重新讲题。", 409, "conflict")
    changes, _ = patching.edits(turn.answer, base)
    files = patching.replace(base, changes, data.get("selected"))
    modified = {path: source for path, source in files.items() if base[path] != source}
    if not modified:
        raise Error("所选修改没有改变原文件。")
    signature = consent.digest([user.pk, original.pk, turn.pk, modified, data["selected"]])
    if action == "preview":
        return {
            "files": modified,
            "version": original.version,
            "ticket": signing.dumps(signature, salt=SALT),
        }
    try:
        proof = signing.loads(text(data.get("ticket"), 256), salt=SALT, max_age=600)
    except signing.BadSignature:
        proof = None
    if proof != signature:
        raise Error("修改内容或授权已经变化，请重新比较。", 409, "stale")
    result = apply_files(user, original, original.files | modified, copy=action == "copy")
    if action == "apply":
        Edit.objects.create(turn=turn, result=result)
    record_help(user, turn.thread.scope, turn.thread.subject, 7, f"ai-edit:{turn.pk}")
    turn.level = 7
    turn.save(update_fields=["level"])
    return {"snapshotId": result.pk, "version": result.version}


def _decision(user, turn, data, action):
    thread = turn.thread
    offered = {r["id"] for r in consent.published_candidates(user, thread.scope, thread.subject)}
    selected = text(data.get("problem", ""), 240, empty=action == "review")
    if selected and (selected not in offered or selected not in turn.candidates):
        raise Error("这道题不在当前候选清单中，请刷新后选择。", 409, "stale")
    if action == "plan":
        plan_problem(user, selected)
    else:
        if turn.review_saved:
            raise Error("这条复盘已确认。", 409, "duplicate")
        card = {key: text(data.get(key), 500) for key in ("cause", "evidence", "next")}
        card["problem"] = selected
        confirm_review(user, thread.scope, thread.subject, card, f"ai:{turn.pk}")
        if "memory" in data:
            if any(label["kind"] == "memoryOff" for label in turn.labels):
                raise Error("本次讲题暂停了记忆，请先去掉记忆选项。")
            if not isinstance(data["memory"], dict):
                raise Error("请核对勾选的记忆。")
            memory.create(user, data["memory"], origin=thread)
        turn.review_saved = True
        turn.save(update_fields=["review_saved"])
    return {"ok": True}


@api("POST")
@transaction.atomic
def act(request, pk):
    user = request.user
    data = request.data
    turn = (
        Turn.objects.select_for_update()
        .select_related("thread")
        .get(
            pk=pk,
            thread__user=user,
            usage__user=user,
            usage__status="done",
        )
    )
    thread = turn.thread
    guard_ai(user, thread.scope, thread.subject)
    action = choice(data.get("action"), ("preview", "copy", "apply", "undo", "plan", "review", "save"))
    if action != "preview" and not flag(data, "confirmed"):
        raise Error("请先检查并确认本次操作。")
    if action in ("plan", "review"):
        return _decision(user, turn, data, action)
    if action == "save":
        if turn.snapshot_id:
            authorized_files(turn)
        category = choice(data.get("category"), ("note", "template"))
        values = note_data(
            user,
            {
                "category": category,
                "title": text(data.get("title"), 140),
                "body": text(data.get("body"), 64000),
                "snapshot": turn.snapshot_id,
                "language": turn.snapshot.language if turn.snapshot else "cpp17",
                "lesson": thread.subject if thread.scope == "lesson" else "",
                "ref": thread.subject if thread.scope in ("problem", "review") else "",
            },
        )
        record = Notebook.objects.create(user=user, **values)
        return {"id": record.pk}
    if turn.mode not in ("full", "debug"):
        raise Error("本轮仅提供教学建议。")
    return _patch(user, turn, data, action)
