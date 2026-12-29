"""Small authoring primitives for versioned, bundled course material.

These helpers take trusted literals from curriculum modules. Do not feed them
student work, imported statements, settings or any other request input.
"""

from textwrap import dedent, indent

from .practice_goals import PRACTICE_GOALS
from .questions import QUESTIONS

READING = "读题与建模"
CPP = "GNU++17 与实现"
BASIC = "基础算法与技巧"
STRUCTURES = "搜索、数据结构与图"
MATH = "数学与字符串"
DP = "动态规划"
PROOF = "正确性与调试"
ICPC = "ICPC 从零实战"

ORIGINAL = "CodeBench 原创"
GUIDE = "《第一次打 ICPC》站内改编"


def wiki(title: str, slug: str) -> dict:
    return {"title": "OI Wiki · " + title, "url": f"https://oi.wiki/{slug}/"}


def trace(columns: str, *rows: str) -> dict:
    """Rows are deliberately hand-worked so a learner can expose them one at a time."""
    return {"columns": columns.split("|"), "rows": [row.split("|") for row in rows]}


def quiz(question: str, options: list[str], answer: int, explanation: str) -> dict:
    return {
        "question": question,
        "options": options,
        "answer": answer,
        "explanation": explanation,
    }


def case(name: str, data: str, expected: str, explanation: str) -> dict:
    def lines(text):
        return text + "\n" if text and not text.endswith("\n") else text

    return {"name": name, "input": lines(data), "expected": lines(expected), "explanation": explanation}


def cpp(body: str, headers: str = "", *, prelude: str = "") -> str:
    """Produce a stand-alone, editable GNU++17 file. Never compile in the app."""
    includes = "".join(f"#include <{name}>\n" for name in ["iostream", *headers.split()])
    functions = dedent(prelude).strip() + "\n\n" if prelude else ""
    main = indent(dedent(body).strip(), "    ")
    return (
        includes
        + "using namespace std;\n\n"
        + functions
        + "int main() {\n"
        + "    ios::sync_with_stdio(false);\n    cin.tie(nullptr);\n\n"
        + main
        + "\n    return 0;\n}\n"
    )


def exercise(
    key: str,
    title: str,
    minutes: int,
    *,
    statement: str,
    hints: list[str],
    solution: list[str],
    mistake: str,
    review: str,
    input: str = "",
    output: str = "",
    constraints: str = "",
    samples: list[dict] | None = None,
    tests: list[dict] | None = None,
    code: str = "",
    quiz: dict | None = None,
    skills: list[str] | None = None,
    source: str = ORIGINAL,
    version: int = 1,
) -> dict:
    """Details unique to this exercise. The unit binds it to the lesson."""
    return {
        "id": key,
        "title": title,
        "version": version,
        "minutes": minutes,
        "source": source,
        "skills": skills or [],
        "kind": "quiz" if quiz is not None else "code",
        "statement": statement,
        "input": input,
        "output": output,
        "constraints": constraints,
        "samples": samples or [],
        "tests": tests or [],
        "hints": hints,
        "solution": solution,
        "mistake": mistake,
        "review": review,
        "code": code,
        "quiz": quiz,
    }


def unit(
    key: str,
    title: str,
    chapter: str,
    minutes: int,
    *,
    requires: list[str],
    scope: str,
    keywords: list[str],
    prediction: str,
    answer: str,
    steps: list[str],
    proof: str,
    complexity: str,
    pitfall: str,
    trace: dict,
    quiz: dict,
    guided: dict,
    variants: list[dict],
    tools: list[str] | None = None,
    offline: str = "",
    reading: list[dict] | None = None,
    source: str = ORIGINAL,
    version: int = 2,
) -> tuple[dict, list[dict]]:
    intro, recall = QUESTIONS[key]
    lesson = {
        "id": key,
        "title": title,
        "chapter": chapter,
        "version": version,
        "minutes": minutes,
        "skills": [key],
        "prerequisites": requires,
        "intro": intro,
        "recall": recall,
        "source": source,
        "scope": scope,
        "keywords": keywords,
        "prediction": prediction,
        "predictionAnswer": answer,
        "steps": steps,
        "proof": proof,
        "complexity": complexity,
        "pitfall": pitfall,
        "trace": trace,
        "quiz": quiz,
        "guided": guided["id"],
        "variants": [variant["id"] for variant in variants],
        "tools": tools or [],
        "offline": offline,
        "reading": reading or [],
    }
    tasks = [_bind(lesson, guided, independent=False)]
    tasks.extend(_bind(lesson, problem, independent=True) for problem in variants)
    return lesson, tasks


def _bind(lesson, problem, *, independent):
    return {
        **problem,
        "lesson": lesson["id"],
        "independent": independent,
        "skills": [lesson["id"], *problem["skills"]],
        "prerequisites": list(lesson["prerequisites"]),
        "scope": PRACTICE_GOALS.get(problem["id"], lesson["scope"]),
    }


def with_transfers(units, *collections):
    """Attach reserve tasks by skill, without changing an existing ID or its examples."""
    known = {lesson["id"] for lesson, _ in units}
    for collection in collections:
        if missing := set(collection).difference(known):
            raise ValueError(f"独立练习没有主课 {sorted(missing)}")
    result = []
    for lesson, group in units:
        key = lesson["id"]
        additions = [collection[key] for collection in collections if key in collection]
        variants = [*lesson["variants"], *(exercise["id"] for exercise in additions)]
        extra = [_bind(lesson, exercise, independent=True) for exercise in additions]
        result.append(({**lesson, "variants": variants}, [*group, *extra]))
    return result


def index(records) -> dict:
    result = {}
    for record in records:
        key = record["id"]
        if key in result:
            raise ValueError(f"重复的教材 ID {key}")
        result[key] = record
    return result
