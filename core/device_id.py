"""Chat device id: per-machine fingerprint and regeneration."""
from __future__ import annotations

import hashlib
import socket
import uuid
from typing import Any

from core.chat import make_device_id


def machine_fingerprint() -> str:
    """Stable hash for this computer (MAC + hostname). Changes when you switch PCs."""
    seed = f"{uuid.getnode()}|{socket.gethostname()}"
    return hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()[:16]


def resolve_device_id(chat_cfg: dict[str, Any], *, force_new: bool = False) -> str:
    """
    Return chat device_id for this machine.
    Regenerates when empty, fingerprint mismatch (new PC), or force_new.
    """
    fp = machine_fingerprint()
    if not force_new:
        stored_fp = str(chat_cfg.get("device_fingerprint") or "").strip()
        device_id = str(chat_cfg.get("device_id") or "").strip()
        if device_id and stored_fp == fp:
            return device_id
    new_id = make_device_id()
    chat_cfg["device_id"] = new_id
    chat_cfg["device_fingerprint"] = fp
    return new_id


def regenerate_device_id(chat_cfg: dict[str, Any]) -> str:
    """New random id on this machine (same fingerprint, new mtu-… id)."""
    return resolve_device_id(chat_cfg, force_new=True)
