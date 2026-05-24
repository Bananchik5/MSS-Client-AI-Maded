"""Extra tools: global chat, private messages, profiles and calls."""
from __future__ import annotations

import base64
import datetime
import io
import uuid
import webbrowser
from typing import Any

import customtkinter as ctk
from PIL import Image, ImageOps, UnidentifiedImageError
from tkinter import filedialog, messagebox

from core.chat import ChatClient, DEFAULT_TOPIC, make_device_id
from core.config import save_config


class UselessFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.chat: ChatClient | None = None
        self.device_id = self._ensure_device_id()
        self.peers = self._chat_cfg().setdefault("peers", {})
        self._own_avatar_image: ctk.CTkImage | None = None
        self._message_images: list[ctk.CTkImage] = []
        self._message_row = 0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._title = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=20, weight="bold"))
        self._title.grid(row=0, column=0, sticky="w", padx=12, pady=8)

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        self.tabs.add("Chat")
        self.tabs.add("Fun")
        self._build_chat(self.tabs.tab("Chat"))
        self._build_fun(self.tabs.tab("Fun"))
        self.apply_i18n()

    def _chat_cfg(self) -> dict[str, Any]:
        return self.app.config.setdefault("chat", {})

    def _ensure_device_id(self) -> str:
        cfg = self._chat_cfg()
        device_id = str(cfg.get("device_id") or "").strip()
        if not device_id:
            device_id = make_device_id()
            cfg["device_id"] = device_id
            if self.app.config.get("autosave"):
                save_config(self.app.config)
        return device_id

    def _build_chat(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)

        cfg = self._chat_cfg()

        profile = ctk.CTkFrame(parent, fg_color="transparent")
        profile.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))
        profile.grid_columnconfigure(4, weight=1)

        self._profile_lbl = ctk.CTkLabel(profile, text="", font=ctk.CTkFont(size=13, weight="bold"))
        self._profile_lbl.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)

        self.avatar_preview = ctk.CTkLabel(profile, text="", width=52, height=52)
        self.avatar_preview.grid(row=0, column=1, rowspan=2, padx=(0, 8), pady=2)
        self._avatar_btn = ctk.CTkButton(profile, text="", width=90, command=self._choose_avatar)
        self._avatar_btn.grid(row=0, column=2, padx=4, pady=2)

        self._nick_lbl = ctk.CTkLabel(profile, text="")
        self._nick_lbl.grid(row=0, column=3, padx=(8, 4), pady=2)
        self.nick = ctk.CTkEntry(profile, width=150)
        self.nick.insert(0, cfg.get("username") or f"player-{uuid.uuid4().hex[:4]}")
        self.nick.grid(row=0, column=4, sticky="ew", padx=4, pady=2)

        self._bio_lbl = ctk.CTkLabel(profile, text="")
        self._bio_lbl.grid(row=1, column=3, padx=(8, 4), pady=2)
        self.bio = ctk.CTkEntry(profile)
        self.bio.insert(0, str(cfg.get("bio") or ""))
        self.bio.grid(row=1, column=4, sticky="ew", padx=4, pady=2)

        self._device_lbl = ctk.CTkLabel(profile, text=f"ID: {self.device_id}", anchor="w")
        self._device_lbl.grid(row=0, column=5, sticky="ew", padx=8, pady=2)
        self._copy_id_btn = ctk.CTkButton(profile, text="", width=110, command=self._copy_device_id)
        self._copy_id_btn.grid(row=1, column=5, sticky="e", padx=8, pady=2)

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=8, pady=2)
        top.grid_columnconfigure(1, weight=1)

        self._topic_lbl = ctk.CTkLabel(top, text="")
        self._topic_lbl.grid(row=0, column=0, padx=4)
        self.topic = ctk.CTkEntry(top, width=220)
        self.topic.insert(0, cfg.get("topic", DEFAULT_TOPIC))
        self.topic.grid(row=0, column=1, sticky="ew", padx=4)

        self.lan_var = ctk.BooleanVar(value=cfg.get("enable_lan", True))
        self.ntfy_var = ctk.BooleanVar(value=cfg.get("enable_ntfy", True))
        self._lan_cb = ctk.CTkCheckBox(top, text="", variable=self.lan_var)
        self._lan_cb.grid(row=0, column=2, padx=4)
        self._ntfy_cb = ctk.CTkCheckBox(top, text="", variable=self.ntfy_var)
        self._ntfy_cb.grid(row=0, column=3, padx=4)

        self._connect_btn = ctk.CTkButton(top, text="", command=self._connect_chat, fg_color="green")
        self._connect_btn.grid(row=0, column=4, padx=(8, 4))

        self._hint = ctk.CTkLabel(parent, text="", font=ctk.CTkFont(size=11), wraplength=900, justify="left")
        self._hint.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 4))

        self.chat_log = ctk.CTkScrollableFrame(parent)
        self.chat_log.grid(row=3, column=0, sticky="nsew", padx=8, pady=4)
        self.chat_log.grid_columnconfigure(0, weight=1)

        target = ctk.CTkFrame(parent, fg_color="transparent")
        target.grid(row=4, column=0, sticky="ew", padx=8, pady=(4, 0))
        target.grid_columnconfigure(1, weight=1)
        self._target_lbl = ctk.CTkLabel(target, text="")
        self._target_lbl.grid(row=0, column=0, padx=4)
        self.dm_target = ctk.CTkEntry(target)
        self.dm_target.grid(row=0, column=1, sticky="ew", padx=4)
        self._call_target_btn = ctk.CTkButton(target, text="", width=90, command=self._call_target)
        self._call_target_btn.grid(row=0, column=2, padx=4)
        self._clear_target_btn = ctk.CTkButton(target, text="", width=110, command=self._clear_dm_target)
        self._clear_target_btn.grid(row=0, column=3, padx=4)

        bottom = ctk.CTkFrame(parent, fg_color="transparent")
        bottom.grid(row=5, column=0, sticky="ew", padx=8, pady=8)
        bottom.grid_columnconfigure(0, weight=1)
        self.chat_input = ctk.CTkEntry(bottom)
        self.chat_input.grid(row=0, column=0, sticky="ew", padx=4)
        self.chat_input.bind("<Return>", self._send_chat_from_event)
        self._send_btn = ctk.CTkButton(bottom, text="", command=self._send_chat, width=90)
        self._send_btn.grid(row=0, column=1, padx=4)

        self._update_avatar_preview()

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
        self._copy_id_btn.configure(text="Копировать ID")
        self._topic_lbl.configure(text=tr("chat_topic"))
        self._lan_cb.configure(text=tr("chat_lan"))
        self._ntfy_cb.configure(text=tr("chat_ntfy"))
        self._connect_btn.configure(text=tr("chat_connect"))
        self._hint.configure(
            text=(
                f"{tr('chat_hint')}  ЛС идут по ID устройства. "
                "Звонок отправляет приглашение и открывает комнату в браузере после принятия."
            )
        )
        self._target_lbl.configure(text="ЛС ID")
        self.dm_target.configure(placeholder_text="ID собеседника")
        self._call_target_btn.configure(text="Звонок")
        self._clear_target_btn.configure(text="Общий чат")
        self._send_btn.configure(text=tr("chat_send"))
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
        )
        self.chat.listen(self._on_chat_event)
        self.chat.send_profile()
        self._append_system(f"{self.app.tr('chat_connected')}. Ваш ID: {self.device_id}")

    def _on_chat_event(self, event: dict[str, Any]) -> None:
        self.after(0, lambda e=event: self._handle_chat_event(e))

    def _handle_chat_event(self, event: dict[str, Any], local: bool = False) -> None:
        self._remember_peer(event)
        event_type = str(event.get("type") or "message")
        if event_type == "profile":
            if not local:
                name = self._event_name(event)
                self._append_system(f"{name} в сети. ID: {event.get('from_id', '')}")
            return
        if event_type == "call":
            self._append_call_event(event, local=local)
            return
        self._append_message_event(event, local=local)

    def _append_message_event(self, event: dict[str, Any], local: bool = False) -> None:
        text = str(event.get("t") or "").strip()
        if not text:
            return
        ts = self._event_time(event)
        from_id = str(event.get("from_id") or "")
        to_id = str(event.get("to_id") or "")
        is_dm = bool(to_id)
        profile = self._profile_payload() if local else event.get("profile", {})

        if local:
            if is_dm:
                header = f"[{ts}] Вы -> {self._peer_name(to_id)} (ЛС)"
            else:
                header = f"[{ts}] Вы"
            peer_for_actions = ""
        else:
            dm_mark = " (ЛС)" if is_dm else ""
            header = f"[{ts}] {self._event_name(event)}{dm_mark}"
            peer_for_actions = from_id

        self._add_message_row(
            header=header,
            text=text,
            profile=profile if isinstance(profile, dict) else {},
            peer_id=peer_for_actions,
            peer_name=self._event_name(event),
        )

    def _append_call_event(self, event: dict[str, Any], local: bool = False) -> None:
        action = str(event.get("action") or "")
        from_id = str(event.get("from_id") or "")
        to_id = str(event.get("to_id") or "")
        name = self._event_name(event)
        room_url = str(event.get("room_url") or "")

        if action == "invite" and local:
            text = f"Звонок отправлен: {self._peer_name(to_id)}. Ждём принятия."
            self._add_call_row(text, room_url=room_url)
            return

        if action == "invite":
            try:
                self.bell()
            except Exception:
                pass
            text = f"Входящий звонок от {name}"
            self._add_call_row(
                text,
                room_url=room_url,
                on_accept=lambda e=event: self._answer_call(e, accepted=True),
                on_decline=lambda e=event: self._answer_call(e, accepted=False),
            )
            return

        if action == "accept":
            text = f"{name} принял звонок" if not local else "Звонок принят"
            self._add_call_row(text, room_url=room_url)
            if local or to_id == self.device_id:
                self._open_call_room(room_url)
            return

        if action == "decline":
            text = f"{name} отклонил звонок" if not local else "Звонок отклонён"
            self._add_call_row(text)
            return

        if action == "end":
            self._add_call_row(f"{name} завершил звонок")

    def _add_message_row(
        self,
        header: str,
        text: str,
        profile: dict[str, Any],
        peer_id: str = "",
        peer_name: str = "",
    ) -> None:
        row = ctk.CTkFrame(self.chat_log, corner_radius=8)
        row.grid(row=self._message_row, column=0, sticky="ew", padx=4, pady=4)
        row.grid_columnconfigure(1, weight=1)
        self._message_row += 1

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

        ctk.CTkLabel(body, text=text, anchor="w", justify="left", wraplength=760).grid(
            row=msg_row,
            column=0,
            sticky="ew",
        )

        if peer_id and peer_id != self.device_id:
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

        self._scroll_to_bottom()

    def _add_call_row(
        self,
        text: str,
        room_url: str = "",
        on_accept=None,
        on_decline=None,
    ) -> None:
        row = ctk.CTkFrame(self.chat_log, corner_radius=8)
        row.grid(row=self._message_row, column=0, sticky="ew", padx=4, pady=4)
        row.grid_columnconfigure(0, weight=1)
        self._message_row += 1

        label = ctk.CTkLabel(row, text=text, anchor="w", justify="left", wraplength=780)
        label.grid(row=0, column=0, sticky="ew", padx=10, pady=8)
        buttons = ctk.CTkFrame(row, fg_color="transparent")
        buttons.grid(row=0, column=1, sticky="e", padx=8, pady=6)

        if on_accept:
            ctk.CTkButton(buttons, text="Принять", width=78, command=on_accept).grid(row=0, column=0, padx=2)
        if on_decline:
            ctk.CTkButton(buttons, text="Отклонить", width=86, command=on_decline).grid(row=0, column=1, padx=2)
        if room_url and not on_accept:
            ctk.CTkButton(
                buttons,
                text="Открыть",
                width=78,
                command=lambda url=room_url: self._open_call_room(url),
            ).grid(row=0, column=2, padx=2)

        self._scroll_to_bottom()

    def _append_system(self, text: str) -> None:
        row = ctk.CTkFrame(self.chat_log, fg_color="transparent")
        row.grid(row=self._message_row, column=0, sticky="ew", padx=4, pady=2)
        row.grid_columnconfigure(0, weight=1)
        self._message_row += 1
        ctk.CTkLabel(
            row,
            text=text,
            anchor="w",
            justify="left",
            wraplength=850,
            text_color=("gray35", "gray70"),
        ).grid(row=0, column=0, sticky="ew", padx=8, pady=3)
        self._scroll_to_bottom()

    def _send_chat_from_event(self, _event=None) -> str:
        self._send_chat()
        return "break"

    def _send_chat(self) -> None:
        if not self.chat:
            self._connect_chat()
        text = self.chat_input.get().strip()
        if not text or not self.chat:
            return
        target_id = self.dm_target.get().strip()
        self.chat_input.delete(0, "end")
        self._save_chat_cfg()
        self.chat.update_profile(self._profile_payload())
        event = self.chat.send(text, target_id=target_id)
        if event:
            self._handle_chat_event(event, local=True)

    def _set_dm_target(self, peer_id: str, peer_name: str = "") -> None:
        self.dm_target.delete(0, "end")
        self.dm_target.insert(0, peer_id)
        name = peer_name or self._peer_name(peer_id)
        self._target_lbl.configure(text=f"ЛС: {name}")
        self.chat_input.focus_set()

    def _clear_dm_target(self) -> None:
        self.dm_target.delete(0, "end")
        self._target_lbl.configure(text="ЛС ID")
        self.chat_input.focus_set()

    def _call_target(self) -> None:
        target_id = self.dm_target.get().strip()
        if not target_id:
            messagebox.showwarning("Звонок", "Укажите ID собеседника или нажмите «Звонок» возле сообщения.")
            return
        self._call_peer(target_id, self._peer_name(target_id))

    def _call_peer(self, peer_id: str, peer_name: str = "") -> None:
        if not peer_id or peer_id == self.device_id:
            return
        if not self.chat:
            self._connect_chat()
        if not self.chat:
            return
        self._save_chat_cfg()
        self.chat.update_profile(self._profile_payload())
        call_id = uuid.uuid4().hex[:12]
        room_url = f"https://meet.jit.si/MinecraftToolkitUltimate-{call_id}"
        event = self.chat.send_call(peer_id, "invite", call_id=call_id, room_url=room_url)
        if event:
            self._handle_chat_event(event, local=True)

    def _answer_call(self, invite: dict[str, Any], accepted: bool) -> None:
        if not self.chat:
            self._connect_chat()
        if not self.chat:
            return
        action = "accept" if accepted else "decline"
        event = self.chat.send_call(
            str(invite.get("from_id") or ""),
            action,
            call_id=str(invite.get("call_id") or ""),
            room_url=str(invite.get("room_url") or ""),
        )
        if event:
            self._handle_chat_event(event, local=True)

    def _open_call_room(self, room_url: str) -> None:
        if not room_url:
            return
        try:
            webbrowser.open(room_url)
        except Exception:
            messagebox.showinfo("Звонок", room_url)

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
            self.chat.send_profile()

    def _load_avatar_data(self, path: str) -> str:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image).convert("RGBA")
            image.thumbnail((64, 64))
            canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            x = (64 - image.width) // 2
            y = (64 - image.height) // 2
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

    def _save_chat_cfg(self) -> None:
        cfg = self._chat_cfg()
        cfg["username"] = self.nick.get().strip()
        cfg["device_id"] = self.device_id
        cfg["bio"] = self.bio.get().strip()
        cfg["topic"] = self.topic.get().strip() or DEFAULT_TOPIC
        cfg["enable_lan"] = self.lan_var.get()
        cfg["enable_ntfy"] = self.ntfy_var.get()
        cfg["peers"] = self.peers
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
        try:
            ts = float(event.get("ts") or 0)
        except (TypeError, ValueError):
            ts = 0
        if ts <= 0:
            ts = datetime.datetime.now().timestamp()
        return datetime.datetime.fromtimestamp(ts).strftime("%H:%M")

    def _initials(self, name: str) -> str:
        cleaned = "".join(ch for ch in name.strip() if ch.isalnum())
        return (cleaned[:2] or "?").upper()

    def _copy_device_id(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.device_id)
        self._append_system("ID скопирован в буфер обмена.")

    def _scroll_to_bottom(self) -> None:
        def move() -> None:
            try:
                self.chat_log._parent_canvas.yview_moveto(1.0)
            except Exception:
                pass

        self.after(50, move)

    def _roll_dice(self) -> None:
        import random

        self._fun_out.configure(text=f"Кубик: {random.randint(1, 6)}")

    def on_hide(self) -> None:
        if self.chat:
            self.chat.stop()
