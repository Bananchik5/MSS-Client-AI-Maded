"""Helpers for MSS chat events."""
from __future__ import annotations

from typing import Any

from core.chat_groups import is_group_id


def event_scope(event: dict[str, Any]) -> str:
    scope = str(event.get("scope") or "")
    gid = str(event.get("group_id") or event.get("to_id") or "")
    if scope == "group" or is_group_id(gid):
        return "group"
    if scope == "dm" or (event.get("to_id") and not is_group_id(str(event.get("to_id")))):
        return "dm"
    return "room"


def peer_id_from_event(event: dict[str, Any], own_id: str) -> str:
    """Return the other user's device id for a DM event."""
    own_id = (own_id or "").strip()
    from_id = str(event.get("from_id") or "").strip()
    to_id = str(event.get("to_id") or "").strip()
    if from_id and from_id != own_id:
        return from_id
    if to_id and to_id != own_id:
        return to_id
    return ""
