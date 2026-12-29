"""Evidence, attempt lifetimes, review scheduling and auditable rewards."""

import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from curriculum import LESSON_EXPOSURES, LESSONS, PROBLEM_EXPOSURES, PROBLEMS
from tutor.services import cancel_all, review_memories

from . import roadmap
from .http import Error, api, audit, check_int, check_string, choice
from .models import Attempt, Evidence, PersonalProblem, Plan, Profile, Reward, RewardRules
from .policy import (
    active_check,
    active_contest,
    current_attempt,
    problem_exists,
    quiz_response,
    record_help,
    study_allowed,
)
from .workspaces import restore_recent

REWARDS = {
    "lesson": (5, "通过理解检查"),
    "independent": (10, "首次独立完成"),
    "recall": (5, "到期独立重做"),
    "regression": (5, "修复并通过回归"),
}
RULE_VERSION = 1
LEVEL_SIZE = 100
RATINGS = ("independent", "hint", "forgot", "unsure")
VERDICTS = ("", "未提交", "AC", "WA", "CE", "TLE", "MLE", "RE", "OLE", "部分通过", "其他")
STATUSES = ("未学", "学习中", "练习中", "待复习", "已掌握")


def reward_rules(at=None):
    versions = RewardRules.objects.order_by("-version")
    if at:
        versions = versions.filter(created_at__lte=at)
    latest = versions.first()
    return {
        "version": latest.version if latest else RULE_VERSION,
        "items": [
            {
                "id": key,
                "label": label,
                "points": latest.amounts.get(key, default) if latest else default,
            }
            for key, (default, label) in REWARDS.items()
        ],
    }


@api("GET", "POST", staff=True)
@transaction.atomic
def change_rewards(request):
    policy = reward_rules()
    if request.method == "GET":
        return policy
    if check_int(request.data.get("version")) != policy["version"]:
        raise Error("规则已在其他设备更改，请刷新后重新核对。", 409, "conflict")
    changes = request.data.get("amounts")
    if not isinstance(changes, dict) or set(changes) != set(REWARDS):
        raise Error("请提供全部奖励类别。")
    amounts = {k: check_int(v, 0, 100, "经验分值") for k, v in changes.items()}
    if any(row["points"] != amounts[row["id"]] for row in policy["items"]):
        row = RewardRules.objects.create(
            version=policy["version"] + 1, author=request.user, amounts=amounts
        )
        audit(request.user, "rewards.revise", row.version)
    return reward_rules()


def award(user, rule, key, ref, attempt=None):
    policy = reward_rules(at=attempt.finished_at if attempt else None)
    amount = next(row["points"] for row in policy["items"] if row["id"] == rule)
    # The rule version records attribution, not identity. A new tariff must never re-pay a past fact.
    row, _ = Reward.objects.get_or_create(
        user=user,
        event=f"{rule}:{key}",
        defaults={
            "rule": rule,
            "rule_version": policy["version"],
            "amount": amount,
            "ref": ref,
            "attempt": attempt,
        },
    )
    if not row.valid or row.attempt_id != (attempt.pk if attempt else None):
        row.valid = True
        row.attempt = attempt
        row.save(update_fields=["valid", "attempt"])
    return row


def _day(value):
    return timezone.localdate(value)


def _dict(row):
    return {
        "id": row.pk,
        "ref": row.problem_id,
        "status": row.status,
        "mode": row.mode,
        "verified": bool(row.verified_at),
        "date": _day(row.finished_at or row.created_at),
        "skills": row.skill_ids,
        "dimensions": row.dimensions,
        "help": row.help_level,
        "cause": row.cause,
        "rating": row.self_rating,
    }


def _review_version(row):
    """Compare the last submitted journal, independent of the course edition and runner."""
    fields = (
        row.user_id,
        row.pk,
        row.status,
        row.cause,
        row.method,
        row.reflection,
        row.self_rating,
        row.elapsed,
        row.breaks,
        row.external,
        row.skill_ids,
        row.dimensions,
    )
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def detail(row):
    return {
        **_dict(row),
        "created": row.created_at,
        "finished": row.finished_at,
        "verifiedBy": row.verified_by,
        "method": row.method,
        "elapsed": row.elapsed,
        "breaks": row.breaks,
        "reflection": row.reflection,
        "external": row.external,
        "groups": row.failed_groups,
        "revisited": row.revisited,
        "helpLog": row.help_log,
        "version": row.content_version,
        "reviewVersion": _review_version(row),
    }


def _limits(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile, profile.intervals or roadmap.DEFAULT_INTERVALS


def _project_records(user, rows):
    """Freeze prior exposure at the verified version, never at a later debrief."""
    exposures = dict(
        Evidence.objects.filter(user=user, kind="exposure").values_list("ref", "created_at")
    )
    terms = dict(
        Evidence.objects.filter(user=user, kind="review_terms").values_list("attempt_id", "detail")
    )
    diagnoses = {
        attempt: info
        for attempt, info in Evidence.objects.filter(user=user, kind="diagnostic").values_list(
            "attempt_id", "detail"
        )
        if info.get("correct")
    }
    seen = set()
    helped = set()
    out = []
    for row in rows:
        if not row.finished_at:
            continue
        key = row.problem_id
        grade_time = row.verified_at or row.finished_at
        if (
            exposures.get(key)
            and exposures[key] <= grade_time
            or row.help_level >= 2
            or row.self_rating == "hint"
        ):
            helped.add(key)
        entry = _dict(row)
        policy = terms.get(row.pk, {})
        date_limit = policy.get("not_before")
        entry.update(
            novel=key not in seen and key not in helped and not row.revisited,
            prior_help=key in helped,
            diagnosed=diagnoses.get(row.pk, {}).get("cause") == row.cause,
            intervals=policy.get("intervals"),
            not_before=date.fromisoformat(date_limit) if date_limit else None,
        )
        out.append(entry)
        seen.add(key)
    return out


def _reconcile(user, ref):
    """Re-evaluate eligible events, keeping the original award amounts and audit IDs."""
    _, intervals = _limits(user)
    rows = list(
        Attempt.objects.filter(user=user, problem_id=ref, finished_at__isnull=False).order_by(
            "finished_at", "pk"
        )
    )
    records = _project_records(user, rows)
    _, recalls = roadmap.replay_schedule(records, intervals)
    first = None
    valid = []
    for row, record in zip(rows, records, strict=True):
        if not row.verified_at or row.status != "independent":
            continue
        if first is None and not record["prior_help"]:
            first = award(user, "independent", ref, ref, row)
            valid.append(first.pk)
        if row.pk in recalls:
            key = f"{ref}:{recalls[row.pk].isoformat()}"
            valid.append(award(user, "recall", key, ref, row).pk)
    Reward.objects.filter(user=user, ref=ref, rule__in=["independent", "recall"], valid=True).exclude(
        pk__in=valid
    ).update(valid=False)


def _set_last(user, kind, key):
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.last_kind, profile.last_ref = kind, key
    profile.save(update_fields=["last_kind", "last_ref"])


def _active(user):
    contest, exam = active_contest(user), active_check(user)
    return {
        "exam": exam.problem_id if exam else None,
        "contest": None
        if not contest
        else {
            "id": contest.pk,
            "name": contest.name,
            "focus": contest.focus,
            "ends": contest.ends_at,
            "problems": contest.problems,
            "rules": contest.rules,
            "mode": contest.mode,
        },
    }


@api("GET")
def activity(request):
    return {**_active(request.user), "user": request.user.pk, "server": timezone.now()}


@api("GET")
def catalog(request):
    study_allowed(request.user)
    keys = (
        "id",
        "title",
        "chapter",
        "skills",
        "version",
        "minutes",
        "prerequisites",
        "source",
        "scope",
        "intro",
        "keywords",
        "guided",
        "variants",
        "tools",
        "reading",
    )
    return {
        "lessons": [
            {
                **{k: item[k] for k in keys},
                "guidedMinutes": PROBLEMS[item["guided"]]["minutes"],
                "guidedKind": PROBLEMS[item["guided"]]["kind"],
            }
            for item in LESSONS.values()
        ],
        "goals": roadmap.GOALS,
        "dimensions": roadmap.DIMENSIONS,
        "causes": roadmap.CAUSES,
        "verdicts": VERDICTS,
        "states": STATUSES,
    }


@api("POST")
@transaction.atomic
def lesson(request):
    user, data = request.user, request.data
    study_allowed(user)
    ref = choice(data.get("ref"), LESSONS, "课程")
    obj = LESSONS[ref]
    for key in LESSON_EXPOSURES.get(ref, []):
        note_exposure(user, key, "lesson:" + ref)
    example = PROBLEMS[obj["guided"]]
    remember = data.get("remember", True)
    item, _ = Evidence.objects.get_or_create(
        user=user,
        key="visit:" + ref,
        defaults={"kind": "visit" if remember else "preview", "ref": ref, "version": obj["version"]},
    )
    if remember:
        # A quick lookup can save a prediction without taking over the learning queue.
        if item.kind == "preview":
            item.kind = "visit"
            item.save(update_fields=["kind"])
        _set_last(user, "lesson", ref)
    return {
        **obj,
        "quiz": {k: obj["quiz"][k] for k in ("question", "options")},
        "guidedTitle": example["title"],
        "guidedMinutes": example["minutes"],
        "guidedKind": example["kind"],
        "hasCode": bool(example["code"]),
        "completed": Evidence.objects.filter(user=user, key="lesson:" + ref).exists(),
        "progress": {k: v for k, v in item.detail.items() if k != "revision"},
        "progressRevision": item.detail.get("revision", 0),
    }


@api("POST")
@transaction.atomic
def mark_lessons(request):
    """Update only the personal checklist. Never open lessons or issue quiz credit."""
    user, data = request.user, request.data
    study_allowed(user)
    items, done = data.get("items"), data.get("done")
    undo = set(data) == {"items", "undo"} and data["undo"] is True
    if not undo and (set(data) != {"items", "done"} or type(done) is not bool):
        raise Error("请选择标为完成或取消完成。")
    if not isinstance(items, list) or not 1 <= len(items) <= len(LESSONS):
        raise Error("请先选出想标记的课程。")
    versions = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"ref", "version"}:
            raise Error("课程信息不完整，请重新选择。")
        ref = choice(item["ref"], LESSONS, "课程")
        if ref in versions:
            raise Error("同一节课只需选一次。")
        versions[ref] = check_int(item["version"], 0, name="进度版本")

    current = {
        row.ref: row for row in Evidence.objects.filter(user=user, kind="completion", ref__in=versions)
    }
    saved = {}
    for ref, expected in versions.items():
        row = current.get(ref)
        version = row.version if row else 0
        if not undo and row and row.detail.get("done") is done and version - expected in (0, 1):
            saved[ref] = version
            continue
        if version != expected or (undo and (not row or "previous" not in row.detail)):
            raise Error(
                f"「{LESSONS[ref]['title']}」的进度已在其他页面更改。请核对最新进度再试。",
                409,
                "stale",
            )
        # Undo restores the original choice, including automatic progress (None).
        # Keep the version even on reversal, so old devices/archives cannot revive a mark.
        detail = (
            {"done": row.detail["previous"]}
            if undo
            else {"done": done, "previous": row.detail.get("done") if row else None}
        )
        Evidence.objects.update_or_create(
            user=user,
            key="completion:" + ref,
            defaults={
                "kind": "completion",
                "ref": ref,
                "version": version + 1,
                "detail": detail,
            },
        )
        saved[ref] = version + 1
    return {"versions": saved}


def _demo_state(ref, demo):
    if not isinstance(demo, dict):
        raise Error("手算步骤不完整。")
    if ref == "prefix" and set(demo) == {"left", "right", "pos"}:
        left = check_int(demo["left"], 1, 4, "左端点")
        check_int(demo["right"], left, 4, "右端点")
        check_int(demo["pos"], 0, 4, "天数")
    elif ref == "binary" and set(demo) == {"target", "last", "pos"}:
        target = check_int(demo["target"], 0, 6, "查找的数")
        if target == 4 or type(demo["last"]) is not bool:
            raise Error("请重新选择二分条件。")
        check_int(demo["pos"], 0, 3, "二分步数")
    else:
        raise Error("手算步骤和这节课对不上，请重新打开课程。")
    return demo


@api("POST")
@transaction.atomic
def step(request):
    study_allowed(request.user)
    data = request.data
    ref = choice(data.get("ref"), LESSONS, "课程")
    row = Evidence.objects.get(user=request.user, key="visit:" + ref)
    expected = check_int(data.get("revision", 0), 0, name="手算版本")
    draft = {
        "step": check_int(data.get("step"), 0, len(LESSONS[ref]["trace"]["rows"])),
        "prediction": check_string(data.get("prediction", ""), 1000, empty=True),
    }
    if "demo" in data:
        draft["demo"] = _demo_state(ref, data["demo"])
    if "section" in data:
        sections = ["start", "steps", "trace", "proof", "quiz"]
        if ref in ("prefix", "binary"):
            sections.append("demo")
        draft["section"] = choice(data["section"], sections, "阅读位置")
    # The content edition and the student's edit sequence are independent.
    revision = row.detail.get("revision", 0)
    if row.detail == {**draft, "revision": revision} and revision - expected in (0, 1):
        return {"ok": True, "revision": revision}
    if expected != revision:
        raise Error("另一页已经保存了新内容。请对照两份手算，再选择保留哪份。", 409, "stale")
    row.detail = {**draft, "revision": revision + 1}
    row.save(update_fields=["detail"])
    return {"ok": True, "revision": revision + 1}


@api("POST")
@transaction.atomic
def quiz(request):
    user, data = request.user, request.data
    kind = choice(data.get("kind"), ("lesson", "problem"))
    if kind == "lesson":
        study_allowed(user)
        ref = choice(data.get("ref"), LESSONS)
        item = LESSONS[ref]
    else:
        ref = choice(data.get("ref"), PROBLEMS)
        item = PROBLEMS[ref]
        if active_contest(user) or (active_check(user) and active_check(user).problem_id != ref):
            raise Error("当前训练不允许回答此题。", 403)
    question = item["quiz"]
    if not question:
        raise Error("这道题需要在工作台运行自测。")
    ans = check_int(data.get("answer"), 0, len(question["options"]) - 1)
    correct = question["answer"] == ans
    if kind == "lesson":
        if correct:
            Evidence.objects.get_or_create(
                user=user,
                key="lesson:" + ref,
                defaults={
                    "kind": "lesson",
                    "ref": ref,
                    "version": item["version"],
                    "detail": {"answer": ans},
                },
            )
            award(user, "lesson", ref, ref)
            reopened = Evidence.objects.filter(user=user, key="completion:" + ref).first()
            if reopened and reopened.detail.get("done") is False:
                reopened.detail = {}
                reopened.version += 1
                reopened.save(update_fields=["detail", "version"])
            Plan.objects.filter(user=user, kind="lesson", ref=ref).update(done=True)
        else:
            Evidence.objects.update_or_create(
                user=user,
                key="retry:" + ref,
                defaults={
                    "kind": "retry",
                    "ref": ref,
                    "version": item["version"],
                    "detail": {"answer": ans},
                },
            )
    else:
        if "attempt" in data:
            row = Attempt.objects.filter(
                user=user, pk=check_int(data["attempt"]), problem_id=ref, finished_at=None
            ).first()
            if not row:
                raise Error("这次练习已结束或已切换。请重新打开题目再作答。", 409, "stale")
        else:
            row = current_attempt(user, ref)
        if row.answer is not None and row.mode == "independent":
            raise Error("本次检测已经作答，请先结束检测。", 409)
        if row.verified_at and row.answer != ans:
            raise Error("这次练习已经答对了。可以去复盘，或重新打开题目查看选择。", 409)
        if not row.verified_at:
            row.answer = ans
            if correct:
                row.verified_at = timezone.now()
                row.verified_by = f"quiz:{row.pk}"
            else:
                row.failed_groups = ["理解检查"]
                if row.mode != "independent":
                    row.help_level = max(row.help_level, 3)
            row.save()
        if row.mode == "independent":
            return quiz_response(row)
        for target in PROBLEM_EXPOSURES.get(ref, []):
            note_exposure(user, target, "quiz:" + ref)
    return {"correct": correct, "explanation": question["explanation"], "answer": question["answer"]}


@api("POST")
@transaction.atomic
def help_content(request):
    user, data = request.user, request.data
    study_allowed(user)
    ref = choice(data.get("ref"), PROBLEMS, "题目")
    problem = PROBLEMS[ref]
    kind = choice(data.get("kind"), ("hint", "solution", "example", "stuck"))
    if kind == "hint":
        level = check_int(data.get("level"), 1, 3)
        record_help(user, "problem", ref, (2, 3, 5)[level - 1], f"hint:{level}")
        return {"text": problem["hints"][level - 1], "level": level}
    if kind == "stuck":
        cause = choice(data.get("cause"), roadmap.RESCUE)
        skill, title, text, _ = roadmap.RESCUE[cause]
        record_help(user, "problem", ref, 2, "stuck:" + cause)
        return {"lesson": skill, "title": title, "text": text}
    if kind == "example" and problem["independent"]:
        raise Error("这道题是独立练习。")
    record_help(user, "problem", ref, 6, "solution")
    for target in PROBLEM_EXPOSURES.get(ref, []):
        note_exposure(user, target, "problem:" + ref)
    return {k: problem[k] for k in ("solution", "mistake", "review", "code", "quiz")}


def note_exposure(user, ref, source):
    Evidence.objects.get_or_create(
        user=user,
        key="exposure:" + ref,
        defaults={
            "kind": "exposure",
            "ref": ref,
            "detail": {"source": source},
        },
    )
    if Attempt.objects.filter(user=user, problem_id=ref, finished_at=None).exists():
        record_help(user, "problem", ref, 5, source)


@api("POST")
@transaction.atomic
def context_help(request):
    study_allowed(request.user)
    ref = check_string(request.data.get("ref"), 240)
    if not problem_exists(request.user, ref):
        raise Error("未找到题目。", 404)
    source = choice(request.data.get("source"), ("course", "stuck"))
    record_help(request.user, "problem", ref, 2, source)
    return {"ok": True}


@api("GET")
def attempt_info(request, pk):
    row = Attempt.objects.get(pk=pk, user=request.user)
    exam = active_check(request.user)
    if active_contest(request.user) or exam and exam != row:
        raise Error("暂时隐藏历史记录。", 403)
    visible = detail(row)
    if exam:
        visible["skills"] = []
    return visible


@api("POST")
@transaction.atomic
def check_in(request):
    """Begin a fresh independent attempt or explicitly convert the current one."""
    data, user = request.data, request.user
    if active_contest(user):
        raise Error("请先结束比赛。", 403)
    action = choice(data.get("action"), ("begin", "convert", "pause"))
    exam = active_check(user)
    if action == "begin":
        ref = choice(data.get("ref"), PROBLEMS, "站内题")
        if exam and exam.problem_id != ref:
            raise Error("请先结束当前独立检测。", 409)
        if not exam:
            now = timezone.now()
            old = Attempt.objects.filter(user=user, problem_id=ref, finished_at=None).first()
            if old and old.verified_at:
                raise Error("这道题刚通过自测，请先完成复盘。", 409)
            if old:
                old.finished_at, old.status = now, "paused"
                old.save(update_fields=["finished_at", "status"])
            exam = current_attempt(user, ref, "independent")
            cancel_all(user)
        return {"ref": ref, "attempt": exam.pk}
    if not exam or check_int(data.get("attempt")) != exam.pk:
        raise Error("该检测已结束。", 409)
    if action == "convert" and data.get("confirmed") is not True:
        raise Error("确认后才能转为练习。", 409)
    if exam.verified_at:
        raise Error("自测已通过，请先交卷，再从复盘进入学习。", 409)
    exam.status = "converted" if action == "convert" else "paused"
    exam.finished_at = timezone.now()
    exam.elapsed = max(0, int((exam.finished_at - exam.created_at).total_seconds()))
    exam.save()
    if action == "convert":
        practice = current_attempt(user, exam.problem_id)
        practice.source = f"continued:{exam.pk}"
        practice.save(update_fields=["source"])
    return {"ref": exam.problem_id, "attempt": exam.pk}


def _finish_status(row, requested):
    if requested in ("paused", "skipped", "interrupted") and not row.verified_at:
        return requested
    if row.verified_at:
        return (
            "assisted"
            if row.help_level >= 2 or row.self_rating in ("hint", "forgot")
            else "independent"
        )
    if row.external == "AC":
        return "assisted" if row.help_level >= 2 or row.self_rating == "hint" else "reported"
    if (
        row.self_rating == "forgot"
        or row.failed_groups
        or row.cause
        or row.external not in ("", "未提交")
    ):
        return "failed"
    return "reported"


@api("POST")
@transaction.atomic
def finish(request):
    data, user = request.data, request.user
    row = Attempt.objects.get(user=user, pk=check_int(data.get("id")))
    exam = active_check(user)
    if active_contest(user) or (exam and row != exam):
        raise Error("当前训练中无法更改其他记录。", 403)
    if "baseReview" in data and check_string(
        data["baseReview"], 64, name="复盘版本"
    ) != _review_version(row):
        raise Error("这次复盘在另一页改过了，请先核对两份记录。", 409, "changed_review")
    correction = data.get("correct") is True
    if row.finished_at and not correction:
        return detail(row)
    if correction and not row.finished_at:
        raise Error("这次练习还未结束。")
    now = timezone.now()
    row.cause = choice(data.get("cause", row.cause), ["", *roadmap.CAUSES])
    row.method = check_string(data.get("method", row.method), 600, empty=True)
    row.reflection = check_string(data.get("reflection", row.reflection), 10000, empty=True)
    row.self_rating = choice(data.get("rating", row.self_rating or "unsure"), RATINGS)
    row.elapsed = check_int(
        data.get(
            "elapsed",
            row.elapsed if correction else max(0, int((now - row.created_at).total_seconds())),
        ),
        0,
        31_536_000,
    )
    row.breaks = check_int(data.get("breaks", row.breaks), 0, 10000)
    row.external = choice(data.get("external", row.external), VERDICTS)
    if row.problem_id in PROBLEMS and row.external not in ("", "未提交"):
        raise Error("站内原创题没有原站提交结果。")
    skills = data.get("skills", row.skill_ids)
    dims = data.get("dimensions", row.dimensions)
    if not isinstance(skills, list) or not isinstance(dims, list) or len(skills) > 16 or len(dims) > 5:
        raise Error("请确认实际练习到的技能。")
    row.skill_ids = list(dict.fromkeys(choice(s, LESSONS, "技能") for s in skills))
    row.dimensions = list(dict.fromkeys(choice(d, roadmap.DIMENSIONS, "维度") for d in dims))
    # A sealed pre-help segment is historical context; corrections to its
    # description cannot turn it into a completed result or a weakness.
    if not correction or row.status != "converted":
        requested = choice(
            data.get("status", "done"), ("done", "paused", "skipped", "interrupted", "independent")
        )
        row.status = _finish_status(row, requested if not correction else row.status)
    row.finished_at = row.finished_at or now
    row.save()
    tasks = Plan.objects.filter(user=user, ref=row.problem_id, kind="problem")
    plan = tasks.first()
    if not correction:
        _, intervals = _limits(user)
        before = plan.postponed_until if plan and not plan.done else None
        Evidence.objects.get_or_create(
            user=user,
            key=f"review-policy:{row.created_at.isoformat()}:{row.problem_id}"[:190],
            defaults={
                "kind": "review_terms",
                "ref": row.problem_id,
                "attempt": row,
                "detail": {
                    "intervals": list(intervals),
                    "not_before": before.isoformat() if before else None,
                },
            },
        )
    if plan:
        after = Attempt.objects.filter(
            user=user, problem_id=row.problem_id, finished_at__gte=plan.created_at
        )
        completed = (
            after.filter(status__in=roadmap.PASS).exists() or after.filter(external="AC").exists()
        )
        tasks.update(done=completed)
    _reconcile(user, row.problem_id)
    if not correction and row.status not in ("paused", "skipped", "interrupted"):
        for skill in row.skill_ids:
            review_memories(
                user,
                skill,
                row.problem_id,
                row.status == "independent"
                and not row.revisited
                and bool(PROBLEMS.get(row.problem_id, {}).get("independent")),
            )
    return detail(row)


@api("POST")
@transaction.atomic
def plan(request):
    data, user = request.data, request.user
    study_allowed(user)
    requested = choice(data.get("kind"), ("lesson", "problem", "resume", "review", "check"))
    kind = "lesson" if requested == "lesson" else "problem"
    ref = check_string(data.get("ref"), 240)
    if kind == "lesson":
        choice(ref, LESSONS)
    elif not problem_exists(user, ref):
        from .workspaces import _initialize_external

        _initialize_external(user, ref)
        if not problem_exists(user, ref):
            raise Error("未找到题目。", 404)
    action = choice(data.get("action"), ("pin", "unpin", "defer", "remove", "resume"))
    if action == "remove":
        Plan.objects.filter(user=user, kind=kind, ref=ref).delete()
        return {"ok": True}
    item, _ = Plan.objects.get_or_create(user=user, kind=kind, ref=ref)
    if requested in ("review", "check") and ref not in PROBLEMS:
        raise Error("独立训练需要站内练习。")
    if action in ("pin", "defer"):
        item.intent = requested
    if action == "defer":
        item.postponed_until = timezone.localdate() + timedelta(
            days=check_int(data.get("days", 1), 1, 366)
        )
        item.reason = "这是之前推迟的练习。"
    elif action == "resume":
        item.postponed_until = None
    else:
        item.pinned = action == "pin"
        item.postponed_until = None
        item.reason = "你固定了这项任务。" if item.pinned else "你把这项任务留在了计划中。"
    item.done = False
    item.save()
    return {"ok": True}


@api("POST")
@transaction.atomic
def self_assess(request):
    study_allowed(request.user)
    ref = choice(request.data.get("ref"), LESSONS)
    status = choice(request.data.get("status"), ["auto", *STATUSES])
    key = "manual:" + ref
    if status == "auto":
        Evidence.objects.filter(user=request.user, key=key).delete()
    else:
        Evidence.objects.update_or_create(
            user=request.user,
            key=key,
            defaults={
                "ref": ref,
                "kind": "manual",
                "detail": {"status": status},
            },
        )
    return {"ok": True}


def _growth(user, records, graph, today):
    history = [
        {
            "id": r.pk,
            "rule": r.rule,
            "reason": REWARDS[r.rule][1],
            "run": r.event.split(":")[-1] if r.rule == "regression" else None,
            "points": r.amount,
            "ref": r.ref,
            "date": r.created_at,
            "attempt": r.attempt_id,
            "version": r.rule_version,
        }
        for r in Reward.objects.filter(user=user, valid=True).order_by("-created_at")
    ]
    xp = sum(item["points"] for item in history)
    transfers = defaultdict(dict)
    week_start = today - timedelta(days=today.weekday())
    week = {"first": [], "assisted": [], "recall": []}
    first = {}
    for record in records:
        ref = record["ref"]
        if record["status"] == "independent" and record["verified"]:
            if roadmap.novel_transfer(record):
                for skill in record["skills"]:
                    transfers[skill][ref] = record["id"]
            if record["date"] >= week_start:
                if ref not in first and not record["prior_help"]:
                    week["first"].append(record["id"])
                elif ref in first and first[ref] < record["date"] and record["mode"] == "independent":
                    week["recall"].append(record["id"])
            first.setdefault(ref, record["date"])
        elif record["status"] == "assisted":
            first.setdefault(ref, record["date"])
            if record["date"] >= week_start:
                week["assisted"].append(record["id"])
    trophies = []
    for rule, name, condition in (
        ("regression", "反例猎手", "保留合法反例，让旧版失败、修正版通过回归。"),
        ("recall", "记得住", "在复习到期后无提示完成一次重做。"),
    ):
        matches = [item for item in history if item["rule"] == rule]
        trophies.append(
            {
                "name": name,
                "condition": condition,
                "earned": bool(matches),
                "ref": matches[-1]["ref"] if matches else "",
                "run": matches[-1]["run"] if matches else None,
                "attempts": [m["attempt"] for m in matches if m["attempt"]],
            }
        )
    best = max(transfers.values(), key=len, default={})
    trophies.append(
        {
            "name": "举一反三",
            "condition": "无提示完成同一技能的两道不同情境变式。",
            "earned": len(best) >= 2,
            "attempts": list(best.values()),
        }
    )
    return {
        "xp": xp,
        "level": 1 + xp // LEVEL_SIZE,
        "perLevel": LEVEL_SIZE,
        "rules": reward_rules(),
        "events": history,
        "badges": trophies,
        "week": week,
        "topics": [k for k, v in graph.items() if v["mastered"]],
    }


def _learning_state(user, minutes=None, skip=(), *, compact=False):
    today = timezone.localdate()
    profile, intervals = _limits(user)
    plans = list(Plan.objects.filter(user=user, done=False).order_by("created_at"))
    rows_query = Attempt.objects.filter(user=user).order_by("finished_at", "id")
    if compact:
        rows_query = rows_query.defer("help_log", "method", "reflection", "failed_groups")
    rows = list(rows_query)
    records = _project_records(user, rows)
    opened = [r for r in rows if not r.finished_at]
    seen = {r.problem_id for r in rows} | set(
        Evidence.objects.filter(user=user, kind="exposure").values_list("ref", flat=True)
    )
    facts = list(
        Evidence.objects.filter(user=user, kind__in=["lesson", "visit", "manual", "completion"]).values(
            "ref", "kind", "detail", "version"
        )
    )
    checks = {f["ref"] for f in facts if f["kind"] == "lesson"}
    visits = {f["ref"] for f in facts if f["kind"] == "visit"}
    manual = {f["ref"]: f["detail"]["status"] for f in facts if f["kind"] == "manual"}
    marks = {
        f["ref"]: (f["detail"].get("done"), f["version"]) for f in facts if f["kind"] == "completion"
    }
    postponed = {p.ref: p.postponed_until for p in plans if p.kind == "problem" and p.postponed_until}
    graph, dates = roadmap.project(
        records, checks, manual, visits, today, intervals, postponed, marks=marks
    )
    # Hide completed lesson plans without losing pin or postponement details on undo.
    plans = [p for p in plans if p.kind != "lesson" or not graph.get(p.ref, {}).get("marked")]
    args = {
        "profile": profile,
        "records": records,
        "graph": graph,
        "dates": dates,
        "plans": plans,
        "opened": opened,
        "seen": seen,
        "minutes": minutes or profile.minutes,
        "today": today,
        "skip": skip,
    }
    tasks = roadmap.recommendations(**args)
    available = [p for p in PROBLEMS.values() if p["independent"] and p["id"] not in seen]

    def rank(p):
        s = graph[p["lesson"]]
        return (
            not s["checked"] and not s["independent"],
            p["minutes"] > args["minutes"],
            -len(p["skills"]),
            abs(args["minutes"] - p["minutes"]),
            p["id"],
        )

    picks = []
    for p in sorted(available, key=rank):
        if all(k["lesson"] != p["lesson"] for k in picks):
            picks.append(p)
        if len(picks) == 3:
            break
    goal = roadmap.goal_ids(profile.goal)
    achieved = bool(goal) and all(graph[k]["status"] == "已掌握" for k in goal)
    evidence_complete = bool(goal) and all(graph[k]["mastered"] for k in goal)
    next_goal = "green" if profile.goal in ("fundamentals", "contests") else "contests"
    problems = dict(PersonalProblem.objects.filter(user=user).values_list("problem_id", "title"))
    for item in tasks:
        if item["ref"] in problems:
            item["title"] = problems[item["ref"]]
    chronological = sorted(rows, key=lambda r: r.finished_at or r.created_at, reverse=True)
    if compact:
        # The dashboard only needs the latest state and whether the guided
        # task has ever been verified. Never return private journal details.
        recent = {}
        for row in chronological:
            item = recent.setdefault(
                row.problem_id,
                {
                    "id": row.pk,
                    "ref": row.problem_id,
                    "verified": False,
                    "status": row.status,
                    "finished": row.finished_at,
                },
            )
            item["verified"] |= bool(row.verified_at)
            if not item["finished"] and row.finished_at:
                item.update(id=row.pk, finished=row.finished_at, status=row.status)
        history = list(recent.values())
    else:
        history = [detail(r) for r in chronological]
    return {
        "tasks": tasks,
        "lastRef": profile.last_ref,
        "lastKind": profile.last_kind,
        "skills": graph,
        "reviews": list(dates.values()),
        "growth": _growth(user, records, graph, today),
        "plan": [
            {
                "id": p.pk,
                "kind": p.kind,
                "intent": p.intent or p.kind,
                "ref": p.ref,
                "pinned": p.pinned,
                "until": p.postponed_until,
                "reason": p.reason,
            }
            for p in plans
        ],
        "drafts": restore_recent(user, 12),
        "records": history,
        "goalIds": goal,
        "goalComplete": achieved,
        "verifiedGoal": evidence_complete,
        "nextGoal": next_goal,
        "challenge": [{"id": p["id"], "minutes": p["minutes"]} for p in picks],
        "today": today,
        "seen": sorted(seen),
        "privateNames": problems,
        "problemNames": {key: value["title"] for key, value in PROBLEMS.items()},
    }


@api("GET")
def dashboard(request):
    study_allowed(request.user)
    minutes = request.GET.get("minutes")
    if minutes and not (minutes.isascii() and minutes.isdigit() and len(minutes) < 5):
        raise Error("时间无效。")
    return _learning_state(
        request.user,
        check_int(int(minutes), 1, 720) if minutes else None,
        request.GET.getlist("skip")[:100],
        compact=request.GET.get("compact") == "1",
    )
