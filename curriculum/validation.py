"""Integrity checks for our own data. Reading links are optional, always curated."""

import re
from graphlib import CycleError, TopologicalSorter

from .schema import ICPC

RULE_REFERENCES = {
    "https://worldfinals.icpc.global/2026/about/",
    "https://icpc.global/worldfinals/programming-environment",
    "https://icpc.pku.edu.cn/docs/2026-08/77ea6405152140158e9730cac73e04ed.pdf",
    "https://docs.icpc.global/wp-content/uploads/2025/07/2025JudgingNotes.pdf",
    "https://clang.llvm.org/docs/AddressSanitizer.html",
    "https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html",
    "https://github.com/kth-competitive-programming/kactl/blob/main/content/contest/troubleshoot.txt",
}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _lines(values, minimum=1):
    return isinstance(values, list) and len(values) >= minimum and all(map(_text, values))


def _quiz_ok(item):
    if not isinstance(item, dict) or not _lines(item.get("options"), 3):
        return False
    return (
        _text(item.get("question"))
        and _text(item.get("explanation"))
        and len(set(item["options"])) == len(item["options"])
        and type(item.get("answer")) is int
        and 0 <= item["answer"] < len(item["options"])
    )


def _metadata(key, record, lessons):
    if not re.fullmatch(r"[a-z][a-z0-9-]*", key) or record.get("id") != key:
        yield f"{key} 的 ID 不合法或不匹配"
    for name in ("scope", "source", "title"):
        if not _text(record.get(name)):
            yield f"{key} 缺少 {name}"
    for name in ("version", "minutes"):
        if type(record.get(name)) is not int or record[name] < 1:
            yield f"{key} 的 {name} 需要为正整数"
    for name in ("skills", "prerequisites"):
        values = record.get(name)
        if not _lines(values, int(name == "skills")) or len(set(values)) != len(values):
            yield f"{key} 的 {name} 清单有误"
        else:
            for skill in values:
                if skill not in lessons:
                    yield f"{key} 引用未编写的知识点 {skill}"


def _lesson(key, lesson, problems):
    for field in ("chapter", "prediction", "predictionAnswer", "proof", "complexity", "pitfall"):
        if not _text(lesson.get(field)):
            yield f"{key} 缺少 {field}"
    if lesson.get("skills") != [key]:
        yield f"{key} 未绑定本课技能"
    if not _lines(lesson.get("steps"), 3) or not _lines(lesson.get("keywords"), 2):
        yield f"{key} 缺少逐步讲解或检索词"
    if not _quiz_ok(lesson.get("quiz")):
        yield f"{key} 理解检查缺题、答案或解析"
    trace = lesson.get("trace") or {}
    columns = trace.get("columns")
    rows = trace.get("rows")
    if (
        not _lines(columns, 2)
        or not isinstance(rows, list)
        or len(rows) < 2
        or any(not _lines(row) or len(row) != len(columns) for row in rows)
    ):
        yield f"{key} 推演表不完整"
    if lesson.get("chapter") == ICPC and not (
        _text(lesson.get("offline")) and _lines(lesson.get("tools"))
    ):
        yield f"{key} 缺少纸笔替代办法或工具入口"
    for link in lesson.get("reading", []):
        url = link.get("url", "")
        if not _text(link.get("title")) or (
            url not in RULE_REFERENCES and not re.fullmatch(r"https://oi\.wiki/(?:[a-z0-9-]+/)+", url)
        ):
            yield f"{key} 延伸阅读未通过允许清单"
    guided = problems.get(lesson.get("guided"))
    if not guided or guided.get("independent") is not False or guided.get("lesson") != key:
        yield f"{key} 引导题缺失或绑定错误"
    variants = lesson.get("variants")
    if not _lines(variants) or len(set(variants)) != len(variants):
        yield f"{key} 缺少独立变式或 ID 重复"
        return
    for variant in variants:
        item = problems.get(variant)
        if not item or item.get("independent") is not True or item.get("lesson") != key:
            yield f"{key} 独立变式 {variant} 缺失或绑定错误"
        elif guided and item.get("statement") == guided.get("statement"):
            yield f"{key} 独立变式 {variant} 与引导题题面相同"


def _problem(key, task, lessons):
    lesson = lessons.get(task.get("lesson"))
    if (
        not lesson
        or task.get("lesson") not in (task.get("skills") or [])
        or key not in [lesson.get("guided"), *(lesson.get("variants") or [])]
    ):
        yield f"{key} 未双向绑定所属课程"
    for field in ("statement", "mistake", "review"):
        if not _text(task.get(field)):
            yield f"{key} 缺少 {field}"
    if not _lines(task.get("solution"), 2):
        yield f"{key} 缺少逐步解析"
    if not _lines(task.get("hints"), 3) or len(set(task["hints"])) != 3 or len(task["hints"]) != 3:
        yield f"{key} 需要三级不同的提示"
    if task.get("kind") == "quiz":
        if not _quiz_ok(task.get("quiz")) or any(task.get(k) for k in ("samples", "tests", "code")):
            yield f"{key} 非编程题配置错误"
        return
    if task.get("kind") != "code" or task.get("quiz") is not None:
        yield f"{key} 练习类型错误"
        return
    for field in ("input", "output", "constraints"):
        if not _text(task.get(field)):
            yield f"{key} 缺少 {field}"
    code = task.get("code", "")
    if not _text(code) or "int main()" not in code or "//" not in code:
        yield f"{key} 缺少带注释的可运行例程"
    seen = set()
    inputs = set()
    for field, minimum in (("samples", 1), ("tests", 2)):
        cases = task.get(field)
        if not isinstance(cases, list) or len(cases) < minimum:
            yield f"{key} 的 {field} 数据不足"
            continue
        for case in cases:
            if not all(_text(case.get(k)) for k in ("name", "input", "expected", "explanation")):
                yield f"{key} 的 {field} 缺少输入、预期或观察说明"
                continue
            if case["name"] in seen or case["input"] in inputs:
                yield f"{key} 的 {field} 组名或输入重复"
            seen.add(case["name"])
            inputs.add(case["input"])
            if (
                len(case["input"].encode()) > 2 * 1024 * 1024
                or len(case["expected"].encode()) > 256 * 1024
            ):
                yield f"{key} 的 {field} 超过运行器单组预算"


def _external(items, lessons):
    seen = set()
    for item in items:
        key = item.get("id", "")
        platform = item.get("platform")
        if platform == "cf" and re.fullmatch(r"[1-9][0-9]*/[A-Z][0-9]*", key):
            url = "https://codeforces.com/problemset/problem/" + key
        elif platform == "luogu" and re.fullmatch(r"P[1-9][0-9]*", key):
            url = "https://www.luogu.com.cn/problem/" + key
        else:
            yield f"外站题号 {key} 非法"
            continue
        if key in seen or item.get("url") != url:
            yield f"外站题 {key} 重复或原题链接异常"
        seen.add(key)
        if not _lines(item.get("skills")) or set(item["skills"]).difference(lessons):
            yield f"外站题 {key} 未挂接到已编写的课程"
        if not all(_text(item.get(k)) for k in ("title", "reason", "difficulty", "difficultySource")):
            yield f"外站题 {key} 缺少标题、理由或难度出处"
        if type(item.get("minutes")) is not int or item["minutes"] <= 0:
            yield f"外站题 {key} 估时无效"


def check(lessons, problems, external):
    """Return every actionable issue, rather than stopping at the first bad lesson."""
    errors = []
    if not lessons or not problems:
        errors.append("课程或题库为空")
    graph = {}
    for key, lesson in lessons.items():
        errors.extend(_metadata(key, lesson, lessons))
        errors.extend(_lesson(key, lesson, problems))
        requires = lesson.get("prerequisites")
        if _lines(requires, 0):
            graph[key] = requires
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as error:
        errors.append("先修关系有环 " + " → ".join(error.args[1]))
    for key, problem in problems.items():
        errors.extend(_metadata(key, problem, lessons))
        errors.extend(_problem(key, problem, lessons))
    errors.extend(_external(external, lessons))
    return errors
