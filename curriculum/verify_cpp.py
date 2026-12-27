"""Offline CI only. Verify our bundled GNU++17 sources in a disposable Linux container.

There is deliberately no option for supplied code, compiler commands, paths,
URLs, profiles, request payloads or user files. This is not the workbench runner.
See curriculum/README.md for isolation requirements.
"""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import PROBLEMS


def _require_ci_container():
    if (
        sys.platform != "linux"
        or not (Path("/.dockerenv").is_file() or Path("/run/.containerenv").is_file())
        or os.geteuid() == 0
    ):
        raise SystemExit("教材验证只允许在独立的非 root Linux 测试容器内执行。")
    interfaces = {path.name for path in Path("/sys/class/net").iterdir()}
    status = dict(
        line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line
    )
    if (
        interfaces != {"lo"}
        or int(status["CapEff"], 16)
        or int(status["NoNewPrivs"]) != 1
        or int(status["Seccomp"]) != 2
    ):
        raise SystemExit("请禁用网络，移除全部 capabilities，启用 no-new-privileges 和 seccomp。")


def _invoke(args, *, cwd, data="", timeout=3):
    return subprocess.run(
        args,
        cwd=cwd,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": str(cwd)},
        input=data,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def _verify():
    _require_ci_container()
    if len(sys.argv) != 1:
        raise SystemExit("教材验证不接收额外参数。")
    problems = [item for item in PROBLEMS.values() if item["kind"] == "code"]
    if not problems:
        raise SystemExit("没有可验证的教材程序。")
    checked = passed = 0
    failures = []
    with TemporaryDirectory(dir="/tmp") as root:
        compiler = _invoke(["g++", "--version"], cwd=root)
        print(compiler.stdout.splitlines()[0], flush=True)
        for task in problems:
            key = task["id"]
            with TemporaryDirectory(dir=root) as work:
                path = Path(work)
                (path / "lesson.cpp").write_text(task["code"], encoding="utf-8")
                try:
                    result = _invoke(
                        [
                            "g++",
                            "-std=gnu++17",
                            "-O2",
                            "-Wall",
                            "-Wextra",
                            "-Werror",
                            "lesson.cpp",
                            "-o",
                            "program",
                        ],
                        cwd=path,
                        timeout=45,
                    )
                except subprocess.TimeoutExpired:
                    failures.append(f"{key} compile timeout")
                    continue
                if result.returncode:
                    failures.append(f"{key} compile error\n{result.stderr[:1500]}")
                    continue
                cases = task["samples"] + task["tests"]
                successful = 0
                for item in cases:
                    checked += 1
                    with TemporaryDirectory(dir=work) as tmp:
                        try:
                            run = _invoke([str(path / "program")], cwd=tmp, data=item["input"])
                        except subprocess.TimeoutExpired:
                            failures.append(f"{key} {item['name']} timeout")
                            continue
                        if run.returncode or run.stderr or run.stdout != item["expected"]:
                            failures.append(
                                f"{key} {item['name']} exit={run.returncode} "
                                f"expected={item['expected'][:200]!r} got={run.stdout[:200]!r} "
                                f"stderr={run.stderr[:300]!r}"
                            )
                        else:
                            successful += 1
                            passed += 1
                print(f"{key} {successful}/{len(cases)}", flush=True)
    print(f"{len(problems)} programs, {passed}/{checked} cases, {len(failures)} errors")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    _verify()
