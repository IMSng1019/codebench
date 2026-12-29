import base64
from io import BytesIO

from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase, TestCase
from PIL import Image

from core.http import Error
from core.models import PersonalProblem, Statement
from core.problems import identify, parse_statement

from .test_auth import send


class Labels(SimpleTestCase):
    def test_luogu_and_cf(self):
        self.assertEqual(
            identify("p8218"), identify("https://www.luogu.com.cn/problem/P8218?sid=discard#anchor")
        )
        self.assertEqual(
            identify("CF 474B"), identify("https://codeforces.com/problemset/problem/474/B")
        )
        self.assertEqual(identify("CF 474B"), identify("https://codeforces.com/contest/474/problem/B"))
        self.assertEqual(identify("cf123a2")["id"], "123/A2")
        self.assertEqual(identify("123/A1")["url"], "https://codeforces.com/problemset/problem/123/A1")

    def test_school_including_overlapping_numbers(self):
        self.assertEqual(identify("oj7.cn/p/P1"), identify("www.oj7.cn/p/P1?token=should-not-be-kept"))
        self.assertNotEqual(identify("oj7.cn/p/P1")["id"], identify("oj7.cn/d/team/p/P1")["id"])
        self.assertNotEqual(identify("oj7.cn/d/x/p/5")["id"], identify("oj7.cn/d/y/p/5")["id"])

    def test_unsafe_link_never_retained(self):
        for value in [
            "https://oj7.cn.evil.invalid/p/A",
            "http://oj7.cn/p/A",
            "oj7.cn/p/A/submit",
            "https://bad@oj7.cn/p/1",
            "https://codeforces.com:8080/contest/474/problem/B",
            "www.luogu.com.cn/problem/CF474B",
            "https://oj7.cn/d/abc%2fp/p/123",
            "javascript:alert(1)",
        ]:
            with self.subTest(value=value), self.assertRaises(Error):
                identify(value)

    def test_english_examples(self):
        result = parse_statement(
            "# Test\nProblem statement\n$x$\nInput\nn lines\nOutput\ninteger\nExamples\nInput\n  1 2\nOutput\n3\nInput\n0\nOutput\n0"
        )
        self.assertEqual(result["title"], "Test")
        self.assertEqual(result["content"]["samples"][0]["input"], "  1 2\n")
        self.assertEqual(result["content"]["samples"][1]["expected"], "0\n")
        self.assertFalse(result["unpaired"])

    def test_markdown_original_and_missing_answer(self):
        sample = "# 统计\n## 描述\n$a_i$\n## 输入格式\n整数\n### 样例输入 1\n~~~text\n3\n~~~\n### 样例输出 1\n6\n## 输入样例2\n  1  \n"
        parsed = parse_statement(sample)
        self.assertTrue(parsed["unpaired"])
        self.assertEqual(parsed["content"]["samples"][1]["input"], "  1  \n")
        self.assertIsNone(parsed["content"]["samples"][1]["expected"])
        self.assertEqual(parsed["raw"], sample)
        self.assertEqual(parse_statement("不规范的段落")["content"]["statement"], "不规范的段落")


class Imports(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("first"))
        self.admin = Client()
        self.admin.force_login(User.objects.create_user("staff", is_staff=True))

    def test_unlisted_problem_opens_a_private_draft_without_storing_a_statement(self):
        url = "https://www.luogu.com.cn/problem/P1001"
        row = send(self.client, "problems/create", rawId=url + "?discard=yes#here").json()
        self.assertEqual(row["url"], url)
        self.assertEqual(row["revision"], 0)
        first = send(self.client, "workspaces/open", ref=row["id"]).json()
        self.assertEqual(first["problem"]["url"], url)
        self.assertEqual(first["problem"]["statement"], "")
        self.assertEqual(first["snapshot"]["cases"], [])
        self.assertFalse(first["verified"])
        self.assertEqual(first["help"], 0)
        self.assertEqual(self.admin.get("/api/problems").json()["private"], [])
        self.assertEqual(send(self.admin, "workspaces/open", ref="P1001").status_code, 404)
        send(self.client, "problems/create", rawId="p1001")
        second = send(self.client, "workspaces/open", ref="P1001").json()
        self.assertEqual(first["snapshot"]["workspace"], second["snapshot"]["workspace"])
        self.assertEqual(PersonalProblem.objects.count(), 1)
        self.assertFalse(Statement.objects.exists())

    def test_idempotent_identity_history_private_and_cas(self):
        send(self.client, "problems/create", rawId="CF 474B")
        send(self.client, "problems/create", rawId="codeforces.com/contest/474/problem/B")
        self.assertEqual(PersonalProblem.objects.count(), 1)
        raw = "# 车站\n$x$\n样例输入 1\n3\n样例输出 1\n6\n样例输入 2\n0\n样例输出 2\n0"
        result = send(self.client, "problems/preview", raw=raw)
        self.assertEqual(Statement.objects.count(), 0)
        data = {"ref": "474/B", "revision": 0, "original": raw, "content": result.json()["content"]}
        self.assertEqual(send(self.client, "problems/statement", **data).status_code, 200)
        self.assertEqual(send(self.client, "problems/statement", **data).status_code, 409)
        self.assertEqual(self.admin.get("/api/problems/statement", {"ref": "474/B"}).status_code, 404)
        doc = self.client.get("/api/problems/statement", {"ref": "474/B"}).json()
        self.assertEqual(len(doc["content"]["samples"]), 2)
        self.assertEqual(doc["content"]["statement"], "$x$")
        self.assertEqual(doc["original"], raw)

    def test_images_reencode_and_ownership(self):
        image = BytesIO()
        Image.new("RGB", (2, 2)).save(image, "PNG")
        encoded = base64.b64encode(image.getvalue() + b"extra").decode()
        path = send(self.client, "images", image=encoded).json()["url"]
        self.assertNotIn(b"extra", self.client.get(path).content)
        self.assertEqual(self.admin.get(path).status_code, 404)
        self.assertEqual(send(self.client, "images", image="PHN2Zz4=").status_code, 400)
