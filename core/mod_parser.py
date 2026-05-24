"""Парсинг списка модов с Forge-сервера для загрузки."""
from __future__ import annotations

import re


def forge_mod_ids(mods_list: list[str]) -> list[str]:
    """Из 'create (1.20.1)' / 'jei' → id для поиска на Modrinth."""
    ids: list[str] = []
    seen: set[str] = set()
    for entry in mods_list:
        entry = entry.strip()
        if not entry:
            continue
        m = re.match(r"^([a-z0-9_\-\.+]+)", entry.lower())
        if m:
            mid = m.group(1)
            if mid not in seen and mid not in ("minecraft", "forge", "java"):
                seen.add(mid)
                ids.append(mid)
    return ids
