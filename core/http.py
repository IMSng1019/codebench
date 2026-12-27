"""Shared JSON and authorization boundary."""

import json
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist, RequestDataTooBig
from django.http import JsonResponse
from django.http.response import HttpResponseBase


class Error(Exception):
    def __init__(self, message, status=400, code="invalid"):
        self.message, self.status, self.code = message, status, code
        super().__init__(message)


def audit(user, action, detail=""):
    from .models import Audit

    Audit.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action[:72],
        detail=str(detail)[:256],
    )


def check_string(value, limit=200, *, empty=False, name="内容"):
    if (
        not isinstance(value, str)
        or len(value) > limit
        or ("\x00" in value)
        or (not empty and not value.strip())
    ):
        raise Error(f"{name}格式不正确，长度上限 {limit}。")
    return value


def check_int(value, minimum=1, maximum=2**53 - 1, name="编号"):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Error(f"{name}应在 {minimum} 和 {maximum} 之间。")
    return value


def choice(value, values, name="选项"):
    if not isinstance(value, str) or value not in values:
        raise Error(f"{name}无效。")
    return value


def _invalid(_):
    raise ValueError("invalid numeric value")


def _body(request):
    if request.method in ("GET", "HEAD"):
        return {}
    if request.content_type != "application/json":
        raise Error("仅接受 JSON。", 415)
    try:
        obj = json.loads(request.body.decode("utf-8"), parse_constant=_invalid)
        if not isinstance(obj, dict):
            raise Error("需要 JSON 对象。")
        json.dumps(obj, ensure_ascii=False, allow_nan=False).encode()
        return obj
    except (ValueError, RecursionError, OverflowError) as exc:
        raise Error("JSON 格式无效。") from exc


def api(*methods, staff=False, public=False, stream=False):
    def register(fn):
        @wraps(fn)
        def protected(request, *args, **kwargs):
            try:
                if request.method not in methods:
                    raise Error("请求方法不支持。", 405, "method")
                if not public and not request.user.is_authenticated:
                    raise Error("请登录后继续。", 401, "login")
                actor = request.headers.get("X-CodeBench-Actor")
                if not public and actor is not None and actor != str(request.user.pk):
                    raise Error("当前账号已经切换，请重新加载。", 401, "switched")
                if staff and (not request.user.is_active or not request.user.is_staff):
                    raise Error("此操作需要管理员权限。", 403, "forbidden")
                request.data = {} if stream else _body(request)
                result = fn(request, *args, **kwargs)
                return result if isinstance(result, HttpResponseBase) else JsonResponse(result)
            except Error as err:
                return JsonResponse({"error": err.message, "code": err.code}, status=err.status)
            except (ObjectDoesNotExist, OverflowError):
                return JsonResponse({"error": "找不到这条记录。", "code": "missing"}, status=404)
            except RequestDataTooBig:
                return JsonResponse({"error": "请求过大。", "code": "size"}, status=413)

        return protected

    return register
