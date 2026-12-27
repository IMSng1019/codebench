"""Mutually authenticated, private-only runner and separate manager listeners."""

import argparse
import json
import os
import queue
import re
import signal
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .address import private_ip
from .execution import Execution
from .manager import Manager, read_registry, verify_image
from .observation import ACTIONS, MAX_STOPS
from .protocol import (
    MAX_PAYLOAD,
    Cancelled,
    Invalid,
    Unavailable,
    build_for_slot,
    choice,
    number,
    obj,
    require,
    validate_job,
)
from .sandbox import BuildCache, Lifetime, Sandbox, inspect_engine, node_path, sweep_expired

MAX_ACTIVE = 2
OWNER = re.compile(r"[0-9a-f]{64}\Z")
TASK = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


@dataclass
class Job:
    owner: str
    state: str = "queued"
    done: int = 0
    total: int = 0
    result: dict | None = None
    pause: dict | None = None
    actions: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=1))
    cancel: threading.Event = field(default_factory=threading.Event)
    lease: float = field(default_factory=time.monotonic)


class Scheduler:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.cache = BuildCache()
        self.probed = 0
        self.verified = {}

    def status(self):
        if time.monotonic() - self.probed > 10:
            inspect_engine()
            self.probed = time.monotonic()
        active = {}
        for key, env in read_registry()["active"].items():
            if not env["enabled"]:
                continue
            identity = env["image"], env.get("fingerprint")
            if time.monotonic() - self.verified.get(identity, -100) > 12:
                try:
                    verify_image(env)
                except Unavailable:
                    continue
                self.verified[identity] = time.monotonic()
            active[key] = env
        return {"active": active}

    def _run(self, item, plan, environments):
        def progress(state, done, total):
            with self.lock:
                item.state, item.done, item.total = state, done, total

        lifetime = Lifetime(plan["budget"], item.cancel)
        sandbox = Sandbox(item.owner, environments, lifetime, self.cache)

        def pause(frame, finished):
            with self.lock:
                item.pause = frame
            try:
                while not finished():
                    try:
                        return item.actions.get(timeout=0.08)
                    except queue.Empty:
                        lifetime.check()
                return "finish"
            finally:
                with self.lock:
                    item.pause = None

        try:
            result = Execution(sandbox, plan, progress, pause).execute()
            if len(encode(result)) > MAX_PAYLOAD:
                raise Unavailable("汇总报告过大，请减少单次用例数")
            state = "finished"
        except Cancelled:
            state, result = "cancelled", {"verdict": "CANCELLED", "message": "运行已停止"}
        except (Invalid, Unavailable) as error:
            state, result = "error", {"verdict": "ERROR", "message": str(error)}
        except Exception:
            state, result = "error", {"verdict": "ERROR", "message": "隔离任务异常，未作通过判断"}
        with self.lock:
            if item.cancel.is_set():
                state, result = "cancelled", {"verdict": "CANCELLED", "message": "运行已停止"}
            item.state, item.result, item.lease = state, result, time.monotonic()

    def handle(self, path, data):
        if path == "/status":
            obj(data, ())
            return self.status()
        require(path in ("/start", "/poll", "/cancel", "/forget", "/debug"), "未知任务操作")
        starting = path == "/start"
        obj(
            data,
            ("id", "owner", "plan")
            if starting
            else ("id", "owner", "action", "ticket")
            if path == "/debug"
            else ("id", "owner"),
        )
        owner, task = data.get("owner"), data.get("id")
        require(isinstance(owner, str) and OWNER.fullmatch(owner), "任务归属无效")
        require(isinstance(task, str) and TASK.fullmatch(task), "任务编号无效")
        if starting:
            plan = validate_job(data.get("plan"))
            environments = self.status()["active"]
            require(
                all(t["language"] in environments for t in plan["programs"].values()),
                "所需语言环境未启用",
            )
            for role, program in plan["programs"].items():
                require(
                    build_for_slot(plan, role)
                    in environments[program["language"]].get("supports", ["release"]),
                    "此构建未通过隔离环境自检",
                )
        with self.lock:
            item = self.jobs.get(task)
            if not item and starting:
                active = [j for j in self.jobs.values() if j.result is None]
                if len(active) >= MAX_ACTIVE or any(j.owner == owner for j in active):
                    raise Unavailable("隔离节点正忙，请稍后重试")
                if len(self.jobs) >= 24:
                    raise Unavailable("隔离节点等待结果回收")
                item = self.jobs[task] = Job(owner)
                threading.Thread(target=self._run, args=(item, plan, environments), daemon=True).start()
            require(item and item.owner == owner, "找不到当前用户的任务")
            if path == "/debug":
                ticket = number(data.get("ticket"), 1, MAX_STOPS, "断点编号")
                action = choice(data.get("action"), ACTIONS, "调试操作")
                require(
                    item.state == "running"
                    and not item.cancel.is_set()
                    and item.pause
                    and ticket == item.pause["ticket"]
                    and item.actions.empty(),
                    "断点已过期，请读取当前状态",
                )
                item.pause = None
                item.actions.put_nowait(action)
                return {"accepted": True}
            item.lease = time.monotonic()
            if path == "/forget":
                require(item.result is not None, "任务尚未停止")
                del self.jobs[task]
                return {"ok": True}
            if path == "/cancel" and item.result is None:
                item.cancel.set()
                item.state = "cancelling"
            return {
                "state": item.state,
                "done": item.done,
                "total": item.total,
                "result": item.result,
                "pause": item.pause,
            }

    def collect(self):
        self.cache.expire()
        current = time.monotonic()
        with self.lock:
            for key, item in list(self.jobs.items()):
                if current - item.lease > 30 and item.result is None:
                    item.cancel.set()
                if current - item.lease > 90 and item.result is not None:
                    del self.jobs[key]

    def stop(self):
        with self.lock:
            remaining = [item for item in self.jobs.values() if item.result is None]
            for item in remaining:
                item.cancel.set()
        end = time.monotonic() + 20
        while time.monotonic() < end and any(item.result is None for item in remaining):
            time.sleep(0.1)


class Router(BaseHTTPRequestHandler):
    server_version = "CodeBench"
    sys_version = ""

    def log_message(self, format, *args):
        # Do not log paths, credentials, submitted data or compiler diagnostics.
        pass

    def reply(self, code, data):
        body = encode(data)
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.close_connection = True
        try:
            lengths = self.headers.get_all("Content-Length", [])
            require(
                len(lengths) == 1
                and lengths[0].isdigit()
                and not self.headers.get("Transfer-Encoding"),
                "请明确报文长度",
            )
            count = int(lengths[0])
            require(2 <= count <= MAX_PAYLOAD, "报文过大")
            require(self.headers.get("Content-Type") == "application/json", "仅接受 JSON")
            raw = self.rfile.read(count)
            require(len(raw) == count, "内容不完整")
            data = json.loads(raw.decode())
            encode(data)
            service = self.server.service
            if isinstance(service, Manager):
                if self.path == "/admin":
                    obj(data, ("action", "language"))
                    result = service.submit(data.get("action"), data.get("language"), background=True)
                else:
                    require(self.path == "/status", "未知管理请求")
                    obj(data, ())
                    result = service.status()
            else:
                result = service.handle(self.path, data)
            self.reply(200, result)
        except Invalid as exc:
            self.reply(400, {"error": str(exc)})
        except Unavailable as exc:
            self.reply(503, {"error": str(exc)})
        except (ValueError, TypeError, RecursionError, OverflowError):
            self.reply(400, {"error": "报文格式不正确"})
        except (OSError, RuntimeError):
            self.reply(503, {"error": "节点服务暂不可用"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # SO_REUSEADDR on Windows permits competing listeners. A stale service
    # must fail startup loudly instead of winning a random subset of jobs.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, address, tls, allowed, service):
        super().__init__(address, Router)
        self.tls, self.allowed, self.service = tls, allowed, service
        self.capacity = threading.BoundedSemaphore(8)

    def verify_request(self, request, address):
        return address[0] in self.allowed and self.capacity.acquire(blocking=False)

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(10)
            with self.tls.wrap_socket(request, server_side=True) as connection:
                subject = {k: v for group in connection.getpeercert()["subject"] for k, v in group}
                if subject.get("commonName") == "codebench-dispatcher":
                    self.finish_request(connection, client_address)
        except OSError:
            pass
        finally:
            self.shutdown_request(request)
            self.capacity.release()

    def handle_error(self, request, client_address):
        pass


def server_config(cert_dir):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=cert_dir / "ca.pem")
    context.load_cert_chain(cert_dir / "server.pem", cert_dir / "server.key")
    return context


def main(manager=False):
    node_path()
    host = private_ip(os.environ.get("CODEBENCH_NODE_IP", "127.0.0.1"))
    clients = {
        private_ip(ip.strip()) for ip in os.environ.get("CODEBENCH_CLIENT_IPS", "127.0.0.1").split(",")
    }
    cert_dir = Path(os.environ["CODEBENCH_NODE_TLS"])
    if not cert_dir.is_absolute():
        raise SystemExit("请使用独立的服务端证书绝对路径")
    tls = server_config(cert_dir)
    port = int(
        os.environ.get("CB_MANAGER_PORT", "9444")
        if manager
        else os.environ.get("CB_RUNNER_PORT", "9443")
    )
    service = Manager() if manager else Scheduler()

    def maintain():
        ticks = 0
        while True:
            try:
                service.collect()
                if not manager and ticks % 6 == 0:
                    sweep_expired()
            except (Unavailable, OSError):
                pass
            time.sleep(5)
            ticks += 1

    with Server((host, port), tls, clients, service) as server:
        threading.Thread(target=maintain, daemon=True).start()
        print("CodeBench " + ("manager" if manager else "runner") + f" {host}:{port}", flush=True)

        def interrupt(*_):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, interrupt)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if not manager:
                service.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CodeBench 私有隔离节点")
    parser.add_argument("--manager", action="store_true", help="单独启动受信语言管理服务")
    main(parser.parse_args().manager)
