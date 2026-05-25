"""Example plugin — adds a custom sidebar tab."""
from __future__ import annotations

import customtkinter as ctk

PLUGIN = {
    "id": "example_tab",
    "name": "Пример",
    "version": "1.0.0",
    "author": "MSS",
    "description": "Демо-вкладка из плагина",
    "platforms": ["desktop"],
}


def register(app) -> None:
    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            frame,
            text="Это вкладка из плагина example_tab.\nСкопируйте папку и измените plugin.py.",
            font=ctk.CTkFont(size=15),
            justify="left",
        ).grid(row=0, column=0, padx=20, pady=20, sticky="nw")
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
