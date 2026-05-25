"""Analyze mods folder: loader, conflicts, broken jars."""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path


LIGHT_KEYWORDS = ("sodium", "lithium", "starlight", "ferritecore", "entityculling")
HEAVY_KEYWORDS = ("create", "ae2", "botania", "twilight", "immersive", "shader")


@dataclass
class ModInfo:
    filename: str
    mod_id: str = ""
    name: str = ""
    version: str = ""
    loader: str = ""
    mc_version: str = ""
    broken: bool = False
    impact: str = "medium"  # light, medium, heavy


@dataclass
class AnalysisReport:
    loader: str = "unknown"
    mods: list[ModInfo] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    broken: list[str] = field(default_factory=list)
    missing_deps: list[str] = field(default_factory=list)
    minimap_count: int = 0


def _read_jar_meta(path: Path) -> ModInfo:
    info = ModInfo(filename=path.name)
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if "fabric.mod.json" in names:
                info.loader = "fabric"
                import json
                data = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="ignore"))
                info.mod_id = data.get("id", "")
                info.name = data.get("name", info.mod_id)
                info.version = data.get("version", "")
                info.mc_version = ",".join(data.get("depends", {}).get("minecraft", ""))
            elif any(n.endswith("mods.toml") for n in names):
                info.loader = "forge"
                tom = [n for n in names if n.endswith("mods.toml")][0]
                text = zf.read(tom).decode("utf-8", errors="ignore").lower()
                if "neoforge" in text:
                    info.loader = "neoforge"
                info.mod_id = path.stem
                info.name = path.stem
            else:
                info.mod_id = path.stem
                info.name = path.stem
    except (zipfile.BadZipFile, OSError):
        info.broken = True
    low = info.filename.lower()
    if any(k in low for k in LIGHT_KEYWORDS):
        info.impact = "light"
    elif any(k in low for k in HEAVY_KEYWORDS):
        info.impact = "heavy"
    return info


def analyze_mods_folder(folder: str | Path, target_mc: str = "1.20.1") -> AnalysisReport:
    folder = Path(folder)
    report = AnalysisReport()
    if not folder.is_dir():
        return report

    jars = list(folder.glob("*.jar"))
    ids_seen: dict[str, str] = {}
    loaders: set[str] = set()
    minimap = 0

    for jar in jars:
        info = _read_jar_meta(jar)
        report.mods.append(info)
        if info.broken:
            report.broken.append(jar.name)
            continue
        if info.loader:
            loaders.add(info.loader)
        if info.mod_id:
            if info.mod_id in ids_seen:
                report.duplicates.append(f"{ids_seen[info.mod_id]} / {jar.name}")
            else:
                ids_seen[info.mod_id] = jar.name
        if "minimap" in jar.name.lower() or "journeymap" in jar.name.lower() or "xaero" in jar.name.lower():
            minimap += 1

    report.minimap_count = minimap
    if minimap > 1:
        report.conflicts.append(f"Multiple minimap mods detected ({minimap})")

    if loaders:
        report.loader = loaders.pop() if len(loaders) == 1 else "mixed: " + ", ".join(loaders)

    return report
