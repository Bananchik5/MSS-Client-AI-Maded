"""Settings — все настройки в одном месте."""
from __future__ import annotations

import json
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.config import save_config
from core.settings_io import export_settings, import_settings
from ui.themes import THEMES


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
            g, "theme", 0, ctk.CTkOptionMenu(g, values=list(THEMES.keys()), command=self._on_theme)
        )
        self.theme.set(app.config.get("theme", "dark"))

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
        ch = self.app.config.get("chat", {})
        cf = ctk.CTkFrame(self, fg_color="transparent")
        cf.pack(fill="x", padx=8, pady=4)
        self.chat_topic = self._row_entry(cf, "chat_topic", 0, ch.get("topic", "minecraft-servers-scaner"))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=8, pady=16)
        self._save_btn = ctk.CTkButton(btn_row, text="", command=self._save, fg_color="green")
        self._save_btn.pack(side="left", padx=4)
        self._export_btn = ctk.CTkButton(btn_row, text="", command=self._export_cfg)
        self._export_btn.pack(side="left", padx=4)
        self._import_btn = ctk.CTkButton(btn_row, text="", command=self._import_cfg)
        self._import_btn.pack(side="left", padx=4)

        self.apply_i18n()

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
        self._curse_hint.configure(text=tr("curseforge_hint"))
        if "custom_loader_hint" in self._labels:
            self._labels["custom_loader_hint"].configure(text=tr("custom_loader_hint"))
        if "custom_source_hint" in self._labels:
            self._labels["custom_source_hint"].configure(text=tr("custom_source_hint"))
        self._add_loader_btn.configure(text=tr("add"))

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
        cfg["theme"] = self.theme.get()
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
        cfg.setdefault("chat", {})["topic"] = self.chat_topic.get().strip()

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
            from core.config import load_config
            self.app.config = load_config()
            self.app.set_language(self.app.config.get("language", "ru"))
            self.app.set_theme(self.app.config.get("theme", "dark"))
            messagebox.showinfo(self.app.tr("success"), self.app.tr("settings_imported"))
