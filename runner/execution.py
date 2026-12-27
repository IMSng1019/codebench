"""Role-aware orchestration. Only Sandbox may execute a compiler or a program."""

import hashlib
import itertools
import time

from .comparison import difference, frame, groups
from .interactive import adapter, converse
from .observation import observe
from .protocol import (
    MAX_INPUT,
    MAX_OUTPUT,
    NORMAL_OUTPUT,
    BudgetExceeded,
    build_for_slot,
    require,
    validate_job,
)
from .reduction import Ranges, candidates, integer_list, parse_ranges


class ToolFailure(Exception):
    def __init__(self, role, message, capture):
        self.role, self.message, self.capture = role, message, capture


def _limited(item, limit=8192):
    """Retain full counterexamples separately; cap repetitive success reports."""
    result = {**item}
    for key in ("stdout", "stderr"):
        if key in result and len(result[key]) > limit:
            result[key] = result[key][:limit]
            result["truncated"] = True
    if "locations" in result:
        result["locations"] = result["locations"][:16]
    return result


def case_result(actual, expected, comparison):
    if actual["verdict"] != "OK":
        return actual
    if expected is None:
        return {**actual, "verdict": "NO_EXPECTED"}
    diff = difference(expected, actual["stdout"], comparison)
    if diff:
        return {**actual, "verdict": "WA", "diff": diff}
    return {**actual, "verdict": "PASS"}


def _assert_valid(valid, message):
    if not valid:
        raise ToolFailure("input", message, {})


class Execution:
    def __init__(self, sandbox, body, progress=None, pause=None):
        self.sandbox = sandbox
        self.job = validate_job(body)
        self.mode = self.job["mode"]
        self.cases = self.job["cases"]
        self.rule = self.job["compare"]
        self.publish = progress or (lambda state, done, total: None)
        self.pause = pause
        self.programs = {}
        self.done = 0
        self.total = self.job.get("rounds", len(self.cases))
        self.reports = []
        self.results = []
        self.start = time.monotonic()
        self.evidence = None
        self.seed = None
        self.extra = {}

    def result(self, verdict, message="", **extra):
        return {
            "verdict": verdict,
            "message": message,
            "compiled": self.reports,
            "cases": self.results,
            "total": self.total,
            "done": self.done,
            "passed": sum(row["verdict"] == "PASS" for row in self.results),
            "elapsedMs": round((time.monotonic() - self.start) * 1000),
            "groups": groups(self.cases, self.results),
            **self.extra,
            **extra,
        }

    def check(self):
        self.sandbox.lifetime.check()

    def tick(self):
        self.check()
        self.done += 1
        self.publish("running", self.done, self.total)

    def execute(self):
        try:
            self.publish("compiling", 0, self.total)
            for role, source in self.job["programs"].items():
                self.check()
                if self.job.get("protocol") == "function" and role == "main":
                    source = adapter(source)
                build = build_for_slot(self.job, role)
                report, binary = self.sandbox.compile(source, build, clean=self.mode == "prepare")
                self.reports.append({"role": role, **report})
                if binary is None:
                    if role != "main":
                        return self.result("TOOL_ERROR", "辅助目标编译失败，请先单独检查", role=role)
                    return self.result(report["verdict"], "主程序编译未完成", role=role)
                self.programs[role] = binary
            self.publish("running", 0, self.total)
            if self.mode == "stress":
                return self.stress()
            if self.mode == "shrink":
                return self.shrink()
            if self.mode == "property":
                return self.properties()
            if self.mode == "debugger":
                captured = observe(self.sandbox, self.programs["main"], self.job, self.pause)
                self.results.append(captured)
                self.tick()
                return self.result(captured["verdict"], captured["message"])
            if self.mode == "interactive":
                result = converse(
                    self.sandbox, self.programs["main"], self.programs["interactor"], self.job
                )
                if result["verdict"] == "BLOCKED" and self.job["build"] == "release":
                    self.diagnose_flush(result)
                self.results.append(result)
                self.tick()
                return self.result(result["verdict"], result["message"])
            return self.samples()
        except BudgetExceeded:
            return self.result(
                "BUDGET", "达到总时限，未完成的用例不计入结论", counterexample=self.evidence
            )
        except ToolFailure as exc:
            return self.result(
                "TOOL_ERROR", exc.message, role=exc.role, tool=exc.capture, seed=self.seed
            )

    def diagnose_flush(self, original):
        """Run a separate unbuffered diagnostic. Never promote its verdict."""
        if self.sandbox.lifetime.deadline - time.monotonic() < 8:
            return
        report, candidate = self.sandbox.compile(self.programs["main"].program, "flush")
        self.reports.append({"role": "flush", **report})
        if candidate is None:
            return
        repeated = converse(self.sandbox, candidate, self.programs["interactor"], self.job)
        original["diagnostic"] = {"verdict": repeated["verdict"], "transcript": repeated["transcript"]}
        if repeated["verdict"] in ("PASS", "WA") and len(repeated["transcript"]) > len(
            original["transcript"]
        ):
            original.update(
                verdict="UNFLUSHED",
                message="原程序阻塞，单独关闭输出缓冲后可完整通信。请检查 flush 或 endl；原运行仍未通过。",
            )

    def run(self, role, data, expected=None):
        self.check()
        # A normal sample remains cheap to stop. Only batch generators,
        # large test inputs/answers or explicit performance tests get more room.
        output_limit = NORMAL_OUTPUT
        if self.programs[role].program["role"] == "generator":
            output_limit = MAX_INPUT
        elif role in ("main", "other", "brute") and (
            self.mode == "performance"
            or len(data.encode()) > NORMAL_OUTPUT
            or (expected is not None and len(expected.encode()) > NORMAL_OUTPUT)
        ):
            output_limit = MAX_OUTPUT
        return self.sandbox.run(self.programs[role], data, self.job["timeMs"], output_limit)

    def tool(self, role, data, label):
        captured = self.run(role, data)
        if captured["verdict"] != "OK":
            raise ToolFailure(role, f"{label}异常，请单独检查该目标", captured)
        return captured

    def compare(self, data, actual, expected):
        if actual["verdict"] != "OK" or self.rule["mode"] != "checker" or expected is None:
            return case_result(actual, expected, self.rule)
        checker = self.tool("checker", frame(data, actual["stdout"], expected or ""), "检查器")
        verdict = checker["stdout"].strip()
        if verdict not in ("PASS", "WA"):
            raise ToolFailure("checker", "检查器未给出可核验的明确结论", checker)
        return {**actual, "verdict": verdict, "checker": _limited(checker)}

    def samples(self):
        replay = self.mode == "replay"
        for case in self.cases:
            data, expected = case["input"], case["expected"]
            other = None
            if self.mode in ("compare", "replay"):
                other = self.run("other", data, expected)
                if replay:
                    other = self.compare(data, other, expected)
                elif other["verdict"] != "OK":
                    raise ToolFailure("other", "对照程序异常，本组不能据此判错", other)
                else:
                    expected = other["stdout"]
            actual = self.run("main", data, expected)
            result = self.compare(data, actual, expected)
            if other:
                result["other"] = _limited(other, MAX_OUTPUT if len(self.cases) == 1 else 8192)
            if self.mode == "compare":
                if result["verdict"] == "PASS":
                    result["verdict"] = "MATCH"
                elif result["verdict"] == "WA":
                    result["verdict"] = "DIFFERENT"
            result["name"] = case["name"]
            limit = MAX_OUTPUT if len(self.cases) <= 2 else 8192 if len(self.cases) > 8 else 65536
            if self.programs["main"].program["role"] == "generator" and len(self.cases) == 1:
                limit = MAX_INPUT
            self.results.append(_limited(result, limit))
            self.tick()
        failures = [
            row for row in self.results if row["verdict"] not in ("PASS", "NO_EXPECTED", "MATCH")
        ]
        if failures:
            return self.result(failures[0]["verdict"], "有用例需要检查")
        if self.mode == "compare":
            return self.result("MATCH", "两个程序在这些输入上输出一致。请继续核对正确性。")
        if replay:
            return self.result("PASS", "当前版本与已核对的期望一致。旧版结果见对照。")
        if any(row["verdict"] == "NO_EXPECTED" for row in self.results):
            return self.result("NO_EXPECTED", "未填预期的用例仅展示运行结果，不计通过")
        return self.result("PASS", "本站所选用例全部通过")

    def pair(self, data, reducing=False):
        validated = self.run("validator", data)
        if validated["verdict"] != "OK":
            if reducing and validated["exitCode"] == 1 and validated["verdict"] == "RE":
                return None
            raise ToolFailure(
                "validator", "校验器拒绝输入或自身异常，未用于判断快解", {**validated, "input": data}
            )
        slow = self.tool("brute", data, "慢解")
        actual = self.run("main", data, slow["stdout"])
        fast = self.compare(data, actual, slow["stdout"])
        return {
            "verdict": fast["verdict"],
            "input": data,
            "fast": fast,
            "slow": slow,
            "validated": True,
        }

    def stress(self):
        for offset in range(self.job["rounds"]):
            self.seed = self.job["seed"] + offset
            generated = self.tool("generator", f"{self.seed}\n", "生成器")
            pair = self.pair(generated["stdout"])
            self.tick()
            if pair["verdict"] != "PASS":
                self.evidence = {**pair, "seed": self.seed, "generatorStderr": generated["stderr"]}
                return self.result(
                    pair["verdict"],
                    "发现差异，请先核对输入、慢解和比较规则",
                    counterexample=self.evidence,
                )
        return self.result("MATCH", "在本次生成的合法数据上未发现差异，仍需证明算法正确")

    def shrink(self):
        best = self.pair(self.cases[0]["input"])
        if best["verdict"] != self.job["failure"]:
            return self.result("CHANGED", "原始输入未复现同类失败，请先检查版本或不确定行为")
        self.evidence = best
        self.total = 36
        self.extra = {"reductions": 0}
        seen = {hashlib.sha256(best["input"].encode()).digest()}
        while self.done < self.total:
            self.check()
            diff = best["fast"].get("diff", {})
            index = diff.get("token", 1) - 1
            edits = candidates(best["input"], self.job["format"], index)
            for attempt in itertools.islice(edits, 256):
                self.check()
                key = hashlib.sha256(attempt.encode()).digest()
                if key in seen:
                    continue
                seen.add(key)
                trial = self.pair(attempt, reducing=True)
                self.tick()
                if trial and trial["verdict"] == self.job["failure"]:
                    self.extra["reductions"] += 1
                    self.evidence = best = trial
                    break
                if self.done >= self.total:
                    break
            else:
                break
        return self.result(
            best["verdict"], "原件保留。已校验并重现同类差异，不保证全局最小。", counterexample=best
        )

    def properties(self):
        kind = self.job["property"]
        if kind == "aba":
            return self.aba()
        for case in self.cases:
            data = case["input"]
            actual = self.run("main", data)
            if actual["verdict"] != "OK":
                self.results.append({"name": case["name"], **_limited(actual)})
                self.tick()
                return self.result(actual["verdict"], "程序异常，无法检查性质")
            if kind == "sorted":
                values = integer_list(data)
                _assert_valid(values and values[0] == len(values) - 1, "输入应为 n 和 n 个整数")
                passed = sorted(values[1:]) == integer_list(actual["stdout"])
                note = "输出非降并且保留了每个整数的出现次数"
            elif kind == "interval":
                passed, note = self.interval(data, actual)
            else:
                checked = self.tool("property", frame(data, actual["stdout"]), "性质断言")
                word = checked["stdout"].strip()
                if word not in ("PASS", "WA"):
                    raise ToolFailure("property", "性质断言需输出 PASS 或 WA", checked)
                passed, note = word == "PASS", "自定义性质断言"
                actual["assertion"] = _limited(checked)
            self.results.append(
                {
                    **_limited(actual),
                    "name": case["name"],
                    "message": note,
                    "verdict": "PROPERTY_PASS" if passed else "PROPERTY_FAIL",
                }
            )
            self.tick()
        return self.property_verdict()

    def property_verdict(self):
        if any(row["verdict"] == "PROPERTY_FAIL" for row in self.results):
            return self.result("PROPERTY_FAIL", "部分性质不成立，请核查适用前提和失败输入")
        return self.result("PROPERTY_PASS", "仅验证列出的性质和数据，不代表完整判题")

    def interval(self, data, actual):
        source = parse_ranges(data)
        _assert_valid(
            source and all(-100 <= x <= 100 for x in source.values), "请按降温题格式输入合法查询"
        )
        values, queries = source.values, source.queries
        answers = integer_list(actual["stdout"])
        if answers is None or len(answers) != len(queries):
            return False, "每个区间应输出一个整数"
        desc = [0] * len(values)
        for i in range(1, len(values)):
            desc[i] = desc[i - 1] + (values[i] < values[i - 1])
        for (left, right), answer in zip(queries, answers, strict=False):
            if not 0 <= answer <= right - left:
                return False, f"区间 [{left},{right}] 的计数应在 0 到 {right - left}"
            if desc[right - 1] - desc[left - 1] == right - left and answer != right - left:
                return False, f"严格递减区间 [{left},{right}] 应有 {right - left} 次降温"
        tests = []
        shift = 1 if max(values) < 100 else -1 if min(values) > -100 else 0
        if shift:
            tests.append(("整体平移后计数不变", Ranges([x + shift for x in values], queries)))
        extended = Ranges(values, [(left, min(len(values), right + 1)) for left, right in queries])
        tests.append(("右端点延伸后至多新增一次降温", extended))
        for name, transformed in tests:
            outcome = self.run("main", transformed.encode())
            changed = integer_list(outcome["stdout"])
            if outcome["verdict"] != "OK" or changed is None or len(changed) != len(answers):
                actual["related"] = _limited(outcome)
                return False, name + "。变换后的输出异常"
            for i, (a, b) in enumerate(zip(answers, changed, strict=False)):
                upper = int(transformed is extended and queries[i][1] < len(values))
                if not a <= b <= a + upper:
                    actual["related"] = _limited(outcome)
                    return False, f"第 {i + 1} 组未满足条件「{name}」"
        return True, "范围、严格递减、" + "、".join(name for name, _ in tests)

    def aba(self):
        require(len(self.cases) == 2, "A B A 要求两组输入，每组不带总组数")
        body = [c["input"].rstrip("\n") + "\n" for c in self.cases]
        sets = [
            ("A", "1\n" + body[0]),
            ("B", "1\n" + body[1]),
            ("A B A", "3\n" + body[0] + body[1] + body[0]),
        ]
        self.total = 3
        outputs = []
        for label, data in sets:
            actual = self.run("main", data)
            self.tick()
            self.results.append({**_limited(actual), "name": label, "verdict": "OBSERVED"})
            if actual["verdict"] != "OK":
                self.results[-1]["verdict"] = actual["verdict"]
                return self.result(actual["verdict"], "多组重放时程序异常")
            outputs.append(actual["stdout"].split())
        verdict = (
            "PROPERTY_PASS" if outputs[2] == outputs[0] + outputs[1] + outputs[0] else "PROPERTY_FAIL"
        )
        self.results[-1].update(verdict=verdict, message="同一组在 A B A 中与单独运行时的输出一致")
        return self.property_verdict()
