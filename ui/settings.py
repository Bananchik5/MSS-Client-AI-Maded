"""Settings — все настройки в одном месте."""
from __future__ import annotations

import json
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.config import load_config, save_config
from core.data_reset import reset_all_user_data
from core.settings_io import export_settings, import_settings
from core.version import APP_VERSION
from ui.plugins_panel import build_plugins_section
from ui.settings_chat import build_chat_settings, save_chat_settings
from ui.themes import all_theme_ids, apply_theme, reset_to_builtin_only, theme_display_name


class SettingsFrame(ctk.CTkScrollableFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self._labels: dict[str, ctk.CTkLabel] = {}
        self._checks: dict[str, ctk.CTkCheckBox] = {}

        self._title = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=22, weight="bold"))
        self._title.pack(anchor="w", padx=8, pady=(8, 12))

        self._section(self._lbl("section_general"))
        g = ctk.CTkFrame(self, fg_color="transparent")
        g.pack(fill="x", padx=8, pady=4)

        self.theme = self._row_opt(
            g,
            "theme",
            0,
            ctk.CTkOptionMenu(g, values=self._theme_labels(), command=self._on_theme_pick),
        )
        self.theme.set(self._theme_label_for_id(app.config.get("theme", "dark")))

        self.lang = self._row_opt(g, "language", 1, ctk.CTkOptionMenu(g, values=["ru", "en"], command=self._on_lang))
        self.lang.set(app.config.get("language", "ru"))

        self.autosave = self._row_check(g, "autosave", 2, app.config.get("autosave", True))
        self.crash_rec = self._row_check(g, "crash_recovery", 3, app.config.get("crash_recovery", True))
        self.notify = self._row_check(g, "notifications", 4, app.config.get("notifications", True))

        self._section(self._lbl("section_scanner"))
        s = ctk.CTkFrame(self, fg_color="transparent")
        s.pack(fill="x", padx=8, pady=4)

        self.threads = self._row_entry(s, "scanner_threads", 0, str(app.config["threads"]))
        self.timeout = self._row_entry(s, "timeout", 1, str(app.config["timeout_ms"]))
        self.retries = self._row_entry(s, "retry", 2, str(app.config["retries"]))
        sc = app.config.get("scanner", {})
        self.live_refresh = self._row_entry(s, "live_refresh", 3, str(sc.get("live_refresh_ms", 4000)))
        self.live_workers = self._row_entry(s, "live_workers", 4, str(sc.get("live_workers", 100)))
        self.default_ports = self._row_entry(s, "ports", 5, sc.get("default_ports", "25565"))

        self._section(self._lbl("section_downloader"))
        d = ctk.CTkFrame(self, fg_color="transparent")
        d.pack(fill="x", padx=8, pady=4)

        dl = app.config.get("downloader", {})
        self.dl_version = self._row_entry(d, "mc_version", 0, dl.get("minecraft_version", "1.20.1"))
        from core.config import all_loaders
        self.dl_loader = self._row_opt(
            d, "loader", 1, ctk.CTkOptionMenu(d, values=all_loaders(app.config))
        )
        self.dl_loader.set(dl.get("loader", "fabric"))
        self.dl_threads = self._row_entry(d, "download_threads", 2, str(app.config.get("download_threads", 5)))
        self.dl_fuzzy = self._row_entry(d, "fuzzy_threshold", 3, str(dl.get("fuzzy_threshold", 0.35)))
        self.dl_retries = self._row_entry(d, "retry_downloads", 4, str(dl.get("retry_downloads", 3)))
        self.dl_dup = self._row_opt(
            d,
            "duplicate_action",
            5,
            ctk.CTkOptionMenu(d, values=["skip", "replace", "rename"]),
        )
        self.dl_dup.set(dl.get("duplicate_action", "skip"))
        self.dl_out = self._row_entry(
            d,
            "mods_output_dir",
            6,
            dl.get("mods_output_dir") or str(Path.home() / "minecraft-toolkit" / "mods"),
        )
        ctk.CTkButton(d, text="…", width=30, command=self._pick_mods_dir).grid(row=6, column=2, padx=4)

        self.dl_deps = self._row_check(d, "install_deps", 7, dl.get("install_deps", True))

        self._section(self._lbl("section_sources"))
        src = dl.get("sources", {})
        srcf = ctk.CTkFrame(self, fg_color="transparent")
        srcf.pack(fill="x", padx=8, pady=4)
        self.src_modrinth = self._row_check(srcf, "source_modrinth", 0, src.get("modrinth", True))
        self.src_slug = self._row_check(srcf, "source_slug", 1, src.get("slug_direct", True))
        self.src_fuzzy = self._row_check(srcf, "source_fuzzy", 2, src.get("fuzzy_search", True))
        self.src_curse = self._row_check(srcf, "source_curseforge", 3, src.get("curseforge", False))
        self._curse_hint = ctk.CTkLabel(srcf, text="", font=ctk.CTkFont(size=11), text_color="gray")
        self._curse_hint.grid(row=4, column=0, columnspan=3, sticky="w", padx=8)

        self._section(self._lbl("section_custom_loader"))
        clf = ctk.CTkFrame(self, fg_color="transparent")
        clf.pack(fill="x", padx=8, pady=4)
        self._labels["custom_loader_hint"] = ctk.CTkLabel(clf, text="", anchor="w")
        self._labels["custom_loader_hint"].pack(anchor="w", padx=8)
        row_l = ctk.CTkFrame(clf, fg_color="transparent")
        row_l.pack(fill="x", padx=8)
        self.new_loader = ctk.CTkEntry(row_l, width=160, placeholder_text="liteloader")
        self.new_loader.pack(side="left", padx=4)
        self._add_loader_btn = ctk.CTkButton(row_l, text="+", width=40, command=self._add_loader)
        self._add_loader_btn.pack(side="left", padx=4)
        self.loaders_list = ctk.CTkLabel(clf, text="", anchor="w", justify="left")
        self.loaders_list.pack(anchor="w", padx=8, pady=4)
        self._refresh_loaders_label()

        self._section(self._lbl("section_custom_sources"))
        self._labels["custom_source_hint"] = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=600)
        self._labels["custom_source_hint"].pack(anchor="w", padx=12, pady=4)
        self.custom_sources_box = ctk.CTkTextbox(self, height=100, font=ctk.CTkFont(family="Consolas", size=11))
        self.custom_sources_box.pack(fill="x", padx=12, pady=4)
        cs = dl.get("custom_sources", [])
        self.custom_sources_box.insert("1.0", json.dumps(cs, indent=2, ensure_ascii=False) if cs else '[\n  {\n    "name": "MyAPI",\n    "enabled": true,\n    "search_url": "https://api.modrinth.com/v2/search?query={query}",\n    "hits_path": "hits"\n  }\n]')

        self._section(self._lbl("section_chat"))
        self._chat_labels: dict[str, ctk.CTkLabel] = {}
        self._chat_checks: dict[str, ctk.CTkCheckBox] = {}
        self._chat_entries: dict[str, ctk.CTkEntry] = {}
        chat_box = ctk.CTkFrame(self, fg_color="transparent")
        chat_box.pack(fill="x", padx=4, pady=4)
        cl, cc, ce = build_chat_settings(chat_box, self.app)
        self._chat_labels.update(cl)
        self._chat_checks = cc
        self._chat_entries = ce

        self._section(self._lbl("section_plugins"))
        self._plugin_widgets = build_plugins_section(self, self.app)

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=8, pady=16)
        self._save_btn = ctk.CTkButton(btn_row, text="", command=self._save, fg_color="green")
        self._save_btn.pack(side="left", padx=4)
        self._export_btn = ctk.CTkButton(btn_row, text="", command=self._export_cfg)
        self._export_btn.pack(side="left", padx=4)
        self._import_btn = ctk.CTkButton(btn_row, text="", command=self._import_cfg)
        self._import_btn.pack(side="left", padx=4)

        danger_row = ctk.CTkFrame(self, fg_color="transparent")
        danger_row.pack(fill="x", padx=8, pady=(0, 16))
        self._section(self._lbl("section_data"))
        self._reset_btn = ctk.CTkButton(
            danger_row,
            text="",
            command=self._reset_all_data,
            fg_color="#8B0000",
            hover_color="#A52A2A",
        )
        self._reset_btn.pack(anchor="w", padx=8, pady=4)

        self._version_lbl = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="gray",
            anchor="w",
        )
        self._version_lbl.pack(anchor="w", padx=16, pady=(8, 16))

        self.apply_i18n()

    def _theme_labels(self) -> list[str]:
        return [theme_display_name(tid) for tid in all_theme_ids()]

    def _theme_id_from_label(self, label: str) -> str:
        for tid in all_theme_ids():
            if theme_display_name(tid) == label:
                return tid
        return "dark"

    def _theme_label_for_id(self, theme_id: str) -> str:
        return theme_display_name(theme_id) if theme_id in all_theme_ids() else theme_display_name("dark")

    def refresh_theme_choices(self) -> None:
        if not hasattr(self, "theme"):
            return
        current = self.app.config.get("theme", "dark")
        self.theme.configure(values=self._theme_labels())
        self.theme.set(self._theme_label_for_id(current))

    def _on_theme_pick(self, label: str) -> None:
        self._on_theme(self._theme_id_from_label(label))

    def _lbl(self, key: str) -> ctk.CTkLabel:
        w = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=14, weight="bold"), anchor="w")
        self._labels[key] = w
        return w

    def _section(self, lbl: ctk.CTkLabel) -> None:
        lbl.pack(anchor="w", padx=8, pady=(12, 4))

    def _row_opt(self, parent, key: str, row: int, widget):
        lb = ctk.CTkLabel(parent, text="")
        lb.grid(row=row, column=0, sticky="w", padx=8, pady=4)
        self._labels[key] = lb
        widget.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        return widget

    def _row_entry(self, parent, key: str, row: int, value: str) -> ctk.CTkEntry:
        lb = ctk.CTkLabel(parent, text="")
        lb.grid(row=row, column=0, sticky="w", padx=8, pady=4)
        self._labels[key] = lb
        e = ctk.CTkEntry(parent, width=200)
        e.insert(0, value)
        e.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        return e

    def _row_check(self, parent, key: str, row: int, default: bool) -> ctk.CTkCheckBox:
        cb = ctk.CTkCheckBox(parent, text="")
        if default:
            cb.select()
        cb.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        self._checks[key] = cb
        return cb

    def _pick_mods_dir(self) -> None:
        d = filedialog.askdirectory()
        if d:
            self.dl_out.delete(0, "end")
            self.dl_out.insert(0, d)

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._title.configure(text=tr("settings"))
        keys = [
            "section_general", "section_scanner", "section_downloader", "section_sources",
            "theme", "language", "scanner_threads", "timeout", "retry", "live_refresh",
            "live_workers", "ports", "mc_version", "loader", "download_threads",
            "fuzzy_threshold", "retry_downloads", "duplicate_action", "mods_output_dir",
            "source_modrinth", "source_slug", "source_fuzzy", "source_curseforge",
        ]
        for k in keys:
            if k in self._labels:
                self._labels[k].configure(text=tr(k))
        for k, cb in self._checks.items():
            cb.configure(text=tr(k))
        self._save_btn.configure(text=tr("save"))
        self._export_btn.configure(text=tr("export_settings"))
        self._import_btn.configure(text=tr("import_settings"))
        self._reset_btn.configure(text=tr("reset_all_data"))
        if "section_data" in self._labels:
            self._labels["section_data"].configure(text=tr("section_data"))
        self._curse_hint.configure(text=tr("curseforge_hint"))
        if "custom_loader_hint" in self._labels:
            self._labels["custom_loader_hint"].configure(text=tr("custom_loader_hint"))
        if "custom_source_hint" in self._labels:
            self._labels["custom_source_hint"].configure(text=tr("custom_source_hint"))
        self._add_loader_btn.configure(text=tr("add"))
        for k, lb in getattr(self, "_chat_labels", {}).items():
            lb.configure(text=tr(k))
        for k, cb in getattr(self, "_chat_checks", {}).items():
            cb.configure(text=tr(k))
        if "section_plugins" in self._labels:
            self._labels["section_plugins"].configure(text=tr("section_plugins"))
        self._version_lbl.configure(text=tr("app_version_label").format(version=APP_VERSION))
        pw = getattr(self, "_plugin_widgets", {})
        if pw.get("plugin_create_btn"):
            pw["plugin_create_btn"].configure(text=tr("plugin_create"))
        if pw.get("plugin_open_btn"):
            pw["plugin_open_btn"].configure(text=tr("plugin_open_folder"))
        if pw.get("plugin_reload_btn"):
            pw["plugin_reload_btn"].configure(text=tr("plugin_reload_list"))
        if pw.get("plugins_hint"):
            pw["plugins_hint"].configure(text=tr("plugins_hint"))
        if pw.get("plugins_list"):
            from ui.plugins_panel import _refresh_plugin_list

            _refresh_plugin_list(self.app, pw["plugins_list"])

    def _refresh_loaders_label(self) -> None:
        from core.config import all_loaders
        self.loaders_list.configure(text=", ".join(all_loaders(self.app.config)))

    def _add_loader(self) -> None:
        name = self.new_loader.get().strip().lower()
        if not name:
            return
        dl = self.app.config.setdefault("downloader", {})
        cl = dl.setdefault("custom_loaders", [])
        if name not in cl:
            cl.append(name)
        self.new_loader.delete(0, "end")
        self._refresh_loaders_label()
        dpage = self.app._pages.get("downloader")
        if dpage and hasattr(dpage, "refresh_loaders"):
            dpage.refresh_loaders()

    def _on_theme(self, name: str) -> None:
        self.app.set_theme(name)

    def _on_lang(self, lang: str) -> None:
        self.app.set_language(lang)

    def _save(self) -> None:
        cfg = self.app.config
        cfg["theme"] = self._theme_id_from_label(self.theme.get())
        cfg["language"] = self.lang.get()
        cfg["threads"] = int(self.threads.get() or 50)
        cfg["timeout_ms"] = int(self.timeout.get() or 1000)
        cfg["retries"] = int(self.retries.get() or 2)
        cfg["download_threads"] = int(self.dl_threads.get() or 5)
        cfg["autosave"] = bool(self.autosave.get())
        cfg["crash_recovery"] = bool(self.crash_rec.get())
        cfg["notifications"] = bool(self.notify.get())

        cfg.setdefault("scanner", {})
        cfg["scanner"]["live_refresh_ms"] = int(self.live_refresh.get() or 4000)
        cfg["scanner"]["live_workers"] = int(self.live_workers.get() or 100)
        cfg["scanner"]["default_ports"] = self.default_ports.get().strip() or "25565"

        cfg.setdefault("downloader", {})
        dl = cfg["downloader"]
        dl["minecraft_version"] = self.dl_version.get().strip() or "1.20.1"
        dl["loader"] = self.dl_loader.get()
        dl["fuzzy_threshold"] = float(self.dl_fuzzy.get() or 0.35)
        dl["retry_downloads"] = int(self.dl_retries.get() or 3)
        dl["duplicate_action"] = self.dl_dup.get()
        dl["mods_output_dir"] = self.dl_out.get().strip()
        dl["install_deps"] = bool(self.dl_deps.get())
        dl["sources"] = {
            "modrinth": bool(self.src_modrinth.get()),
            "slug_direct": bool(self.src_slug.get()),
            "fuzzy_search": bool(self.src_fuzzy.get()),
            "curseforge": bool(self.src_curse.get()),
        }
        try:
            raw = self.custom_sources_box.get("1.0", "end").strip()
            dl["custom_sources"] = json.loads(raw) if raw else []
        except json.JSONDecodeError:
            messagebox.showerror(self.app.tr("error"), self.app.tr("json_error"))
            return
        save_chat_settings(self.app)

        save_config(cfg)
        self.app.set_theme(cfg["theme"])
        self.app.set_language(cfg["language"])
        self.app.log("settings", "saved")
        messagebox.showinfo(self.app.tr("success"), self.app.tr("settings_saved"))

    def _export_cfg(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".zip",
            filetypes=[("ZIP", "*.zip"), ("JSON", "*.json")],
        )
        if path:
            export_settings(path)
            self.app.log("export_settings", path)
            messagebox.showinfo(self.app.tr("success"), self.app.tr("settings_exported"))

    def _import_cfg(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("ZIP/JSON", "*.zip *.json"), ("All", "*.*")])
        if path:
            import_settings(path)
            self.app.reload_from_disk()
            messagebox.showinfo(self.app.tr("success"), self.app.tr("settings_imported"))

    def _reset_all_data(self) -> None:
        if not messagebox.askyesno(self.app.tr("reset_all_data"), self.app.tr("reset_all_data_confirm")):
            return
        reset_all_user_data()
        reset_to_builtin_only()
        apply_theme("dark")
        self.app.config = load_config()
        self.app.set_theme("dark")
        self.app.set_language(self.app.config.get("language", "ru"))
        self.refresh_theme_choices()
        self.reload_from_config()
        self.app.reload_from_disk()
        messagebox.showinfo(self.app.tr("success"), self.app.tr("reset_all_data_done"))

    def reload_from_config(self) -> None:
        """Refresh form fields from app.config after reset/import."""
        cfg = self.app.config
        self.theme.configure(values=self._theme_labels())
        self.theme.set(self._theme_label_for_id(cfg.get("theme", "dark")))
        self.lang.set(cfg.get("language", "ru"))
        if cfg.get("autosave"):
            self.autosave.select()
        else:
            self.autosave.deselect()
        if cfg.get("crash_recovery"):
            self.crash_rec.select()
        else:
            self.crash_rec.deselect()
        if cfg.get("notifications"):
            self.notify.select()
        else:
            self.notify.deselect()
        self.threads.delete(0, "end")
        self.threads.insert(0, str(cfg.get("threads", 50)))
        self.timeout.delete(0, "end")
        self.timeout.insert(0, str(cfg.get("timeout_ms", 1000)))
        self.retries.delete(0, "end")
        self.retries.insert(0, str(cfg.get("retries", 2)))
        sc = cfg.get("scanner", {})
        self.live_refresh.delete(0, "end")
        self.live_refresh.insert(0, str(sc.get("live_refresh_ms", 4000)))
        self.live_workers.delete(0, "end")
        self.live_workers.insert(0, str(sc.get("live_workers", 100)))
        self.default_ports.delete(0, "end")
        self.default_ports.insert(0, sc.get("default_ports", "25565"))
        dl = cfg.get("downloader", {})
        self.dl_version.delete(0, "end")
        self.dl_version.insert(0, dl.get("minecraft_version", "1.20.1"))
        from core.config import all_loaders

        self.dl_loader.configure(values=all_loaders(cfg))
        self.dl_loader.set(dl.get("loader", "fabric"))
        if hasattr(self, "_chat_entries") and "chat_topic" in self._chat_entries:
            self._chat_entries["chat_topic"].delete(0, "end")
            self._chat_entries["chat_topic"].insert(
                0, cfg.get("chat", {}).get("topic", "minecraft-servers-scaner")
            )
        self._refresh_loaders_label()
