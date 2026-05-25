"""Chat & calls settings block for SettingsFrame."""
from __future__ import annotations

import customtkinter as ctk

from core.chat_options import DEFAULT_CHAT_OPTIONS, chat_options


def build_chat_settings(parent: ctk.CTkFrame, app) -> tuple[dict[str, ctk.CTkLabel], dict[str, ctk.CTkCheckBox], dict[str, ctk.CTkEntry]]:
    labels: dict[str, ctk.CTkLabel] = {}
    checks: dict[str, ctk.CTkCheckBox] = {}
    entries: dict[str, ctk.CTkEntry] = {}
    opts = chat_options(app.config)
    ch = app.config.setdefault("chat", {})

    def section(title_key: str) -> None:
        lb = ctk.CTkLabel(parent, text="", font=ctk.CTkFont(size=13, weight="bold"), anchor="w")
        lb.pack(anchor="w", padx=8, pady=(14, 4))
        labels[title_key] = lb

    def check(key: str) -> None:
        cb = ctk.CTkCheckBox(parent, text="")
        if opts.get(key, DEFAULT_CHAT_OPTIONS.get(key, False)):
            cb.select()
        cb.pack(anchor="w", padx=12, pady=2)
        checks[key] = cb

    def ent(key: str, value: str) -> None:
        fr = ctk.CTkFrame(parent, fg_color="transparent")
        fr.pack(fill="x", padx=8, pady=2)
        lb = ctk.CTkLabel(fr, text="", anchor="w", width=240)
        lb.pack(side="left", padx=4)
        labels[key] = lb
        w = ctk.CTkEntry(fr, width=300)
        w.insert(0, value)
        w.pack(side="left", padx=4)
        entries[key] = w

    section("section_chat_notify")
    for k in (
        "notify_dm",
        "notify_group",
        "notify_room",
        "notify_calls",
        "notify_sound",
        "notify_desktop",
        "notify_only_unfocused",
    ):
        check(k)

    section("section_chat_ui")
    ent("timestamp_format", str(opts.get("timestamp_format", "%H:%M")))
    ent("font_size", str(opts.get("font_size", 12)))
    ent("message_wrap", str(opts.get("message_wrap", 760)))
    for k in (
        "show_timestamps",
        "show_avatars",
        "show_bio_inline",
        "enter_to_send",
        "sound_on_send",
        "save_dm_history",
        "save_group_history",
    ):
        check(k)

    section("section_chat_calls_cfg")
    ent("jitsi_server", str(opts.get("jitsi_server", "https://meet.jit.si")))
    ent("jitsi_room_prefix", str(opts.get("jitsi_room_prefix", "MSSClient")))
    for k in ("auto_join_calls", "call_embed_in_tab", "call_window_fallback", "call_video_default"):
        check(k)

    section("section_chat_media")
    device_id = str(ch.get("device_id") or "").strip()
    if device_id:
        fr_id = ctk.CTkFrame(parent, fg_color="transparent")
        fr_id.pack(fill="x", padx=8, pady=2)
        lb_id = ctk.CTkLabel(fr_id, text="", anchor="w", width=240)
        lb_id.pack(side="left", padx=4)
        labels["chat_device_id"] = lb_id
        e_id = ctk.CTkEntry(fr_id, width=300, font=ctk.CTkFont(family="Consolas", size=12))
        e_id.insert(0, device_id)
        e_id.configure(state="readonly")
        e_id.pack(side="left", padx=4)
        entries["chat_device_id"] = e_id
    ent("voice_max_seconds", str(opts.get("voice_max_seconds", 120)))
    ent("media_max_mb", str(opts.get("media_max_mb", 15)))
    ent("chat_topic", ch.get("topic", "minecraft-servers-scaner"))

    app._chat_checks = checks
    app._chat_entries = entries
    return labels, checks, entries


def save_chat_settings(app) -> None:
    ch = app.config.setdefault("chat", {})
    opts = ch.setdefault("options", {})
    for key, widget in getattr(app, "_chat_entries", {}).items():
        val = widget.get().strip()
        if key == "chat_topic":
            ch["topic"] = val or "minecraft-servers-scaner"
            continue
        if key in {"font_size", "message_wrap", "voice_max_seconds", "media_max_mb"}:
            try:
                opts[key] = int(val)
            except ValueError:
                opts[key] = DEFAULT_CHAT_OPTIONS[key]
        else:
            opts[key] = val
    for key, cb in getattr(app, "_chat_checks", {}).items():
        opts[key] = bool(cb.get())
