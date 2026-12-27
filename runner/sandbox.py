"""The only execution backend. Every invocation is a new hardened Linux sandbox.

There is no local compilation path. In-process state contains only opaque bytes
and short-lived, owner-scoped build artifacts. A case cannot read another case.
"""

import hashlib
import json
import math
import os
import queue
import re
import struct
import subprocess
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from .comparison import locations
from .protocol import (
    MAX_BINARY,
    MAX_INPUT,
    MAX_OUTPUT,
    MIB,
    NORMAL_OUTPUT,
    BudgetExceeded,
    Cancelled,
    Unavailable,
    choice,
    require,
    validate_program,
)

IMAGE_ID = re.compile(r"sha256:[a-f0-9]{64}\Z")
_STAGE_END = re.compile(rb"\nCBEND (-?\d{1,4}) (\d{1,10}) (\d{1,12}) (\d{1,3}) ([01]) ([01])\n\Z")
_PC = re.compile(r"\nCBPC ([0-9a-f]{1,16})\n")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LABEL = "app.codebench.task=v1"
STDERR_LIMIT = 128 * 1024
BUILD_TIMEOUT_MS = 25000


def node_path():
    path = os.environ.get("CODEBENCH_NODE_DIR")
    if (
        os.environ.get("CODEBENCH_NODE") != "isolated-linux-vm"
        or not path
        or not Path(path).is_absolute()
    ):
        raise Unavailable("尚未指定专用隔离节点或安全目录，拒绝执行")
    return Path(path)


def cli(args):
    """Use a fresh Docker client config, never forward user proxies or credentials."""
    root = node_path()
    config = root / "empty-client"
    config.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (config / "config.json").exists():
        raise Unavailable("运行器客户端配置目录应保持为空")
    base = ["docker", "--config", str(config)]
    socket = os.environ.get("CODEBENCH_ENGINE_SOCKET", "")
    if socket:
        if not (
            re.fullmatch(r"unix:///run/(?:user/[0-9]+/)?docker\.sock", socket)
            or socket in ("npipe:////./pipe/dockerDesktopLinuxEngine", "npipe:////./pipe/docker_engine")
        ):
            raise Unavailable("仅支持专用虚拟机的本地容器引擎")
        base.extend(["--host", socket])
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "PATHEXT",
            "WINDIR",
            "COMSPEC",
            "TEMP",
            "TMP",
            "TMPDIR",
            "HOME",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "PROGRAMDATA",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "PROGRAMW6432",
            "XDG_RUNTIME_DIR",
        }
    }
    return base + list(args), env


def docker(args, *, timeout=10, data=b"", allow_failure=False):
    command, env = cli(args)
    try:
        res = subprocess.run(
            command,
            env=env,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            timeout=timeout,
            creationflags=FLAGS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise Unavailable("容器引擎不可用或响应超时") from exc
    if res.returncode:
        if allow_failure:
            return None
        raise Unavailable(f"容器引擎 {args[0]} 操作失败，请检查专用节点")
    return res.stdout


def inspect_engine():
    """Refuse a non-Linux daemon, insecure default profile or missing cgroups."""
    try:
        info = json.loads(docker(["info", "--format", "{{json .}}"], timeout=8))
    except (TypeError, ValueError) as exc:
        raise Unavailable("无法读取容器引擎配置") from exc
    if not (
        info.get("OSType") == "linux"
        and info.get("Architecture") in ("x86_64", "amd64")
        and str(info.get("CgroupVersion")) == "2"
        and all(
            info.get(field) is True
            for field in ("MemoryLimit", "SwapLimit", "PidsLimit", "CpuCfsQuota")
        )
        and any(
            "name=seccomp" in item and "unconfined" not in item
            for item in info.get("SecurityOptions", [])
        )
    ):
        raise Unavailable("缺少 linux/amd64、cgroup v2 资源限制或 seccomp，运行已关闭")
    return info["ServerVersion"]


def flags(name, image, compile_stage, timeout_ms):
    if not IMAGE_ID.fullmatch(image) or not re.fullmatch(r"cb-task-[a-f0-9]{32}", name):
        raise Unavailable("未核验的运行环境")
    memory = 1024 if compile_stage else 256
    cpu = min(25 if compile_stage else 5, max(1, math.ceil(timeout_ms / 1000)))
    return [
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        "--name",
        name,
        "--label",
        LABEL,
        "--label",
        f"app.codebench.expires={int(time.time()) + max(90, math.ceil(timeout_ms / 1000) + 30)}",
        "--entrypoint=/usr/local/bin/cbtask",
        "--user=65534:65534",
        "--read-only",
        "--network=none",
        "--ipc=none",
        "--cgroupns=private",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--log-driver=none",
        "--stop-timeout=0",
        "--tmpfs=/work:rw,exec,nosuid,nodev,size=128m,uid=65534,gid=65534,mode=0700",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=96m,uid=65534,gid=65534,mode=0700",
        "--pids-limit=32",
        "--cpus=1",
        f"--memory={memory}m",
        f"--memory-swap={memory}m",
        f"--ulimit=cpu={cpu}:{cpu + 1}",
        "--ulimit=core=0:0",
        "--ulimit=nofile=128:128",
        "--ulimit=stack=67108864:67108864",
        "--ulimit=fsize=12582912:12582912",
        image,
    ]


def _field(data):
    if isinstance(data, str):
        data = data.encode()
    return struct.pack("<I", len(data)) + data


def packet(stage, program, build, files, timeout_ms):
    head = b"".join(_field(x) for x in (stage, program["language"], build, program["entry"]))
    return (
        head
        + struct.pack("<II", timeout_ms, len(files))
        + b"".join(_field(path) + _field(contents) for path, contents in files.items())
    )


def remove_task(name):
    if not re.fullmatch(r"cb-task-[a-f0-9]{32}", name):
        raise Unavailable("任务标识错误")
    _ = docker(["container", "rm", "--force", name], timeout=6, allow_failure=True)


def sweep_expired():
    lines = docker(
        [
            "container",
            "ls",
            "--all",
            "--filter",
            f"label={LABEL}",
            "--format",
            '{{.Names}} {{.Label "app.codebench.expires"}}',
        ]
    )
    for entry in lines.decode("ascii", "replace").splitlines():
        parts = entry.split()
        if (
            len(parts) == 2
            and re.fullmatch(r"cb-task-[a-f0-9]{32}", parts[0])
            and parts[1].isdecimal()
            and int(parts[1]) < time.time()
        ):
            remove_task(parts[0])


class Lifetime:
    def __init__(self, seconds, cancel=None):
        self.cancel = cancel if cancel is not None else threading.Event()
        self.deadline = time.monotonic() + seconds

    def check(self):
        if self.cancel.is_set():
            raise Cancelled
        if time.monotonic() >= self.deadline:
            raise BudgetExceeded


class Capsule:
    """Bound stdin, stdout and stderr independently. Never use a TTY or shell."""

    def __init__(
        self,
        lifetime,
        image,
        stage,
        program,
        build,
        files,
        timeout_ms,
        stdin,
        interactive=False,
        output_limit=NORMAL_OUTPUT,
    ):
        lifetime.check()
        self.lifetime = lifetime
        self.name = "cb-task-" + uuid.uuid4().hex
        self.stage = stage
        self.files = program["files"]
        self.program = program
        self.is_binary = stage == "compile" and program["language"] != "python3"
        self.timeout = time.monotonic() + 12 + timeout_ms / 1000
        cap = MAX_INPUT if program["role"] == "generator" else MAX_OUTPUT
        self.limit = MAX_BINARY if self.is_binary else min(cap, output_limit)
        self.out, self.err = bytearray(), bytearray()
        self.excess = threading.Event()
        self.input = queue.Queue(maxsize=260)
        self.chunks = queue.Queue(maxsize=300) if interactive else None
        self.input.put(packet(stage, program, build, files, timeout_ms) + stdin.encode())
        if not interactive:
            self.input.put(None)
        self.stopped = False
        command, env = cli(flags(self.name, image, stage == "compile", timeout_ms))
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                creationflags=FLAGS,
                shell=False,
                bufsize=0,
            )
        except OSError as exc:
            raise Unavailable("未找到容器引擎，拒绝执行") from exc
        self.threads = [
            threading.Thread(target=self._write, daemon=True),
            threading.Thread(
                target=self._read, args=(self.process.stdout, self.out, self.limit), daemon=True
            ),
            threading.Thread(
                target=self._read, args=(self.process.stderr, self.err, STDERR_LIMIT), daemon=True
            ),
        ]
        for thread in self.threads:
            thread.start()

    def _write(self):
        with self.process.stdin as stream:
            try:
                while True:
                    buf = self.input.get()
                    if buf is None:
                        return
                    tail = memoryview(buf)
                    while len(tail):
                        written = stream.write(tail)
                        if not written:
                            return
                        tail = tail[written:]
            except (BrokenPipeError, OSError, ValueError):
                return

    def _read(self, stream, output, limit):
        with stream:
            try:
                while data := stream.read(16384):
                    output.extend(data[: limit - len(output) + 1])
                    if len(output) > limit:
                        self.excess.set()
                        return
                    stream_of_interest = self.err if self.stage == "observe" else self.out
                    if output is stream_of_interest and self.chunks is not None:
                        try:
                            self.chunks.put_nowait(data)
                        except queue.Full:
                            self.excess.set()
                            return
            except (ValueError, OSError):
                self.excess.set()

    def check(self):
        self.lifetime.check()
        if time.monotonic() >= self.timeout:
            raise Unavailable("隔离节点启动或回收超时")
        return self.process.poll() is not None or self.excess.is_set()

    def finish(self):
        while not self.check():
            self.lifetime.cancel.wait(0.012)
        if self.excess.is_set():
            self.stop()
        for thread in self.threads[1:]:
            thread.join(2)
            if thread.is_alive():
                raise Unavailable("隔离输出流未关闭")
        return self._capture()

    def _capture(self):
        err = bytes(self.err[:STDERR_LIMIT])
        stdout = bytes(self.out[: self.limit])
        meta = _STAGE_END.search(err)
        ms = memory = exit_code = signal = None
        if self.excess.is_set():
            verdict = "OLE"
        elif self.process.returncode == 137:
            verdict = "MLE"
        elif self.process.returncode or not meta:
            # Avoid forwarding Docker daemon diagnostics (may include host paths).
            raise Unavailable("隔离环境未通过检查或容器异常退出")
        else:
            exit_code, ms, memory, signal, timed_out, oom = map(int, meta.groups())
            err = err[: meta.start()]
            if exit_code == 125 and err.startswith(b"CBGUARD "):
                raise Unavailable("隔离功能或工具链缺失，任务已停止")
            if oom:
                verdict = "MLE"
            elif timed_out or signal == 24:
                verdict = "TLE"
            elif signal == 25:
                verdict = "OLE"
            elif exit_code != 0:
                verdict = "CE" if self.stage == "compile" else "RE"
            else:
                verdict = "OK"
        stderr = err.decode("utf-8", "replace")
        if self.is_binary:
            data = ""
        else:
            try:
                data = stdout.decode()
                if "\0" in data:
                    raise ValueError
            except ValueError:
                data = stdout.decode("utf-8", "replace").replace("\0", "�")
                if verdict == "OK":
                    verdict, stderr = "RE", stderr + "\n仅支持 UTF-8 文本输出"
        item = {
            "verdict": verdict,
            "stdout": data,
            "stderr": stderr,
            "timeMs": ms,
            "memoryKiB": memory,
            "exitCode": exit_code,
            "signal": signal,
            "truncated": self.excess.is_set(),
            "locations": locations(stderr, self.files),
        }
        return item, stdout if self.is_binary else b""

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        try:
            self.input.put_nowait(None)
        except queue.Full:
            pass
        if self.process.poll() is None:
            try:
                remove_task(self.name)
            finally:
                if self.process.poll() is None:
                    self.process.kill()
                    self.process.wait(timeout=5)
                # A cancel may have raced the initial 'run' request.
                remove_task(self.name)
        for thread in self.threads:
            thread.join(1)

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        self.stop()


@dataclass(frozen=True)
class Executable:
    program: dict
    build: str
    image: str
    binary: bytes
    key: str

    @property
    def files(self):
        return (
            self.program["files"]
            if self.program["language"] == "python3"
            else {"program.bin": self.binary}
        )


def digest(program, build, image):
    fields = [
        "cb-artifact-v1",
        image,
        build,
        program["language"],
        program["entry"],
        [(p, program["files"][p]) for p in program["sources"]],
    ]
    return hashlib.sha256(
        json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class BuildCache:
    def __init__(self, capacity=64 * MIB, ttl=900):
        self.entries, self.bytes, self.limit = OrderedDict(), 0, capacity
        self.ttl = ttl
        self.lock = threading.Lock()

    def get(self, owner, key):
        with self.lock:
            entry = self.entries.pop((owner, key), None)
            if entry is None:
                return None
            data, expiry = entry
            if expiry <= time.monotonic():
                self.bytes -= len(data)
                return None
            self.entries[(owner, key)] = data, time.monotonic() + self.ttl
            return data

    def expire(self):
        with self.lock:
            now = time.monotonic()
            while self.entries:
                _, expiry = next(iter(self.entries.values()))
                if expiry > now:
                    break
                self.bytes -= len(self.entries.popitem(last=False)[1][0])

    def put(self, owner, key, data):
        if not data or len(data) > self.limit:
            return
        with self.lock:
            previous, _ = self.entries.pop((owner, key), (b"", 0))
            self.bytes += len(data) - len(previous)
            self.entries[(owner, key)] = data, time.monotonic() + self.ttl
            while self.bytes > self.limit:
                self.bytes -= len(self.entries.popitem(last=False)[1][0])


class Sandbox:
    def __init__(self, owner, languages, lifetime, cache=None):
        self.owner = owner
        self.languages = languages
        self.lifetime = lifetime
        self.cache = cache or BuildCache()

    def compile(self, program, build="release", clean=False):
        program = validate_program(program)
        choice(build, ("release", "debug", "asan", "ubsan", "observe", "flush"), "构建类型")
        lang = program["language"]
        item = self.languages.get(lang)
        if not item or not item.get("enabled"):
            raise Unavailable(f"运行环境 {lang} 尚未启用")
        image = item["image"]
        key = digest(program, build, image)
        binary = None if clean else self.cache.get(self.owner, key)
        report = {
            "id": program["id"],
            "build": build,
            "language": lang,
            "version": item["version"],
            "image": image,
            "hash": key,
            "cacheHit": binary is not None,
            "verdict": "OK",
            "timeMs": 0,
            "stderr": "",
            "locations": [],
        }
        if binary is None:
            with Capsule(
                self.lifetime, image, "compile", program, build, program["files"], BUILD_TIMEOUT_MS, ""
            ) as task:
                capture, binary = task.finish()
            report.update(capture)
            if capture["verdict"] != "OK":
                return report, None
            if lang != "python3":
                require(binary.startswith(b"\x7fELF"), "编译产物格式无效")
                if not clean:
                    self.cache.put(self.owner, key, binary)
        return report, Executable(program, build, image, binary, key)

    def launch(self, executable, stdin, time_ms, interactive=False, output_limit=NORMAL_OUTPUT):
        return Capsule(
            self.lifetime,
            executable.image,
            "flush" if executable.build == "flush" else "execute",
            executable.program,
            executable.build,
            executable.files,
            time_ms,
            stdin,
            interactive=interactive,
            output_limit=output_limit,
        )

    def run(self, executable, stdin, time_ms, output_limit=NORMAL_OUTPUT):
        with self.launch(executable, stdin, time_ms, output_limit=output_limit) as task:
            item, _ = task.finish()
        if executable.build == "debug":
            pcs = _PC.findall(item["stderr"])[:256]
            item["stderr"] = _PC.sub("", item["stderr"])
            if pcs:
                item["trace"] = self.symbols(executable, pcs)
        return item

    def symbols(self, executable, pcs):
        # Treat object files and source mappings as untrusted. Only the sandbox
        # parses binary debug information. The controller accepts no commands.
        with Capsule(
            self.lifetime,
            executable.image,
            "symbols",
            executable.program,
            executable.build,
            executable.files,
            3000,
            "\n".join(pcs) + "\n",
        ) as task:
            capture, _ = task.finish()
        if capture["verdict"] != "OK":
            return []
        trace, rows = [], capture["stdout"].splitlines()
        for func, row in zip(rows[::2], rows[1::2], strict=False):
            source = locations(row, executable.program["files"])
            if source:
                trace.append({"function": func[:100], **source[0]})
        return trace[:256]
