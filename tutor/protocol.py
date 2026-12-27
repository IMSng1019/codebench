"""OpenAI-compatible text transport. No raw upstream errors, tools or internal traces."""

import json

MESSAGES = {
    "auth": "服务商认证失败，请管理员检查密钥引用和访问权限。",
    "model": "该模型或接口不可用，请核对模型 ID、协议和服务地址。",
    "limited": "服务商正在限流，请稍后手动重试。",
    "quota": "服务商额度不足，请联系管理员。",
    "timeout": "等待模型超时。已收到的回答会保留。",
    "interrupted": "回答中断。你可以带着已收到的部分继续提问。",
    "cancelled": "已停止生成。",
    "revoked": "本次授权已失效，后续内容已丢弃。",
    "invalid": "服务返回的内容不符合所选协议，请检查配置。",
    "redirect": "服务要求重定向，本站未跟随该链接。",
    "endpoint": "服务地址未通过安全检查，请检查 HTTPS、域名和密钥绑定。",
    "network": "无法安全连接到模型服务，请检查网络与证书。",
    "clipped": "回答达到输出上限，已保留可用片段。",
    "guarded": "回答可能超出所选提示范围，本次没有展示。可以换种说法再试。",
    "blocked": "检测到疑似密钥，已阻止传输。请先移除敏感内容。",
    "empty": "服务没有返回可展示的正文，请核对输出预算和模型能力。",
    "provider": "模型服务暂不可用，本次没有自动重试。",
}


class Failure(Exception):
    def __init__(self, code):
        self.code = code if code in MESSAGES else "provider"
        super().__init__(MESSAGES[self.code])


def encode(model, messages, *, limit=None):
    output = model.output if limit is None else min(model.output, limit)
    body = {"model": model.name, "stream": model.stream}
    if model.no_store:
        body["store"] = False
    if model.protocol == "responses":
        body["instructions"] = messages[0]["content"]
        body["input"] = messages[1:]
        body["max_output_tokens"] = output
    elif model.protocol == "chat":
        body["messages"] = messages
        body["max_completion_tokens" if model.modern_limit else "max_tokens"] = output
        if model.stream and model.stream_usage:
            body["stream_options"] = {"include_usage": True}
    else:
        raise Failure("model")
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()


def failure(status, error=None):
    """Map codes, never include arbitrary provider strings in exceptions or logs."""
    error = error if isinstance(error, dict) else {}
    code = str(error.get("code") or error.get("type") or "").lower()
    if 300 <= status < 400:
        return Failure("redirect")
    if status == 402 or code in ("insufficient_quota", "billing_hard_limit_reached", "quota_exceeded"):
        return Failure("quota")
    if status in (401, 403) or code in ("invalid_api_key", "authentication_error"):
        return Failure("auth")
    if status in (404, 405) or code in ("model_not_found", "unsupported_model"):
        return Failure("model")
    if status == 429 or "rate_limit" in code:
        return Failure("limited")
    if status in (408, 504, 524) or "timeout" in code:
        return Failure("timeout")
    if status in (400, 415, 422):
        return Failure("invalid")
    return Failure("provider")


def _json(raw):
    try:
        obj = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise Failure("invalid") from None
    if not isinstance(obj, dict):
        raise Failure("invalid")
    return obj


def _tokens(obj):
    usage = obj.get("usage")
    if not isinstance(usage, dict):
        return None
    value = usage.get("total_tokens")
    if value is None:
        left = usage.get("input_tokens", usage.get("prompt_tokens"))
        right = usage.get("output_tokens", usage.get("completion_tokens"))
        if type(left) is int and type(right) is int and left >= 0 and right >= 0:
            value = left + right
    return value if type(value) is int and 0 < value <= 100_000_000 else None


def _sse(response):
    """Read a bounded SSE stream, including comments and multiline data frames."""
    frame = bytearray()
    total = 0
    while True:
        raw = response.readline(262145)
        total += len(raw)
        if len(raw) > 262144 or total > 16 * 1024 * 1024:
            raise Failure("clipped")
        line = raw.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            frame.extend(line[5:].removeprefix(b" ") + b"\n")
            if len(frame) > 262144:
                raise Failure("clipped")
        elif not line and frame:
            payload = bytes(frame).strip()
            frame.clear()
            if payload:
                yield payload
        if not raw:
            break


def _response_text(obj):
    output = obj.get("output")
    if not isinstance(output, list):
        return ""
    return "".join(
        part["text"]
        for item in output
        if isinstance(item, dict)
        and item.get("type") == "message"
        and isinstance(item.get("content"), list)
        for part in item["content"]
        if isinstance(part, dict)
        and part.get("type") == "output_text"
        and isinstance(part.get("text"), str)
    )


def _chat(obj, stream):
    choices = obj.get("choices", [])
    if not choices and obj.get("usage"):
        return "", False
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise Failure("invalid")
    choice = choices[0]
    message = choice.get("delta" if stream else "message")
    if not isinstance(message, dict) or message.get("tool_calls") or message.get("function_call"):
        raise Failure("invalid")
    return message.get("content") or "", choice.get("finish_reason") == "length"


def parse(model, response):
    """Yield text segments and usage totals (integers). EOF alone is not an SSE terminator."""
    if model.stream:
        events = _sse(response)
    else:
        data = response.read(2_097_153)
        if len(data) > 2_097_152:
            raise Failure("clipped")
        events = [data]
    complete = False
    clipped = False
    chars = 0
    for raw in events:
        if model.protocol == "chat" and model.stream and raw == b"[DONE]":
            complete = True
            break
        obj = _json(raw)
        if obj.get("error") or obj.get("type") == "error":
            raise failure(0, obj.get("error") or obj)
        if model.protocol == "chat":
            fragment, limited = _chat(obj, model.stream)
            complete = not model.stream
            clipped |= limited
        else:
            event = obj.get("type")
            if model.stream and event == "response.output_text.delta":
                fragment = obj.get("delta")
            elif not model.stream or event in (
                "response.completed",
                "response.incomplete",
                "response.failed",
            ):
                if model.stream:
                    obj = obj.get("response")
                if not isinstance(obj, dict):
                    raise Failure("invalid")
                if event == "response.failed" or obj.get("status") == "failed" or obj.get("error"):
                    raise failure(0, obj.get("error"))
                clipped = event == "response.incomplete" or obj.get("status") == "incomplete"
                fragment = _response_text(obj) if not chars else ""
                complete = True
            else:
                continue
        if not isinstance(fragment, str):
            raise Failure("invalid")
        if fragment:
            try:
                length = len(fragment.encode())
            except UnicodeError:
                raise Failure("invalid") from None
            chars += length
            # Tokenizers vary. Also enforce an independent local byte ceiling.
            if chars > min(1_048_576, 128 * model.output):
                raise Failure("clipped")
            if "\0" in fragment:
                raise Failure("invalid")
            yield fragment
        if count := _tokens(obj):
            yield count
        if complete:
            break
    if not complete:
        raise Failure("interrupted")
    if clipped:
        raise Failure("clipped")
    if not chars:
        raise Failure("empty")
