"""Prepare a release on a trusted build machine, not in the Web service.

Only official, pinned Python wheels, a fixed Caddy release and the checked-in npm
lock are used. Rerun with --offline to verify local artifacts without a download.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
CADDY = "caddy_2.11.9_linux_amd64.tar.gz"
DIGEST = "5b8cb7faf8726a2028ad96a66e54e6e81e8f361bc6175e5d22bbd997cc5177fb"


def run(args, cwd=ROOT):
    subprocess.run(args, check=True, cwd=cwd)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch_caddy(offline):
    path = CACHE / CADDY
    if not path.exists() and not offline:
        with tempfile.TemporaryDirectory(dir=CACHE) as temp:
            downloaded = Path(temp) / CADDY
            url = "https://github.com/caddyserver/caddy/releases/download/v2.11.9/" + CADDY
            with urllib.request.urlopen(url, timeout=90) as response, downloaded.open("xb") as out:
                shutil.copyfileobj(response, out)
            if digest(downloaded) != DIGEST:
                raise RuntimeError("Caddy 下载校验失败。")
            downloaded.replace(path)
    if not path.exists() or digest(path) != DIGEST:
        raise RuntimeError("缺少已核验的 Caddy 官方发布包。")
    with tarfile.open(path, "r:gz") as archive:
        entry = archive.getmember("caddy")
        if not entry.isfile() or entry.size > 200 * 1024 * 1024:
            raise RuntimeError("Caddy 发布包结构错误。")
        with archive.extractfile("LICENSE") as license_file:
            (CACHE / "caddy-LICENSE").write_bytes(license_file.read())
        with archive.extractfile(entry) as src, (CACHE / "caddy").open("wb") as out:
            shutil.copyfileobj(src, out)


def dependencies(offline):
    lock = ROOT / "deploy" / "linux-amd64.lock"
    folder = CACHE / "wheels"
    folder.mkdir(parents=True, exist_ok=True)
    if not offline:
        run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--require-hashes",
                "--python-version",
                "3.13",
                "--implementation",
                "cp",
                "--platform",
                "manylinux_2_28_x86_64",
                "--platform",
                "manylinux_2_17_x86_64",
                "--platform",
                "manylinux2014_x86_64",
                "--abi",
                "cp313",
                "--abi",
                "abi3",
                "--dest",
                str(folder),
                "-r",
                str(lock),
            ]
        )
    required = {line.split("sha256:")[-1] for line in lock.read_text().splitlines() if line.strip()}
    have = {digest(f) for f in folder.glob("*.whl")}
    if required != have:
        raise RuntimeError("离线 wheel 目录与发布锁不匹配。请检查缺少或过期的文件。")


def initialize(domain, env_file):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,251}[a-z0-9]", domain):
        raise ValueError("需要确切的域名，不含协议或端口。")
    body = (ROOT / ".env.example").read_text(encoding="utf-8")
    body = body.replace("training.example.org", domain).replace(
        "GENERATE_WITH_PREPARE", secrets.token_urlsafe(64)
    )
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(body)
    print("已创建私有环境配置。不要将其提交到版本库。")


def stage():
    """Only a positive list of release files enters Docker's build context."""
    sources = [
        ROOT / name
        for name in (
            ".dockerignore",
            "Dockerfile",
            "manage.py",
            "deploy/Caddyfile",
            "deploy/health.py",
            "deploy/linux-amd64.lock",
            ".cache/caddy",
            ".cache/caddy-LICENSE",
            "runner/__init__.py",
            "runner/address.py",
            "runner/protocol.py",
            "runner/bundle.py",
            "runner/lesson.py",
            "runner/comparison.py",
            "runner/reduction.py",
        )
    ]
    for module in ("codebench", "core", "curriculum", "tutor", "runs"):
        for file in sorted((ROOT / module).rglob("*.py")):
            rel = file.relative_to(ROOT)
            if "tests" in rel.parts or file.name.startswith("test"):
                continue
            if module == "curriculum" and file.name in (
                "verify_cpp.py",
                "oracle_cases.py",
                "small_cases.py",
                "__main__.py",
                "report.py",
            ):
                continue
            sources.append(file)
    sources.extend(sorted((CACHE / "wheels").glob("*.whl")))
    sources.extend(f for f in sorted((ROOT / "web/dist").rglob("*")) if f.is_file())
    folder = CACHE / "release"
    if folder.is_symlink() or folder.resolve().parent != CACHE.resolve():
        raise RuntimeError("独立构建目录不可指向其他位置。")
    folder.mkdir(exist_ok=True)
    manifest = folder / "stage.json"
    owned = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
    entries = {}
    for item in sources:
        if item.is_symlink() or item.resolve() != item.absolute():
            raise RuntimeError(f"构建输入不能是链接：{item.name}")
        key = item.relative_to(ROOT).as_posix()
        entries[key] = digest(item)
    for old in folder.rglob("*"):
        if old.is_symlink() or not old.resolve().is_relative_to(folder.resolve()):
            raise RuntimeError("构建目录含不受信链接。")
        if old.is_file() and old != manifest:
            key = old.relative_to(folder).as_posix()
            if key not in entries:
                if key not in owned or digest(old) != owned[key]:
                    raise RuntimeError("独立构建目录有额外文件，请检查来源。")
                old.unlink()
    for key, sha in entries.items():
        dest = folder / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and digest(dest) == sha:
            continue
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as temp:
            with (ROOT / key).open("rb") as source:
                shutil.copyfileobj(source, temp)
        if digest(Path(temp.name)) != sha:
            raise RuntimeError("发布文件在构建时发生变化，请重新准备。")
        os.replace(temp.name, dest)
    manifest.write_text(json.dumps(entries, indent=2, sort_keys=True), encoding="utf-8")
    print(f"发布目录包含 {len(entries)} 个白名单文件。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", metavar="DOMAIN", help="为一个新站点创建环境文件，不覆盖现有文件")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--skip-web", action="store_true", help="使用已经构建的前端产物")
    parser.add_argument("--config-only", action="store_true")
    opts = parser.parse_args()
    if opts.init:
        initialize(opts.init, opts.env_file)
    if opts.config_only:
        return
    CACHE.mkdir(exist_ok=True)
    dependencies(opts.offline)
    fetch_caddy(opts.offline)
    if not opts.skip_web:
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            raise RuntimeError("请安装 Node.js 和 npm。")
        run(
            [npm, "ci", "--no-audit", "--no-fund"] + (["--offline"] if opts.offline else []),
            ROOT / "web",
        )
        run([npm, "run", "build"], ROOT / "web")
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        raise RuntimeError("缺少 Web 生产构建。")
    stage()
    print("构建依赖已核验。现在可用 Docker Compose 构建。")


if __name__ == "__main__":
    main()
