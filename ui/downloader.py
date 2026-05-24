"""Mega Mod Downloader UI."""
from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core.config import all_loaders
from core.downloader import DownloadItem, DownloadQueue
from core.mod_parser import forge_mod_ids
from core.parser import parse_mod_list


class DownloaderFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.queue: DownloadQueue | None = None
        self._labels: dict[str, ctk.CTkLabel] = {}
        self._buttons: dict[str, ctk.CTkButton] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(self)
        top.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        top.grid_columnconfigure(1, weight=1)

        self._labels["mc_version"] = ctk.CTkLabel(top, text="")
        self._labels["mc_version"].grid(row=0, column=0, padx=4)
        self.version = ctk.CTkEntry(top, width=80)
        self.version.insert(0, app.config["downloader"]["minecraft_version"])
        self.version.grid(row=0, column=1, sticky="w", padx=4)

        self._labels["loader"] = ctk.CTkLabel(top, text="")
        self._labels["loader"].grid(row=0, column=2, padx=4)
        self.loader = ctk.CTkOptionMenu(top, values=all_loaders(app.config))
        self.loader.set(app.config["downloader"]["loader"])
        self.loader.grid(row=0, column=3, padx=4)

        self._labels["threads"] = ctk.CTkLabel(top, text="")
        self._labels["threads"].grid(row=0, column=4, padx=4)
        self.dl_threads = ctk.CTkSlider(top, from_=1, to=20, width=120)
        self.dl_threads.set(app.config["download_threads"])
        self.dl_threads.grid(row=0, column=5, padx=4)

        self._btn_folder = ctk.CTkButton(top, text="", command=self._pick_dir)
        self._btn_folder.grid(row=0, column=6, padx=4)
        self._buttons["mods_folder"] = self._btn_folder
        self.out_dir = ctk.CTkEntry(top, placeholder_text="Путь к mods/")
        out_default = app.config.get("downloader", {}).get("mods_output_dir") or str(
            Path.home() / "minecraft-toolkit" / "mods"
        )
        self.out_dir.insert(0, out_default)
        self.out_dir.grid(row=0, column=7, sticky="ew", padx=4)

        self.mod_input = ctk.CTkTextbox(self, height=100)
        self.mod_input.grid(row=1, column=0, padx=10, pady=5, sticky="ew")
        self.mod_input.insert("1.0", "# Один мод на строку\nJEI\nCreate\nSodium\nFabric API")

        btn_wrap = ctk.CTkFrame(self, fg_color="transparent")
        btn_wrap.grid(row=2, column=0, padx=10, pady=(0, 5), sticky="ew")
        btns = ctk.CTkFrame(btn_wrap, fg_color="transparent")
        btns.pack(anchor="w")
        for key, cmd, color in [
            ("import_txt", self._import_txt, None),
            ("from_clipboard", self._paste, None),
            ("start", self._start, "green"),
            ("pause", self._pause, None),
            ("resume", self._resume, None),
            ("stop", self._stop, None),
            ("failed_list", self._export_failed, None),
        ]:
            kw = {"fg_color": color} if color else {}
            b = ctk.CTkButton(btns, text="", command=cmd, **kw)
            b.pack(side="left", padx=2)
            self._buttons[key] = b

        self.speed_lbl = ctk.CTkLabel(btn_wrap, text="")
        self.speed_lbl.pack(side="right", padx=10)

        self.table = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.table.grid(row=3, column=0, padx=10, pady=10, sticky="nsew")
        self.grid_rowconfigure(3, weight=1)
        self.apply_i18n()

    def apply_i18n(self) -> None:
        tr = self.app.tr
        for key in ("mc_version", "loader", "threads"):
            if key in self._labels:
                self._labels[key].configure(text=tr(key))
        for key, btn in self._buttons.items():
            btn.configure(text=tr(key))
        self.speed_lbl.configure(text=f"{tr('speed')}: 0 MB/s")

    def refresh_loaders(self) -> None:
        vals = all_loaders(self.app.config)
        self.loader.configure(values=vals)
        cur = self.app.config.get("downloader", {}).get("loader", "fabric")
        if cur in vals:
            self.loader.set(cur)

    def queue_mod_names(self, names: list[str]) -> None:
        self.mod_input.delete("1.0", "end")
        self.mod_input.insert("1.0", "\n".join(names))
        self._start()

    def queue_from_server(self, mods_list: list[str], mc_version: str, loader: str = "forge") -> None:
        ids = forge_mod_ids(mods_list)
        if not ids:
            messagebox.showwarning(self.app.tr("warning"), self.app.tr("no_mods_server"))
            return
        self.version.delete(0, "end")
        self.version.insert(0, mc_version or self.app.config["downloader"]["minecraft_version"])
        self.loader.set(loader)
        self.mod_input.delete("1.0", "end")
        self.mod_input.insert("1.0", "\n".join(ids))
        self.app.log("server_mods", f"{len(ids)} mods")
        self._start()

    def _pick_dir(self) -> None:
        d = filedialog.askdirectory()
        if d:
            self.out_dir.delete(0, "end")
            self.out_dir.insert(0, d)

    def _import_txt(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Text", "*.txt"), ("All", "*.*")])
        if path:
            with open(path, encoding="utf-8") as f:
                self.mod_input.delete("1.0", "end")
                self.mod_input.insert("1.0", f.read())

    def _paste(self) -> None:
        try:
            text = self.clipboard_get()
            self.mod_input.insert("end", "\n" + text)
        except Exception:
            pass

    def _on_update(self, item: DownloadItem) -> None:
        line = f"{item.query}\t{item.status}\t{item.title}\t{item.source}\n"
        self.after(0, lambda: self.table.insert("end", line))
        if self.queue:
            sp = f"{self.app.tr('speed')}: {self.queue.speed_mb_s:.2f} MB/s"
            self.after(0, lambda: self.speed_lbl.configure(text=sp))
            self.app.last_speed_mb = self.queue.speed_mb_s

    def _start(self) -> None:
        names = parse_mod_list(self.mod_input.get("1.0", "end"))
        if not names:
            messagebox.showwarning(self.app.tr("warning"), "Empty list / Пустой список")
            return
        out = Path(self.out_dir.get().strip())
        self.table.delete("1.0", "end")
        dup = self.app.config["downloader"].get("duplicate_action", "skip")
        self.queue = DownloadQueue(
            out,
            version=self.version.get().strip(),
            loader=self.loader.get(),
            threads=int(self.dl_threads.get()),
            duplicate_action=dup,
            on_update=self._on_update,
            dl_config=self.app.config.get("downloader", {}),
        )
        self.queue.add_queries(names)

        def run():
            self.queue.run(install_deps=True)
            done = sum(1 for i in self.queue.items if i.status == "done")
            self.app.mods_downloaded = getattr(self.app, "mods_downloaded", 0) + done
            self.app.cache.log_activity("download", f"{done}/{len(names)} mods")
            self.after(0, lambda: messagebox.showinfo("Готово", f"Скачано: {done}"))

        threading.Thread(target=run, daemon=True).start()

    def _pause(self) -> None:
        if self.queue:
            self.queue.pause()

    def _resume(self) -> None:
        if self.queue:
            self.queue.resume()

    def _stop(self) -> None:
        if self.queue:
            self.queue.stop()

    def _export_failed(self) -> None:
        if not self.queue or not self.queue.failed:
            messagebox.showinfo("Failed", "Нет ошибок")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                for i in self.queue.failed:
                    f.write(f"{i.query}\t{i.error}\n")
            messagebox.showinfo("Failed", f"Сохранено: {path}")
