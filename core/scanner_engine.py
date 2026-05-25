"""Minecraft server scanner with filters and export."""
from __future__ import annotations

import socket
import threading
import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from typing import Callable

from mcstatus import JavaServer, BedrockServer

from core.parser import iter_targets


@dataclass
class ScanResult:
    ip: str
    port: int
    status: str  # online, offline, timeout
    ping_ms: float | None = None
    version: str = ""
    players_online: int = 0
    players_max: int = 0
    motd: str = ""
    software: str = ""
    modded: str = ""
    bedrock: bool = False
    online_mode: bool | None = None
    country: str = ""
    player_names: list[str] = field(default_factory=list)
    whitelist: str = "unknown"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ScanFilters:
    min_version: str = ""
    min_players: int = 0
    cores: list[str] = field(default_factory=list)
    max_ping_ms: float = 0
    motd_contains: str = ""
    exclude: list[str] = field(default_factory=list)


def _detect_software(description: str, version_name: str) -> str:
    text = f"{description} {version_name}".lower()
    for name in ("paper", "purpur", "spigot", "bukkit", "neoforge", "forge", "fabric", "quilt", "vanilla"):
        if name in text:
            return name.capitalize() if name != "neoforge" else "NeoForge"
    return "Unknown"


def _raw_blob(raw: object) -> str:
    try:
        return json.dumps(raw, ensure_ascii=False).lower()
    except (TypeError, ValueError):
        return str(raw).lower()


def _player_sample_names(sample: object) -> list[str]:
    names: list[str] = []
    for p in sample or []:
        if isinstance(p, dict):
            name = str(p.get("name") or "").strip()
        else:
            name = str(getattr(p, "name", "") or "").strip()
        if name:
            names.append(name)
    return names


def _detect_modded(description: str, version_name: str) -> str:
    text = f"{description} {version_name}".lower()
    for loader in ("neoforge", "forge", "fabric", "quilt"):
        if loader in text:
            return loader.capitalize() if loader != "neoforge" else "NeoForge"
    return ""


def _version_ge(v: str, minimum: str) -> bool:
    if not minimum:
        return True
    try:
        def parts(s: str) -> list[int]:
            return [int(x) for x in s.split(".")[:3]]
        return parts(v) >= parts(minimum)
    except (ValueError, AttributeError):
        return True


class ScannerEngine:
    def __init__(
        self,
        on_result: Callable[[ScanResult], None] | None = None,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> None:
        self._on_result = on_result
        self._on_progress = on_progress
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._pause.set()
        self.results: list[ScanResult] = []
        self._lock = threading.Lock()

    def stop(self) -> None:
        self._stop.set()
        self._pause.set()

    def pause(self) -> None:
        self._pause.clear()

    def resume(self) -> None:
        self._pause.set()

    @property
    def running(self) -> bool:
        return not self._stop.is_set()

    def scan(
        self,
        ips: list[str],
        ports: list[int],
        threads: int = 50,
        timeout_ms: int = 1000,
        retries: int = 2,
        filters: ScanFilters | None = None,
    ) -> list[ScanResult]:
        self._stop.clear()
        self._pause.set()
        self.results = []
        filters = filters or ScanFilters()
        targets = list(iter_targets(ips, ports))
        total = len(targets)
        done = 0
        timeout = timeout_ms / 1000.0

        def worker(ip: str, port: int) -> ScanResult | None:
            if self._stop.is_set():
                return None
            while not self._pause.is_set() and not self._stop.is_set():
                time.sleep(0.1)
            for attempt in range(max(1, retries)):
                if self._stop.is_set():
                    return None
                result = self._probe(ip, port, timeout)
                if result.status == "online":
                    return result if self._passes_filters(result, filters) else None
                if result.status != "timeout":
                    return None
            return ScanResult(ip=ip, port=port, status="timeout")

        with ThreadPoolExecutor(max_workers=max(1, min(threads, 500))) as pool:
            futures = {pool.submit(worker, ip, port): (ip, port) for ip, port in targets}
            for fut in as_completed(futures):
                if self._stop.is_set():
                    break
                done += 1
                if self._on_progress:
                    self._on_progress(done, total)
                try:
                    res = fut.result()
                except Exception:
                    continue
                if res is None:
                    continue
                with self._lock:
                    self.results.append(res)
                if self._on_result:
                    self._on_result(res)
        return self.results

    def _probe(self, ip: str, port: int, timeout: float) -> ScanResult:
        # Quick TCP check
        try:
            sock = socket.create_connection((ip, port), timeout=timeout)
            sock.close()
        except (OSError, socket.timeout):
            return ScanResult(ip=ip, port=port, status="offline")

        # Java status
        try:
            server = JavaServer(ip, port, timeout=timeout)
            status = server.status()
            desc = status.description
            if hasattr(desc, "to_plain"):
                motd = desc.to_plain()
            elif isinstance(desc, dict):
                motd = str(desc)
            else:
                motd = str(desc)
            ver = status.version.name if status.version else ""
            raw = getattr(status, "raw", {}) or {}
            raw_text = _raw_blob(raw)
            software = "NeoForge" if "neoforge" in raw_text else _detect_software(motd, ver)
            modded = "NeoForge" if "neoforge" in raw_text else _detect_modded(motd, ver)
            player_names = _player_sample_names(getattr(status.players, "sample", None) if status.players else None)
            whitelist = "possible" if "whitelist" in f"{motd} {raw_text}".lower() else "unknown"
            return ScanResult(
                ip=ip,
                port=port,
                status="online",
                ping_ms=round(status.latency, 1),
                version=ver,
                players_online=status.players.online if status.players else 0,
                players_max=status.players.max if status.players else 0,
                motd=motd[:200],
                software=software,
                modded=modded,
                bedrock=False,
                player_names=player_names,
                whitelist=whitelist,
            )
        except Exception:
            pass

        # Bedrock fallback
        try:
            bedrock = BedrockServer(ip, port, timeout=timeout)
            status = bedrock.status()
            motd = status.motd if isinstance(status.motd, str) else str(status.motd)
            return ScanResult(
                ip=ip,
                port=port,
                status="online",
                ping_ms=round(status.latency, 1),
                version=status.version.version if status.version else "Bedrock",
                players_online=status.players.online if status.players else 0,
                players_max=status.players.max if status.players else 0,
                motd=motd[:200],
                software="Bedrock",
                modded="",
                bedrock=True,
            )
        except Exception:
            return ScanResult(ip=ip, port=port, status="offline")

    def _passes_filters(self, r: ScanResult, f: ScanFilters) -> bool:
        blob = f"{r.motd} {r.ip}".lower()
        for ex in f.exclude:
            if ex.lower() in blob:
                return False
        if f.min_players and r.players_online < f.min_players:
            return False
        if f.max_ping_ms and r.ping_ms and r.ping_ms > f.max_ping_ms:
            return False
        if f.min_version and not _version_ge(r.version.split()[0] if r.version else "", f.min_version):
            return False
        if f.cores:
            core_blob = f"{r.software} {r.modded}".lower()
            if not any(c.lower() in core_blob for c in f.cores):
                return False
        if f.motd_contains and f.motd_contains.lower() not in r.motd.lower():
            return False
        return True

    @staticmethod
    def export(results: list[ScanResult], path: str, fmt: str = "txt") -> None:
        fmt = fmt.lower()
        if fmt == "json":
            import json
            with open(path, "w", encoding="utf-8") as f:
                json.dump([r.to_dict() for r in results], f, indent=2, ensure_ascii=False)
        elif fmt == "csv":
            import csv
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(ScanResult.__dataclass_fields__.keys()))
                w.writeheader()
                for r in results:
                    w.writerow(r.to_dict())
        else:
            with open(path, "w", encoding="utf-8") as f:
                for r in results:
                    if r.status == "online":
                        f.write(
                            f"{r.ip}:{r.port}\t{r.version}\t{r.players_online}/{r.players_max}\t{r.motd}\n"
                        )
