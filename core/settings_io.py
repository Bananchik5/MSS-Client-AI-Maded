"""Импорт / экспорт настроек (config + aliases + profiles)."""
from __future__ import annotations

import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from core.config import ALIASES_PATH, CONFIG_PATH, load_aliases, load_config, save_aliases, save_config
from core.cache import CacheDB, DATA_DIR


def export_settings(path: str | Path) -> None:
    path = Path(path)
    cfg = load_config()
    aliases = load_aliases()
    cache = CacheDB()
    profiles = cache.load_profiles()
    cache.close()

    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("config.json", json.dumps(cfg, indent=2, ensure_ascii=False))
            zf.writestr("aliases.json", json.dumps(aliases, indent=2, ensure_ascii=False))
            zf.writestr("profiles.json", json.dumps(profiles, indent=2, ensure_ascii=False))
            zf.writestr(
                "meta.json",
                json.dumps({"exported": datetime.now().isoformat(), "app": "MTK Ultimate"}, indent=2),
            )
    else:
        bundle = {"config": cfg, "aliases": aliases, "profiles": profiles}
        path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")


def import_settings(path: str | Path) -> None:
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "r") as zf:
            if "config.json" in zf.namelist():
                cfg = json.loads(zf.read("config.json").decode("utf-8"))
                save_config(cfg)
            if "aliases.json" in zf.namelist():
                aliases = json.loads(zf.read("aliases.json").decode("utf-8"))
                save_aliases(aliases)
            if "profiles.json" in zf.namelist():
                profiles = json.loads(zf.read("profiles.json").decode("utf-8"))
                cache = CacheDB()
                for name, data in profiles.items():
                    cache.save_profile(name, data)
                cache.close()
    else:
        bundle = json.loads(path.read_text(encoding="utf-8"))
        if "config" in bundle:
            save_config(bundle["config"])
        if "aliases" in bundle:
            save_aliases(bundle["aliases"])
        if "profiles" in bundle:
            cache = CacheDB()
            for name, data in bundle["profiles"].items():
                cache.save_profile(name, data)
            cache.close()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
