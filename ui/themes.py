"""Темы dark / white с контрастными цветами."""
from __future__ import annotations

import tkinter.ttk as ttk

THEMES = {
    "dark": {
        "mode": "dark",
        "color": "blue",
        "tree_bg": "#252526",
        "tree_fg": "#ffffff",
        "tree_head": "#2d2d30",
        "tree_sel": "#007acc",
    },
    "white": {
        "mode": "light",
        "color": "blue",
        "tree_bg": "#ffffff",
        "tree_fg": "#1a1a1a",
        "tree_head": "#e8e8e8",
        "tree_sel": "#0078d4",
    },
}

_current = "dark"


def get_theme() -> str:
    return _current


def apply_theme(name: str) -> dict:
    import customtkinter as ctk

    global _current
    if name not in THEMES:
        name = "dark"
    _current = name
    t = THEMES[name]
    ctk.set_appearance_mode(t["mode"])
    ctk.set_default_color_theme(t["color"])
    return t


def style_treeview(widget=None) -> None:
    """Применить стиль Treeview под текущую тему."""
    t = THEMES.get(_current, THEMES["dark"])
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
