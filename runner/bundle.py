"""Conservative, offline expansion of a declared C++ solution. No host reads."""

import re
from pathlib import PurePosixPath

from .protocol import CPP, HEADERS, MAX_SOURCE, Invalid, require, safe_path, text, validate_target

_PRIVATE = re.compile(
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|\bsk-[\w-]{20,}|"
    r"\bBearer\s+[A-Za-z0-9._-]{10,}|\b(?:api[_-]?key|access[_-]?token|password)\s*[=:]\s*['\"][^'\"]{6,}",
    re.I,
)
_DIRECTIVE = re.compile(r"^\s*#\s*(\w+)(.*)$")
_HEADER = re.compile(r'^"([^"]+)"$')
_SYSTEM = re.compile(r"^<[\w/+.]+>$")


def _directives(source):
    """Scan only complete, single-line directives outside comments and literals."""
    require(
        not re.search(r"\\[ \t]*\n|%:|\?\?[/=]|(?:u8|[uUL])?R\"", source),
        "含续行、特殊预处理记号或原始字符串，请先人工合并",
    )
    comment = False
    for line in source.split("\n"):
        active, i, quote = [], 0, None
        while i < len(line):
            if comment:
                end = line.find("*/", i)
                if end < 0:
                    break
                comment = False
                active.append(" ")
                i = end + 2
                continue
            if quote:
                if line[i] == "\\":
                    active.append(line[i : i + 2])
                    i += 2
                    continue
                if line[i] == quote:
                    quote = None
            elif line.startswith("//", i):
                break
            elif line.startswith("/*", i):
                comment = True
                i += 2
                continue
            elif line[i] in "\"'":
                quote = line[i]
            active.append(line[i])
            i += 1
        match = _DIRECTIVE.match("".join(active))
        if match:
            require(not comment and line.lstrip().startswith("#"), "跨行注释中的预处理指令无法可靠合并")
        yield line, match[1] if match else "", match[2].strip() if match else ""
    require(not comment, "注释未闭合，请先修正代码")


def bundle(target, files):
    target = validate_target(target, files)
    require(target["role"] == "main", "仅支持准备主解")
    pool = set(target["sources"])
    entry = target["entry"]
    require(sum(path.endswith(CPP) for path in pool) <= 1, "多个翻译单元无法安全合并，请手工整理")
    if target["language"] == "python3":
        require(len(pool) == 1, "Python 项目含多个文件，请手工整理")
        require(not _PRIVATE.search(files[entry]), "检测到疑似凭据，请移除后再准备")
        return {"code": files[entry], "files": [entry]}

    order, stack, once = [], set(), set()
    output = []
    size = 0

    def emit(line):
        nonlocal size
        size += len(line.encode()) + 1
        require(size <= MAX_SOURCE, "展开结果过大，请精简依赖")
        output.append(line)

    def visit(path):
        require(path not in stack, f"检测到循环引用，请检查 {path}")
        if path in once:
            return
        require(path not in order, f"{path} 被重复引用且无 #pragma once，无法判断是否应重复展开")
        source = files[path].replace("\r\n", "\n").replace("\r", "\n")
        require(not _PRIVATE.search(source), f"{path} 含疑似凭据，请移除后再准备")
        stack.add(path)
        order.append(path)
        depth = 0
        for line, directive, value in _directives(source):
            if directive in ("if", "ifdef", "ifndef"):
                depth += 1
            if directive == "endif":
                depth -= 1
                require(depth >= 0, "条件编译块不完整")
            if directive == "pragma" and value == "once":
                require(depth == 0, "条件编译中的 #pragma once 无法可靠展开")
                once.add(path)
                continue
            if directive in ("include_next", "import", "embed"):
                raise Invalid("请把特殊包含语法改为明确的本地头文件")
            if directive == "include":
                if _SYSTEM.fullmatch(value):
                    require(
                        ".." not in value and not value.startswith("</") and value[1:-1] not in pool,
                        "系统头文件路径不明确，请手工核对",
                    )
                else:
                    match = _HEADER.fullmatch(value)
                    require(match and depth == 0, "宏或条件编译中的头文件无法可靠展开，请人工核对")
                    inc = safe_path(match[1], HEADERS)
                    matches = pool & {str(PurePosixPath(path).parent / inc), inc}
                    require(len(matches) == 1, f"找不到唯一的 {inc}，请核对主解依赖")
                    resolved = next(iter(matches))
                    require(
                        not re.search(
                            r"(?:^|/)(?:cases|regression|tests?|brute|gen|check|checker|validator)(?:/|\.)",
                            resolved,
                            re.I,
                        ),
                        "检测到测试依赖，准备提交时请移除",
                    )
                    visit(resolved)
                    continue
            emit(line)
        require(depth == 0, "条件编译块未闭合，请先修正")
        stack.remove(path)

    visit(entry)
    return {"code": text("\n".join(output), MAX_SOURCE, "展开结果"), "files": order}
