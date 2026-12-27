"""Per-account, per-subject chat lifecycle and read-only material inventories."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.http import Error, api, check_int, choice
from core.policy import guard_ai

from . import consent, memory, meter, patching, teaching
from .checks import flag, text, topic
from .models import Grant, Memory, Thread, Usage
from .protocol import MESSAGES


def public_thread(thread):
    return {
        "id": thread.pk,
        "title": thread.title,
        "updated": thread.updated.isoformat(),
        "scope": thread.scope,
        "subject": thread.subject,
        "revision": thread.revision,
    }


def thread_list(user, scope, subject, query=""):
    threads = Thread.objects.filter(user=user, scope=scope, subject=subject)
    if query:
        threads = threads.filter(
            Q(title__icontains=query)
            | Q(summary__icontains=query)
            | Q(turns__question__icontains=query)
            | Q(turns__answer__icontains=query)
        ).distinct()
    return [public_thread(row) for row in threads.order_by("-updated", "-id")[:100]]


def recommendations(turn, offers):
    available = {entry["id"]: entry for entry in offers if entry["id"] in turn.candidates}
    order = teaching.choices(turn.answer, available)
    if order and all(available[pid]["external"] for pid in order[:3]):
        internal = next((pid for pid in order if not available[pid]["external"]), None)
        if internal:
            order.remove(internal)
            order.insert(0, internal)
    return [available[pid] for pid in order]


def authorized_files(turn):
    snapshot = turn.snapshot
    if not snapshot:
        return {}
    if (
        snapshot.user_id != turn.thread.user_id
        or snapshot.workspace.user_id != turn.thread.user_id
        or snapshot.workspace.problem_id != turn.thread.subject
    ):
        raise Error("代码与当前会话不匹配。", 409)
    return {
        path: content for path, content in consent.source_files(snapshot).items() if path in turn.files
    }


def public_turn(turn, offers, current_memories):
    billing = turn.usage
    status = billing.status if billing else "imported"
    reply = teaching.ACTION.sub("", turn.answer).strip()
    steps = teaching.parts(reply) if turn.mode == "full" else []
    options, changes, rejected = [], [], 0
    extra = {"cases": [], "draftFiles": [], "review": None}
    if status == "done":
        if turn.mode in ("full", "review"):
            options = recommendations(turn, offers)
        if turn.mode in ("full", "debug"):
            changes, rejected = patching.edits(turn.answer, authorized_files(turn))
        extra = patching.extras(turn.answer, {entry["id"] for entry in options})
    if len(steps) == 5:
        # The last step is always rendered from checked site data. Do not repeat
        # hallucinated IDs, names, URLs or the model's unverified ranking rationale.
        steps[4] = ""
        reply = "\n\n".join(
            f"## {index + 1} {teaching.STEPS[index]}\n{body}" for index, body in enumerate(steps)
        )
    labels = []
    for label in turn.labels:
        if label["kind"] == "memory":
            item = current_memories.get(label.get("memoryId"))
            active = item and turn.reusable and memory.source(item) in turn.sources
            detail = item.text if active else "已失效"
            label = {**label, "label": f"{label['label']} · {detail}"}
        labels.append(label)
    return {
        "id": turn.pk,
        "mode": turn.mode,
        "hint": turn.hint,
        "question": turn.question,
        "answer": reply,
        "steps": steps if len(steps) == 5 else [],
        "status": status,
        "error": MESSAGES.get(status, ""),
        "level": turn.level,
        "labels": labels,
        "created": turn.created.isoformat(),
        "model": f"{billing.provider} · {billing.name}" if billing else "导入的对话",
        "tokens": billing.tokens if billing else None,
        "estimated": billing.estimated if billing else False,
        "snapshotId": turn.snapshot_id,
        "version": turn.snapshot.version if turn.snapshot_id else None,
        "paths": turn.files,
        "reusable": turn.reusable,
        "reviewSaved": turn.review_saved,
        "changes": [change.public() for change in changes],
        "rejected": rejected,
        "undo": next((e.pk for e in turn.edit_set.all() if not e.undone), None),
        "recommendations": options,
        **extra,
    }


@api("POST")
def options(request):
    scope, subject = topic(request.data)
    user = request.user
    guard_ai(user, scope, subject)
    snapshot = consent.snapshot_for(user, scope, subject, request.data.get("snapshotId"))
    grant = Grant.objects.filter(user=user, enabled=True).first()
    models = grant.allowed.filter(enabled=True).order_by("-default", "id") if grant else []
    return {
        "models": [consent.public_model(row) for row in models],
        "quota": meter.account_quota(user, grant),
        "threads": thread_list(user, scope, subject),
        "lesson": consent.course(scope, subject),
        "files": consent.source_files(snapshot),
        "language": consent.LANGUAGES.get(snapshot.language) if snapshot else None,
        "version": snapshot.version if snapshot else None,
        "skills": consent.learning_summary(user, scope, subject),
        "memories": [memory.public(row) for row in memory.relevant(user, scope, subject)],
        "memoryEnabled": memory.enabled(user),
    }


@api("POST")
def search(request):
    scope, subject = topic(request.data)
    guard_ai(request.user, scope, subject)
    query = text(request.data.get("query", ""), 80, empty=True)
    return {"threads": thread_list(request.user, scope, subject, query)}


@api("POST")
@transaction.atomic
def create_thread(request):
    scope, subject = topic(request.data)
    guard_ai(request.user, scope, subject)
    title = text(request.data.get("title", "新会话"), 100, name="会话标题")
    thread = Thread.objects.create(user=request.user, scope=scope, subject=subject, title=title)
    return public_thread(thread)


def summary_suggestion(thread):
    recent = list(thread.turns.filter(reusable=True).exclude(answer="").order_by("-pk")[:5])
    if not recent:
        return ""
    questions = " / ".join(turn.question[:90] for turn in reversed(recent[:-1]))
    last_answer = teaching.ACTION.sub("", recent[0].answer).replace("\n", " ")[:220]
    return (
        f"当前问题　{recent[0].question[:180]}\n"
        f"已尝试与追问　{questions or '待补充'}\n"
        f"上次讲解节选　{last_answer}\n"
        "仍待确认　请写下尚未解决的分歧"
    )


@api("GET")
def read_thread(request, pk):
    thread = Thread.objects.get(user=request.user, pk=pk)
    guard_ai(request.user, thread.scope, thread.subject)
    page = thread.turns.select_related("thread", "usage", "snapshot__workspace").prefetch_related(
        "edit_set"
    )
    before = request.GET.get("before")
    if before:
        if not before.isascii() or not before.isdigit() or len(before) > 16:
            raise Error("分页位置无效。")
        page = page.filter(pk__lt=int(before))
    turns = list(page.order_by("-pk")[:13])
    offers = consent.published_candidates(request.user, thread.scope, thread.subject) if turns else []
    current_memories = {
        row.pk: row for row in memory.relevant(request.user, thread.scope, thread.subject)
    }
    return {
        **public_thread(thread),
        "draft": thread.draft,
        "summary": thread.summary,
        "suggestion": summary_suggestion(thread),
        "turns": [public_turn(turn, offers, current_memories) for turn in reversed(turns[:12])],
        "more": len(turns) > 12,
    }


def _summary_tags(thread):
    tags = set()
    for sources in thread.turns.filter(reusable=True).values_list("sources", flat=True):
        tags.update(s for s in sources if not s.startswith("summary:"))
    return sorted(tags)


@api("POST")
@transaction.atomic
def edit_thread(request, pk):
    data = request.data
    thread = Thread.objects.select_for_update().get(pk=pk, user=request.user)
    guard_ai(request.user, thread.scope, thread.subject)
    action = choice(data.get("action"), ("draft", "rename", "summary", "forget", "delete"))
    if check_int(data.get("revision")) != thread.revision:
        raise Error("会话已在其他页面更新。请刷新后重新确认。", 409, "conflict")
    if action in ("delete", "forget"):
        if not flag(data, "confirmed"):
            raise Error("请确认清理会话。")
        Usage.objects.filter(user=request.user, turn__thread=thread, status="running").update(
            status="revoked", finished=timezone.now()
        )
        if action == "delete":
            memory.invalidate(
                request.user,
                list(
                    Memory.objects.filter(
                        user=request.user,
                        origin=thread,
                    ).values_list("id", flat=True)
                ),
            )
            thread.delete()
            return {"ok": True}
        thread.summary = ""
        thread.summary_sources = []
        thread.turns.update(reusable=False, sources=[], files=[], labels=[], snapshot=None)
    elif action == "draft":
        thread.draft = text(data.get("value"), 6000, empty=True)
    elif action == "rename":
        thread.title = text(data.get("value"), 100)
    elif action == "summary":
        thread.summary = text(data.get("value"), 2000, empty=True, name="会话摘要")
        thread.summary_sources = _summary_tags(thread) if thread.summary else []
    thread.revision += 1
    thread.save()
    return public_thread(thread)
