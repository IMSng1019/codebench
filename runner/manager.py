"""Offline-capable toolchain installer for a dedicated CodeBench Linux VM.

Only the fixed public base images below can be downloaded. The manager receives
no submitted source files. A release becomes active only after a real smoke run.
"""

import argparse
import hashlib
import io
import json
import os
import re
import tarfile
import threading
import time
import uuid
from pathlib import Path

from .observation import observe
from .protocol import LANGUAGES, MAX_BUDGET, BudgetExceeded, Invalid, Unavailable, choice, program
from .sandbox import IMAGE_ID, Lifetime, Sandbox, docker, inspect_engine, node_path

# Official Docker Library manifests, linux/amd64, verified 2026-12-28.
GCC = "docker.io/library/gcc@sha256:d7ba5f5bf309d1cc95c1b9513ed347af37cc999388ec0834e323a3390d27a356"
PYTHON = (
    "docker.io/library/python@sha256:493c6c74ffc9a9c235ac232846b1fef2820e08dcdf3ac3218b31a9ca074ff66d"
)
CATALOG = {
    "cpp17": {"label": "GNU++17", "source": GCC, "tag": "15-trixie", "download": 553481023},
    "cpp20": {"label": "GNU++20", "source": GCC, "tag": "15-trixie", "download": 553481023},
    "python3": {"label": "Python 3", "source": PYTHON, "tag": "3.13-slim-trixie", "download": 43107796},
}
ACTIONS = ("install", "disable", "enable", "rollback", "uninstall")
IMAGE_LABEL = "app.codebench.runtime"
OWNER_LABEL = "app.codebench.registry"
SMOKE = {
    "cpp17": "#include <iostream>\nstatic_assert(__cplusplus == 201703L);\nint main(){std::cout<<17;}",
    "cpp20": "#include <iostream>\nstatic_assert(__cplusplus >= 202002L);\nint main(){std::cout<<20;}",
    "python3": "import sys\nassert sys.version_info[:2]==(3,13)\nprint(3)\n",
}


def registry_path():
    return node_path() / "registry.json"


def registry_identity():
    """Only this registry can retire the derived images that it created."""
    canonical = os.path.normcase(str(registry_path().resolve()))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _owned_tag(owner, fingerprint):
    if not (re.fullmatch("[a-f0-9]{24}", owner) and re.fullmatch("[a-f0-9]{64}", fingerprint)):
        raise Unavailable("镜像归属或指纹格式不正确")
    return f"codebench-runtime:{owner}-{fingerprint}"


def read_registry():
    path = registry_path()
    if not path.exists():
        return {"active": {}, "previous": {}, "pending": []}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        for entries in (value["active"], value["previous"]):
            for lang, env in entries.items():
                if (
                    lang not in LANGUAGES
                    or not IMAGE_ID.fullmatch(env["image"])
                    or type(env["enabled"]) is not bool
                ):
                    raise ValueError
        return value
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        raise Unavailable("语言注册表不可用，已拒绝新任务") from exc


def _save(registry):
    path = registry_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8") as f:
            json.dump(registry, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _inspect(ref):
    raw = docker(["image", "inspect", ref], allow_failure=True)
    if not raw:
        return None
    result = json.loads(raw)[0]
    if (
        result["Os"] != "linux"
        or result["Architecture"] != "amd64"
        or result["Config"].get("Volumes")
        or not IMAGE_ID.fullmatch(result["Id"])
    ):
        raise Unavailable("镜像平台、挂载约定或标识核验失败")
    return result


def _local_tag(ref):
    if ref not in (GCC, PYTHON):
        raise Invalid("不支持的基础镜像")
    return "localhost/codebench-pinned:" + ref.split("@sha256:", 1)[1]


def _pin_local(ref, item):
    # BuildKit resolves digest-based FROM names against the remote registry
    # even with every layer cached. Bind a local tag only *after* the official
    # source and digest match. Never overwrite a mismatching existing tag.
    name = _local_tag(ref)
    existing = _inspect(name)
    if not existing:
        docker(["image", "tag", item["Id"], name])
        existing = _inspect(name)
    if not existing or existing["Id"] != item["Id"]:
        raise Unavailable("固定来源与本地镜像标识不一致，请管理员核对缓存")


def _base(ref):
    _local_tag(ref)
    item = _inspect(ref)
    if not item:
        try:
            docker(["pull", "--platform=linux/amd64", ref], timeout=1200)
        except Unavailable as exc:
            raise Unavailable("受信镜像下载失败，请检查镜像源网络和剩余空间后重试") from exc
        item = _inspect(ref)
    if not item or not any(
        name in (ref, ref.removeprefix("docker.io/library/"), ref.removeprefix("docker.io/"))
        for name in item.get("RepoDigests", [])
    ):
        raise Unavailable("固定来源或镜像摘要不匹配，已拒绝安装")
    _pin_local(ref, item)
    return item


def _archive(ref):
    recipe = f"""FROM {_local_tag(GCC)} AS helper
WORKDIR /tmp
COPY task.cpp trace.cpp observe.cpp flush.cpp ./
USER 65534:65534
RUN ["/usr/local/bin/g++","-std=c++17","-O2","-Wall","-static","task.cpp","-o","/tmp/cbtask"]
RUN ["/usr/local/bin/g++","-std=c++17","-O2","-c","trace.cpp","-o","/tmp/cbtrace.o"]
RUN ["/usr/local/bin/g++","-std=c++17","-O2","-c","flush.cpp","-o","/tmp/cbflush.o"]
RUN ["/usr/local/bin/g++","-std=c++17","-O2","-idirafter","/usr/lib/gcc/x86_64-linux-gnu/14/include","-c","observe.cpp","-o","/tmp/cbobserve.o"]
FROM {_local_tag(ref)}
COPY --from=helper /tmp/cbtask /usr/local/bin/cbtask
COPY --from=helper /tmp/cbtrace.o /usr/local/lib/cbtrace.o
COPY --from=helper /tmp/cbflush.o /usr/local/lib/cbflush.o
COPY --from=helper /tmp/cbobserve.o /usr/local/lib/cbobserve.o
COPY observe.hpp /usr/local/lib/cbobserve.hpp
COPY observe.py /usr/local/lib/cbobserve.py
WORKDIR /work
USER 65534:65534
ENTRYPOINT ["/usr/local/bin/cbtask"]
CMD []
"""
    ctx = io.BytesIO()
    root = Path(__file__).with_name("image")
    with tarfile.open(fileobj=ctx, mode="w") as tar:
        for name in (
            "Dockerfile",
            "task.cpp",
            "trace.cpp",
            "flush.cpp",
            "observe.cpp",
            "observe.hpp",
            "observe.py",
        ):
            data = (
                recipe.encode()
                if name == "Dockerfile"
                else (root / name).read_bytes().replace(b"\r\n", b"\n")
            )
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o444
            tar.addfile(info, io.BytesIO(data))
    return ctx.getvalue()


def _build(language, base):
    ref = CATALOG[language]["source"]
    archive = _archive(ref)
    fingerprint = hashlib.sha256(archive).hexdigest()
    owner = registry_identity()
    tag = _owned_tag(owner, fingerprint)
    info = _inspect(tag)
    if not info:
        docker(
            [
                "build",
                "--builder=default",
                "--network=none",
                "--pull=false",
                "--tag",
                tag,
                "--label",
                f"{IMAGE_LABEL}={fingerprint}",
                "--label",
                f"{OWNER_LABEL}={owner}",
                "-",
            ],
            timeout=300,
            data=archive,
        )
        info = _inspect(tag)
    if (
        not info
        or (info["Config"].get("Labels") or {}).get(IMAGE_LABEL) != fingerprint
        or (info["Config"].get("Labels") or {}).get(OWNER_LABEL) != owner
        or info["RootFS"]["Layers"][: len(base["RootFS"]["Layers"])] != base["RootFS"]["Layers"]
    ):
        raise Unavailable("隔离入口镜像核验失败")
    versions = dict(line.split("=", 1) for line in base["Config"].get("Env", []) if "=" in line)
    version = versions.get("PYTHON_VERSION" if language == "python3" else "GCC_VERSION")
    if not version:
        raise Unavailable("镜像没有可核对的工具链版本")
    return {
        "source": ref,
        "image": info["Id"],
        "version": version,
        "enabled": True,
        "fingerprint": fingerprint,
        "owner": owner,
        "size": info["Size"],
        "installedAt": int(time.time()),
    }


def _smoke(language, env):
    verify_image(env)
    source = SMOKE[language]
    entry = "main.py" if language == "python3" else "main.cpp"
    task = program(
        {"id": "main", "role": "main", "language": language, "entry": entry, "sources": [entry]},
        {entry: source},
    )
    executor = Sandbox("toolchain-smoke", {language: env}, Lifetime(75))
    _, binary = executor.compile(task, clean=True)
    if binary is None:
        raise Unavailable("工具链编译自检失败")
    result = executor.run(binary, "", 2000)
    if (
        result["verdict"] != "OK"
        or result["stdout"].strip() != {"cpp17": "17", "cpp20": "20", "python3": "3"}[language]
    ):
        raise Unavailable("工具链运行自检失败")
    supports = ["release"]
    # Optional diagnostics cannot cause a working release environment to be
    # advertised as broken, or accidentally enable an untested capability.
    for build in ("observe",) if language == "python3" else ("observe", "debug", "asan", "ubsan"):
        try:
            probe = Sandbox("diagnostic-smoke", {language: env}, Lifetime(50))
            _, diagnostic = probe.compile(task, build, clean=True)
            if diagnostic is None:
                continue
            if build == "observe":
                inspected = observe(
                    probe,
                    diagnostic,
                    {"breakpoints": [], "budget": 15, "cases": [{"name": "自检", "input": ""}]},
                    None,
                )
                if inspected["verdict"] == "OBSERVED" and inspected["stops"]:
                    supports.append(build)
            else:
                inspected = probe.run(diagnostic, "", 2000)
                if inspected["verdict"] == "OK" and (build != "debug" or inspected.get("trace")):
                    supports.append(build)
        except (Unavailable, Invalid, BudgetExceeded):
            continue
    return supports


def verify_image(env):
    """Do not start an image unless its immutable ID and build identity agree."""
    info = _inspect(env["image"])
    if (
        not info
        or info["Id"] != env["image"]
        or not env.get("fingerprint")
        or (info["Config"].get("Labels") or {}).get(IMAGE_LABEL) != env["fingerprint"]
        or (env.get("owner") and (info["Config"].get("Labels") or {}).get(OWNER_LABEL) != env["owner"])
        or info["Config"].get("Entrypoint") != ["/usr/local/bin/cbtask"]
        or info["Config"].get("User") != "65534:65534"
    ):
        raise Unavailable("本地语言镜像不存在或核验失败，请重新安装")


def _retire(registry, env):
    # A pre-ownership or copied manifest might refer to another installation's
    # image. Forget the activation but never garbage-collect such an image.
    if env and env.get("owner") == registry_identity():
        registry["pending"].append(
            {
                "image": env["image"],
                "after": int(time.time()) + MAX_BUDGET + 90,
                "fingerprint": env["fingerprint"],
                "owner": env["owner"],
            }
        )


def _collect(registry):
    """Delayed removal protects already-running tasks. Base layers are not owned here."""
    retained = {v["image"] for key in ("active", "previous") for v in registry[key].values()}
    pending = []
    for item in registry["pending"]:
        image = item["image"]
        if image in retained or item.get("owner") != registry_identity():
            continue
        if item["after"] > time.time():
            pending.append(item)
            continue
        if not IMAGE_ID.fullmatch(image):
            continue
        tag = _owned_tag(item["owner"], item["fingerprint"])
        entry = _inspect(tag)
        if not entry or entry["Id"] != image:
            continue
        labels = entry["Config"].get("Labels") or {}
        if labels.get(OWNER_LABEL) == item["owner"] and labels.get(IMAGE_LABEL) == item["fingerprint"]:
            if docker(["image", "rm", "--no-prune", tag], allow_failure=True) is None:
                pending.append(item)
    registry["pending"] = pending


class Manager:
    """Only the manager process writes registry state, one operation at a time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.progress = {}

    def status(self):
        current = read_registry()
        return {
            "catalog": CATALOG,
            "active": current["active"],
            "previous": current["previous"],
            "progress": dict(self.progress),
            "retiring": len(current["pending"]),
        }

    def collect(self):
        if self.lock.acquire(blocking=False):
            try:
                current = read_registry()
                if current["pending"]:
                    _collect(current)
                    _save(current)
            finally:
                self.lock.release()

    def submit(self, action, language, background=False):
        choice(action, ACTIONS, "安装操作")
        choice(language, LANGUAGES, "语言")
        if not self.lock.acquire(blocking=False):
            raise Invalid("另一项语言操作尚在进行")
        self.progress = {"language": language, "action": action, "step": "准备", "percent": 0}
        if background:
            worker = threading.Thread(target=self._apply, args=(action, language, False), daemon=True)
            worker.start()
        else:
            self._apply(action, language, True)
        return self.status()

    def _apply(self, action, lang, strict):
        def progress(step, percent):
            self.progress = {**self.progress, "step": step, "percent": percent}

        try:
            registry = read_registry()
            active, previous = registry["active"], registry["previous"]
            current = active.get(lang)
            if action == "install":
                progress("校验隔离条件", 5)
                inspect_engine()
                progress("核验固定来源并按需下载", 15)
                gcc = _base(GCC)
                base = _base(PYTHON) if lang == "python3" else gcc
                progress("构建并核验隔离入口", 65)
                env = _build(lang, base)
                progress("编译与运行自检", 85)
                env["supports"] = _smoke(lang, env)
                if current and current["image"] != env["image"]:
                    _retire(registry, previous.get(lang))
                    previous[lang] = current
                active[lang] = env
            elif not current:
                raise Invalid("该语言尚未安装")
            elif action == "disable":
                current["enabled"] = False
            elif action == "enable":
                progress("检查环境并运行最小程序", 40)
                inspect_engine()
                current["supports"] = _smoke(lang, {**current, "enabled": True})
                current["enabled"] = True
            elif action == "uninstall":
                _retire(registry, active.pop(lang))
                _retire(registry, previous.pop(lang, None))
            elif action == "rollback":
                if lang not in previous:
                    raise Invalid("没有可回滚的旧版")
                progress("核验旧版并运行最小程序", 40)
                inspect_engine()
                restored = {**previous[lang], "enabled": True}
                restored["supports"] = _smoke(lang, restored)
                active[lang], previous[lang] = restored, current
            _save(registry)
            progress("已完成", 100)
        except Exception as exc:
            self.progress = {
                **self.progress,
                "error": str(exc)
                if isinstance(exc, (Invalid, Unavailable))
                else "语言操作失败，原配置已保留",
            }
            if strict:
                raise
        finally:
            self.lock.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CodeBench 专用隔离节点 · 首次初始化与维护")
    parser.add_argument("action", choices=(*ACTIONS, "status"))
    parser.add_argument("language", choices=LANGUAGES, nargs="?", default="cpp17")
    args = parser.parse_args()
    manager = Manager()
    if args.action != "status":
        manager.submit(args.action, args.language)
    print(json.dumps(manager.status(), indent=2, ensure_ascii=False))
