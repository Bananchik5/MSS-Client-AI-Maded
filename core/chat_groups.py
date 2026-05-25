"""Group chat helpers."""
from __future__ import annotations

import uuid
from typing import Any

GROUP_PREFIX = "grp-"


def is_group_id(target: str) -> bool:
    return str(target or "").strip().startswith(GROUP_PREFIX)


def new_group_id() -> str:
    return f"{GROUP_PREFIX}{uuid.uuid4().hex[:10]}"


def create_group(
    groups: dict[str, Any],
    name: str,
    members: list[str],
    owner_id: str,
) -> dict[str, Any]:
    gid = new_group_id()
    clean = [m.strip() for m in members if m.strip() and m.strip() != owner_id]
    if owner_id and owner_id not in clean:
        clean.insert(0, owner_id)
    groups[gid] = {
        "name": (name or "Группа").strip()[:64],
        "members": clean,
        "owner_id": owner_id,
        "created": __import__("time").time(),
    }
    return {**groups[gid], "id": gid}


def group_members(groups: dict[str, Any], group_id: str) -> list[str]:
    g = groups.get(group_id) if isinstance(groups.get(group_id), dict) else {}
    return [str(m).strip() for m in (g.get("members") or []) if str(m).strip()]


def is_group_member(groups: dict[str, Any], group_id: str, device_id: str) -> bool:
    return device_id in group_members(groups, group_id)


def group_name(groups: dict[str, Any], group_id: str) -> str:
    g = groups.get(group_id) if isinstance(groups.get(group_id), dict) else {}
    return str(g.get("name") or group_id)
