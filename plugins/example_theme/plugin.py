"""Example plugin — custom theme (Tokyo Night style)."""
from __future__ import annotations

from pathlib import Path

PLUGIN = {
    "id": "example_theme",
    "name": "Тема Tokyo",
    "version": "1.0.0",
    "author": "MSS",
    "description": "Пример кастомной темы для плагинов",
    "platforms": ["desktop"],
}

THEME = {
    "id": "tokyo_night",
    "name": "Tokyo Night",
    "mode": "dark",
    "color": "blue",
    "tree_bg": "#1a1b26",
    "tree_fg": "#a9b1d6",
    "tree_head": "#24283b",
    "tree_sel": "#7aa2f7",
}


def register(app) -> None:
    app.register_plugin_theme(
        THEME["id"],
        THEME["name"],
        THEME,
        plugin_id=PLUGIN["id"],
        source_dir=Path(__file__).resolve().parent,
    )
