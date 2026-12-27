from django.conf import settings
from django.db import connection
from django.http import FileResponse, HttpResponse, JsonResponse
from django.urls import include, path


def index(request):
    doc = settings.FRONTEND / "index.html"
    if not doc.is_file():
        return HttpResponse("请进入 web 目录执行 npm ci 和 npm run build，然后重启服务。", status=503)
    return FileResponse(doc.open("rb"), content_type="text/html; charset=utf-8")


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return JsonResponse({"status": "ok"})


def csrf_failure(request, reason=""):
    return JsonResponse({"error": "页面凭证已过期，请刷新后再试。", "code": "csrf"}, status=403)


def server_error(request):
    return JsonResponse({"error": "服务暂不可用，请稍后再试。", "code": "internal"}, status=500)


handler500 = server_error
urlpatterns = [
    path("", index),
    path("healthz", health),
    path("api/tutor/", include("tutor.urls")),
    path("api/runs/", include("runs.urls")),
    path("api/", include("core.urls")),
]
