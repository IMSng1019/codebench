"""Shared address validation. No DNS lookup or network calls."""

import ipaddress

_LOCAL = tuple(
    ipaddress.IPv4Network(net)
    for net in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
    )
)


def private_ip(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in net for net in _LOCAL):
        raise ValueError("必须指定内网或回环 IPv4 地址")
    return str(address)
