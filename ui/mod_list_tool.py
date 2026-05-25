"""Утилита составления списка модов."""
from __future__ import annotations

from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.parser import clean_mod_name, parse_mod_list


class ModListToolFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=8)

        self._title = ctk.CTkLabel(top, text="", font=ctk.CTkFont(size=16, weight="bold"))
        self._title.pack(side="left", padx=4)

        self.list_box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.list_box.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        self.list_box.insert("1.0", "# One mod per line\nJEI\nCreate\n")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=2, column=0, sticky="ew", padx=8, pady=8)

        self._btn_add = ctk.CTkButton(btns, text="", command=self._add_line, width=100)
        self._btn_add.pack(side="left", padx=2)
        self._btn_clean = ctk.CTkButton(btns, text="", command=self._clean_all, width=100)
        self._btn_clean.pack(side="left", padx=2)
        self._btn_import = ctk.CTkButton(btns, text="", command=self._import_txt, width=100)
        self._btn_import.pack(side="left", padx=2)
        self._btn_export = ctk.CTkButton(btns, text="", command=self._export_txt, width=100)
        self._btn_export.pack(side="left", padx=2)
        self._btn_dl = ctk.CTkButton(btns, text="", command=self._send_downloader, fg_color="green", width=140)
        self._btn_dl.pack(side="right", padx=2)

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=3, column=0, sticky="ew", padx=8, pady=4)
        self._quick_lbl = ctk.CTkLabel(row, text="")
        self._quick_lbl.pack(side="left", padx=4)
        self.quick_entry = ctk.CTkEntry(row, width=200)
        self.quick_entry.pack(side="left", padx=4)
        self.quick_entry.bind("<Return>", lambda e: self._add_from_entry())

        self.apply_i18n()

    def apply_i18n(self) -> None:
        tr = self.app.tr
        self._title.configure(text=tr("mod_list_tool"))
        self._btn_add.configure(text=tr("mod_list_add"))
        self._btn_clean.configure(text=tr("mod_list_clean"))
        self._btn_import.configure(text=tr("import_txt"))
        self._btn_export.configure(text=tr("export"))
        self._btn_dl.configure(text=tr("mod_list_to_downloader"))
        self._quick_lbl.configure(text=tr("mod_list_quick"))

    def _add_line(self) -> None:
        self.list_box.insert("end", "new-mod\n")

    def _add_from_entry(self) -> None:
        name = self.quick_entry.get().strip()
        if name:
            self.list_box.insert("end", name + "\n")
            self.quick_entry.delete(0, "end")

    def _clean_all(self) -> None:
        raw = self.list_box.get("1.0", "end")
        lines = []
        for line in raw.splitlines():
            if line.strip().startswith("#"):
                lines.append(line)
                continue
            c = clean_mod_name(line) or line.strip()
            if c:
                lines.append(c)
        self.list_box.delete("1.0", "end")
        self.list_box.insert("1.0", "\n".join(lines) + "\n")

    def _import_txt(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Text", "*.txt")])
        if path:
            with open(path, encoding="utf-8") as f:
                self.list_box.delete("1.0", "end")
                self.list_box.insert("1.0", f.read())

    def _export_txt(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".txt")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.list_box.get("1.0", "end"))
            messagebox.showinfo(self.app.tr("success"), path)

    def _send_downloader(self) -> None:
        names = parse_mod_list(self.list_box.get("1.0", "end"))
        if not names:
            messagebox.showwarning(self.app.tr("warning"), self.app.tr("empty_list"))
            return
        dl = self.app._pages.get("downloader")
        if dl and hasattr(dl, "queue_mod_names"):
            dl.queue_mod_names(names)
            self.app.show_page("downloader")
        else:
            messagebox.showinfo(self.app.tr("success"), "\n".join(names))
