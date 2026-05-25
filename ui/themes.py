"""Темы dark / white + кастомные темы плагинов."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import tkinter.ttk as ttk

_BUILTIN = {
    "dark": {
        "mode": "dark",
        "color": "blue",
        "tree_bg": "#252526",
        "tree_fg": "#ffffff",
        "tree_head": "#2d2d30",
        "tree_sel": "#007acc",
        "label": "Dark",
        "builtin": True,
    },
    "white": {
        "mode": "light",
        "color": "blue",
        "tree_bg": "#ffffff",
        "tree_fg": "#1a1a1a",
        "tree_head": "#e8e8e8",
        "tree_sel": "#0078d4",
        "label": "White",
        "builtin": True,
    },
}

THEMES: dict[str, dict] = dict(_BUILTIN)
_current = "dark"


def get_theme() -> str:
    return _current


def reset_to_builtin_only() -> None:
    """After full data reset — drop plugin themes until next load."""
    THEMES.clear()
    THEMES.update(dict(_BUILTIN))


def theme_display_name(theme_id: str) -> str:
    t = THEMES.get(theme_id, {})
    return str(t.get("label") or theme_id)


def all_theme_ids() -> list[str]:
    builtin = [k for k, v in _BUILTIN.items()]
    custom = [k for k in THEMES if k not in _BUILTIN]
    return builtin + sorted(custom)


def register_custom_theme(
    theme_id: str,
    label: str,
    spec: dict,
    *,
    plugin_id: str = "",
    source_dir: Path | None = None,
) -> bool:
    """Register a plugin theme. spec may include ctk_theme_file (path to json)."""
    theme_id = theme_id.strip().lower().replace(" ", "_")
    if not theme_id or theme_id in _BUILTIN:
        return False
    entry = {
        "mode": spec.get("mode", "dark"),
        "color": spec.get("color", "blue"),
        "tree_bg": spec.get("tree_bg", "#252526"),
        "tree_fg": spec.get("tree_fg", "#ffffff"),
        "tree_head": spec.get("tree_head", "#2d2d30"),
        "tree_sel": spec.get("tree_sel", "#007acc"),
        "label": label or theme_id,
        "builtin": False,
        "plugin_id": plugin_id,
    }
    ctk_file = spec.get("ctk_theme_file") or spec.get("ctk_theme_path")
    if ctk_file and source_dir:
        src = Path(ctk_file)
        if not src.is_absolute():
            src = source_dir / src
        if src.is_file():
            dest_dir = Path(__file__).resolve().parent.parent / "data" / "plugin_themes"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / f"{plugin_id or theme_id}_{src.name}"
            try:
                shutil.copy2(src, dest)
                entry["ctk_theme_path"] = str(dest)
            except OSError:
                pass
    THEMES[theme_id] = entry
    return True


def unregister_plugin_themes(plugin_id: str) -> None:
    to_remove = [k for k, v in THEMES.items() if v.get("plugin_id") == plugin_id and not v.get("builtin")]
    for k in to_remove:
        THEMES.pop(k, None)


def apply_theme(name: str) -> dict:
    import customtkinter as ctk

    global _current
    if name not in THEMES:
        name = "dark"
    _current = name
    t = THEMES[name]
    ctk.set_appearance_mode(t["mode"])
    ctk_path = t.get("ctk_theme_path")
    if ctk_path and Path(ctk_path).is_file():
        try:
            ctk.set_default_color_theme(ctk_path)
        except Exception:
            ctk.set_default_color_theme(t.get("color", "blue"))
    else:
        ctk.set_default_color_theme(t.get("color", "blue"))
    return t


def style_treeview(widget=None) -> None:
    """Применить стиль Treeview под текущую тему."""
    t = THEMES.get(_current, _BUILTIN["dark"])
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure(
        "MTK.Treeview",
        background=t["tree_bg"],
        foreground=t["tree_fg"],
        fieldbackground=t["tree_bg"],
        rowheight=28,
        font=("Segoe UI", 10),
    )
    style.configure(
        "MTK.Treeview.Heading",
        background=t["tree_head"],
        foreground=t["tree_fg"],
        font=("Segoe UI", 10, "bold"),
    )
    style.map("MTK.Treeview", background=[("selected", t["tree_sel"])])
    if widget is not None:
        widget.configure(style="MTK.Treeview")
