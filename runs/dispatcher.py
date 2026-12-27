"""Dispatch durable jobs over the fixed private transport, outside web requests."""

import hashlib
import hmac
import json
import threading
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, transaction
from django.db.models import Subquery
from django.utils import timezone

from core.http import Error, audit
from core.policy import guard_run, record_regression, record_result
from runner.protocol import MAX_PAYLOAD, Invalid, Unavailable

from . import transport
from .models import Regression, Run
from .services import ACTIVE, restore_plan


def identity(job):
    owner = hmac.new(
        settings.SECRET_KEY.encode(), f"execution-owner:{job.user_id}".encode(), hashlib.sha256
    ).hexdigest()
    return {"id": str(job.pk), "owner": owner}


def _get(pk):
    return Run.objects.select_related(
        "user", "snapshot__attempt", "snapshot__workspace", "previous__workspace", "source"
    ).get(pk=pk)


def _lease(pk):
    # Polling a large project must not deserialize every private source file or
    # the original counterexample twice per second.
    return (
        Run.objects.select_related(
            "user", "snapshot__attempt", "snapshot__workspace", "previous__workspace"
        )
        .defer(
            "config",
            "result",
            "snapshot__files",
            "snapshot__cases",
            "snapshot__targets",
            "snapshot__folders",
            "previous__files",
            "previous__cases",
            "previous__targets",
            "previous__folders",
        )
        .get(pk=pk)
    )


@transaction.atomic
def claim():
    now = timezone.now()
    busy = Run.objects.filter(state__in=ACTIVE).values("user_id")
    queued = Run.objects.select_for_update().filter(state="queued").exclude(user_id__in=Subquery(busy))
    job = queued.order_by("created_at").only("id").first()
    if job:
        updated = Run.objects.filter(pk=job.pk, state="queued").update(
            state="compiling",
            started_at=now,
            updated_at=now,
        )
        if updated:
            return job.pk
    return None


def expire():
    """A disconnected node cancels jobs on lease expiry. Never rerun automatically."""
    now = timezone.now()
    Run.objects.filter(state__in=ACTIVE, updated_at__lt=now - timedelta(seconds=75)).update(
        state="error",
        verdict="ERROR",
        message="调度器中断，未自动重试",
        finished_at=now,
    )
    Run.objects.filter(state="queued", created_at__lt=now - timedelta(minutes=10)).update(
        state="error",
        verdict="ERROR",
        message="排队超时，请重新发起",
        finished_at=now,
        reserved_ms=0,
    )


def _authorize(job):
    guard_run(job.user, job.snapshot, job.mode, job.build)
    if job.previous_id:
        guard_run(job.user, job.previous, job.mode, job.build)


def _evidence(job):
    results = job.result.get("cases", [])
    if len(results) != len(job.config["cases"]) or not results or job.state != "finished":
        return
    if job.mode == "course":
        # Course evidence is never accepted from a custom checker or subset.
        flags = [row.get("verdict") for row in results]
        if job.verdict in ("PASS", "WA") and all(flag in ("PASS", "WA") for flag in flags):
            failed = [
                case["name"]
                for case, flag in zip(job.config["cases"], flags, strict=False)
                if flag != "PASS"
            ]
            record_result(
                job.user, job.snapshot, str(job.pk), not failed and job.verdict == "PASS", failed
            )
    if job.mode == "replay" and job.verdict == "PASS" and job.source_id and job.previous_id:
        ce = job.source.result.get("counterexample", {})
        current, old = (job.config["programs"][key] for key in ("main", "other"))
        case = job.config["cases"][0]
        if not (
            ce.get("validated")
            and old["digest"] != current["digest"]
            and job.source.user_id == job.user_id
            and job.source.snapshot_id == job.previous_id
            and results[0].get("other", {}).get("verdict") == ce.get("verdict")
            and ce.get("verdict") in ("WA", "RE", "TLE", "MLE", "OLE")
            and results[0].get("verdict") == "PASS"
            and ce.get("input") == case["input"]
        ):
            return
        repaired = Regression.objects.filter(
            user=job.user,
            source_id=job.source_id,
            problem_id=job.snapshot.workspace.problem_id,
            input=case["input"],
            expected=case["expected"],
            repaired__isnull=True,
        ).update(repaired=job)
        # Reopening a lab under another random ID does not re-award the same evidence.
        already = False
        if repaired and job.snapshot.workspace.problem_id.startswith("lab:multi:"):
            already = (
                Regression.objects.filter(
                    user=job.user,
                    problem_id__startswith="lab:multi:",
                    input=case["input"],
                    expected=case["expected"],
                    repaired__isnull=False,
                )
                .exclude(repaired=job)
                .exists()
            )
        if repaired and not already:
            record_regression(job.user, job.snapshot, str(job.source_id))


@transaction.atomic
def finish(pk, state, result):
    job = _get(pk)
    if job.state not in ACTIVE:
        return
    try:
        _authorize(job)
    except Error:
        job.state = "cancelling"
    if job.state == "cancelling" or state == "cancelled":
        state, result = "cancelled", {"verdict": "CANCELLED", "message": "运行已停止"}
    if len(json.dumps(result)) > MAX_PAYLOAD:
        state, result = "error", {"verdict": "ERROR", "message": "测试报告超出存储限额，请减少用例"}
    now = timezone.now()
    job.state = state
    job.result = result
    job.storage_bytes = len(json.dumps(job.config)) + len(json.dumps(result))
    job.updated_at = job.finished_at = now
    job.reserved_ms = min(
        job.reserved_ms, max(1000, int((now - job.started_at).total_seconds() * 1000))
    )
    job.message = str(result.get("message", ""))[:320]
    job.verdict = str(result["verdict"])[:24]
    job.done, job.total = result.get("done", job.done), result.get("total", job.total)
    job.save(
        update_fields=[
            "state",
            "result",
            "updated_at",
            "finished_at",
            "reserved_ms",
            "storage_bytes",
            "message",
            "verdict",
            "done",
            "total",
        ]
    )
    _evidence(job)
    audit(job.user, "run." + state, f"{job.mode} {job.verdict}")


def _update(pk, status):
    if status["state"] not in ACTIVE:
        return
    Run.objects.filter(pk=pk, state__in=["compiling", "running"]).update(
        updated_at=timezone.now(),
        state=status["state"],
        done=status["done"],
        total=status["total"],
        result={"pause": status["pause"]} if status.get("pause") else {},
    )


def dispatch(pk, stop=None):
    stop = stop or threading.Event()
    request_id, terminal = None, False
    close_old_connections()
    try:
        job = _get(pk)
        _authorize(job)
        if job.state != "compiling":
            finish(pk, "cancelled", {})
            return
        plan = restore_plan(job)
        request_id = identity(job)
        status = transport.call("start", {**request_id, "plan": plan})
        last = None
        last_time = timezone.now()
        while True:
            if status["state"] in ("finished", "cancelled", "error"):
                terminal = True
                finish(pk, status["state"], status["result"])
                return
            progress = (
                status["state"],
                status["done"],
                status["total"],
                (status.get("pause") or {}).get("ticket"),
            )
            now = timezone.now()
            if progress != last or now - last_time > timedelta(seconds=5):
                _update(pk, status)
                last, last_time = progress, now
            stop.wait(0.4)
            current = _lease(pk)
            cancel = stop.is_set() or current.state not in ("compiling", "running")
            try:
                _authorize(current)
            except Error:
                cancel = True
            status = transport.call("cancel" if cancel else "poll", request_id)
            if cancel and status["state"] == "cancelling":
                # Cancellation is acknowledged only after every process has stopped.
                threading.Event().wait(0.15)
    except Run.DoesNotExist:
        return
    except Error:
        finish(pk, "cancelled", {})
    except (Unavailable, Invalid) as exc:
        finish(pk, "error", {"verdict": "ERROR", "message": str(exc)})
    except Exception:
        finish(pk, "error", {"verdict": "ERROR", "message": "运行服务异常，未作通过判断"})
    finally:
        if request_id:
            try:
                transport.call("forget" if terminal else "cancel", request_id)
            except (Invalid, Unavailable):
                pass  # The node's lease cleanup remains authoritative.
        close_old_connections()
