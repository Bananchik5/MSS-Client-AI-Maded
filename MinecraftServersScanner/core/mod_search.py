"""Mod search — Modrinth с несколькими стратегиями (больше находит моды)."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

import requests

from core.config import load_aliases
from core.custom_sources import search_custom_source
from core.parser import clean_mod_name

MODRINTH_API = "https://api.modrinth.com/v2"
USER_AGENT = "MinecraftServersScaner/1.1"

# Forge modId → slug на Modrinth
SLUG_OVERRIDES: dict[str, str] = {
    "jei": "jei",
    "create": "create",
    "curios": "curios-api",
    "flywheel": "flywheel",
    "botania": "botania",
    "patchouli": "patchouli",
    "architectury": "architectury-api",
    "cloth_config": "cloth-config",
    "cloth-config": "cloth-config",
    "forge": "forge",
    "iceandfire": "ice-and-fire-dragons",
    "immersiveengineering": "immersive-engineering",
    "mantle": "mantle",
    "tconstruct": "tinkers-construct",
    "twilightforest": "the-twilight-forest",
    "bloodmagic": "blood-magic",
    "appliedenergistics2": "applied-energistics-2",
    "ae2": "applied-energistics-2",
}


def resolve_alias(name: str) -> str:
    aliases = load_aliases()
    key = name.lower().strip()
    return aliases.get(key, name)


def fuzzy_score(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _slug_variants(query: str) -> list[str]:
    q = query.lower().strip()
    variants = [q]
    if q in SLUG_OVERRIDES:
        variants.insert(0, SLUG_OVERRIDES[q])
    variants.append(q.replace("_", "-"))
    variants.append(q.replace("-", "_"))
    # camelCase-ish: immersiveengineering → immersive-engineering
    spaced = re.sub(r"([a-z])([A-Z])", r"\1-\2", query).lower()
    if spaced not in variants:
        variants.append(spaced.replace("_", "-"))
    out: list[str] = []
    seen: set[str] = set()
    for v in variants:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out


class ModSearchEngine:
    def __init__(
        self,
        version: str = "1.20.1",
        loader: str = "fabric",
        sources: dict | None = None,
        fuzzy_threshold: float = 0.35,
        custom_sources: list | None = None,
    ) -> None:
        self.version = version
        self.loader = loader.lower()
        self.loader_fallbacks = self._loader_chain(self.loader)
        self.sources = sources or {"modrinth": True, "slug_direct": True, "fuzzy_search": True}
        self.custom_sources = custom_sources or []
        self.fuzzy_threshold = fuzzy_threshold
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    @staticmethod
    def _loader_chain(loader: str) -> list[str]:
        loader = loader.lower()
        if loader == "neoforge":
            return ["neoforge", "forge"]
        if loader == "quilt":
            return ["quilt", "fabric"]
        return [loader]

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        cleaned = clean_mod_name(query)
        resolved = resolve_alias(cleaned)

        for src in self.custom_sources:
            if isinstance(src, dict):
                hits = search_custom_source(src, resolved or cleaned, self.version, self.loader, self.session)
                if hits:
                    return hits[:limit]

        if not self.sources.get("modrinth", True):
            return []

        for q in dict.fromkeys([resolved, cleaned, query.strip().lower()]):
            if not q:
                continue

            if self.sources.get("slug_direct", True):
                hit = self._try_slug_lookup(q)
                if hit:
                    return [hit]

            hits = self._search_modrinth(q, limit=limit, strict=True)
            if hits:
                return hits

            hits = self._search_modrinth(q, limit=limit, strict=False)
            if hits:
                return hits

        if self.sources.get("fuzzy_search", True):
            return self._search_modrinth_fuzzy(cleaned or resolved, limit=limit)
        return []

    def _try_slug_lookup(self, query: str) -> dict[str, Any] | None:
        for slug in _slug_variants(query):
            proj = self.find_project_by_slug(slug)
            if proj:
                return {
                    "title": proj.get("title", slug),
                    "slug": proj.get("slug", slug),
                    "source": "Modrinth",
                    "project_id": proj.get("id", ""),
                    "description": (proj.get("description") or "")[:120],
                    "downloads": proj.get("downloads", 0),
                }
        return None

    def _search_modrinth(self, query: str, limit: int = 5, strict: bool = True) -> list[dict[str, Any]]:
        try:
            params: dict[str, Any] = {"query": query, "limit": limit}
            if strict:
                params["facets"] = f'[["versions:{self.version}"]]'
            r = self.session.get(f"{MODRINTH_API}/search", params=params, timeout=15)
            r.raise_for_status()
            hits = self._parse_hits(r.json().get("hits", []))
            if hits:
                return hits
            if strict:
                params["facets"] = f'[["categories:{self.loader}"]]'
                r = self.session.get(f"{MODRINTH_API}/search", params=params, timeout=15)
                r.raise_for_status()
                return self._parse_hits(r.json().get("hits", []))
        except requests.RequestException:
            pass
        return []

    def _search_modrinth_fuzzy(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        try:
            r = self.session.get(
                f"{MODRINTH_API}/search",
                params={"query": query, "limit": 25},
                timeout=15,
            )
            r.raise_for_status()
            scored = []
            for h in r.json().get("hits", []):
                title = h.get("title", "")
                slug = h.get("slug", "")
                score = max(fuzzy_score(query, title), fuzzy_score(query, slug))
                if score >= self.fuzzy_threshold:
                    scored.append((score, h))
            scored.sort(key=lambda x: -x[0])
            return self._parse_hits([h for _, h in scored[:limit]])
        except requests.RequestException:
            return []

    def _parse_hits(self, hits: list[dict]) -> list[dict[str, Any]]:
        out = []
        for h in hits:
            slug = h.get("slug", "")
            out.append(
                {
                    "title": h.get("title", slug),
                    "slug": slug,
                    "source": "Modrinth",
                    "project_id": h.get("project_id", ""),
                    "description": (h.get("description") or "")[:120],
                    "downloads": h.get("downloads", 0),
                }
            )
        return out

    def get_download_url(self, project_id: str, hit: dict | None = None) -> tuple[str, str] | None:
        if hit and hit.get("direct_url"):
            name = hit.get("title", "mod.jar") + ".jar"
            if hit.get("slug"):
                name = f"{hit['slug']}.jar"
            return name, hit["direct_url"]
        try:
            r = self.session.get(f"{MODRINTH_API}/project/{project_id}/version", timeout=15)
            r.raise_for_status()
            versions = r.json()
        except requests.RequestException:
            return None

        for loader in self.loader_fallbacks:
            for ver in versions:
                gv = ver.get("game_versions", [])
                loaders = [x.lower() for x in ver.get("loaders", [])]
                if self.version in gv and loader in loaders:
                    files = ver.get("files", [])
                    if files:
                        f = files[0]
                        return f.get("filename", "mod.jar"), f.get("url", "")

        for ver in versions:
            if self.version in ver.get("game_versions", []):
                files = ver.get("files", [])
                if files:
                    f = files[0]
                    return f.get("filename", "mod.jar"), f.get("url", "")

        if versions:
            files = versions[0].get("files", [])
            if files:
                f = files[0]
                return f.get("filename", "mod.jar"), f.get("url", "")
        return None

    def find_project_by_slug(self, slug: str) -> dict | None:
        try:
            r = self.session.get(f"{MODRINTH_API}/project/{slug}", timeout=15)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            return None

    def get_version_dependencies(self, project_id: str) -> list[str]:
        try:
            r = self.session.get(f"{MODRINTH_API}/project/{project_id}/version", timeout=15)
            r.raise_for_status()
            for ver in r.json():
                if self.version in ver.get("game_versions", []):
                    deps = []
                    for dep in ver.get("dependencies", []):
                        if dep.get("dependency_type") == "required":
                            pid = dep.get("project_id", "")
                            if pid:
                                pr = self.session.get(f"{MODRINTH_API}/project/{pid}", timeout=10)
                                if pr.ok:
                                    deps.append(pr.json().get("slug", pid))
                    return deps
        except requests.RequestException:
            pass
        return []
