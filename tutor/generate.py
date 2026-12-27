"""An approved turn has exactly one metered call and one terminal state."""

import json
import time
from contextlib import closing
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import StreamingHttpResponse
from django.utils import timezone

from core.http import Error, api, audit, check_int
from core.models import Device
from core.policy import guard_ai, record_help

from . import consent, meter, teaching
from .checks import no_secret
from .models import Turn, Usage
from .network import ProviderCall
from .protocol import MESSAGES, Failure


def sse(kind, **kwargs):
    return "data: " + json.dumps({"type": kind, **kwargs}, ensure_ascii=False) + "\n\n"


def allowed(usage, user, session_key, scope, subject):
    """Re-check in-flight access in the database, including for other WSGI workers."""
    now = timezone.now()
    records = Usage.objects.filter(pk=usage.pk, user=user, user__is_active=True)
    if usage.purpose == "teach":
        records = records.filter(
            model__enabled=True, model__grant__user=user, model__grant__enabled=True
        )
    else:
        records = records.filter(user__is_staff=True)
    live = records.values_list("status", flat=True).first()
    if live != "running":
        raise Failure(live if live in ("cancelled", "timeout") else "revoked")
    if usage.deadline <= now:
        raise Failure("timeout")
    if not Device.objects.filter(
        user=user,
        session_key=session_key,
        expires_at__gt=now,
        last_active__gt=now - timedelta(seconds=settings.SESSION_IDLE_SECONDS),
    ).exists():
        raise Failure("revoked")
    try:
        guard_ai(user, scope, subject)
    except Error:
        raise Failure("revoked") from None


def _observe(approved, turn, body):
    # Record only observed content. A panel opening, provider rejection or empty reply
    # can never count as an answer, and a late conversation cannot rewrite a solved attempt.
    if len(body.strip()) < 12 and approved.mode not in ("term", "meaning", "hint"):
        return
    level = teaching.help_level(body, approved.mode, approved.hint)
    if level > turn.level:
        try:
            record_help(
                approved.user,
                approved.thread.scope,
                approved.thread.subject,
                level,
                f"ai:{turn.pk}",
            )
        except Error:
            raise Failure("revoked") from None
        turn.level = level


@transaction.atomic
def finish(approved, turn, usage, outcome, answer, actual):
    row = meter.settle(usage, outcome, actual)
    if row.status == "revoked":
        answer = ""
    if answer:
        try:
            _observe(approved, turn, answer)
        except Failure:
            row.status = "revoked"
            row.save(update_fields=["status"])
            answer = ""
    Turn.objects.filter(pk=turn.pk, thread__user=approved.user).update(
        answer=answer,
        level=turn.level,
        reusable=row.status in ("done", "clipped", "interrupted", "cancelled", "timeout", "network"),
    )
    audit(
        approved.user,
        "tutor.usage",
        f"model={usage.model_id} status={row.status} tokens={row.tokens} estimated={row.estimated}",
    )
    return row


def generate(approved, usage, turn, session_key):
    """Flush short batches, with heartbeat checks also covering stalled nonstreaming APIs."""
    answer, pending = "", ""
    actual = None
    status = "interrupted"
    shielded = approved.mode in teaching.SHIELDED
    user, thread = approved.user, approved.thread

    def check():
        allowed(usage, user, session_key, thread.scope, thread.subject)

    try:
        check()
        yield sse("start", turn=turn.pk)
        check()
        last = 0
        call = ProviderCall(approved.model, approved.messages)
        with closing(call.events()) as events:
            for item in events:
                if type(item) is int:
                    actual = item
                elif isinstance(item, str):
                    pending += item
                if item is not None and time.monotonic() - last < 0.09:
                    continue
                check()
                last = time.monotonic()
                if shielded or not pending:
                    if item is None:
                        yield sse("ping")
                    continue
                no_secret(answer[-512:] + pending)
                answer += pending
                _observe(approved, turn, answer)
                yield sse("delta", text=pending)
                pending = ""
        check()
        if pending:
            no_secret(answer[-512:] + pending)
            teaching.check_mode(answer + pending, approved.mode, approved.hint)
            answer += pending
            _observe(approved, turn, answer)
            yield sse("delta", text=pending)
            pending = ""
        status = "done" if answer.strip() else "empty"
    except Error:
        status = "blocked"
    except Failure as exc:
        status = exc.code
        # A valid partial prefix is useful after an interruption. Never disclose content
        # withheld by a mode guard, expired authorization or a user's explicit stop.
        if pending and not shielded and status in ("interrupted", "network", "timeout", "clipped"):
            try:
                check()
                no_secret(answer[-512:] + pending)
                answer += pending
            except (Error, Failure):
                pass
    except GeneratorExit:
        status = "cancelled"
        raise
    finally:
        row = finish(approved, turn, usage, status, answer, actual)
    yield sse(
        "done",
        turn=turn.pk,
        status=row.status,
        error=MESSAGES.get(row.status, ""),
        tokens=row.tokens,
        estimated=row.estimated,
        level=turn.level,
    )


@api("POST")
def preview(request):
    return consent.build(request.user, request.data).preview()


@api("POST")
def send(request):
    with transaction.atomic():
        approved = consent.build(request.user, request.data)
        request_id = approved.verify(request.data.get("ticket"))
        usage = meter.reserve(request.user, approved.model, request_id, approved.budget)
        turn = Turn.objects.create(
            thread=approved.thread,
            usage=usage,
            snapshot=approved.snapshot,
            mode=approved.mode,
            hint=approved.hint,
            question=approved.question,
            labels=approved.labels,
            sources=approved.sources,
            files=approved.files,
            candidates=approved.candidates,
        )
        approved.thread.save(update_fields=["updated"])
    response = StreamingHttpResponse(
        generate(approved, usage, turn, request.session.session_key),
        content_type="text/event-stream; charset=utf-8",
    )
    response["X-Accel-Buffering"] = "no"
    return response


@api("POST")
def stop(request):
    usage = Usage.objects.get(
        user=request.user,
        turn__thread__user=request.user,
        turn__id=check_int(request.data.get("turn")),
    )
    Usage.objects.filter(pk=usage.pk, status="running").update(
        status="cancelled", finished=timezone.now()
    )
    return {"ok": True}
