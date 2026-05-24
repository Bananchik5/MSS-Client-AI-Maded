"""Пользовательские источники модов (HTTP JSON)."""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import requests

USER_AGENT = "MinecraftServersScaner/1.1"


def search_custom_source(
    source: dict,
    query: str,
    version: str,
    loader: str,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """
    source:
      name, enabled, search_url — шаблон с {query} {version} {loader}
      hits_path — опционально, точка в JSON, напр. "results"
      Ожидаемый элемент: title, slug, project_id (или id), url (опционально)
    """
    if not source.get("enabled", True):
        return []
    url_t = source.get("search_url", "").strip()
    if not url_t:
        return []
    url = url_t.format(
        query=quote(query),
        version=quote(version),
        loader=quote(loader),
    )
    sess = session or requests.Session()
    sess.headers.setdefault("User-Agent", USER_AGENT)
    try:
        r = sess.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, json.JSONDecodeError):
        return []

    hits_path = source.get("hits_path", "")
    if hits_path:
        for part in hits_path.split("."):
            if isinstance(data, dict) and part in data:
                data = data[part]
            else:
                return []

    if not isinstance(data, list):
        return []

    out = []
    for h in data[:10]:
        if not isinstance(h, dict):
            continue
        slug = h.get("slug", h.get("project_id", ""))
        out.append(
            {
                "title": h.get("title", slug),
                "slug": slug,
                "source": source.get("name", "Custom"),
                "project_id": h.get("project_id", h.get("id", "")),
                "description": str(h.get("description", ""))[:120],
                "direct_url": h.get("url", ""),
            }
        )
    return out
