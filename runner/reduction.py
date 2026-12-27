"""Small, deterministic edits to candidate inputs. The validator remains authoritative."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Ranges:
    values: list[int]
    queries: list[tuple[int, int]]

    def encode(self):
        n, q = len(self.values), len(self.queries)
        return (
            f"{n} {q}\n"
            + " ".join(map(str, self.values))
            + "\n"
            + "".join(f"{left} {right}\n" for left, right in self.queries)
        )


def integer_list(data, limit=400002):
    parts = data.split(None, limit)
    if len(parts) > limit or any(not re.fullmatch(r"-?[0-9]{1,20}", value) for value in parts):
        return None
    return list(map(int, parts))


def parse_ranges(data):
    tokens = integer_list(data, 600002)
    if not tokens or len(tokens) < 5:
        return None
    n, q = tokens[:2]
    if not 1 <= n <= 200000 or not 1 <= q <= 200000 or len(tokens) != n + 2 * q + 2:
        return None
    queries = list(zip(tokens[2 + n :: 2], tokens[3 + n :: 2], strict=False))
    if any(not 1 <= left <= right <= n for left, right in queries):
        return None
    return Ranges(tokens[2 : n + 2], queries)


def _deletions(length):
    width = max(1, length // 2)
    while length > 1:
        for index in range(0, length, width):
            if index + width <= length:
                yield index, index + width
        if width == 1:
            return
        width = max(1, width // 2)


def _simplify(values):
    for i, value in enumerate(values):
        if value:
            reduced = [0]
            if abs(value) > 1:
                sign = -1 if value < 0 else 1
                reduced.extend([sign, sign * (abs(value) // 2)])
            for new in reduced:
                copy = values[:]
                copy[i] = new
                yield copy


def candidates(data, kind, divergent=0):
    if kind == "ranges":
        source = parse_ranges(data)
        if source is None:
            return
        values, queries = source.values, source.queries
        if len(queries) > 1:
            if 0 <= divergent < len(queries):
                yield Ranges(values, [queries[divergent]]).encode()
            for a, b in _deletions(len(queries)):
                yield Ranges(values, queries[:a] + queries[b:]).encode()
        if len(queries) == 1:
            left, right = queries[0]
            # For adjacent-pair bugs, retaining the element immediately before
            # the queried left endpoint often isolates the issue in one step.
            if left > 1 and (len(values) > 2 or right != left):
                yield Ranges(values[left - 2 : left], [(2, 2)]).encode()
            if left > 1 or right < len(values):
                yield Ranges(values[left - 1 : right], [(1, right - left + 1)]).encode()
        for a, b in _deletions(len(values)):
            mapped = []
            for left, right in queries:
                l2 = left if left <= a else max(a + 1, left - (b - a))
                r2 = right if right <= a else max(a, right - (b - a))
                if 1 <= l2 <= r2 <= len(values) - (b - a):
                    mapped.append((l2, r2))
            if mapped:
                yield Ranges(values[:a] + values[b:], mapped).encode()
        for reduced in _simplify(values):
            yield Ranges(reduced, queries).encode()
    elif kind == "array":
        values = integer_list(data)
        if values and values[0] == len(values) - 1:
            values = values[1:]
            for a, b in _deletions(len(values)):
                yield f"{len(values) - b + a}\n" + " ".join(map(str, values[:a] + values[b:])) + "\n"
            for reduced in _simplify(values):
                yield f"{len(values)}\n" + " ".join(map(str, reduced)) + "\n"
    elif kind in ("groups", "lines"):
        rows = data.replace("\r\n", "\n").replace("\r", "\n").split("\n", 200002)
        if len(rows) > 200002:
            return
        if rows and not rows[-1]:
            rows.pop()
        counted = kind == "groups"
        if counted:
            if not rows or rows[0].strip() != str(len(rows) - 1):
                return
            rows = rows[1:]
        for a, b in _deletions(len(rows)):
            kept = rows[:a] + rows[b:]
            yield (f"{len(kept)}\n" if counted else "") + "\n".join(kept) + "\n"
        for i, line in enumerate(rows):
            for match in re.finditer(r"(?<!\S)-?[0-9]{1,20}(?!\S)", line):
                if int(match[0]) != 0:
                    attempt = rows[:]
                    attempt[i] = line[: match.start()] + "0" + line[match.end() :]
                    yield (f"{len(rows)}\n" if counted else "") + "\n".join(attempt) + "\n"
