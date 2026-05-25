"""Extra tools: global chat, private messages, profiles and calls."""
from __future__ import annotations

import base64
import datetime
import io
import json
import mimetypes
import os
import uuid
import webbrowser
from pathlib import Path
from typing import Any

import customtkinter as ctk
import requests
from PIL import Image, ImageOps, UnidentifiedImageError
from tkinter import filedialog, messagebox

from core.chat import ChatClient, DEFAULT_TOPIC
from core.chat_groups import create_group, group_name, is_group_id
from core.chat_notify import format_notify_title, notify_message
from core.chat_options import chat_options, jitsi_room_url
from core.chat_utils import event_scope, peer_id_from_event
from core.debounce import Debouncer
from core.device_id import regenerate_device_id, resolve_device_id
from core.config import DATA_DIR, save_config
from core.media_voice import is_voice_media, normalize_voice_media, voice_store_suffix
from core.voice_recorder import is_recording, start_record, stop_record
from ui.calls_embed import CallsEmbedPanel
from ui.voice_bubble import VoiceBubble

MAX_LOG_ROWS = 120

TAB_ROOM = "Общий чат"
TAB_DM = "ЛС"
TAB_CALLS = "Звонки"


class UselessFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.chat: ChatClient | None = None
        self.device_id = self._ensure_device_id()
        self.peers = self._chat_cfg().setdefault("peers", {})
        self.groups = self._chat_cfg().setdefault("groups", {})
        self._active_group_id = ""
        self._recording_voice = False
        self._voice_record_started = 0.0
        self._voice_record_job: str | None = None
        self._own_avatar_image: ctk.CTkImage | None = None
        self._message_images: list[ctk.CTkImage] = []
        self._message_rows = {"room": 0, "dm": 0}
        self._dm_history: list[dict[str, Any]] = []
        self._history_path = DATA_DIR / "chat_history.json"
        self._media_dir = DATA_DIR / "chat_media"
        self._peer_buttons: dict[str, ctk.CTkButton] = {}
        self._contacts_fp: str | None = None
        self._history_debounce = Debouncer(self, 450)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._title = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=18, weight="bold"))
        self._title.grid(row=0, column=0, sticky="w", padx=12, pady=(6, 2))

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=6, pady=(2, 6))
        self.tabs.add("Chat")
        self.tabs.add("Fun")
        chat_tab = self.tabs.tab("Chat")
        chat_tab.grid_columnconfigure(0, weight=1)
        chat_tab.grid_rowconfigure(0, weight=1)
        fun_tab = self.tabs.tab("Fun")
        fun_tab.grid_columnconfigure(0, weight=1)
        fun_tab.grid_rowconfigure(0, weight=1)
        self._build_chat(chat_tab)
        self._build_fun(fun_tab)
        self.apply_i18n()
        self.after(80, self._load_dm_history)

    def _chat_cfg(self) -> dict[str, Any]:
        return self.app.config.setdefault("chat", {})

    def _ensure_device_id(self) -> str:
        cfg = self._chat_cfg()
        device_id = resolve_device_id(cfg)
        if self.app.config.get("autosave"):
            save_config(self.app.config)
        return device_id

    def refresh_device_id(self, *, force_new: bool = False) -> str:
        cfg = self._chat_cfg()
        if force_new:
            self.device_id = regenerate_device_id(cfg)
        else:
            self.device_id = resolve_device_id(cfg)
        if hasattr(self, "_device_entry"):
            self._device_entry.configure(state="normal")
            self._device_entry.delete(0, "end")
            self._device_entry.insert(0, self.device_id)
            self._device_entry.configure(state="readonly")
        if hasattr(self, "_device_lbl"):
            self._device_lbl.configure(text=self.app.tr("chat_your_id"))
        if self.chat:
            self.chat.device_id = self.device_id
        save_config(self.app.config)
        return self.device_id

    def _build_chat(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(0, weight=1)

        cfg = self._chat_cfg()

        shell = ctk.CTkFrame(parent, fg_color="transparent")
        shell.grid(row=0, column=0, sticky="nsew")
        shell.grid_columnconfigure(0, weight=1)
        shell.grid_rowconfigure(3, weight=1)

        id_bar = ctk.CTkFrame(shell, corner_radius=8, fg_color=("gray88", "gray22"))
        id_bar.grid(row=0, column=0, sticky="ew", padx=6, pady=(4, 2))
        id_bar.grid_columnconfigure(1, weight=1)
        self._device_lbl = ctk.CTkLabel(
            id_bar,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        )
        self._device_lbl.grid(row=0, column=0, padx=(10, 6), pady=6, sticky="w")
        self._device_entry = ctk.CTkEntry(
            id_bar,
            height=30,
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        self._device_entry.insert(0, self.device_id)
        self._device_entry.configure(state="readonly")
        self._device_entry.grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        id_btns = ctk.CTkFrame(id_bar, fg_color="transparent")
        id_btns.grid(row=0, column=2, padx=(4, 8), pady=4)
        self._copy_id_btn = ctk.CTkButton(id_btns, text="", width=100, height=28, command=self._copy_device_id)
        self._copy_id_btn.pack(side="left", padx=2)
        self._new_id_btn = ctk.CTkButton(id_btns, text="", width=100, height=28, command=self._new_device_id)
        self._new_id_btn.pack(side="left", padx=2)

        self._chat_setup_open = False
        self._toggle_setup_btn = ctk.CTkButton(
            shell,
            text="",
            height=26,
            fg_color="transparent",
            anchor="w",
            command=self._toggle_chat_setup,
        )
        self._toggle_setup_btn.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 2))

        self._setup_frame = ctk.CTkFrame(shell, fg_color="transparent")
        self._setup_frame.grid(row=2, column=0, sticky="ew", padx=4, pady=0)
        self._setup_frame.grid_columnconfigure(0, weight=1)

        profile = ctk.CTkFrame(self._setup_frame, fg_color="transparent")
        profile.grid(row=0, column=0, sticky="ew", pady=(0, 2))
        profile.grid_columnconfigure(2, weight=1)

        self._profile_lbl = ctk.CTkLabel(profile, text="", font=ctk.CTkFont(size=12, weight="bold"))
        self._profile_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=(0, 8), pady=(0, 2))

        self.avatar_preview = ctk.CTkLabel(profile, text="", width=44, height=44)
        self.avatar_preview.grid(row=1, column=0, rowspan=2, padx=(0, 8), pady=2, sticky="n")
        self._avatar_btn = ctk.CTkButton(profile, text="", width=80, height=26, command=self._choose_avatar)
        self._avatar_btn.grid(row=2, column=0, padx=(0, 8), pady=(0, 2), sticky="w")

        self._nick_lbl = ctk.CTkLabel(profile, text="")
        self._nick_lbl.grid(row=1, column=1, padx=(0, 4), pady=2, sticky="w")
        self.nick = ctk.CTkEntry(profile, height=28)
        self.nick.insert(0, cfg.get("username") or f"player-{uuid.uuid4().hex[:4]}")
        self.nick.grid(row=1, column=2, sticky="ew", padx=4, pady=2)

        self._bio_lbl = ctk.CTkLabel(profile, text="")
        self._bio_lbl.grid(row=2, column=1, padx=(0, 4), pady=2, sticky="w")
        self.bio = ctk.CTkEntry(profile, height=28)
        self.bio.insert(0, str(cfg.get("bio") or ""))
        self.bio.grid(row=2, column=2, sticky="ew", padx=4, pady=2)

        toolbar = ctk.CTkFrame(self._setup_frame, corner_radius=8)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 2))
        toolbar.grid_columnconfigure(1, weight=1)

        self._topic_lbl = ctk.CTkLabel(toolbar, text="")
        self._topic_lbl.grid(row=0, column=0, padx=(8, 4), pady=(6, 2), sticky="w")
        self.topic = ctk.CTkEntry(toolbar, height=28)
        self.topic.insert(0, cfg.get("topic", DEFAULT_TOPIC))
        self.topic.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(4, 8), pady=(6, 2))

        opts_row = ctk.CTkFrame(toolbar, fg_color="transparent")
        opts_row.grid(row=1, column=0, columnspan=2, padx=8, pady=2, sticky="w")
        self.lan_var = ctk.BooleanVar(value=cfg.get("enable_lan", True))
        self.ntfy_var = ctk.BooleanVar(value=cfg.get("enable_ntfy", True))
        self._lan_cb = ctk.CTkCheckBox(opts_row, text="", variable=self.lan_var)
        self._lan_cb.pack(side="left", padx=(0, 10))
        self._ntfy_cb = ctk.CTkCheckBox(opts_row, text="", variable=self.ntfy_var)
        self._ntfy_cb.pack(side="left", padx=(0, 10))

        self._connect_btn = ctk.CTkButton(toolbar, text="", command=self._connect_chat, fg_color="green", width=110, height=28)
        self._connect_btn.grid(row=1, column=3, padx=8, pady=2, sticky="e")

        self._hint = ctk.CTkLabel(
            self._setup_frame,
            text="",
            font=ctk.CTkFont(size=10),
            wraplength=900,
            justify="left",
            text_color=("gray40", "gray60"),
        )
        self._hint.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 4))

        self._setup_frame.grid_remove()

        chat_stack = ctk.CTkFrame(shell, fg_color="transparent")
        chat_stack.grid(row=3, column=0, sticky="nsew")
        chat_stack.grid_columnconfigure(0, weight=1)
        chat_stack.grid_rowconfigure(0, weight=1)

        self.chat_tabs = ctk.CTkTabview(chat_stack)
        self.chat_tabs.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        self.chat_tabs.add(TAB_ROOM)
        self.chat_tabs.add(TAB_DM)
        self.chat_tabs.add(TAB_CALLS)

        room_tab = self.chat_tabs.tab(TAB_ROOM)
        room_tab.grid_columnconfigure(0, weight=1)
        room_tab.grid_rowconfigure(0, weight=1)
        self.general_log = ctk.CTkScrollableFrame(room_tab, fg_color="transparent")
        self.general_log.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.general_log.grid_columnconfigure(0, weight=1)

        dm_tab = self.chat_tabs.tab(TAB_DM)
        dm_tab.grid_columnconfigure(0, weight=0)
        dm_tab.grid_columnconfigure(1, weight=1)
        dm_tab.grid_rowconfigure(0, weight=1)

        contacts = ctk.CTkFrame(dm_tab, width=200, corner_radius=8)
        contacts.grid(row=0, column=0, sticky="nsw", padx=(6, 4), pady=6)
        contacts.grid_columnconfigure(0, weight=1)
        self._contacts_title = ctk.CTkLabel(contacts, text="", anchor="w", font=ctk.CTkFont(size=12, weight="bold"))
        self._contacts_title.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        self._new_group_btn = ctk.CTkButton(contacts, text="", width=180, height=28, command=self._create_group_dialog)
        self._new_group_btn.grid(row=1, column=0, sticky="ew", padx=6, pady=2)
        self.contacts_list = ctk.CTkScrollableFrame(contacts, width=180, height=100)
        self.contacts_list.grid(row=2, column=0, sticky="nsew", padx=6, pady=2)
        self.contacts_list.grid_columnconfigure(0, weight=1)
        self._groups_title = ctk.CTkLabel(contacts, text="", anchor="w", font=ctk.CTkFont(size=12, weight="bold"))
        self._groups_title.grid(row=3, column=0, sticky="ew", padx=8, pady=(6, 2))
        self.groups_list = ctk.CTkScrollableFrame(contacts, width=180, height=80)
        self.groups_list.grid(row=4, column=0, sticky="nsew", padx=6, pady=(0, 6))
        self.groups_list.grid_columnconfigure(0, weight=1)
        self._group_buttons: dict[str, ctk.CTkButton] = {}
        contacts.grid_rowconfigure(2, weight=2)
        contacts.grid_rowconfigure(4, weight=1)

        dm_main = ctk.CTkFrame(dm_tab, fg_color="transparent")
        dm_main.grid(row=0, column=1, sticky="nsew", padx=(2, 6), pady=6)
        dm_main.grid_columnconfigure(0, weight=1)
        dm_main.grid_rowconfigure(1, weight=1)

        recipient = ctk.CTkFrame(dm_main, corner_radius=8)
        recipient.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        recipient.grid_columnconfigure(0, weight=1)
        self._target_lbl = ctk.CTkLabel(recipient, text="", font=ctk.CTkFont(size=12, weight="bold"))
        self._target_lbl.grid(row=0, column=0, padx=10, pady=(8, 2), sticky="w")
        self.dm_target = ctk.CTkEntry(recipient, placeholder_text="")
        self.dm_target.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 4))
        dm_btns = ctk.CTkFrame(recipient, fg_color="transparent")
        dm_btns.grid(row=2, column=0, sticky="w", padx=8, pady=(0, 8))
        self._call_target_btn = ctk.CTkButton(dm_btns, text="", width=100, command=self._call_target)
        self._call_target_btn.pack(side="left", padx=4)
        self._clear_target_btn = ctk.CTkButton(dm_btns, text="", width=110, command=self._clear_dm_target)
        self._clear_target_btn.pack(side="left", padx=4)

        self.dm_log = ctk.CTkScrollableFrame(dm_main, corner_radius=8)
        self.dm_log.grid(row=1, column=0, sticky="nsew")
        self.dm_log.grid_columnconfigure(0, weight=1)

        composer = ctk.CTkFrame(chat_stack, corner_radius=10)
        composer.grid(row=1, column=0, sticky="ew", padx=2, pady=(2, 4))
        self.refresh_device_id()
        composer.grid_columnconfigure(0, weight=1)
        entry_row = ctk.CTkFrame(composer, fg_color="transparent")
        entry_row.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        entry_row.grid_columnconfigure(0, weight=1)
        self.chat_input = ctk.CTkEntry(entry_row, height=32, placeholder_text="")
        self.chat_input.grid(row=0, column=0, sticky="ew", padx=(4, 6))
        self.chat_input.bind("<Return>", self._send_chat_from_event)
        actions = ctk.CTkFrame(entry_row, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e")
        self._send_btn = ctk.CTkButton(actions, text="", command=self._send_chat, width=72, height=30, fg_color="green")
        self._send_btn.pack(side="left", padx=2)
        self._voice_btn = ctk.CTkButton(actions, text="", command=self._toggle_voice_record, width=72, height=30)
        self._voice_btn.pack(side="left", padx=2)
        self._attach_btn = ctk.CTkButton(actions, text="", command=self._send_media, width=72, height=30)
        self._attach_btn.pack(side="left", padx=2)
        self._clear_room_btn = ctk.CTkButton(actions, text="", width=72, height=30, command=self._clear_room_messages)
        self._clear_room_btn.pack(side="left", padx=2)
        self._clear_dm_btn = ctk.CTkButton(actions, text="", width=72, height=30, command=self._clear_dm_history)
        self._clear_dm_btn.pack(side="left", padx=2)

        calls_tab = self.chat_tabs.tab(TAB_CALLS)
        calls_tab.grid_columnconfigure(0, weight=1)
        calls_tab.grid_rowconfigure(0, weight=1)
        self.calls_panel = CallsEmbedPanel(calls_tab, self.app)
        self.calls_panel.grid(row=0, column=0, sticky="nsew")

        self._update_avatar_preview()
        self._refresh_groups_list()
        self._update_chat_setup_toggle_label()

    def _toggle_chat_setup(self) -> None:
        self._chat_setup_open = not self._chat_setup_open
        if self._chat_setup_open:
            self._setup_frame.grid()
        else:
            self._setup_frame.grid_remove()
        self._update_chat_setup_toggle_label()

    def _update_chat_setup_toggle_label(self) -> None:
        key = "chat_setup_hide" if self._chat_setup_open else "chat_setup_show"
        self._toggle_setup_btn.configure(text=self.app.tr(key))

    def _build_fun(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(parent, text="", font=ctk.CTkFont(size=14)).pack(pady=20)
        self._dice_btn = ctk.CTkButton(parent, text="", command=self._roll_dice)
        self._dice_btn.pack(pady=8)
        self._fun_out = ctk.CTkLabel(parent, text="")
        self._fun_out.pack(pady=8)

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._title.configure(text=tr("nav_useless"))
        self._profile_lbl.configure(text="Профиль")
        self._avatar_btn.configure(text="Аватар")
        self._nick_lbl.configure(text=tr("chat_nick"))
        self._bio_lbl.configure(text="Описание")
        self._device_lbl.configure(text=tr("chat_your_id"))
        self._copy_id_btn.configure(text=tr("chat_copy_id"))
        self._new_id_btn.configure(text=tr("chat_new_device_id"))
        self._topic_lbl.configure(text=tr("chat_topic"))
        self._lan_cb.configure(text=tr("chat_lan"))
        self._ntfy_cb.configure(text=tr("chat_ntfy"))
        self._connect_btn.configure(text=tr("chat_connect"))
        self._contacts_title.configure(text=tr("chat_contacts"))
        self._groups_title.configure(text=tr("chat_groups"))
        self._new_group_btn.configure(text=tr("chat_new_group"))
        self._voice_btn.configure(text=tr("chat_voice"))
        self._attach_btn.configure(text=tr("chat_attach"))
        self.chat_input.configure(placeholder_text=tr("chat_input_ph"))
        self._clear_room_btn.configure(text=tr("chat_clear_room"))
        self._clear_dm_btn.configure(text=tr("chat_clear_dm"))
        if hasattr(self, "calls_panel"):
            self.calls_panel.apply_i18n()
        self._hint.configure(text=tr("chat_hint_full"))
        self._update_chat_setup_toggle_label()
        self._target_lbl.configure(text=tr("dm_target_label"))
        self.dm_target.configure(placeholder_text=tr("dm_target_ph"))
        self._call_target_btn.configure(text="Звонок")
        self._clear_target_btn.configure(text="Общий чат")
        self._send_btn.configure(text=tr("chat_send"))
        self._attach_btn.configure(text="Фото/видео")
        self._dice_btn.configure(text=tr("roll_dice"))

    def _connect_chat(self) -> None:
        if self.chat:
            self.chat.stop()
        self._save_chat_cfg()
        nick = self.nick.get().strip() or "anon"
        topic = self.topic.get().strip() or DEFAULT_TOPIC
        self.chat = ChatClient(
            nick,
            topic=topic,
            device_id=self.device_id,
            profile=self._profile_payload(),
            enable_lan=self.lan_var.get(),
            enable_ntfy=self.ntfy_var.get(),
            groups=self.groups,
        )
        self.chat.listen(self._on_chat_event)
        profile_event = self.chat.send_profile()
        self._append_system(f"{self.app.tr('chat_connected')}. Ваш ID: {self.device_id}")
        if profile_event.get("_delivery_error"):
            self._append_system(
                f"Интернет-чат пока не отвечает: {profile_event['_delivery_error']}. "
                "Если друг не в одной LAN-сети, без ntfy сообщения не дойдут.",
                kind="room",
            )
        self._refresh_dm_contacts()

    def _on_chat_event(self, event: dict[str, Any]) -> None:
        self.after(0, lambda e=event: self._handle_chat_event(e))

    def _handle_chat_event(self, event: dict[str, Any], local: bool = False) -> None:
        self._remember_peer(event)
        gid = str(event.get("group_id") or "")
        if gid and gid not in self.groups and isinstance(event.get("members"), list):
            self.groups[gid] = {
                "name": f"Группа {gid[-6:]}",
                "members": [str(m) for m in event["members"]],
                "owner_id": str(event.get("from_id") or ""),
            }
            self._refresh_groups_list()
        if not local:
            self._maybe_notify(event)
        event_type = str(event.get("type") or "message")
        if event_type == "profile":
            if not local:
                name = self._event_name(event)
                self._append_system(f"{name} в сети. ID: {event.get('from_id', '')}", kind="room")
            return
        if event_type == "call":
            self._append_call_event(event, local=local)
            return
        self._append_message_event(event, local=local)

    def _append_message_event(
        self,
        event: dict[str, Any],
        local: bool = False,
        save_history: bool = True,
    ) -> None:
        event_type = str(event.get("type") or "message")
        if event_type == "media":
            event = self._prepare_media_event(event, local=local)
        text = str(event.get("t") or "").strip()
        media = event.get("media") if isinstance(event.get("media"), dict) else {}
        if not text and not media:
            return
        ts = self._event_time(event)
        from_id = str(event.get("from_id") or "")
        from_session = str(event.get("from_session") or "")
        to_id = str(event.get("to_id") or "")
        scope = event_scope(event)
        gid = str(event.get("group_id") or (to_id if is_group_id(to_id) else ""))
        is_dm = scope in ("dm", "group")
        kind = "dm" if is_dm else "room"
        profile = self._profile_payload() if local else event.get("profile", {})

        if local:
            if scope == "group" and gid:
                header = f"[{ts}] Вы -> {group_name(self.groups, gid)} (группа)"
            elif is_dm:
                header = f"[{ts}] Вы -> {self._peer_name(to_id)} (ЛС)"
            else:
                header = f"[{ts}] Вы"
            peer_for_actions = ""
        else:
            if scope == "group":
                dm_mark = f" ({group_name(self.groups, gid)})"
            elif is_dm:
                dm_mark = " (ЛС)"
            else:
                dm_mark = ""
            header = f"[{ts}] {self._event_name(event)}{dm_mark}"
            peer_for_actions = from_id

        self._add_message_row(
            header=header,
            text=text,
            profile=profile if isinstance(profile, dict) else {},
            peer_id=peer_for_actions,
            peer_name=self._event_name(event),
            peer_session=from_session,
            media=media,
            kind=kind,
            event_id=str(event.get("id") or ""),
        )
        if kind == "dm":
            self.chat_tabs.set(TAB_DM)
            if scope == "group" and gid:
                self._set_group_target(gid)
                self._touch_group(gid)
            else:
                peer_id = peer_id_from_event(event, self.device_id)
                if peer_id:
                    self._remember_dm_contact(
                        peer_id,
                        self._peer_name(peer_id) if local else self._event_name(event),
                    )
            if save_history and self._should_save_history(scope):
                self._save_dm_event(event, local=local, scope=scope)
            if not local:
                self._bump_unread(event, scope)

    def _append_call_event(self, event: dict[str, Any], local: bool = False) -> None:
        action = str(event.get("action") or "")
        from_id = str(event.get("from_id") or "")
        to_id = str(event.get("to_id") or "")
        name = self._event_name(event)
        room_url = str(event.get("room_url") or "")

        gid = str(event.get("group_id") or "")
        peer_label = group_name(self.groups, gid) if gid else self._peer_name(to_id)

        if action == "invite" and local:
            text = f"Звонок отправлен: {peer_label}. Ждём принятия."
            self._add_call_notice(text, room_url=room_url)
            self.open_call(room_url, peer_label)
            return

        if action == "invite":
            text = f"Входящий звонок от {name}"
            self._add_call_notice(
                text,
                room_url=room_url,
                on_accept=lambda e=event: self._answer_call(e, accepted=True),
                on_decline=lambda e=event: self._answer_call(e, accepted=False),
            )
            self.chat_tabs.set(TAB_CALLS)
            return

        if action == "accept":
            text = f"{name} принял звонок" if not local else "Звонок принят"
            self._add_call_notice(text, room_url=room_url)
            if room_url and (local or to_id == self.device_id or gid):
                self.open_call(room_url, name)
            return

        if action == "decline":
            text = f"{name} отклонил звонок" if not local else "Звонок отклонён"
            self._add_call_notice(text)
            return

        if action == "end":
            self._add_call_notice(f"{name} завершил звонок")

    def _add_message_row(
        self,
        header: str,
        text: str,
        profile: dict[str, Any],
        peer_id: str = "",
        peer_name: str = "",
        peer_session: str = "",
        media: dict[str, Any] | None = None,
        kind: str = "room",
        event_id: str = "",
    ) -> None:
        log = self._log_for(kind)
        row = ctk.CTkFrame(log, corner_radius=8)
        row.grid(row=self._next_row(kind), column=0, sticky="ew", padx=4, pady=4)
        row.grid_columnconfigure(1, weight=1)

        avatar_img = self._avatar_image(profile.get("avatar", ""), size=(38, 38))
        if avatar_img:
            self._message_images.append(avatar_img)
            avatar = ctk.CTkLabel(row, text="", image=avatar_img, width=44, height=44)
        else:
            avatar = ctk.CTkLabel(row, text=self._initials(peer_name or header), width=44, height=44)
        avatar.grid(row=0, column=0, rowspan=3, padx=(8, 6), pady=8, sticky="n")

        body = ctk.CTkFrame(row, fg_color="transparent")
        body.grid(row=0, column=1, sticky="ew", padx=4, pady=6)
        body.grid_columnconfigure(0, weight=1)

        head = ctk.CTkLabel(body, text=header, anchor="w", font=ctk.CTkFont(size=12, weight="bold"))
        head.grid(row=0, column=0, sticky="ew")

        bio = str(profile.get("bio") or "").strip()
        msg_row = 2 if bio else 1
        if bio:
            ctk.CTkLabel(
                body,
                text=bio,
                anchor="w",
                justify="left",
                wraplength=760,
                font=ctk.CTkFont(size=11),
                text_color=("gray35", "gray70"),
            ).grid(row=1, column=0, sticky="ew", pady=(0, 2))

        if text:
            ctk.CTkLabel(body, text=text, anchor="w", justify="left", wraplength=760).grid(
                row=msg_row,
                column=0,
                sticky="ew",
            )
            msg_row += 1
        if media:
            self._add_media_preview(body, media, row=msg_row, event_id=event_id)

        own_session = self.chat.session_id if self.chat else ""
        if peer_id and (peer_id != self.device_id or (peer_session and peer_session != own_session)):
            actions = ctk.CTkFrame(row, fg_color="transparent")
            actions.grid(row=0, column=2, sticky="ne", padx=8, pady=8)
            ctk.CTkButton(
                actions,
                text="ЛС",
                width=48,
                command=lambda pid=peer_id, name=peer_name: self._set_dm_target(pid, name),
            ).grid(row=0, column=0, padx=2)
            ctk.CTkButton(
                actions,
                text="Звонок",
                width=78,
                command=lambda pid=peer_id, name=peer_name: self._call_peer(pid, name),
            ).grid(row=0, column=1, padx=2)

        self._trim_log(kind)
        self._scroll_to_bottom(kind)

    def _trim_log(self, kind: str) -> None:
        log = self._log_for(kind)
        children = list(log.winfo_children())
        while len(children) > MAX_LOG_ROWS:
            children[0].destroy()
            children.pop(0)

    def _add_call_notice(
        self,
        text: str,
        room_url: str = "",
        on_accept=None,
        on_decline=None,
    ) -> None:
        self.calls_panel.add_call_notice(text, room_url=room_url, on_accept=on_accept, on_decline=on_decline)
        self.chat_tabs.set(TAB_CALLS)

    def open_call(self, room_url: str, peer_name: str = "") -> None:
        self.app.show_page("useless")
        self.chat_tabs.set(TAB_CALLS)
        self.calls_panel.open_call(room_url, peer_name)

    def _add_media_preview(self, parent: ctk.CTkFrame, media: dict[str, Any], row: int, event_id: str = "") -> None:
        media = normalize_voice_media(media) if is_voice_media(media) else media
        name = str(media.get("name") or "media")
        mime = str(media.get("mime") or mimetypes.guess_type(name)[0] or "")
        local_path = str(media.get("local_path") or "")
        url = str(media.get("url") or "")
        open_target = local_path if local_path and os.path.exists(local_path) else url
        eid = event_id or str(media.get("event_id") or uuid.uuid4().hex)

        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.grid(row=row, column=0, sticky="ew", pady=(6, 0))
        box.grid_columnconfigure(0, weight=1)

        if is_voice_media(media):
            def resolve() -> str:
                if local_path and os.path.exists(local_path):
                    return local_path
                if url:
                    return self._download_media(url, media, eid, force_voice=True)
                return ""

            VoiceBubble(box, self.app, media, resolve).grid(row=0, column=0, sticky="ew")
            return

        if mime.startswith("image/") and local_path and os.path.exists(local_path):
            try:
                with Image.open(local_path) as img:
                    img = ImageOps.exif_transpose(img).convert("RGBA")
                    img.thumbnail((260, 180))
                    preview = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self._message_images.append(preview)
                ctk.CTkLabel(box, text="", image=preview).grid(row=0, column=0, sticky="w")
            except Exception:
                ctk.CTkLabel(box, text=name, anchor="w").grid(row=0, column=0, sticky="ew")
        else:
            kind = "Видео" if mime.startswith("video/") else "Файл"
            ctk.CTkLabel(box, text=f"{kind}: {name}", anchor="w").grid(row=0, column=0, sticky="ew")

        if open_target and not mime.startswith("audio/"):
            ctk.CTkButton(
                box,
                text="Открыть",
                width=80,
                command=lambda target=open_target: self._open_media(target),
            ).grid(row=0, column=1, padx=6)

    def _append_system(self, text: str, kind: str = "room") -> None:
        log = self._log_for(kind)
        row = ctk.CTkFrame(log, fg_color="transparent")
        row.grid(row=self._next_row(kind), column=0, sticky="ew", padx=4, pady=2)
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            row,
            text=text,
            anchor="w",
            justify="left",
            wraplength=850,
            text_color=("gray35", "gray70"),
        ).grid(row=0, column=0, sticky="ew", padx=8, pady=3)
        self._scroll_to_bottom(kind)

    def _send_chat_from_event(self, _event=None) -> str:
        self._send_chat()
        return "break"

    def _send_chat(self) -> None:
        if not self.chat:
            self._connect_chat()
        text = self.chat_input.get().strip()
        if not text or not self.chat:
            return
        target_id, group_id = self._send_targets()
        self.chat_input.delete(0, "end")
        self._save_chat_cfg()
        self.chat.set_groups(self.groups)
        self.chat.update_profile(self._profile_payload())
        if group_id:
            event = self.chat.send(text, group_id=group_id)
        else:
            event = self.chat.send(text, target_id=target_id)
        if event:
            self._handle_chat_event(event, local=True)
            if event.get("_delivery_error"):
                self._append_system(
                    f"Интернет-доставка не прошла: {event['_delivery_error']}. "
                    "Проверьте, что у обоих включён «Интернет (ntfy.sh)» и одинаковая тема.",
                    kind="dm" if (target_id or group_id) else "room",
                )

    def _send_media(self) -> None:
        if not self.chat:
            self._connect_chat()
        if not self.chat:
            return
        path = filedialog.askopenfilename(
            title="Отправить фото или видео",
            filetypes=[
                ("Фото и видео", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.mp4 *.webm *.mov *.avi *.mkv"),
                ("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"),
                ("Videos", "*.mp4 *.webm *.mov *.avi *.mkv"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        size = os.path.getsize(path)
        target_id, group_id = self._send_targets()
        caption = self.chat_input.get().strip()
        self.chat_input.delete(0, "end")
        self._save_chat_cfg()
        self.chat.set_groups(self.groups)
        self.chat.update_profile(self._profile_payload())
        opts = chat_options(self.app.config)
        max_mb = int(opts.get("media_max_mb", 15))
        if size > max_mb * 1024 * 1024:
            messagebox.showwarning("Медиа", f"Максимум {max_mb} МБ для отправки.")
            return
        if group_id:
            event = self.chat.send_media(path, group_id=group_id, caption=caption)
        else:
            event = self.chat.send_media(path, target_id=target_id, caption=caption)
        if event:
            self._handle_chat_event(event, local=True)
            if event.get("_delivery_error"):
                self._append_system(
                    f"Медиа не ушло через интернет: {event['_delivery_error']}",
                    kind="dm" if (target_id or group_id) else "room",
                )

    def _set_dm_target(self, peer_id: str, peer_name: str = "") -> None:
        self.dm_target.delete(0, "end")
        self.dm_target.insert(0, peer_id)
        name = peer_name or self._peer_name(peer_id)
        self._target_lbl.configure(text=f"ЛС: {name}")
        self._active_group_id = ""
        self.chat_tabs.set(TAB_DM)
        self._clear_unread(peer_id)
        self.chat_input.focus_set()

    def _clear_dm_target(self) -> None:
        self.dm_target.delete(0, "end")
        self._active_group_id = ""
        self._target_lbl.configure(text=self.app.tr("dm_target_label"))
        self.chat_tabs.set(TAB_ROOM)
        self.chat_input.focus_set()

    def _call_target(self) -> None:
        if self._active_group_id:
            self._call_peer("", group_name(self.groups, self._active_group_id))
            return
        target_id = self.dm_target.get().strip()
        if not target_id:
            messagebox.showwarning(self.app.tr("tab_calls"), self.app.tr("call_need_target"))
            return
        self._call_peer(target_id, self._peer_name(target_id))

    def _call_peer(self, peer_id: str, peer_name: str = "") -> None:
        if not peer_id:
            return
        if not self.chat:
            self._connect_chat()
        if not self.chat:
            return
        self._save_chat_cfg()
        self.chat.update_profile(self._profile_payload())
        call_id = uuid.uuid4().hex[:12]
        room_url = jitsi_room_url(chat_options(self.app.config), call_id)
        gid = self._active_group_id
        if gid:
            event = self.chat.send_call("", "invite", call_id=call_id, room_url=room_url, group_id=gid)
        else:
            event = self.chat.send_call(peer_id, "invite", call_id=call_id, room_url=room_url)
        if event:
            self._remember_dm_contact(peer_id, peer_name or self._peer_name(peer_id))
            self._handle_chat_event(event, local=True)
            if event.get("_delivery_error"):
                self._append_system(f"Звонок не ушёл через интернет: {event['_delivery_error']}", kind="dm")

    def _answer_call(self, invite: dict[str, Any], accepted: bool) -> None:
        if not self.chat:
            self._connect_chat()
        if not self.chat:
            return
        action = "accept" if accepted else "decline"
        gid = str(invite.get("group_id") or "")
        if gid:
            event = self.chat.send_call(
                "",
                action,
                call_id=str(invite.get("call_id") or ""),
                room_url=str(invite.get("room_url") or ""),
                group_id=gid,
            )
        else:
            event = self.chat.send_call(
                str(invite.get("from_id") or ""),
                action,
                call_id=str(invite.get("call_id") or ""),
                room_url=str(invite.get("room_url") or ""),
            )
        if event:
            self._handle_chat_event(event, local=True)

    def _choose_avatar(self) -> None:
        path = filedialog.askopenfilename(
            title="Аватар",
            filetypes=[
                ("Images", "*.png *.jpg *.jpeg *.webp *.bmp"),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return
        try:
            avatar_data = self._load_avatar_data(path)
        except (OSError, UnidentifiedImageError, ValueError):
            messagebox.showerror("Аватар", "Не удалось загрузить изображение.")
            return
        cfg = self._chat_cfg()
        cfg["avatar"] = avatar_data
        self._update_avatar_preview()
        self._save_chat_cfg()
        if self.chat:
            self.chat.update_profile(self._profile_payload())
            event = self.chat.send_profile()
            if event.get("_delivery_error"):
                self._append_system("Аватар сохранён локально, но не отправился через интернет.", kind="room")

    def _load_avatar_data(self, path: str) -> str:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image).convert("RGBA")
            image.thumbnail((36, 36))
            canvas = Image.new("RGBA", (36, 36), (0, 0, 0, 0))
            x = (36 - image.width) // 2
            y = (36 - image.height) // 2
            canvas.paste(image, (x, y), image)
            buf = io.BytesIO()
            canvas.save(buf, format="PNG", optimize=True)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    def _update_avatar_preview(self) -> None:
        self._own_avatar_image = self._avatar_image(self._chat_cfg().get("avatar", ""), size=(44, 44))
        if self._own_avatar_image:
            self.avatar_preview.configure(image=self._own_avatar_image, text="")
        else:
            self.avatar_preview.configure(image=None, text=self._initials(self.nick.get()))

    def _avatar_image(self, avatar_data: str, size: tuple[int, int]) -> ctk.CTkImage | None:
        if not avatar_data:
            return None
        try:
            encoded = avatar_data.split(",", 1)[1] if "," in avatar_data else avatar_data
            raw = base64.b64decode(encoded)
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
            return ctk.CTkImage(light_image=image, dark_image=image, size=size)
        except Exception:
            return None

    def _profile_payload(self) -> dict[str, str]:
        return {
            "bio": self.bio.get().strip(),
            "avatar": str(self._chat_cfg().get("avatar") or ""),
        }

    def _prepare_media_event(self, event: dict[str, Any], local: bool = False) -> dict[str, Any]:
        media = dict(event.get("media") or {})
        if not media:
            event["media"] = media
            return event
        if is_voice_media(media):
            media = normalize_voice_media(media)
        if local:
            local_path = str(media.get("local_path") or "")
            if local_path and os.path.exists(local_path):
                eid = str(event.get("id") or uuid.uuid4().hex)
                suffix = voice_store_suffix() if is_voice_media(media) else (Path(local_path).suffix or ".bin")
                media["local_path"] = self._copy_media_to_store(local_path, eid, suffix=suffix)
        else:
            local_path = str(media.get("local_path") or "")
            url = str(media.get("url") or "")
            if (not local_path or not os.path.exists(local_path)) and url:
                downloaded = self._download_media(
                    url,
                    media,
                    str(event.get("id") or uuid.uuid4().hex),
                    force_voice=is_voice_media(media),
                )
                if downloaded:
                    media["local_path"] = downloaded
        if is_voice_media(media) and not media.get("duration_sec"):
            local = str(media.get("local_path") or "")
            if local:
                from core.media_voice import wav_duration_seconds

                dur = wav_duration_seconds(local)
                if dur > 0:
                    media["duration_sec"] = round(dur, 2)
        event["media"] = media
        return event

    def _copy_media_to_store(self, path: str, event_id: str, suffix: str = "") -> str:
        self._media_dir.mkdir(parents=True, exist_ok=True)
        src = Path(path)
        suffix = suffix or src.suffix or ".bin"
        dest = self._media_dir / f"{event_id}{suffix}"
        if not dest.exists():
            try:
                with open(src, "rb") as fsrc, open(dest, "wb") as fdst:
                    while True:
                        chunk = fsrc.read(1024 * 1024)
                        if not chunk:
                            break
                        fdst.write(chunk)
            except OSError:
                return path
        return str(dest)

    def _download_media(self, url: str, media: dict[str, Any], event_id: str, force_voice: bool = False) -> str:
        self._media_dir.mkdir(parents=True, exist_ok=True)
        name = str(media.get("name") or "media.bin")
        if force_voice or is_voice_media(media):
            suffix = voice_store_suffix()
        else:
            suffix = Path(name).suffix or ".bin"
        dest = self._media_dir / f"{event_id}{suffix}"
        if dest.exists():
            return str(dest)
        try:
            with requests.get(url, stream=True, timeout=(10, 120)) as response:
                response.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            return str(dest)
        except (OSError, requests.RequestException):
            return ""

    def _open_media(self, target: str) -> None:
        if not target:
            return
        try:
            if target.startswith("http://") or target.startswith("https://"):
                webbrowser.open(target)
            else:
                os.startfile(target)
        except Exception:
            messagebox.showinfo("Медиа", target)

    def _load_dm_history(self) -> None:
        try:
            if self._history_path.exists():
                with open(self._history_path, encoding="utf-8") as f:
                    data = json.load(f)
                self._dm_history = data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            self._dm_history = []
        for item in self._dm_history[-120:]:
            event = item.get("event") if isinstance(item, dict) else None
            if isinstance(event, dict):
                scope = str(item.get("scope") or event_scope(event))
                if scope == "group":
                    gid = str(event.get("group_id") or event.get("to_id") or "")
                    if gid:
                        self._touch_group(gid)
                else:
                    peer_id = peer_id_from_event(event, self.device_id)
                    if peer_id:
                        self._remember_dm_contact(peer_id, self._event_name(event), refresh=False)
                self._append_message_event(event, local=bool(item.get("local")), save_history=False)
        self._refresh_dm_contacts(force=True)

    def _save_dm_event(self, event: dict[str, Any], local: bool = False, scope: str = "dm") -> None:
        stored = json.loads(json.dumps(event, ensure_ascii=False, default=str))
        stored.pop("_delivery_error", None)
        self._dm_history.append({"local": local, "event": stored, "scope": scope})
        self._dm_history = self._dm_history[-500:]
        self._write_dm_history()

    def _write_dm_history(self) -> None:
        self._history_debounce.schedule(self._flush_dm_history)

    def _flush_dm_history(self) -> None:
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(self._history_path, "w", encoding="utf-8") as f:
                json.dump(self._dm_history, f, ensure_ascii=False, separators=(",", ":"))
        except OSError:
            pass

    def _clear_room_messages(self) -> None:
        self._clear_log("room")

    def _clear_dm_history(self) -> None:
        self._dm_history = []
        self._write_dm_history()
        self._clear_log("dm")
        self._append_system("История ЛС очищена.", kind="dm")

    def _clear_log(self, kind: str) -> None:
        log = self._log_for(kind)
        for child in log.winfo_children():
            child.destroy()
        key = "dm" if kind == "dm" else "room"
        self._message_rows[key] = 0

    def _remember_dm_contact(self, peer_id: str, name: str = "", *, refresh: bool = True) -> None:
        peer_id = peer_id.strip()
        if not peer_id or peer_id == self.device_id:
            return
        peer = self.peers.setdefault(peer_id, {})
        if name and (not peer.get("username") or peer.get("username") == peer_id):
            peer["username"] = name
        peer["last_dm_ts"] = datetime.datetime.now().timestamp()
        if refresh:
            self._refresh_dm_contacts()
        self._save_chat_cfg()

    def _contacts_fingerprint(self) -> str:
        parts: list[str] = []
        for peer_id, peer in sorted(self.peers.items()):
            if isinstance(peer, dict) and (peer.get("last_dm_ts") or peer_id in self._history_peer_ids()):
                parts.append(f"{peer_id}:{peer.get('username', '')}")
        return "|".join(parts)

    def _refresh_dm_contacts(self, *, force: bool = False) -> None:
        if not hasattr(self, "contacts_list"):
            return
        fp = self._contacts_fingerprint()
        if not force and fp == self._contacts_fp:
            return
        self._contacts_fp = fp
        for child in self.contacts_list.winfo_children():
            child.destroy()
        self._peer_buttons.clear()

        contacts: dict[str, dict[str, Any]] = {}
        for peer_id, peer in self.peers.items():
            if isinstance(peer, dict) and (peer.get("last_dm_ts") or peer_id in self._history_peer_ids()):
                contacts[peer_id] = peer

        for item in self._dm_history:
            event = item.get("event") if isinstance(item, dict) else None
            if not isinstance(event, dict):
                continue
            peer_id = peer_id_from_event(event, self.device_id)
            if peer_id:
                contacts.setdefault(peer_id, self.peers.get(peer_id, {"username": peer_id}))

        if not contacts:
            ctk.CTkLabel(self.contacts_list, text="Пока пусто", text_color=("gray35", "gray70")).grid(
                row=0,
                column=0,
                sticky="ew",
                padx=4,
                pady=4,
            )
            return

        def sort_key(item: tuple[str, dict[str, Any]]) -> float:
            peer_id, peer = item
            return float(peer.get("last_dm_ts") or self._last_history_ts(peer_id) or 0)

        for row, (peer_id, peer) in enumerate(sorted(contacts.items(), key=sort_key, reverse=True)):
            name = str(peer.get("username") or peer_id)
            last = self._last_history_text(peer_id)
            unread = self._unread_count(peer_id)
            prefix = f"({unread}) " if unread else ""
            label = f"{prefix}{name}" if not last else f"{prefix}{name}\n{last[:34]}"
            btn = ctk.CTkButton(
                self.contacts_list,
                text=label,
                anchor="w",
                height=44,
                command=lambda pid=peer_id, nm=name: self._set_dm_target(pid, nm),
            )
            btn.grid(row=row, column=0, sticky="ew", padx=4, pady=3)
            self._peer_buttons[peer_id] = btn

    def _history_peer_ids(self) -> set[str]:
        peers: set[str] = set()
        for item in self._dm_history:
            event = item.get("event") if isinstance(item, dict) else None
            if isinstance(event, dict):
                peer_id = peer_id_from_event(event, self.device_id)
                if peer_id:
                    peers.add(peer_id)
        return peers

    def _last_history_ts(self, peer_id: str) -> float:
        last = 0.0
        for item in self._dm_history:
            event = item.get("event") if isinstance(item, dict) else None
            if not isinstance(event, dict):
                continue
            other = peer_id_from_event(event, self.device_id)
            if other == peer_id:
                try:
                    last = max(last, float(event.get("ts") or 0))
                except (TypeError, ValueError):
                    pass
        return last

    def _last_history_text(self, peer_id: str) -> str:
        for item in reversed(self._dm_history):
            event = item.get("event") if isinstance(item, dict) else None
            if not isinstance(event, dict):
                continue
            other = peer_id_from_event(event, self.device_id)
            if other == peer_id:
                if event.get("type") == "media":
                    return "Фото/видео"
                return str(event.get("t") or "")
        return ""

    def _save_chat_cfg(self) -> None:
        cfg = self._chat_cfg()
        cfg["username"] = self.nick.get().strip()
        cfg["device_id"] = self.device_id
        cfg["bio"] = self.bio.get().strip()
        cfg["topic"] = self.topic.get().strip() or DEFAULT_TOPIC
        cfg["enable_lan"] = self.lan_var.get()
        cfg["enable_ntfy"] = self.ntfy_var.get()
        cfg["peers"] = self.peers
        cfg["groups"] = self.groups
        if self.app.config.get("autosave"):
            save_config(self.app.config)

    def _remember_peer(self, event: dict[str, Any]) -> None:
        peer_id = str(event.get("from_id") or "")
        if not peer_id or peer_id == self.device_id:
            return
        profile = event.get("profile") if isinstance(event.get("profile"), dict) else {}
        updated = {
            "username": str(event.get("u") or self.peers.get(peer_id, {}).get("username") or peer_id),
            "bio": str(profile.get("bio") or self.peers.get(peer_id, {}).get("bio") or ""),
            "avatar": str(profile.get("avatar") or self.peers.get(peer_id, {}).get("avatar") or ""),
            "last_dm_ts": self.peers.get(peer_id, {}).get("last_dm_ts", 0),
        }
        if self.peers.get(peer_id) != updated:
            self.peers[peer_id] = updated
            self._save_chat_cfg()

    def _event_name(self, event: dict[str, Any]) -> str:
        name = str(event.get("u") or "").strip()
        if name:
            return name
        return self._peer_name(str(event.get("from_id") or ""))

    def _peer_name(self, peer_id: str) -> str:
        if not peer_id:
            return "общий чат"
        peer = self.peers.get(peer_id, {})
        return str(peer.get("username") or peer_id)

    def _event_time(self, event: dict[str, Any]) -> str:
        opts = chat_options(self.app.config)
        if not opts.get("show_timestamps", True):
            return ""
        try:
            ts = float(event.get("ts") or 0)
        except (TypeError, ValueError):
            ts = 0
        if ts <= 0:
            ts = datetime.datetime.now().timestamp()
        fmt = str(opts.get("timestamp_format") or "%H:%M")
        try:
            return datetime.datetime.fromtimestamp(ts).strftime(fmt)
        except Exception:
            return datetime.datetime.fromtimestamp(ts).strftime("%H:%M")

    def _initials(self, name: str) -> str:
        cleaned = "".join(ch for ch in name.strip() if ch.isalnum())
        return (cleaned[:2] or "?").upper()

    def _new_device_id(self) -> None:
        if not messagebox.askyesno(
            self.app.tr("chat_new_device_id"),
            self.app.tr("chat_new_device_id_confirm"),
        ):
            return
        self.refresh_device_id(force_new=True)
        self._append_system(self.app.tr("chat_new_device_id_done"), kind="room")
        if self.chat:
            self._connect_chat()

    def _copy_device_id(self) -> None:
        device_id = self.device_id
        if hasattr(self, "_device_entry"):
            device_id = self._device_entry.get().strip() or device_id
        self.clipboard_clear()
        self.clipboard_append(device_id)
        self._append_system(self.app.tr("chat_id_copied"), kind="room")

    def _send_targets(self) -> tuple[str, str]:
        if self._active_group_id:
            return "", self._active_group_id
        raw = self.dm_target.get().strip()
        if is_group_id(raw):
            self._active_group_id = raw
            return "", raw
        return raw, ""

    def _toggle_voice_record(self) -> None:
        import time

        from core.media_voice import format_duration

        opts = chat_options(self.app.config)
        max_sec = int(opts.get("voice_max_seconds", 120))
        if self._recording_voice or is_recording():
            path = stop_record()
            self._recording_voice = False
            self._stop_voice_record_timer()
            self._voice_btn.configure(text=self.app.tr("chat_voice"), fg_color=["#3B8ED0", "#1F6AA5"])
            if path:
                self._send_voice_file(path)
            return
        ok, msg = start_record(max_seconds=max_sec)
        if not ok:
            messagebox.showwarning(self.app.tr("chat_voice"), msg)
            return
        self._recording_voice = True
        self._voice_record_started = time.time()
        self._voice_btn.configure(
            text=self.app.tr("chat_voice_recording").format(
                current=format_duration(0),
                max=format_duration(max_sec),
            ),
            fg_color="#8B0000",
        )
        self._tick_voice_record(max_sec)

    def _tick_voice_record(self, max_sec: int) -> None:
        import time

        from core.media_voice import format_duration

        if not self._recording_voice:
            return
        elapsed = time.time() - self._voice_record_started
        self._voice_btn.configure(
            text=self.app.tr("chat_voice_recording").format(
                current=format_duration(elapsed),
                max=format_duration(max_sec),
            )
        )
        if elapsed < max_sec + 0.5:
            self._voice_record_job = self.after(200, lambda: self._tick_voice_record(max_sec))

    def _stop_voice_record_timer(self) -> None:
        if self._voice_record_job:
            try:
                self.after_cancel(self._voice_record_job)
            except Exception:
                pass
            self._voice_record_job = None

    def _send_voice_file(self, path: str) -> None:
        if not self.chat:
            self._connect_chat()
        if not self.chat or not path:
            return
        target_id, group_id = self._send_targets()
        self.chat.set_groups(self.groups)
        self._save_chat_cfg()
        if group_id:
            event = self.chat.send_voice(path, group_id=group_id, caption=self.app.tr("chat_voice_msg"))
        else:
            event = self.chat.send_voice(path, target_id=target_id, caption=self.app.tr("chat_voice_msg"))
        if event:
            self._handle_chat_event(event, local=True)

    def _create_group_dialog(self) -> None:
        dlg = ctk.CTkInputDialog(text=self.app.tr("chat_group_name_prompt"), title=self.app.tr("chat_new_group"))
        name = (dlg.get_input() or "").strip()
        if not name:
            return
        dlg2 = ctk.CTkInputDialog(
            text=self.app.tr("chat_group_members_prompt"),
            title=self.app.tr("chat_new_group"),
        )
        raw = (dlg2.get_input() or "").strip()
        members = [m.strip() for m in raw.replace(";", ",").split(",") if m.strip()]
        meta = create_group(self.groups, name, members, self.device_id)
        self._save_chat_cfg()
        self._refresh_groups_list()
        self._set_group_target(str(meta.get("id") or ""))

    def _set_group_target(self, group_id: str) -> None:
        group_id = group_id.strip()
        if not group_id:
            return
        self._active_group_id = group_id
        self.dm_target.delete(0, "end")
        self.dm_target.insert(0, group_id)
        self._target_lbl.configure(text=f"{self.app.tr('chat_group')}: {group_name(self.groups, group_id)}")
        self.chat_tabs.set(TAB_DM)
        self._clear_unread(group_id)
        self.chat_input.focus_set()

    def _touch_group(self, group_id: str) -> None:
        g = self.groups.setdefault(group_id, {})
        g["last_ts"] = datetime.datetime.now().timestamp()

    def _refresh_groups_list(self) -> None:
        if not hasattr(self, "groups_list"):
            return
        for child in self.groups_list.winfo_children():
            child.destroy()
        self._group_buttons.clear()
        if not self.groups:
            ctk.CTkLabel(self.groups_list, text=self.app.tr("chat_groups_empty"), text_color=("gray35", "gray70")).grid(
                row=0, column=0, sticky="ew", padx=4, pady=4
            )
            return
        items = sorted(
            self.groups.items(),
            key=lambda it: float((it[1] or {}).get("last_ts") or 0),
            reverse=True,
        )
        for row, (gid, meta) in enumerate(items):
            nm = str((meta or {}).get("name") or gid)
            unread = self._unread_count(gid)
            label = f"{nm} ({unread})" if unread else nm
            btn = ctk.CTkButton(
                self.groups_list,
                text=label,
                anchor="w",
                height=40,
                command=lambda g=gid: self._set_group_target(g),
            )
            btn.grid(row=row, column=0, sticky="ew", padx=4, pady=3)
            self._group_buttons[gid] = btn

    def _unread_store(self) -> dict[str, int]:
        return self._chat_cfg().setdefault("unread", {})

    def _unread_count(self, key: str) -> int:
        try:
            return int(self._unread_store().get(key, 0))
        except (TypeError, ValueError):
            return 0

    def _bump_unread(self, event: dict[str, Any], scope: str) -> None:
        if scope == "group":
            key = str(event.get("group_id") or event.get("to_id") or "")
        elif scope == "dm":
            key = peer_id_from_event(event, self.device_id)
        else:
            return
        if not key or key == self.device_id:
            return
        if self._is_viewing(key, scope):
            return
        store = self._unread_store()
        store[key] = self._unread_count(key) + 1
        self._save_chat_cfg()
        self._refresh_dm_contacts()
        self._refresh_groups_list()

    def _clear_unread(self, key: str) -> None:
        store = self._unread_store()
        if key in store:
            del store[key]
            self._save_chat_cfg()
            self._refresh_dm_contacts()
            self._refresh_groups_list()

    def _is_viewing(self, key: str, scope: str) -> bool:
        if getattr(self.app, "_current", "") != "useless":
            return False
        try:
            tab = self.chat_tabs.get()
        except Exception:
            tab = ""
        if tab != TAB_DM:
            return False
        if scope == "group":
            return self._active_group_id == key
        return self.dm_target.get().strip() == key and not self._active_group_id

    def _is_chat_focused(self) -> bool:
        try:
            return self.focus_displayof() == self.winfo_toplevel()
        except Exception:
            return True

    def _maybe_notify(self, event: dict[str, Any]) -> None:
        scope = event_scope(event)
        if str(event.get("type") or "") == "call":
            notify_message(
                self.app.config,
                title=format_notify_title(self.app.config, event),
                body=self.app.tr("notify_incoming_call"),
                scope=scope,
                window_focused=self._is_chat_focused(),
                chat_tab_active=self.app._current == "useless",
                is_call=True,
            )
            return
        text = str(event.get("t") or "")
        if event.get("type") == "media":
            mime = str((event.get("media") or {}).get("mime") or "")
            text = self.app.tr("chat_voice_msg") if mime.startswith("audio/") else self.app.tr("notify_media")
        notify_message(
            self.app.config,
            title=format_notify_title(self.app.config, event),
            body=text[:200] or "…",
            scope=scope,
            window_focused=self._is_chat_focused(),
            chat_tab_active=self.app._current == "useless",
        )

    def _should_save_history(self, scope: str) -> bool:
        opts = chat_options(self.app.config)
        if scope == "group":
            return bool(opts.get("save_group_history", True))
        if scope == "dm":
            return bool(opts.get("save_dm_history", True))
        return False

    def reload_from_config(self) -> None:
        """Reload chat state after settings reset or import."""
        if self.chat:
            self.chat.stop()
            self.chat = None
        cfg = self._chat_cfg()
        self.peers = cfg.setdefault("peers", {})
        self.groups = cfg.setdefault("groups", {})
        self.device_id = resolve_device_id(cfg)
        self.refresh_device_id()
        self._dm_history = []
        self._clear_log("room")
        self._clear_log("dm")
        self._load_dm_history()
        self._refresh_groups_list()
        save_config(self.app.config)

    def _log_for(self, kind: str):
        return self.dm_log if kind == "dm" else self.general_log

    def _next_row(self, kind: str) -> int:
        key = "dm" if kind == "dm" else "room"
        row = self._message_rows[key]
        self._message_rows[key] += 1
        return row

    def _scroll_to_bottom(self, kind: str = "room") -> None:
        log = self._log_for(kind)

        def move() -> None:
            try:
                log._parent_canvas.yview_moveto(1.0)
            except Exception:
                pass

        self.after(50, move)

    def _roll_dice(self) -> None:
        import random

        self._fun_out.configure(text=f"Кубик: {random.randint(1, 6)}")

    def on_hide(self) -> None:
        if self.chat:
            self.chat.stop()
