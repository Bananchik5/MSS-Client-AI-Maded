"""IP/port parsing and mod name cleanup."""
from __future__ import annotations

import ipaddress
import re
from typing import Iterator


def parse_ip_range(start: str, end: str | None = None, cidr: str | None = None) -> list[str]:
    if cidr:
        net = ipaddress.ip_network(cidr.strip(), strict=False)
        return [str(h) for h in net.hosts()] if net.num_addresses > 2 else [str(net.network_address)]

    start = start.strip()
    if end and end.strip():
        s = int(ipaddress.IPv4Address(start))
        e = int(ipaddress.IPv4Address(end.strip()))
        if e < s:
            s, e = e, s
        return [str(ipaddress.IPv4Address(i)) for i in range(s, e + 1)]

    return [start]


def parse_ports(text: str) -> list[int]:
    text = text.strip()
    if not text:
        return [25565]
    ports: set[int] = set()
    for part in re.split(r"[,;\s]+", text):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = int(a), int(b)
            if lo > hi:
                lo, hi = hi, lo
            ports.update(range(lo, hi + 1))
        else:
            ports.add(int(part))
    return sorted(ports) or [25565]


def clean_mod_name(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"\[[^\]]+\]", "", s)
    s = re.sub(r"\([^)]+\)", "", s)
    s = re.sub(r"[^\w\s\-']", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def parse_hosts(text: str) -> list[str]:
    hosts: list[str] = []
    for line in text.replace(",", "\n").splitlines():
        h = line.strip()
        if h and not h.startswith("#"):
            hosts.append(h)
    return hosts


def parse_mod_list(text: str) -> list[str]:
    names: list[str] = []
    for line in text.replace(",", "\n").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cleaned = clean_mod_name(line) or line.strip()
        if cleaned:
            names.append(cleaned)
    return names


def iter_targets(ips: list[str], ports: list[int]) -> Iterator[tuple[str, int]]:
    for ip in ips:
        for port in ports:
            yield ip, port
