"""Live host+port scanner (логика пользовательского скрипта)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any, Callable

from mcstatus import JavaServer

def motd_plain(description) -> str:
    if isinstance(description, dict):
        return str(description.get("text", ""))
    if hasattr(description, "to_plain"):
        return description.to_plain()
    if hasattr(description, "to_plaintext"):
        return description.to_plaintext()
    return str(description)


def _raw_has(raw: object, needle: str) -> bool:
    if not isinstance(raw, dict):
        return needle in str(raw).lower()
    if needle in json.dumps(raw, ensure_ascii=False).lower():
        return True
    return False


def player_sample_names(sample: object) -> list[str]:
    names: list[str] = []
    for p in sample or []:
        if isinstance(p, dict):
            name = str(p.get("name") or "").strip()
        else:
            name = str(getattr(p, "name", "") or "").strip()
        if name:
            names.append(name)
    return names


def probe_server(host: str, port: int, timeout: float = 2.0) -> dict[str, Any] | None:
    """Полный статус сервера + список Forge-модов. None = порт закрыт/не MC."""
    try:
        server = JavaServer(host, port, timeout=timeout)
        status = server.status()
        version = (status.version.name or "?")[:15]
        raw = status.raw if isinstance(status.raw, dict) else {}
        v_low = version.lower()
        engine = "Vanilla"
        full_mods_list: list[str] = []

        raw_text = ""
        if raw:
            raw_text = json.dumps(raw, ensure_ascii=False).lower()

        if "neoforge" in raw_text or "neoforge" in v_low:
            engine = "NeoForge"
        elif "paper" in v_low:
            engine = "Paper"
        elif "spigot" in v_low:
            engine = "Spigot"
        elif "fabric" in v_low:
            engine = "Fabric"

        if "forgeData" in raw:
            mods = raw["forgeData"].get("mods", [])
            full_mods_list = [
                f"{m.get('modId', 'Unknown')} ({m.get('version', m.get('modmarker', '?'))})"
                for m in mods
            ]
            loader = "NeoForge" if "neoforge" in raw_text else "Forge"
            engine = f"{loader} ({len(mods)} модов)"
        elif "modinfo" in raw:
            mods = raw["modinfo"].get("modList", [])
            full_mods_list = [
                f"{m.get('modid', 'Unknown')} ({m.get('version', '?')})" for m in mods
            ]
            loader = "NeoForge" if "neoforge" in raw_text else "Forge"
            engine = f"{loader} ({len(mods)} модов)"

        motd = motd_plain(status.description).strip().replace("\n", " ")[:40]
        player_names = player_sample_names(getattr(status.players, "sample", None) if status.players else None)
        return {
            "ip": f"{host}:{port}",
            "host": host,
            "port": port,
            "version": version,
            "engine": engine,
            "motd": motd,
            "online": status.players.online if status.players else 0,
            "max": status.players.max if status.players else 0,
            "mods_list": full_mods_list,
            "ping_ms": round(status.latency, 1),
            "player_names": player_names,
            "whitelist": "possible" if "whitelist" in f"{motd} {raw_text}" else "unknown",
        }
    except Exception:
        return None


def probe_offline(host: str, port: int) -> dict[str, Any]:
    return {
        "ip": f"{host}:{port}",
        "host": host,
        "port": port,
        "version": "???",
        "engine": "Offline",
        "motd": "● СЕРВЕР СТАЛ НЕДОСТУПЕН",
        "online": -1,
        "max": 0,
        "mods_list": [],
        "ping_ms": None,
        "player_names": [],
        "whitelist": "unknown",
    }


class LiveScannerEngine:
    def __init__(self) -> None:
        self.active_servers: list[tuple[str, int]] = []
        self.is_monitoring = False
        self._stop = False

    def stop(self) -> None:
        self._stop = True
        self.is_monitoring = False

    def scan_ports(
        self,
        host: str,
        start_port: int,
        end_port: int,
        max_workers: int = 100,
        timeout: float = 2.0,
        on_progress: Callable[[int, int, int], None] | None = None,
    ) -> list[tuple[str, int]]:
        self._stop = False
        self.active_servers = []
        ports = list(range(start_port, end_port + 1))
        total = len(ports)
        checked = 0
        lock = __import__("threading").Lock()
        last_report = [-1]

        def check_port(port: int) -> None:
            nonlocal checked
            if self._stop:
                return
            if probe_server(host, port, timeout):
                with lock:
                    self.active_servers.append((host, port))
            with lock:
                checked += 1
                if on_progress:
                    pct_bucket = int(checked * 20 / total) if total else 0
                    if pct_bucket != last_report[0] or checked == total:
                        last_report[0] = pct_bucket
                        on_progress(checked, total, port)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            executor.map(check_port, ports)

        return list(self.active_servers)

    def scan_hosts(
        self,
        hosts: list[str],
        start_port: int,
        end_port: int,
        max_workers: int = 100,
        timeout: float = 2.0,
        on_progress: Callable[[int, int, int, str], None] | None = None,
    ) -> list[tuple[str, int]]:
        """Скан нескольких хостов подряд."""
        all_found: list[tuple[str, int]] = []
        for host in hosts:
            if self._stop:
                break

            def on_prog(checked: int, total: int, port: int) -> None:
                if on_progress:
                    on_progress(checked, total, port, host)

            found = self.scan_ports(host, start_port, end_port, max_workers, timeout, on_prog)
            all_found.extend(found)
        self.active_servers = list(dict.fromkeys(all_found))
        return self.active_servers

    def fetch_live(
        self,
        servers: list[tuple[str, int]] | None = None,
        timeout: float = 2.0,
        workers: int = 5,
    ) -> list[dict[str, Any]]:
        targets = servers or self.active_servers
        if not targets:
            return []

        def update_one(srv: tuple[str, int]) -> dict[str, Any]:
            host, port = srv
            data = probe_server(host, port, timeout)
            if data:
                return data
            return probe_offline(host, port)

        workers = max(1, min(int(workers), len(targets), 32))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(update_one, targets))

        results.sort(key=lambda x: x["online"], reverse=True)
        return results
