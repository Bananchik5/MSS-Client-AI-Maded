"""In-app voice/video calls (Jitsi embed)."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

_WEBVIEW_THREAD: threading.Thread | None = None
_WEBVIEW_STARTED = False


class CallsFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.active_url = ""
        self.active_peer = ""

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        self._title = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=20, weight="bold"))
        self._title.grid(row=0, column=0, sticky="w", padx=12, pady=8)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        top.grid_columnconfigure(1, weight=1)

        self._peer_lbl = ctk.CTkLabel(top, text="", anchor="w")
        self._peer_lbl.grid(row=0, column=0, columnspan=2, sticky="w", pady=2)

        self._url_lbl = ctk.CTkLabel(top, text="", anchor="w", text_color=("gray30", "gray65"))
        self._url_lbl.grid(row=1, column=0, columnspan=2, sticky="w", pady=2)

        self._join_btn = ctk.CTkButton(top, text="", command=self._join_call, fg_color="green", width=160)
        self._join_btn.grid(row=2, column=0, padx=(0, 8), pady=8, sticky="w")
        self._hangup_btn = ctk.CTkButton(top, text="", command=self._hangup, width=120)
        self._hangup_btn.grid(row=2, column=1, padx=4, pady=8, sticky="w")

        self._hint = ctk.CTkLabel(
            self,
            text="",
            justify="left",
            wraplength=900,
            anchor="w",
        )
        self._hint.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 4))

        self.embed_host = ctk.CTkFrame(self)
        self.embed_host.grid(row=4, column=0, sticky="nsew", padx=12, pady=8)
        self.embed_host.grid_columnconfigure(0, weight=1)
        self.embed_host.grid_rowconfigure(0, weight=1)

        self._tk_host = tk.Frame(self.embed_host, bg="#101010")
        self._tk_host.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
        self._tk_host.grid_columnconfigure(0, weight=1)
        self._tk_host.grid_rowconfigure(0, weight=1)

        self._html_frame = None
        self._placeholder = ctk.CTkLabel(
            self.embed_host,
            text="",
            justify="center",
        )
        self._placeholder.grid(row=0, column=0, sticky="nsew", padx=20, pady=40)

        self.apply_i18n()

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._title.configure(text=tr("nav_calls"))
        self._join_btn.configure(text=tr("call_join"))
        self._hangup_btn.configure(text=tr("call_hangup"))
        self._hint.configure(text=tr("call_hint"))
        if not self.active_url:
            self._placeholder.configure(text=tr("call_waiting"))

    def open_call(self, room_url: str, peer_name: str = "") -> None:
        self.active_url = (room_url or "").strip()
        self.active_peer = peer_name or ""
        if self.active_peer:
            self._peer_lbl.configure(text=f"{self.app.tr('call_with')}: {self.active_peer}")
        else:
            self._peer_lbl.configure(text=self.app.tr("call_active"))
        self._url_lbl.configure(text=self.active_url or "—")
        if self.active_url:
            self.after(200, self._join_call)

    def _join_call(self) -> None:
        if not self.active_url:
            messagebox.showinfo(self.app.tr("nav_calls"), self.app.tr("call_waiting"))
            return
        if self._try_embed_tkinterweb():
            return
        self._open_pywebview_window()

    def _try_embed_tkinterweb(self) -> bool:
        try:
            from tkinterweb import HtmlFrame
        except ImportError:
            return False
        try:
            self._placeholder.grid_forget()
            if self._html_frame is not None:
                self._html_frame.destroy()
            self._html_frame = HtmlFrame(self._tk_host, messages_enabled=False)
            self._html_frame.grid(row=0, column=0, sticky="nsew")
            self._html_frame.load_website(self.active_url)
            self.app.log("call", "embedded")
            return True
        except Exception as exc:
            self.app.log("call_embed_fail", str(exc))
            return False

    def _open_pywebview_window(self) -> None:
        global _WEBVIEW_THREAD, _WEBVIEW_STARTED
        url = self.active_url

        def run() -> None:
            global _WEBVIEW_STARTED
            try:
                import webview

                webview.create_window(
                    self.app.tr("nav_calls"),
                    url,
                    width=960,
                    height=700,
                    resizable=True,
                )
                if not _WEBVIEW_STARTED:
                    _WEBVIEW_STARTED = True
                    webview.start(debug=False)
                else:
                    # Second window: recreate in same process is limited — user uses embedded path
                    pass
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror(self.app.tr("error"), str(exc)))

        if _WEBVIEW_THREAD is None or not _WEBVIEW_THREAD.is_alive():
            _WEBVIEW_THREAD = threading.Thread(target=run, daemon=True)
            _WEBVIEW_THREAD.start()
        else:
            messagebox.showinfo(
                self.app.tr("nav_calls"),
                self.app.tr("call_window_open") + "\n" + url,
            )

    def _hangup(self) -> None:
        self.active_url = ""
        self.active_peer = ""
        self._peer_lbl.configure(text="")
        self._url_lbl.configure(text="")
        if self._html_frame is not None:
            try:
                self._html_frame.destroy()
            except Exception:
                pass
            self._html_frame = None
        self._placeholder.grid(row=0, column=0, sticky="nsew")
        self.apply_i18n()

    def on_hide(self) -> None:
        pass
