from datetime import timedelta

from django.apps import AppConfig
from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.utils import timezone


def _login(sender, request, user, **kwargs):
    from .models import Device

    if request is None:
        return
    ua = request.META.get("HTTP_USER_AGENT", "")
    browser = next((s for s in ("Edg", "Firefox", "Chrome", "Safari") if s + "/" in ua), "浏览器")
    os = next((s for s in ("Windows", "Android", "iPhone", "iPad", "Mac", "Linux") if s in ua), "其他")
    if not request.session.session_key:
        request.session.create()
    Device.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={
            "user": user,
            "label": f"{browser} · {os}",
            "expires_at": timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE),
        },
    )


def _logout(sender, request, user, **kwargs):
    from .models import Device

    if request is not None and request.session.session_key:
        Device.objects.filter(session_key=request.session.session_key).delete()


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        user_logged_in.connect(_login, dispatch_uid="codebench-device")
        user_logged_out.connect(_logout, dispatch_uid="codebench-revoke")
