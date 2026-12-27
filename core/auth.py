import hashlib
import hmac
import secrets
import unicodedata
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from django.utils import timezone

from .http import Error, api, audit, check_int, check_string, choice
from .models import Audit, Credential, Device, LoginBucket, Profile

DENIED = "账号或密码不正确，或账号不可用。"
BAD_TICKET = "凭证无效、已使用或已过期。"


def username_of(value):
    value = unicodedata.normalize("NFKC", check_string(value, 48, name="用户名")).strip().casefold()
    try:
        UnicodeUsernameValidator()(value)
    except ValidationError as exc:
        raise Error("用户名可使用中文、字母、数字和 @ . + - _。") from exc
    if not 2 <= len(value) <= 48:
        raise Error("用户名需要 2 到 48 个字符。")
    return value


def set_password(user, password):
    check_string(password, 256, name="密码")
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise Error(" ".join(exc.messages)) from exc
    user.set_password(password)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _ip(request):
    if settings.PRODUCTION:
        # The only public hop must replace this header.
        return request.META.get("HTTP_X_REAL_IP", request.META.get("REMOTE_ADDR", "unknown"))[:128]
    return request.META.get("REMOTE_ADDR", "unknown")


def throttle(request, namespace, account=""):
    now = timezone.now()
    limits = [("ip", _ip(request), 36)]
    if account:
        limits.append(("account", account, 9))
    blocked = False
    with transaction.atomic():
        for scope, value, limit in limits:
            payload = f"{namespace}/{scope}/{value}".encode()
            key = hmac.digest(settings.SECRET_KEY.encode(), payload, "sha256").hex()
            bucket, _ = LoginBucket.objects.get_or_create(
                key=key, defaults={"expires_at": now + timedelta(minutes=10)}
            )
            if bucket.expires_at <= now:
                bucket.attempts = 0
                bucket.expires_at = now + timedelta(minutes=10)
            if bucket.attempts >= limit:
                blocked = True
            else:
                bucket.attempts += 1
                bucket.save()
        if secrets.randbelow(32) == 0:
            LoginBucket.objects.filter(expires_at__lte=now).delete()
    if blocked:
        raise Error("尝试过于频繁，请稍后再试。", 429, "rate")
    return key


def _profile(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return {
        "id": user.pk,
        "username": user.username,
        "staff": user.is_staff,
        "minutes": profile.minutes,
        "goal": profile.goal,
        "focus": profile.focus,
        "language": profile.language,
        "prefs": profile.prefs,
        "intervals": profile.intervals or [1, 3, 7, 14],
        "lastRef": profile.last_ref,
        "lastKind": profile.last_kind,
    }


@api("GET", public=True)
def session(request):
    get_token(request)
    return {"user": _profile(request.user) if request.user.is_authenticated else None}


def _enter(request, user):
    if request.user.is_authenticated:
        logout(request)
    login(request, user)
    get_token(request)
    return {"user": _profile(user)}


@api("POST", public=True)
def sign_in(request):
    raw = check_string(request.data.get("username", ""), 100, empty=True)
    account = unicodedata.normalize("NFKC", raw).strip().casefold()
    key = throttle(request, "login", account or "?")
    password = check_string(request.data.get("password", ""), 256, empty=True)
    user = authenticate(request, username=account, password=password)
    if not user:
        audit(None, "login.denied")
        raise Error(DENIED, 401, "credentials")
    LoginBucket.objects.filter(pk=key).delete()
    return _enter(request, user)


@api("POST")
def sign_out(request):
    _cancel(request.user)
    logout(request)
    get_token(request)
    return {"ok": True}


def _cancel(user):
    from tutor.meter import cancel_all

    cancel_all(user)


def revoke_all(user):
    keys = list(Device.objects.filter(user=user).values_list("session_key", flat=True))
    Session.objects.filter(session_key__in=keys).delete()
    Device.objects.filter(user=user).delete()
    Credential.objects.filter(subject=user, used_at__isnull=True).update(revoked=True)
    transaction.on_commit(lambda: _cancel(user))


@api("POST", public=True)
def redeem(request):
    data = request.data
    throttle(request, "redeem")
    token = check_string(data.get("token"), 100).strip()
    resetting = data.get("mode") == "reset"
    try:
        with transaction.atomic():
            now = timezone.now()
            ticket = (
                Credential.objects.select_related("subject")
                .filter(
                    digest=_digest(token),
                    used_at=None,
                    revoked=False,
                    expires_at__gt=now,
                    subject__isnull=not resetting,
                )
                .first()
            )
            if not ticket or (resetting and not ticket.subject.is_active):
                raise Error(BAD_TICKET)
            if not Credential.objects.filter(pk=ticket.pk, used_at=None, revoked=False).update(
                used_at=now
            ):
                raise Error(BAD_TICKET)
            user = ticket.subject if resetting else User(username=username_of(data.get("username")))
            set_password(user, data.get("password"))
            user.save()
            if resetting:
                revoke_all(user)
            audit(user, "account.reset" if resetting else "account.join")
    except IntegrityError as exc:
        raise Error("用户名已使用或凭证已失效。", 409) from exc
    return _enter(request, user)


@api("POST")
def change_password(request):
    throttle(request, "password", str(request.user.pk))
    with transaction.atomic():
        user = User.objects.get(pk=request.user.pk, is_active=True)
        if not user.check_password(check_string(request.data.get("current"), 256)):
            raise Error("当前密码不正确。")
        set_password(user, request.data.get("password"))
        user.save(update_fields=["password"])
        revoke_all(user)
        audit(user, "account.password")
    logout(request)
    get_token(request)
    return {"ok": True}


@api("GET", "POST")
def devices(request):
    rows = Device.objects.filter(user=request.user, expires_at__gt=timezone.now())
    if request.method == "POST":
        target = check_string(request.data.get("device"), 40)
        others = rows.exclude(session_key=request.session.session_key)
        if target != "others":
            try:
                others = others.filter(pk=target)
            except ValidationError as exc:
                raise Error("设备编号无效。") from exc
        with transaction.atomic():
            Session.objects.filter(session_key__in=others.values("session_key")).delete()
            others.delete()
            audit(request.user, "account.revoke_session")
    return {
        "items": [
            {
                "id": d.pk,
                "label": d.label,
                "last": d.last_active,
                "expires": d.expires_at,
                "current": d.session_key == request.session.session_key,
            }
            for d in rows.order_by("-last_active")
        ]
    }


@api("GET", staff=True)
def overview(request):
    users = User.objects.order_by("id").values("id", "username", "is_active", "is_staff", "date_joined")
    invites = Credential.objects.filter(used_at=None, revoked=False, expires_at__gt=timezone.now())
    return {
        "users": list(users),
        "tickets": list(invites.order_by("-id").values("id", "subject_id", "expires_at")),
        "audit": list(Audit.objects.order_by("-id").values("user_id", "action", "created_at")[:50]),
    }


@api("POST", staff=True)
@transaction.atomic
def manage(request):
    data = request.data
    action = choice(data.get("action"), ("invite", "reset", "revoke", "enable", "disable"))
    subject = None
    if action == "revoke":
        ticket = Credential.objects.get(pk=check_int(data.get("id")), used_at=None)
        ticket.revoked = True
        ticket.save(update_fields=["revoked"])
        audit(request.user, "ticket.revoke", ticket.pk)
        return {"ok": True}
    if action != "invite":
        subject = User.objects.get(pk=check_int(data.get("id")), is_staff=False)
        if action in ("enable", "disable"):
            subject.is_active = action == "enable"
            subject.save(update_fields=["is_active"])
            if not subject.is_active:
                revoke_all(subject)
            audit(request.user, "account." + action, subject.pk)
            return {"ok": True}
        if not subject.is_active:
            raise Error("请先启用账号。")
        Credential.objects.filter(subject=subject, used_at=None).update(revoked=True)
    ttl = check_int(
        data.get("minutes", 30 if subject else 1440), 1, 60 if subject else 10080, "有效分钟数"
    )
    token = secrets.token_urlsafe(32)
    expires = timezone.now() + timedelta(minutes=ttl)
    ticket = Credential.objects.create(
        issued_by=request.user, subject=subject, digest=_digest(token), expires_at=expires
    )
    audit(request.user, "ticket." + action, ticket.pk)
    return {"token": token, "expires": expires, "id": ticket.pk}
