"""Offline regression cases for the bundled textbook only.

Generate tiny inputs independently of the GNU++17 implementation. These are
not course tests, are not downloaded by the browser and are never generated
from user data. A separate fixture is used for deliberate large-size checks.
"""

from itertools import combinations, product
from random import Random


def _line(values):
    return " ".join(map(str, values))


def _fixture(name, data, expected):
    return {"name": name, "input": data + "\n", "expected": expected + "\n"}


def _ranges(task):
    """Pack 1092 tiny arrays into a single legal multi-query task.

    A low sentinel before each block prevents artificial cooling on entry.
    Endpoints never cross a block. The incorrect formula therefore produces
    exactly the original 4647 mismatches, even in this packed representation.
    """
    values, queries, answers = [], [], []
    for size in range(1, 7):
        for block in product((-1, 0, 1), repeat=size):
            values.append(-1)
            start = len(values) + 1
            values.extend(block)
            for left in range(size):
                for right in range(left, size):
                    part = block[left : right + 1]
                    pairs = list(zip(part[:-1], part[1:], strict=True))
                    if task == "cooling":
                        answer = sum(b < a for a, b in pairs)
                    elif task == "segments":
                        answer = 1 + sum(b != a for a, b in pairs)
                    elif task == "library":
                        answer = sum(part)
                    elif task == "weighted":
                        answer = sum(i * x for i, x in enumerate(part, 1))
                    elif task == "trail":
                        answer = sum(max(0, b - a) for a, b in pairs)
                    else:
                        raise ValueError(task)
                    queries.append(f"{start + left} {start + right}")
                    answers.append(str(answer))
    if task == "segments":
        row = "".join("ABC"[value + 1] for value in values)
    else:
        row = _line(values)
    return _fixture(
        "穷举 19956 个区间",
        "\n".join([f"{len(values)} {len(queries)}", row, *queries]),
        "\n".join(answers),
    )


def _bounds(task, rng):
    for i in range(15):
        values = sorted(rng.randint(0, 8) for _ in range(i + 1))
        queries, answers = [], []
        if task == "price-window":
            for left in range(11):
                for right in range(left, 11):
                    queries.append(f"{left} {right}")
                    answers.append(str(sum(left <= x <= right for x in values)))
        elif task == "shelves":
            values[0] = 1
            for box, count in enumerate(values, 1):
                for page in range(1, count + 1):
                    queries.append(str(len(queries) + 1))
                    answers.append(f"{box} {page}")
        else:
            if task == "nearest":
                values = sorted(set(values))
            for target in range(11):
                if task == "first-ge":
                    answer = min((j for j, x in enumerate(values, 1) if x >= target), default=0)
                elif task == "last-le":
                    answer = max((j for j, x in enumerate(values, 1) if x <= target), default=0)
                elif task == "nearest":
                    answer = min(values, key=lambda x: (abs(x - target), x))
                else:
                    raise ValueError(task)
                queries.append(str(target))
                answers.append(str(answer))
        yield _fixture(
            f"扫描对照 {i}",
            "\n".join([f"{len(values)} {len(queries)}", _line(values), *queries]),
            "\n".join(answers),
        )


def _optimization(task, rng):
    for check in range(28):
        n = rng.randint(2, 8)
        values = [rng.randint(1, 12) for _ in range(n)]
        if task == "shipping":
            target = rng.randint(1, n)
            # Exhaust all legal contiguous partitions, not a greedy pass.
            answer = sum(values)
            for count in range(target):
                for cuts in combinations(range(1, n), count):
                    endpoints = (0, *cuts, n)
                    peak = max(
                        sum(values[a:b]) for a, b in zip(endpoints[:-1], endpoints[1:], strict=True)
                    )
                    answer = min(peak, answer)
        elif task == "spacing":
            target = rng.randint(2, n)
            values = rng.sample(range(25), n)
            answer = max(
                min(abs(a - b) for a, b in combinations(picked, 2))
                for picked in combinations(values, target)
            )
        elif task == "printers":
            target = rng.randint(1, 15)
            events = sorted(period * k for period in values for k in range(1, target + 1))
            answer = events[target - 1]
        elif task == "splitting":
            target = rng.randint(0, 14)
            # DP over how many cuts belong to each original container.
            best = [0] * (target + 1)
            for size in values:
                updated = []
                for budget in range(target + 1):
                    updated.append(
                        min(
                            max(best[budget - cuts], (size + cuts) // (cuts + 1))
                            for cuts in range(min(size, budget + 1))
                        )
                    )
                best = updated
            answer = best[target]
        elif task == "cord":
            target = rng.randint(1, sum(values) + 3)
            answer = 0
            for length in range(1, max(values) + 1):
                pieces = 0
                for available in values:
                    while available >= length:
                        available -= length
                        pieces += 1
                if pieces >= target:
                    answer = length
        else:
            raise ValueError(task)
        yield _fixture(f"独立最优化 {check}", f"{n} {target}\n{_line(values)}", str(answer))


def _dp(task, rng):
    for check in range(18):
        n = rng.randint(1, 8)
        values = [rng.randint(1, 8) for _ in range(n)]
        limit = rng.randint(1, 12)
        if task in {"rest-days", "best-spell", "value-garden"}:
            if task != "value-garden":
                values = [rng.randint(-8, 8) for _ in range(n)]
            data = f"{n}\n{_line(values)}"
            if task == "best-spell":
                answer = max(sum(values[i:j]) for i in range(n) for j in range(i + 1, n + 1))
            else:
                answer = 0
                for mask in range(2**n):
                    selected = [i for i in range(n) if mask & (1 << i)]
                    forbidden = selected if task == "rest-days" else [values[i] for i in selected]
                    if all(abs(a - b) != 1 for a, b in combinations(forbidden, 2)):
                        answer = max(answer, sum(values[i] for i in selected))
        elif task in {"field-bag", "free-space", "lightest-team"}:
            weights = [rng.randint(1, 7) for _ in range(n)]
            if task == "field-bag":
                data = "\n".join(
                    [f"{n} {limit}", *(f"{w} {v}" for w, v in zip(weights, values, strict=True))]
                )
                answer = 0
            else:
                data = f"{n} {limit}\n{_line(weights)}"
                answer = limit if task == "free-space" else n + 1
            for mask in range(2**n):
                selected = [i for i in range(n) if mask & (1 << i)]
                size = sum(weights[i] for i in selected)
                if task == "field-bag" and size <= limit:
                    answer = max(answer, sum(values[i] for i in selected))
                elif task == "free-space" and size <= limit:
                    answer = min(answer, limit - size)
                elif task == "lightest-team" and size == limit:
                    answer = min(answer, len(selected))
            if task == "lightest-team" and answer == n + 1:
                answer = -1
        elif task in {"repeating-kits", "exact-panels"}:
            n = min(n, 4)
            costs = [rng.randint(1, 7) for _ in range(n)]
            if task == "repeating-kits":
                data = "\n".join([f"{n} {limit}", *(f"{costs[i]} {values[i]}" for i in range(n))])
                answer = 0
            else:
                data = f"{n} {limit}\n{_line(costs)}"
                answer = -1
            for counts in product(*(range(0, limit // c + 1) for c in costs)):
                total = sum(c * m for c, m in zip(costs, counts, strict=True))
                if task == "repeating-kits" and total <= limit:
                    answer = max(answer, sum(values[i] * counts[i] for i in range(n)))
                elif task == "exact-panels" and total == limit:
                    answer = max(answer, sum(counts))
        else:
            raise ValueError(task)
        yield _fixture(f"枚举所有选择 {check}", data, str(answer))


def _shortest(task, rng):
    for check in range(12):
        n = rng.randint(1, 8)
        m = rng.randint(0, n * n)
        source = rng.randrange(n)
        budget = rng.randint(0, 8)
        header = f"{n} {m} {source + 1}" + (f" {budget}" if task == "to-hub" else "")
        edges = [header]
        # Floyd-Warshall on tiny directed graphs for independent all-pairs answers.
        inf = 10**9
        distance = [[0 if i == j else inf for j in range(n)] for i in range(n)]
        for _ in range(m):
            a, b = rng.randrange(n), rng.randrange(n)
            w = 1 if task == "station-hops" else rng.randint(0, 6)
            edges.append(f"{a + 1} {b + 1}" + ("" if task == "station-hops" else f" {w}"))
            distance[a][b] = min(distance[a][b], w)
        for k in range(n):
            for i in range(n):
                for j in range(n):
                    distance[i][j] = min(distance[i][j], distance[i][k] + distance[k][j])
        if task == "to-hub":
            answer = str(sum(row[source] <= budget for row in distance))
        else:
            answer = "\n".join(str(d if d < inf else -1) for d in distance[source])
        yield _fixture(f"全点对核对 {check}", "\n".join(edges), answer)


def _scale(task):
    """A few large legal inputs. These never enter the learner-facing database."""
    if task == "library":
        n = 200000
        yield _fixture(
            "20 万项，20 万问",
            f"{n} {n}\n" + _line([10**9] * n) + "\n" + "\n".join([f"1 {n}"] * n),
            "\n".join([str(n * 10**9)] * n),
        )
    elif task == "cooling":
        n = 200000
        yield _fixture(
            "交替高低",
            f"{n} 3\n" + _line([1, 0] * (n // 2)) + f"\n1 {n}\n2 {n}\n{n} {n}",
            "100000\n99999\n0",
        )
    elif task == "subtree":
        n = 200000
        yield _fixture(
            "20 万节点长链",
            "\n".join([f"{n} 1", *(f"{i} {i + 1}" for i in range(1, n))]),
            "\n".join(str(i) for i in range(n, 0, -1)),
        )
    elif task == "color-pairs":
        n = 200000
        yield _fixture("同色计数极值", f"{n}\n" + _line([2] * n), str(n * (n - 1) // 2))
    elif task == "shipping":
        n = 200000
        yield _fixture("单车最大总和", f"{n} 1\n" + _line([10**9] * n), str(n * 10**9))
    elif task == "weighted":
        n = 200000
        yield _fixture(
            "大权重",
            f"{n} 2\n" + _line([10**6] * n) + f"\n1 {n}\n{n} {n}",
            f"{10**6 * n * (n + 1) // 2}\n1000000",
        )


def fixtures(task):
    """Deterministic by exercise ID. Adding a different exercise does not change this stream."""
    rng = Random("codebench-material-v1-" + task)
    if task in {"library", "cooling", "segments", "weighted", "trail"}:
        yield _ranges(task)
    elif task in {"first-ge", "last-le", "price-window", "shelves", "nearest"}:
        yield from _bounds(task, rng)
    elif task in {"shipping", "cord", "printers", "spacing", "splitting"}:
        yield from _optimization(task, rng)
    elif task in {
        "rest-days",
        "best-spell",
        "value-garden",
        "field-bag",
        "free-space",
        "lightest-team",
        "repeating-kits",
        "exact-panels",
    }:
        yield from _dp(task, rng)
    elif task in {"fare", "to-hub", "station-hops"}:
        yield from _shortest(task, rng)
    yield from _scale(task)
