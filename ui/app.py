"""Main application window."""
from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import Callable

import customtkinter as ctk

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.cache import CacheDB
from core.config import DATA_DIR, load_config, save_config
from core.plugins import current_platform
from core.plugins import register_all
from core.i18n import t
from ui.analyzer import AnalyzerFrame
from ui.downloader import DownloaderFrame
from ui.scanner import ScannerFrame
from ui.settings import SettingsFrame
from core.version import APP_VERSION
from ui.app_icon import apply_window_icon, ctk_sidebar_image
from ui.themes import apply_theme, register_custom_theme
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

        self.title(f"{self.tr('app_title')} v{APP_VERSION}")
        self.geometry("1240x760")
        self.minsize(960, 620)
        self._install_clipboard_shortcuts()

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_rowconfigure(20, weight=1)

        logo_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo_row.grid(row=0, column=0, sticky="ew", padx=12, pady=(20, 12))
        logo_row.grid_columnconfigure(1, weight=1)
        self._logo_image = ctk_sidebar_image(40)
        if self._logo_image:
            ctk.CTkLabel(logo_row, text="", image=self._logo_image, width=44, height=44).grid(
                row=0, column=0, rowspan=2, padx=(0, 8)
            )
        self._logo = ctk.CTkLabel(
            logo_row,
            text="MSS\nClient",
            font=ctk.CTkFont(size=15, weight="bold"),
            justify="left",
        )
        self._logo.grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(
            logo_row,
            text=f"v{APP_VERSION}",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        ).grid(row=1, column=1, sticky="w")

        self._pages: dict[str, ctk.CTkFrame] = {}
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._plugin_nav: dict[str, ctk.CTkButton] = {}
        self._plugins_loaded: list = []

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

        self._current = ""
        self._plugin_actions: list[tuple[str, str, Callable]] = []
        self._plugin_configs: dict[str, dict] = {}

        self._pages["scanner"] = ScannerFrame(self.content, self)
        self._pages["downloader"] = DownloaderFrame(self.content, self)
        self._pages["analyzer"] = AnalyzerFrame(self.content, self)
        self._pages["utilities"] = UtilitiesFrame(self.content, self)
        self._pages["useless"] = UselessFrame(self.content, self)
        self._pages["settings"] = SettingsFrame(self.content, self)

        self.show_page("scanner")
        self.refresh_activity()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if self.config.get("crash_recovery"):
            self.cache.log_activity("startup", "ok")

        self._plugins_loaded = register_all(self, DATA_DIR)
        self.after(100, lambda: apply_window_icon(self))

    def register_plugin_theme(
        self,
        theme_id: str,
        label: str,
        spec: dict,
        *,
        plugin_id: str = "",
        source_dir: Path | None = None,
    ) -> bool:
        return register_custom_theme(
            theme_id,
            label,
            spec,
            plugin_id=plugin_id,
            source_dir=source_dir,
        )

    def refresh_theme_menu(self) -> None:
        settings = self._pages.get("settings")
        if settings and hasattr(settings, "refresh_theme_choices"):
            settings.refresh_theme_choices()

    def register_plugin_page(
        self,
        key: str,
        label: str,
        factory,
        nav_key: str | None = None,
    ) -> None:
        if key in self._pages:
            return
        frame = factory(self.content, self)
        self._pages[key] = frame
        text = self.tr(nav_key) if nav_key else label
        row = 14 + len(self._plugin_nav)
        btn = ctk.CTkButton(
            self.sidebar,
            text=text,
            anchor="w",
            fg_color="transparent",
            command=lambda k=key: self.show_page(k),
        )
        btn.grid(row=row, column=0, sticky="ew", padx=12, pady=2)
        self._plugin_nav[key] = btn

    @property
    def platform(self) -> str:
        return current_platform()

    def plugin_data_dir(self, plugin_id: str) -> Path:
        path = DATA_DIR / "plugin_data" / plugin_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def plugin_config(self, plugin_id: str) -> dict:
        if plugin_id not in self._plugin_configs:
            cfg_path = self.plugin_data_dir(plugin_id) / "config.json"
            if cfg_path.exists():
                try:
                    import json

                    data = json.loads(cfg_path.read_text(encoding="utf-8"))
                    self._plugin_configs[plugin_id] = data if isinstance(data, dict) else {}
                except (OSError, json.JSONDecodeError):
                    self._plugin_configs[plugin_id] = {}
            else:
                self._plugin_configs[plugin_id] = {}
        return self._plugin_configs[plugin_id]

    def set_plugin_config(self, plugin_id: str, values: dict) -> None:
        import json

        cfg = self.plugin_config(plugin_id)
        cfg.update(values)
        cfg_path = self.plugin_data_dir(plugin_id) / "config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    def register_plugin_action(self, plugin_id: str, label: str, callback: Callable) -> None:
        self._plugin_actions.append((plugin_id, label, callback))

    def _install_clipboard_shortcuts(self) -> None:
        self.bind_all("<Control-KeyPress>", self._clipboard_shortcut, add="+")

    def _clipboard_shortcut(self, event) -> str | None:
        keycode = int(getattr(event, "keycode", 0) or 0)
        keysym = str(getattr(event, "keysym", "") or "").lower()
        action = {
            67: "<<Copy>>",
            86: "<<Paste>>",
            88: "<<Cut>>",
        }.get(keycode)
        if not action:
            action = {
                "c": "<<Copy>>",
                "v": "<<Paste>>",
                "x": "<<Cut>>",
                "с": "<<Copy>>",
                "м": "<<Paste>>",
                "ч": "<<Cut>>",
            }.get(keysym)
        widget = self.focus_get()
        if not widget:
            return None
        if keycode == 65 or keysym in {"a", "ф"}:
            try:
                widget.select_range(0, "end")
                widget.icursor("end")
                return "break"
            except Exception:
                try:
                    widget.tag_add("sel", "1.0", "end")
                    return "break"
                except Exception:
                    return None
        if action:
            try:
                widget.event_generate(action)
                return "break"
            except Exception:
                return None
        return None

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
        for key, btn in self._plugin_nav.items():
            pinfo = next((p for p in self._plugins_loaded if p.id == key), None)
            if pinfo:
                btn.configure(text=pinfo.name)
        for page in self._pages.values():
            if hasattr(page, "apply_i18n"):
                page.apply_i18n()

    def set_theme(self, name: str) -> None:
        apply_theme(name)
        self.config["theme"] = name
        scanner = self._pages.get("scanner")
        if scanner and hasattr(scanner, "apply_theme"):
            scanner.apply_theme()

    def refresh_activity(self) -> None:
        try:
            if not self.winfo_exists() or not self.winfo_viewable():
                self.after(10000, self.refresh_activity)
                return
        except Exception:
            pass
        acts = self.cache.recent_activity(12)
        self.activity.delete("1.0", "end")
        for a in acts:
            ts = datetime.datetime.fromtimestamp(a["ts"]).strftime("%H:%M")
            self.activity.insert("end", f"{ts} {a['action']}: {a['detail']}\n")
        self.after(10000, self.refresh_activity)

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

    def show_call(self, room_url: str, peer_name: str = "") -> None:
        self.show_page("useless")
        page = self._pages.get("useless")
        if page and hasattr(page, "open_call"):
            page.open_call(room_url, peer_name)

    def reload_from_disk(self) -> None:
        """Reload config/cache after import or full data reset."""
        useless = self._pages.get("useless")
        if useless and getattr(useless, "chat", None):
            useless.chat.stop()
        self.cache.close()
        self.config = load_config()
        self.cache = CacheDB()
        self.set_language(self.config.get("language", "ru"))
        self.set_theme(self.config.get("theme", "dark"))
        settings = self._pages.get("settings")
        if settings and hasattr(settings, "reload_from_config"):
            settings.reload_from_config()
        if useless and hasattr(useless, "reload_from_config"):
            useless.reload_from_config()
        self.refresh_activity()
        self.log("reload", "ok")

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
