"""Voice message detection, duration, and normalization."""
from __future__ import annotations

import os
import wave
from pathlib import Path
from typing import Any


def is_voice_media(media: dict[str, Any] | None) -> bool:
    if not media:
        return False
    if media.get("voice"):
        return True
    name = str(media.get("name") or "").lower()
    mime = str(media.get("mime") or "").lower()
    if mime.startswith("audio/"):
        return True
    return name.endswith((".wav", ".ogg", ".mp3", ".m4a", ".webm", ".opus"))


def normalize_voice_media(media: dict[str, Any]) -> dict[str, Any]:
    out = dict(media)
    out["voice"] = True
    if not str(out.get("mime") or "").startswith("audio/"):
        out["mime"] = "audio/wav"
    name = str(out.get("name") or "")
    if not name.lower().endswith(".wav"):
        out["name"] = "voice.wav"
    return out


def voice_store_suffix() -> str:
    return ".wav"


def wav_duration_seconds(path: str) -> float:
    """Length of a WAV file in seconds (0 if unknown)."""
    path = str(path or "").strip()
    if not path or not os.path.isfile(path):
        return 0.0
    try:
        with wave.open(path, "rb") as wf:
            rate = wf.getframerate()
            if rate <= 0:
                return 0.0
            return wf.getnframes() / float(rate)
    except (wave.Error, OSError):
        return 0.0


def media_duration_seconds(media: dict[str, Any], path: str = "") -> float:
    raw = media.get("duration_sec") or media.get("duration")
    try:
        sec = float(raw)
        if sec > 0:
            return sec
    except (TypeError, ValueError):
        pass
    if path:
        return wav_duration_seconds(path)
    local = str(media.get("local_path") or "").strip()
    if local:
        return wav_duration_seconds(local)
    return 0.0


def format_duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds or 0))
    total = int(round(seconds))
    minutes, secs = divmod(total, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def resolve_playable_path(
    media: dict[str, Any],
    *,
    download_fn=None,
    event_id: str = "",
) -> str:
    """Return local path suitable for in-app playback."""
    local_path = str(media.get("local_path") or "").strip()
    if local_path and os.path.isfile(local_path):
        return local_path
    url = str(media.get("url") or "").strip()
    if url and download_fn and event_id:
        path = download_fn(url, media, event_id)
        if path and os.path.isfile(path):
            media["local_path"] = path
            return path
    return ""
