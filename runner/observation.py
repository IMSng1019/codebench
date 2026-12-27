"""Constrained, cooperative inspection. Only three fixed one-byte actions exist."""

import json
import queue
import re

from .protocol import Invalid, number, obj, require, text
from .sandbox import Capsule

ACTIONS = {"step": b"s", "continue": b"c", "finish": b"f"}
MAX_STOPS = 30
EVENT = re.compile(rb"\nCBSTOP ([^\n]{1,8192})\n")


def event(raw, files):
    """Validate even in-process debugger output. A submitted program can forge it."""
    try:
        payload = obj(json.loads(raw.decode("utf-8")), ("stack", "values"))
        stack = payload.get("stack")
        require(type(stack) is list and 1 <= len(stack) <= 7, "观察记录格式无效")
        clean = []
        for row in stack:
            obj(row, ("file", "line", "function"))
            filename = text(row.get("file"), 192, "源文件")
            require(filename in files, "位置必须位于自有源码")
            line = number(row.get("line"), 1, files[filename].count("\n") + 1, "行号")
            name = text(row.get("function", ""), 360, "函数")
            # Extract the line from the immutable authorized snapshot, never
            # from a path supplied by the observed process.
            snippet = files[filename].split("\n", line)[line - 1].strip()[:160]
            clean.append(
                {"file": filename, "line": line, "function": name, "message": snippet, "column": 1}
            )
        values = payload.get("values", {})
        require(isinstance(values, dict) and len(values) <= 12, "观察值数量无效")
        values = {text(k, 180, "变量名"): text(v, 400, "变量值") for k, v in values.items()}
        json.dumps(values, ensure_ascii=False).encode()
        return {"stack": clean, "values": values}
    except (TypeError, ValueError, RecursionError, OverflowError):
        return None


def observe(sandbox, binary, plan, pause):
    case = plan["cases"][0]
    files = binary.program["files"]
    declared = "".join(f"0\t{name}\n" for name in files)
    points = "".join(f"{p['line']}\t{p['file']}\n" for p in plan["breakpoints"])
    payload = {**binary.files, "cb-input.dat": case["input"], "cb-break.dat": declared + points}
    history, pending = [], b""
    with Capsule(
        sandbox.lifetime,
        binary.image,
        "observe",
        binary.program,
        "observe",
        payload,
        plan["budget"] * 1000,
        "",
        interactive=True,
    ) as task:
        while not task.check():
            try:
                chunk = task.chunks.get(timeout=0.05)
            except queue.Empty:
                continue
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                if not line.startswith(b"CBSTOP ") or len(line) > 8192:
                    continue
                if len(history) >= MAX_STOPS:
                    raise Invalid("超出调试暂停次数，已终止")
                sample = event(line[7:], files)
                if not sample:
                    # Malformed or non-user marker. Continue in a bounded way.
                    task.input.put_nowait(ACTIONS["finish"])
                    continue
                sample["ticket"] = len(history) + 1
                log = EVENT.sub(b"", bytes(task.err))[-1800:].decode("utf-8", "replace")
                sample["log"] = log
                sample["stdout"] = bytes(task.out)[-1800:].decode("utf-8", "replace")
                history.append(sample)
                action = pause(sample, task.check) if pause else "finish"
                require(action in ACTIONS, "观察命令无效")
                task.input.put_nowait(ACTIONS[action])
        capture, _ = task.finish()
    capture["stderr"] = EVENT.sub(b"", capture["stderr"].encode()).decode("utf-8", "replace")
    capture["stops"] = history
    capture["name"] = case["name"]
    if capture["verdict"] == "OK":
        capture["verdict"] = "OBSERVED"
    capture["message"] = (
        f"调试暂停 {len(history)} 次。等待时间计入总时限。"
        if history
        else "执行未抵达可观察断点，请核对行号或添加显式断点。"
    )
    return capture
