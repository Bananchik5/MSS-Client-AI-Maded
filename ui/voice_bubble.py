"""Inline voice message player widget."""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable

import customtkinter as ctk

from core.audio_player import playback_duration, play_audio, stop_playback
from core.media_voice import format_duration, media_duration_seconds


class VoiceBubble(ctk.CTkFrame):
    def __init__(
        self,
        master,
        app,
        media: dict[str, Any],
        resolve_path: Callable[[], str],
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color=("gray90", "gray20"), corner_radius=10, **kwargs)
        self.app = app
        self.media = media
        self._resolve = resolve_path
        self._path = ""
        self._total_sec = media_duration_seconds(media)
        self._tick_job: str | None = None
        self._play_started = 0.0
        self.grid_columnconfigure(1, weight=1)

        self._icon = ctk.CTkLabel(self, text="🎤", width=28)
        self._icon.grid(row=0, column=0, padx=(10, 4), pady=8)
        self._status = ctk.CTkLabel(self, text=self._idle_label(), anchor="w")
        self._status.grid(row=0, column=1, sticky="w", padx=4, pady=8)

        self._play_btn = ctk.CTkButton(self, text=app.tr("chat_play_voice"), width=88, command=self._on_play)
        self._play_btn.grid(row=0, column=2, padx=4, pady=6)
        self._stop_btn = ctk.CTkButton(
            self,
            text=app.tr("chat_stop_voice"),
            width=72,
            command=self._on_stop,
            fg_color="gray40",
        )
        self._stop_btn.grid(row=0, column=3, padx=(2, 10), pady=6)

    def _idle_label(self) -> str:
        if self._total_sec > 0:
            return self.app.tr("chat_voice_duration").format(
                current=format_duration(0),
                total=format_duration(self._total_sec),
            )
        return self.app.tr("chat_voice_msg")

    def _ensure_path(self) -> str:
        if self._path and os.path.isfile(self._path):
            return self._path
        self._path = self._resolve() or ""
        if self._path and self._total_sec <= 0:
            self._total_sec = media_duration_seconds(self.media, self._path)
            self._status.configure(text=self._idle_label())
        return self._path

    def _on_play(self) -> None:
        path = self._ensure_path()
        if not path:
            self._status.configure(text=self.app.tr("chat_voice_loading"))
            threading.Thread(target=self._download_and_play, daemon=True).start()
            return
        self._play_path(path)

    def _download_and_play(self) -> None:
        path = self._ensure_path()

        def finish() -> None:
            if path:
                self._play_path(path)
            else:
                self._status.configure(text=self.app.tr("chat_voice_fail"))

        self.after(0, finish)

    def _play_path(self, path: str) -> None:
        if not path:
            self._status.configure(text=self.app.tr("chat_voice_fail"))
            return
        if self._total_sec <= 0:
            self._total_sec = playback_duration(path) or media_duration_seconds(self.media, path)
        self._play_btn.configure(state="disabled")
        self._start_tick()

        def on_done(ok: bool, err: str = "") -> None:
            self.after(0, lambda: self._finish_play(ok, err))

        play_audio(path, on_done=on_done)

    def _finish_play(self, ok: bool, err: str = "") -> None:
        self._cancel_tick()
        self._play_btn.configure(state="normal")
        if ok:
            self._status.configure(text=self._idle_label())
        else:
            self._status.configure(text=err or self.app.tr("chat_voice_fail"))

    def _on_stop(self) -> None:
        stop_playback()
        self._cancel_tick()
        self._play_btn.configure(state="normal")
        self._status.configure(text=self._idle_label())

    def _start_tick(self) -> None:
        self._cancel_tick()
        self._play_started = time.time()
        self._tick()

    def _tick(self) -> None:
        elapsed = time.time() - self._play_started
        total = self._total_sec if self._total_sec > 0 else max(elapsed, 0.1)
        current = min(elapsed, total)
        self._status.configure(
            text=self.app.tr("chat_voice_playing_progress").format(
                current=format_duration(current),
                total=format_duration(total),
            )
        )
        if elapsed < total + 0.15:
            self._tick_job = self.after(200, self._tick)
        else:
            self._tick_job = None

    def _cancel_tick(self) -> None:
        if self._tick_job:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
