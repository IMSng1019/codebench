"""Data contract, validated independently by the web dispatcher and execution node.

Only literal data and finite choices cross the boundary. There is intentionally
no command, URL, environment override, host path, mount or compiler flag field.
"""

import math
import re
import unicodedata
from pathlib import PurePosixPath

MIB = 1024 * 1024
MAX_INPUT = 6 * MIB
NORMAL_OUTPUT = 256 * 1024
MAX_OUTPUT = 4 * MIB
MAX_BATCH = 12 * MIB
MAX_SOURCE = 512 * 1024
MAX_SOURCES = 2 * MIB
MAX_CASES = 64
MAX_PAYLOAD = 24 * MIB
MAX_BUDGET = 180
MAX_BINARY = 12 * MIB
LANGUAGES = ("cpp17", "cpp20", "python3")
ROLES = ("main", "brute", "validator", "generator", "checker", "property", "interactor")
MODES = (
    "cases",
    "course",
    "stress",
    "compare",
    "replay",
    "shrink",
    "property",
    "performance",
    "interactive",
    "debugger",
    "prepare",
    "template",
)
BUILDS = ("release", "debug", "asan", "ubsan")
CPP = (".cpp", ".cc", ".cxx")
HEADERS = (".hpp", ".h", ".hxx", ".hh")
SOURCE_SUFFIXES = CPP + HEADERS + (".py",)
_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}\Z")
_DEVICE = re.compile(r"(?:lpt[0-9¹²³]|com[0-9¹²³]|con|prn|nul|aux)(?:\s*\.|$)", re.I)
_COMPONENT = re.compile(r"[\w][\w .+()-]*\Z")


class Invalid(ValueError):
    """A user-correctable validation error, safe to present to the user."""


class Unavailable(Exception):
    """An unavailable isolation or control service. Never execute as fallback."""


class Cancelled(Exception):
    """The owner stopped a task or its authorisation was revoked."""


class BudgetExceeded(Exception):
    """The whole job consumed its wall-time allowance."""


def require(valid, message):
    if not valid:
        raise Invalid(message)


def obj(value, allowed, label="请求"):
    require(isinstance(value, dict), f"{label}应为对象")
    require(not value.keys() - set(allowed), f"{label}含不允许的字段")
    return value


def number(value, low, high, field):
    require(type(value) is int and low <= value <= high, f"{field}应为 {low} 到 {high} 的整数")
    return value


def choice(value, options, field):
    require(isinstance(value, str) and value in options, f"{field}无效")
    return value


def text(value, limit, field):
    require(isinstance(value, str) and len(value) <= limit, f"{field}类型或长度错误")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeError as exc:
        raise Invalid(f"{field}不是有效 UTF-8 文本") from exc
    require(size <= limit and "\0" not in value, f"{field}含空字符或超过 {limit} 字节")
    return value


def identifier(value):
    require(isinstance(value, str) and _ID.fullmatch(value), "运行目标标识无效")
    return value


def safe_path(path, suffixes=SOURCE_SUFFIXES):
    text(path, 192, "文件路径")
    parts = path.split("/")
    require(len(parts) <= 12 and path == unicodedata.normalize("NFC", path), "请简化或规范化文件路径")
    for part in parts:
        require(
            _COMPONENT.fullmatch(part)
            and not part.endswith((" ", "."))
            and not _DEVICE.match(part)
            and len(part.encode()) <= 100,
            "请使用不含设备名、隐藏目录、特殊字符或上级目录的相对路径",
        )
    require(PurePosixPath(path).suffix in suffixes, "运行目标含不支持的文件类型")
    return path


def validate_target(target, files):
    """Validate an executable target. Partially edited drafts need not be runnable."""
    obj(target, ("id", "role", "language", "entry", "sources"), "运行目标")
    require(isinstance(files, dict), "文件清单无效")
    name = identifier(target.get("id"))
    role = choice(target.get("role"), ROLES, "目标用途")
    language = choice(target.get("language"), LANGUAGES, "语言")
    py = language == "python3"
    entry = safe_path(target.get("entry"), (".py",) if py else CPP)
    sources = target.get("sources")
    require(
        isinstance(sources, list) and 1 <= len(sources) <= 48 and entry in sources,
        "必须声明入口及全部依赖（至多 48 个文件）",
    )
    seen = set()
    length = 0
    for path in sources:
        safe_path(path, (".py",) if py else CPP + HEADERS)
        require(path in files and path.casefold() not in seen, "目标文件缺失或文件名重复")
        seen.add(path.casefold())
        length += len(text(files[path], MAX_SOURCE, "源文件").encode())
    require(length <= MAX_SOURCES, "每个运行目标最大 2 MiB")
    return {"id": name, "role": role, "entry": entry, "language": language, "sources": list(sources)}


def program(target, files):
    checked = validate_target(target, files)
    checked["files"] = {path: files[path] for path in checked["sources"]}
    return checked


def validate_program(value):
    obj(value, ("id", "role", "language", "entry", "sources", "files"), "运行包")
    files = value.get("files")
    clean = program({k: v for k, v in value.items() if k != "files"}, files)
    require(clean["files"].keys() == files.keys(), "运行包中包含未声明文件")
    return clean


def validate_cases(cases, empty=False):
    require(
        isinstance(cases, list) and (empty or cases) and len(cases) <= MAX_CASES,
        "请一次选择 1 至 64 组用例",
    )
    out, groups = [], {}
    size = 0
    for i, case in enumerate(cases):
        obj(case, ("name", "input", "expected", "group", "points", "explanation"), "用例")
        name = text(case.get("name") or f"用例 {i + 1}", 160, "用例名称")
        data = text(case.get("input"), MAX_INPUT, "输入")
        expected = case.get("expected")
        if expected is not None:
            text(expected, MAX_OUTPUT, "预期输出")
        size += len(data.encode()) + len((expected or "").encode())
        require(size <= MAX_BATCH, "一批测试数据合计不能超过 12 MiB")
        item = {"name": name, "input": data, "expected": expected}
        if "explanation" in case:
            item["explanation"] = text(case["explanation"], 2048, "用例说明")
        if "points" in case or "group" in case:
            group = text(case.get("group"), 80, "子任务名称").strip()
            points = number(case.get("points"), 0, 10000, "子任务分值")
            require(group and groups.setdefault(group, points) == points, "请填写分组且同组分值一致")
            require(expected is not None, "计分用例必须给出预期输出")
            item.update(group=group, points=points)
        out.append(item)
    return out


def comparison(rule):
    obj(rule, ("mode", "abs", "rel"), "比较规则")
    mode = choice(rule.get("mode"), ("strict", "lines", "tokens", "float", "checker"), "比较方式")
    if mode != "float":
        require(len(rule) == 1, "容差只适用于浮点比较")
        return {"mode": mode}
    out = {"mode": mode}
    for field in ("abs", "rel"):
        value = rule.get(field, 1e-6)
        require(
            type(value) in (float, int) and 0 <= value <= 1 and math.isfinite(value),
            "浮点容差应在 0 到 1 之间",
        )
        out[field] = value
    return out


def paired_cases(files):
    require(isinstance(files, dict) and 1 <= len(files) <= 192, "批量配对最多允许 192 个文件")
    by_path = {}
    for path in files:
        require(isinstance(path, str), "用例文件名无效")
        suffix = PurePosixPath(path).suffix
        require(suffix.casefold() in (".in", ".ans", ".out"), "请只提供 .in、.ans 或 .out 文件")
        safe_path(path, (suffix,))
        require(path.casefold() not in by_path, "用例文件重名，请先重命名")
        by_path[path.casefold()] = path

    def natural(key):
        return [
            (0, int(part), len(part)) if part.isdecimal() else (1, part.casefold())
            for part in re.split(r"([0-9]+)", key)
        ]

    pairs = []
    for path in sorted((f for f in files if f.lower().endswith(".in")), key=natural):
        stem = path[:-3]
        answer = by_path.get(stem.casefold() + ".ans") or by_path.get(stem.casefold() + ".out")
        pairs.append({"name": stem, "input": files[path], "expected": files.get(answer)})
    return validate_cases(pairs)


def build_for_slot(plan, slot):
    if slot == "main":
        return "observe" if plan["mode"] == "debugger" else plan["build"]
    if slot == "other" and plan["mode"] == "replay":
        return plan["build"]
    return "release"


def validate_job(body):
    """Validate a canonical, private job envelope. Program keys are execution slots."""
    obj(
        body,
        (
            "mode",
            "programs",
            "build",
            "cases",
            "compare",
            "timeMs",
            "budget",
            "seed",
            "rounds",
            "property",
            "protocol",
            "queries",
            "breakpoints",
            "failure",
            "format",
        ),
    )
    mode = choice(body.get("mode"), MODES, "测试模式")
    build = choice(body.get("build", "release"), BUILDS, "构建方式")
    check = comparison(body.get("compare", {"mode": "tokens"}))
    cases = validate_cases(body.get("cases", []), empty=mode == "stress")
    slots = {"main"}
    if mode in ("stress", "shrink"):
        slots |= {"brute", "validator"}
        if mode == "stress":
            slots.add("generator")
            require(not cases, "对拍使用生成器，请勿同时提供用例")
        else:
            require(len(cases) == 1, "一次只能缩减一条反例")
    if mode in ("replay", "compare"):
        slots.add("other")
    if mode == "interactive":
        slots.add("interactor")
        require(len(cases) == 1, "交互模拟每次只接受一个初始局面")
    if mode == "property" and body.get("property") == "custom":
        slots.add("property")
    if check["mode"] == "checker":
        require(mode in ("cases", "stress", "shrink", "replay"), "该模式不使用定制检查器")
        slots.add("checker")
    if mode in ("course", "performance", "prepare", "template"):
        require(build == "release", "该模式必须使用正常竞赛构建")
    if mode == "replay":
        require(all(c["expected"] is not None for c in cases), "重放缺少已核对的预期")
    if mode in ("course", "template"):
        require(
            check["mode"] == "tokens" and all(c["expected"] is not None for c in cases),
            "该模式要求提供预期输出并按 token 比较",
        )
    triple = body.get("programs")
    require(isinstance(triple, dict) and triple.keys() == slots, "目标配置与测试模式不匹配")
    programs = {k: validate_program(v) for k, v in triple.items()}
    for slot, target in programs.items():
        # Old and new snapshots can intentionally use the same path. Distinct
        # cooperating programs within one job cannot import each other's entry.
        if slot not in ("main", "other") or mode not in ("compare", "replay"):
            require(
                not any(
                    peer["entry"] in target["sources"]
                    for other, peer in programs.items()
                    if other != slot
                ),
                "运行包跨目标引用了另一个入口",
            )
        if slot == "main" and mode != "cases" and mode != "compare":
            require(target["role"] == "main", "请选择主解目标")
        elif slot not in ("main", "other"):
            require(target["role"] == slot, f"请配置用途为 {slot} 的目标")
    if build != "release" and mode != "debugger":
        require(
            programs["main"]["language"] != "python3"
            and (mode != "replay" or programs["other"]["language"] != "python3"),
            "Python 仅支持标准运行",
        )
    if mode == "prepare":
        require(len(programs["main"]["sources"]) == 1, "最终复测只接受一个文件")
    allowed = {"mode", "programs", "build", "cases", "compare", "timeMs", "budget"}
    plan = {
        "mode": mode,
        "programs": programs,
        "build": build,
        "cases": cases,
        "compare": check,
        "timeMs": number(body.get("timeMs", 2000), 100, 5000, "单组时限（毫秒）"),
        "budget": number(body.get("budget", 60), 5, MAX_BUDGET, "总时限（秒）"),
    }
    if mode == "stress":
        plan["seed"] = number(body.get("seed", 1), 0, 2147483000, "起始种子")
        plan["rounds"] = number(body.get("rounds", 10), 1, 500, "对拍轮数")
    if mode == "shrink":
        plan["failure"] = choice(body.get("failure"), ("WA", "RE", "TLE", "MLE", "OLE"), "原失败类型")
        plan["format"] = choice(
            body.get("format", "lines"), ("lines", "ranges", "array", "groups"), "输入结构"
        )
    if mode == "property":
        plan["property"] = choice(
            body.get("property"), ("sorted", "interval", "aba", "custom"), "待检验性质"
        )
    if mode == "interactive":
        plan["queries"] = number(body.get("queries", 30), 1, 256, "最大询问次数")
        plan["protocol"] = choice(body.get("protocol", "lines"), ("lines", "function"), "交互协议")
    if mode == "debugger":
        require(len(cases) == 1 and build == "debug", "单步观察需要一组输入和调试构建")
        points = body.get("breakpoints", [])
        require(isinstance(points, list) and len(points) <= 16, "一次调试最多设置 16 个断点")
        files = programs["main"]["files"]
        clean = []
        for item in points:
            obj(item, ("file", "line"), "断点")
            path = safe_path(item.get("file"))
            require(path in files, "断点只能设在当前目标自己的源码中")
            line = number(item.get("line"), 1, files[path].count("\n") + 1, "断点行号")
            if item not in clean:
                clean.append({"file": path, "line": line})
        plan["breakpoints"] = clean
    require(body.keys() <= allowed | plan.keys(), "测试模式不使用额外参数")
    return plan
