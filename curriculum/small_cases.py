"""Small, independent classroom cross-checks used only by offline curriculum CI.

Most expected outputs deliberately use slow direct enumeration or a different
representation. These tasks are tiny enough to hand-check in a failing run.
Do not use these routines as learner submission checkers.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations, permutations, product
from math import gcd, lcm
from random import Random


def _row(items):
    return " ".join(map(str, items))


def _lines(items):
    return "\n".join(map(str, items))


def _table(rows):
    return _lines(_row(row) for row in rows)


def _yes(value):
    return "YES" if value else "NO"


def _subsets(items):
    for size in range(len(items) + 1):
        yield from combinations(items, size)


def _implementation(rng):
    n = rng.randint(3, 17)
    values = [rng.randint(-1000000000, 1000000000) or 1 for _ in range(n)]
    values[n // 2] = 0
    yield "positive-days", f"{n}\n{_row(values)}", sum(x > 0 for x in values)
    yield (
        "stop-signal",
        _row(values),
        _row([sum(x > 0 for x in values[: n // 2]), sum(x < 0 for x in values[: n // 2])]),
    )
    rows = [(rng.randint(1, 8), rng.randint(1, 8)) for _ in values]
    yield "finish-line", _table(rows), sum(a <= b for a, b in rows)
    positions = list(range(1, n + 1))
    rng.shuffle(positions)
    for task, sequence in (("seat-values", values), ("mirror-shelf", values[::-1])):
        data = f"{n} {n}\n{_row(values)}\n{_lines(positions)}"
        yield task, data, _lines(sequence[i - 1] for i in positions)
    cut = rng.randrange(n + 1)
    deck = [abs(x) for x in values]
    rotated = deck[cut:] + deck[:cut]
    yield (
        "cut-deck",
        f"{n} {cut} {n}\n{_row(deck)}\n{_lines(positions)}",
        _lines(rotated[i - 1] for i in positions),
    )

    a, b = rng.randint(10**8, 10**9), rng.randint(10**8, 10**9)
    yield "poster-area", f"{a} {b}", a * b
    entries = [(rng.randint(-(10**6), 10**6), rng.randint(0, 10**6)) for _ in values]
    yield "supply-bill", f"{n}\n{_table(entries)}", sum(x * v for x, v in entries)
    heights = [rng.randint(-(10**6), 10**6) for _ in values]
    yield (
        "altitude-energy",
        f"{n}\n{_row(heights)}",
        sum((heights[i] - heights[i - 1]) ** 2 for i in range(1, n)),
    )
    scores = [rng.randint(-(10**9), 10**9) for _ in range(4)]
    yield "quarter-scores", _row(scores), f"{sum(scores) / 4:.2f}"
    b, d = rng.randint(1, 10**9), rng.randint(1, 10**9)
    a, c = rng.randint(0, b), rng.randint(0, d)
    diff = Fraction(a, b) - Fraction(c, d)
    yield "ratio-order", f"{a} {b} {c} {d}", "A" if diff > 0 else "B" if diff < 0 else "E"
    price, size = rng.randint(0, 10**18), rng.randint(1, 10**9)
    yield "rounded-rate", f"{price} {size}", (2 * price + size) // (2 * size)

    cap = rng.randint(1, 50)
    delta = [rng.randint(-cap, cap) for _ in range(n)]
    level = 0
    for move in delta:
        level = sorted([0, cap, level + move])[1]
    yield "water-tank", f"{n} {cap}\n{_row(delta)}", level
    a, b = rng.randint(0, 30), rng.randint(0, 30)
    total = a + b
    moves = [(rng.choice("AB"), rng.randint(0, 20)) for _ in range(n)]
    data = f"{a} {b} {n}\n{_table(moves)}"
    for side, amount in moves:
        a = max(0, a - amount) if side == "A" else min(total, a + amount)
    yield "exchange-bins", data, f"{a} {total - a}"
    triples = [(rng.randint(-20, 20), rng.randint(-10, 0), rng.randint(0, 10)) for _ in range(n)]
    fixed = [sorted(row)[1] for row in triples]
    edited = sum(not left <= x <= right for x, left, right in triples)
    yield "calibration", f"{n}\n{_table(triples)}", f"{edited} {sum(fixed)}"

    people = [rng.randint(0, 7) for _ in range(n)]
    queries = [rng.randint(0, 10) for _ in people]
    yield (
        "visitor-counts",
        f"{n} {n}\n{_row(people)}\n{_lines(queries)}",
        _lines([*(people.count(x) for x in queries), len(set(people))]),
    )
    events = [(rng.choice("+-"), rng.randint(0, 6)) for _ in people]
    active, answers = [], []
    for op, x in events:
        if op == "+" and x not in active:
            active.append(x)
        if op == "-" and x in active:
            active.remove(x)
        answers.append(min(active, default=-1))
    yield "active-cards", f"{n}\n{_table(events)}", _lines(answers)
    seats = rng.sample(range(1, 30), n)
    thresholds = [rng.randint(1, 30) for _ in range(2 * n)]
    data = f"{n} {2 * n}\n{_row(seats)}\n{_lines(thresholds)}"
    answers = []
    for limit in thresholds:
        chosen = min((x for x in seats if x >= limit), default=-1)
        if chosen >= 0:
            seats.remove(chosen)
        answers.append(chosen)
    yield "open-seat", data, _lines(answers)
    batches = [[rng.randint(0, 4) for _ in range(rng.randint(1, 10))] for _ in range(5)]
    data = _lines([len(batches), *(f"{len(row)} {_row(row)}" for row in batches)])
    yield "batch-colors", data, _lines(len(set(row)) for row in batches)
    yield (
        "rain-streak",
        data,
        _lines(max(map(len, "".join(map(str, row)).split("0"))) for row in batches),
    )
    nights = [[x - 3 for x in row] for row in batches]
    data = _lines([len(nights), *(f"{len(row)} {_row(row)}" for row in nights)])
    yield "night-peaks", data, _lines(f"{max(row)} {row.count(max(row))}" for row in nights)


def _basic(rng):
    n = rng.randint(3, 8)
    p, steps = rng.randint(1, n), rng.randint(0, 60)
    cycle = list(range(1, n + 1)) + list(range(n - 1, 1, -1))
    yield "hallway", f"{n} {p} {steps}", cycle[(p - 1 + steps) % len(cycle)]
    boxes = [rng.randint(0, 30) for _ in range(3)]
    data = f"{_row(boxes)} {steps}"
    for _ in range(steps):
        boxes = [(boxes[i] + 1) // 2 + boxes[i - 1] // 2 for i in range(3)]
    yield "message-cycle", data, _row(boxes)
    commands = "".join(rng.choice("LRFF") for _ in range(20))
    direction, pos = 1j, 0j
    for ch in commands:
        if ch == "F":
            pos += direction
        else:
            direction *= 1j if ch == "L" else -1j
    yield "compass", commands, f"{int(pos.real)} {int(pos.imag)}"

    nums = [rng.randint(0, 9) for _ in range(n)]
    total = rng.randint(2, 16)
    data = f"{n} {total}\n{_row(nums)}"
    pairs = sum(sum(pair) == total for pair in combinations(nums, 2))
    yield "pair-cards", data, pairs
    yield "symmetric-badges", data, pairs
    yield (
        "exact-load",
        f"{n} {total}\n{_row(sorted(x + 1 for x in nums))}",
        _yes(any(a + b + 2 == total for a, b in combinations(nums, 2))),
    )
    m, perimeter = rng.randint(2, 7), rng.randint(2, 28)
    count = sum(
        2 * (right - left + bottom - top) == perimeter
        for left, right in combinations(range(m + 1), 2)
        for top, bottom in combinations(range(n + 1), 2)
    )
    yield "tile-frames", f"{n} {m} {perimeter}", count
    yield "podium", f"{n} {total}", sum(sum(t) == total for t in combinations(range(1, n + 1), 3))
    order = sorted(range(1, n + 1), key=lambda i: -nums[i - 1])
    data = f"{n}\n{_row(nums)}"
    yield "ranking", data, _lines(order)
    yield "station-gap", data, min(abs(x - y) for x, y in combinations(nums, 2))
    yield "common-stop", data, min(sum(abs(x - a) for a in nums) for x in nums)

    queries = list(product(range(1, n + 1), repeat=2))
    answers = [sum((nums + nums)[s - 1 : s - 1 + k]) for s, k in queries]
    yield "ring", f"{n} {len(queries)}\n{_row(nums)}\n{_table(queries)}", _lines(answers)
    intervals = [sorted((rng.randint(1, n), rng.randint(1, n))) for _ in range(m)]
    ops = [(a, b, rng.randint(-5, 8)) for a, b in intervals]
    counts = [sum(a <= i <= b for a, b in intervals) for i in range(1, n + 1)]
    yield (
        "patrol-overlap",
        f"{n} {m}\n{_table(intervals)}",
        f"{max(counts)} {counts.index(max(counts)) + 1}",
    )
    answer = [sum(value for a, b, value in ops if a <= i <= b) for i in range(1, n + 1)]
    yield "light-levels", f"{n} {m}\n{_table(ops)}", _lines(answer)
    batches = [sorted((rng.randint(1, m), rng.randint(1, m))) for _ in range(n)]
    answer = [0] * n
    for first, last in batches:
        for a, b, value in ops[first - 1 : last]:
            for i in range(a - 1, b):
                answer[i] += value
    yield "shift-batches", f"{n} {m} {n}\n{_table(ops)}\n{_table(batches)}", _lines(answer)
    a, b = ["".join(rng.choice("abcd") for _ in range(size)) for size in (n, m)]
    yield "anagram", f"{a}\n{b}", len(a) + len(b) - 2 * sum((Counter(a) & Counter(b)).values())
    slots = [sorted(rng.sample(range(12), 2)) for _ in range(n)]
    answer = max(
        len(selected)
        for selected in _subsets(slots)
        if all(a[1] <= b[0] or b[1] <= a[0] for a, b in combinations(selected, 2))
    )
    yield "meetings", f"{n}\n{_table(slots)}", answer
    answer = min(
        len(points)
        for points in _subsets(range(1, n + 1))
        if all(any(left <= t <= right for t in points) for left, right in intervals)
    )
    yield "photo-times", f"{m}\n{_table(intervals)}", answer
    route = sorted(rng.sample(range(1, 15), n))
    distance = rng.randint(2, 8)
    candidates = []
    for stops in _subsets(route):
        path = (0, *stops, 15)
        if all(path[i] - path[i - 1] <= distance for i in range(1, len(path))):
            candidates.append(len(stops))
    yield "fuel-stops", f"15 {distance} {n}\n{_lines(route)}", min(candidates, default=-1)
    red, blue = sorted(nums), sorted(rng.randint(0, 10) for _ in range(m))
    data = f"{n} {m}\n{_row(red)}\n{_row(blue)}"
    yield "common-parts", data, sum((Counter(red) & Counter(blue)).values())
    yield "earlier", data, sum(a < b for a in red for b in blue)

    chunks = [nums[i:j] for i in range(n) for j in range(i + 1, n + 1)]
    data = f"{n} {total}\n{_row(nums)}"
    yield "budget-walk", data, max((len(chunk) for chunk in chunks if sum(chunk) <= total), default=0)
    yield "urgent-shift", data, min((len(chunk) for chunk in chunks if sum(chunk) >= total), default=-1)
    kinds = rng.randrange(n + 1)
    colors = [rng.randint(1, n) for _ in range(n)]
    sizes = [j - i for i in range(n) for j in range(i + 1, n + 1) if len(set(colors[i:j])) <= kinds]
    yield "limited-kinds", f"{n} {kinds}\n{_row(colors)}", max(sizes, default=0)
    yield (
        "dense-ranks",
        f"{n}\n{_row(nums)}",
        _lines(1 + sum(other < x for other in set(nums)) for x in nums),
    )
    deliveries = [(x, rng.randint(1, 6)) for x in nums]
    queries = [sorted(rng.sample(range(0, 13), 2)) for _ in range(m)]
    answer = [sum(v for x, v in deliveries if a <= x <= b) for a, b in queries]
    yield "sparse-ledger", f"{n} {m}\n{_table(deliveries)}\n{_table(queries)}", _lines(answer)
    covered = set()
    for a, b in slots:
        covered.update(range(a, b))
    yield "paint-length", f"{n}\n{_table(slots)}", len(covered)
    switches = [(rng.randint(1, 3), rng.choice((0, 1, 5, 39, 58, 59))) for _ in range(20)]
    lit = set()
    for op, i in switches:
        if op == 1:
            lit.add(i)
        elif op == 2 or i in lit:
            lit.discard(i)
        else:
            lit.add(i)
    yield "switches", f"20\n{_table(switches)}", sum(2**i for i in lit)
    yield "pick-parcels", data, sum(sum(items) == total for items in _subsets(nums))
    labels = rng.sample(range(100), n)
    tickets = labels + labels[1:]
    rng.shuffle(tickets)
    yield "unpaired-ticket", f"{len(tickets)}\n{_row(tickets)}", labels[0]


def _small_prime(x):
    return x >= 2 and all(x % d for d in range(2, x))


def _math(rng):
    a, b = rng.randint(1, 99), rng.randint(1, 22)
    yield "pack-boxes", f"{a} {b}", (a + b - 1) // b
    right = a + rng.randint(0, 60)
    yield "bell-times", f"{a} {right} {b}", sum(not x % b for x in range(a, right + 1))
    ratios = [(rng.randint(-100, 100), rng.randint(1, 20)) for _ in range(12)]
    yield "low-temperature", f"12\n{_table(ratios)}", _lines(x // d for x, d in ratios)
    nums = [rng.randint(0, 40) for _ in range(15)]
    data = f"{len(nums)}\n{_row(nums)}"
    yield "prime-check", f"{len(nums)}\n{_lines(nums)}", _lines(_yes(_small_prime(x)) for x in nums)
    yield "prime-pairs", data, sum(_small_prime(x + y) for x, y in combinations(nums, 2))
    primes = [x for x in range(a, right + 1) if _small_prime(x)]
    yield "prime-window", f"{a} {right}", f"{len(primes)} {min(primes, default=-1)}"

    length = gcd(a, b)
    yield "equal-strips", f"{a} {b}", f"{length} {(a + b) // length}"
    yield "aligned-lamps", f"{a} {b}", lcm(a, b)
    lamps = sorted(rng.sample(range(-20, 20), 5))
    distance = lamps[-1] - lamps[0]
    largest = max(k for k in range(1, distance + 1) if all((x - lamps[0]) % k == 0 for x in lamps))
    yield "uniform-markers", f"5\n{_row(lamps)}", distance // largest + 1 - len(lamps)
    p, k = rng.randint(1, b), rng.randint(-200, 200)
    yield "wheel", f"{b} {p} {k}", (p + k - 1) % b + 1
    number = "".join(str(rng.randrange(10)) for _ in range(80))
    yield "serial", f"{b}\n{number}", int(number) % b
    intervals = [sum(nums[i:j]) for i in range(len(nums)) for j in range(i + 1, len(nums) + 1)]
    yield "whole-weeks", f"{len(nums)} {b}\n{_row(nums)}", sum(total % b == 0 for total in intervals)
    groups = [rng.randint(1, 5) for _ in range(15)]
    yield "cross-group", f"15\n{_row(groups)}", sum(x != y for x, y in combinations(groups, 2))
    yield "all-journeys", data, sum(intervals)
    cameras = "".join(rng.choice("ABC") for _ in range(20))
    yield (
        "camera-triples",
        cameras,
        sum("".join(triple) == "ABC" for triple in combinations(cameras, 3)),
    )
    pattern = "".join(rng.choice("ABC") for _ in range(2))
    yield (
        "stencil",
        f"{cameras}\n{pattern}",
        sum(cameras.startswith(pattern, i) for i in range(len(cameras))),
    )
    text = "".join(rng.choice("abc  ") for _ in range(13))
    query = pattern.lower()
    yield "subsequence", f"{text}\n{query}", _yes(tuple(query) in combinations(text, len(query)))
    yield "word-length", text, max(text.split(), key=len, default="EMPTY")
    values = rng.sample(range(1, 9), 4)
    target = rng.randrange(15)
    count = sum(
        sum(x * y for x, y in zip(values, counts, strict=True)) == target
        for counts in product(*(range(target // v + 1) for v in values))
    )
    yield "postage", f"4 {target}\n{_row(values)}", count


def _containers(rng):
    chars = "".join(rng.choice("([])") for _ in range(12))
    reduced = chars
    for _ in range(len(chars)):
        reduced = reduced.replace("()", "").replace("[]", "")
    yield "brackets", chars, _yes(not reduced)
    keys = "".join(rng.choice("abc##") for _ in range(15))
    # From right to left, a pending erase removes the next original character.
    undo, kept = 0, ""
    for ch in keys[::-1]:
        if ch == "#":
            undo += 1
        elif undo:
            undo -= 1
        else:
            kept = ch + kept
    yield "undo-line", keys, kept or "EMPTY"
    text = "".join(rng.choice("abc") for _ in range(18))
    reduced = text
    for _ in range(len(text)):
        for ch in "abc":
            reduced = reduced.replace(ch * 2, "")
    yield "erase-neighbors", text, reduced or "EMPTY"

    n = rng.randint(3, 7)
    pages = [rng.randint(1, 10) for _ in range(n)]
    yield (
        "print-turns",
        f"{n}\n{_row(pages)}",
        _lines(sorted(range(1, n + 1), key=lambda j: (pages[j - 1], j))),
    )
    width = rng.randint(0, 4)
    times = sorted(rng.randint(0, 12) for _ in range(n))
    counts = [sum(x >= t - width for x in times[: i + 1]) for i, t in enumerate(times)]
    yield "recent-log", f"{n} {width}\n{_row(times)}", _lines(counts)
    arrivals, order, waiting, preferred = [], [], [], "A"
    for i in range(15):
        event = rng.choice("ABGG") if i < 14 else "G"
        if event == "G":
            arrivals.append(event)
            if waiting:
                j = next((pos for pos, item in enumerate(waiting) if item[0] == preferred), 0)
                side, member = waiting.pop(j)
                order.append(member)
                preferred = "B" if side == "A" else "A"
            else:
                order.append(0)
        else:
            arrivals.append(f"{event} {i + 1}")
            waiting.append((event, i + 1))
    yield "two-lines", f"15\n{_lines(arrivals)}", _lines(order)
    number = rng.randint(0, 10**18)
    yield "digit-sum", str(number), sum(map(int, str(number)))
    yield "fold-maximum", f"{n}\n{_row(pages)}", f"{max(pages)} {pages.count(max(pages))}"
    level = rng.randint(1, 10)
    msg = ""
    for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[:level]:
        msg = msg + ch + msg
    pos = rng.randint(1, len(msg))
    yield "folded-message", f"{level} {pos}", msg[pos - 1]
    chosen = rng.randint(1, n)
    target = rng.randint(1, 35)
    sums = [sum(selected) for selected in combinations(pages, chosen)]
    yield "fixed-picks", f"{n} {chosen} {target}\n{_row(pages)}", sums.count(target)
    yield "prime-council", f"{n} {chosen}\n{_row(pages)}", sum(map(_small_prime, sums))
    arrangements = sum(
        all(abs(seq[i] - seq[i - 1]) > 1 for i in range(1, n)) for seq in permutations(range(1, n + 1))
    )
    yield "no-neighbors", str(n), arrangements


def _groups(nodes, edges):
    """Small undirected connectivity oracle by transitive closure of set unions."""
    components = [{u} for u in nodes]
    for a, b in edges:
        connected = [group for group in components if a in group or b in group]
        components = [group for group in components if group not in connected]
        components.append(set().union(*connected))
    return components


def _grid_edges(points):
    return [(u, v) for u, v in combinations(points, 2) if abs(u[0] - v[0]) + abs(u[1] - v[1]) == 1]


def _distances(nodes, edges, starts):
    """Independent repeated relaxation, for tiny cases with nonnegative costs."""
    inf = float("inf")
    d = {u: 0 if u in starts else inf for u in nodes}
    for _ in nodes:
        for a, b, w in edges:
            d[b] = min(d[b], d[a] + w)
    return {u: (-1 if value == inf else value) for u, value in d.items()}


def _graph(rng):
    n = rng.randint(3, 7)
    nodes = list(range(1, n + 1))
    root = rng.choice(nodes)
    pairs = [(rng.choice(nodes), rng.choice(nodes)) for _ in range(15)]
    degrees = [(sum(a == u for a, b in pairs), sum(b == u for a, b in pairs)) for u in nodes]
    data = f"{n} {len(pairs)}\n{_table(pairs)}"
    yield "departures", data, _table(degrees)
    receiver = next(
        (u for u in nodes if all((v, u) in pairs and (u, v) not in pairs for v in nodes if u != v)), -1
    )
    yield "receiver", data, receiver
    unique = sorted(set(pairs))
    reachable = {b for a, b in pairs if (root, a) in pairs}
    yield "second-stop", f"{n} {len(unique)} {root}\n{_table(unique)}", len(reachable)
    components = _groups(nodes, pairs[:5])
    yield "islands", f"{n} 5\n{_table(pairs[:5])}", f"{len(components)} {max(map(len, components))}"
    edges = []
    instructions, connected = [], []
    for i, (a, b) in enumerate(pairs):
        if i % 2:
            instructions.append((1, a, b))
            edges.append((a, b))
        else:
            instructions.append((2, a, b))
            connected.append(_yes(any({a, b} <= group for group in _groups(nodes, edges))))
    yield "join-query", f"{n} {len(instructions)}\n{_table(instructions)}", _lines(connected)
    roads = [(a, b, rng.randint(1, 9)) for a, b in pairs]
    day = next(
        (d for d in range(1, 10) if len(_groups(nodes, [(a, b) for a, b, w in roads if w <= d])) == 1),
        -1,
    )
    yield "road-time", f"{n} {len(roads)}\n{_table(roads)}", day
    links = [rng.sample(nodes, 2) for _ in range(10)]
    counts = [
        sum(len(c) * (len(c) - 1) // 2 for c in _groups(nodes, links[:i]))
        for i in range(1, len(links) + 1)
    ]
    yield "connected-pairs", f"{n} {len(links)}\n{_table(links)}", _lines(counts)
    starts = rng.sample(nodes, 2)
    trips = [(u, v, w) for a, b, w in roads for u, v in ((a, b), (b, a))]
    shortest = _distances(nodes, trips, starts)
    yield (
        "dispatch",
        f"{n} {len(roads)} 2\n{_row(starts)}\n{_table(roads)}",
        _lines(shortest[u] for u in nodes),
    )

    # Generate an actual tree, then permute vertices and edges. Use endpoint
    # relaxation plus an identity on path lengths, not a rooted-tree traversal.
    labels = rng.sample(nodes, n)
    tree = [(labels[i], rng.choice(labels[:i])) for i in range(1, n)]
    rng.shuffle(tree)
    bidir = [(u, v, 1) for a, b in tree for u, v in ((a, b), (b, a))]
    d = {u: _distances(nodes, bidir, [u]) for u in nodes}
    depth = list(d[root].values())
    data = f"{n} {root}\n{_table(tree)}"
    yield "tallest-level", data, f"{max(depth)} {depth.count(max(depth))}"
    costs = [rng.randint(-10, 10) for _ in nodes]
    fees = [sum(costs[m - 1] for m in nodes if d[root][m] + d[m][u] == d[root][u]) for u in nodes]
    yield "root-fees", f"{n} {n} {root}\n{_row(costs)}\n{_table(tree)}\n{_lines(nodes)}", _lines(fees)
    chambers = rng.sample(list(combinations(nodes, 2)), n)
    simple = 0
    for k in range(n - 1):
        for order in permutations(nodes[1:-1], k):
            path = (1, *order, n)
            if all(tuple(sorted((path[i - 1], path[i]))) in chambers for i in range(1, len(path))):
                simple += 1
    yield "small-maze", f"{n} {len(chambers)}\n{_table(chambers)}", simple

    cells = list(product(range(4), repeat=2))
    points = rng.sample(cells, rng.randint(3, 14))
    islands = _groups(points, _grid_edges(points))
    picture = _lines("".join("#" if (i, j) in points else "." for j in range(4)) for i in range(4))
    yield "ink", f"4 4\n{picture}", max(map(len, islands))
    legend = {u: "." for u in points}
    legend[points[0]] = "S"
    legend[points[1]] = legend[points[2]] = "E"
    picture = _lines("".join(legend.get((i, j), "#") for j in range(4)) for i in range(4))
    edges = [(u, v, 1) for a, b in _grid_edges(points) for u, v in ((a, b), (b, a))]
    lengths = _distances(points, edges, [points[0]])
    yield (
        "escape",
        f"4 4\n{picture}",
        min((lengths[e] for e in points[1:3] if lengths[e] >= 0), default=-1),
    )
    limit = rng.randint(3, 30)
    x, y = rng.randint(0, limit), rng.randint(0, limit)
    edges = [(u, v, 1) for u in range(limit + 1) for v in (u - 1, u * 2) if 0 <= v <= limit]
    yield "number-panel", f"{limit} {x} {y}", _distances(range(limit + 1), edges, [x])[y]


def small_fixtures():
    result = defaultdict(list)
    for group in (_implementation, _basic, _math, _containers, _graph):
        for index in range(10):
            rng = Random(f"course-small-v1-{group.__name__}-{index}")
            for task, data, expected in group(rng):
                result[task].append(
                    {
                        "name": f"{group.__name__}-{index}",
                        "input": data + "\n",
                        "expected": f"{expected}\n",
                    }
                )
    return dict(result)
