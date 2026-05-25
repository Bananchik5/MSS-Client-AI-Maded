"""Plugin management UI in settings."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from core.config import DATA_DIR, ROOT
from core.plugins import (
    PLUGIN_TEMPLATES,
    create_plugin_scaffold,
    discover_plugins,
    sanitize_plugin_id,
)


class PluginWizardDialog(ctk.CTkToplevel):
    def __init__(self, master, app) -> None:
        super().__init__(master)
        self.app = app
        self.title(app.tr("plugin_wizard_title"))
        self.geometry("480x420")
        self.transient(master)
        self.grab_set()

        self._id = ctk.CTkEntry(self, placeholder_text="my_plugin")
        self._name = ctk.CTkEntry(self, placeholder_text=app.tr("plugin_name"))
        self._author = ctk.CTkEntry(self)
        self._desc = ctk.CTkEntry(self)
        tpl_values = [app.tr(PLUGIN_TEMPLATES[k]["label_key"]) for k in PLUGIN_TEMPLATES]
        self._tpl_keys = list(PLUGIN_TEMPLATES.keys())
        self._template = ctk.CTkOptionMenu(self, values=tpl_values)
        self._template.set(tpl_values[0])
        self._target = ctk.CTkOptionMenu(
            self,
            values=[
                app.tr("plugin_target_desktop"),
                app.tr("plugin_target_android"),
                app.tr("plugin_target_both"),
            ],
        )
        self._target.set(app.tr("plugin_target_desktop"))

        row = 0
        for label_key, widget in (
            ("plugin_id", self._id),
            ("plugin_name", self._name),
            ("plugin_author", self._author),
            ("plugin_description", self._desc),
        ):
            ctk.CTkLabel(self, text=app.tr(label_key), anchor="w").grid(
                row=row, column=0, padx=12, pady=6, sticky="w"
            )
            widget.grid(row=row, column=1, padx=12, pady=6, sticky="ew")
            row += 1

        ctk.CTkLabel(self, text=app.tr("plugin_template"), anchor="w").grid(
            row=row, column=0, padx=12, pady=6, sticky="w"
        )
        self._template.grid(row=row, column=1, padx=12, pady=6, sticky="ew")
        row += 1

        ctk.CTkLabel(self, text=app.tr("plugin_target"), anchor="w").grid(
            row=row, column=0, padx=12, pady=6, sticky="w"
        )
        self._target.grid(row=row, column=1, padx=12, pady=6, sticky="ew")
        row += 1

        self.grid_columnconfigure(1, weight=1)
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=row, column=0, columnspan=2, pady=16)
        ctk.CTkButton(btns, text=app.tr("plugin_create"), command=self._create).pack(side="left", padx=8)
        ctk.CTkButton(btns, text=app.tr("plugin_wizard_cancel"), command=self.destroy).pack(side="left", padx=8)

    def _create(self) -> None:
        name = self._name.get().strip() or self._id.get().strip() or "my_plugin"
        pid = sanitize_plugin_id(self._id.get().strip() or name)
        tpl_label = self._template.get()
        tpl_key = self._tpl_keys[
            [self.app.tr(PLUGIN_TEMPLATES[k]["label_key"]) for k in self._tpl_keys].index(tpl_label)
        ]
        target_map = {
            self.app.tr("plugin_target_desktop"): "desktop",
            self.app.tr("plugin_target_android"): "android",
            self.app.tr("plugin_target_both"): "both",
        }
        target = target_map.get(self._target.get(), "desktop")
        try:
            dest = create_plugin_scaffold(
                ROOT,
                tpl_key,
                pid,
                name,
                self._author.get().strip(),
                self._desc.get().strip(),
                target=target,  # type: ignore[arg-type]
            )
        except FileExistsError:
            messagebox.showerror(self.app.tr("error"), self.app.tr("plugin_exists"))
            return
        except OSError as exc:
            messagebox.showerror(self.app.tr("error"), str(exc))
            return
        self.app.log("plugin_created", str(dest))
        messagebox.showinfo(
            self.app.tr("success"),
            self.app.tr("plugin_created_hint").format(path=dest),
        )
        self.destroy()


def build_plugins_section(parent: ctk.CTkScrollableFrame, app) -> dict[str, ctk.CTkBaseClass]:
    widgets: dict[str, ctk.CTkBaseClass] = {}
    box = ctk.CTkFrame(parent, fg_color="transparent")
    box.pack(fill="x", padx=8, pady=4)
    widgets["plugins_box"] = box

    list_lbl = ctk.CTkLabel(box, text="", anchor="w", justify="left")
    list_lbl.pack(anchor="w", padx=4, pady=4)
    widgets["plugins_list"] = list_lbl

    row = ctk.CTkFrame(box, fg_color="transparent")
    row.pack(fill="x", pady=8)
    create_btn = ctk.CTkButton(row, text="", command=lambda: PluginWizardDialog(parent, app))
    create_btn.pack(side="left", padx=4)
    open_btn = ctk.CTkButton(row, text="", command=lambda: _open_plugins_folder(app))
    open_btn.pack(side="left", padx=4)
    reload_btn = ctk.CTkButton(row, text="", command=lambda: _refresh_plugin_list(app, list_lbl))
    reload_btn.pack(side="left", padx=4)
    widgets["plugin_create_btn"] = create_btn
    widgets["plugin_open_btn"] = open_btn
    widgets["plugin_reload_btn"] = reload_btn

    hint = ctk.CTkLabel(box, text="", font=ctk.CTkFont(size=11), text_color="gray", justify="left", wraplength=560)
    hint.pack(anchor="w", padx=4, pady=4)
    widgets["plugins_hint"] = hint

    _refresh_plugin_list(app, list_lbl)
    return widgets


def _refresh_plugin_list(app, label: ctk.CTkLabel) -> None:
    lines: list[str] = []
    for info in discover_plugins(DATA_DIR, "desktop"):
        plats = ", ".join(info.platforms)
        lines.append(f"• {info.name} ({info.id}) v{info.version} [{plats}]")
    if not lines:
        lines.append(app.tr("plugins_none"))
    label.configure(text="\n".join(lines))


def _open_plugins_folder(app) -> None:
    path = DATA_DIR / "plugins"
    path.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except OSError as exc:
        messagebox.showerror(app.tr("error"), str(exc))
