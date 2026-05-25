"""asdfasdf — вкладка MSS Client."""
from __future__ import annotations

import customtkinter as ctk

PLUGIN = {
    "id": "dasdfaf",
    "name": "asdfasdf",
    "version": "1.0.0",
    "author": "1212",
    "description": "2122",
    "platforms": ["desktop"],
}


def register(app) -> None:
    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            frame,
            text="asdfasdf\nИзмените plugin.py под свою задачу.",
            font=ctk.CTkFont(size=15),
            justify="left",
        ).grid(row=0, column=0, padx=20, pady=20, sticky="nw")
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
