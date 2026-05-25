"""Paths and device id helpers for Android build."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path


def app_data_dir() -> Path:
    root = os.environ.get("ANDROID_PRIVATE") or os.getcwd()
    path = Path(root) / "MSS Client"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _android_fingerprint() -> str:
    try:
        from jnius import autoclass

        Build = autoclass("android.os.Build")
        return hashlib.sha256(f"{Build.MODEL}|{Build.SERIAL}|{Build.FINGERPRINT}".encode()).hexdigest()[:16]
    except Exception:
        return hashlib.sha256(f"{uuid.uuid4().hex}|android".encode()).hexdigest()[:16]


def make_device_id() -> str:
    meta_path = app_data_dir() / "device_meta.json"
    fp = _android_fingerprint()
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(meta, dict) and meta.get("fingerprint") == fp:
                device_id = str(meta.get("device_id") or "").strip()
                if device_id:
                    return device_id
        except (OSError, json.JSONDecodeError):
            pass
    digest = hashlib.sha256(f"{fp}|{uuid.uuid4().hex}".encode()).hexdigest()
    device_id = f"mtu-{digest[:12]}"
    meta_path.write_text(
        json.dumps({"device_id": device_id, "fingerprint": fp}, ensure_ascii=False),
        encoding="utf-8",
    )
    legacy = app_data_dir() / "device_id.txt"
    if legacy.exists():
        try:
            legacy.unlink()
        except OSError:
            pass
    return device_id
