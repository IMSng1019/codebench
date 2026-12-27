"""Owner-scoped JSON. Browser requests never contact the isolated VM directly."""

import json
from functools import wraps

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.http import Error, api, audit
from core.models import Snapshot
from core.policy import active_check, active_contest, guard_run, record_help, study_allowed
from runner.lesson import lessons
from runner.protocol import (
    LANGUAGES,
    MAX_BATCH,
    Invalid,
    Unavailable,
    choice,
    number,
    obj,
    paired_cases,
    require,
    text,
    validate_cases,
)

from . import archive, dispatcher, services, transport
from .models import Regression, Template


def endpoint(*methods, staff=False):
    def wrap(fn):
        @api(*methods, staff=staff)
        @wraps(fn)
        def convert(request, *args, **kwargs):
            try:
                return fn(request, *args, **kwargs)
            except Invalid as error:
                raise Error(str(error)) from error
            except Unavailable as error:
                raise Error(str(error), status=503, code="runner") from error

        return convert

    return wrap


def summary(run):
    return {
        "id": str(run.pk),
        "snapshot": run.snapshot_id,
        "version": run.snapshot.version,
        "mode": run.mode,
        "target": run.target,
        "build": run.build,
        "state": run.state,
        "done": run.done,
        "total": run.total,
        "verdict": run.verdict,
        "message": run.message,
        "created": run.created_at.isoformat(),
    }


def _details(user, run):
    config = {key: value for key, value in run.config.items() if key != "programs"}
    result = run.result
    if run.mode == "course" and active_check(user):
        # Hide the solution-bearing parts of any server-side independent test.
        config["cases"] = []
        result = {
            **result,
            "cases": [
                {
                    "name": f"检测组 {i + 1}",
                    **{k: row[k] for k in ("verdict", "timeMs", "memoryKiB") if k in row},
                }
                for i, row in enumerate(result.get("cases", []))
            ],
            "groups": [],
        }
    return {**summary(run), "config": config, "result": result}


@endpoint("GET")
def status(request):
    state = services.health()
    contest = active_contest(request.user)
    if contest and not contest.rules.get("selfTest"):
        state.update(available=False, reason="本场规则未开放自测")
    return state


@endpoint("GET", "POST", staff=True)
def admin(request):
    if request.method == "POST":
        obj(request.data, ("language", "action"))
        language = choice(request.data.get("language"), LANGUAGES, "语言")
        action = choice(
            request.data.get("action"),
            ("install", "enable", "disable", "rollback", "uninstall"),
            "操作",
        )
        result = transport.call("admin", request.data, manager=True)
        if action in ("disable", "uninstall"):
            services.revoke_language(language)
        audit(request.user, "run.language", f"{action} {language}")
        return result
    return transport.call("status", {}, manager=True)


@endpoint("GET", "POST")
def lesson(request):
    study_allowed(request.user)
    labs = lessons()
    if request.method == "GET":
        return {
            "labs": {
                key: {"title": item["title"], "instructions": item["instructions"]}
                for key, item in labs.items()
            }
        }
    obj(request.data, ("lab",))
    key = choice(request.data.get("lab"), labs, "实验名称")
    if key in ("single", "multi"):
        record_help(request.user, "problem", "cooling", 5, "lab:" + key)
    return labs[key]


@endpoint("POST")
def pairs(request):
    contest = active_contest(request.user)
    if active_check(request.user) or (contest and not contest.rules.get("import")):
        raise Error("当前训练未开放文件导入。", 403)
    obj(request.data, ("files",))
    return {"cases": paired_cases(request.data.get("files"))}


@endpoint("POST")
def bundle(request):
    obj(request.data, ("snapshot", "target"))
    snapshot = services.get_snapshot(request.user, request.data.get("snapshot"))
    guard_run(request.user, snapshot, "prepare", "release")
    return services.bundle_target(snapshot, request.data.get("target"))


@endpoint("POST")
def start(request):
    return summary(services.enqueue(request.user, request.data))


@endpoint("GET")
def listing(request):
    runs = services.visible_runs(request.user)
    if "snapshot" in request.GET:
        reference = request.GET.get("snapshot", "")
        require(reference.isdecimal() and len(reference) <= 16, "版本编号无效")
        runs = runs.filter(snapshot_id=number(int(reference), 1, 2**53 - 1, "版本编号"))
    if "problem" in request.GET:
        runs = runs.filter(
            snapshot__workspace__problem_id=text(request.GET["problem"], 1024, "题目标识")
        )
    if "workspace" in request.GET:
        ref = request.GET["workspace"]
        require(ref.isdecimal() and len(ref) <= 16, "工作区编号无效")
        runs = runs.filter(snapshot__workspace_id=int(ref))
    runs = (
        runs.select_related("snapshot")
        .only(
            "id",
            "snapshot_id",
            "snapshot__version",
            "mode",
            "target",
            "build",
            "state",
            "done",
            "total",
            "verdict",
            "message",
            "created_at",
        )
        .order_by("-created_at")
    )
    return {"runs": [summary(run) for run in runs[:50]]}


@endpoint("GET")
def details(request, run_id):
    query = services.visible_runs(request.user).select_related("snapshot")
    if request.GET.get("progress") == "1":
        query = query.defer(
            "config",
            "result",
            "snapshot__files",
            "snapshot__cases",
            "snapshot__targets",
            "snapshot__folders",
        )
    run = query.get(pk=run_id)
    if run.state in services.PENDING and request.GET.get("progress") == "1":
        return {
            **summary(run),
            "config": {"mode": run.mode},
            "result": run.result if run.mode == "debugger" else {},
        }
    return _details(request.user, run)


@endpoint("POST")
def debug(request, run_id):
    obj(request.data, ("action", "ticket"))
    action = choice(request.data.get("action"), ("step", "continue", "finish"), "观察操作")
    ticket = number(request.data.get("ticket"), 1, 30, "断点编号")
    run = services.visible_runs(request.user).get(pk=run_id, mode="debugger", state="running")
    guard_run(request.user, run.snapshot, run.mode, run.build)
    require((run.result.get("pause") or {}).get("ticket") == ticket, "断点已过期，请重新读取状态")
    return transport.call("debug", {**dispatcher.identity(run), "action": action, "ticket": ticket})


@endpoint("POST")
@transaction.atomic
def cancel(request, run_id):
    obj(request.data, ())
    run = services.visible_runs(request.user).select_for_update().get(pk=run_id)
    now = timezone.now()
    if run.state == "queued":
        run.state = "cancelled"
        run.message = "已取消排队"
        run.reserved_ms = 0
        run.storage_bytes = len(json.dumps(run.config))
        run.finished_at = now
        run.verdict = "CANCELLED"
    elif run.state in ("compiling", "running"):
        run.state = "cancelling"
    else:
        return summary(run)
    run.updated_at = now
    run.save(
        update_fields=[
            "state",
            "message",
            "reserved_ms",
            "storage_bytes",
            "finished_at",
            "verdict",
            "updated_at",
        ]
    )
    audit(request.user, "run.cancel", run.mode)
    return summary(run)


def _page(request, rows, label, serialize):
    page = request.GET.get("page", "1")
    require(page.isdecimal() and 1 <= len(page) <= 6 and int(page) > 0, "页码无效")
    page = int(page)
    start = (page - 1) * 16
    # A row may have several MiB of examples. Never cache a whole page of
    # materials or serialize source code into a listing.
    subset = rows[start : start + 16]
    return {
        label: [serialize(row) for row in subset.iterator(chunk_size=1)],
        "page": page,
        "count": rows.count(),
    }


def _regression(row, detail=True):
    return {
        "id": str(row.pk),
        "problem": row.problem_id,
        "name": row.name,
        **({"input": row.input, "expected": row.expected} if detail else {}),
        "notes": row.notes,
        "provenance": {
            key: value for key, value in row.provenance.items() if key in ("failure", "seed")
        },
        "archived": bool(row.provenance.get("archive")),
        "source": str(row.source_id) if row.source_id else None,
        "repaired": str(row.repaired_id) if row.repaired_id else None,
    }


@endpoint("POST")
def save(request, run_id):
    return _regression(services.save_regression(request.user, run_id, request.data))


@endpoint("GET")
def regressions(request):
    study_allowed(request.user)
    rows = Regression.objects.filter(user=request.user)
    if "problem" in request.GET:
        rows = rows.filter(problem_id=request.GET["problem"])
    rows = rows.defer("input", "expected").order_by("-created_at", "pk")
    return _page(request, rows, "regressions", lambda row: _regression(row, False))


@endpoint("POST")
def regression_cases(request):
    study_allowed(request.user)
    obj(request.data, ("problem", "ids"))
    ids = request.data.get("ids")
    require(isinstance(ids, list) and 1 <= len(ids) <= 16, "请一次选择 1 到 16 条反例")
    chosen = [services.uid(v) for v in ids]
    rows = Regression.objects.filter(
        user=request.user, pk__in=chosen, problem_id=text(request.data.get("problem"), 960, "题目标识")
    ).defer("provenance")
    by_id = {}
    total = 0
    for row in rows.iterator(chunk_size=1):
        total += len(row.input.encode()) + len(row.expected.encode())
        require(total <= MAX_BATCH, "所选回归数据超过 12 MiB，请分批重放")
        by_id[row.pk] = {"name": row.name, "input": row.input, "expected": row.expected}
    if len(by_id) != len(chosen):
        raise Error("不能访问所选回归用例。", 404)
    return {"cases": [by_id[k] for k in chosen]}


@endpoint("GET")
def archived_case(request, record_id):
    study_allowed(request.user)
    row = Regression.objects.get(pk=record_id, user=request.user)
    summary = archive.outcome(row.source, request.user.pk, "regression")
    return {"archive": summary or row.provenance.get("archive", {}), "local": bool(summary)}


def _template(row, environments, detail=True):
    state, version = "unverified", None
    if row.latest_id and row.latest.user_id == row.user_id:
        run = row.latest
        state = run.state if run.state in services.PENDING else run.verdict
        lang = row.example["language"]
        meta = next(iter(run.result.get("compiled", [])), {})
        version = meta.get("version")
        if not row.workspace or row.workspace.user_id != row.user_id:
            state = "stale"
        else:
            head = (
                Snapshot.objects.only("files", "targets")
                .filter(user=row.user, workspace=row.workspace, version=F("workspace__head"))
                .first()
            )
            try:
                if not head or row.example != services.target_program(head, row.target):
                    state = "stale"
                if version and environments.get(lang, {}).get("image") != meta["image"]:
                    state = "stale"
            except (Invalid, KeyError):
                state = "stale"
    return {
        "id": str(row.pk),
        "name": row.name,
        "problem": row.problem_id,
        "target": row.target,
        "example": row.example if detail else {k: v for k, v in row.example.items() if k != "files"},
        "caseCount": len(row.cases),
        **({"cases": row.cases} if detail else {}),
        "status": state,
        "updated": row.updated_at.isoformat(),
        "latest": str(row.latest_id) if row.latest_id else None,
        "archive": row.archive or None if detail else None,
        "version": version,
    }


@endpoint("GET", "POST")
def templates(request):
    study_allowed(request.user)
    rows = Template.objects.filter(user=request.user).select_related("user", "workspace", "latest")
    env = services.health()["environments"]
    if request.method == "GET":
        if "problem" in request.GET:
            rows = rows.filter(problem_id=request.GET["problem"])
        rows = rows.defer("latest__config", "archive").order_by("-updated_at", "pk")
        return _page(request, rows, "templates", lambda row: _template(row, env, False))
    data = request.data
    obj(data, ("snapshot", "name", "target", "cases", "id"))
    snapshot = services.get_snapshot(request.user, data.get("snapshot"))
    name = text(data.get("name"), 160, "模板名称").strip()
    require(name, "请填写模板名称")
    target = services.target_program(snapshot, data.get("target"))
    require(target["role"] == "main", "模板自测单元需绑定主解")
    cases = validate_cases(data.get("cases", snapshot.cases))
    require(all(c["expected"] is not None for c in cases), "模板边界测试都要给出预期输出")
    with transaction.atomic():
        problem = snapshot.workspace.problem_id
        row = rows.get(pk=services.uid(data["id"]), problem_id=problem) if "id" in data else None
        if rows.filter(name=name, problem_id=problem).exclude(pk=row.pk if row else None).exists():
            raise Error("同题已有这个模板名，请换名或更新原单元。", 409)
        if row is None:
            row = Template(user=request.user, problem_id=problem)
        row.name, row.target, row.cases = name, target["id"], cases
        row.workspace, row.example, row.latest = snapshot.workspace, target, None
        row.save()
    return _template(row, env)


@endpoint("GET")
def template_detail(request, template_id):
    study_allowed(request.user)
    row = (
        Template.objects.select_related("workspace", "latest")
        .defer("latest__config")
        .get(user=request.user, pk=template_id)
    )
    return _template(row, services.health()["environments"])


@endpoint("POST")
@transaction.atomic
def verify(request, template_id):
    study_allowed(request.user)
    obj(request.data, ("snapshot", "token"))
    row = Template.objects.get(user=request.user, pk=template_id)
    data = {**request.data, "mode": "template", "target": row.target}
    if "snapshot" not in data and row.workspace and row.workspace.user_id == request.user.pk:
        head = row.workspace.snapshots.get(user=request.user, version=row.workspace.head)
        data["snapshot"] = head.pk
    return summary(services.enqueue(request.user, data, suite=row))


@endpoint("POST")
def remove(request, template_id):
    study_allowed(request.user)
    obj(request.data, ())
    Template.objects.get(user=request.user, pk=template_id).delete()
    return {"deleted": True}
