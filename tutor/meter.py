"""Admit requests before any outbound I/O. Keep the transaction short."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from core.http import Error, check_int

from .models import Grant, SiteLimits, Usage

LIMIT_FIELDS = {
    "daily_requests": (1, 1_000_000),
    "monthly_requests": (1, 30_000_000),
    "daily_tokens": (0, 10**12),
    "monthly_tokens": (0, 10**13),
    "concurrent": (1, 32),
    "per_minute": (1, 1000),
}
SITE_DEFAULTS = dict(daily_requests=500, monthly_requests=5000, concurrent=4, per_minute=30)


def site_limits(*, lock=False):
    query = SiteLimits.objects
    if lock:
        query = query.select_for_update()
    return query.get_or_create(pk=1, defaults=SITE_DEFAULTS)[0]


def read_limits(row):
    return {field: getattr(row, field) for field in LIMIT_FIELDS}


def set_limits(row, data):
    for field, (lo, hi) in LIMIT_FIELDS.items():
        if field in data:
            setattr(row, field, check_int(data[field], lo, hi, name="预算"))


def periods(now):
    today = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    return today, month, today + timedelta(days=1), (month + timedelta(days=32)).replace(day=1)


def stats(rows, now):
    day, month, _, _ = periods(now)
    minute = now - timedelta(minutes=1)
    return rows.filter(started__gte=min(month, minute, now - timedelta(minutes=10))).aggregate(
        daily_requests=Count("pk", filter=Q(started__gte=day)),
        monthly_requests=Count("pk", filter=Q(started__gte=month)),
        daily_tokens=Sum("tokens", filter=Q(started__gte=day), default=0),
        monthly_tokens=Sum("tokens", filter=Q(started__gte=month), default=0),
        concurrent=Count("pk", filter=Q(status="running", deadline__gt=now)),
        per_minute=Count("pk", filter=Q(started__gt=minute)),
        estimated=Count("pk", filter=Q(started__gte=month, estimated=True)),
        failed=Count("pk", filter=Q(started__gte=month) & ~Q(status__in=("running", "done"))),
    )


def account_quota(user, grant):
    now = timezone.now()
    _, _, tomorrow, next_month = periods(now)
    used = stats(Usage.objects.filter(user=user), now)
    return {
        "limits": read_limits(grant) if grant and grant.enabled else None,
        "used": used,
        "dayReset": tomorrow.isoformat(),
        "monthReset": next_month.isoformat(),
    }


def enforce(limits, used, reservation, domain):
    for field, maximum in read_limits(limits).items():
        cost = reservation if field.endswith("_tokens") else 1
        if maximum and used[field] + cost > maximum:
            message = {
                "daily_requests": "今日请求次数已用完。",
                "monthly_requests": "本月请求次数已用完。",
                "daily_tokens": "本次预留将超出今日 token 预算，请缩短材料。",
                "monthly_tokens": "本次预留将超出本月 token 预算，请缩短材料。",
                "concurrent": "仍有其他请求正在生成，请先等待或停止。",
                "per_minute": "请求过于频繁，请稍后再试。",
            }[field]
            raise Error(f"{domain} · {message}", 429, field)


def require_grant(user, model, *, lock=False):
    records = Grant.objects.select_for_update() if lock else Grant.objects
    grant = records.filter(user=user, enabled=True, user__is_active=True).first()
    if not grant or not model.enabled or not grant.allowed.filter(pk=model.pk, enabled=True).exists():
        raise Error("该账户尚未获准使用这个模型。", 403, "ai_disabled")
    return grant


@transaction.atomic
def reserve(user, model, request_id, reservation, *, purpose="teach"):
    """Serialize across accounts on one site row, and on SQLite via BEGIN IMMEDIATE."""
    site = site_limits(lock=True)
    now = timezone.now()
    Usage.objects.filter(status="running", deadline__lte=now).update(status="timeout", finished=now)
    records = Usage.objects.filter(user=user)
    if records.filter(request_id=request_id).exists():
        raise Error("这次请求已经受理，请刷新会话查看结果。", 409, "duplicate")
    if purpose == "teach":
        grant = require_grant(user, model, lock=True)
        enforce(grant, stats(records, now), reservation, "个人")
    elif not (user.is_staff and user.is_active and purpose in ("probe", "quality")):
        raise Error("测试连接需要管理员权限。", 403)
    enforce(site, stats(Usage.objects, now), reservation, "全站")
    return Usage.objects.create(
        user=user,
        model=model,
        request_id=request_id,
        started=now,
        name=model.name,
        provider=model.provider,
        tokens=reservation,
        purpose=purpose,
        deadline=now + timedelta(seconds=model.timeout + 5),
    )


def cancel_all(user):
    """A revocation barrier across all workers. It never rewrites previous attempts."""
    Usage.objects.filter(user=user, status="running").update(status="revoked", finished=timezone.now())


def settle(usage, status, actual=None):
    """Do not overwrite a revocation. On missing usage the full reservation is charged."""
    row = Usage.objects.select_for_update().get(pk=usage.pk)
    if row.status == "running":
        row.status = status
        row.finished = timezone.now()
    if type(actual) is int and actual > 0:
        row.tokens, row.estimated = actual, False
    row.save(update_fields=["tokens", "estimated", "status", "finished"])
    return row


def breakdown(now):
    """One row per user and model, with no relationships to the conversation table."""
    _, month, _, _ = periods(now)
    return list(
        Usage.objects.filter(started__gte=month)
        .values("user_id", "provider", "name", "purpose")
        .annotate(
            requests=Count("id"),
            tokenCount=Sum("tokens"),
            estimates=Count("id", filter=Q(estimated=True)),
            failures=Count("id", filter=~Q(status__in=("running", "done"))),
        )
        .order_by("user_id", "provider", "name", "purpose")
    )
