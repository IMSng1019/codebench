from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.utils import timezone

from core.models import Device


def activity_counts(request):
    """Background request traffic must not make an idle session permanent."""
    if request.method == "GET":
        return not (
            request.path in ("/healthz", "/api/activity", "/api/runs/status", "/api/runs/admin")
            or request.path.startswith("/api/contests/")
            or request.path.startswith("/api/runs/")
            and request.GET.get("progress") == "1"
        )
    return True


class Headers:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        app = request.path in ("/", "/index.html")
        if request.path.startswith("/api/") or app:
            response["Cache-Control"] = "private, no-store, max-age=0"
        frames = "https://www.luogu.com.cn/problem/" if app else "'none'"
        response["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; "
            "script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self'; worker-src 'self' blob:; "
            f"frame-src {frames}; frame-ancestors 'none'; form-action 'self'"
        )
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        return response


class DeviceGuard:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            key = request.session.session_key
            now = timezone.now()
            device = Device.objects.filter(user=request.user, session_key=key).first()
            if not device:
                logout(request)
            else:
                if (
                    device.expires_at <= now
                    or (now - device.last_active).total_seconds() > settings.SESSION_IDLE_SECONDS
                ):
                    device.delete()
                    logout(request)
                elif activity_counts(request) and now - device.last_active > timedelta(
                    seconds=min(45, settings.SESSION_IDLE_SECONDS / 4)
                ):
                    Device.objects.filter(pk=device.pk).update(last_active=now)
        return self.get_response(request)
