"""Create a new mutual TLS trust domain. Run on an isolated administrator host."""

import argparse
import ipaddress
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def private_ip(value):
    address = ipaddress.IPv4Address(value)
    networks = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    if not any(address in ipaddress.IPv4Network(net) for net in networks):
        raise ValueError("必须指定内网或回环 IPv4 地址")
    return str(address)


def generate(destination, ip, binary="openssl", days=90):
    """Never overwrite an existing CA. Destroy its ephemeral signing key on return."""
    ip = private_ip(ip)
    if not 1 <= days <= 365:
        raise ValueError("有效期应在 1 至 365 天之间")
    root = Path(destination).resolve()
    root.mkdir(mode=0o700, exist_ok=False, parents=True)
    previous = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix="sign-", dir=root) as temp:

            def openssl(*args):
                subprocess.run(
                    [binary, *args],
                    check=True,
                    cwd=temp,
                    stdin=subprocess.DEVNULL,
                    timeout=90,
                    stderr=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )

            openssl(
                "req",
                "-x509",
                "-newkey",
                "rsa:3072",
                "-nodes",
                "-sha256",
                "-days",
                str(days),
                "-keyout",
                "ca.key",
                "-out",
                "ca.pem",
                "-subj",
                "/CN=CodeBench private execution",
                "-addext",
                "basicConstraints=critical,CA:true,pathlen:0",
                "-addext",
                "keyUsage=critical,keyCertSign,cRLSign",
            )
            for name, identity in (("server", "node"), ("client", "dispatcher")):
                part = root / name
                part.mkdir(mode=0o700)
                shutil.copyfile(Path(temp) / "ca.pem", part / "ca.pem")
                openssl(
                    "req",
                    "-newkey",
                    "rsa:3072",
                    "-nodes",
                    "-keyout",
                    str(part / f"{name}.key"),
                    "-out",
                    "req.csr",
                    "-subj",
                    f"/CN=codebench-{identity}",
                )
                extensions = [
                    "subjectKeyIdentifier=hash",
                    "authorityKeyIdentifier=keyid",
                    "basicConstraints=critical,CA:false",
                    "keyUsage=critical,digitalSignature,keyEncipherment",
                    f"extendedKeyUsage={name}Auth",
                ]
                if name == "server":
                    extensions.append(f"subjectAltName=IP:{ip}")
                (Path(temp) / "ext").write_text("\n".join(extensions) + "\n", encoding="ascii")
                openssl(
                    "x509",
                    "-req",
                    "-CA",
                    "ca.pem",
                    "-CAkey",
                    "ca.key",
                    "-CAcreateserial",
                    "-in",
                    "req.csr",
                    "-out",
                    str(part / f"{name}.pem"),
                    "-sha256",
                    "-days",
                    str(days),
                    "-extfile",
                    "ext",
                )
    finally:
        os.umask(previous)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="签发一对独立的 CodeBench 内网证书。拒绝覆盖现有目录。")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ip", required=True)
    p.add_argument("--days", type=int, default=90)
    p.add_argument("--openssl", default="openssl")
    options = p.parse_args()
    generate(options.out, options.ip, options.openssl, options.days)
    print("已签发。将 server/ 交给隔离节点，将 client/ 交给调度器与站内语言管理接口。")
