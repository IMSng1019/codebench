"""Portable observations. Imported bytes are never evidence of a local run."""

import re

from runner.protocol import (
    LANGUAGES,
    MAX_INPUT,
    MAX_OUTPUT,
    choice,
    comparison,
    number,
    obj,
    require,
    text,
)


def _capture(value):
    obj(value, ("verdict", "stdout", "stderr", "timeMs", "memoryKiB", "truncated"), "反例运行记录")
    result = {
        "verdict": text(value.get("verdict"), 32, "状态"),
        "stdout": text(value.get("stdout", ""), 3 * MAX_OUTPUT, "标准输出"),
        "stderr": text(value.get("stderr", ""), 3 * MAX_OUTPUT, "标准错误"),
        "truncated": value.get("truncated") is True,
    }
    for key in ("timeMs", "memoryKiB"):
        if value.get(key) is not None:
            result[key] = number(value[key], 0, 2**31 - 1, "测量值")
    return result


def _position(value):
    obj(value, ("line", "column", "character", "excerpt"))
    return {
        "line": number(value.get("line"), 1, 2**31 - 1, "行号"),
        "column": number(value.get("column"), 1, 2**31 - 1, "列号"),
        "character": text(value.get("character", ""), 32, "差异字符"),
        "excerpt": text(value.get("excerpt", ""), 1024, "差异片段"),
    }


def _component(value):
    obj(value, ("language", "version", "build", "hash", "role"), "运行环境摘要")
    digest = value.get("hash")
    require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest), "环境指纹无效")
    return {
        "language": choice(value.get("language"), LANGUAGES, "语言"),
        "version": text(value.get("version"), 48, "环境版本"),
        "build": text(value.get("build"), 32, "构建"),
        "role": text(value.get("role"), 32, "角色"),
        "hash": digest,
    }


def validated(data, kind):
    if data == {}:
        return {}
    common = ("created", "version", "verdict", "compare", "environments")
    extra = (
        ("seed", "fast", "slow", "diff", "original", "generatorStderr")
        if kind == "regression"
        else ("cases",)
    )
    obj(data, common + extra, "运行档案")
    environments = data.get("environments")
    require(isinstance(environments, list) and len(environments) <= 8, "运行环境数量超出限制")
    clean = {
        "created": text(data.get("created"), 64, "创建时间"),
        "version": number(data.get("version"), 1, 2**31 - 1, "快照版本"),
        "verdict": text(data.get("verdict"), 32, "状态"),
        "compare": comparison(data.get("compare")),
        "environments": [_component(t) for t in environments],
    }
    if kind == "regression":
        clean.update(fast=_capture(data.get("fast")), slow=_capture(data.get("slow")))
        if data.get("seed") is not None:
            clean["seed"] = number(data["seed"], 0, 2**31 - 1, "种子")
        clean["original"] = text(data.get("original", ""), MAX_INPUT, "原始输入")
        clean["generatorStderr"] = text(
            data.get("generatorStderr", ""), 3 * MAX_OUTPUT, "生成器标准错误"
        )
        delta = data.get("diff")
        if delta is not None:
            obj(delta, ("token", "expected", "actual"))
            clean["diff"] = {
                "expected": _position(delta.get("expected")),
                "actual": _position(delta.get("actual")),
            }
            if "token" in delta:
                clean["diff"]["token"] = number(delta["token"], 1, 2**31 - 1, "首个差异项")
    else:
        cases = data.get("cases")
        require(isinstance(cases, list) and len(cases) <= 64, "摘要用例数量无效")
        clean["cases"] = []
        for case in cases:
            obj(case, ("name", "verdict"))
            clean["cases"].append(
                {
                    "name": text(case.get("name"), 160, "用例名"),
                    "verdict": text(case.get("verdict"), 32, "状态"),
                }
            )
    return clean


def _pick(row, keys):
    return {k: row[k] for k in keys if k in row}


def _clean_diagnostics(value):
    return value.replace("\x00", "�")


def outcome(run, owner_id, kind):
    if (
        not run
        or run.user_id != owner_id
        or run.snapshot.user_id != owner_id
        or run.state != "finished"
    ):
        return {}
    data = {
        "created": run.created_at.isoformat(),
        "version": run.snapshot.version,
        "verdict": run.verdict,
        "compare": run.config["compare"],
        "environments": [
            _pick(t, ("language", "version", "build", "hash", "role"))
            for t in run.result.get("compiled", [])
            if {"language", "version", "build", "hash", "role"} <= t.keys()
        ],
    }
    if kind == "regression":
        counter = run.result.get("counterexample")
        if not counter:
            return {}
        for actor in ("fast", "slow"):
            copy = _pick(
                counter[actor], ("verdict", "stdout", "stderr", "timeMs", "memoryKiB", "truncated")
            )
            copy["stderr"] = _clean_diagnostics(copy.get("stderr", ""))
            data[actor] = copy
        data["diff"] = counter["fast"].get("diff")
        origin = run
        for _ in range(32):
            if origin.mode != "shrink" or not origin.source_id:
                break
            parent = origin.source
            if parent.user_id != owner_id or parent.snapshot_id != run.snapshot_id:
                break
            origin = parent
        initial = origin.result.get("counterexample") or counter
        data["seed"] = initial.get("seed")
        data["generatorStderr"] = _clean_diagnostics(initial.get("generatorStderr", ""))
        data["original"] = initial["input"]
    else:
        data["cases"] = [_pick(case, ("name", "verdict")) for case in run.result.get("cases", [])]
    return validated(data, kind)
