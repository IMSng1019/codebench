"""Private node bootstrap and production-safe post-upgrade readiness check."""

import argparse
import os
from pathlib import Path

from .execution import Execution
from .manager import Manager, read_registry, verify_image
from .protocol import Unavailable, program
from .sandbox import Lifetime, Sandbox, inspect_engine, node_path
from .service import server_config

CHECK = r"""
#include <fcntl.h>
#include <sys/socket.h>
#include <sys/statvfs.h>
#include <unistd.h>
#include <iostream>
int main() {
    struct statvfs info{};
    if (getuid()!=65534 || getgid()!=65534 || statvfs("/", &info) || !(info.f_flag & ST_RDONLY)) return 2;
    if (socket(AF_INET, SOCK_STREAM, 0) >= 0 || socket(AF_UNIX, SOCK_STREAM, 0) >= 0) return 3;
    for(const char* path : {"main.cpp", "private.ans", "/var/run/docker.sock", "marker.dat"}) {
        if (access(path,F_OK)==0) return 4;
    }
    int f=open("marker.dat",O_CREAT|O_EXCL|O_WRONLY,0600);
    if(f<0)return 5;
    close(f);
    int n=0;
    std::cin>>n;
    std::cout<<n+1;
}
"""


def check_runtime():
    envs = {name: env for name, env in read_registry()["active"].items() if env["enabled"]}
    for env in envs.values():
        verify_image(env)
    cpp = next((name for name in ("cpp17", "cpp20") if name in envs), None)
    if not cpp:
        raise Unavailable("至少需启用一种 GNU++ 环境来完成节点检查")
    role = program(
        {
            "id": "main",
            "role": "main",
            "entry": "main.cpp",
            "language": cpp,
            "sources": ["main.cpp"],
        },
        {"main.cpp": CHECK},
    )
    pairs = [
        {"name": "第一次", "input": "10\n", "expected": "11"},
        {"name": "第二次", "input": "15\n", "expected": "16"},
    ]
    job = {"mode": "cases", "programs": {"main": role}, "cases": pairs}
    engine = Sandbox("private-node-readiness", envs, Lifetime(55))
    result = Execution(engine, job).execute()
    if result["verdict"] != "PASS" or result["passed"] != 2:
        raise Unavailable("断网、权限或样例重置检查失败，请停用节点并排查")
    return envs


def main():
    parser = argparse.ArgumentParser(description="CodeBench 专用节点启动前检查")
    parser.add_argument("--install-default", action="store_true", help="仅在空注册表中安装默认 GNU++17")
    args = parser.parse_args()
    try:
        root = node_path()
        if any(
            os.getenv(key) for key in ("CB_DATA", "CB_SECRET_KEY", "CB_RUNNER_TLS", "OPENAI_API_KEY")
        ):
            raise Unavailable("请清除业务站点、密钥与派发客户端的环境变量，使用独立服务身份")
        cert_dir = Path(os.environ.get("CODEBENCH_NODE_TLS", ""))
        if not cert_dir.is_absolute():
            raise Unavailable("请指定服务端证书目录 CODEBENCH_NODE_TLS")
        server_config(cert_dir)
        print(f"容器引擎 {inspect_engine()} · linux/amd64 · cgroup v2 · seccomp")
        if args.install_default and not read_registry()["active"]:
            Manager().submit("install", "cpp17")
        envs = check_runtime()
        print(f"隔离自检通过 · {len(envs)} 个工具链 · {root}")
        for name, env in envs.items():
            print(name, env["version"], ", ".join(env.get("supports", ["release"])))
    except (OSError, Unavailable) as exc:
        raise SystemExit(f"节点未就绪。{exc}") from exc


if __name__ == "__main__":
    main()
