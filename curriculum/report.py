"""Recompute the static coverage inventory. This module never compiles or runs code."""

import hashlib
import json

from . import EXTERNAL, LESSON_EXPOSURES, LESSONS, PROBLEM_EXPOSURES, PROBLEMS
from .oracle_cases import fixtures
from .small_cases import small_fixtures


def _add_digest(digest, value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    digest.update(encoded)
    digest.update(b"\n")


def content_hash():
    digest = hashlib.sha256()
    for record in (LESSONS, PROBLEMS, EXTERNAL, LESSON_EXPOSURES, PROBLEM_EXPOSURES):
        _add_digest(digest, record)
    return digest.hexdigest()


def record_inputs(digest, task, extra):
    """Bind the measured run to its exact task versions, sources and cases."""
    _add_digest(digest, (task["id"], task["version"], task["code"], task["samples"], task["tests"]))
    for case in extra:
        _add_digest(digest, case)


def inventory():
    """Counts of available inputs. These are not execution results."""
    small = small_fixtures()
    rows = []
    counts = {
        "lessons": len(LESSONS),
        "exercises": len(PROBLEMS),
        "guided": sum(not p["independent"] for p in PROBLEMS.values()),
        "variants": sum(p["independent"] for p in PROBLEMS.values()),
        "code": sum(p["kind"] == "code" for p in PROBLEMS.values()),
        "quiz": sum(p["kind"] == "quiz" for p in PROBLEMS.values()),
        "external": len(EXTERNAL),
        "samples": 0,
        "tests": 0,
        "offline": 0,
    }
    digest = hashlib.sha256()
    for key, lesson in LESSONS.items():
        tasks = [PROBLEMS[ref] for ref in [lesson["guided"], *lesson["variants"]]]
        row = {
            "skill": key,
            "title": lesson["title"],
            "chapter": lesson["chapter"],
            "prerequisites": lesson["prerequisites"],
            "guided": lesson["guided"],
            "variants": lesson["variants"],
            "kind": tasks[0]["kind"],
            "samples": sum(len(p["samples"]) for p in tasks),
            "tests": sum(len(p["tests"]) for p in tasks),
            "offline": 0,
            "external": [item["id"] for item in EXTERNAL if key in item["skills"]],
        }
        for task in tasks:
            ref = task["id"]
            if task["kind"] != "code":
                continue
            extra = [*fixtures(ref), *small.get(ref, ())]
            record_inputs(digest, task, extra)
            row["offline"] += len(extra)
        for field in ("samples", "tests", "offline"):
            counts[field] += row[field]
        rows.append(row)
    return {
        "contentSha256": content_hash(),
        "verificationInputsSha256": digest.hexdigest(),
        "counts": counts,
        "rows": rows,
    }


def markdown_table(report):
    """Source table for docs/COURSE_COVERAGE.md. Keep measured results separate."""
    lines = []
    for chapter in dict.fromkeys(row["chapter"] for row in report["rows"]):
        lines.extend(
            [
                "### " + chapter,
                "",
                "| 课程与技能 ID | 必要先修 | 引导练习 | 独立变式 | 样例 / 自测 / 离线 |",
                "|---|---|---|---|---|",
            ]
        )
        for row in report["rows"]:
            if row["chapter"] != chapter:
                continue
            prereqs = "、".join(row["prerequisites"]) or "无"
            variants = "、".join(row["variants"])
            data = (
                f"{row['samples']} / {row['tests']} / {row['offline']}"
                if row["kind"] == "code"
                else "推演与找错"
            )
            lines.append(
                f"| {row['title']} · {row['skill']} | {prereqs} | {row['guided']} | {variants} | {data} |"
            )
        lines.append("")
    return "\n".join(lines)
