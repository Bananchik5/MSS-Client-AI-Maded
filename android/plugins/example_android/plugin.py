"""Example Android plugin — extra screen in the Kivy app."""
from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

PLUGIN = {
    "id": "example_android",
    "name": "Пример",
    "version": "1.0.0",
    "author": "MSS",
    "description": "Демо-экран Android",
    "platforms": ["android"],
}


def register(app) -> None:
    def build_screen():
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(
            Label(
                text="Плагин example_android.\nСкопируйте папку в android/plugins/.",
                size_hint_y=None,
                height=dp(80),
            )
        )
        return box

    app.register_plugin_screen(PLUGIN["id"], PLUGIN["name"], build_screen)
