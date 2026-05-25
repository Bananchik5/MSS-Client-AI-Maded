from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from app_paths import app_data_dir, make_device_id

NTFY_BASE = "https://ntfy.sh"
DEFAULT_TOPIC = "minecraft-servers-scaner"


class AndroidChatClient:
    def __init__(self, username: str, topic: str, device_id: str) -> None:
        self.username = username or "android"
        self.topic = topic or DEFAULT_TOPIC
        self.device_id = device_id
        self.session_id = uuid.uuid4().hex
        self.stop_event = threading.Event()
        self.seen: set[str] = set()

    def listen(self, callback) -> None:
        self.stop_event.clear()
        threading.Thread(target=self._listen_ntfy, args=(callback,), daemon=True).start()

    def stop(self) -> None:
        self.stop_event.set()

    def send(self, text: str, target_id: str = "") -> dict[str, Any] | None:
        text = text.strip()
        if not text:
            return None
        event = self._make_event("message", text=text, target_id=target_id.strip())
        self._remember(event["id"])
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        try:
            requests.post(
                f"{NTFY_BASE}/{self.topic}",
                data=payload.encode("utf-8"),
                headers={"Title": self.username, "Tags": "minecraft"},
                timeout=10,
            ).raise_for_status()
        except requests.RequestException as exc:
            event["_delivery_error"] = str(exc)
        return event

    def send_profile(self) -> None:
        event = self._make_event("profile")
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        try:
            requests.post(f"{NTFY_BASE}/{self.topic}", data=payload.encode("utf-8"), timeout=10)
        except requests.RequestException:
            pass

    def _make_event(self, event_type: str, text: str = "", target_id: str = "") -> dict[str, Any]:
        return {
            "v": 2,
            "id": uuid.uuid4().hex,
            "type": event_type,
            "scope": "dm" if target_id else "room",
            "from_id": self.device_id,
            "from_session": self.session_id,
            "to_id": target_id,
            "u": self.username,
            "t": text,
            "ts": time.time(),
            "profile": {"bio": "Android", "avatar": ""},
        }

    def _listen_ntfy(self, callback) -> None:
        url = f"{NTFY_BASE}/{self.topic}/json?since=latest"
        while not self.stop_event.is_set():
            try:
                with requests.get(url, stream=True, timeout=(10, 95)) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if self.stop_event.is_set():
                            break
                        if not line:
                            continue
                        try:
                            item = json.loads(line)
                            if item.get("event") in {"open", "keepalive"}:
                                continue
                            event = json.loads(str(item.get("message") or ""))
                        except (json.JSONDecodeError, TypeError):
                            continue
                        if not self._accept(event):
                            continue
                        callback(event)
            except requests.RequestException:
                time.sleep(3)

    def _accept(self, event: dict[str, Any]) -> bool:
        event_id = str(event.get("id") or "")
        if event_id and not self._remember(event_id):
            return False
        if str(event.get("from_session") or "") == self.session_id:
            return False
        event_type = str(event.get("type") or "message")
        to_id = str(event.get("to_id") or "")
        if event_type == "profile":
            return bool(event.get("from_id"))
        if to_id:
            return to_id == self.device_id or str(event.get("from_id") or "") == self.device_id
        return True

    def _remember(self, event_id: str) -> bool:
        if not event_id:
            return True
        if event_id in self.seen:
            return False
        self.seen.add(event_id)
        if len(self.seen) > 1000:
            self.seen.clear()
        return True


class ChatRoot(BoxLayout):
    device_text = StringProperty("")

    def __init__(self, **kwargs) -> None:
        super().__init__(orientation="vertical", spacing=dp(6), padding=dp(8), **kwargs)
        self.device_id = make_device_id()
        self.client: AndroidChatClient | None = None
        self.contacts: dict[str, str] = self._load_contacts()

        self.nick = TextInput(text="android", hint_text="Ник", multiline=False, size_hint_y=None, height=dp(44))
        self.topic = TextInput(text=DEFAULT_TOPIC, hint_text="Тема", multiline=False, size_hint_y=None, height=dp(44))
        self.target = TextInput(text="", hint_text="ID для ЛС", multiline=False, size_hint_y=None, height=dp(44))
        self.message = TextInput(text="", hint_text="Сообщение", multiline=False, size_hint_y=None, height=dp(44))

        self.add_widget(Label(text=f"Ваш ID: {self.device_id}", size_hint_y=None, height=dp(32)))
        self.add_widget(self.nick)
        self.add_widget(self.topic)

        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        buttons.add_widget(Button(text="Подключить", on_press=lambda *_: self.connect()))
        buttons.add_widget(Button(text="Копировать ID", on_press=lambda *_: self.copy_id()))
        self.add_widget(buttons)

        body = BoxLayout(spacing=dp(6))
        contacts_panel = BoxLayout(orientation="vertical", size_hint_x=0.38)
        contacts_panel.add_widget(Label(text="ЛС", size_hint_y=None, height=dp(28)))
        self.contacts_box = BoxLayout(orientation="vertical", size_hint_y=None)
        self.contacts_box.bind(minimum_height=self.contacts_box.setter("height"))
        contacts_scroll = ScrollView()
        contacts_scroll.add_widget(self.contacts_box)
        contacts_panel.add_widget(contacts_scroll)
        body.add_widget(contacts_panel)

        self.messages = BoxLayout(orientation="vertical", size_hint_y=None)
        self.messages.bind(minimum_height=self.messages.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.messages)
        body.add_widget(scroll)
        self.add_widget(body)

        self.add_widget(self.target)
        self.add_widget(self.message)

        bottom = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        bottom.add_widget(Button(text="Отправить", on_press=lambda *_: self.send()))
        bottom.add_widget(Button(text="Общий чат", on_press=lambda *_: self.clear_target()))
        self.add_widget(bottom)
        self.refresh_contacts()

    def connect(self) -> None:
        if self.client:
            self.client.stop()
        self.client = AndroidChatClient(self.nick.text.strip(), self.topic.text.strip(), self.device_id)
        self.client.listen(lambda event: Clock.schedule_once(lambda *_: self.on_event(event), 0))
        self.client.send_profile()
        self.add_message("system", "Подключено")

    def send(self) -> None:
        if not self.client:
            self.connect()
        if not self.client:
            return
        target = self.target.text.strip()
        event = self.client.send(self.message.text, target)
        if event:
            self.message.text = ""
            self.on_event(event, local=True)

    def on_event(self, event: dict[str, Any], local: bool = False) -> None:
        event_type = str(event.get("type") or "message")
        if event_type == "profile":
            peer_id = str(event.get("from_id") or "")
            if peer_id and peer_id != self.device_id:
                self.contacts[peer_id] = str(event.get("u") or peer_id)
                self.save_contacts()
                self.refresh_contacts()
            return
        from_id = str(event.get("from_id") or "").strip()
        to_id = str(event.get("to_id") or "").strip()
        peer_id = from_id if from_id and from_id != self.device_id else (
            to_id if to_id and to_id != self.device_id else ""
        )
        if peer_id:
            self.contacts[peer_id] = str(event.get("u") or peer_id)
            self.save_contacts()
            self.refresh_contacts()
        prefix = "Вы" if local else str(event.get("u") or "?")
        mark = " ЛС" if event.get("to_id") else ""
        self.add_message(prefix, f"{mark}: {event.get('t') or ''}")

    def add_message(self, user: str, text: str) -> None:
        label = Label(text=f"{user}: {text}", size_hint_y=None, halign="left", valign="top")
        label.bind(texture_size=lambda inst, size: setattr(inst, "height", max(dp(32), size[1] + dp(8))))
        label.text_size = (self.width * 0.56, None)
        self.messages.add_widget(label)

    def refresh_contacts(self) -> None:
        self.contacts_box.clear_widgets()
        if not self.contacts:
            self.contacts_box.add_widget(Label(text="Пока пусто", size_hint_y=None, height=dp(36)))
            return
        for peer_id, name in sorted(self.contacts.items(), key=lambda item: item[1].lower()):
            self.contacts_box.add_widget(
                Button(
                    text=name,
                    size_hint_y=None,
                    height=dp(42),
                    on_press=lambda _btn, pid=peer_id: self.set_target(pid),
                )
            )

    def set_target(self, peer_id: str) -> None:
        self.target.text = peer_id

    def clear_target(self) -> None:
        self.target.text = ""

    def copy_id(self) -> None:
        try:
            from kivy.core.clipboard import Clipboard

            Clipboard.copy(self.device_id)
            self.add_message("system", "ID скопирован")
        except Exception:
            self.add_message("system", self.device_id)

    def _load_contacts(self) -> dict[str, str]:
        path = app_data_dir() / "contacts.json"
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def save_contacts(self) -> None:
        path = app_data_dir() / "contacts.json"
        path.write_text(json.dumps(self.contacts, ensure_ascii=False, indent=2), encoding="utf-8")


class MSSClientAndroid(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._plugin_host = None
        self._root_widget = None

    def build(self):
        from plugin_host import load_android_plugins

        self._plugin_host = load_android_plugins(app_data_dir(), lambda: ChatRoot())
        self._root_widget = self._plugin_host.build_root_with_plugins()
        return self._root_widget

    def show_screen(self, name: str) -> None:
        sm = getattr(self._plugin_host, "_screen_manager", None)
        if sm and name in sm.screen_names:
            sm.current = name


if __name__ == "__main__":
    MSSClientAndroid().run()
