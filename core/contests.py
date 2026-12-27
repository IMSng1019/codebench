"""Local, individual time trials. All submission results below are entered by hand."""

from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from tutor.meter import cancel_all

from .http import Error, api, check_int, check_string, choice
from .models import Contest, ContestEvent, Plan
from .policy import active_check, active_contest, problem_exists
from .problems import meta
from .workspaces import _initialize_external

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
)
ACTIONS = ("focus", "read", "queue", "handoff", "check", "verdict", "note", "break", "end")


def score(problems, events, penalty=20, counted=("WA", "RE", "TLE", "MLE", "OLE")):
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
    return {
        "penalty": check_int(data.get("penalty", 20), 0, 180),
        "counted": counted,
        "ai": False,
        **flags,
    }


def elapsed(row):
    return int(
        ((row.finished_at or min(row.ends_at, timezone.now())) - row.created_at).total_seconds() // 60
    )


def _event(row, kind, ref, detail="", minute=None):
    return ContestEvent.objects.create(
        user=row.user,
        contest=row,
        kind=kind,
        problem_id=ref,
        detail=detail,
        minute=elapsed(row) if minute is None else minute,
    )


def _compact(row):
    return {
        "id": row.pk,
        "name": row.name,
        "mode": row.mode,
        "focus": row.focus,
        "created": row.created_at,
        "ends": row.ends_at,
        "finished": row.finished_at or (row.ends_at if row.ends_at <= timezone.now() else None),
        "minutes": int((row.ends_at - row.created_at).total_seconds() // 60),
        "problems": row.problems,
        "rules": row.rules,
    }


def render(row):
    events = [
        {
            "id": e.pk,
            "kind": e.kind,
            "ref": e.problem_id,
            "minute": e.minute,
            "detail": e.detail,
            "created": e.created_at,
        }
        for e in row.events.filter(user=row.user).order_by("created_at", "pk")
    ]
    return {
        **_compact(row),
        "events": events,
        "board": row.board,
        "review": row.review,
        "names": {key: meta(row.user, key)["title"] for key in row.problems},
        "score": score(row.problems, events, row.rules["penalty"], row.rules["counted"]),
        "elapsed": elapsed(row),
        "server": timezone.now(),
    }


@api("GET")
def listing(request):
    if active_check(request.user):
        raise Error("检测中暂不可查看历史比赛。", 403)
    active = active_contest(request.user)
    return {
        "active": render(active) if active else None,
        "history": []
        if active
        else [_compact(r) for r in Contest.objects.filter(user=request.user).order_by("-created_at")],
        "fields": BOARD_FIELDS,
        "verdicts": VERDICTS,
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
    if data.get("retry"):
        previous = Contest.objects.get(user=user, id=check_int(data.get("retry")))
        data = {**_compact(previous), **data, "name": "重练 · " + previous.name[:100]}
    mode = choice(data.get("mode", "closed"), ("closed", "mock", "formal"))
    problems = data.get("problems")
    if not isinstance(problems, list) or not 1 <= len(problems) <= 26:
        raise Error("请选 1–26 道题。")
    for ref in problems:
        check_string(ref, 240)
        _initialize_external(user, ref)
        if not problem_exists(user, ref):
            raise Error("题目不可访问。", 404)
    if len(set(problems)) != len(problems):
        raise Error("题组中有重复题目。")
    row = Contest.objects.create(
        user=user,
        name=check_string(data.get("name"), 120),
        mode=mode,
        problems=problems,
        rules=clean_rules(data.get("rules", {}), mode),
        focus=problems[0],
        created_at=now,
        ends_at=now + timedelta(minutes=check_int(data.get("minutes", 90), 1, 1440)),
    )
    cancel_all(user)
    _event(row, "focus", row.focus)
    return render(row)


def _fields(data):
    if not isinstance(data, dict) or data.keys() - set(BOARD_FIELDS) - {"checklist"}:
        raise Error("交接表包含未知字段。")
    out = {
        key: check_string(value, 2000, empty=True) for key, value in data.items() if key != "checklist"
    }
    if "checklist" in data:
        items = data["checklist"]
        if not isinstance(items, list) or len(items) > 24 or not all(type(v) is bool for v in items):
            raise Error("检查表格式无效。")
        out["checklist"] = items
    return out


@api("GET", "POST")
@transaction.atomic
def session(request, pk):
    user = request.user
    current = active_contest(user)
    if active_check(user) or current and current.pk != pk:
        raise Error("当前训练不允许读取历史比赛。", 403)
    row = Contest.objects.get(user=user, pk=pk)
    if not row.finished_at and row.ends_at <= timezone.now():
        row.finished_at = row.ends_at
        row.save(update_fields=["finished_at"])
    if request.method == "GET":
        return render(row)
    data = request.data
    ref = choice(data.get("ref", row.focus), row.problems)
    action = choice(data.get("action"), [*ACTIONS, "board", "review", "plan"])
    if row.finished_at:
        if action == "review":
            row.review = check_string(data.get("review", ""), 16000, empty=True)
            row.save(update_fields=["review"])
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
                },
            )
        else:
            raise Error("本场计时已结束。", 409)
        return render(row)
    if action == "board":
        row.board[ref] = {**row.board.get(ref, {}), **_fields(data.get("fields"))}
        row.save(update_fields=["board"])
    else:
        message = check_string(data.get("detail", ""), 600, empty=True)
        minute = None
        if action == "end":
            row.finished_at = timezone.now()
            row.save(update_fields=["finished_at"])
        elif action == "focus":
            row.focus = ref
            row.save(update_fields=["focus"])
        elif action == "verdict":
            choice(message, VERDICTS)
            minute = check_int(data.get("minute", elapsed(row)), 0, elapsed(row), "提交分钟数")
        _event(row, action, ref, message, minute)
    return render(row)
