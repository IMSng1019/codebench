import os
import socket
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tutor.network import _checked, configured, endpoint, normalize, resolve
from tutor.protocol import Failure, failure


class NetworkTests(TestCase):
    def test_block_invalid_paths_and_schemes(self):
        for base in (
            "http://api.example.org/v1",
            "https://localhost",
            "https://foo.localhost/v1",
            "https://127.0.0.1",
            "https://[::1]/v1",
            "https://user@api.example.org",
            "https://api.example.org/v1?key=x",
            "https://api.example.org/v1#track",
            "https://api.example.org/%2e%2e",
            "https://api.example.org/a/../b",
            "https://api.example.org/v1/chat/completions",
            "https://oj7.cn/v1",
            "https://m1.codeforces.com/v1",
            "https://www.luogu.com.cn/",
            "https://api.example.org/v1\\:abc",
            "https://api.example.org:0",
            "https://api.example.org:66000",
            "https://api.example.org\r\n",
        ):
            with self.subTest(base=base), self.assertRaises(Failure):
                normalize(base)

    def test_preserve_path_and_bind_credentials(self):
        model = SimpleNamespace(
            base_url="https://Api.Example.org:444/compat/v1/", protocol="chat", key_ref="FRIEND"
        )
        self.assertEqual(endpoint(model), ("api.example.org", 444, "/compat/v1/chat/completions"))
        model.protocol = "responses"
        self.assertEqual(endpoint(model), ("api.example.org", 444, "/compat/v1/responses"))
        with patch.dict(
            os.environ,
            {
                "CB_AI_FRIEND_BASE_URL": "https://api.example.org:444/compat/v1",
                "CB_AI_FRIEND_KEY": "unit-test-only",
            },
            clear=True,
        ):
            self.assertTrue(configured(model))
            for target in (
                "https://api.example.org:444/v1",
                "https://api.example.org/compat/v1",
                "https://api.example.com:444/compat/v1",
                "https://api.example.org:444/compat/v2",
            ):
                model.base_url = target
                self.assertFalse(configured(model))

    @patch("tutor.network.socket.getaddrinfo")
    def test_reject_mixed_dns(self, lookup):
        safe = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        lookup.return_value = [safe]
        self.assertEqual(resolve("api.example.org", 443)[0][-1], ("93.184.216.34", 443))
        for address in (
            "127.0.0.1",
            "10.0.0.1",
            "169.254.169.254",
            "100.64.1.2",
            "224.2.2.2",
            "192.168.2.4",
            "::1",
            "fd12::2",
            "::ffff:127.0.0.1",
            "64:ff9b::a00:9",
        ):
            family = socket.AF_INET6 if ":" in address else socket.AF_INET
            lookup.return_value = [safe, (family, socket.SOCK_STREAM, 6, "", (address, 443))]
            with self.subTest(address=address), self.assertRaises(Failure):
                resolve("api.example.org", 443)

    def test_do_not_forward_reflected_bearer(self):
        key = "unit-test-token"
        stream = _checked(["今天unit-", "test-", "token"], key)
        self.assertEqual(next(stream), "今天")
        with self.assertRaises(Failure):
            next(stream)
        self.assertEqual(list(_checked(["你好", "世", 9, "界"], key)), ["你好", "世", 9, "界"])

    def test_failures_never_include_raw_body(self):
        for status, expected in [
            (401, "auth"),
            (402, "quota"),
            (429, "limited"),
            (404, "model"),
            (307, "redirect"),
            (504, "timeout"),
            (503, "provider"),
        ]:
            exc = failure(status, {"message": "secret"})
            self.assertEqual(exc.code, expected)
            self.assertNotIn("secret", str(exc))
        self.assertEqual(failure(429, {"code": "insufficient_quota"}).code, "quota")
