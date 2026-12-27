"""Loopback-only wire tests. The production resolver never permits this test server."""

import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from tutor.network import ProviderCall
from tutor.protocol import Failure

from .test_protocol import MESSAGES, choice, model, sse

OPENSSL = shutil.which("openssl")
if not OPENSSL and Path("C:/Program Files/Git/usr/bin/openssl.exe").exists():
    OPENSSL = "C:/Program Files/Git/usr/bin/openssl.exe"


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.observed.append((self.path, self.headers["Authorization"], data))
        if data["model"] == "redirect":
            self.send_response(307)
            self.send_header("Location", "/another/endpoint")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        if data["model"] == "interrupted":
            self.wfile.write(sse(choice("前半段")).read())
        elif data["model"] == "hold":
            self.wfile.write(sse(choice("收到")).read())
            self.connection.settimeout(4)
            try:
                if not self.connection.recv(1):
                    self.server.peer_closed.set()
            except TimeoutError:
                return
            except OSError:
                self.server.peer_closed.set()
        elif self.path.endswith("/responses"):
            self.wfile.write(
                json.dumps(
                    {
                        "output": [
                            {"type": "message", "content": [{"type": "output_text", "text": "示范"}]}
                        ],
                        "usage": {"total_tokens": 12},
                    }
                ).encode()
            )
        else:
            self.wfile.write(sse(choice("前半段"), choice("后半段"), "[DONE]").read())


@skipUnless(OPENSSL, "可选本地 TLS 测试需要安装 openssl")
class LocalTLSTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        temp = stack.enter_context(tempfile.TemporaryDirectory())
        certificate, key = [str(Path(temp, f"{name}.pem")) for name in ("cert", "key")]
        subprocess.run(
            [
                OPENSSL,
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=teaching.example.org",
                "-addext",
                "subjectAltName=DNS:teaching.example.org",
                "-addext",
                "basicConstraints=critical,CA:TRUE",
                "-keyout",
                key,
                "-out",
                certificate,
            ],
            capture_output=True,
            check=True,
            timeout=15,
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, key)
        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Endpoint))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.observed = []
        server.peer_closed = threading.Event()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join, 2)
        stack.callback(server.shutdown)
        cls.server = server
        cls.base = f"https://teaching.example.org:{server.server_port}/course/v1"
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "CB_AI_UNIT_BASE_URL": cls.base,
                    "CB_AI_UNIT_KEY": "unit-test-only",
                },
            )
        )
        client = ssl.create_default_context(cafile=certificate)
        stack.enter_context(patch("tutor.network.ssl.create_default_context", return_value=client))
        stack.enter_context(
            patch(
                "tutor.network.resolve",
                return_value=[
                    (socket.AF_INET, socket.SOCK_STREAM, 6, server.server_address),
                ],
            )
        )

    def invoke(self, **kwargs):
        config = model(base_url=self.base, key_ref="UNIT", timeout=5, **kwargs)
        return (item for item in ProviderCall(config, MESSAGES).events() if item is not None)

    def test_chat_over_tls(self):
        self.assertEqual(list(self.invoke()), ["前半段", "后半段"])
        path, bearer, data = self.server.observed[-1]
        self.assertEqual(path, "/course/v1/chat/completions")
        self.assertEqual(bearer, "Bearer unit-test-only")
        self.assertEqual(data["messages"], MESSAGES)

    def test_responses_over_tls(self):
        self.assertEqual(list(self.invoke(protocol="responses", stream=False)), ["示范", 12])
        self.assertEqual(self.server.observed[-1][0], "/course/v1/responses")

    def test_interrupted_socket(self):
        call = self.invoke(name="interrupted")
        self.assertEqual(next(call), "前半段")
        with self.assertRaisesRegex(Failure, "中断"):
            next(call)

    def test_cancel_stalled_upstream(self):
        self.server.peer_closed.clear()
        options = model(base_url=self.base, key_ref="UNIT", name="hold", timeout=5)
        events = ProviderCall(options, MESSAGES).events()
        self.assertEqual(next(piece for piece in events if piece is not None), "收到")
        events.close()
        self.assertTrue(self.server.peer_closed.wait(timeout=2))

    def test_deadline_includes_silent_stream(self):
        self.server.peer_closed.clear()
        options = model(base_url=self.base, key_ref="UNIT", name="hold", timeout=1)
        with self.assertRaisesRegex(Failure, "超时"):
            list(ProviderCall(options, MESSAGES).events())
        self.assertTrue(self.server.peer_closed.wait(timeout=2))

    def test_certificate_must_still_match_authorized_name(self):
        before = len(self.server.observed)
        alternate = self.base.replace("teaching.", "another.")
        with patch.dict(os.environ, {"CB_AI_UNIT_BASE_URL": alternate}):
            options = model(base_url=alternate, key_ref="UNIT", timeout=5)
            with self.assertRaisesRegex(Failure, "证书"):
                list(ProviderCall(options, MESSAGES).events())
        self.assertEqual(len(self.server.observed), before)

    def test_does_not_follow_redirect(self):
        before = len(self.server.observed)
        with self.assertRaisesRegex(Failure, "重定向"):
            list(self.invoke(name="redirect"))
        self.assertEqual(len(self.server.observed), before + 1)
