"""Chat transport: LAN multicast plus an optional ntfy.sh topic."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import socket
import struct
import threading
import time
import uuid
from typing import Any, Callable

from core.chat_groups import is_group_id

import requests

MCAST_GRP = "239.255.77.77"
MCAST_PORT = 47777
NTFY_BASE = "https://ntfy.sh"
DEFAULT_TOPIC = "minecraft-servers-scaner"

ChatEvent = dict[str, Any]
ChatCallback = Callable[[ChatEvent], None]


def make_device_id() -> str:
    """Return a stable per-device id without exposing the raw MAC address."""
    seed = f"{uuid.getnode()}|{socket.gethostname()}"
    digest = hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()
    return f"mtu-{digest[:12]}"


class ChatClient:
    def __init__(
        self,
        username: str,
        topic: str = DEFAULT_TOPIC,
        device_id: str = "",
        profile: dict[str, Any] | None = None,
        enable_lan: bool = True,
        enable_ntfy: bool = True,
        groups: dict[str, Any] | None = None,
    ) -> None:
        self.username = username or f"user-{uuid.uuid4().hex[:6]}"
        self.topic = topic or DEFAULT_TOPIC
        self.device_id = device_id or make_device_id()
        self.session_id = uuid.uuid4().hex
        self.profile = profile or {}
        self.enable_lan = enable_lan
        self.enable_ntfy = enable_ntfy
        self.groups: dict[str, Any] = groups or {}
        self._stop = threading.Event()
        self._seen: set[str] = set()
        self._seen_order: list[str] = []
        self._seen_lock = threading.Lock()
        self._lan_sock: socket.socket | None = None
        self.last_error = ""

    def stop(self) -> None:
        self._stop.set()
        if self._lan_sock:
            try:
                self._lan_sock.close()
            except OSError:
                pass

    def update_profile(self, profile: dict[str, Any]) -> None:
        self.profile = profile or {}

    def set_groups(self, groups: dict[str, Any]) -> None:
        self.groups = groups or {}

    def send(
        self,
        text: str,
        target_id: str = "",
        group_id: str = "",
    ) -> ChatEvent | None:
        text = text.strip()
        if not text:
            return None
        group_id = group_id.strip()
        target_id = target_id.strip()
        if group_id:
            event = self._make_event("message", text=text, group_id=group_id, scope="group")
        else:
            event = self._make_event(
                "message",
                text=text,
                target_id=target_id,
                scope="dm" if target_id else "room",
            )
        return self._broadcast(event)

    def send_voice(
        self,
        path: str,
        target_id: str = "",
        group_id: str = "",
        caption: str = "",
    ) -> ChatEvent | None:
        return self.send_media(
            path,
            target_id=target_id,
            caption=caption,
            group_id=group_id,
            as_voice=True,
        )

    def send_media(
        self,
        path: str,
        target_id: str = "",
        caption: str = "",
        group_id: str = "",
        as_voice: bool = False,
    ) -> ChatEvent | None:
        path = path.strip()
        if not path or not os.path.isfile(path):
            return None
        group_id = group_id.strip()
        target_id = target_id.strip()
        filename = os.path.basename(path)
        mime_type, _ = mimetypes.guess_type(path)
        if as_voice or filename.lower().endswith(".wav"):
            filename = "voice.wav"
            mime_type = "audio/wav"
        if group_id:
            event = self._make_event("media", text=caption.strip(), group_id=group_id, scope="group")
        else:
            event = self._make_event(
                "media",
                text=caption.strip(),
                target_id=target_id,
                scope="dm" if target_id else "room",
            )
        from core.media_voice import wav_duration_seconds

        duration = wav_duration_seconds(path) if as_voice or (mime_type or "").startswith("audio/") else 0.0
        event["media"] = {
            "name": filename,
            "mime": mime_type or "application/octet-stream",
            "size": os.path.getsize(path),
            "local_path": path,
            "voice": bool(as_voice),
            "duration_sec": round(duration, 2) if duration > 0 else 0,
        }
        return self._broadcast(event, media_path=path)

    def send_profile(self) -> ChatEvent:
        return self._broadcast(self._make_event("profile"))

    def send_call(
        self,
        target_id: str,
        action: str,
        call_id: str = "",
        room_url: str = "",
        group_id: str = "",
    ) -> ChatEvent | None:
        group_id = group_id.strip()
        target_id = target_id.strip()
        if group_id:
            event = self._make_event("call", group_id=group_id, scope="group")
        elif target_id:
            event = self._make_event("call", target_id=target_id, scope="dm")
        else:
            return None
        event["action"] = action
        event["call_id"] = call_id or uuid.uuid4().hex
        event["room_url"] = room_url
        return self._broadcast(event)

    def listen(self, on_event: ChatCallback) -> None:
        self._stop.clear()
        if self.enable_lan:
            threading.Thread(target=self._listen_lan, args=(on_event,), daemon=True).start()
        if self.enable_ntfy:
            threading.Thread(target=self._listen_ntfy, args=(on_event,), daemon=True).start()

    def _make_event(
        self,
        event_type: str,
        text: str = "",
        target_id: str = "",
        scope: str = "room",
        group_id: str = "",
    ) -> ChatEvent:
        group_id = group_id.strip()
        members: list[str] = []
        if group_id:
            scope = "group"
            g = self.groups.get(group_id) if isinstance(self.groups.get(group_id), dict) else {}
            members = [str(m).strip() for m in (g.get("members") or []) if str(m).strip()]
            if self.device_id and self.device_id not in members:
                members.append(self.device_id)
            target_id = group_id
        event: ChatEvent = {
            "v": 2,
            "id": uuid.uuid4().hex,
            "type": event_type,
            "scope": scope,
            "from_id": self.device_id,
            "from_session": self.session_id,
            "to_id": target_id,
            "u": self.username,
            "t": text,
            "ts": time.time(),
            "profile": self._compact_profile(),
        }
        if group_id:
            event["group_id"] = group_id
            event["members"] = members
        return event

    def _compact_profile(self) -> dict[str, str]:
        bio = str(self.profile.get("bio", ""))[:240]
        avatar = str(self.profile.get("avatar", ""))
        return {
            "bio": bio,
            "avatar": avatar[:24000],
        }

    def _broadcast(self, event: ChatEvent, media_path: str = "") -> ChatEvent:
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        self._remember(str(event["id"]))
        errors: list[str] = []
        if self.enable_lan and not media_path:
            self._send_lan(payload)
        if media_path and not self.enable_ntfy:
            errors.append("для фото/видео включите Интернет (ntfy.sh)")
        if self.enable_ntfy:
            err = self._send_ntfy(event, media_path=media_path)
            if err:
                errors.append(err)
        self.last_error = "; ".join(errors)
        if self.last_error:
            event["_delivery_error"] = self.last_error
        return event

    def _send_lan(self, payload: str) -> None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                sock.sendto(payload.encode("utf-8"), (MCAST_GRP, MCAST_PORT))
        except OSError:
            pass

    def _send_ntfy(self, event: ChatEvent, media_path: str = "") -> str:
        payload = self._encode_ntfy_event(event)
        try:
            if media_path:
                with open(media_path, "rb") as f:
                    response = requests.put(
                        f"{NTFY_BASE}/{self.topic}",
                        data=f,
                        headers={
                            "Title": self._safe_header_text(self.username),
                            "Message": self._safe_header_text(payload),
                            "Filename": self._safe_filename(os.path.basename(media_path)),
                            "Tags": "minecraft",
                        },
                        timeout=(10, 120),
                    )
            else:
                response = requests.post(
                    f"{NTFY_BASE}/{self.topic}",
                    data=payload.encode("utf-8"),
                    headers={
                        "Title": self._safe_header_text(self.username),
                        "Tags": "minecraft",
                        "Content-Type": "text/plain; charset=utf-8",
                    },
                    timeout=10,
                )
            response.raise_for_status()
        except Exception:
            return "ntfy.sh недоступен или отклонил сообщение"
        return ""

    def _safe_header_text(self, text: str) -> str:
        return text.encode("ascii", errors="backslashreplace").decode("ascii")

    def _safe_filename(self, filename: str) -> str:
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._")
        return filename or "attachment.bin"

    def _encode_ntfy_event(self, event: ChatEvent) -> str:
        data = dict(event)
        data.pop("_delivery_error", None)
        profile = dict(data.get("profile") or {})
        data["profile"] = profile
        if data.get("type") != "profile":
            profile.pop("avatar", None)
        if isinstance(data.get("media"), dict):
            media = dict(data["media"])
            media.pop("local_path", None)
            data["media"] = media
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if len(payload.encode("utf-8")) <= 3500:
            return payload

        # Public ntfy topics reject large messages. Keep chat/calls reliable and
        # leave big avatars for LAN delivery.
        profile.pop("avatar", None)
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    def _listen_lan(self, on_event: ChatCallback) -> None:
        try:
            self._lan_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            self._lan_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                self._lan_sock.bind(("", MCAST_PORT))
            except OSError:
                self._lan_sock.bind(("0.0.0.0", MCAST_PORT))
            mreq = struct.pack("4s4s", socket.inet_aton(MCAST_GRP), socket.inet_aton("0.0.0.0"))
            self._lan_sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            self._lan_sock.settimeout(1.0)
            while not self._stop.is_set():
                try:
                    data, _ = self._lan_sock.recvfrom(65535)
                    self._handle_payload(data.decode("utf-8", errors="ignore"), on_event)
                except socket.timeout:
                    continue
                except OSError:
                    break
        except OSError:
            pass

    def _listen_ntfy(self, on_event: ChatCallback) -> None:
        url = f"{NTFY_BASE}/{self.topic}/json?since=latest"
        while not self._stop.is_set():
            try:
                with requests.get(url, stream=True, timeout=(10, 95)) as response:
                    response.raise_for_status()
                    for line in response.iter_lines():
                        if self._stop.is_set():
                            break
                        if not line:
                            continue
                        try:
                            ntfy_event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if ntfy_event.get("event") in {"open", "keepalive"}:
                            continue
                        raw = str(ntfy_event.get("message", ""))
                        fallback_ts = float(ntfy_event.get("time") or time.time())
                        fallback_id = str(ntfy_event.get("id") or "")
                        attachment = ntfy_event.get("attachment")
                        self._handle_payload(raw, on_event, fallback_id, fallback_ts, attachment)
            except (requests.RequestException, ValueError):
                time.sleep(3)

    def _handle_payload(
        self,
        raw: str,
        on_event: ChatCallback,
        fallback_id: str = "",
        fallback_ts: float | None = None,
        attachment: dict[str, Any] | None = None,
    ) -> None:
        event = self._decode_event(raw, fallback_id, fallback_ts, attachment)
        if not event:
            return
        event_id = str(event.get("id") or "")
        if event_id and not self._remember(event_id):
            return
        if self._is_own_echo(event):
            return
        if not self._is_for_this_client(event):
            return
        on_event(event)

    def _decode_event(
        self,
        raw: str,
        fallback_id: str = "",
        fallback_ts: float | None = None,
        attachment: dict[str, Any] | None = None,
    ) -> ChatEvent | None:
        ts = fallback_ts or time.time()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = None

        if isinstance(data, dict):
            if "type" not in data:
                data["type"] = "message"
            if "scope" not in data:
                data["scope"] = "room"
            if "id" not in data:
                data["id"] = fallback_id or hashlib.sha1(raw.encode("utf-8")).hexdigest()
            if "ts" not in data:
                data["ts"] = ts
            data.setdefault("from_id", "")
            data.setdefault("to_id", "")
            data.setdefault("from_session", "")
            data.setdefault("u", "?")
            data.setdefault("t", "")
            data.setdefault("profile", {})
            if attachment:
                media = dict(data.get("media") or {})
                media.update(
                    {
                        "name": attachment.get("name") or media.get("name") or "attachment",
                        "mime": attachment.get("type") or media.get("mime") or "",
                        "size": attachment.get("size") or media.get("size") or 0,
                        "url": attachment.get("url") or "",
                        "expires": attachment.get("expires") or 0,
                    }
                )
                data["media"] = media
                mime = str(media.get("mime") or "").lower()
                if mime.startswith("audio/") or str(media.get("name") or "").lower().endswith(".wav"):
                    media["voice"] = True
            return data

        if ":" in raw:
            user, _, text = raw.partition(":")
            stable = fallback_id or hashlib.sha1(raw.encode("utf-8")).hexdigest()
            return {
                "v": 1,
                "id": stable,
                "type": "message",
                "scope": "room",
                "from_id": "",
                "from_session": "",
                "to_id": "",
                "u": user.strip() or "?",
                "t": text.strip(),
                "ts": ts,
                "profile": {},
            }
        return None

    def _remember(self, event_id: str) -> bool:
        if not event_id:
            return True
        with self._seen_lock:
            if event_id in self._seen:
                return False
            self._seen.add(event_id)
            self._seen_order.append(event_id)
            while len(self._seen_order) > 1000:
                old = self._seen_order.pop(0)
                self._seen.discard(old)
        return True

    def _is_own_echo(self, event: ChatEvent) -> bool:
        session_id = str(event.get("from_session") or "")
        return bool(session_id) and session_id == self.session_id

    def _is_for_this_client(self, event: ChatEvent) -> bool:
        event_type = str(event.get("type") or "message")
        from_id = str(event.get("from_id") or "")
        to_id = str(event.get("to_id") or "")
        scope = str(event.get("scope") or "room")
        group_id = str(event.get("group_id") or "")
        if is_group_id(to_id) and not group_id:
            group_id = to_id
        if event_type == "profile":
            return bool(from_id)
        if scope == "group" or group_id:
            members = event.get("members")
            if isinstance(members, list) and members:
                return self.device_id in [str(m) for m in members]
            g = self.groups.get(group_id) if isinstance(self.groups.get(group_id), dict) else {}
            mem = [str(m) for m in (g.get("members") or [])]
            return self.device_id in mem or from_id == self.device_id
        if event_type == "call":
            if scope == "group" or is_group_id(to_id):
                return self._is_for_this_client({**event, "scope": "group", "group_id": group_id or to_id})
            return to_id == self.device_id or from_id == self.device_id
        if scope == "dm" or (to_id and not is_group_id(to_id)):
            return to_id == self.device_id or from_id == self.device_id
        return True
