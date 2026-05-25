"""Reset local app data (full wipe)."""
from __future__ import annotations

import shutil
from copy import deepcopy
from pathlib import Path

from core.config import (
    ALIASES_PATH,
    BUNDLED_ALIASES_PATH,
    CONFIG_PATH,
    DATA_DIR,
    DEFAULT_CONFIG,
    save_aliases,
    save_config,
)
from core.device_id import resolve_device_id


def _wipe_data_dir() -> None:
    """Remove all files and folders under DATA_DIR."""
    if not DATA_DIR.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return
    for item in DATA_DIR.iterdir():
        try:
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
        except OSError:
            pass


def reset_all_user_data() -> None:
    """Delete cache, chat, plugins data, config — restore factory defaults."""
    _wipe_data_dir()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    cfg = deepcopy(DEFAULT_CONFIG)
    chat = cfg.setdefault("chat", {})
    resolve_device_id(chat)
    save_config(cfg)

    if BUNDLED_ALIASES_PATH.exists():
        import json

        with open(BUNDLED_ALIASES_PATH, encoding="utf-8") as f:
            save_aliases(json.load(f))
    else:
        save_aliases({})
