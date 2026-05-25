"""Load application icon for window title bar and sidebar (same asset)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def icon_ico_path() -> Path | None:
    candidates = [ROOT / "data" / "icon.ico"]
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", ROOT))
        candidates.insert(0, meipass / "data" / "icon.ico")
    for p in candidates:
        if p.is_file():
            return p
    return None


def icon_png_path() -> Path | None:
    candidates = [ROOT / "data" / "icon.png"]
    if getattr(sys, "frozen", False):
        meipass = Path(getattr(sys, "_MEIPASS", ROOT))
        candidates.insert(0, meipass / "data" / "icon.png")
    for p in candidates:
        if p.is_file():
            return p
    return None


def icon_source_path() -> Path | None:
    """Prefer .ico — same file as Windows title bar."""
    return icon_ico_path() or icon_png_path()


def _load_pil_icon():
    from PIL import Image

    path = icon_source_path()
    if not path:
        return None
    img = Image.open(path)
    if getattr(img, "n_frames", 1) > 1:
        img.seek(0)
    return img.convert("RGBA")


def ctk_sidebar_image(size: int = 36):
    try:
        import customtkinter as ctk
        from PIL import Image

        img = _load_pil_icon()
        if img is None:
            return None
        img = img.resize((size, size), Image.Resampling.LANCZOS)
        return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
    except Exception:
        return None


def apply_window_icon(window) -> None:
    ico = icon_ico_path()
    png = icon_png_path()

    if sys.platform == "win32" and ico:
        try:
            window.iconbitmap(default=str(ico))
        except Exception:
            pass

    try:
        from PIL import Image, ImageTk

        img = _load_pil_icon()
        if img is None:
            return
        photo = ImageTk.PhotoImage(img)
        window.iconphoto(True, photo)
        window._mss_icon_photo = photo
    except Exception:
        if png and sys.platform != "win32":
            try:
                from PIL import Image, ImageTk

                img = Image.open(png)
                photo = ImageTk.PhotoImage(img)
                window.iconphoto(True, photo)
                window._mss_icon_photo = photo
            except Exception:
                pass
