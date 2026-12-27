"""A bounded line protocol. No networking, PTY or arbitrary debugger commands."""

import queue
import re
import time
from contextlib import ExitStack

from .lesson import FUNCTION_ADAPTER
from .protocol import require


def adapter(target):
    require(target["language"] in ("cpp17", "cpp20"), "函数交互当前支持 GNU++17/20")
    filename = "cb_adapter.cpp"
    require(filename not in target["files"], "请将项目中的 cb_adapter.cpp 改名")
    return {
        **target,
        "files": {**target["files"], filename: FUNCTION_ADAPTER},
        "sources": target["sources"] + [filename],
    }


def converse(sandbox, player, judge, job):
    max_queries = job["queries"]
    timeout = job["timeMs"]
    protocol = job["protocol"]
    case = job["cases"][0]
    secret = case["input"]
    if not secret.endswith("\n"):
        secret += "\n"
    result = {"name": case["name"], "transcript": [], "queries": 0, "stdout": "", "stderr": ""}

    def finish(verdict, message, role=None):
        if role:
            result["role"] = role
        return {**result, "verdict": verdict, "message": message}

    with ExitStack() as stack:
        # The judge alone receives the private initial state.
        tasks = {
            "interactor": stack.enter_context(sandbox.launch(judge, secret, 12000, True)),
            "main": stack.enter_context(sandbox.launch(player, "", 12000, True)),
        }
        started = last = time.monotonic()
        turn, complete = "main", False
        partial = {"main": b"", "interactor": b""}
        captures = {}
        while True:
            for slot, proc in tasks.items():
                if slot not in captures and proc.check():
                    captures[slot], _ = proc.finish()
                    result[slot] = captures[slot]
                while True:
                    try:
                        chunk = proc.chunks.get_nowait()
                    except queue.Empty:
                        break
                    partial[slot] += chunk
                    while b"\n" in partial[slot]:
                        line, partial[slot] = partial[slot].split(b"\n", 1)
                        if len(line) > 2048 or slot != turn or complete:
                            kind = "TOOL_ERROR" if slot == "interactor" else "PROTOCOL"
                            return finish(kind, "行过长、越序发送或作答后仍有消息", slot)
                        try:
                            text = line.decode("utf-8").rstrip("\r")
                        except UnicodeError:
                            return finish("PROTOCOL", "消息必须为 UTF-8", slot)
                        result["transcript"].append(
                            {
                                "from": slot,
                                "text": text,
                                "ms": round((time.monotonic() - started) * 1000),
                            }
                        )
                        last = time.monotonic()
                        if slot == "main":
                            if not re.fullmatch(r"[?!] [^\r\n\0]+", text):
                                return finish("PROTOCOL", "询问应为 ? 内容，最终作答应为 ! 内容", slot)
                            if protocol == "function" and not re.fullmatch(r"[?!] -?[0-9]{1,10}", text):
                                return finish("PROTOCOL", "函数参数和返回值必须是整数", slot)
                            complete = text.startswith("!")
                            if not complete:
                                result["queries"] += 1
                                if result["queries"] > max_queries:
                                    return finish("QUERY_LIMIT", "超过允许的询问次数", slot)
                            turn = "interactor"
                        else:
                            if (
                                not text
                                or "\0" in text
                                or (protocol == "function" and text not in ("0", "1"))
                            ):
                                return finish("TOOL_ERROR", "交互器回复不符合协议", slot)
                            turn = "main"
                        tasks[turn].input.put_nowait(line + b"\n")
                        if complete:
                            tasks["interactor"].input.put_nowait(None)
                            tasks["main"].input.put_nowait(None)
                    if len(partial[slot]) > 2048:
                        return finish("PROTOCOL", "单条消息超过 2048 字节", slot)

            if "main" in captures:
                played = captures["main"]
                result.update(
                    {k: played[k] for k in ("stdout", "stderr", "timeMs", "memoryKiB", "locations")}
                )
                if played["verdict"] != "OK":
                    return finish(played["verdict"], "选手程序异常结束", "main")
                if not complete or partial["main"]:
                    return finish("PROTOCOL", "选手未以完整的 ! 作答行结束", "main")
            if "interactor" in captures:
                judged = captures["interactor"]
                if judged["exitCode"] == 3 and judged["verdict"] == "RE":
                    return finish("PROTOCOL", "交互器拒绝了询问或回答格式", "main")
                if (
                    judged["verdict"] not in ("OK", "RE")
                    or judged["exitCode"] not in (0, 1)
                    or partial["interactor"]
                ):
                    return finish("TOOL_ERROR", "交互器异常退出或发送了不完整消息", "interactor")
                if complete and "main" in captures:
                    return finish("PASS" if judged["exitCode"] == 0 else "WA", "交互器已核对最终回答")
                if not complete and turn == "interactor":
                    return finish("TOOL_ERROR", "交互器提前终止", "interactor")
            # Docker start time is not reliably measurable from host process
            # creation, so reserve a bounded first-turn allowance for cold start.
            limit = timeout / 1000 + (2 if not result["transcript"] else 0)
            if time.monotonic() - last >= limit:
                if partial[turn]:
                    return finish("PARTIAL", "未收到完整行，请核对换行和缓冲区刷新", turn)
                if turn == "interactor":
                    return finish("TOOL_ERROR", "交互器等待超时，请检查交互器是否阻塞或未刷新", turn)
                return finish(
                    "BLOCKED", "未收到选手消息。可能阻塞或未刷新，检查双方读写顺序与 flush", turn
                )
            sandbox.lifetime.check()
            time.sleep(0.012)
