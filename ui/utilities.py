"""Server Utilities: ping, server.properties, RCON, logs."""
from __future__ import annotations

import socket
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from mcstatus import JavaServer


class UtilitiesFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self._build_hosts()
        self._build_ping()
        self._build_properties()
        self._build_rcon()
        self._build_logs()
        self._build_mod_list()

    def _build_mod_list(self) -> None:
        from ui.mod_list_tool import ModListToolFrame
        tab = self.tabs.add("Mod list")
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        self.mod_list = ModListToolFrame(tab, self.app)
        self.mod_list.grid(row=0, column=0, sticky="nsew")

    def show_tab(self, name: str) -> None:
        mapping = {"properties": "server.properties", "rcon": "RCON", "hosts": "Hosts"}
        tab = mapping.get(name, name)
        if tab in self.tabs._name_list:
            self.tabs.set(tab)

    def _build_hosts(self) -> None:
        from core.hosts_lookup import POPULAR_MC_HOSTS, resolve_host

        self._resolve_host = resolve_host
        tab = self.tabs.add("Hosts")
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        top.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(top, text=self.app.tr("hosts_domain"), anchor="w").grid(row=0, column=0, padx=4, sticky="w")
        self.hosts_domain = ctk.CTkEntry(top, placeholder_text="mc.hypixel.net")
        self.hosts_domain.grid(row=0, column=1, sticky="ew", padx=4)
        ctk.CTkButton(top, text=self.app.tr("hosts_resolve"), width=120, command=self._do_resolve_host).grid(
            row=0, column=2, padx=4
        )
        ctk.CTkButton(top, text=self.app.tr("hosts_to_scanner"), width=140, command=self._host_to_scanner).grid(
            row=0, column=3, padx=4
        )

        pop = ctk.CTkFrame(tab, fg_color="transparent")
        pop.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 4))
        ctk.CTkLabel(pop, text=self.app.tr("hosts_popular"), anchor="w").pack(anchor="w", padx=4)
        scroll = ctk.CTkScrollableFrame(pop, height=130)
        scroll.pack(fill="x", padx=4, pady=4)
        col = 0
        row = 0
        for label, domain in POPULAR_MC_HOSTS:
            ctk.CTkButton(
                scroll,
                text=label,
                width=108,
                height=28,
                command=lambda d=domain: self._pick_host(d),
            ).grid(row=row, column=col, padx=3, pady=2)
            col += 1
            if col > 4:
                col = 0
                row += 1

        self.hosts_out = ctk.CTkTextbox(tab, height=220, font=ctk.CTkFont(family="Consolas", size=12))
        self.hosts_out.grid(row=2, column=0, sticky="nsew", padx=8, pady=8)

    def _pick_host(self, domain: str) -> None:
        self.hosts_domain.delete(0, "end")
        self.hosts_domain.insert(0, domain)
        self._do_resolve_host()

    def _do_resolve_host(self) -> None:
        domain = self.hosts_domain.get().strip()
        if not domain:
            return
        result = self._resolve_host(domain)

        def show() -> None:
            self.hosts_out.delete("1.0", "end")
            if result.get("ok"):
                lines = [f"{domain}", ""] + [f"  • {ip}" for ip in result.get("ips", [])]
                self.hosts_out.insert("1.0", "\n".join(lines))
            else:
                self.hosts_out.insert("1.0", f"{self.app.tr('hosts_error')}: {result.get('error', '?')}")

        self.after(0, show)

    def _host_to_scanner(self) -> None:
        domain = self.hosts_domain.get().strip()
        if not domain:
            return
        scanner = self.app._pages.get("scanner")
        if scanner and hasattr(scanner, "live_hosts"):
            scanner.live_hosts.delete("1.0", "end")
            scanner.live_hosts.insert("1.0", domain)
            self.app.show_page("scanner")
            self.app.log("hosts_scanner", domain)

    def _build_ping(self) -> None:
        tab = self.tabs.add("Ping Tester")
        row = ctk.CTkFrame(tab)
        row.pack(fill="x", padx=8, pady=8)
        self.ping_host = ctk.CTkEntry(row, placeholder_text="IP")
        self.ping_host.pack(side="left", padx=4)
        self.ping_port = ctk.CTkEntry(row, width=60)
        self.ping_port.insert(0, "25565")
        self.ping_port.pack(side="left", padx=4)
        ctk.CTkButton(row, text="Ping", command=self._do_ping).pack(side="left", padx=4)
        self.ping_out = ctk.CTkTextbox(tab, height=200)
        self.ping_out.pack(fill="both", expand=True, padx=8, pady=8)

    def _do_ping(self) -> None:
        host = self.ping_host.get().strip()
        port = int(self.ping_port.get() or 25565)

        def run():
            try:
                server = JavaServer(host, port, timeout=3)
                status = server.status()
                motd = str(status.description)
                text = (
                    f"IP: {host}:{port}\n"
                    f"Latency: {status.latency:.1f} ms\n"
                    f"Version: {status.version.name}\n"
                    f"Players: {status.players.online}/{status.players.max}\n"
                    f"MOTD: {motd}\n"
                )
            except Exception as e:
                text = f"Ошибка: {e}"
            self.after(0, lambda: (self.ping_out.delete("1.0", "end"), self.ping_out.insert("1.0", text)))

        threading.Thread(target=run, daemon=True).start()

    def _build_properties(self) -> None:
        tab = self.tabs.add("server.properties")
        self.prop_fields: dict[str, ctk.CTkEntry] = {}
        defaults = {
            "pvp": "true",
            "max-players": "20",
            "white-list": "false",
            "difficulty": "normal",
            "gamemode": "survival",
            "allow-nether": "true",
            "level-seed": "",
            "motd": "A Minecraft Server",
            "online-mode": "true",
        }
        scroll = ctk.CTkScrollableFrame(tab)
        scroll.pack(fill="both", expand=True, padx=8, pady=8)
        for key, val in defaults.items():
            ctk.CTkLabel(scroll, text=key).pack(anchor="w")
            e = ctk.CTkEntry(scroll)
            e.insert(0, val)
            e.pack(fill="x", pady=(0, 6))
            self.prop_fields[key] = e
        ctk.CTkButton(tab, text="Сгенерировать и сохранить", command=self._save_properties).pack(pady=8)

    def _save_properties(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".properties", initialfile="server.properties")
        if not path:
            return
        lines = [f"# Generated by MSS Client\n"]
        for k, e in self.prop_fields.items():
            lines.append(f"{k}={e.get().strip()}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(lines)
        self.app.cache.log_activity("properties", path)

    def _build_rcon(self) -> None:
        tab = self.tabs.add("RCON")
        conn = ctk.CTkFrame(tab)
        conn.pack(fill="x", padx=8, pady=4)
        self.rcon_host = ctk.CTkEntry(conn, placeholder_text="host", width=120)
        self.rcon_host.pack(side="left", padx=2)
        self.rcon_port = ctk.CTkEntry(conn, width=50)
        self.rcon_port.insert(0, "25575")
        self.rcon_port.pack(side="left", padx=2)
        self.rcon_pass = ctk.CTkEntry(conn, placeholder_text="password", show="*", width=120)
        self.rcon_pass.pack(side="left", padx=2)
        ctk.CTkButton(conn, text="Подключить", command=self._rcon_connect).pack(side="left", padx=4)

        self.rcon_log = ctk.CTkTextbox(tab, height=180)
        self.rcon_log.pack(fill="both", expand=True, padx=8, pady=4)

        cmd_row = ctk.CTkFrame(tab)
        cmd_row.pack(fill="x", padx=8, pady=4)
        self.rcon_cmd = ctk.CTkEntry(cmd_row)
        self.rcon_cmd.pack(side="left", fill="x", expand=True, padx=2)
        ctk.CTkButton(cmd_row, text="Отправить", command=self._rcon_send).pack(side="left", padx=2)
        macros = ctk.CTkFrame(tab)
        macros.pack(fill="x", padx=8, pady=4)
        for label, cmd in [("/restart", "/restart"), ("/lagcheck", "/tps"), ("/list", "/list")]:
            ctk.CTkButton(macros, text=label, width=70, command=lambda c=cmd: self._rcon_macro(c)).pack(side="left", padx=2)

        self._rcon_client = None

    def _rcon_connect(self) -> None:
        try:
            from mcrcon import MCRcon
            self._rcon_client = MCRcon(
                self.rcon_host.get().strip(),
                self.rcon_pass.get(),
                port=int(self.rcon_port.get() or 25575),
            )
            self._rcon_client.connect()
            self.rcon_log.insert("end", "Подключено.\n")
        except ImportError:
            self.rcon_log.insert("end", "Установите: pip install mcrcon\n")
        except Exception as e:
            self.rcon_log.insert("end", f"Ошибка: {e}\n")

    def _rcon_send(self) -> None:
        cmd = self.rcon_cmd.get().strip()
        if not cmd or not self._rcon_client:
            return
        try:
            resp = self._rcon_client.command(cmd)
            self.rcon_log.insert("end", f"> {cmd}\n{resp}\n")
        except Exception as e:
            self.rcon_log.insert("end", f"Ошибка: {e}\n")

    def _rcon_macro(self, cmd: str) -> None:
        self.rcon_cmd.delete(0, "end")
        self.rcon_cmd.insert(0, cmd)
        self._rcon_send()

    def _build_logs(self) -> None:
        tab = self.tabs.add("Log Viewer")
        row = ctk.CTkFrame(tab)
        row.pack(fill="x", padx=8, pady=4)
        self.log_path = ctk.CTkEntry(row, placeholder_text="latest.log")
        self.log_path.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkButton(row, text="Открыть", command=self._open_log).pack(side="left", padx=4)
        ctk.CTkButton(row, text="ERROR/WARN", command=self._filter_log).pack(side="left", padx=4)
        self.log_view = ctk.CTkTextbox(tab)
        self.log_view.pack(fill="both", expand=True, padx=8, pady=8)
        self._full_log = ""

    def _open_log(self) -> None:
        path = self.log_path.get().strip() or filedialog.askopenfilename()
        if not path:
            return
        p = Path(path)
        if p.is_file():
            self._full_log = p.read_text(encoding="utf-8", errors="ignore")
            self.log_view.delete("1.0", "end")
            self.log_view.insert("1.0", self._full_log[-50000:])

    def _filter_log(self) -> None:
        if not self._full_log:
            return
        lines = [
            ln
            for ln in self._full_log.splitlines()
            if any(k in ln.upper() for k in ("ERROR", "WARN", "CRASH", "EXCEPTION"))
        ]
        self.log_view.delete("1.0", "end")
        self.log_view.insert("1.0", "\n".join(lines[-500:]))
