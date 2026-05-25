"""Open Jitsi call in a dedicated in-app window (separate process)."""
from __future__ import annotations

import subprocess
import sys
import textwrap


def open_call_window(url: str, title: str = "MSS Call") -> bool:
    url = (url or "").strip()
    if not url:
        return False
    code = textwrap.dedent(
        f"""
        import webview
        webview.create_window({title!r}, {url!r}, width=1100, height=720, resizable=True)
        try:
            webview.start(gui='edgechromium', debug=False)
        except Exception:
            webview.start(debug=False)
        """
    ).strip()
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        subprocess.Popen(
            [sys.executable, "-c", code],
            creationflags=flags,
            close_fds=True,
        )
        return True
    except OSError:
        return False
