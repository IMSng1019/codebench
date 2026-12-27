"""Private time trials, with server-timed focus intervals and hand-entered rulings."""

import hashlib
import json
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from curriculum import LESSONS, PROBLEMS
from tutor.meter import cancel_all

from .http import Error, api, check_int, check_string, choice
from .models import Contest, ContestEvent, Notebook, PersonalProblem, Plan, Snapshot, Workspace
from .policy import active_check, active_contest, current_attempt, problem_exists
from .workspaces import _append, _initialize_external, project_at, validate_project

VERDICTS = ("AC", "WA", "CE", "RE", "TLE", "MLE", "OLE")
BOARD_FIELDS = (
    "reader",
    "implementer",
    "reviewer",
    "confirmed",
    "risk",
    "todo",
    "hypothesis",
    "counterexample",
    "excluded",
    "next",
    "queue",
    "inputs",
    "outputs",
    "bounds",
    "brute",
    "bottleneck",
    "estimate",
    "switchReason",
)
POST_FIELDS = ("reviewGap", "reviewCause", "reviewEvidence", "reviewAction")
QUEUE_ACTIONS = ("enqueue", "dequeue", "promote")
CORRECTIONS = ("editVerdict", "voidVerdict", "restoreVerdict")
ACTIONS = (
    "focus",
    "read",
    "queue",
    "handoff",
    "check",
    "verdict",
    "note",
    "break",
    "end",
    *QUEUE_ACTIONS,
)
AFTER = ("review", "reviewProblem", "plan", "practice", "lateVerdict")
MODES = ("closed", "mock", "formal")


def score(problems, events, penalty=20, counted=("WA", "RE", "TLE", "MLE", "OLE")):
    """Only explicit rulings count. On equal submission minutes preserve entry order."""
    table = {
        key: {"ref": key, "solved": False, "misses": 0, "minute": None, "penalty": 0}
        for key in problems
    }
    for event in sorted(events, key=lambda e: e["minute"]):
        key = event["ref"]
        if event["kind"] != "verdict" or key not in table or table[key]["solved"]:
            continue
        row = table[key]
        if event["detail"] == "AC":
            row["solved"] = True
            row["minute"] = event["minute"]
            row["penalty"] = row["minute"] + penalty * row["misses"]
        elif event["detail"] in counted:
            row["misses"] += 1
    return {
        "solved": sum(r["solved"] for r in table.values()),
        "penalty": sum(r["penalty"] for r in table.values()),
        "last": max((r["minute"] for r in table.values() if r["solved"]), default=None),
        "rows": list(table.values()),
    }


def clean_rules(data, mode):
    choice(mode, MODES)
    if not isinstance(data, dict):
        raise Error("赛制格式无效。")
    counted = data.get("counted", list(VERDICTS[1:2] + VERDICTS[3:]))
    if not isinstance(counted, list) or len(counted) > 6:
        raise Error("请核对罚时条件。")
    counted = list(dict.fromkeys(choice(v, VERDICTS[1:]) for v in counted))
    flags = {}
    for field in ("templates", "debug", "import", "selfTest", "external"):
        enabled = data.get(field, field == "selfTest" and mode != "formal")
        if type(enabled) is not bool:
            raise Error("比赛设置无效。")
        flags[field] = enabled if mode != "closed" or field == "selfTest" else False
    flags["debug"] = flags["debug"] and flags["selfTest"]
    return {
        "penalty": check_int(data.get("penalty", 20), 0, 180),
        "counted": counted,
        "ai": False,
        **flags,
    }


def _cutoff(row, now):
    return min(row.ends_at, row.finished_at or now, now)


def _seconds(row, when):
    return max(0, int((_cutoff(row, when) - row.created_at).total_seconds()))


def elapsed(row):
    return _seconds(row, timezone.now()) // 60


def _event(row, kind, ref, detail="", minute=None, *, now=None):
    now = now or timezone.now()
    return ContestEvent.objects.create(
        user=row.user,
        contest=row,
        kind=kind,
        problem_id=ref,
        detail=detail,
        minute=_seconds(row, now) // 60 if minute is None else minute,
        created_at=now,
    )


def _compact(row, now=None):
    now = now or timezone.now()
    finished = row.finished_at or (row.ends_at if row.ends_at <= now else None)
    return {
        "id": row.pk,
        "name": row.name,
        "mode": row.mode,
        "focus": row.focus,
        "created": row.created_at,
        "ends": row.ends_at,
        "finished": finished,
        "expired": bool(finished and finished >= row.ends_at),
        "minutes": int((row.ends_at - row.created_at).total_seconds() // 60),
        "problems": row.problems,
        "rules": row.rules,
    }


def _version(data):
    """Per-problem compare-and-set token, independent of the server clock and other boards."""
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _waiting(events):
    """The seat queue is a projection of the user's timeline, not a second writable copy."""
    waiting = []
    for e in events:
        ref = e["ref"]
        if e["kind"] == "enqueue" and ref not in waiting:
            waiting.append(ref)
        elif e["kind"] in ("dequeue", "focus", "queue") and ref in waiting:
            waiting.remove(ref)
        elif e["kind"] == "promote" and ref in waiting:
            position = waiting.index(ref)
            if position:
                waiting[position - 1], waiting[position] = ref, waiting[position - 1]
    return waiting


def _timing(row, events, now):
    """Count active focus, not keystrokes. A break never extends the actual deadline."""
    totals = dict.fromkeys(row.problems, 0)
    active, stamp, rest = None, 0, 0
    elapsed_seconds = _seconds(row, now)
    for e in events:
        if e["kind"] not in ("focus", "break", "end"):
            continue
        at = min(_seconds(row, e["created"]), elapsed_seconds)
        if active:
            totals[active] += at - stamp
        else:
            rest += at - stamp
        stamp = at
        active = e["ref"] if e["kind"] == "focus" and e["ref"] in totals else None
    if active:
        totals[active] += elapsed_seconds - stamp
    else:
        rest += elapsed_seconds - stamp
    return {
        "focusSeconds": totals,
        "elapsedSeconds": elapsed_seconds,
        "restSeconds": rest,
        "elapsed": elapsed_seconds // 60,
        "paused": not active and not row.finished_at and now < row.ends_at,
    }


def _source_snapshots(row, cutoff):
    return Snapshot.objects.filter(
        user=row.user,
        workspace__user=row.user,
        workspace__contest=row,
        workspace__problem_id__in=row.problems,
        created_at__lte=min(cutoff, row.ends_at),
    )


def _drafts(row, cutoff):
    # Do not disclose code, inputs or conversation attachments on the contest panel.
    drafts, seen = {}, set()
    rows = (
        _source_snapshots(row, cutoff)
        .order_by("-created_at", "-pk")
        .values("id", "workspace_id", "workspace__problem_id", "language", "version", "created_at")
    )
    for item in rows:
        if item["workspace_id"] in seen:
            continue
        seen.add(item["workspace_id"])
        drafts.setdefault(item["workspace__problem_id"], []).append(
            {
                "workspace": item["workspace_id"],
                "snapshot": item["id"],
                "version": item["version"],
                "language": item["language"],
                "saved": item["created_at"],
            }
        )
    return drafts


def _practice(row, ref, data):
    """Open an idempotent ordinary copy. Never edit the original or the user's main draft."""
    source = _source_snapshots(row, row.finished_at).get(
        pk=check_int(data.get("snapshot")), workspace__problem_id=ref
    )
    ws, created = Workspace.objects.get_or_create(
        user=row.user,
        contest=None,
        problem_id=ref,
        language=source.language,
        slot=f"copy-contest-{source.pk}",
    )
    if created:
        _append(
            ws, 0, validate_project(project_at(source)), "赛后复盘副本", current_attempt(row.user, ref)
        )
    return {"workspace": ws.pk, "created": created, "version": ws.head, "source": source.pk}


def render(row):
    now = timezone.now()
    events = [
        {
            "id": e.pk,
            "kind": e.kind,
            "ref": e.problem_id,
            "minute": e.minute,
            "detail": e.detail,
            "created": e.created_at,
        }
        for e in row.events.filter(user=row.user, problem_id__in=row.problems).order_by(
            "created_at", "pk"
        )
    ]
    names = dict(
        PersonalProblem.objects.filter(user=row.user, problem_id__in=row.problems).values_list(
            "problem_id", "title"
        )
    )
    info = _compact(row, now)
    return {
        **info,
        "events": events,
        "board": row.board,
        "boardVersions": {key: _version(row.board.get(key, {})) for key in row.problems},
        "review": row.review,
        "reviewVersion": _version(row.review),
        "names": {key: PROBLEMS.get(key, {}).get("title", names.get(key, key)) for key in row.problems},
        "score": score(row.problems, events, row.rules["penalty"], row.rules["counted"]),
        "waiting": _waiting(events),
        "drafts": _drafts(row, info["finished"]) if info["finished"] else {},
        "server": now,
        **_timing(row, events, now),
    }


def _paper_index(user):
    """Return printable labels and test status only, never notebook contents or source files."""
    from runs import services
    from runs.models import Template
    from runs.views import _template

    notebooks = Notebook.objects.filter(user=user, category__in=("template", "snippet", "bookmark"))
    materials = [
        {
            "title": LESSONS.get(note.lesson, {}).get("title", note.title)
            if note.category == "bookmark"
            else note.title,
            "type": note.category,
            "language": note.language,
            "version": f"v{note.version}",
            "status": "",
            "ref": note.problem_id or note.lesson,
            "sources": [],
        }
        for note in notebooks.only(
            "title", "category", "language", "version", "problem_id", "lesson"
        ).order_by("title", "pk")
    ]
    env = services.health()["environments"]
    for template in (
        Template.objects.filter(user=user)
        .select_related("user", "workspace", "latest")
        .order_by("name")
    ):
        status = _template(template, env)
        materials.append(
            {
                "title": template.name,
                "type": "suite",
                "language": template.example.get("language", ""),
                "version": status["version"] or "",
                "status": status["status"],
                "ref": template.problem_id,
                "sources": template.example.get("sources", []),
            }
        )
    return {"items": materials}


@api("GET")
def listing(request):
    if active_check(request.user):
        raise Error("检测中暂不可查看历史比赛。", 403)
    active = active_contest(request.user)
    if request.GET.get("sheet") == "1":
        if active:
            raise Error("计时期间不读取赛前资料。", 403)
        return _paper_index(request.user)
    return {
        "active": render(active) if active else None,
        "history": []
        if active
        else [_compact(r) for r in Contest.objects.filter(user=request.user).order_by("-created_at")],
        "fields": BOARD_FIELDS,
        "verdicts": VERDICTS,
    }


def _retry(user, data):
    previous = Contest.objects.get(user=user, id=check_int(data.get("retry")))
    if not previous.finished_at:
        raise Error("请先结束原场比赛。", 409)
    problems = data.get("problems", previous.problems)
    if not isinstance(problems, list) or any(ref not in previous.problems for ref in problems):
        raise Error("重练只可选取原场题目。")
    # A retake is training. Never revive a formal session or inherit its private context.
    return {
        "name": "重练 · " + previous.name.removeprefix("重练 · ")[:110],
        "mode": "closed",
        "problems": problems,
        "minutes": data.get("minutes", _compact(previous)["minutes"]),
        "rules": {
            "penalty": previous.rules["penalty"],
            "counted": previous.rules["counted"],
            "selfTest": True,
        },
    }


@api("POST")
@transaction.atomic
def start(request):
    user, data = request.user, request.data
    now = timezone.now()
    Contest.objects.filter(user=user, finished_at=None, ends_at__lte=now).update(
        finished_at=F("ends_at")
    )
    if active_contest(user) or active_check(user):
        raise Error("已有进行中的比赛或检测。", 409)
    if "retry" in data:
        data = _retry(user, data)
    mode = choice(data.get("mode", "closed"), MODES)
    problems = data.get("problems")
    if not isinstance(problems, list) or not 1 <= len(problems) <= 26:
        raise Error("请选 1–26 道题。")
    for ref in problems:
        check_string(ref, 240)
        if PROBLEMS.get(ref, {}).get("kind") == "quiz" or ref.startswith("lab:"):
            raise Error("限时题组请使用编程题，理解检查和教学实验不在此模式开放。")
        _initialize_external(user, ref)
        if not problem_exists(user, ref):
            raise Error("题目不可访问。", 404)
    if len(set(problems)) != len(problems):
        raise Error("题组中有重复题目。")
    row = Contest.objects.create(
        user=user,
        name=check_string(data.get("name"), 120).strip(),
        mode=mode,
        problems=problems,
        rules=clean_rules(data.get("rules", {}), mode),
        focus=problems[0],
        created_at=now,
        ends_at=now + timedelta(minutes=check_int(data.get("minutes", 90), 1, 1440)),
    )
    cancel_all(user)
    _event(row, "focus", row.focus, now=now)
    return render(row)


def _fields(data, *, review=False):
    if not isinstance(data, dict):
        raise Error("交接表格式无效。")
    allowed = set(POST_FIELDS) if review else set(BOARD_FIELDS) | {"checklist", "readChecks"}
    if data.keys() - allowed:
        raise Error("交接表包含未知字段。")
    out = {}
    for key, value in data.items():
        if key in ("checklist", "readChecks"):
            if (
                not isinstance(value, list)
                or len(value) > 24
                or not all(type(v) is bool for v in value)
            ):
                raise Error("检查表格式无效。")
            out[key] = value
        else:
            out[key] = check_string(value, 2000, empty=True)
    return out


def _save_notes(row, ref, action, data, *, late=False):
    if action == "review":
        before = row.review
        after = check_string(data.get("review", ""), 16000, empty=True)
    else:
        before = row.board.get(ref, {})
        patch = _fields(data.get("fields"), review=action == "reviewProblem")
        # A delayed autosave never rewrites the frozen seating record, event
        # times or score. The user can inspect it separately after the cutoff.
        if late:
            patch = {"late:" + key: value for key, value in patch.items()}
        after = {**before, **patch}
    if before == after:
        return
    if (late or "base" in data) and data.get("base") != _version(before):
        raise Error("其他标签页已保存新内容。你的修改仍保留在当前页，请先核对。", 409, "board_conflict")
    if action == "review":
        row.review = after
        row.save(update_fields=["review"])
    else:
        row.board[ref] = after
        row.save(update_fields=["board"])


def _verdict(row, ref, action, data, now):
    if action in ("voidVerdict", "restoreVerdict"):
        item = row.events.get(
            user=row.user,
            pk=check_int(data.get("event")),
            problem_id=ref,
            kind__in=("verdict", "voided"),
        )
        state = "voided" if action == "voidVerdict" else "verdict"
        if item.kind == state:
            return
        if "before" in data and data["before"] != [item.minute, item.detail]:
            raise Error("这条手记已被更新，请重新载入再更正。", 409)
        item.kind = state
        item.save(update_fields=["kind"])
        label = "撤回" if state == "voided" else "恢复"
        _event(row, "correction", ref, f"{label}第 {item.minute} 分钟的 {item.detail} 手记", now=now)
        return
    verdict = choice(data.get("detail"), VERDICTS, "手记结果")
    limit = _seconds(row, now) // 60
    minute = check_int(data.get("minute", limit), 0, limit, "提交分钟数")
    if action == "editVerdict":
        item = row.events.get(
            user=row.user, pk=check_int(data.get("event")), problem_id=ref, kind="verdict"
        )
        if (item.minute, item.detail) == (minute, verdict):
            return
        if "before" in data and data["before"] != [item.minute, item.detail]:
            raise Error("这条手记已被更新，请重新载入再更正。", 409)
        detail = f"第 {item.minute} 分钟 {item.detail} 改为第 {minute} 分钟 {verdict}"
        item.minute, item.detail = minute, verdict
        item.save(update_fields=["minute", "detail"])
        _event(row, "correction", ref, detail, now=now)
    else:
        _event(row, "verdict", ref, verdict, minute, now=now)


@api("GET", "POST")
@transaction.atomic
def session(request, pk):
    user = request.user
    current = active_contest(user)
    if active_check(user) or (current and current.pk != pk):
        raise Error("当前训练不允许读取历史比赛。", 403)
    row = Contest.objects.select_for_update().get(user=user, pk=pk)
    now = timezone.now()
    if not row.finished_at and row.ends_at <= now:
        row.finished_at = row.ends_at
        row.save(update_fields=["finished_at"])
    if request.method == "GET":
        return render(row)
    data = request.data
    ref = choice(data.get("ref", row.focus), row.problems)
    action = choice(data.get("action"), [*ACTIONS, *AFTER, "board", *CORRECTIONS])
    late = bool(row.finished_at and action == "board" and data.get("keepLateNote") is True)
    if row.finished_at and action not in (*AFTER, *CORRECTIONS) and not late:
        raise Error("本场计时已结束，正在进行的记录已封存。", 409, "contest_ended")
    if not row.finished_at and action in AFTER:
        raise Error("请先结束本场计时。", 409)
    if action in ("review", "reviewProblem", "board"):
        _save_notes(row, ref, action, data, late=late)
        if late:
            return {**render(row), "lateSaved": True}
    elif action in ("verdict", "lateVerdict", *CORRECTIONS):
        _verdict(row, ref, action, data, now)
    elif action == "practice":
        return _practice(row, ref, data)
    elif action == "plan":
        Plan.objects.update_or_create(
            user=user,
            kind="problem",
            ref=ref,
            defaults={
                "done": False,
                "pinned": True,
                "postponed_until": timezone.localdate() + timedelta(days=1),
                "reason": f"赛后补题 · {row.name}",
                "intent": "review" if ref in PROBLEMS else "problem",
            },
        )
    else:
        message = check_string(data.get("detail", ""), 600, empty=True)
        if action == "end":
            row.finished_at = now
            row.save(update_fields=["finished_at"])
        elif action in ("focus", "break"):
            previous = (
                row.events.filter(user=user, kind__in=("focus", "break"))
                .order_by("-created_at", "-pk")
                .first()
            )
            if (
                previous
                and previous.kind == action
                and (action == "break" or previous.problem_id == ref)
            ):
                unchanged = render(row)
                if action == "focus" and ref in unchanged["waiting"]:
                    _event(row, "queue", ref, "已上机", now=now)
                    return render(row)
                return unchanged
            if action == "focus":
                if data.get("handoff") and row.focus != ref:
                    reason = check_string(data["handoff"], 600)
                    _event(row, "handoff", row.focus, reason, now=now)
                row.focus = ref
                row.save(update_fields=["focus"])
        elif action in QUEUE_ACTIONS:
            prior = row.events.filter(user=user, problem_id__in=row.problems).order_by(
                "created_at", "pk"
            )
            waiting = _waiting(
                {"kind": a, "ref": r} for a, r in prior.values_list("kind", "problem_id")
            )
            if (
                (action == "enqueue" and ref in waiting)
                or (action != "enqueue" and ref not in waiting)
                or (action == "promote" and waiting[0] == ref)
            ):
                return render(row)
        _event(row, action, ref, message, now=now)
    return render(row)
