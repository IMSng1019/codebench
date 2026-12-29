"""Deterministic learning projections. No database, time, random or AI calls."""

from collections import Counter, defaultdict
from datetime import timedelta

from curriculum import LESSONS, PROBLEMS

GOALS = {
    "green": "独立解决绿题",
    "fundamentals": "夯实实现基础",
    "contests": "ICPC 从零实战",
    "advanced": "进阶算法",
}
CORE = {
    "modeling",
    "io",
    "complexity",
    "indices",
    "functions",
    "stl",
    "precision",
    "integers",
    "initialization",
    "simulation",
    "enumeration",
    "sorting",
}
DIMENSIONS = {
    "method": "识别方法",
    "explain": "解释依据",
    "implement": "写出实现",
    "boundary": "处理边界",
    "transfer": "迁移应用",
}
CAUSES = {
    "reading": "读题偏差",
    "idea": "思路",
    "proof": "证明",
    "monotonicity": "判定不单调",
    "right": "重复值右端点",
    "boundary": "边界",
    "adjacent": "相邻关系",
    "transform": "条件转计数",
    "complexity": "复杂度",
    "overflow": "整数溢出",
    "implementation": "实现失误",
    "initialization": "多测清空",
    "testing": "测试不足",
    "time": "机时分配",
    "other": "还不确定",
}
RESCUE = {
    "right": (
        "binary",
        "重复元素的右边界",
        "在 [1, 2, 2, 2, 5] 上手推最后一个不大于 2 的位置。写下循环结束时两侧各自满足什么。",
        "last-le",
    ),
    "monotonicity": (
        "monotonicity",
        "构造判定函数与真假表",
        "从左到右列出每个候选答案的真假。试着找到真、假、真交替出现的反例。",
        "ticket-hole",
    ),
    "proof": ("invariants", "先证明再优化", "写下每轮循环前都成立的条件，检查结束时能否推出结论。", ""),
    "overflow": (
        "integers",
        "先算范围，再选类型",
        "把 200000 和十亿相乘。赋值前的中间表达式是否已经溢出？",
        "supply-bill",
    ),
    "adjacent": (
        "prefix",
        "相邻变化归到哪一天",
        "区间 [4,5] 应该计算第 3 天到第 4 天的变化吗？只留一天再试。",
        "segments",
    ),
    "transform": ("counting", "把条件变成 0 和 1", "给每次满足要求的事件写 1，再手算累计次数。", ""),
    "reading": ("modeling", "从题意提炼约束", "分别圈出输入、输出、下标和量词，再手算最小输入。", ""),
    "complexity": (
        "complexity",
        "估算最坏工作量",
        "用最大规模给两层循环计数，标出反复计算的那一项。",
        "",
    ),
    "initialization": (
        "initialization",
        "隔离多组状态",
        "将大小两组数据按 A、B、A 排列，两次 A 的输出是否相同？",
        "",
    ),
    "testing": (
        "counterexample",
        "寻找区分两种写法的数据",
        "先取最小值，再试唯一元素、全相等和恰好到达阈值。",
        "",
    ),
    "time": ("icpc-2", "怎样把机时留给能推进的题", "写下剩余时间、下一步与止损条件。", ""),
    "boundary": (
        "indices",
        "验证端点和空区间",
        "画出只有一个元素的区间，标记合法下标，再逐项走一遍循环。",
        "",
    ),
    "implementation": (
        "debugging",
        "只追踪第一次偏差",
        "记录关键变量，在第一处与手算不一致的更新前检查下标和类型。",
        "",
    ),
    "idea": (
        "modeling",
        "从最小暴力开始",
        "拿掉一个约束，列出最小规模的所有候选，找出可复用的信息。",
        "",
    ),
}

DEFAULT_INTERVALS = (1, 3, 7, 14)
PASS = {"independent", "assisted"}
STARTERS = {
    "integers": "50000 × 50000，结果存进 long long 还可能出错吗？花几分钟看清乘法在哪一步溢出。",
    "indices": "从第 2 个座位数到第 4 个，代码里该从几开始？用四个数把左右端点理清楚。",
    "complexity": "20 万次查询，每次都从头扫一遍，来得及吗？先估一估，再决定要不要换做法。",
    "prefix": "图书馆每天有人借书，也有人还书。要查 20 万次区间净借出量，怎样才能不用每次都从头加？",
    "binary": "一排数里有三个重复的 2，怎样找到最左和最右的那个？先画出查找范围，再写代码试试。",
    "binary-answer": "按顺序装车，每辆车最少要能装多少？从试两个容量开始，看看哪些答案可以一起排除。",
}


def goal_ids(goal):
    if goal == "fundamentals":
        return [s for s in LESSONS if s in CORE]
    if goal == "contests":
        return [s for s in LESSONS if s.startswith("icpc-")]
    if goal == "advanced":
        return []
    return [s for s in LESSONS if not s.startswith("icpc-")]


def replay_schedule(records, intervals, postponed=None):
    """One state machine for due dates and entitlement to timed recall credit.

    A regular retry is useful practice. It cannot advance the independent review
    ladder. Preserve the due date which actually applied when the student worked.
    """
    schedule = {}
    recalls = {}
    for row in records:
        if row["status"] in ("paused", "interrupted", "skipped", "converted"):
            continue
        key = row["ref"]
        previous = schedule.get(key)
        if row["status"] not in PASS and row["rating"] != "forgot":
            continue
        ladder = row.get("intervals") or intervals
        stage = min(previous["stage"], len(ladder) - 1) if previous else 0
        was_due = previous["due"] if previous else None
        if was_due and row.get("not_before"):
            was_due = max(was_due, row["not_before"])
            previous["due"] = was_due
        if row["rating"] == "forgot" or row["status"] == "assisted":
            stage = max(0, stage - 1)
        elif previous:
            if row["mode"] != "independent" or not row["verified"] or row["date"] < was_due:
                continue
            recalls[row["id"]] = was_due
            stage = min(len(ladder) - 1, stage + 1)
        schedule[key] = {
            "ref": key,
            "attempt": row["id"],
            "date": row["date"],
            "due": row["date"] + timedelta(days=ladder[stage]),
            "stage": stage,
            "assisted": row["status"] != "independent",
            "skill": next(iter(row["skills"]), ""),
        }
    for key, item in schedule.items():
        if (postponed or {}).get(key):
            item["due"] = max(item["due"], postponed[key])
    return schedule, recalls


def due_dates(records, intervals, today, postponed=None):
    schedule, _ = replay_schedule(records, intervals, postponed)
    for item in schedule.values():
        item["ready"] = item["due"] <= today
    return dict(sorted(schedule.items(), key=lambda i: (i[1]["due"], i[0])))


def novel_transfer(record):
    return bool(
        record["verified"]
        and record["status"] == "independent"
        and record.get("novel", False)
        and PROBLEMS.get(record["ref"], {}).get("independent")
    )


def project(
    records, checks, manual, visits, today, intervals=DEFAULT_INTERVALS, postponed=None, *, marks=None
):
    dates = due_dates(records, intervals, today, postponed)
    by_skill = defaultdict(list)
    for row in records:
        if row["status"] in ("paused", "interrupted", "skipped", "converted"):
            continue
        for key in row["skills"]:
            by_skill[key].append(row)
    graph = {}
    for key, lesson in LESSONS.items():
        rows = by_skill[key]
        independent = [r for r in rows if r["status"] == "independent" and r["verified"]]
        ids = {r["ref"] for r in independent}
        explained = any("explain" in r["dimensions"] for r in independent)
        earliest = min((r["date"] for r in rows if r["status"] in PASS), default=None)
        delayed = bool(
            earliest and any(r["mode"] == "independent" and r["date"] > earliest for r in independent)
        )
        transferred = any(novel_transfer(r) for r in independent)
        status = "未学"
        if key in visits or key in checks:
            status = "学习中"
        if rows:
            status = "练习中"
        if any(r["status"] in PASS for r in rows):
            status = "待复习"
        mastered = len(ids) >= 2 and explained and delayed and transferred
        if mastered:
            status = "已掌握"
        if key in manual:
            status = manual[key]
        mark, version = (marks or {}).get(key, (None, 0))
        dims = Counter()
        for entry in independent:
            dimensions = set(entry["dimensions"])
            item = PROBLEMS.get(entry["ref"], {})
            if item.get("kind") == "code" and key == item["lesson"]:
                dimensions.add("implement")
            if novel_transfer(entry):
                dimensions.update(("transfer", "method"))
            else:
                dimensions.discard("transfer")
            dims.update(dimensions)
        due = any(dates[ref]["ready"] for ref in {r["ref"] for r in rows} if ref in dates)
        graph[key] = {
            "status": status,
            "manual": key in manual,
            "checked": key in checks,
            "mastered": mastered,
            "lessonDone": mark if mark is not None else key in checks or status == "已掌握",
            "marked": mark is True,
            "markVersion": version,
            "due": due,
            "independent": len(ids),
            "assisted": sum(r["status"] == "assisted" for r in rows),
            "explain": explained,
            "delayed": delayed,
            "transfer": transferred,
            "evidence": [r["id"] for r in rows[-8:]],
            "dimensions": dict(dims),
            "gap": (
                "课程待补充"
                if not lesson.get("variants")
                else "已能独立做"
                if mastered
                else "自评已会"
                if status == "已掌握"
                else "还需练习"
                if rows or key in checks or key in manual
                else "待诊断"
            ),
        }
    return graph, dates


def gaps(records):
    """Use distinct attempts, and retire a gap when later unaided transfer addresses it."""
    seen = defaultdict(list)
    for r in records:
        if r["status"] in ("interrupted", "skipped", "paused", "converted"):
            continue
        keys = set(r["skills"])
        if novel_transfer(r):
            for (original, cause), bucket in list(seen.items()):
                remedy = RESCUE[cause][0]
                dimension = {
                    "right": "boundary",
                    "boundary": "boundary",
                    "monotonicity": "explain",
                    "proof": "explain",
                    "overflow": "implement",
                    "implementation": "implement",
                }.get(cause)
                if (original in keys or remedy in keys) and (
                    not dimension or dimension in r["dimensions"]
                ):
                    bucket.clear()
        if r["cause"] in RESCUE and (r["status"] != "independent" or r["cause"] == "overflow"):
            for skill in r["skills"][:1]:
                seen[(skill, r["cause"])].append(r)
    return sorted(
        ((key, rows) for key, rows in seen.items() if rows),
        key=lambda val: (-len(val[1]), -val[1][-1]["id"], val[0]),
    )


def recommendations(*, profile, records, graph, dates, plans, opened, seen, minutes, today, skip=()):
    """Produce one task and at most two choices. Sorting is stable for identical inputs."""
    pool = []
    all_goal = goal_ids(profile.goal)
    completed = {r["ref"] for r in records if r["status"] == "independent"}
    later = {(p.kind, p.ref) for p in plans if p.postponed_until and p.postponed_until > today}
    selected = set(skip)

    def add(
        priority,
        kind,
        ref,
        title,
        reason,
        estimate,
        skill="",
        proof=None,
        condition="",
        change="",
        focus="",
    ):
        identity = "lesson" if kind == "lesson" else "problem"
        if ref in selected or (identity, ref) in later:
            return
        if kind == "problem" and ref in completed and priority > 10:
            return
        amount = min(minutes, estimate)
        if not condition:
            condition = "试着用自己的话说出为什么这样做，再换一道题看看能不能自己解出来。"
        if estimate > minutes:
            reason += f" 这次先学 {amount} 分钟，剩下的下次接着来。"
        pool.append(
            (
                priority,
                {
                    "kind": kind,
                    "ref": ref,
                    "skill": skill,
                    "title": title,
                    "reason": reason,
                    "minutes": amount,
                    "evidence": proof,
                    "condition": condition,
                    "change": change,
                    "focus": focus,
                },
            )
        )

    for p in plans:
        if p.done or (p.kind, p.ref) in later:
            continue
        obj = LESSONS.get(p.ref) if p.kind == "lesson" else PROBLEMS.get(p.ref)
        obj = obj or {}
        planned = p.intent or p.kind
        if p.kind == "problem" and p.ref in dates and dates[p.ref]["ready"] and p.ref in PROBLEMS:
            planned = "review"
        add(
            0 if p.pinned else 10,
            planned,
            p.ref,
            "独立检测"
            if planned == "check"
            else ("无提示重做 · " if planned == "review" else "") + obj.get("title", p.ref),
            p.reason or "这是你选定的任务。",
            obj.get("minutes", 25),
            obj.get("lesson", p.ref if p.kind == "lesson" else ""),
        )
    for ref, schedule in dates.items():
        if not schedule["ready"] or ("problem", ref) in later:
            continue
        item = PROBLEMS.get(ref)
        if not item:
            continue
        add(
            5,
            "review",
            ref,
            "无提示重做 · " + item["title"],
            "上次看过提示。今天试试从空白草稿开始，写不下去再回看。"
            if schedule["assisted"]
            else "这道题该复习了。先不看旧代码，还记得最容易出错的那一步吗？",
            item["minutes"],
            item["lesson"],
            schedule["attempt"],
            "用空白草稿重做，并解释上次的易错条件。",
        )
    for (skill, cause), rows in gaps(records):
        remedy, title, prompt, target = RESCUE[cause]
        if remedy not in LESSONS:
            remedy = skill
        if graph.get(remedy, {}).get("marked"):
            continue
        row = rows[-1]
        repeated = len(rows) > 1
        if row.get("diagnosed"):
            options = [target, *LESSONS.get(remedy, {}).get("variants", [])]
            follow = next(
                (k for k in options if k in PROBLEMS and k not in seen and ("problem", k) not in later),
                None,
            )
            if follow:
                add(
                    6,
                    "check",
                    follow,
                    "换一道新题试试",
                    "刚才的小问题答对了。换个场景，这次自己决定用什么方法。",
                    PROBLEMS[follow]["minutes"],
                    remedy,
                    row["id"],
                    "在新题中无提示完成，并解释关键条件。",
                    "刚才的小问题不用再做了。",
                )
            elif row["ref"] not in completed and row["ref"] in PROBLEMS:
                add(
                    8,
                    "resume",
                    row["ref"],
                    "回到原题",
                    "刚才的小问题答对了。回到原稿，试试能不能改对。",
                    10,
                    remedy,
                    row["id"],
                )
            continue
        why = (
            f"最近 {len(rows)} 次练习都卡在了「{CAUSES[cause]}」。"
            if repeated
            else "你上次记下了「" + CAUSES[cause] + "」。先看个小例子。"
        )
        add(
            3 if repeated else 7,
            "lesson",
            remedy,
            title,
            why + prompt,
            12 if repeated else 6,
            remedy,
            row["id"],
            "说出最小反例，再回到原题检查。",
            "这次先看短讲，再挑一道新题试试。" if repeated else "答完就可以带着思路回到原题。",
            cause,
        )
        if repeated:
            options = [target, *LESSONS.get(remedy, {}).get("variants", [])]
            new = next((k for k in options if k in PROBLEMS and k not in seen), None)
            if new:
                add(
                    6,
                    "check",
                    new,
                    "自己试一道新题",
                    "不看提示，看看这次能不能避开同一个坑。",
                    PROBLEMS[new]["minutes"],
                    remedy,
                    row["id"],
                )
    for a in opened:
        item = PROBLEMS.get(a.problem_id)
        if not item:
            continue
        if a.help_level >= 2 or a.verified_at:
            new = next((k for k in LESSONS[item["lesson"]]["variants"] if k not in seen), None)
            if new:
                add(
                    8,
                    "check",
                    new,
                    "换一道没见过的题",
                    "这道题的进度留着。想试试自己能不能举一反三，可以从新题开始。",
                    PROBLEMS[new]["minutes"],
                    item["lesson"],
                    a.pk,
                )
        add(
            2 if a.mode == "independent" else 4 if not a.help_level and not a.verified_at else 9,
            "resume",
            a.problem_id,
            "继续 · " + item["title"],
            "上次做到一半，接着往下做吧。"
            if not a.verified_at
            else "站内检测通过了。趁还记得，写下这次的思路吧。",
            5 if a.verified_at else item["minutes"],
            item["lesson"],
            a.pk,
        )
    if profile.focus in LESSONS and not graph[profile.focus]["lessonDone"]:
        lesson = LESSONS[profile.focus]
        add(
            4.5,
            "lesson",
            profile.focus,
            lesson["title"],
            "这是你想重点练的专题。可以直接做题，也可以先看例子。",
            lesson["minutes"],
            profile.focus,
        )
    for key in all_goal:
        lesson = LESSONS[key]
        state = graph[key]
        if state["marked"] or (state["lessonDone"] and state["status"] == "已掌握"):
            continue
        if not state["lessonDone"] and (state["checked"] or state["status"] == "已掌握"):
            add(
                13,
                "lesson",
                key,
                lesson["title"],
                "你想再看一遍这节课。上次的答案和练习都在。",
                lesson["minutes"],
                key,
            )
            continue
        unseen = [k for k in lesson["variants"] if k not in seen]
        if state["independent"] or state["assisted"]:
            if unseen and not (state["transfer"] and state["explain"] and state["independent"] >= 2):
                ref = unseen[0]
                add(
                    12 if not state["transfer"] else 22,
                    "check",
                    ref,
                    "我真的会了吗",
                    "你已经练过类似的题。这次先把提示收起来，看看能不能自己找出方法。",
                    PROBLEMS[ref]["minutes"],
                    key,
                    state["evidence"][-1] if state["evidence"] else None,
                    "无提示完成，并说出一个适用条件。",
                    "原来的题留到复习时再做。",
                )
            continue
        if state["checked"]:
            ref = lesson["guided"]
            add(
                14,
                "problem",
                ref,
                PROBLEMS[ref]["title"],
                (
                    "小测答对了。再看一个例子，试着解释你为什么这样选。"
                    if PROBLEMS[ref]["kind"] == "quiz"
                    else "小测答对了。现在试着把思路写成代码，别忘了测一下最小的输入。"
                ),
                PROBLEMS[ref]["minutes"],
                key,
            )
            continue
        prev = lesson["prerequisites"]
        missing = sum(not graph[k]["lessonDone"] and graph[k]["status"] != "待复习" for k in prev)
        path = lesson["minutes"] + PROBLEMS[lesson["guided"]]["minutes"] + 5
        priority = 35 + min(3, missing) + abs(path - minutes) / 8
        if prev and not missing:
            why = f"你已经学过「{LESSONS[prev[0]]['title']}」，这节课可以接着用。"
        else:
            why = lesson["prediction"]
        if state["status"] == "学习中":
            latest = profile.last_kind == "lesson" and profile.last_ref == key
            priority = 11 if latest else 16
            why = (
                "上次你读到了这里。可以继续看例子，也可以直接做题。"
                if latest
                else "之前读过这节课，继续看例子或试试小测。"
            )
        elif profile.goal == "green":
            if minutes <= 20 and key in ("indices", "integers", "complexity"):
                priority = {"indices": 23, "integers": 20, "complexity": 22}[key]
                why = STARTERS[key]
            elif minutes > 20 and key in ("prefix", "binary", "binary-answer"):
                ideal = {"prefix": 45, "binary": 60, "binary-answer": 90}[key]
                priority = 24 + abs(ideal - minutes) / 9
                why = STARTERS[key]
        if prev and missing == 0 and state["status"] != "学习中":
            priority -= 6
        add(
            priority,
            "lesson",
            key,
            lesson["title"],
            why,
            lesson["minutes"] if minutes < 25 else path,
            key,
        )
    result = []
    identities = set()
    skills = Counter()
    for _, task in sorted(pool, key=lambda row: (row[0], row[1]["ref"], row[1]["kind"])):
        if task["ref"] in identities:
            continue
        if task["skill"] and skills[task["skill"]] >= 2:
            continue
        identities.add(task["ref"])
        skills[task["skill"]] += 1
        result.append(task)
        if len(result) == 3:
            break
    return result
