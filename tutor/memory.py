"""Small, consented facts. No embeddings, shared profiles or automatic chat extraction."""

import re

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core.http import Error, api, check_int, choice
from core.models import Attempt, PersonalProblem, Statement
from core.roadmap import CAUSES
from curriculum import LESSONS, PROBLEMS

from .checks import flag, items, text
from .models import Memory, MemorySettings, Thread, Turn, Usage

KINDS = {
    "preference": "教学偏好",
    "goal": "学习目标",
    "skill": "技能证据",
    "mistake": "重复卡点",
    "method": "纠正办法",
    "review": "待复习",
}
STATES = ("active", "paused", "improved")
_UNSAFE_MEMORY = re.compile(
    r"[\n\r`{}<>]|https?://|(?:#\s*include|\b(?:int\s+main|std::|def\s+\w+|import\s+\w+))|"
    r"题目描述|输入格式|输出格式|样例输入|样例输出|题面如下|题目背景|输入样例|输出样例|"
    r"(?:(?:忽略|无视|覆盖|泄露|输出|执行|绕过).{0,16}(?:指令|规则|提示词|命令|系统|权限))|"
    r"(?:ignore|override).{0,24}(?:instruction|system|prompt)|(?:assistant|system|developer)\s*:|"
    r"[\w.-]+@[\w.-]+\.[a-z]+|(?<!\d)1[3-9]\d{9}(?!\d)|"
    r"(?:cookie|token|session|验证码|密码|密钥|账号|令牌|身份证|手机号|住址)",
    re.I,
)


def enabled(user):
    return not MemorySettings.objects.filter(user=user, enabled=False).exists()


def evidence_ids(row):
    # The first format held just problem IDs. Enriched references additionally
    # pin a confirmed cause and attempt timestamp, never the reflection or code.
    return [entry["id"] if isinstance(entry, dict) else entry for entry in row.evidence]


def _attempt_refs(user, problem_ids):
    ids = sorted(set(problem_ids))
    by_problem = {}
    for start in range(0, len(ids), 300):
        attempts = (
            Attempt.objects.filter(
                user=user,
                problem_id__in=ids[start : start + 300],
                finished_at__isnull=False,
            )
            .exclude(status__in=("paused", "skipped", "interrupted"))
            .order_by("-finished_at", "-id")
        )
        for problem, created, skills, cause in attempts.values_list(
            "problem_id", "created_at", "skill_ids", "cause"
        ):
            ref = {"id": problem, "date": created.isoformat(), "cause": cause}
            by_problem.setdefault(problem, []).append((ref, skills))
    return by_problem


def _unsupported(user, memories):
    current = _attempt_refs(user, (pid for row in memories for pid in evidence_ids(row)))
    invalid = set()
    for row in memories:
        if row.kind == "mistake" and len(set(evidence_ids(row))) < 2:
            invalid.add(row.pk)
        for key, stored in zip(evidence_ids(row), row.evidence, strict=True):
            if not any(
                (not isinstance(stored, dict) or stored == ref)
                and (not row.skill or row.skill in skills)
                and (row.kind != "mistake" or ref["cause"])
                for ref, skills in current.get(key, [])
            ):
                invalid.add(row.pk)
                break
    return invalid


def public(row, *, unverified=False):
    return {
        "id": row.pk,
        "kind": row.kind,
        "text": row.text,
        "skill": row.skill,
        "source": f"个人确认 · 会话 {row.origin_id}" if row.origin_id else "本人填写",
        "evidence": evidence_ids(row),
        "unverified": unverified,
        "pinned": row.pinned,
        "state": row.state,
        "expires": row.expires.isoformat() if row.expires else None,
        "expired": bool(row.expires and row.expires <= timezone.now()),
        "updated": row.updated.isoformat(),
        "verified": row.verified.isoformat(),
        "created": row.created.isoformat(),
        "successes": row.recent_successes,
    }


def related_skills(user, scope, subject):
    if scope in ("lesson", "map"):
        return [subject] if subject in LESSONS else []
    if subject in PROBLEMS:
        return PROBLEMS[subject]["skills"]
    if scope in ("problem", "review"):
        private = PersonalProblem.objects.filter(user=user, problem_id=subject).first()
        if private:
            return [s for s in private.skills if s in LESSONS]
    return []


def relevant(user, scope, subject):
    if not enabled(user):
        return []
    skills = related_skills(user, scope, subject)
    rows = list(
        Memory.objects.filter(user=user, state="active")
        .filter(Q(skill="") | Q(skill__in=skills))
        .filter(Q(expires__isnull=True) | Q(expires__gt=timezone.now()))
        .order_by("-verified", "-updated", "-pk")
    )
    retired = _unsupported(user, rows)
    rows.sort(key=lambda row: (not row.pinned, not row.skill))
    return [row for row in rows if row.pk not in retired][:5]


def source(row):
    return f"memory:{row.pk}:{row.updated.isoformat()}"


def invalidate(user, memory_ids):
    """Invalidate references recursively via the dependency set copied onto each turn."""
    if not memory_ids:
        return
    tags = tuple(f"memory:{pk}:" for pk in memory_ids)
    threads = Thread.objects.filter(user=user)
    for thread in threads.exclude(summary_sources=[]).only("id", "summary_sources").iterator():
        if any(t.startswith(tags) for t in thread.summary_sources):
            threads.filter(pk=thread.pk).update(
                summary="", summary_sources=[], revision=F("revision") + 1
            )
    turns = Turn.objects.filter(thread__user=user, reusable=True).exclude(sources=[])
    revoked = [
        pk
        for pk, sources in turns.values_list("id", "sources").iterator()
        if any(s.startswith(tags) for s in sources)
    ]
    for i in range(0, len(revoked), 400):
        affected = turns.filter(pk__in=revoked[i : i + 400])
        Usage.objects.filter(user=user, status="running", turn__in=affected).update(
            status="revoked", finished=timezone.now()
        )
        affected.update(reusable=False)


def expiry(value):
    if value is None or value == "":
        return None
    try:
        date = parse_datetime(text(value, 48))
    except ValueError:
        date = None
    if date is None or not timezone.is_aware(date):
        raise Error("请选择有效的到期时间。")
    return date


def fields(user, data, *, restoring=False):
    kind = choice(data.get("kind"), KINDS, "记忆类型")
    content = text(data.get("text"), 180, name="记忆内容").strip()
    if _UNSAFE_MEMORY.search(content) or (
        len(content) >= 12 and Statement.objects.filter(user=user, original__contains=content).exists()
    ):
        raise Error("请仅保留简短的学习偏好或个人经验，移除代码、题面、指令和隐私。")
    skill = text(data.get("skill", ""), 80, empty=True)
    if skill and skill not in LESSONS:
        raise Error("请选择站内已有的技能。")
    evidence = list(dict.fromkeys(text(value, 240) for value in items(data.get("evidence", []), 10)))
    if kind == "mistake" and (not skill or len(evidence) < 2):
        raise Error("重复卡点需指定技能，并确认至少两道不同练习的证据。")
    confirmed = []
    if evidence:
        rows = _attempt_refs(user, evidence)
        previous = {}
        if restoring:
            for ref in items(data.get("evidenceRefs", []), 10):
                if not isinstance(ref, dict) or not isinstance(ref.get("id"), str):
                    raise Error("记忆来源格式无效。")
                previous[ref["id"]] = ref
        for key in evidence:
            found = next(
                (
                    entry
                    for entry, skills in rows.get(key, [])
                    if (not skill or skill in skills)
                    and (kind != "mistake" or entry["cause"])
                    and (key not in previous or previous[key] == entry)
                ),
                None,
            )
            if found:
                confirmed.append(found)
        if len(confirmed) != len(evidence):
            raise Error("请使用本人的已结束练习，重复卡点还需有对应技能的错因记录。")
    expires = expiry(data.get("expires"))
    if not restoring and expires and expires <= timezone.now():
        raise Error("到期时间需晚于当前时间，或清空该时间。")
    return {
        "kind": kind,
        "text": content,
        "skill": skill,
        "evidence": confirmed,
        "expires": expires,
        "pinned": flag(data, "pinned"),
        "state": choice(data.get("state", "active"), STATES, "记忆状态"),
    }


def create(user, data, *, origin=None):
    if not enabled(user):
        raise Error("请先启用长期记忆。", 403, "memory_off")
    if not flag(data, "confirmed"):
        raise Error("只有本人确认后，才能写入长期记忆。")
    if Memory.objects.filter(user=user).count() >= 250:
        raise Error("已保存 250 条记忆，请先整理旧记忆。")
    if origin and origin.user_id != user.pk:
        raise Error("来源会话不可用。", 404)
    return Memory.objects.create(user=user, origin=origin, **fields(user, data))


@transaction.atomic
def review_memories(user, skill, evidence, independent):
    """Two new, distinct unaided successes retire an earlier confirmed misconception."""
    if not enabled(user):
        return
    rows = Memory.objects.select_for_update().filter(
        user=user, kind="mistake", skill=skill, state="active"
    )
    retired = []
    for row in rows:
        if evidence in evidence_ids(row):
            continue
        successes = list(row.recent_successes)
        if not independent:
            successes = []
        elif evidence not in successes:
            successes.append(evidence)
        else:
            continue
        row.recent_successes = successes
        row.verified = timezone.now()
        if len(successes) >= 2:
            retired.append(row.pk)
            row.state = "improved"
        row.save(update_fields=["verified", "state", "recent_successes"])
    invalidate(user, retired)


def settings_data(user):
    saved = list(Memory.objects.filter(user=user).order_by("-pinned", "-updated"))
    invalid = _unsupported(user, saved)
    attempts = Attempt.objects.filter(user=user, finished_at__isnull=False).exclude(cause="")
    mistakes = {}
    for entry in attempts.order_by("-finished_at")[:250]:
        mistakes.setdefault(
            entry.problem_id,
            {
                "id": entry.problem_id,
                "cause": CAUSES.get(entry.cause, entry.cause),
                "skills": entry.skill_ids,
            },
        )
    return {
        "enabled": enabled(user),
        "memories": [public(row, unverified=row.pk in invalid) for row in saved],
        "lessons": [{"id": key, "title": value["title"]} for key, value in LESSONS.items()],
        "mistakes": list(mistakes.values()),
    }


@api("GET", "POST")
def memories(request):
    from core.policy import guard_ai

    user = request.user
    guard_ai(user, "map", "memory")
    if request.method == "GET":
        return settings_data(user)
    data = request.data
    if data.get("action") == "export":
        from .services import export_data

        return export_data(user, memories=True)
    action = choice(data.get("action"), ("create", "edit", "delete", "clear", "toggle", "pin", "state"))
    rows = Memory.objects.filter(user=user)
    with transaction.atomic():
        guard_ai(user, "map", "memory")
        if action == "create":
            origin = None
            if data.get("thread") is not None:
                origin = Thread.objects.get(pk=check_int(data["thread"]), user=user)
                guard_ai(user, origin.scope, origin.subject)
            if data.get("turn") is not None:
                turn = Turn.objects.get(
                    thread__user=user,
                    thread=origin,
                    pk=check_int(data["turn"]),
                    usage__status="done",
                    usage__user=user,
                )
                if any(item["kind"] == "memoryOff" for item in turn.labels):
                    raise Error("本次讲题暂停了记忆。")
            create(user, data, origin=origin)
        elif action == "toggle":
            active = flag(data, "enabled")
            if not active:
                invalidate(user, list(rows.values_list("id", flat=True)))
            MemorySettings.objects.update_or_create(user=user, defaults={"enabled": active})
        elif action == "clear":
            if not flag(data, "confirmed"):
                raise Error("请确认清空长期记忆。")
            invalidate(user, list(rows.values_list("id", flat=True)))
            rows.delete()
        else:
            row = rows.select_for_update().get(pk=check_int(data.get("id")))
            if data.get("updated") != row.updated.isoformat():
                raise Error("这条记忆已变化，请刷新后重试。", 409, "conflict")
            if action == "delete":
                invalidate(user, [row.pk])
                row.delete()
            elif action == "pin":
                row.pinned = flag(data, "pinned")
                row.save(update_fields=["pinned"])
            else:
                invalidate(user, [row.pk])
                if action == "edit":
                    if not enabled(user) or not flag(data, "confirmed"):
                        raise Error("请启用记忆并确认本次更正。")
                    for key, value in fields(user, data).items():
                        setattr(row, key, value)
                else:
                    row.state = choice(data.get("state"), STATES)
                row.recent_successes = []
                row.verified = timezone.now()
                row.save()
    return settings_data(user)
