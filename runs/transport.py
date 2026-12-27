"""Internal mTLS client. No browser-supplied endpoints, credentials or redirects."""

import http.client
import json
import os
import ssl
from pathlib import Path

from runner.address import private_ip
from runner.protocol import MAX_PAYLOAD, Invalid, Unavailable


def configured():
    return bool(os.environ.get("CB_RUNNER_IP") and os.environ.get("CB_RUNNER_TLS"))


def call(action, payload, *, manager=False):
    allowed = (
        ("status", "admin") if manager else ("status", "start", "poll", "cancel", "forget", "debug")
    )
    if action not in allowed:
        raise Invalid("未知的运行服务操作")
    if not configured():
        raise Unavailable("未配置专用隔离节点，仍可编辑、保存和导出")
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) > MAX_PAYLOAD:
        raise Invalid("运行请求过大，请减少用例或依赖")
    try:
        address = private_ip(os.environ["CB_RUNNER_IP"])
        port = int(
            os.environ.get("CB_MANAGER_PORT", "9444")
            if manager
            else os.environ.get("CB_RUNNER_PORT", "9443")
        )
        base = Path(os.environ["CB_RUNNER_TLS"])
        if not base.is_absolute() or not 1 <= port <= 65535:
            raise Unavailable("隔离节点配置无效")
        context = ssl.create_default_context(cafile=base / "ca.pem")
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(base / "client.pem", base / "client.key")
        connection = http.client.HTTPSConnection(address, port, timeout=12, context=context)
        try:
            connection.request(
                "POST", "/" + action, body=raw, headers={"Content-Type": "application/json"}
            )
            response = connection.getresponse()
            if response.status not in (200, 400, 503):
                raise Unavailable("隔离节点拒绝本次调用")
            data = response.read(MAX_PAYLOAD + 1024)
            if len(data) >= MAX_PAYLOAD + 1024:
                raise Unavailable("隔离节点响应过大")
            result = json.loads(data)
            if not isinstance(result, dict):
                raise Unavailable("隔离节点未返回有效响应")
            if response.status == 400:
                raise Invalid(str(result.get("error", "运行配置不正确"))[:180])
            if response.status == 503:
                raise Unavailable(str(result.get("error", "隔离节点暂不可用"))[:180])
            return result
        finally:
            connection.close()
    except Invalid:
        raise
    except (OSError, ValueError, http.client.HTTPException, RecursionError) as exc:
        raise Unavailable("无法安全连接隔离节点，请检查服务、内网地址与双向证书") from exc
