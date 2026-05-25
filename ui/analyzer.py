"""Mods Analyzer UI."""
from __future__ import annotations

from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core.analyzer import analyze_mods_folder


class AnalyzerFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        row = ctk.CTkFrame(self)
        row.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        row.grid_columnconfigure(1, weight=1)

        self.folder = ctk.CTkEntry(row, placeholder_text="mods/")
        self.folder.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4)
        self._btn_browse = ctk.CTkButton(row, text="", command=self._browse, width=80)
        self._btn_browse.grid(row=0, column=2, padx=4)
        self.mc_ver = ctk.CTkEntry(row, width=80, placeholder_text="1.20.1")
        self.mc_ver.insert(0, "1.20.1")
        self.mc_ver.grid(row=0, column=3, padx=4)
        self._btn_analyze = ctk.CTkButton(row, text="", command=self._analyze, fg_color="green")
        self._btn_analyze.grid(row=0, column=4, padx=4)

        self.summary = ctk.CTkLabel(self, text="", anchor="w")
        self.summary.grid(row=1, column=0, padx=10, sticky="w")

        self.output = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.output.grid(row=2, column=0, padx=10, pady=10, sticky="nsew")
        self.apply_i18n()

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._btn_browse.configure(text=tr("browse"))
        self._btn_analyze.configure(text=tr("analyze"))
        self.folder.configure(placeholder_text=tr("mods_path"))
        self.summary.configure(text=tr("mods_path"))

    def _browse(self) -> None:
        d = filedialog.askdirectory()
        if d:
            self.folder.delete(0, "end")
            self.folder.insert(0, d)

    def _analyze(self) -> None:
        path = self.folder.get().strip()
        if not path:
            return
        report = analyze_mods_folder(path, self.mc_ver.get().strip())
        impact_icon = {"light": "🟢", "medium": "🟡", "heavy": "🔴"}

        self.summary.configure(
            text=f"Loader: {report.loader} | Модов: {len(report.mods)} | Конфликтов: {len(report.conflicts)}"
        )
        self.output.delete("1.0", "end")
        self.output.insert("end", f"=== Loader: {report.loader} ===\n\n")
        for m in report.mods:
            icon = impact_icon.get(m.impact, "🟡")
            status = "BROKEN" if m.broken else "OK"
            self.output.insert(
                "end",
                f"{icon} {m.filename}\t{m.name}\t{m.loader}\t{m.impact}\t{status}\n",
            )
        if report.duplicates:
            self.output.insert("end", "\n--- Дубликаты ---\n")
            for d in report.duplicates:
                self.output.insert("end", f"  {d}\n")
        if report.conflicts:
            self.output.insert("end", "\n--- Конфликты ---\n")
            for c in report.conflicts:
                self.output.insert("end", f"  ⚠ {c}\n")
        if report.broken:
            self.output.insert("end", "\n--- Битые JAR ---\n")
            for b in report.broken:
                self.output.insert("end", f"  🔴 {b}\n")
        self.app.cache.log_activity("analyze", path)
