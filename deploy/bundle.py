"""Build a private, locally distributed Linux release from reviewed Git files.

Supply a docker-save archive containing the two public-facing service images.
User databases, client keys, certificates and runtime settings are never read.
"""

import argparse
import hashlib
import json
import os
import posixpath
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def inspect_saved(path, version):
    expected = {f"codebench-web:{version}", f"codebench-proxy:{version}"}
    actual = set()
    with tarfile.open(path, mode="r:") as archive:
        items = json.load(archive.extractfile("manifest.json"))
        if len(items) != 2:
            raise ValueError("只允许站点和代理两个成品镜像。")
        for row in items:
            actual.update(row.get("RepoTags") or [])
            config = json.load(archive.extractfile(row["Config"]))
            if config["os"] != "linux" or config["architecture"] != "amd64":
                raise ValueError("镜像平台不匹配。")
            if config["config"]["User"] != "10001:10001":
                raise ValueError("成品必须使用非特权用户。")
            if any(
                s.startswith(("CB_SECRET_KEY=", "CB_AI_", "CB_RUNNER_IP="))
                for s in config["config"]["Env"]
            ):
                raise ValueError("拒绝含运行时密钥配置的镜像。")
    if expected != actual:
        raise ValueError(f"版本标签不一致，实际为 {sorted(actual)}。")


def portable_links(doc, data, selected):
    """Keep valid operator links and reduce source-only links to plain captions."""

    def reference(link):
        url = link[2]
        if url.startswith(("https://", "http://", "#")):
            return link[0]
        dest = posixpath.normpath(posixpath.join(posixpath.dirname(doc), url.split("#")[0]))
        if dest == "deploy/OFFLINE.md":
            return f"[{link[1]}](../README.md)"
        return link[0] if dest in selected else link[1]

    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", reference, data.decode()).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    args = parser.parse_args()
    version = json.loads(git("show", "HEAD:web/package.json"))["version"]
    head = git("rev-parse", "HEAD").decode().strip()
    if git("status", "--porcelain", "--untracked-files=no"):
        raise RuntimeError("请先保存经过验证的源码版本。")
    inspect_saved(args.images, version)
    target = ROOT / "releases"
    target.mkdir(mode=0o700, exist_ok=True)
    title = f"CodeBench-{version}-linux-amd64-{head[:8]}"
    package = target / (title + ".zip")
    if package.exists():
        raise RuntimeError("当前发布包已存在。")
    tracked = git("ls-files", "-z").decode().split("\0")
    allowed = {
        ".env.example",
        "compose.yaml",
        "deploy/prepare.py",
        "deploy/Caddyfile",
        "deploy/linux-amd64.lock",
        "docs/SECURITY.md",
        "deploy/OFFLINE.md",
        "docs/DEPLOYMENT.md",
        "docs/AI.md",
        "docs/RUNNER.md",
        "docs/RUNNER_API.md",
        "docs/ARCHIVE.md",
        "docs/STUDY.md",
        "docs/screenshots/original-bank.png",
        "docs/screenshots/original-mobile.png",
        "docs/screenshots/study-today.png",
        "docs/screenshots/study-catalog-dark.png",
        "docs/screenshots/study-lesson.png",
        "docs/screenshots/study-note.png",
        "docs/screenshots/study-paper.png",
    }
    allowed.update(
        k
        for k in tracked
        if k.startswith("runner/")
        and "/tests/" not in k
        and k.endswith((".py", ".cpp", ".hpp", ".service", ".example"))
    )
    entries = {"version": version, "commit": head, "files": {}}
    with tempfile.TemporaryDirectory(dir=target) as temp:
        result = Path(temp) / package.name
        with ZipFile(result, mode="x", compression=ZIP_DEFLATED, compresslevel=6) as zipfile:
            for name in sorted(allowed):
                data = git("show", "HEAD:" + name)
                if name == "deploy/OFFLINE.md":
                    name = "README.md"
                    data = data.replace(b"](../docs/", b"](docs/")
                if name.endswith(".md"):
                    data = portable_links(name, data, allowed)
                if name == ".env.example":
                    data = data.replace(b"codebench-web:local", f"codebench-web:{version}".encode())
                    data = data.replace(b"codebench-proxy:local", f"codebench-proxy:{version}".encode())
                zipfile.writestr(title + "/" + name, data)
                entries["files"][name] = hashlib.sha256(data).hexdigest()
            for path, name in [
                (args.images, "images.tar"),
                (ROOT / "web/dist/THIRD_PARTY_NOTICES.txt", "THIRD_PARTY_NOTICES.txt"),
                (ROOT / ".cache/caddy-LICENSE", "CADDY-LICENSE"),
            ]:
                entries["files"][name] = sha(path)
                zipfile.write(path, title + "/" + name)
            zipfile.writestr(
                title + "/manifest.json", json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
            )
        with ZipFile(result) as check:
            if check.testzip() is not None:
                raise RuntimeError("发布包校验失败。")
            for name, expected in entries["files"].items():
                with check.open(title + "/" + name) as data:
                    if hashlib.file_digest(data, "sha256").hexdigest() != expected:
                        raise RuntimeError("发布文件校验失败。")
        os.replace(result, package)
    checksum = sha(package)
    package.with_suffix(".zip.sha256").write_text(
        checksum + "  " + package.name + "\n", encoding="ascii"
    )
    print(f"{package.name} ({package.stat().st_size} bytes) SHA256 {checksum}")


if __name__ == "__main__":
    main()
