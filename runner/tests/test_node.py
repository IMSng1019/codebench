"""Real Linux sandbox checks. Explicit opt-in only, never substitute a local process."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from runner.execution import Execution
from runner.lesson import WRONG, lessons
from runner.manager import Manager, _save, read_registry
from runner.protocol import Cancelled, program
from runner.sandbox import LABEL, BuildCache, Lifetime, Sandbox, docker, flags, inspect_engine


def cpp(code, role="main", extra=None, language="cpp17"):
    name = role + (".py" if language == "python3" else ".cpp")
    files = {name: code, **(extra or {})}
    return program(
        {"id": role, "role": role, "entry": name, "language": language, "sources": list(files)}, files
    )


def job(code, data="", answer=None, **options):
    return {
        "mode": "cases",
        "programs": {"main": cpp(code)},
        "cases": [{"input": data, "expected": answer}],
        **options,
    }


def lesson(which):
    current = lessons()[which]
    options = {**current["options"]}
    options.pop("format", None)
    return {
        **options,
        "cases": [] if options["mode"] == "stress" else current["cases"],
        "programs": {t["role"]: program(t, current["files"]) for t in current["targets"]},
    }


@unittest.skipUnless(
    os.environ.get("CB_SANDBOX_TESTS") == "1", "requires dedicated, hardened Linux Docker VM"
)
class SandboxIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        inspect_engine()
        cls.registry = read_registry()["active"]
        cls.cache = BuildCache()

    def execute(self, body, cancel=None, progress=None):
        executor = Sandbox("integration", self.registry, Lifetime(150, cancel), self.cache)
        result = Execution(executor, body, progress).execute()
        return result

    def test_20_full_scale_range_queries(self):
        from runner.tests.scale import SOLUTION, sample

        case = sample()
        self.assertEqual(len(case["input"]), 5_200_014)
        self.assertEqual(len(case["expected"]), 3_400_000)
        report = self.execute(
            job(SOLUTION, case["input"], case["expected"], mode="performance", timeMs=5000)
        )
        self.assertEqual(report["verdict"], "PASS", report["message"])
        result = report["cases"][0]
        self.assertFalse(result["truncated"])
        self.assertEqual(len(result["stdout"]), len(case["expected"]))
        self.assertEqual(result["stdout"].count("\n"), 200000)
        if os.environ.get("CB_BENCHMARK_SUMMARY") == "1":
            print(
                f"200000 queries: {result['timeMs']} ms, {result['memoryKiB']} KiB, "
                f"{len(result['stdout'])} bytes, {report['elapsedMs']} ms end-to-end"
            )

    def test_21_large_generator_and_helper_roles(self):
        from runner.tests.scale import GENERATE, ORACLE, SOLUTION, VALIDATE

        body = {
            "mode": "stress",
            "rounds": 1,
            "seed": 9,
            "timeMs": 5000,
            "programs": {
                "main": cpp(SOLUTION),
                "generator": cpp(GENERATE, "generator"),
                "brute": cpp(ORACLE, "brute"),
                "validator": cpp(VALIDATE, "validator"),
            },
        }
        report = self.execute(body)
        self.assertEqual((report["done"], report["verdict"]), (1, "MATCH"), report["message"])
        manual = self.execute(
            {
                "mode": "cases",
                "programs": {"main": body["programs"]["generator"]},
                "cases": [{"name": "seed 9", "input": "9\n"}],
            }
        )
        self.assertEqual(manual["verdict"], "NO_EXPECTED")
        generated = manual["cases"][0]
        self.assertFalse(generated["truncated"])
        self.assertEqual(len(generated["stdout"]), 5_200_014)

    def test_22_replay_uses_same_checker_and_float_tolerance(self):
        body = lesson("checker")
        body["mode"] = "replay"
        body["programs"]["other"] = cpp('#include<cstdio>\nint main(){puts("4");}')
        result = self.execute(body)
        self.assertEqual(result["verdict"], "PASS", result["message"])
        item = result["cases"][0]
        self.assertEqual(item["other"]["verdict"], "WA")
        self.assertNotEqual(item["stdout"].strip(), body["cases"][0]["expected"].strip())
        floating = job(
            '#include<cstdio>\nint main(){puts("1.000001");}',
            answer="1",
            mode="replay",
            compare={"mode": "float", "abs": 1e-5, "rel": 0},
        )
        floating["programs"]["other"] = cpp('#include<cstdio>\nint main(){puts("1.1");}')
        result = self.execute(floating)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["cases"][0]["other"]["verdict"], "WA")

    @unittest.skipUnless(os.environ.get("CB_STAGING_ROLLBACK") == "1", "temporary copy of staging only")
    def test_14_rollback_only_in_disposable_registry(self):
        root = Path(os.environ["CODEBENCH_NODE_DIR"]).resolve()
        self.assertEqual(root.name, "runner-stage")
        stage = read_registry()
        current = stage["active"]["cpp17"]["image"]
        old = stage["previous"]["cpp17"]["image"]
        self.assertNotEqual(current, old)
        # No entry in the source/staging registry is modified.
        with tempfile.TemporaryDirectory(dir=root, prefix="isolated-") as folder:
            with patch.dict(os.environ, {"CODEBENCH_NODE_DIR": folder}):
                _save(
                    {
                        "active": {"cpp17": stage["active"]["cpp17"]},
                        "previous": {"cpp17": stage["previous"]["cpp17"]},
                        "pending": [],
                    }
                )
                before = Manager().submit("rollback", "cpp17")
                self.assertEqual(before["active"]["cpp17"]["image"], old)
                self.assertIn("release", before["active"]["cpp17"]["supports"])
        self.assertEqual(read_registry(), stage)

    @unittest.skipUnless(
        os.environ.get("CB_STAGING_ROLLBACK") == "1", "temporary copies of staging only"
    )
    def test_23_two_disposable_registries_do_not_share_ownership(self):
        from runner.manager import _inspect, verify_image

        root = Path(os.environ["CODEBENCH_NODE_DIR"]).resolve()
        self.assertEqual(root.name, "runner-stage")
        before = read_registry()

        def enter(folder):
            return patch.dict(os.environ, {"CODEBENCH_NODE_DIR": folder})

        def retire(language):
            manager = Manager()
            manager.submit("uninstall", language)
            pending = read_registry()
            self.assertEqual(len(pending["pending"]), 1)
            # Simulate expiry only in this test's private registry.
            pending["pending"][0]["after"] = 0
            _save(pending)
            manager.collect()
            self.assertFalse(read_registry()["pending"])

        with (
            tempfile.TemporaryDirectory(dir=root, prefix="node-first-") as first,
            tempfile.TemporaryDirectory(dir=root, prefix="node-second-") as second,
        ):
            with enter(first):
                a = Manager().submit("install", "python3")["active"]["python3"]
            with enter(second):
                b = Manager().submit("install", "python3")["active"]["python3"]
            self.assertEqual(a["fingerprint"], b["fingerprint"])
            self.assertNotEqual(a["owner"], b["owner"])
            self.assertNotEqual(a["image"], b["image"])
            with enter(first):
                retire("python3")
                self.assertIsNone(_inspect(a["image"]))
            with enter(second):
                verify_image(b)
                run = Sandbox("sandbox-test", read_registry()["active"], Lifetime(30))
                record, executable = run.compile(cpp("print(42)", language="python3"))
                self.assertIsNotNone(executable, record)
                self.assertEqual(run.run(executable, "", 1000)["stdout"], "42\n")
                retire("python3")
        self.assertEqual(read_registry(), before)

    def test_11_cooperative_debugger(self):
        source = """#include <iostream>
int sum(int n) {
    int total = 0;
    for(int i=1;i<=n;++i) {
        total += i;
        std::cerr << "total=" << total << '\\n';
        CB_BREAK();
    }
    return total;
}
int main() {
    int n;
    std::cin >> n;
    std::cout << sum(n) << '\\n';
}"""
        executor = Sandbox("debug", self.registry, Lifetime(40), self.cache)
        body = job(
            source, "4\n", mode="debugger", build="debug", breakpoints=[{"file": "main.cpp", "line": 7}]
        )
        hits = []

        def pause(frame, finished):
            self.assertFalse(finished())
            hits.append(frame)
            return {1: "step", 2: "continue"}.get(frame["ticket"], "finish")

        report = Execution(executor, body, pause=pause).execute()
        self.assertEqual(report["verdict"], "OBSERVED", report)
        self.assertEqual(len(hits), 3, report)
        self.assertIn("total=1", hits[0]["log"])
        self.assertEqual(hits[0]["stack"][0]["line"], 7)
        self.assertTrue(any(f["function"] == "main" for f in hits[0]["stack"]), hits)
        self.assertEqual(report["cases"][0]["stdout"], "10\n")

    def test_12_python_breakpoint(self):
        if not self.registry.get("python3", {}).get("enabled"):
            self.skipTest("install Python first")
        source = "def square(x):\n    result=x*x\n    return result\nprint(square(int(input())))\n"
        executor = Sandbox("debug", self.registry, Lifetime(40), self.cache)
        body = job(
            "", "6\n", mode="debugger", build="debug", breakpoints=[{"file": "main.py", "line": 2}]
        )
        body["programs"]["main"] = cpp(source, language="python3")
        hits = []

        def pause(frame, finished):
            hits.append(frame)
            return "step"

        report = Execution(executor, body, pause=pause).execute()
        self.assertEqual(report["verdict"], "OBSERVED", report)
        self.assertEqual(hits[0]["stack"][0]["line"], 2)
        self.assertEqual(hits[1]["values"]["result"], "36")
        self.assertEqual(report["cases"][0]["stdout"], "36\n")

    def test_13_flush_diagnostic(self):
        body = lesson("interactive")
        text = body["programs"]["main"]["files"]["main.cpp"]
        body["programs"]["main"]["files"]["main.cpp"] = text.replace(
            "int l = 1", "cin.tie(nullptr); int l = 1"
        ).replace("endl", r"'\n'")
        body["timeMs"] = 500
        report = self.execute(body)
        self.assertEqual(report["verdict"], "UNFLUSHED", report)
        self.assertEqual(report["cases"][0]["diagnostic"]["verdict"], "PASS")
        self.assertEqual(report["passed"], 0)

    def test_01_limits_and_failure_codes(self):
        tests = [
            ("CE", "int main(){not_a_valid_name();}"),
            ("RE", "int main(){return 42;}"),
            ("TLE", 'int main(){for(;;){asm volatile("");}}'),
            ("OLE", '#include <cstdio>\nint main(){for(;;)puts("abcdefghijklmnopqrstuvwxyz");}'),
            (
                "MLE",
                "#include <cstring>\nint main(){volatile char *a=new char[512u<<20];for(int i=0;i<512<<20;i+=4096)a[i]=1;}",
            ),
        ]
        for expected, source in tests:
            with self.subTest(verdict=expected):
                report = self.execute(job(source, answer="", timeMs=5000 if expected == "MLE" else 500))
                self.assertEqual(report["verdict"], expected, str(report)[:1200])

    def test_02_uses_fresh_offline_containers(self):
        body = job(
            r"""
#include <iostream>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <fcntl.h>
#include <fstream>
int main(){
    struct statvfs st{};
    if(geteuid()==0 || statvfs("/", &st) || !(st.f_flag & ST_RDONLY))return 1;
    if(socket(AF_INET, SOCK_STREAM, 0)>=0 || socket(AF_UNIX, SOCK_STREAM,0)>=0)return 2;
    if(access("/var/run/docker.sock",F_OK)==0 || access("./main.cpp",F_OK)==0)return 3;
    if(access("./answer",F_OK)==0 || access("./seen",F_OK)==0)return 4;
    std::ofstream("./seen") << 1;
    std::cerr<<"separate";
    std::cout<<"offline";
}
""",
            answer="offline",
        )
        body["cases"] *= 2
        body["cases"].append({"input": ""})
        report = self.execute(body)
        self.assertEqual(report["verdict"], "NO_EXPECTED", report)
        self.assertEqual(report["passed"], 2)
        self.assertEqual(report["cases"][0]["stderr"], "separate")
        self.assertGreater(report["cases"][0]["memoryKiB"], 0)

    def test_03_exhaustive_cooling(self):
        body = lesson("single")
        report = self.execute(body)
        self.assertEqual(report["cases"][0]["stdout"].strip(), "19956 4647", report)
        src = body["programs"]["main"]["files"]["main.cpp"]
        body["programs"]["main"]["files"]["main.cpp"] = src.replace("s[l - 1]", "s[l]")
        report = self.execute(body)
        self.assertEqual(report["verdict"], "PASS", report)
        self.assertEqual(report["cases"][0]["stdout"].strip(), "19956 0")

    def test_04_first_difference_shrink_and_replay(self):
        body = lesson("multi")
        result = self.execute(body)
        self.assertEqual(result["verdict"], "WA", result)
        self.assertEqual(result["done"], 1)
        ce = result["counterexample"]
        self.assertEqual(ce["seed"], 1)
        shrunk = self.execute(
            {
                "mode": "shrink",
                "cases": [{"input": ce["input"]}],
                "failure": ce["verdict"],
                "format": "ranges",
                "programs": {k: v for k, v in body["programs"].items() if k != "generator"},
            }
        )
        self.assertEqual(shrunk["verdict"], "WA", shrunk)
        reduced = shrunk["counterexample"]
        self.assertLess(len(reduced["input"]), len(ce["input"]))
        fixed = cpp(WRONG.replace("s[l - 1]", "s[l]"))
        rerun = self.execute(
            {
                "mode": "replay",
                "programs": {"other": body["programs"]["main"], "main": fixed},
                "cases": [
                    {"input": e["input"], "expected": e["slow"]["stdout"]} for e in (ce, reduced)
                ],
            }
        )
        self.assertEqual(rerun["verdict"], "PASS", rerun)
        self.assertTrue(all(r["other"]["verdict"] == "WA" for r in rerun["cases"]))
        body["programs"]["main"] = fixed
        body.update(seed=2, rounds=2)
        result = self.execute(body)
        self.assertEqual(result["verdict"], "MATCH", result)

    def test_05_checker_and_interactive(self):
        for which in ("checker", "interactive", "function"):
            with self.subTest(lab=which):
                item = self.execute(lesson(which))
                self.assertEqual(item["verdict"], "PASS", item)
        body = lesson("interactive")
        body["queries"] = 1
        self.assertEqual(self.execute(body)["verdict"], "QUERY_LIMIT")
        body["programs"]["main"] = cpp(
            '#include <iostream>\nint main(){std::cin.tie(nullptr);std::cout<<"? 1";int x;std::cin>>x;}'
        )
        body["timeMs"] = 300
        self.assertEqual(self.execute(body)["verdict"], "BLOCKED")

    def test_06_dependency_cache_and_tool_failure(self):
        source = '#include "n.hpp"\n#include<iostream>\nint main(){std::cout<<N;}'
        body = job(source, answer="42")
        body["programs"]["main"] = cpp(source, extra={"n.hpp": "#define N 42"})
        self.assertEqual(self.execute(body)["verdict"], "PASS")
        self.assertTrue(self.execute(body)["compiled"][0]["cacheHit"])
        body["programs"]["main"]["files"]["n.hpp"] = "#define N 41"
        result = self.execute(body)
        self.assertFalse(result["compiled"][0]["cacheHit"])
        self.assertEqual(result["verdict"], "WA")
        body = lesson("multi")
        body["timeMs"] = 200
        body["programs"]["brute"] = cpp('int main(){for(;;){asm volatile("");}}', "brute")
        failure = self.execute(body)
        self.assertEqual(
            (failure["verdict"], failure["role"], failure["tool"]["verdict"]),
            ("TOOL_ERROR", "brute", "TLE"),
            failure,
        )
        body = lesson("checker")
        body["programs"]["checker"] = cpp("int main(){return 2;}", "checker")
        failure = self.execute(body)
        self.assertEqual((failure["verdict"], failure["role"]), ("TOOL_ERROR", "checker"))

    def test_07_diagnostics(self):
        body = job("#include<iostream>\nint main(){\nstd::cout << 17;\n}\n", answer="17", build="debug")
        result = self.execute(body)
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertTrue(result["cases"][0].get("trace"), result)
        body = job("int main(){volatile int x=2147483647;return x+1;}", build="ubsan")
        result = self.execute(body)
        self.assertIn("runtime error", result["cases"][0]["stderr"], result)
        body = job("int main(){volatile int x=3;int a[2];return a[x];}", build="asan")
        result = self.execute(body)
        self.assertIn("AddressSanitizer", result["cases"][0]["stderr"], result)

    def test_08_properties_and_multitest(self):
        source = '#include<iostream>\nint main(){int t,x;std::cin>>t;while(t--){std::cin>>x;std::cout<<x<<" ";}}'
        body = job(source)
        body.update(mode="property", property="aba", cases=[{"input": "4"}, {"input": "5"}])
        self.assertEqual(self.execute(body)["verdict"], "PROPERTY_PASS")
        body = job(WRONG.replace("s[l - 1]", "s[l]"), "3 2\n3 2 1\n1 2\n2 3\n")
        body.update(mode="property", property="interval")
        self.assertEqual(self.execute(body)["verdict"], "PROPERTY_PASS")
        body = job('#include<iostream>\nint main(){std::cout<<"1 1 2";}', "3\n2 2 1\n")
        body.update(mode="property", property="sorted")
        self.assertEqual(self.execute(body)["verdict"], "PROPERTY_FAIL")

    def test_09_cancel_and_cleanup(self):
        event = threading.Event()

        def cancel_running(state, done, total):
            if state == "running" and not done:
                threading.Timer(0.7, event.set).start()

        launched = set()

        def capture_flags(name, *args, **kwargs):
            launched.add(name.encode("ascii"))
            return flags(name, *args, **kwargs)

        body = job("#include<unistd.h>\nint main(){if(!fork())sleep(30);sleep(30);}", timeMs=5000)
        with patch("runner.sandbox.flags", side_effect=capture_flags), self.assertRaises(Cancelled):
            self.execute(body, event, cancel_running)
        time.sleep(0.3)
        self.assertTrue(launched)
        self.assertFalse(self.tasks() & launched)

    def tasks(self):
        return set(
            docker(
                ["container", "ls", "--all", "--filter", f"label={LABEL}", "--format", "{{.Names}}"]
            ).splitlines()
        )

    def test_10_optional_languages(self):
        if not all(self.registry.get(k, {}).get("enabled") for k in ("python3", "cpp20")):
            self.skipTest("install cpp20 and python3 first")
        body = lesson("multi")
        body["programs"]["generator"] = cpp(
            'print("2 1\\n0 -1\\n2 2")', "generator", language="python3"
        )
        body["programs"]["main"] = cpp(WRONG, language="cpp20")
        result = self.execute(body)
        self.assertEqual(result["verdict"], "WA", result)
        self.assertEqual(result["counterexample"]["input"], "2 1\n0 -1\n2 2\n")

    def test_15_bounded_tainted_output_and_whitespace(self):
        report = self.execute(
            job(
                "#include<cstdio>\nint main(){putchar(255);}",
                answer="",
            )
        )
        self.assertEqual(report["verdict"], "RE")
        giant = self.execute(
            job(
                "#include<cstdio>\nint main(){for(int i=0;i<400000;i++)putchar(97);}",
                answer="a" * 262144,
            )
        )
        self.assertEqual(giant["verdict"], "OLE")
        self.assertTrue(giant["cases"][0]["truncated"])
        self.assertEqual(giant["passed"], 0)
        source = '#include<cstdio>\nint main(){puts("answer  ");}'
        report = self.execute(job(source, answer="answer\n", compare={"mode": "strict"}))
        self.assertEqual(report["verdict"], "WA")
        self.assertEqual(report["cases"][0]["diff"]["actual"]["column"], 7)
        self.assertEqual(
            self.execute(job(source, answer="answer\n", compare={"mode": "lines"}))["verdict"], "PASS"
        )

    def test_16_expired_total_budget_does_not_pass(self):
        body = job("#include<unistd.h>\nint main(){sleep(5);}", answer="", timeMs=5000)
        warm = Sandbox("budget", self.registry, Lifetime(40), self.cache)
        report, binary = warm.compile(body["programs"]["main"])
        self.assertIsNotNone(binary, report)
        started = time.monotonic()
        executor = Sandbox("budget", self.registry, Lifetime(0.8), self.cache)
        result = Execution(executor, body).execute()
        self.assertEqual((result["verdict"], result["done"], result["passed"]), ("BUDGET", 0, 0))
        self.assertLess(time.monotonic() - started, 5)

    def test_17_invalid_tool_results_never_pass(self):
        body = lesson("multi")
        body["programs"]["validator"] = cpp("int main(){return 1;}", "validator")
        result = self.execute(body)
        self.assertEqual(
            (result["verdict"], result["role"], result["done"]), ("TOOL_ERROR", "validator", 0)
        )
        body = lesson("checker")
        body["programs"]["checker"] = cpp('#include<cstdio>\nint main(){puts("UNKNOWN");}', "checker")
        result = self.execute(body)
        self.assertEqual((result["verdict"], result["role"]), ("TOOL_ERROR", "checker"))
        body["cases"][0].pop("expected")
        result = self.execute(body)
        self.assertEqual((result["verdict"], result["passed"]), ("NO_EXPECTED", 0))

    def test_18_malformed_protocol_and_interactor(self):
        body = lesson("interactive")
        body["programs"]["main"] = cpp('#include<cstdio>\nint main(){puts("invalid");}')
        self.assertEqual(self.execute(body)["verdict"], "PROTOCOL")
        body = lesson("interactive")
        body["programs"]["interactor"] = cpp("int main(){return 2;}", "interactor")
        result = self.execute(body)
        self.assertEqual((result["verdict"], result["cases"][0]["role"]), ("TOOL_ERROR", "interactor"))

    def test_19_multi_state_bug_and_subtasks(self):
        source = '#include<iostream>\nint main(){int t,x,s=0;std::cin>>t;while(t--){std::cin>>x;s+=x;std::cout<<s<<" ";}}'
        body = job(source, mode="property", property="aba")
        body["cases"] = [{"input": "1\n"}, {"input": "2\n"}]
        self.assertEqual(self.execute(body)["verdict"], "PROPERTY_FAIL")
        body = job(source)
        body["cases"] = [
            {"name": "single", "input": "1\n2\n", "expected": "2", "group": "first", "points": 30},
            {"name": "batch", "input": "2\n1 2\n", "expected": "1 2", "group": "second", "points": 70},
        ]
        result = self.execute(body)
        self.assertEqual([g["score"] for g in result["groups"]], [30, 0])


if __name__ == "__main__":
    unittest.main()
