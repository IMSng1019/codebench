"""Ownership, deterministic job planning and snapshots. No subprocess imports."""

import hashlib
import json
import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from core.http import Error, audit
from core.models import PersonalProblem, Snapshot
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
    build_for_slot,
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
from runner.reduction import integer_list, parse_ranges

from . import archive, transport
from .models import Regression, Run, Template, WorkerPulse

ACTIVE = ("compiling", "running", "cancelling")
PENDING = ("queued", *ACTIVE)
DAILY_COUNT = 300
DAILY_SECONDS = 3600
DAILY_BYTES = 128 * 1024 * 1024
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
            key: {
                "version": env["version"],
                "image": env["image"],
                "supports": env.get("supports", ["release"]),
            }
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


@transaction.atomic
def revoke_language(language):
    """Don't accept more work while a manager disable is being propagated."""
    pulse = WorkerPulse.objects.select_for_update().filter(name=WORKER).first()
    if pulse and language in pulse.environments:
        pulse.environments.pop(language)
        pulse.reason = "" if pulse.environments else "隔离节点没有已启用的语言，请联系管理员"
        pulse.save(update_fields=["environments", "reason"])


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
    selected = program(targets[0], snapshot.files)
    for target in snapshot.targets:
        if target is not targets[0]:
            require(
                target.get("entry") not in selected["sources"],
                "目标不能包含另一程序的入口。请将公用代码移到独立头文件或模块。",
            )
    return selected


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
    plan.update(build=saved["build"], compare=saved["compare"])
    old = restore_plan(source)["programs"]
    plan["programs"]["other"] = old["main"]
    if "checker" in old:
        plan["programs"]["checker"] = old["checker"]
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
            "breakpoints",
        ),
    )
    mode = choice(data.get("mode", "cases"), MODES, "测试模式")
    build = choice(data.get("build", "release"), BUILDS, "构建方式")
    guard_run(user, snapshot, mode, build)
    target = target_program(snapshot, data.get("target"))
    programs = {"main": target}
    plan = {
        k: data[k]
        for k in (
            "timeMs",
            "budget",
            "compare",
            "seed",
            "rounds",
            "property",
            "protocol",
            "queries",
            "breakpoints",
        )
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
            # Never allow a client to omit a known-answer sample or regression.
            supplied = validate_cases(plan["cases"], empty=True)
            problem_id = snapshot.workspace.problem_id
            examples = PROBLEMS.get(problem_id, {}).get("samples", [])
            if not examples:
                imported = PersonalProblem.objects.filter(user=user, problem_id=problem_id).first()
                if imported and imported.revision:
                    statement = imported.statements.get(user=user, version=imported.revision)
                    examples = statement.content.get("samples", [])
            saved = Regression.objects.filter(user=user, problem_id=problem_id).order_by("created_at")
            cases, seen = [], set()
            for case in _required_cases([*snapshot.cases, *examples, *supplied], saved):
                if case.get("expected") is None:
                    continue
                key = case["input"], case["expected"], case.get("group")
                if key not in seen:
                    seen.add(key)
                    cases.append(case)
                require(len(cases) <= 64, "主解复测超过 64 组，请先整理当前用例")
            require(cases, "主解复测至少需要一组已核对预期输出的样例或回归用例")
            plan["cases"] = cases
    clean = validate_job(plan)
    require(
        len(json.dumps(clean, ensure_ascii=False).encode()) < MAX_PAYLOAD - 512,
        "运行数据超过上限，请减少用例或依赖",
    )
    return clean, previous, source


def _required_cases(examples, saved):
    yield from examples
    for row in saved.defer("provenance").iterator(chunk_size=1):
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
        historic = role == "other" or (run.mode == "replay" and role == "checker")
        snapshot = run.previous if historic else run.snapshot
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


def quota(user, reserved, storage):
    waiting = Run.objects.filter(state__in=PENDING)
    today = Run.objects.filter(user=user, created_at__date=timezone.localdate())
    if waiting.filter(user=user).count() >= USER_QUEUE or waiting.count() >= TOTAL_QUEUE:
        raise Error("测试队列已满，请等待已有任务结束。", 429, "run_queue")
    totals = today.aggregate(total=Sum("reserved_ms"), size=Sum("storage_bytes"))
    if today.count() >= DAILY_COUNT or (totals["total"] or 0) + reserved > DAILY_SECONDS * 1000:
        raise Error("今日自测次数或可用运行时间不足，请缩短预算或明天继续。", 429, "run_budget")
    if storage + (totals["size"] or 0) > DAILY_BYTES:
        raise Error("今日运行记录存储配额不足。请减少输入或明天再试。", 429, "run_storage")


@transaction.atomic
def enqueue(user, data, suite=None):
    token = uid(data["token"]) if "token" in data else None
    fingerprint = _hash({"request": data, "suite": str(suite.pk) if suite else None})
    if token:
        existing = visible_runs(user).filter(token=token).first()
        if existing:
            require(
                existing.snapshot_id == data.get("snapshot")
                and existing.mode == data.get("mode", "cases")
                and (not existing.request_digest or existing.request_digest == fingerprint),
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
    for role, source_code in plan["programs"].items():
        lang = source_code["language"]
        if lang not in ready["languages"]:
            raise Unavailable(f"目标 {source_code['id']} 需要的 {lang} 运行环境尚未启用")
        if build_for_slot(plan, role) not in ready["environments"][lang].get("supports", ["release"]):
            raise Unavailable("本语言的诊断构建未通过隔离环境自检")
    reserved = plan["budget"] * 1000
    compact = compact_plan(plan)
    storage = len(json.dumps(compact)) + MAX_PAYLOAD
    quota(user, reserved, storage)
    run = Run.objects.create(
        user=user,
        snapshot=snapshot,
        previous=previous,
        source=source,
        mode=plan["mode"],
        build=plan["build"],
        token=token,
        target=plan["programs"]["main"]["id"],
        config=compact,
        request_digest=fingerprint,
        storage_bytes=storage,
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


def check_reference(ref, data, answer):
    """Known cooling experiments have an independent definition in the lesson."""
    if ref != "cooling" and not ref.startswith("lab:multi:"):
        return
    source = parse_ranges(data)
    require(source and all(-100 <= x <= 100 for x in source.values), "输入不符合降温题的合法范围")
    desc = [0]
    for i in range(1, len(source.values)):
        desc.append(desc[-1] + (source.values[i] < source.values[i - 1]))
    expected = [desc[right - 1] - desc[left - 1] for left, right in source.queries]
    require(integer_list(answer) == expected, "慢解与站内降温题定义不符，先检查慢解")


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
    check_reference(problem_id, ce["input"], ce["slow"]["stdout"])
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
            "provenance": {
                "seed": ce.get(
                    "seed",
                    source.source.result.get("counterexample", {}).get("seed")
                    if source.source_id and source.source.user_id == user.pk
                    else None,
                ),
                "failure": ce["verdict"],
            },
        },
    )
    require(row.expected == ce["slow"]["stdout"], "这个输入已有不同的预期，请先核对慢解")
    if not created and row.source_id is None:
        row.source = source
        row.save(update_fields=["source"])
    return row


def export_data(user):
    data = []
    for row in (
        Regression.objects.filter(user=user)
        .select_related("source__snapshot")
        .defer(
            "source__snapshot__files",
            "source__snapshot__cases",
            "source__snapshot__targets",
            "source__snapshot__folders",
        )
        .iterator(chunk_size=1)
    ):
        data.append(
            {
                "kind": "regression",
                "problem": row.problem_id,
                "name": row.name,
                "input": row.input,
                "expected": row.expected,
                "notes": row.notes,
                "provenance": {
                    key: value for key, value in row.provenance.items() if key in ("seed", "failure")
                },
                "archive": archive.outcome(row.source, user.pk, "regression")
                or row.provenance.get("archive", {}),
            }
        )
    for row in (
        Template.objects.filter(user=user)
        .select_related("latest__snapshot")
        .defer(
            "latest__snapshot__files",
            "latest__snapshot__cases",
            "latest__snapshot__targets",
            "latest__snapshot__folders",
        )
        .iterator(chunk_size=1)
    ):
        data.append(
            {
                "kind": "template",
                "problem": row.problem_id,
                "name": row.name,
                "example": row.example,
                "cases": row.cases,
                "archive": archive.outcome(row.latest, user.pk, "template") or row.archive,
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
            ref = text(item.get("problem"), 960, "题目标识")
            require(len(ref) <= 240, "题目标识过长")
            name = text(item.get("name"), 160, "验证名称")
            require(ref and name, "题目标识和验证名称不能为空")
            kind = choice(item.get("kind"), ("regression", "template"), "自测数据类型")
            history = archive.validated(item.get("archive", {}), kind)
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
                values["provenance"] = {**provenance, "archive": history}
                key = {"problem_id": ref, "digest": _hash(sample)}
                model = Regression
            else:
                example = validate_program(item.get("example"))
                cases = validate_cases(item.get("cases"))
                require(
                    example["role"] == "main" and all(c["expected"] is not None for c in cases),
                    "模板必须使用主解并提供预期输出",
                )
                values = {
                    "example": example,
                    "target": example["id"],
                    "cases": cases,
                    "archive": history,
                }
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
