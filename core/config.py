"""Configuration load/save."""
from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from pathlib import Path

APP_NAME = "MSS Client"

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
    _appdata = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    DATA_DIR = Path(_appdata) / APP_NAME if _appdata else Path.home() / f".{APP_NAME}"
    BUNDLED_DATA_DIR = Path(getattr(sys, "_MEIPASS", ROOT)) / "data"
else:
    ROOT = Path(__file__).resolve().parent.parent
    DATA_DIR = ROOT / "data"
    BUNDLED_DATA_DIR = DATA_DIR
CONFIG_PATH = DATA_DIR / "config.json"
ALIASES_PATH = DATA_DIR / "aliases.json"
BUNDLED_ALIASES_PATH = BUNDLED_DATA_DIR / "aliases.json"

DEFAULT_CONFIG = {
    "theme": "dark",
    "language": "ru",
    "threads": 50,
    "timeout_ms": 1000,
    "retries": 2,
    "download_threads": 5,
    "ram_cache_mb": 256,
    "autosave": True,
    "crash_recovery": True,
    "notifications": True,
    "scanner": {
        "default_ports": "25565",
        "auto_threads": True,
        "live_refresh_ms": 4000,
        "live_workers": 100,
    },
    "downloader": {
        "minecraft_version": "1.20.1",
        "loader": "fabric",
        "duplicate_action": "skip",
        "install_deps": True,
        "fuzzy_threshold": 0.35,
        "retry_downloads": 3,
        "mods_output_dir": "",
        "sources": {
            "modrinth": True,
            "curseforge": False,
            "slug_direct": True,
            "fuzzy_search": True,
        },
        "custom_loaders": [],
        "custom_sources": [],
    },
    "chat": {
        "username": "",
        "device_id": "",
        "device_fingerprint": "",
        "bio": "",
        "avatar": "",
        "peers": {},
        "groups": {},
        "unread": {},
        "topic": "minecraft-servers-scaner",
        "enable_lan": True,
        "enable_ntfy": True,
        "options": {},
    },
    "exclude_hosts": ["aternos", "minehut", "localhost"],
}


BUILTIN_LOADERS = ["fabric", "forge", "quilt", "neoforge"]


def all_loaders(cfg: dict | None = None) -> list[str]:
    cfg = cfg or load_config()
    custom = cfg.get("downloader", {}).get("custom_loaders", [])
    out = list(BUILTIN_LOADERS)
    for x in custom:
        x = str(x).strip().lower()
        if x and x not in out:
            out.append(x)
    return out


def load_config() -> dict:
    from core.device_id import resolve_device_id

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        merged = deepcopy(DEFAULT_CONFIG)
        _deep_merge(merged, data)
        chat = merged.setdefault("chat", {})
        before = (chat.get("device_id"), chat.get("device_fingerprint"))
        resolve_device_id(chat)
        if (chat.get("device_id"), chat.get("device_fingerprint")) != before:
            save_config(merged)
        return merged
    cfg = deepcopy(DEFAULT_CONFIG)
    resolve_device_id(cfg.setdefault("chat", {}))
    save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def load_aliases() -> dict[str, str]:
    path = ALIASES_PATH if ALIASES_PATH.exists() else BUNDLED_ALIASES_PATH
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return {k.lower(): v for k, v in json.load(f).items()}
    return {}


def save_aliases(aliases: dict[str, str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(ALIASES_PATH, "w", encoding="utf-8") as f:
        json.dump(aliases, f, indent=2, ensure_ascii=False)


def _deep_merge(base: dict, override: dict) -> None:
    for k, v in override.items():
        if k in base and isinstance(base[k], dict) and isinstance(v, dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
