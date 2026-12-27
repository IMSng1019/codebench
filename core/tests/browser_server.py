"""Loopback-only Playwright fixture. Transplant no users, credentials or test data into a development database."""

import json
import os
import secrets
import sys
import tempfile
import threading
from io import StringIO
from pathlib import Path
from socketserver import ThreadingMixIn
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server


class Local(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    request_queue_size = 128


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
        stop = threading.Event()

        def worker():
            from runs import dispatcher, services

            try:
                while not stop.is_set():
                    services.refresh()
                    pk = dispatcher.claim()
                    if pk:
                        dispatcher.dispatch(pk, stop)
                    else:
                        stop.wait(0.55)
            finally:
                connections.close_all()

        if runner:
            from runs import services

            services.refresh()
            if not services.health()["available"]:
                connections.close_all()
                raise RuntimeError("未接通验收隔离节点，不能运行")
            thread = threading.Thread(target=worker, daemon=True)
            thread.start()
        with make_server(
            "127.0.0.1", 0, get_wsgi_application(), server_class=Local, handler_class=Quiet
        ) as srv:
            http = threading.Thread(target=srv.serve_forever, daemon=True)
            http.start()
            try:
                print(
                    json.dumps(
                        {"base": "http://127.0.0.1:" + str(srv.server_port) + "/", "secret": secret}
                    ),
                    flush=True,
                )
                sys.stdin.readline()
            finally:
                stop.set()
                srv.shutdown()
                http.join(3)
                if runner:
                    thread.join(15)
                connections.close_all()


if __name__ == "__main__":
    run()
