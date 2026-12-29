"""Regression gates for the product's trust boundaries. These complement runtime tests."""

import ast
import base64
from io import BytesIO

from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase, TestCase
from PIL import Image

from core.models import Illustration, PersonalProblem
from core.problems import identify
from curriculum import EXTERNAL
from tutor.network import normalize
from tutor.protocol import Failure

from .test_auth import send


class ApplicationPolicy(SimpleTestCase):
    def test_outbound_uses_one_of_two_application_transports(self):
        root = settings.BASE_DIR
        scope = ["core", "tutor", "codebench", "runs", "curriculum"]
        scripts = [
            path
            for app in scope
            for path in (root / app).rglob("*.py")
            if "tests" not in path.parts
            and not path.name.startswith("test")
            and path.name != "verify_cpp.py"
        ]
        scripts.extend(
            (root / "runner" / name)
            for name in [
                "protocol.py",
                "address.py",
                "bundle.py",
                "lesson.py",
                "comparison.py",
                "reduction.py",
            ]
        )
        flagged = {
            "socket",
            "http.client",
            "urllib.request",
            "requests",
            "httpx",
            "urllib3",
            "aiohttp",
            "subprocess",
            "paramiko",
            "playwright",
            "selenium",
            "webbrowser",
            "ftplib",
            "imaplib",
            "smtplib",
        }
        transports = set()
        for path in scripts:
            relative = path.relative_to(root).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    prefix = node.module or ""
                    imports = [prefix, *[prefix + "." + a.name for a in node.names]]
                else:
                    continue
                for item in imports:
                    self.assertFalse(item.startswith("PIL.ImageMath"), relative)
                    if item in flagged or item.split(".")[0] in flagged:
                        transports.add((relative, item if item in flagged else item.split(".")[0]))
        self.assertEqual(
            transports,
            {
                ("runs/transport.py", "http.client"),
                ("tutor/network.py", "http.client"),
                ("tutor/network.py", "socket"),
            },
        )

    def test_each_known_question_has_a_clean_direct_link(self):
        for item in EXTERNAL:
            official = identify(item["url"])
            self.assertEqual(official["url"], item["url"])
            self.assertEqual(official["id"], item["id"])
            with self.assertRaises(Failure):
                normalize(item["url"])
        for host in ("oj7.cn", "www.oj7.cn", "www.luogu.com.cn", "codeforces.com"):
            with self.assertRaises(Failure):
                normalize(f"https://{host}/v1")


class PrivateEndpoints(TestCase):
    def test_only_the_app_can_frame_the_public_problem_path(self):
        for path in ("/", "/index.html", "/api/session"):
            with self.subTest(path=path):
                response = self.client.get(path)
                policy = dict(
                    directive.strip().split(" ", 1)
                    for directive in response["Content-Security-Policy"].split(";")
                    if directive.strip()
                )
                self.assertEqual(
                    policy.get("frame-src"),
                    "https://www.luogu.com.cn/problem/" if path != "/api/session" else "'none'",
                )
                self.assertEqual(policy["frame-ancestors"], "'none'")
                self.assertEqual(policy["connect-src"], "'self'")
                self.assertEqual(policy["script-src"], "'self'")
                self.assertEqual(policy["form-action"], "'self'")
                self.assertEqual(response["Referrer-Policy"], "no-referrer")

    def test_no_public_api_for_course_and_user_data(self):
        for path in (
            "dashboard",
            "activity",
            "catalog",
            "workspaces",
            "auth/devices",
            "admin/accounts",
            "admin/rewards",
            "notebook",
            "contests",
            "tutor/memory",
            "tutor/admin",
            "runs/admin",
            "runs/list",
            "runs/status",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get("/api/" + path).status_code, 401)
        for path in (
            "workspaces/open",
            "workspaces/restore",
            "archive/export",
            "images",
            "runs/start",
            "auth/password",
            "tutor/send",
            "plan",
            "check",
            "preferences",
        ):
            self.assertEqual(send(self.client, path).status_code, 401, path)

    def test_image_allowlist_includes_only_static_web_formats(self):
        student = User.objects.create_user("reader")
        self.client.force_login(student)
        for fmt in ("PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF"):
            with self.subTest(fmt=fmt):
                image = BytesIO()
                Image.new("RGB", (2, 2)).save(image, fmt)
                response = send(
                    self.client, "images", image=base64.b64encode(image.getvalue()).decode()
                )
                if fmt in ("PNG", "JPEG", "WEBP"):
                    self.assertEqual(response.status_code, 200)
                    data = self.client.get(response.json()["url"])
                    self.assertEqual(data["Content-Type"], "image/png")
                    self.assertEqual(data["X-Content-Type-Options"], "nosniff")
                else:
                    self.assertEqual(response.status_code, 400)
        self.assertEqual(
            Illustration.objects.values("digest").distinct().count(), Illustration.objects.count()
        )

    def test_identity_switch_blocks_stale_headers_even_for_unique_objects(self):
        self.client.force_login(User.objects.create_user("day"))
        other = Client()
        other.force_login(User.objects.create_user("night"))
        result = other.post(
            "/api/problems/create",
            {"rawId": "P8218"},
            content_type="application/json",
            HTTP_X_CODEBENCH_ACTOR=str(User.objects.get(username="day").pk),
        )
        self.assertEqual(result.status_code, 401)
        self.assertFalse(PersonalProblem.objects.exists())

    def test_competition_site_and_private_resources_use_no_store_and_csp(self):
        self.client.force_login(User.objects.create_user("cloud"))
        for url in ("/api/session", "/api/dashboard", "/api/workspaces", "/api/contests"):
            response = self.client.get(url)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response["Referrer-Policy"], "no-referrer")
            self.assertIn("connect-src 'self'", response["Content-Security-Policy"])
            self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
