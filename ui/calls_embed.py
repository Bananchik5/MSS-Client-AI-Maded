"""Calls tab — organized UI, reliable Jitsi window."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from core.call_window import open_call_window
from core.chat_options import chat_options


class CallsEmbedPanel(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self.active_url = ""
        self.active_peer = ""
        self._call_rows = 0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        header.grid_columnconfigure(0, weight=1)

        self._title = ctk.CTkLabel(header, text="", font=ctk.CTkFont(size=16, weight="bold"), anchor="w")
        self._title.grid(row=0, column=0, sticky="w")
        self._peer_lbl = ctk.CTkLabel(header, text="", anchor="w", text_color=("gray30", "gray65"))
        self._peer_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="e", padx=4)
        self._join_btn = ctk.CTkButton(actions, text="", command=self._join_call, fg_color="green", width=150)
        self._join_btn.grid(row=0, column=0, padx=4, pady=2)
        self._copy_btn = ctk.CTkButton(actions, text="", command=self._copy_link, width=120)
        self._copy_btn.grid(row=1, column=0, padx=4, pady=2)
        self._hangup_btn = ctk.CTkButton(actions, text="", command=self._hangup, width=120)
        self._hangup_btn.grid(row=2, column=0, padx=4, pady=2)

        hist_wrap = ctk.CTkFrame(self, fg_color="transparent")
        hist_wrap.grid(row=1, column=0, sticky="ew", padx=8, pady=4)
        hist_wrap.grid_columnconfigure(0, weight=1)
        self._history_lbl = ctk.CTkLabel(hist_wrap, text="", anchor="w", font=ctk.CTkFont(size=12, weight="bold"))
        self._history_lbl.grid(row=0, column=0, sticky="w", padx=4, pady=(4, 2))
        self._calls_log = ctk.CTkScrollableFrame(hist_wrap, height=130)
        self._calls_log.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self._calls_log.grid_columnconfigure(0, weight=1)

        self._embed_card = ctk.CTkFrame(self, corner_radius=10)
        self._embed_card.grid(row=2, column=0, sticky="nsew", padx=8, pady=8)
        self._embed_card.grid_columnconfigure(0, weight=1)
        self._embed_card.grid_rowconfigure(1, weight=1)

        self._hint = ctk.CTkLabel(self._embed_card, text="", justify="left", wraplength=720, anchor="w")
        self._hint.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))

        self._url_lbl = ctk.CTkLabel(
            self._embed_card,
            text="",
            anchor="w",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=("gray35", "gray60"),
        )
        self._url_lbl.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 12))

        self._placeholder = ctk.CTkLabel(
            self._embed_card,
            text="",
            justify="center",
            font=ctk.CTkFont(size=13),
        )
        self._placeholder.grid(row=2, column=0, sticky="nsew", padx=20, pady=20)

        self.apply_i18n()

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._title.configure(text=tr("tab_calls"))
        self._history_lbl.configure(text=tr("call_history"))
        self._join_btn.configure(text=tr("call_open_window"))
        self._copy_btn.configure(text=tr("call_copy_link"))
        self._hangup_btn.configure(text=tr("call_hangup"))
        self._hint.configure(text=tr("call_hint_embed"))
        if not self.active_url:
            self._placeholder.configure(text=tr("call_waiting"))

    def add_call_notice(self, text: str, room_url: str = "", on_accept=None, on_decline=None) -> None:
        row = ctk.CTkFrame(self._calls_log, corner_radius=8)
        row.grid(row=self._call_rows, column=0, sticky="ew", padx=2, pady=3)
        self._call_rows += 1
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(row, text=text, anchor="w", wraplength=560, justify="left").grid(
            row=0, column=0, sticky="ew", padx=10, pady=8
        )
        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.grid(row=0, column=1, padx=6, pady=4)
        col = 0
        if on_accept:
            ctk.CTkButton(btns, text=self.app.tr("call_accept"), width=78, command=on_accept).grid(
                row=0, column=col, padx=2
            )
            col += 1
        if on_decline:
            ctk.CTkButton(btns, text=self.app.tr("call_decline"), width=86, command=on_decline).grid(
                row=0, column=col, padx=2
            )
            col += 1
        if room_url and not on_accept:
            ctk.CTkButton(
                btns,
                text=self.app.tr("call_join"),
                width=88,
                command=lambda u=room_url, t=text: self._notice_join(u, t),
            ).grid(row=0, column=col, padx=2)

    def _notice_join(self, url: str, _text: str) -> None:
        self.open_call(url)

    def open_call(self, room_url: str, peer_name: str = "") -> None:
        self.active_url = (room_url or "").strip()
        self.active_peer = peer_name or ""
        if self.active_peer:
            self._peer_lbl.configure(text=f"{self.app.tr('call_with')}: {self.active_peer}")
        else:
            self._peer_lbl.configure(text="")
        self._url_lbl.configure(text=self.active_url or "—")
        self._placeholder.configure(text=self.app.tr("call_ready_press_join"))
        opts = chat_options(self.app.config)
        if self.active_url and opts.get("auto_join_calls", True):
            self.after(300, self._join_call)

    def _join_call(self) -> None:
        if not self.active_url:
            messagebox.showinfo(self.app.tr("tab_calls"), self.app.tr("call_waiting"))
            return
        if open_call_window(self.active_url, self.app.tr("tab_calls")):
            self._placeholder.configure(text=self.app.tr("call_window_launched"))
        else:
            messagebox.showerror(self.app.tr("error"), self.app.tr("call_open_failed"))

    def _copy_link(self) -> None:
        if not self.active_url:
            return
        self.clipboard_clear()
        self.clipboard_append(self.active_url)
        messagebox.showinfo(self.app.tr("success"), self.app.tr("call_link_copied"))

    def _hangup(self) -> None:
        self.active_url = ""
        self.active_peer = ""
        self._peer_lbl.configure(text="")
        self._url_lbl.configure(text="")
        self.apply_i18n()
