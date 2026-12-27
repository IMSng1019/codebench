"""Hooks used by learning, contests and the separate personal data archive."""

from django.db import transaction

from core.http import Error, check_int, choice
from core.policy import guard_ai

from . import memory, teaching
from .checks import items, text, topic, uid
from .memory import review_memories
from .meter import cancel_all
from .models import Memory, Thread, Turn

__all__ = ["cancel_all", "review_memories", "export_data", "import_data"]


def export_data(user, chats=False, memories=False):
    if chats or memories:
        guard_ai(user, "map", "archive")
    archive = {"version": 1}
    if chats:
        archive["chats"] = [
            {
                "key": str(thread.external_id),
                "scope": thread.scope,
                "subject": thread.subject,
                "title": thread.title,
                "summary": thread.summary,
                "draft": thread.draft,
                "turns": [
                    {
                        "mode": row.mode,
                        "hint": row.hint,
                        "question": row.question,
                        "answer": row.answer,
                        "level": row.level,
                        "created": row.created.isoformat(),
                    }
                    for row in thread.turns.all()
                ],
            }
            for thread in Thread.objects.filter(user=user).order_by("pk").prefetch_related("turns")
        ]
    if memories:
        if Memory.objects.filter(user=user, origin__isnull=False).exclude(origin__user=user).exists():
            raise Error("记忆来源和账号不匹配，未导出。", 403)
        archive["memories"] = [
            {
                "key": str(row.external_id),
                "kind": row.kind,
                "text": row.text,
                "skill": row.skill,
                "state": row.state,
                "pinned": row.pinned,
                "evidence": memory.evidence_ids(row),
                "evidenceRefs": [entry for entry in row.evidence if isinstance(entry, dict)],
                "expires": row.expires.isoformat() if row.expires else None,
                "verified": row.verified.isoformat(),
                "created": row.created.isoformat(),
                "origin": str(row.origin.external_id) if row.origin_id else None,
            }
            for row in Memory.objects.filter(user=user).order_by("pk").select_related("origin")
        ]
    return archive


def _conversation(data):
    scope, subject = topic(data)
    fields = dict(
        scope=scope,
        subject=subject,
        title=text(data.get("title"), 100),
        draft=text(data.get("draft", ""), 6000, empty=True),
        summary=text(data.get("summary", ""), 2000, empty=True),
        # Imported summaries are readable, but not eligible for context re-use.
        summary_sources=["archive"],
    )
    records = []
    for row in items(data.get("turns"), 10000):
        if not isinstance(row, dict):
            raise Error("会话记录格式无效。")
        created = memory.expiry(row.get("created"))
        if not created:
            raise Error("会话时间无效。")
        records.append(
            dict(
                question=text(row.get("question"), 6000),
                answer=text(row.get("answer"), 1048576, empty=True),
                mode=choice(row.get("mode"), teaching.MODES),
                hint=check_int(row.get("hint", 1), 1, 3),
                created=created,
                reusable=False,
            )
        )
    return fields, records


@transaction.atomic
def import_data(user, data, preview=True):
    if not isinstance(data, dict) or data.get("version", 1) != 1:
        raise Error("AI 备份格式无效。")
    guard_ai(user, "map", "archive")
    threads = {row.external_id: row for row in Thread.objects.filter(user=user)}
    known = set(Memory.objects.filter(user=user).values_list("external_id", flat=True))
    stats = {"chats": 0, "memories": 0, "conflicts": [], "skipped": 0}

    def skip(reason):
        stats["skipped"] += 1
        if len(stats["conflicts"]) < 100:
            stats["conflicts"].append(reason)

    for index, item in enumerate(items(data.get("chats", []), 5000), 1):
        if not isinstance(item, dict):
            raise Error("会话条目格式无效。")
        key = uid(item.get("key"))
        if key in threads:
            skip(f"会话 {index} 已存在，保留当前版本。")
            continue
        fields, records = _conversation(item)
        threads[key] = None
        if not preview:
            thread = threads[key] = Thread.objects.create(user=user, external_id=key, **fields)
            Turn.objects.bulk_create([Turn(thread=thread, **row) for row in records])
        stats["chats"] += 1

    for index, item in enumerate(items(data.get("memories", []), 250), 1):
        if not isinstance(item, dict):
            raise Error("记忆条目格式无效。")
        key = uid(item.get("key"))
        if key in known or len(known) >= 250:
            skip(f"记忆 {index} 重复或数量已达上限。")
            continue
        origin = uid(item["origin"]) if item.get("origin") else None
        if origin and origin not in threads:
            skip(f"记忆 {index} 缺少来源会话，不自动恢复。")
            continue
        try:
            fields = memory.fields(user, item, restoring=True)
            verified = memory.expiry(item.get("verified"))
            created = memory.expiry(item.get("created"))
            if not verified or not created:
                raise Error("记忆时间无效。")
        except Error as exc:
            skip(f"记忆 {index} 无法核对。{exc.message}")
            continue
        known.add(key)
        if not preview:
            # Consent to restore is distinct from consent to transmit.
            if fields["state"] == "active":
                fields["state"] = "paused"
            Memory.objects.create(
                user=user,
                external_id=key,
                origin=threads.get(origin),
                verified=verified,
                created=created,
                **fields,
            )
        stats["memories"] += 1
    return stats
