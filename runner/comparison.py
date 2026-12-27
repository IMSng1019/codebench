"""Bounded output comparisons. No specimen text becomes markup or an expression."""

import re
from decimal import Decimal, InvalidOperation, localcontext

FLOAT_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?\Z")


def normalize(value):
    return value.replace("\r\n", "\n").replace("\r", "\n")


def floating_equal(left, right, absolute, relative):
    if not all(len(x) <= 128 and FLOAT_TOKEN.fullmatch(x) for x in (left, right)):
        return False
    try:
        with localcontext() as context:
            context.prec = 280
            expected, actual = Decimal(left), Decimal(right)
            if not expected.is_finite() or not actual.is_finite():
                return False
            return abs(expected - actual) <= max(absolute, relative * abs(expected))
    except InvalidOperation:
        return False


def _position(value, offset):
    line = value.count("\n", 0, offset) + 1
    column = offset - value.rfind("\n", 0, offset)
    excerpt = value[max(0, offset - 42) : offset + 42]
    return {
        "line": line,
        "column": column,
        "excerpt": excerpt.replace(" ", "·").replace("\t", "⇥").replace("\n", "↵\n"),
        "character": value[offset : offset + 1].replace(" ", "·").replace("\t", "⇥").replace("\n", "↵")
        or "EOF",
    }


def difference(expected, actual, rule):
    """Return the first meaningful disagreement, or None when outputs match."""
    expected, actual = normalize(expected), normalize(actual)
    mode = rule["mode"]
    if mode == "lines":
        expected, actual = (
            "\n".join(line.rstrip(" \t") for line in s.split("\n")) for s in (expected, actual)
        )
    if mode in ("strict", "lines"):
        if expected == actual:
            return None
        pos = next(
            (i for i, p in enumerate(zip(expected, actual, strict=False)) if p[0] != p[1]),
            min(len(expected), len(actual)),
        )
        return {"expected": _position(expected, pos), "actual": _position(actual, pos)}
    if mode not in ("tokens", "float"):
        raise ValueError("检查器须独立运行")
    left, right = (iter(re.finditer(r"\S+", s)) for s in (expected, actual))
    absolute = Decimal(str(rule.get("abs", 0)))
    relative = Decimal(str(rule.get("rel", 0)))
    index = 0
    while True:
        a, b = next(left, None), next(right, None)
        if not a and not b:
            return None
        index += 1
        if a and b:
            same = (
                floating_equal(a.group(), b.group(), absolute, relative)
                if mode == "float"
                else a.group() == b.group()
            )
            if same:
                continue
        offset = 0
        if a and b and a.group() != b.group():
            offset = next(
                (
                    i
                    for i, pair in enumerate(zip(a.group(), b.group(), strict=False))
                    if pair[0] != pair[1]
                ),
                min(len(a.group()), len(b.group())),
            )
        return {
            "token": index,
            "expected": _position(expected, a.start() + offset if a else len(expected)),
            "actual": _position(actual, b.start() + offset if b else len(actual)),
        }


def groups(cases, results):
    scores = {}
    for i, case in enumerate(cases):
        if "group" in case:
            item = scores.setdefault(
                case["group"], {"points": case["points"], "indices": [], "passed": True}
            )
            item["indices"].append(i)
            item["passed"] &= i < len(results) and results[i].get("verdict") == "PASS"
    return [
        {"name": key, **group, "score": group["points"] if group["passed"] else 0}
        for key, group in scores.items()
    ]


def frame(*strings):
    """Length-prefixed checker data; supports empty output and missing final LF."""
    sizes = " ".join(str(len(s.encode("utf-8"))) for s in strings)
    return sizes + "\n" + "".join(strings)


_LOCATION = re.compile(
    r"\.(?:cpp|cc|cxx|h|hpp|hxx|hh|py)(?P<end>:)(?P<line>[0-9]{1,7})(?::(?P<col>[0-9]{1,7}))?"
)
_PY_LOCATION = re.compile(r'\.py(?P<end>"), line (?P<line>[0-9]{1,7})')


def locations(message, files):
    items = []
    declared = sorted(files, key=len, reverse=True)
    for row in message.splitlines():
        # Avoid pathological scanning of untrusted, megabyte-long diagnostics.
        if "." not in row or (":" not in row and "line " not in row):
            continue
        row = row[:900]
        match = _LOCATION.search(row) or _PY_LOCATION.search(row)
        if not match:
            continue
        before = row[: match.start("end")]
        # Resolve only known filenames; no path in a compiler diagnostic
        # ever becomes a filesystem lookup or a link to another workspace.
        file = ""
        for name in declared:
            if before.endswith(name):
                prefix = before[: -len(name)]
                if prefix.endswith("./"):
                    prefix = prefix[:-2]
                if prefix.endswith("/work/"):
                    prefix = prefix[:-6]
                if not prefix or prefix.endswith((" ", '"', "\t", ":")):
                    file = name
                    break
        if file:
            items.append(
                {
                    "file": file,
                    "line": int(match["line"]),
                    "column": int(match.groupdict().get("col") or 1),
                    "message": row[:500],
                }
            )
        if len(items) == 64:
            break
    return items
