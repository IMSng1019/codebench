"""Owner-scoped JSON. Browser requests never contact the isolated VM directly."""

from functools import wraps

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.http import Error, api, audit
from core.models import Snapshot
from core.policy import active_check, active_contest, guard_run, study_allowed
from runner.lesson import lessons
from runner.protocol import (
    Invalid,
    Unavailable,
    number,
    obj,
    paired_cases,
    require,
    text,
    validate_cases,
)

from . import services, transport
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
        result = transport.call("admin", request.data, manager=True)
        audit(request.user, "run.language", f"{request.data['action']} {request.data['language']}")
        return result
    return transport.call("status", {}, manager=True)


@endpoint("GET")
def lesson(request):
    study_allowed(request.user)
    return {"labs": lessons()}


@endpoint("POST")
def pairs(request):
    contest = active_contest(request.user)
    if contest and not contest.rules.get("import"):
        raise Error("本场规则未开放文件导入。", 403)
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
    run = services.visible_runs(request.user).select_related("snapshot").get(pk=run_id)
    return _details(request.user, run)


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
        run.finished_at = now
        run.verdict = "CANCELLED"
    elif run.state in ("compiling", "running"):
        run.state = "cancelling"
    else:
        return summary(run)
    run.updated_at = now
    run.save(update_fields=["state", "message", "reserved_ms", "finished_at", "verdict", "updated_at"])
    audit(request.user, "run.cancel", run.mode)
    return summary(run)


def _regression(row):
    return {
        "id": str(row.pk),
        "problem": row.problem_id,
        "name": row.name,
        "input": row.input,
        "expected": row.expected,
        "notes": row.notes,
        "provenance": row.provenance,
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
    return {"regressions": [_regression(row) for row in rows.order_by("-created_at")[:64]]}


def _template(row, environments):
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
            head = Snapshot.objects.filter(
                user=row.user, workspace=row.workspace, version=F("workspace__head")
            ).first()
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
        "example": row.example,
        "cases": row.cases,
        "status": state,
        "updated": row.updated_at.isoformat(),
        "latest": str(row.latest_id) if row.latest_id else None,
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
        return {"templates": [_template(row, env) for row in rows.order_by("-updated_at")[:64]]}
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
