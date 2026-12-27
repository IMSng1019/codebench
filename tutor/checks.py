"""Validation shared across the user API, archive restore and teacher context."""

import json
import os
import re
import uuid

from core.http import Error, check_int, check_string, choice

SECRET = re.compile(
    r"(?i)\b(?:sk-(?:proj-)?[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9_]{12,}|AKIA[A-Z0-9]{16}|"
    r"eyJ[a-z0-9_-]{10,}\.[a-z0-9_-]{5,}\.[a-z0-9_-]+|"
    r"(?:bearer|basic)\s+[a-z0-9_+/=-]{6,}|"
    r"(?:api[-_ ]?key|authorization|password|passwd|sessionid|cb_session|cookie|access[-_ ]?token|"
    r"refresh[-_ ]?token|client[-_ ]?secret|csrfmiddlewaretoken|x-csrftoken)\b['\"]?\s*[:=]\s*\S+)"
    r"|-----BEGIN [^-]{0,30}PRIVATE KEY-----|(?:密码|密钥|令牌)\s*(?:为|是|[:：=])\s*\S+"
    r"|https?://[^/\s:@]{1,128}:[^/\s@]+@|[?&](?:token|auth|secret|session|ticket|cookie|sig)=[^&\s]+"
)
SCOPES = ("problem", "lesson", "review", "map")


def no_secret(value):
    # A second, literal check protects keys with nonstandard vendor prefixes.
    if SECRET.search(value) or any(
        len(v) >= 8 and v in value
        for name, v in os.environ.items()
        if (name.startswith("CB_AI_") and name.endswith("_KEY")) or name == "CB_SECRET_KEY"
    ):
        raise Error("内容疑似包含登录信息或密钥，请移除敏感信息。", 400, "secret")
    return value


def text(value, limit=200, *, empty=False, name="内容"):
    return no_secret(check_string(value, limit, empty=empty, name=name))


def flag(data, key, default=False):
    value = data.get(key, default)
    if type(value) is not bool:
        raise Error("开关必须为布尔值。")
    return value


def uid(value):
    try:
        return uuid.UUID(check_string(value, 36))
    except ValueError:
        raise Error("请求编号无效。") from None


def items(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise Error(f"列表项数不能超过 {limit}。")
    return value


def ids(value, limit):
    values = [check_int(n) for n in items(value, limit)]
    if len(values) != len(set(values)):
        raise Error("编号不能重复。")
    return values


def topic(data):
    scope = choice(data.get("scope"), SCOPES, "会话场景")
    subject = text(data.get("subject"), 240, name="会话主题")
    if any(ord(c) < 32 for c in subject):
        raise Error("会话主题不正确。")
    return scope, subject


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
