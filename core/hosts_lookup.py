"""Domain → IP lookup and popular Minecraft server hosts."""
from __future__ import annotations

import socket
from typing import Any

POPULAR_MC_HOSTS: list[tuple[str, str]] = [
    ("Hypixel", "mc.hypixel.net"),
    ("2b2t", "2b2t.org"),
    ("Mineplex (legacy)", "mco.mineplex.com"),
    ("CubeCraft", "play.cubecraft.net"),
    ("Hive", "geo.hivebedrock.network"),
    ("Minehut", "minehut.com"),
    ("Aternos", "aternos.me"),
    ("DonutSMP", "donutsmp.net"),
    ("Herobrine.org", "herobrine.org"),
    ("Purple Prison", "purpleprison.net"),
    ("WildPrison", "wildprison.net"),
    ("OPBlocks", "opblocks.com"),
    ("ManaCube", "hub.manacube.com"),
    ("Complex Gaming", "org.mc-complex.com"),
    ("MCC Island", "play.mccisland.net"),
    ("Shotbow", "mc.shotbow.net"),
    ("Lifesteal (generic)", "lifesteal.net"),
    ("Local test", "localhost"),
]


def resolve_host(host: str, port: int = 25565) -> dict[str, Any]:
    """Resolve hostname to IPv4 addresses."""
    host = host.strip()
    if not host:
        return {"ok": False, "error": "empty_host", "ips": []}
    if host in ("localhost", "127.0.0.1"):
        return {"ok": True, "host": host, "ips": ["127.0.0.1"], "canonical": host}
    try:
        infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        ips: list[str] = []
        for item in infos:
            ip = item[4][0]
            if ip not in ips:
                ips.append(ip)
        if not ips:
            return {"ok": False, "error": "no_ipv4", "ips": []}
        return {"ok": True, "host": host, "ips": ips, "canonical": host}
    except socket.gaierror as exc:
        return {"ok": False, "error": str(exc), "ips": []}
    except OSError as exc:
        return {"ok": False, "error": str(exc), "ips": []}
