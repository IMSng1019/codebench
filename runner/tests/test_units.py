import json
import unittest
from unittest.mock import patch

from runner.address import private_ip
from runner.bundle import bundle
from runner.comparison import difference, frame, groups, locations
from runner.lesson import enumerate_cooling, lessons
from runner.manager import Manager
from runner.protocol import (
    Invalid,
    Unavailable,
    comparison,
    paired_cases,
    safe_path,
    validate_cases,
    validate_job,
    validate_target,
)
from runner.reduction import candidates, parse_ranges
from runner.sandbox import BuildCache, digest, flags, inspect_engine
from runner.service import Scheduler
from runner.tests.test_node import job, lesson


class PlanningTest(unittest.TestCase):
    def test_paths_and_scope(self):
        for path in ["a.cpp", "src/练习.cpp", "x/y/z.hpp", "x 1/ok.py"]:
            self.assertEqual(safe_path(path), path)
        for path in [
            "../a.cpp",
            "/a.cpp",
            "C:/a.cpp",
            "a\\b.cpp",
            "a/./f.cpp",
            "a//b.cpp",
            "-x.cpp",
            "//server/dev.cpp",
            ".hidden/data.cpp",
            "NUL.cpp",
            "cON .cpp",
            "x/LPT2.hpp",
            "aux/init.cpp",
            "a.../b.hpp",
            "a\nb.cpp",
            "",
            "cases/1.in",
            "foo.bin",
            "n" * 200 + ".cpp",
        ]:
            with self.subTest(path=path), self.assertRaises(Invalid):
                safe_path(path)
        body = job("int main(){}")
        clean = validate_job(body)
        self.assertEqual(validate_job(clean), clean)
        body["programs"]["main"]["files"]["answer.hpp"] = "private"
        with self.assertRaises(Invalid):
            validate_job(body)

    def test_input_limits_and_enum(self):
        for changes in [
            {"target": "x"},
            {"url": "https://example.org"},
            {"shell": "echo"},
            {"mode": "other"},
            {"build": "unknown"},
            {"timeMs": 10**18},
            {"budget": False},
            {"cases": [{"input": "\0"}]},
            {"compare": {"mode": "strict", "abs": 1}},
            {"compare": {"mode": "float", "abs": float("nan")}},
            {"mode": "course", "compare": {"mode": "float"}},
            {"mode": "stress", "rounds": 100000},
            {"mode": "replay"},
            {"cases": [{"input": "a"}] * 65},
        ]:
            with self.subTest(fields=list(changes)), self.assertRaises(Invalid):
                validate_job({**job("int main(){}"), **changes})
        with self.assertRaises(Invalid):
            validate_target(
                {
                    "id": "test",
                    "entry": "main.cpp",
                    "sources": ["main.cpp", "missing.hpp"],
                    "language": "cpp17",
                    "role": "main",
                },
                {"main.cpp": ""},
            )
        for experiment in lessons():
            validate_job(lesson(experiment))

    def test_pairing_empty_expected_and_sort(self):
        pairs = paired_cases(
            {"1.in": "1", "2.in": "2", "10.in": "10", "2.out": "wrong", "2.ans": "", "10.out": "yes"}
        )
        self.assertEqual([c["name"] for c in pairs], ["1", "2", "10"])
        self.assertEqual([c["expected"] for c in pairs], [None, "", "yes"])
        with self.assertRaises(Invalid):
            paired_cases({"../1.in": ""})

    def test_scored_group(self):
        cases = validate_cases(
            [
                {"input": "", "expected": "1", "group": "小", "points": 30},
                {"input": "", "expected": "2", "group": "大", "points": 70},
                {"input": "", "expected": "3", "group": "大", "points": 70},
            ]
        )
        result = groups(cases, [{"verdict": flag} for flag in ("PASS", "PASS", "WA")])
        self.assertEqual([g["score"] for g in result], [30, 0])
        cases[2]["points"] = 20
        with self.assertRaises(Invalid):
            validate_cases(cases)

    def test_output_rules(self):
        strict = {"mode": "strict"}
        self.assertIsNone(difference("a\r\nb", "a\nb", strict))
        self.assertEqual(difference("a\r\nb", "a\nb ", strict)["actual"]["column"], 2)
        self.assertEqual(difference("", "\n", strict)["expected"]["character"], "EOF")
        self.assertIsNone(difference("hi \t\n", "hi\n", {"mode": "lines"}))
        self.assertIsNotNone(difference("hi", "hi\n", {"mode": "lines"}))
        self.assertIsNone(difference("1\n2", "1  2  ", {"mode": "tokens"}))
        error = difference("a\nabc", "a\nabd", {"mode": "tokens"})
        self.assertEqual(
            (error["token"], error["actual"]["line"], error["actual"]["column"]), (2, 2, 3)
        )
        floating = comparison({"mode": "float", "abs": 1e-6, "rel": 0.01})
        self.assertIsNone(difference("-1000 0", "-1010 1e-6", floating))
        self.assertIsNotNone(difference("1", "1.011", floating))
        for invalid in ["NaN", "Infinity", "-inf", "1_000", "1e99999999", "0x5", ""]:
            self.assertIsNotNone(difference("0", invalid, floating))
        self.assertEqual(frame("甲", "", "乙"), "3 0 3\n甲乙")

    def test_diagnostics_never_jump_to_undeclared_paths(self):
        errors = locations(
            './main.cpp:3:8: error: syntax\n/about.cpp:4:1\n  File "/work/test.py", line 36',
            ["main.cpp", "test.py"],
        )
        self.assertEqual([(c["file"], c["line"]) for c in errors], [("main.cpp", 3), ("test.py", 36)])

    def test_bundle_refuses_ambiguous_mixes(self):
        def packed(files):
            return bundle(
                {
                    "id": "main",
                    "role": "main",
                    "entry": "main.cpp",
                    "sources": list(files),
                    "language": "cpp17",
                },
                files,
            )

        example = packed(
            {
                "main.cpp": '#include <iostream>\n#include "lib/a.hpp"\n#include "lib/b.hpp"\nint main(){return A;}\n',
                "lib/a.hpp": '#include "b.hpp"\n#define A B',
                "lib/b.hpp": "#pragma once\n#define B 0",
                "unused.hpp": "private",
            }
        )
        self.assertEqual(example["code"].count("#define B"), 1)
        self.assertNotIn("private", example["code"])
        self.assertIn("#include <iostream>", example["code"])
        for files in [
            {"main.cpp": '#include "a.hpp"'},
            {"main.cpp": '#ifdef DEBUG\n#include "a.hpp"\n#endif', "a.hpp": ""},
            {"main.cpp": '#include "a.hpp"', "a.hpp": '#include "a.hpp"'},
            {"main.cpp": '#include "a.hpp"', "brute.cpp": "int main(){}", "a.hpp": ""},
            {"main.cpp": '#include "tests/a.hpp"', "tests/a.hpp": ""},
            {"main.cpp": "#include HEADER"},
            {"main.cpp": "/* unfinished"},
            {
                "main.cpp": '#include "lib/b.hpp"',
                "lib/b.hpp": '#include "c.hpp"',
                "c.hpp": "",
                "lib/c.hpp": "",
            },
        ]:
            with self.subTest(files=list(files)), self.assertRaises(Invalid):
                packed(files)

    def test_valid_reductions(self):
        var = "4 2\n4 3 2 1\n2 3\n1 1\n"
        edits = list(candidates(var, "ranges"))
        self.assertIn("4 1\n4 3 2 1\n2 3\n", edits)
        self.assertTrue(all(parse_ranges(x) for x in edits))
        self.assertIn("1\n5\n", list(candidates("2\n3\n5\n", "groups")))
        self.assertIn("1\n1\n", list(candidates("2\n1 3\n", "array")))
        self.assertEqual(enumerate_cooling(), (19956, 4647, 0))

    def test_owner_cache_environment_and_dependencies(self):
        target = job("int main(){}")["programs"]["main"]
        key = digest(target, "release", "v1")
        self.assertNotEqual(key, digest(target, "release", "v2"))
        self.assertNotEqual(key, digest(target, "debug", "v1"))
        target["files"]["main.cpp"] += "\n"
        self.assertNotEqual(key, digest(target, "release", "v1"))
        cache = BuildCache(capacity=2)
        cache.put("alice", key, b"12")
        self.assertIsNone(cache.get("bob", key))
        cache.put("alice", "next", b"3")
        self.assertIsNone(cache.get("alice", key))

    def test_isolation_is_mandatory(self):
        args = flags("cb-task-" + "a" * 32, "sha256:" + "0" * 64, False, 1000)
        for arg in [
            "--read-only",
            "--network=none",
            "--user=65534:65534",
            "--cap-drop=ALL",
            "--pull=never",
            "--security-opt=no-new-privileges",
            "--memory=256m",
            "--pids-limit=32",
            "--log-driver=none",
        ]:
            self.assertIn(arg, args)
        for arg in args:
            self.assertNotIn("docker.sock", arg)
            self.assertFalse(arg.startswith(("--mount", "--volume", "--privileged", "-v")))
        with self.assertRaises(Unavailable):
            flags("other", "x", False, 100)
        with patch(
            "runner.sandbox.docker",
            return_value=json.dumps({"OSType": "linux", "Architecture": "x86_64"}),
        ):
            with self.assertRaises(Unavailable):
                inspect_engine()

    def test_offline_base_alias_is_verified_before_and_after_binding(self):
        from runner.manager import GCC, _base, _local_tag

        parent = {"Id": "sha256:" + "1" * 64, "RepoDigests": [GCC]}
        with (
            patch("runner.manager._inspect", side_effect=[parent, None, parent]),
            patch("runner.manager.docker") as command,
        ):
            self.assertEqual(_base(GCC), parent)
            command.assert_called_once_with(["image", "tag", parent["Id"], _local_tag(GCC)])
        for replies in (
            [{**parent, "RepoDigests": ["untrusted@sha256:" + "1" * 64]}],
            [parent, {"Id": "sha256:" + "2" * 64}],
        ):
            with (
                patch("runner.manager._inspect", side_effect=replies),
                patch("runner.manager.docker") as command,
            ):
                with self.assertRaises(Unavailable):
                    _base(GCC)
                command.assert_not_called()
        with self.assertRaises(Invalid):
            _base("https://example.com")

    def test_failed_install_preserves_active_version(self):
        original = {
            "active": {"cpp17": {"enabled": True, "version": "old"}},
            "previous": {},
            "pending": [],
        }
        expected = json.dumps(original)
        manager = Manager()
        with (
            patch("runner.manager.read_registry", return_value=original),
            patch("runner.manager.inspect_engine"),
            patch("runner.manager._base", side_effect=Unavailable("下载断开")),
            patch("runner.manager._save") as save,
        ):
            with self.assertRaises(Unavailable):
                manager.submit("install", "cpp17")
            save.assert_not_called()
        self.assertEqual(json.dumps(original), expected)
        self.assertIn("error", manager.progress)
        with self.assertRaises(Invalid):
            manager.submit("install", "injected-image")

    def test_api_transport_not_a_proxy(self):
        for value in [
            "localhost",
            "https://127.0.0.1/",
            "169.254.169.254",
            "0.0.0.0",
            "8.8.8.8",
            "::1",
        ]:
            with self.assertRaises(ValueError):
                private_ip(value)
        self.assertEqual(private_ip("10.17.2.1"), "10.17.2.1")
        with self.assertRaises(Invalid):
            Scheduler().handle("/start", {"id": "unsafe", "command": ["a"]})

    def test_cooperative_observations_are_untrusted(self):
        from runner.observation import event

        files = {"main.cpp": "int main(){}"}
        for value in [
            {"stack": [{"line": 1, "file": "../host.cpp"}]},
            {"stack": [{"line": 999, "file": "main.cpp"}]},
            {"stack": [{"line": 1, "file": "main.cpp"}], "command": "arbitrary"},
            {"stack": [{"line": 1, "file": "main.cpp"}], "values": {"x": "a" * 1000}},
        ]:
            self.assertIsNone(event(json.dumps(value).encode(), files))
        ok = event(json.dumps({"stack": [{"line": 1, "file": "main.cpp"}]}).encode(), files)
        self.assertEqual(ok["stack"][0]["message"], files["main.cpp"])
        with self.assertRaises(Invalid):
            validate_job(
                job(
                    "int main(){}",
                    mode="debugger",
                    build="debug",
                    breakpoints=[
                        {"file": "helper.cpp", "line": 1},
                    ],
                )
            )

    def test_cache_lifetime_and_owner_separation(self):
        cache = BuildCache(capacity=3, ttl=8)
        with patch("runner.sandbox.time.monotonic", return_value=1):
            cache.put("a", "same", b"a")
            cache.put("b", "same", b"b")
        with patch("runner.sandbox.time.monotonic", return_value=7):
            self.assertEqual(cache.get("b", "same"), b"b")
        with patch("runner.sandbox.time.monotonic", return_value=10):
            cache.expire()
            self.assertEqual(cache.bytes, 1)
            self.assertIsNone(cache.get("a", "same"))
        with patch("runner.sandbox.time.monotonic", return_value=19):
            self.assertIsNone(cache.get("b", "same"))
            self.assertEqual(cache.bytes, 0)

    def test_control_channel_lease_expiry(self):
        import uuid

        from runner.service import Job

        scheduler = Scheduler()
        key = str(uuid.uuid4())
        job_record = Job(owner="a" * 64, lease=1)
        scheduler.jobs[key] = job_record
        with self.assertRaises(Invalid):
            scheduler.handle("/poll", {"id": key, "owner": "b" * 64})
        with patch("runner.service.time.monotonic", return_value=35):
            scheduler.collect()
            self.assertTrue(job_record.cancel.is_set())
        job_record.result = {"verdict": "CANCELLED"}
        with patch("runner.service.time.monotonic", return_value=95):
            scheduler.collect()
            self.assertFalse(scheduler.jobs)

    def test_registry_never_removes_foreign_or_legacy_artifacts(self):
        from runner.manager import IMAGE_LABEL, OWNER_LABEL, _collect, _retire

        owned = {"owner": "1" * 24, "fingerprint": "a" * 64, "image": "sha256:" + "a" * 64}
        unowned = {"owner": "2" * 24, "fingerprint": "a" * 64, "image": "sha256:" + "b" * 64}
        legacy = {"image": "sha256:" + "c" * 64}
        source = {"active": {}, "previous": {}, "pending": []}
        with patch("runner.manager.registry_identity", return_value=owned["owner"]):
            for entry in (unowned, legacy, owned):
                _retire(source, entry)
            self.assertEqual(len(source["pending"]), 1)
            source["pending"].extend([{**unowned, "after": 0}, {**legacy, "after": 0}])
            source["pending"][0]["after"] = 0
            labels = {OWNER_LABEL: owned["owner"], IMAGE_LABEL: owned["fingerprint"]}
            info = {"Id": owned["image"], "Config": {"Labels": labels}}
            with (
                patch("runner.manager._inspect", return_value=info),
                patch("runner.manager.docker") as remove,
            ):
                _collect(source)
            remove.assert_called_once_with(
                [
                    "image",
                    "rm",
                    "--no-prune",
                    "codebench-runtime:" + owned["owner"] + "-" + owned["fingerprint"],
                ],
                allow_failure=True,
            )
            self.assertFalse(source["pending"])
            _retire(source, owned)
            source["active"]["cpp17"] = owned
            source["pending"][0]["after"] = 0
            with patch("runner.manager.docker") as remove:
                _collect(source)
                remove.assert_not_called()
