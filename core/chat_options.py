"""Default and merged chat/call user options."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

DEFAULT_CHAT_OPTIONS: dict[str, Any] = {
    "notify_dm": True,
    "notify_group": True,
    "notify_room": False,
    "notify_calls": True,
    "notify_sound": True,
    "notify_desktop": True,
    "notify_only_unfocused": True,
    "show_timestamps": True,
    "timestamp_format": "%H:%M",
    "font_size": 12,
    "message_wrap": 760,
    "enter_to_send": True,
    "sound_on_send": False,
    "show_avatars": True,
    "show_bio_inline": True,
    "save_dm_history": True,
    "save_group_history": True,
    "voice_max_seconds": 120,
    "media_max_mb": 15,
    "jitsi_server": "https://meet.jit.si",
    "jitsi_room_prefix": "MSSClient",
    "auto_join_calls": False,
    "call_video_default": False,
    "call_embed_in_tab": True,
    "call_window_fallback": True,
    "group_invite_policy": "any",
    "bubble_own": "",
    "bubble_other": "",
}


def chat_options(cfg: dict | None) -> dict[str, Any]:
    cfg = cfg or {}
    chat = cfg.get("chat") if isinstance(cfg.get("chat"), dict) else {}
    raw = chat.get("options") if isinstance(chat.get("options"), dict) else {}
    out = deepcopy(DEFAULT_CHAT_OPTIONS)
    out.update(raw)
    return out


def jitsi_room_url(options: dict[str, Any], call_id: str) -> str:
    base = str(options.get("jitsi_server") or "https://meet.jit.si").rstrip("/")
    prefix = str(options.get("jitsi_room_prefix") or "MSSClient").strip() or "MSSClient"
    return f"{base}/{prefix}-{call_id}"
