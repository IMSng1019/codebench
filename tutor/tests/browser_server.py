"""Disposable Playwright backend. Only run as a test subprocess.

Production code never imports this module. It has no configuration switches in the app,
does not read the application data directory, and exits when the test closes its pipe.
"""

import json
import os
import secrets
import sys
import tempfile
import threading
import time
from pathlib import Path
from socketserver import ThreadingMixIn
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server


class LocalServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    request_queue_size = 128


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def fixture_response(call):
    from tutor.protocol import Failure

    from .support import EXPLANATION

    payload = json.loads(call.payload)
    system = payload["messages"][0]["content"] if "messages" in payload else payload["instructions"]
    question = (payload.get("messages") or payload["input"])[-1]["content"]
    if "验证不可信内容" in question:
        yield """这段是浏览器安全测试。
<script>window.notAllowed = true</script>
[站外链接](https://blocked.invalid/tracking)
![图片](https://blocked.invalid/image)
![私有图片](/api/images/00000000-0000-0000-0000-000000000000)
"""
    elif "请从中断处继续" in question:
        yield "已续上之前的推导。请把单元素区间留作回归。"
    elif "本轮模式为“只给提示”" in system:
        yield "先想一想，只有一天时区间里会有相邻的两天吗？"
    elif "本轮模式为“只查错”" in system:
        yield "先保留这部分回答。"
        raise Failure("interrupted")
    elif "本轮模式为“反过来考我”" in system:
        for _ in range(15):
            time.sleep(0.15)
            yield None
        yield "请问只有一天时该怎么算？"
    elif "五步" in system:
        for section in EXPLANATION.replace("手推 [4,5]", "看 [样例:1]，手推 [4,5]").splitlines(
            keepends=True
        ):
            time.sleep(0.01)
            yield section
    else:
        yield "OK"
    yield 137


def serve():
    import django
    from django.conf import settings

    if settings.configured or os.environ.get("CB_ENV") == "production":
        raise RuntimeError("只可在独立测试进程使用")
    with tempfile.TemporaryDirectory(prefix="codebench-ai-browser-") as temp:
        runner = os.environ.get("CB_E2E_RUNNER") == "1" and "--with-runner" in sys.argv
        keep = (
            {"CB_RUNNER_IP", "CB_RUNNER_TLS", "CB_RUNNER_PORT", "CB_MANAGER_PORT"} if runner else set()
        )
        for name in tuple(os.environ):
            if name.startswith("CB_") and name not in keep:
                del os.environ[name]
        os.environ.update(
            DJANGO_SETTINGS_MODULE="codebench.settings",
            CB_DATA=temp,
            CB_ENV="development",
            CB_SECRET_KEY=secrets.token_urlsafe(64),
            CB_AI_PUBLIC_KEY=secrets.token_urlsafe(32),
            CB_AI_PUBLIC_BASE_URL="https://models.example.org/gateway/v1",
        )
        django.setup()
        if sys.argv[1:] == ["--isolated-build"]:
            # Parallel UI review may compile into a dedicated, ignored directory.
            # Never accept a caller-supplied filesystem path or touch web/dist.
            settings.FRONTEND = settings.BASE_DIR / "web" / ".cache" / "tutor-build"
            settings.WHITENOISE_ROOT = settings.FRONTEND
        from django.contrib.auth.models import User
        from django.core.management import call_command
        from django.core.wsgi import get_wsgi_application
        from django.db import connections

        from core.models import Snapshot, Workspace
        from core.policy import current_attempt
        from core.workspaces import initial
        from curriculum import PROBLEMS
        from tutor.models import Model

        from .support import BASE, CODE, grant_model

        if Path(settings.DATABASES["default"]["NAME"]).parent.resolve() != Path(temp).resolve():
            raise RuntimeError("测试数据库必须位于独立临时目录")
        if not (settings.FRONTEND / "index.html").is_file():
            raise RuntimeError("先构建 web 生产静态资源再运行浏览器测试")
        call_command("migrate", interactive=False, verbosity=0)
        secret = secrets.token_urlsafe(32)
        owner = User.objects.create_user("test-tutor", password=secret, is_staff=True)
        model, grant = grant_model(owner)
        model.provider = "本机协议测试 · 非真实模型"
        model.save()
        grant.per_minute = 40
        grant.save()
        grant.allowed.add(
            Model.objects.create(
                provider=model.provider,
                name="tutor-b",
                protocol="responses",
                key_ref="PUBLIC",
                base_url=BASE,
                enabled=True,
                stream=False,
            )
        )
        workspace = Workspace.objects.create(user=owner, problem_id="cooling", head=1)
        project = initial("cpp17", CODE)
        project["cases"] = [
            {k: case[k] for k in ("name", "input", "expected")}
            for case in PROBLEMS["cooling"]["samples"]
        ]
        Snapshot.objects.create(
            user=owner,
            workspace=workspace,
            version=1,
            language="cpp17",
            attempt=current_attempt(owner, "cooling"),
            **project,
        )
        from core.tests.live_runner import dispatching

        app = get_wsgi_application()
        with (
            dispatching(runner),
            patch("tutor.network.ProviderCall.events", fixture_response),
            patch("tutor.network.resolve", side_effect=AssertionError("测试不能连接外部服务")),
            make_server(
                "127.0.0.1", 0, app, server_class=LocalServer, handler_class=QuietHandler
            ) as server,
        ):
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                print(
                    json.dumps(
                        {
                            "url": f"http://127.0.0.1:{server.server_port}/",
                            "username": owner.username,
                            "password": secret,
                        }
                    ),
                    flush=True,
                )
                sys.stdin.readline()
            finally:
                server.shutdown()
                worker.join(2)
                connections.close_all()


if __name__ == "__main__":
    serve()
