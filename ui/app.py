"""Main application window."""
from __future__ import annotations

import datetime
import sys
from pathlib import Path

import customtkinter as ctk

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.cache import CacheDB
from core.config import load_config, save_config
from core.i18n import t
from ui.analyzer import AnalyzerFrame
from ui.downloader import DownloaderFrame
from ui.scanner import ScannerFrame
from ui.settings import SettingsFrame
from ui.themes import apply_theme
from ui.useless import UselessFrame
from ui.utilities import UtilitiesFrame

NAV_KEYS = ["scanner", "downloader", "analyzer", "utilities", "useless", "settings"]


class MinecraftToolkitApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.config = load_config()
        self.lang = self.config.get("language", "ru")
        apply_theme(self.config.get("theme", "dark"))
        self.cache = CacheDB()
        self.mods_downloaded = 0
        self.last_speed_mb = 0.0

        self.title(self.tr("app_title"))
        self.geometry("1240x760")
        self.minsize(960, 620)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_rowconfigure(20, weight=1)

        self._logo = ctk.CTkLabel(
            self.sidebar,
            text="Minecraft\nservers\nscaner",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self._logo.grid(row=0, column=0, padx=12, pady=(20, 12))

        self._pages: dict[str, ctk.CTkFrame] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}

        nav_labels = {
            "scanner": "nav_scanner",
            "downloader": "nav_downloader",
            "analyzer": "nav_analyzer",
            "utilities": "nav_utilities",
            "useless": "nav_useless",
            "settings": "nav_settings",
        }
        for i, key in enumerate(NAV_KEYS):
            btn = ctk.CTkButton(
                self.sidebar,
                text=self.tr(nav_labels[key]),
                anchor="w",
                fg_color="transparent",
                command=lambda k=key: self.show_page(k),
            )
            btn.grid(row=i + 1, column=0, sticky="ew", padx=12, pady=3)
            self._nav_buttons[key] = btn

        act_lbl = ctk.CTkLabel(
            self.sidebar,
            text=self.tr("recent_actions"),
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        )
        act_lbl.grid(row=12, column=0, sticky="ew", padx=12, pady=(16, 4))
        self._act_lbl = act_lbl

        self.activity = ctk.CTkTextbox(self.sidebar, height=180, font=ctk.CTkFont(size=11))
        self.activity.grid(row=13, column=0, sticky="nsew", padx=10, pady=(0, 12))
        self.sidebar.grid_rowconfigure(13, weight=1)

        self.content = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        self._pages["scanner"] = ScannerFrame(self.content, self)
        self._pages["downloader"] = DownloaderFrame(self.content, self)
        self._pages["analyzer"] = AnalyzerFrame(self.content, self)
        self._pages["utilities"] = UtilitiesFrame(self.content, self)
        self._pages["useless"] = UselessFrame(self.content, self)
        self._pages["settings"] = SettingsFrame(self.content, self)

        self._current = ""
        self.show_page("scanner")
        self.refresh_activity()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if self.config.get("crash_recovery"):
            self.cache.log_activity("startup", "ok")

    def tr(self, key: str, **kwargs) -> str:
        return t(self.lang, key, **kwargs)

    def set_language(self, lang: str) -> None:
        self.lang = "en" if lang == "en" else "ru"
        self.config["language"] = self.lang
        self.title(self.tr("app_title"))
        self._act_lbl.configure(text=self.tr("recent_actions"))
        nav_labels = {
            "scanner": "nav_scanner",
            "downloader": "nav_downloader",
            "analyzer": "nav_analyzer",
            "utilities": "nav_utilities",
            "useless": "nav_useless",
            "settings": "nav_settings",
        }
        for key, btn in self._nav_buttons.items():
            btn.configure(text=self.tr(nav_labels[key]))
        for page in self._pages.values():
            if hasattr(page, "apply_i18n"):
                page.apply_i18n()

    def set_theme(self, name: str) -> None:
        apply_theme(name)
        scanner = self._pages.get("scanner")
        if scanner and hasattr(scanner, "apply_theme"):
            scanner.apply_theme()

    def refresh_activity(self) -> None:
        acts = self.cache.recent_activity(12)
        self.activity.delete("1.0", "end")
        for a in acts:
            ts = datetime.datetime.fromtimestamp(a["ts"]).strftime("%H:%M")
            self.activity.insert("end", f"{ts} {a['action']}: {a['detail']}\n")
        self.after(5000, self.refresh_activity)

    def log(self, action: str, detail: str = "") -> None:
        self.cache.log_activity(action, detail)

    def show_page(self, name: str, tab: str | None = None, **kwargs) -> None:
        if name not in self._pages:
            return
        for frame in self._pages.values():
            frame.grid_forget()
        page = self._pages[name]
        page.grid(row=0, column=0, sticky="nsew")
        self._current = name
        for key, btn in self._nav_buttons.items():
            btn.configure(fg_color=("gray70", "gray30") if key == name else "transparent")
        if hasattr(page, "on_show"):
            page.on_show(**kwargs)
        if tab and hasattr(page, "show_tab"):
            page.show_tab(tab)

    def queue_server_mods(self, mods_list: list[str], mc_version: str, loader: str = "forge") -> None:
        dl = self._pages["downloader"]
        if hasattr(dl, "queue_from_server"):
            dl.queue_from_server(mods_list, mc_version, loader)
            self.show_page("downloader")

    def _on_close(self) -> None:
        scanner = self._pages.get("scanner")
        if scanner and hasattr(scanner, "live_engine"):
            scanner.live_engine.stop()
        if scanner and getattr(scanner, "engine", None):
            scanner.engine.stop()
        useless = self._pages.get("useless")
        if useless and hasattr(useless, "on_hide"):
            useless.on_hide()
        if self.config.get("autosave"):
            save_config(self.config)
        self.cache.close()
        self.destroy()


def run() -> None:
    app = MinecraftToolkitApp()
    app.mainloop()
