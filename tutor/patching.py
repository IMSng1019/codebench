"""A suggestion is a literal, uniquely located edit against an immutable snapshot."""

import re
from collections import defaultdict
from dataclasses import dataclass

from core.http import Error

from .checks import ids, no_secret
from .teaching import structured

INLINE_REPLACEMENT = re.compile(
    r"(?:将|把)\s*`([^`\r\n]{1,240})`\s*(?:改成|改为|替换为|换成)\s*`([^`\r\n]{1,240})`"
)


@dataclass(frozen=True)
class Change:
    file: str
    line: int
    start: int
    old: str
    new: str
    why: str

    def public(self):
        return {key: getattr(self, key) for key in ("file", "line", "old", "new", "why")}


def locate(item, files):
    path, line = item.get("file"), item.get("line")
    old, new = item.get("old"), item.get("new")
    why = item.get("why", "")
    if not (
        isinstance(path, str)
        and path in files
        and type(line) is int
        and line >= 1
        and isinstance(old, str)
        and 0 < len(old) <= 12000
        and isinstance(new, str)
        and len(new) <= 12000
        and old != new
        and isinstance(why, str)
        and len(why) <= 800
    ):
        return None
    source = files[path]
    starts = [0] + [i + 1 for i, c in enumerate(source) if c == "\n"]
    if line > len(starts):
        return None
    # Model replies often normalize CRLF. Do not silently rewrite pre-existing line endings.
    limit = starts[line] if line < len(starts) else len(source)
    start = source.find(old, starts[line - 1])
    if start < 0 or start >= limit:
        return None
    other = source.find(old, start + 1)
    if 0 <= other < limit:
        return None
    return Change(path, line, start, old, new, why)


def _plain_edits(text, files):
    """Accept a plain-language suggestion only if a single exact occurrence exists.

    Some text-only providers ignore the optional JSON fence. A whole-file replacement
    or an ambiguous expression is left to the learner, never applied heuristically.
    """
    inside = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            inside = not inside
            continue
        if inside or len(line) > 600 or re.search(r"不要|不应|不建议|不能|无需|不需要|不可以", line):
            continue
        for match in INLINE_REPLACEMENT.finditer(line):
            old, new = match.groups()
            found = [(name, src) for name, src in files.items() if old in src]
            if len(found) != 1:
                yield {}
                continue
            path, src = found[0]
            index = src.index(old)
            if src.find(old, index + 1) != -1:
                yield {}
                continue
            yield {
                "file": path,
                "line": src.count("\n", 0, index) + 1,
                "old": old,
                "new": new,
                "why": "从老师的文字建议中定位，请对照上下文确认。",
            }


def edits(text, files):
    changes, rejected = [], 0
    proposals = [value for kind, value in structured(text) if kind == "patch"]
    if not proposals and "```cb-patch" not in text:
        from itertools import islice

        proposals = list(islice(_plain_edits(text, files), 32))
    for value in proposals:
        change = locate(value, files)
        if not change:
            rejected += 1
        else:
            try:
                no_secret(change.new)
            except Error:
                rejected += 1
            else:
                changes.append(change)
    return changes, rejected


def replace(files, changes, selected):
    numbers = ids(selected, 32)
    if not numbers or max(numbers) > len(changes):
        raise Error("请选择能定位的修改。")
    groups = defaultdict(list)
    for n in numbers:
        edit = changes[n - 1]
        groups[edit.file].append(edit)
    result = dict(files)
    for path, group in groups.items():
        source = files[path]
        previous = len(source)
        for change in sorted(group, key=lambda c: c.start, reverse=True):
            end = change.start + len(change.old)
            if end > previous or source[change.start : end] != change.old:
                raise Error("修改区间重叠或原文已变化，请重新对比。", 409, "conflict")
            source = source[: change.start] + change.new + source[end:]
            previous = change.start
        result[path] = source
    return result


def extras(text, offered):
    cases, files, review = [], [], None
    for kind, value in structured(text):
        if kind == "case":
            stdin = value.get("input")
            expected = value.get("expected")
            if (
                isinstance(stdin, str)
                and len(stdin) <= 16384
                and (expected is None or isinstance(expected, str) and len(expected) <= 16384)
            ):
                cases.append({"input": stdin, "expected": expected})
        elif kind == "file":
            name, content = value.get("name"), value.get("content")
            if (
                isinstance(name, str)
                and isinstance(content, str)
                and re.fullmatch(r"(brute|gen|validate|check)\.(cpp|py)", name)
                and 0 < len(content) <= 48000
            ):
                files.append({"name": name, "content": content})
        elif kind == "review":
            fields = ("cause", "evidence", "next")
            if all(isinstance(value.get(k), str) and len(value[k]) <= 500 for k in fields):
                review = {k: value[k] for k in fields}
                pid = value.get("problem")
                review["problem"] = pid if isinstance(pid, str) and pid in offered else ""
    return {"cases": cases, "draftFiles": files, "review": review}
