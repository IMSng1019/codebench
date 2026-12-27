"""Ownership, deterministic job planning and snapshots. No subprocess imports."""

import hashlib
import json
import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from core.http import Error, audit
from core.models import Snapshot
from core.policy import active_check, active_contest, guard_run, study_allowed
from curriculum import PROBLEMS
from runner.bundle import bundle
from runner.protocol import (
    BUILDS,
    LANGUAGES,
    MAX_INPUT,
    MAX_OUTPUT,
    MAX_PAYLOAD,
    MODES,
    Invalid,
    Unavailable,
    choice,
    identifier,
    number,
    obj,
    program,
    require,
    text,
    validate_cases,
    validate_job,
    validate_program,
)

from . import transport
from .models import Regression, Run, Template, WorkerPulse

ACTIVE = ("compiling", "running", "cancelling")
PENDING = ("queued", *ACTIVE)
DAILY_COUNT = 300
DAILY_SECONDS = 3600
USER_QUEUE = 3
TOTAL_QUEUE = 16
WORKER = "private-node"


def _hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def refresh():
    environments = {}
    try:
        active = transport.call("status", {})["active"]
        environments = {
            key: {"version": env["version"], "image": env["image"]}
            for key, env in active.items()
            if key in LANGUAGES and env.get("enabled")
        }
        reason = "" if environments else "隔离节点没有已启用的语言，请联系管理员"
    except (Unavailable, Invalid) as error:
        reason = str(error)
    except (TypeError, KeyError, AttributeError):
        reason = "隔离节点语言清单无效"
    WorkerPulse.objects.update_or_create(
        name=WORKER,
        defaults={
            "tick": timezone.now(),
            "reason": reason[:180],
            "environments": environments,
        },
    )


def health():
    if not transport.configured():
        return {
            "available": False,
            "reason": "未配置隔离节点，可继续编辑、保存和导出",
            "languages": [],
            "environments": {},
        }
    pulse = WorkerPulse.objects.filter(
        name=WORKER, tick__gte=timezone.now() - timedelta(seconds=16)
    ).first()
    if not pulse:
        return {
            "available": False,
            "reason": "调度服务离线，暂时无法运行",
            "languages": [],
            "environments": {},
        }
    return {
        "available": bool(pulse.environments) and not pulse.reason,
        "reason": pulse.reason,
        "languages": list(pulse.environments),
        "environments": pulse.environments,
    }


def languages():
    return health()["languages"] or ["cpp17"]


def uid(value):
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise Invalid("记录编号错误") from exc


def get_snapshot(user, reference):
    return Snapshot.objects.select_related("workspace", "attempt").get(
        pk=number(reference, 1, 2**53 - 1, "版本编号"),
        user=user,
        workspace__user=user,
    )


def visible_runs(user):
    runs = Run.objects.filter(user=user, snapshot__user=user, snapshot__workspace__user=user)
    contest, exam = active_contest(user), active_check(user)
    if contest:
        runs = runs.filter(snapshot__workspace__contest=contest)
    if exam:
        runs = runs.filter(snapshot__attempt=exam)
    return runs


def target_program(snapshot, name=None, role="main"):
    if name is not None:
        identifier(name)
    targets = [
        t
        for t in snapshot.targets
        if isinstance(t, dict) and (t.get("id") == name if name is not None else t.get("role") == role)
    ]
    require(len(targets) == 1, f"请明确选择一个 {role} 目标并核对依赖")
    return program(targets[0], snapshot.files)


def bundle_target(snapshot, name=None):
    selected = target_program(snapshot, name)
    target = {k: v for k, v in selected.items() if k != "files"}
    return bundle(target, snapshot.files)


def _expand(source):
    target = {k: v for k, v in source.items() if k != "files"}
    merged = bundle(target, source["files"])
    entry = "main.py" if target["language"] == "python3" else "main.cpp"
    return program({**target, "entry": entry, "sources": [entry]}, {entry: merged["code"]})


def _source_run(user, value, snapshot):
    source = (
        visible_runs(user)
        .select_related("snapshot__workspace")
        .get(
            pk=uid(value),
            state="finished",
            mode__in=["stress", "shrink"],
            snapshot__workspace__problem_id=snapshot.workspace.problem_id,
        )
    )
    ce = source.result.get("counterexample")
    require(
        ce and ce.get("validated") and ce.get("slow", {}).get("verdict") == "OK",
        "找不到通过校验且具有完整慢解输出的反例",
    )
    return source, ce


def _replay_or_shrink(user, snapshot, data, plan):
    obj(data, ("mode", "snapshot", "target", "source", "token", "budget", "format"))
    source, ce = _source_run(user, data.get("source"), snapshot)
    plan["cases"] = [{"name": "反例重放", "input": ce["input"], "expected": ce["slow"]["stdout"]}]
    saved = source.config
    plan["timeMs"] = saved["timeMs"]
    if plan["mode"] == "shrink":
        require(source.snapshot_id == snapshot.pk, "缩减必须使用发现原错误的版本")
        require(plan["programs"]["main"]["id"] == saved["programs"]["main"]["id"], "缩减需使用原主解")
        plan.update(failure=ce["verdict"], build=saved["build"], compare=saved["compare"])
        plan["format"] = data.get("format", "lines")
        plan["programs"] = {
            key: t for key, t in restore_plan(source)["programs"].items() if key != "generator"
        }
        return source, None
    require("format" not in data, "重放无需缩减格式")
    require(
        saved["compare"]["mode"] == "tokens" and saved["build"] == "release",
        "新旧回放使用正常构建和 token 规则。其他类型请在原配置中手动重放。",
    )
    plan["programs"]["other"] = restore_plan(source)["programs"]["main"]
    return source, source.snapshot


def _make_plan(user, snapshot, data, suite=None):
    obj(
        data,
        (
            "snapshot",
            "mode",
            "target",
            "build",
            "timeMs",
            "budget",
            "cases",
            "compare",
            "brute",
            "generator",
            "validator",
            "checker",
            "interactor",
            "assertion",
            "seed",
            "rounds",
            "other",
            "otherSnapshot",
            "source",
            "format",
            "token",
            "property",
            "protocol",
            "queries",
        ),
    )
    mode = choice(data.get("mode", "cases"), MODES, "测试模式")
    build = choice(data.get("build", "release"), BUILDS, "构建方式")
    guard_run(user, snapshot, mode, build)
    target = target_program(snapshot, data.get("target"))
    programs = {"main": target}
    plan = {
        k: data[k]
        for k in ("timeMs", "budget", "compare", "seed", "rounds", "property", "protocol", "queries")
        if k in data
    }
    plan.update(mode=mode, build=build, programs=programs)
    source = previous = None
    if mode in ("replay", "shrink"):
        source, previous = _replay_or_shrink(user, snapshot, data, plan)
    elif mode == "course":
        obj(data, ("snapshot", "mode", "target", "token"))
        task = PROBLEMS.get(snapshot.workspace.problem_id)
        require(task and task["kind"] == "code" and task["tests"], "这道题没有可用的站内检测")
        require(task["version"] == snapshot.attempt.content_version, "题目已更新，请重新开始本次检测")
        plan["cases"] = task["samples"] + task["tests"]
        require(all(isinstance(c.get("expected"), str) for c in plan["cases"]), "课程测试数据不完整")
    elif mode == "template":
        require(
            suite is not None and suite.user_id == user.pk and suite.target == target["id"],
            "请通过本人模板自测入口启动",
        )
        require(suite.problem_id == snapshot.workspace.problem_id, "模板与题目不匹配")
        plan["cases"] = suite.cases
    else:
        plan["cases"] = data.get("cases", [] if mode == "stress" else snapshot.cases)
        if mode == "stress":
            for slot in ("brute", "generator", "validator"):
                programs[slot] = target_program(snapshot, data.get(slot), slot)
        if mode == "compare":
            previous = (
                get_snapshot(user, data["otherSnapshot"]) if "otherSnapshot" in data else snapshot
            )
            guard_run(user, previous, mode, build)
            require(
                previous.workspace.problem_id == snapshot.workspace.problem_id, "请使用同题的另一版本"
            )
            programs["other"] = target_program(previous, data.get("other"))
        if mode == "interactive":
            programs["interactor"] = target_program(snapshot, data.get("interactor"), "interactor")
        if mode == "property" and plan.get("property") == "custom":
            programs["property"] = target_program(snapshot, data.get("assertion"), "property")
        if isinstance(plan.get("compare"), dict) and plan["compare"].get("mode") == "checker":
            programs["checker"] = target_program(snapshot, data.get("checker"), "checker")
        if mode == "prepare":
            programs["main"] = _expand(target)
            # Never silently skip saved regression inputs when preparing the final file.
            cases = validate_cases(plan["cases"], empty=True)
            problem_id = snapshot.workspace.problem_id
            examples = PROBLEMS.get(problem_id, {}).get("samples", [])
            saved = Regression.objects.filter(user=user, problem_id=problem_id).order_by("created_at")
            for case in itertools_cases(examples, saved):
                if not any(
                    c["input"] == case["input"] and c["expected"] == case["expected"] for c in cases
                ):
                    cases.append(case)
            plan["cases"] = cases
    clean = validate_job(plan)
    require(
        len(json.dumps(clean, ensure_ascii=False).encode()) < MAX_PAYLOAD - 512,
        "运行数据超过上限，请减少用例或依赖",
    )
    return clean, previous, source


def itertools_cases(examples, saved):
    yield from examples
    for row in saved:
        yield {"name": row.name, "input": row.input, "expected": row.expected}


def compact_plan(plan):
    """Persist immutable snapshot references instead of copying all source text."""
    programs = {}
    for role, target in plan["programs"].items():
        programs[role] = {k: v for k, v in target.items() if k != "files"}
        programs[role]["digest"] = _hash(target)
    return {**plan, "programs": programs}


def restore_plan(run):
    programs = {}
    for role, saved in run.config["programs"].items():
        snapshot = run.previous if role == "other" else run.snapshot
        require(
            snapshot and snapshot.user_id == run.user_id and snapshot.workspace.user_id == run.user_id,
            "运行目标归属不匹配",
        )
        actual = target_program(snapshot, saved["id"])
        if run.mode == "prepare":
            actual = _expand(actual)
        require(saved["digest"] == _hash(actual), "运行目标与原快照不一致，已拒绝执行")
        programs[role] = actual
    return validate_job({**run.config, "programs": programs})


def quota(user, reserved):
    waiting = Run.objects.filter(state__in=PENDING)
    today = Run.objects.filter(user=user, created_at__date=timezone.localdate())
    if waiting.filter(user=user).count() >= USER_QUEUE or waiting.count() >= TOTAL_QUEUE:
        raise Error("测试队列已满，请等待已有任务结束。", 429, "run_queue")
    if (
        today.count() >= DAILY_COUNT
        or (today.aggregate(total=Sum("reserved_ms"))["total"] or 0) + reserved > DAILY_SECONDS * 1000
    ):
        raise Error("今日自测次数或可用运行时间不足，请缩短预算或明天继续。", 429, "run_budget")


@transaction.atomic
def enqueue(user, data, suite=None):
    token = uid(data["token"]) if "token" in data else None
    if token:
        existing = visible_runs(user).filter(token=token).first()
        if existing:
            require(
                existing.snapshot_id == data.get("snapshot")
                and existing.mode == data.get("mode", "cases"),
                "请求标识已用于其他任务",
            )
            return existing
        if Run.objects.filter(user=user, token=token).exists():
            raise Error("请求标识已使用。", 409)
    snapshot = get_snapshot(user, data.get("snapshot"))
    plan, previous, source = _make_plan(user, snapshot, data, suite)
    ready = health()
    if not ready["available"]:
        raise Unavailable(ready["reason"])
    for source_code in plan["programs"].values():
        lang = source_code["language"]
        if lang not in ready["languages"]:
            raise Unavailable(f"目标 {source_code['id']} 需要的 {lang} 运行环境尚未启用")
    reserved = plan["budget"] * 1000
    quota(user, reserved)
    run = Run.objects.create(
        user=user,
        snapshot=snapshot,
        previous=previous,
        source=source,
        mode=plan["mode"],
        build=plan["build"],
        token=token,
        target=plan["programs"]["main"]["id"],
        config=compact_plan(plan),
        total=plan.get("rounds", len(plan["cases"])),
        reserved_ms=reserved,
    )
    if suite:
        suite.workspace = snapshot.workspace
        suite.example = plan["programs"]["main"]
        suite.latest = run
        suite.save()
    audit(user, "run.queued", run.mode)
    return run


@transaction.atomic
def save_regression(user, run_id, data):
    study_allowed(user)
    source = visible_runs(user).get(pk=run_id, mode__in=["stress", "shrink"], state="finished")
    obj(data, ("name", "notes", "confirmed"))
    require(data.get("confirmed") is True, "请先手算核对慢解和输入，再确认保存为回归")
    ce = source.result.get("counterexample")
    require(
        ce and ce.get("validated") and ce["slow"]["verdict"] == "OK", "只能保存有合法输入的对拍证据"
    )
    problem_id = source.snapshot.workspace.problem_id
    key = _hash(ce["input"])
    name = text(data.get("name") or "反例回归", 160, "用例名称")
    notes = text(data.get("notes", ""), 800, "核对说明")
    row, created = Regression.objects.get_or_create(
        user=user,
        problem_id=problem_id,
        digest=key,
        defaults={
            "source": source,
            "name": name,
            "input": ce["input"],
            "expected": ce["slow"]["stdout"],
            "notes": notes,
            "provenance": {"seed": ce.get("seed"), "failure": ce["verdict"]},
        },
    )
    require(row.expected == ce["slow"]["stdout"], "这个输入已有不同的预期，请先核对慢解")
    if not created and row.source_id is None:
        row.source = source
        row.save(update_fields=["source"])
    return row


def export_data(user):
    data = []
    for row in Regression.objects.filter(user=user):
        data.append(
            {
                "kind": "regression",
                "problem": row.problem_id,
                "name": row.name,
                "input": row.input,
                "expected": row.expected,
                "notes": row.notes,
                "provenance": row.provenance,
            }
        )
    for row in Template.objects.filter(user=user):
        data.append(
            {
                "kind": "template",
                "problem": row.problem_id,
                "name": row.name,
                "example": row.example,
                "cases": row.cases,
            }
        )
    return data


@transaction.atomic
def import_data(user, data, preview=True):
    study_allowed(user)
    if not isinstance(data, list) or len(data) > 512:
        raise Error("自测数据格式无效或超过 512 条。")
    inserted = conflicts = 0
    seen = set()
    try:
        for item in data:
            require(isinstance(item, dict), "无效的自测数据")
            ref = text(item.get("problem"), 240, "题目标识")
            name = text(item.get("name"), 160, "验证名称")
            require(ref and name, "题目标识和验证名称不能为空")
            kind = choice(item.get("kind"), ("regression", "template"), "自测数据类型")
            if kind == "regression":
                sample = text(item.get("input"), MAX_INPUT, "反例输入")
                values = {
                    "input": sample,
                    "expected": text(item.get("expected"), MAX_OUTPUT, "反例预期"),
                    "name": name,
                    "notes": text(item.get("notes", ""), 800, "核对说明"),
                }
                provenance = item.get("provenance", {})
                obj(provenance, ("seed", "failure"))
                if provenance.get("seed") is not None:
                    number(provenance["seed"], 0, 2147483647, "种子")
                if provenance.get("failure") is not None:
                    text(provenance["failure"], 32, "原失败类型")
                values["provenance"] = provenance
                key = {"problem_id": ref, "digest": _hash(sample)}
                model = Regression
            else:
                example = validate_program(item.get("example"))
                cases = validate_cases(item.get("cases"))
                require(
                    example["role"] == "main" and all(c["expected"] is not None for c in cases),
                    "模板必须使用主解并提供预期输出",
                )
                values = {"example": example, "target": example["id"], "cases": cases}
                key = {"problem_id": ref, "name": name}
                model = Template
            unique = (kind, _hash(key))
            if unique in seen or model.objects.filter(user=user, **key).exists():
                conflicts += 1
                continue
            seen.add(unique)
            if not preview:
                model.objects.create(user=user, **key, **values)
            inserted += 1
    except Invalid as exc:
        raise Error(str(exc)) from exc
    return {"inserted": inserted, "conflicts": conflicts, "preview": preview}
