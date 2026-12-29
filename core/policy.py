"""Common policies for Web, AI, scoring and the self-test dispatcher.

Worker IDs and verifications are accepted only from the trusted dispatcher, never
from JSON submitted by a student. User-supplied marks are separate observations.
"""

from datetime import timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from curriculum import LESSONS, PROBLEMS

from .http import Error, check_string
from .models import Attempt, Contest, Evidence, Notebook, PersonalProblem, Plan, Profile


def active_contest(user):
    return Contest.objects.filter(user=user, finished_at=None, ends_at__gt=timezone.now()).first()


def active_check(user):
    return Attempt.objects.filter(user=user, mode="independent", finished_at=None).first()


def quiz_response(attempt):
    """Only echo the learner's own current choice. Explanations wait for hand-in."""
    if not attempt or attempt.answer is None or attempt.finished_at:
        return None
    quiz = PROBLEMS.get(attempt.problem_id, {}).get("quiz")
    if not quiz:
        return None
    return {
        "selected": attempt.answer,
        "correct": bool(attempt.verified_at),
        "explanation": "已记下你的选择，交卷后可以查看解析。"
        if attempt.mode == "independent"
        else quiz["explanation"],
    }


def study_allowed(user):
    if active_contest(user):
        raise Error("比赛中暂时关闭教学与历史记录。", 403, "contest")
    if active_check(user):
        raise Error("独立检测中，请先交卷、暂停或确认转为练习。", 403, "independent")


def guard_ai(user, kind, ref):
    if not user.is_active or not User.objects.filter(pk=user.pk, is_active=True).exists():
        raise Error("账号不可用。", 403, "disabled")
    study_allowed(user)


def guard_run(user, snapshot, mode, build):
    if not user.is_active or snapshot.user_id != user.pk or snapshot.workspace.user_id != user.pk:
        raise Error("没有权限使用这个版本。", 403)
    contest = active_contest(user)
    ws = snapshot.workspace
    if contest:
        rules = contest.rules
        if ws.contest_id != contest.pk or ws.problem_id not in contest.problems:
            raise Error("只能使用本场比赛的工作区。", 403)
        if not rules.get("selfTest") or mode != "cases":
            raise Error("本场比赛未开放这项自测。", 403)
        if build != "release" and not rules.get("debug"):
            raise Error("本场比赛未开放调试。", 403)
    elif ws.contest_id and mode == "course":
        raise Error("请在赛后另开一道练习进行课程检测。")
    check = active_check(user)
    if check and (snapshot.attempt_id != check.pk or mode not in ("course", "cases")):
        raise Error("独立检测只能使用当次草稿与用例。", 403)
    if mode == "course" and (
        not snapshot.attempt_id
        or snapshot.attempt.finished_at is not None
        or snapshot.attempt.user_id != user.pk
        or snapshot.attempt.problem_id != ws.problem_id
    ):
        raise Error("请在本题当前练习中重新保存版本后再自测。", 409)


def problem_exists(user, ref):
    return ref in PROBLEMS or PersonalProblem.objects.filter(user=user, problem_id=ref).exists()


def current_attempt(user, ref, mode="practice"):
    problem = PROBLEMS.get(ref, {})
    attempt, new = Attempt.objects.get_or_create(
        user=user,
        problem_id=ref,
        finished_at=None,
        defaults={
            "mode": mode,
            "content_version": problem.get("version", 1),
            "skill_ids": [problem["lesson"]] if problem else [],
            "revisited": Attempt.objects.filter(user=user, problem_id=ref).exists(),
        },
    )
    if new:
        exposure = Evidence.objects.filter(user=user, kind="exposure", ref=ref).first()
        previous = (
            Attempt.objects.filter(
                user=user, problem_id=ref, finished_at__isnull=False, help_level__gte=2
            )
            .order_by("-finished_at")
            .first()
        )
        # A fresh retry on another day can be a recall, never a first encounter.
        if exposure and (
            mode != "independent" or timezone.localdate(exposure.created_at) >= timezone.localdate()
        ):
            attempt.help_level = 5
            attempt.help_log = [
                {
                    "source": exposure.detail.get("source", "讲解记录"),
                    "level": 5,
                    "at": exposure.created_at.isoformat(),
                }
            ]
            attempt.save(update_fields=["help_level", "help_log"])
        elif previous and (
            mode != "independent" or timezone.localdate(previous.finished_at) == timezone.localdate()
        ):
            attempt.help_level = previous.help_level
            attempt.help_log = [
                {
                    "source": "prior:" + str(previous.pk),
                    "level": previous.help_level,
                    "at": previous.finished_at.isoformat(),
                }
            ]
            attempt.save(update_fields=["help_level", "help_log"])
    return attempt


@transaction.atomic
def record_help(user, kind, ref, level, source):
    guard_ai(user, kind, ref)
    if kind not in ("problem", "review") or not problem_exists(user, ref):
        return
    attempt = Attempt.objects.filter(user=user, problem_id=ref, finished_at=None).first()
    if (
        not attempt
        and Attempt.objects.filter(user=user, problem_id=ref, finished_at__isnull=False).exists()
    ):
        if level >= 2:
            Evidence.objects.get_or_create(
                user=user,
                key="exposure:" + ref,
                defaults={
                    "kind": "exposure",
                    "ref": ref,
                    "detail": {"source": str(source)[:100]},
                },
            )
        return
    attempt = attempt or current_attempt(user, ref)
    if attempt.verified_at:
        # Later discussion must not change the independence of a solved version.
        return
    level = max(0, min(7, int(level)))
    if any(h["source"] == source and h["level"] >= level for h in attempt.help_log):
        return
    attempt.help_level = max(attempt.help_level, level)
    attempt.help_log = (
        attempt.help_log
        + [{"level": level, "source": str(source)[:120], "at": timezone.now().isoformat()}]
    )[-200:]
    attempt.save(update_fields=["help_level", "help_log"])


@transaction.atomic
def record_result(user, snapshot, run_id, passed, failed_groups):
    ws = snapshot.workspace
    if (
        snapshot.user_id != user.pk
        or ws.user_id != user.pk
        or ws.contest_id
        or ws.problem_id not in PROBLEMS
    ):
        return
    row = Attempt.objects.filter(pk=snapshot.attempt_id, user=user, problem_id=ws.problem_id).first()
    if row is None or row.finished_at:
        return
    fact, created = Evidence.objects.get_or_create(
        user=user,
        key=f"run:{run_id}",
        defaults={
            "kind": "test",
            "ref": ws.problem_id,
            "snapshot": snapshot,
            "attempt": row,
            "version": row.content_version,
            "detail": {"passed": bool(passed), "groups": failed_groups},
        },
    )
    if not created or row.verified_at:
        return
    if passed:
        row.verified_at, row.verified_by = fact.created_at, fact.key
        row.save(update_fields=["verified_at", "verified_by"])
    else:
        row.failed_groups = list(dict.fromkeys(failed_groups))[:64]
        row.save(update_fields=["failed_groups"])


@transaction.atomic
def record_regression(user, snapshot, run_id):
    from .learning import award

    if snapshot.user_id != user.pk or snapshot.workspace.user_id != user.pk:
        raise Error("无法访问该运行。", 403)
    ref = snapshot.workspace.problem_id
    evidence, new = Evidence.objects.get_or_create(
        user=user,
        key=f"regression:{run_id}",
        defaults={
            "kind": "regression",
            "ref": ref,
            "snapshot": snapshot,
        },
    )
    if new:
        award(user, "regression", evidence.key, ref)


def candidates(user, kind, ref):
    if active_contest(user) or active_check(user):
        return []
    excluded = {ref}
    excluded.update(Evidence.objects.filter(user=user, kind="exposure").values_list("ref", flat=True))
    excluded.update(
        Attempt.objects.filter(user=user, status="independent").values_list("problem_id", flat=True)
    )
    excluded.update(
        Plan.objects.filter(user=user, kind="problem", done=False).values_list("ref", flat=True)
    )
    skills = set(PROBLEMS.get(ref, {}).get("skills", [ref]))
    profile, _ = Profile.objects.get_or_create(user=user)
    visited = set(Attempt.objects.filter(user=user).values_list("problem_id", flat=True))
    available = []
    for item in PROBLEMS.values():
        key = item["id"]
        if key in excluded:
            continue
        overlap = bool(skills.intersection(item["skills"]))
        weight = (
            not overlap,
            key in visited,
            item["minutes"] > profile.minutes,
            not item["independent"],
            item["minutes"],
            key,
        )
        reason = (
            "换个情境验证同一技能"
            if overlap and item["independent"]
            else ("回到引导练习检查关键条件" if overlap else "跨专题练习，独立判断方法")
        )
        available.append(
            (
                weight,
                {
                    "id": key,
                    "title": item["title"],
                    "source": "站内练习",
                    "minutes": item["minutes"],
                    "reason": reason,
                    "difficulty": "独立变式" if item["independent"] else "引导练习",
                    "url": "#/work/" + key,
                    "skills": item["skills"],
                },
            )
        )
    return [item for _, item in sorted(available)[:10]]


def skill_summary(user, kind, ref):
    study_allowed(user)
    skills = set(PROBLEMS.get(ref, {}).get("skills", [ref]))
    rows = (
        Attempt.objects.filter(user=user, finished_at__isnull=False)
        .exclude(status__in=["skipped", "paused", "interrupted"])
        .order_by("-finished_at")
    )
    out = []
    for row in rows[:120]:
        for sid in row.skill_ids:
            if sid not in skills or sid not in LESSONS:
                continue
            state = {"independent": "独立完成", "assisted": "借助提示完成", "failed": "仍需练习"}.get(
                row.status
            )
            if state:
                out.append(f"{LESSONS[sid]['title']} · {state} · {row.finished_at.date().isoformat()}")
        if len(out) >= 4:
            break
    return "\n".join(out[:4])


@transaction.atomic
def apply_files(user, snapshot, files, copy=False):
    from .workspaces import apply_change

    guard_ai(user, "problem", snapshot.workspace.problem_id)
    return apply_change(user, snapshot, files, copy=copy)


@transaction.atomic
def plan_problem(user, problem_id):
    study_allowed(user)
    from .workspaces import _initialize_external

    _initialize_external(user, problem_id)
    if not problem_exists(user, problem_id):
        raise Error("这道题当前不可用。", 404)
    plan, _ = Plan.objects.update_or_create(
        user=user,
        ref=problem_id,
        kind="problem",
        defaults={
            "pinned": True,
            "intent": "problem",
            "done": False,
            "postponed_until": None,
            "reason": "你加入了这道练习。",
        },
    )
    return plan


@transaction.atomic
def confirm_review(user, kind, ref, review, source):
    guard_ai(user, kind, ref)
    ref = check_string(ref, 240)
    fields = {
        name: check_string(review.get(name, ""), 1000, empty=True)
        for name in ("cause", "evidence", "next", "problem")
    }
    row, new = Evidence.objects.get_or_create(
        user=user,
        key="teacher:" + str(source)[:175],
        defaults={"kind": "reflection", "ref": ref, "detail": fields},
    )
    if new:
        Notebook.objects.create(
            user=user,
            category="review",
            title="讲题复盘",
            problem_id=ref if problem_exists(user, ref) else "",
            lesson=ref if ref in LESSONS else "",
            body="\n".join([fields["cause"], fields["evidence"], fields["next"]]),
        )
        if fields["problem"]:
            plan_problem(user, fields["problem"])
        elif ref in PROBLEMS:
            Plan.objects.get_or_create(
                user=user,
                kind="problem",
                ref=ref,
                defaults={
                    "reason": "你在复盘中确认了下一步。",
                    "postponed_until": timezone.localdate() + timedelta(days=1),
                },
            )
    return row
