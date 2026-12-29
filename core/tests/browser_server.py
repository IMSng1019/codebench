"""Loopback-only Playwright fixture. Transplant no users, credentials or test data into a development database."""

import json
import os
import secrets
import sys
import tempfile
import threading
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from socketserver import ThreadingMixIn
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server


class Local(ThreadingMixIn, WSGIServer):
    # Join outstanding request handlers before deleting the temporary SQLite
    # database. A browser may still be finishing a dashboard request on exit.
    daemon_threads = False
    request_queue_size = 128

    def process_request_thread(self, request, client_address):
        from django.db import connections

        try:
            request.settimeout(5)
            super().process_request_thread(request, client_address)
        finally:
            connections.close_all()


class Quiet(WSGIRequestHandler):
    def log_message(self, *_args):
        pass


def run():
    import django
    from django.conf import settings

    if settings.configured or os.getenv("CB_ENV") == "production":
        raise RuntimeError("浏览器验收需要独立测试进程")
    runner = os.environ.get("CB_E2E_RUNNER") == "1"
    keys = {"CB_RUNNER_IP", "CB_RUNNER_PORT", "CB_MANAGER_PORT", "CB_RUNNER_TLS"} if runner else set()
    if runner and os.environ.get("CB_RUNNER_IP") != "127.0.0.1":
        raise RuntimeError("本地验收只允许访问专用回环测试节点。")
    with tempfile.TemporaryDirectory(prefix="codebench-ui-") as root:
        for k in tuple(os.environ):
            if k.startswith("CB_") and k not in keys:
                del os.environ[k]
        os.environ.update(
            DJANGO_SETTINGS_MODULE="codebench.settings",
            CB_DATA=root,
            CB_SECRET_KEY=secrets.token_urlsafe(64),
        )
        django.setup()
        from django.core.management import call_command
        from django.core.wsgi import get_wsgi_application
        from django.db import connections

        if Path(settings.DATABASES["default"]["NAME"]).parent.resolve() != Path(root).resolve():
            raise RuntimeError("禁止使用现有的应用库")
        call_command("migrate", interactive=False, verbosity=0)
        secret = secrets.token_urlsafe(32)
        with patch("sys.stdin", StringIO(secret)):
            call_command("initadmin", "lin", password_stdin=True, stdout=StringIO())
        from core.tests.live_runner import dispatching

        with (
            dispatching(runner),
            make_server(
                "127.0.0.1", 0, get_wsgi_application(), server_class=Local, handler_class=Quiet
            ) as srv,
        ):
            http = threading.Thread(target=srv.serve_forever, daemon=True)
            http.start()
            try:
                print(
                    json.dumps(
                        {"base": "http://127.0.0.1:" + str(srv.server_port) + "/", "secret": secret}
                    ),
                    flush=True,
                )
                # Only the controlling test subprocess can advance time. There
                # is deliberately no route, query argument or setting for this.
                if sys.stdin.readline().strip() == "next-study-day":

                    class NextDay(datetime):
                        @classmethod
                        def now(cls, tz=None):
                            return super().now(tz) + timedelta(days=1)

                    with patch("django.utils.timezone.datetime", NextDay):
                        print("advanced", flush=True)
                        sys.stdin.readline()
            finally:
                srv.shutdown()
                http.join(3)
                connections.close_all()


if __name__ == "__main__":
    run()
