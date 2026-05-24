"""Chat transport: LAN multicast plus an optional ntfy.sh topic."""
from __future__ import annotations

import hashlib
import json
import socket
import struct
import threading
import time
import uuid
from typing import Any, Callable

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
    ) -> None:
        self.username = username or f"user-{uuid.uuid4().hex[:6]}"
        self.topic = topic or DEFAULT_TOPIC
        self.device_id = device_id or make_device_id()
        self.profile = profile or {}
        self.enable_lan = enable_lan
        self.enable_ntfy = enable_ntfy
        self._stop = threading.Event()
        self._seen: set[str] = set()
        self._seen_order: list[str] = []
        self._seen_lock = threading.Lock()
        self._lan_sock: socket.socket | None = None

    def stop(self) -> None:
        self._stop.set()
        if self._lan_sock:
            try:
                self._lan_sock.close()
            except OSError:
                pass

    def update_profile(self, profile: dict[str, Any]) -> None:
        self.profile = profile or {}

    def send(self, text: str, target_id: str = "") -> ChatEvent | None:
        text = text.strip()
        if not text:
            return None
        target_id = target_id.strip()
        event = self._make_event(
            "message",
            text=text,
            target_id=target_id,
            scope="dm" if target_id else "room",
        )
        return self._broadcast(event)

    def send_profile(self) -> ChatEvent:
        return self._broadcast(self._make_event("profile"))

    def send_call(
        self,
        target_id: str,
        action: str,
        call_id: str = "",
        room_url: str = "",
    ) -> ChatEvent | None:
        target_id = target_id.strip()
        if not target_id:
            return None
        event = self._make_event("call", target_id=target_id, scope="dm")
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
    ) -> ChatEvent:
        return {
            "v": 2,
            "id": uuid.uuid4().hex,
            "type": event_type,
            "scope": scope,
            "from_id": self.device_id,
            "to_id": target_id,
            "u": self.username,
            "t": text,
            "ts": time.time(),
            "profile": self._compact_profile(),
        }

    def _compact_profile(self) -> dict[str, str]:
        bio = str(self.profile.get("bio", ""))[:240]
        avatar = str(self.profile.get("avatar", ""))
        return {
            "bio": bio,
            "avatar": avatar[:24000],
        }

    def _broadcast(self, event: ChatEvent) -> ChatEvent:
        payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        self._remember(str(event["id"]))
        if self.enable_lan:
            self._send_lan(payload)
        if self.enable_ntfy:
            self._send_ntfy(payload)
        return event

    def _send_lan(self, payload: str) -> None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                sock.sendto(payload.encode("utf-8"), (MCAST_GRP, MCAST_PORT))
        except OSError:
            pass

    def _send_ntfy(self, payload: str) -> None:
        try:
            requests.post(
                f"{NTFY_BASE}/{self.topic}",
                data=payload.encode("utf-8"),
                headers={"Title": self.username, "Tags": "minecraft"},
                timeout=10,
            )
        except requests.RequestException:
            pass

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
        url = f"{NTFY_BASE}/{self.topic}/json?since=now"
        while not self._stop.is_set():
            try:
                with requests.get(url, stream=True, timeout=(10, 95)) as response:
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
                        self._handle_payload(raw, on_event, fallback_id, fallback_ts)
            except (requests.RequestException, ValueError):
                time.sleep(3)

    def _handle_payload(
        self,
        raw: str,
        on_event: ChatCallback,
        fallback_id: str = "",
        fallback_ts: float | None = None,
    ) -> None:
        event = self._decode_event(raw, fallback_id, fallback_ts)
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
            data.setdefault("u", "?")
            data.setdefault("t", "")
            data.setdefault("profile", {})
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
        return str(event.get("from_id") or "") == self.device_id

    def _is_for_this_client(self, event: ChatEvent) -> bool:
        event_type = str(event.get("type") or "message")
        from_id = str(event.get("from_id") or "")
        to_id = str(event.get("to_id") or "")
        scope = str(event.get("scope") or "room")
        if event_type == "profile":
            return bool(from_id)
        if event_type == "call":
            return to_id == self.device_id or from_id == self.device_id
        if scope == "dm" or to_id:
            return to_id == self.device_id or from_id == self.device_id
        return True
