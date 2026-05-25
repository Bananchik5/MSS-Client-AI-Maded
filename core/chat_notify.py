"""Desktop/sound notifications for chat."""
from __future__ import annotations

import sys
from typing import Any

from core.chat_options import chat_options
from core.chat_groups import group_name, is_group_id


def should_notify(
    cfg: dict,
    *,
    scope: str,
    is_call: bool = False,
    window_focused: bool = True,
    chat_tab_active: bool = True,
) -> bool:
    opts = chat_options(cfg)
    if is_call:
        if not opts.get("notify_calls", True):
            return False
    elif scope == "group":
        if not opts.get("notify_group", True):
            return False
    elif scope == "dm":
        if not opts.get("notify_dm", True):
            return False
    else:
        if not opts.get("notify_room", False):
            return False
    if opts.get("notify_only_unfocused", True) and window_focused and chat_tab_active:
        return False
    return True


def notify_message(
    cfg: dict,
    *,
    title: str,
    body: str,
    scope: str = "dm",
    window_focused: bool = True,
    chat_tab_active: bool = True,
    is_call: bool = False,
) -> None:
    if not should_notify(
        cfg,
        scope=scope,
        is_call=is_call,
        window_focused=window_focused,
        chat_tab_active=chat_tab_active,
    ):
        return
    opts = chat_options(cfg)
    if opts.get("notify_sound", True):
        try:
            if sys.platform == "win32":
                import winsound

                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            else:
                print("\a", end="", flush=True)
        except Exception:
            pass
    if opts.get("notify_desktop", True):
        _desktop_notify(title[:64], body[:240])


def _desktop_notify(title: str, body: str) -> None:
    try:
        from plyer import notification

        notification.notify(title=title, message=body, app_name="MSS Client", timeout=6)
        return
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, body, title, 0x40 | 0x40000)
        except Exception:
            pass


def format_notify_title(cfg: dict, event: dict[str, Any]) -> str:
    groups = cfg.get("chat", {}).get("groups", {}) if isinstance(cfg.get("chat"), dict) else {}
    scope = str(event.get("scope") or "")
    gid = str(event.get("group_id") or event.get("to_id") or "")
    if scope == "group" or is_group_id(gid):
        return group_name(groups, gid) if gid else "Группа"
    name = str(event.get("u") or "?")
    if scope == "dm" or event.get("to_id"):
        return f"ЛС: {name}"
    return f"Чат: {name}"
