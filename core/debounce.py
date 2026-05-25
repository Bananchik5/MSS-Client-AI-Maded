"""UI debounce helpers."""
from __future__ import annotations

from typing import Callable


class Debouncer:
    """Coalesce rapid calls (e.g. history save) into one delayed run."""

    def __init__(self, widget, delay_ms: int = 400) -> None:
        self._widget = widget
        self._delay_ms = max(50, int(delay_ms))
        self._job: str | None = None

    def schedule(self, callback: Callable[[], None]) -> None:
        if self._job:
            try:
                self._widget.after_cancel(self._job)
            except Exception:
                pass

        def run() -> None:
            self._job = None
            callback()

        self._job = self._widget.after(self._delay_ms, run)

    def cancel(self) -> None:
        if self._job:
            try:
                self._widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
