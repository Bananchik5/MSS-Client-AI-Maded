"""Server Scanner: живой монитор (ваш скрипт) + IP-диапазон."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from tabulate import tabulate

from core.live_scanner import LiveScannerEngine
from core.parser import parse_hosts, parse_ip_range, parse_ports
from core.scanner_engine import ScanFilters, ScannerEngine, ScanResult
from ui.themes import style_treeview, get_theme, THEMES

DEFAULT_HOST = "free.joinserver.xyz"
DEFAULT_PORT_START = 25560
DEFAULT_PORT_END = 25999
LIVE_REFRESH_MS = 4000
# Фиксированные ключи вкладок — НЕ менять при смене языка (иначе KeyError в CTkTabview)
TAB_LIVE = "Live Monitor"
TAB_IP = "IP Range"


class ScannerFrame(ctk.CTkFrame):
    def __init__(self, master, app, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self.app = app
        self.engine: ScannerEngine | None = None
        self.live_engine = LiveScannerEngine()
        self.results: list[ScanResult] = []
        self.latest_live: dict[str, dict] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._live_labels: dict[str, ctk.CTkLabel] = {}
        self._live_btns: dict[str, ctk.CTkButton] = {}
        self._ip_labels: dict[str, ctk.CTkLabel] = {}
        self._ip_btns: dict[str, ctk.CTkButton] = {}

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.tabs.add(TAB_LIVE)
        self.tabs.add(TAB_IP)
        self._build_live_tab(self.tabs.tab(TAB_LIVE))
        self._build_ip_tab(self.tabs.tab(TAB_IP))
        self.apply_theme()
        self.apply_i18n()

    # ─── Вкладка: живой монитор (ваш скрипт) ─────────────────────────
    def _build_live_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(3, weight=1)

        host_frame = ctk.CTkFrame(parent, fg_color="transparent")
        host_frame.grid(row=0, column=0, sticky="ew", padx=4, pady=2)
        host_frame.grid_columnconfigure(0, weight=1)
        self._live_labels["hosts_multi"] = ctk.CTkLabel(host_frame, text="")
        self._live_labels["hosts_multi"].grid(row=0, column=0, sticky="w")
        self.live_hosts = ctk.CTkTextbox(host_frame, height=52, font=ctk.CTkFont(size=11))
        self.live_hosts.grid(row=1, column=0, sticky="ew", pady=2)
        self.live_hosts.insert("1.0", DEFAULT_HOST)

        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=4, pady=4)

        self._live_labels["ports_from"] = ctk.CTkLabel(top, text="")
        self._live_labels["ports_from"].grid(row=0, column=0, padx=4)
        self.live_port_start = ctk.CTkEntry(top, width=70)
        self.live_port_start.insert(0, str(DEFAULT_PORT_START))
        self.live_port_start.grid(row=0, column=1, padx=2)

        self._live_labels["ports_to"] = ctk.CTkLabel(top, text="")
        self._live_labels["ports_to"].grid(row=0, column=2)
        self.live_port_end = ctk.CTkEntry(top, width=70)
        self.live_port_end.insert(0, str(DEFAULT_PORT_END))
        self.live_port_end.grid(row=0, column=3, padx=2)

        self._live_labels["threads"] = ctk.CTkLabel(top, text="")
        self._live_labels["threads"].grid(row=0, column=4, padx=4)
        self.live_workers = ctk.CTkEntry(top, width=50)
        self.live_workers.insert(0, "100")
        self.live_workers.grid(row=0, column=5, padx=2)

        self._live_btns["start_scan"] = ctk.CTkButton(top, text="", command=self._live_start, fg_color="green", width=120)
        self._live_btns["start_scan"].grid(row=0, column=6, padx=8)
        self._live_btns["stop"] = ctk.CTkButton(top, text="", command=self._live_stop, width=60)
        self._live_btns["stop"].grid(row=0, column=7, padx=2)
        self._live_btns["export"] = ctk.CTkButton(top, text="", command=self._live_export, width=90)
        self._live_btns["export"].grid(row=0, column=8, padx=2)

        self.live_status = ctk.CTkLabel(parent, text="", anchor="w")
        self.live_status.grid(row=2, column=0, sticky="ew", padx=8, pady=2)

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=3, column=0, sticky="nsew", padx=4, pady=4)
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        self._tree_frame = tk.Frame(body, bg="#252526")
        self._tree_frame.grid(row=0, column=0, sticky="nsew")

        cols = ("ip", "version", "engine", "motd", "players", "names", "whitelist")
        self.live_tree = ttk.Treeview(self._tree_frame, columns=cols, show="headings", height=12, style="MTK.Treeview")
        style_treeview(self.live_tree)
        for c, t, w in [
            ("ip", "ПОЛНЫЙ IP", 160),
            ("version", "ВЕРСИЯ", 90),
            ("engine", "ДВИЖОК / МОДЫ", 140),
            ("motd", "MOTD", 220),
            ("players", "ОНЛАЙН", 80),
            ("names", "НИКИ", 160),
            ("whitelist", "WHITE LIST", 90),
        ]:
            self.live_tree.heading(c, text=t)
            self.live_tree.column(c, width=w, minwidth=60)
        sb = ttk.Scrollbar(self._tree_frame, orient=tk.VERTICAL, command=self.live_tree.yview)
        self.live_tree.configure(yscrollcommand=sb.set)
        self.live_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.live_tree.bind("<<TreeviewSelect>>", self._live_on_select)

        details = ctk.CTkFrame(parent)
        details.grid(row=4, column=0, sticky="ew", padx=4, pady=4)
        details.grid_columnconfigure(0, weight=1)

        self.live_mods = ctk.CTkTextbox(details, height=80, font=ctk.CTkFont(family="Consolas", size=11))
        self.live_mods.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        self.live_mods.configure(state="disabled")

        btn_col = ctk.CTkFrame(details, fg_color="transparent")
        btn_col.grid(row=0, column=1, padx=8, pady=4)
        self._live_btns["copy_mods"] = ctk.CTkButton(btn_col, text="", command=self._live_copy_mods, width=150)
        self._live_btns["copy_mods"].pack(pady=2)
        self._live_btns["download_server_mods"] = ctk.CTkButton(
            btn_col, text="", command=self._live_download_mods, width=150, fg_color="#2d7d46"
        )
        self._live_btns["download_server_mods"].pack(pady=2)

    def apply_theme(self) -> None:
        t = THEMES.get(get_theme(), THEMES["dark"])
        self._tree_frame.configure(bg=t["tree_bg"])
        style_treeview(self.live_tree)

    def apply_i18n(self) -> None:
        tr = self.app.tr
        for k, w in self._live_labels.items():
            w.configure(text=tr(k))
        for k, w in self._live_btns.items():
            w.configure(text=tr(k) if k != "export" else f"💾 {tr('export')}")
        self.live_status.configure(text=tr("live_ready"))
        for k, w in self._ip_labels.items():
            w.configure(text=tr(k))
        for k, w in self._ip_btns.items():
            w.configure(text=tr(k))

    def _live_download_mods(self) -> None:
        sel = self.live_tree.selection()
        if not sel:
            messagebox.showwarning(self.app.tr("warning"), self.app.tr("select_server"))
            return
        ip = self.live_tree.item(sel[0])["values"][0]
        info = self.latest_live.get(ip)
        if not info or not info.get("mods_list"):
            messagebox.showwarning(self.app.tr("warning"), self.app.tr("no_mods_server"))
            return
        ver = info.get("version", "1.20.1").split()[0]
        engine_low = info.get("engine", "").lower()
        loader = "neoforge" if "neoforge" in engine_low else ("forge" if "forge" in engine_low else "fabric")
        n = len(info["mods_list"])
        messagebox.showinfo(self.app.tr("success"), self.app.tr("downloading_server_mods", n=n))
        self.app.queue_server_mods(info["mods_list"], ver, loader)

    def _live_start(self) -> None:
        hosts = parse_hosts(self.live_hosts.get("1.0", "end"))
        if not hosts:
            messagebox.showerror(self.app.tr("error"), self.app.tr("hosts_required"))
            return
        try:
            start_p = int(self.live_port_start.get())
            end_p = int(self.live_port_end.get())
            workers = int(
                self.live_workers.get()
                or self.app.config.get("scanner", {}).get("live_workers", 100)
            )
        except ValueError:
            messagebox.showerror("Ошибка", "Порты и потоки — целые числа!")
            return
        if start_p > end_p:
            messagebox.showerror("Ошибка", "Начальный порт больше конечного!")
            return

        self.live_engine.stop()
        self.live_engine = LiveScannerEngine()
        self.latest_live.clear()
        for row in self.live_tree.get_children():
            self.live_tree.delete(row)

        def run_scan():
            import time

            last_ui = [0.0]

            def on_prog(checked, total, port, host):
                now = time.time()
                if now - last_ui[0] < 0.2 and checked != total:
                    return
                last_ui[0] = now
                pct = int(checked * 100 / total) if total else 0
                self.after(
                    0,
                    lambda h=host, c=checked, t=total, p=pct, pr=port: self.live_status.configure(
                        text=f"{h} | {c}/{t} ({p}%) port {pr}"
                    ),
                )

            found = self.live_engine.scan_hosts(
                hosts, start_p, end_p, max_workers=workers, on_progress=on_prog
            )
            if not found:
                self.after(0, lambda: messagebox.showinfo("Результат", "Серверов не найдено."))
                self.after(0, lambda: self.live_status.configure(text="Скан завершён — пусто."))
                return
            self.after(
                0,
                lambda: self.live_status.configure(
                    text=f"[✓] Найдено: {len(found)}. Живой мониторинг каждые {LIVE_REFRESH_MS // 1000} сек."
                ),
            )
            self.live_engine.is_monitoring = True
            self.app.cache.log_activity("live_scan", f"{len(hosts)} hosts, {len(found)} srv")
            self.after(0, self._live_monitor_tick)

        threading.Thread(target=run_scan, daemon=True).start()

    def _live_stop(self) -> None:
        self.live_engine.stop()

    def _live_monitor_tick(self) -> None:
        if not self.live_engine.is_monitoring:
            return

        def run():
            data = self.live_engine.fetch_live()
            self.latest_live = {d["ip"]: d for d in data}
            self.after(0, lambda: self._live_update_tree(data))

        threading.Thread(target=run, daemon=True).start()
        refresh = int(self.app.config.get("scanner", {}).get("live_refresh_ms", LIVE_REFRESH_MS))
        self.after(refresh, self._live_monitor_tick)

    def _live_update_tree(self, data_list: list[dict]) -> None:
        sel = self.live_tree.selection()
        selected_ip = self.live_tree.item(sel[0])["values"][0] if sel else None
        existing: dict[str, str] = {}
        for iid in self.live_tree.get_children():
            vals = self.live_tree.item(iid).get("values") or ()
            if vals:
                existing[str(vals[0])] = iid

        seen: set[str] = set()
        for s in data_list:
            ip = s["ip"]
            seen.add(ip)
            pl = f"{s['online']} / {s['max']}" if s["online"] >= 0 else "Offline"
            names = ", ".join(s.get("player_names") or []) or "?"
            whitelist = "Возможно" if s.get("whitelist") == "possible" else "Неизвестно"
            row = (ip, s["version"], s["engine"], s["motd"], pl, names, whitelist)
            iid = existing.get(ip)
            if iid:
                self.live_tree.item(iid, values=row)
            else:
                iid = self.live_tree.insert("", tk.END, values=row)
                existing[ip] = iid
            if selected_ip and ip == selected_ip:
                self.live_tree.selection_set(iid)

        for ip, iid in list(existing.items()):
            if ip not in seen:
                self.live_tree.delete(iid)

        self.live_status.configure(
            text=f"Мониторинг: {len(self.live_engine.active_servers)} узлов | обновлено"
        )

    def _live_on_select(self, _event=None) -> None:
        sel = self.live_tree.selection()
        if not sel:
            return
        ip = self.live_tree.item(sel[0])["values"][0]
        info = self.latest_live.get(ip)
        self.live_mods.configure(state="normal")
        self.live_mods.delete("1.0", "end")
        if not info:
            self.live_mods.insert("1.0", "Данные загружаются...")
        else:
            names = ", ".join(info.get("player_names") or []) or "сервер не отдаёт sample-ники"
            whitelist = "возможно включён" if info.get("whitelist") == "possible" else "неизвестно"
            self.live_mods.insert("1.0", f"Игроки: {names}\nWhitelist: {whitelist}\n\n")
            if info.get("mods_list"):
                self.live_mods.insert("end", f"Моды {ip}:\n" + ", ".join(info["mods_list"]))
            elif info.get("engine") == "Offline":
                self.live_mods.insert("end", "Сервер недоступен.")
            else:
                self.live_mods.insert("end", f"{ip} — {info['engine']}, список модов не требуется.")
        self.live_mods.configure(state="disabled")

    def _live_copy_mods(self) -> None:
        sel = self.live_tree.selection()
        if not sel:
            return
        ip = self.live_tree.item(sel[0])["values"][0]
        info = self.latest_live.get(ip)
        if info and info.get("mods_list"):
            text = ", ".join(info["mods_list"])
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("Успех", "Список модов скопирован!")

    def _live_export(self) -> None:
        if not self.latest_live:
            messagebox.showwarning("Внимание", "Нет данных!")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("TXT", "*.txt")])
        if not path:
            return
        headers = ["IP", "ВЕРСИЯ", "ЯДРО", "MOTD", "ОНЛАЙН", "НИКИ", "WHITE LIST"]
        rows = []
        for s in sorted(self.latest_live.values(), key=lambda x: x["online"], reverse=True):
            pl = f"{s['online']} / {s['max']}" if s["online"] >= 0 else "Offline"
            rows.append([
                s["ip"],
                s["version"],
                s["engine"],
                s["motd"],
                pl,
                ", ".join(s.get("player_names") or []) or "?",
                "Возможно" if s.get("whitelist") == "possible" else "Неизвестно",
            ])
        with open(path, "w", encoding="utf-8") as f:
            f.write("=== ОТЧЁТ ЖИВОГО СКАНИРОВАНИЯ ===\n\n")
            f.write(tabulate(rows, headers=headers, tablefmt="grid"))
            f.write("\n\n=== МОДЫ ПО СЕРВЕРАМ ===\n")
            for s in sorted(self.latest_live.values(), key=lambda x: x["online"], reverse=True):
                if s.get("mods_list"):
                    f.write(f"\n[{s['ip']}] {s['version']}:\n")
                    f.write(", ".join(s["mods_list"]) + "\n")
        messagebox.showinfo("Экспорт", f"Сохранено: {path}")

    # ─── Вкладка: IP диапазон (оригинальный сканер) ──────────────────
    def _build_ip_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        left = ctk.CTkScrollableFrame(parent, width=300)
        left.grid(row=0, column=0, rowspan=2, padx=8, pady=8, sticky="ns")

        self._ip_labels["ip_range"] = ctk.CTkLabel(left, text="", font=ctk.CTkFont(weight="bold"))
        self._ip_labels["ip_range"].pack(anchor="w", pady=(4, 0))
        self.start_ip = ctk.CTkEntry(left, placeholder_text="192.168.0.1")
        self.start_ip.pack(fill="x", pady=2)
        self.end_ip = ctk.CTkEntry(left, placeholder_text="192.168.0.255")
        self.end_ip.pack(fill="x", pady=2)
        self.cidr = ctk.CTkEntry(left, placeholder_text="CIDR: 192.168.0.0/24")
        self.cidr.pack(fill="x", pady=2)

        self._ip_labels["ports"] = ctk.CTkLabel(left, text="")
        self._ip_labels["ports"].pack(anchor="w", pady=(8, 0))
        self.ports = ctk.CTkEntry(left)
        self.ports.insert(0, self.app.config["scanner"]["default_ports"])
        self.ports.pack(fill="x", pady=2)

        self._ip_labels["threads"] = ctk.CTkLabel(left, text="")
        self._ip_labels["threads"].pack(anchor="w")
        self.threads = ctk.CTkSlider(left, from_=1, to=500, number_of_steps=99)
        self.threads.set(self.app.config["threads"])
        self.threads.pack(fill="x", pady=2)
        self.threads_lbl = ctk.CTkLabel(left, text=f"Threads: {int(self.threads.get())}")
        self.threads_lbl.pack(anchor="w")
        self.threads.configure(command=lambda v: self.threads_lbl.configure(text=f"Threads: {int(v)}"))

        self._ip_labels["timeout"] = ctk.CTkLabel(left, text="")
        self._ip_labels["timeout"].pack(anchor="w")
        self.timeout = ctk.CTkOptionMenu(left, values=["500", "1000", "2000"])
        self.timeout.set(str(self.app.config["timeout_ms"]))
        self.timeout.pack(fill="x", pady=2)

        self._ip_labels["retry"] = ctk.CTkLabel(left, text="")
        self._ip_labels["retry"].pack(anchor="w")
        self.retries = ctk.CTkOptionMenu(left, values=["1", "2", "3", "4", "5"])
        self.retries.set(str(self.app.config["retries"]))
        self.retries.pack(fill="x", pady=2)

        self._ip_labels["filters"] = ctk.CTkLabel(left, text="", font=ctk.CTkFont(weight="bold"))
        self._ip_labels["filters"].pack(anchor="w", pady=(10, 0))
        self.min_ver = ctk.CTkEntry(left, placeholder_text="Версия от (1.20)")
        self.min_ver.pack(fill="x", pady=2)
        self.min_players = ctk.CTkEntry(left, placeholder_text="Мин. игроков")
        self.min_players.pack(fill="x", pady=2)
        self.max_ping = ctk.CTkEntry(left, placeholder_text="Макс. пинг ms")
        self.max_ping.pack(fill="x", pady=2)
        self.motd_filter = ctk.CTkEntry(left, placeholder_text="MOTD содержит")
        self.motd_filter.pack(fill="x", pady=2)
        self.cores = ctk.CTkEntry(left, placeholder_text="Ядро: fabric,forge,neoforge,vanilla")
        self.cores.pack(fill="x", pady=2)

        btn_row = ctk.CTkFrame(left, fg_color="transparent")
        btn_row.pack(fill="x", pady=10)
        for key, cmd, col in [
            ("start", self._ip_start, "green"),
            ("stop", self._ip_stop, None),
            ("pause", self._ip_pause, None),
            ("resume", self._ip_resume, None),
            ("export", self._ip_export, None),
        ]:
            kw = {"fg_color": col} if col else {}
            b = ctk.CTkButton(btn_row, text="", command=cmd, **kw)
            b.pack(side="left", padx=2)
            self._ip_btns[key] = b

        prof = ctk.CTkFrame(left, fg_color="transparent")
        prof.pack(fill="x", pady=4)
        self.profile_name = ctk.CTkEntry(prof, placeholder_text="Имя профиля")
        self.profile_name.pack(side="left", fill="x", expand=True, padx=2)
        ctk.CTkButton(prof, text="Save", width=50, command=self._save_profile).pack(side="left", padx=2)
        ctk.CTkButton(prof, text="Load", width=50, command=self._load_profile).pack(side="left", padx=2)

        self.progress = ctk.CTkProgressBar(parent)
        self.progress.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        self.progress_lbl = ctk.CTkLabel(parent, text=self.app.tr("ready"))
        self.progress_lbl.grid(row=0, column=1, padx=10, pady=(36, 0), sticky="w")

        self.table = ctk.CTkTextbox(parent, font=ctk.CTkFont(family="Consolas", size=12))
        self.table.grid(row=1, column=1, padx=10, pady=10, sticky="nsew")

    def _filters(self) -> ScanFilters:
        cores = [c.strip() for c in self.cores.get().split(",") if c.strip()]
        return ScanFilters(
            min_version=self.min_ver.get().strip(),
            min_players=int(self.min_players.get() or 0),
            cores=cores,
            max_ping_ms=float(self.max_ping.get() or 0),
            motd_contains=self.motd_filter.get().strip(),
            exclude=self.app.config.get("exclude_hosts", []),
        )

    def _ip_start(self) -> None:
        start_ip = self.start_ip.get().strip()
        end_ip = self.end_ip.get().strip()
        cidr = self.cidr.get().strip()
        if not start_ip and not end_ip and not cidr:
            messagebox.showwarning("Внимание", "Укажите диапазон IP или CIDR")
            return
        try:
            if start_ip or end_ip:
                ips = parse_ip_range(start_ip, end_ip)
            elif cidr:
                ips = parse_ip_range("", cidr=cidr)
            else:
                ips = parse_ip_range("")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Неверный IP: {e}")
            return
        if not ips:
            messagebox.showwarning("Внимание", "Список IP пуст")
            return
        if len(ips) > 65536 and not messagebox.askyesno("Внимание", f"Проверить {len(ips)} IP?"):
            return

        ports = parse_ports(self.ports.get())
        self.table.delete("1.0", "end")
        self.results = []
        self.progress.set(0)

        def on_result(r: ScanResult) -> None:
            self.results.append(r)
            self.app.cache.save_server(r.ip, r.port, r.to_dict())
            icon = {"online": "🟢", "offline": "🔴", "timeout": "🟡"}.get(r.status, "⚪")
            line = (
                f"{icon} {r.ip}:{r.port}\t{r.version}\t{r.players_online}/{r.players_max}"
                f"\t{r.ping_ms}ms\t{r.software}\t{', '.join(r.player_names) or '?'}"
                f"\tWL:{r.whitelist}\t{r.motd[:40]}\n"
            )
            self.after(0, lambda l=line: self.table.insert("end", l))

        def on_progress(done: int, total: int) -> None:
            p = done / max(total, 1)
            self.after(0, lambda: (self.progress.set(p), self.progress_lbl.configure(text=f"{done}/{total}")))

        self.engine = ScannerEngine(on_result=on_result, on_progress=on_progress)

        def run():
            self.engine.scan(
                ips,
                ports,
                threads=int(self.threads.get()),
                timeout_ms=int(self.timeout.get()),
                retries=int(self.retries.get()),
                filters=self._filters(),
            )
            self.after(0, lambda: self.progress_lbl.configure(text=f"Готово: {len(self.results)} онлайн"))
            self.app.cache.log_activity("ip_scan", f"found {len(self.results)}")

        threading.Thread(target=run, daemon=True).start()

    def _ip_stop(self) -> None:
        if self.engine:
            self.engine.stop()

    def _ip_pause(self) -> None:
        if self.engine and self.engine.running:
            self.engine.pause()

    def _ip_resume(self) -> None:
        if self.engine:
            self.engine.resume()

    def _save_profile(self) -> None:
        name = self.profile_name.get().strip() or "default"
        self.app.cache.save_profile(
            name,
            {
                "start_ip": self.start_ip.get(),
                "end_ip": self.end_ip.get(),
                "cidr": self.cidr.get(),
                "ports": self.ports.get(),
                "threads": int(self.threads.get()),
                "timeout": self.timeout.get(),
                "retries": self.retries.get(),
            },
        )
        messagebox.showinfo("Профиль", f"Сохранён: {name}")

    def _load_profile(self) -> None:
        profiles = self.app.cache.load_profiles()
        name = self.profile_name.get().strip()
        if not name or name not in profiles:
            messagebox.showinfo("Профили", f"Доступны: {', '.join(profiles.keys()) or '(нет)'}")
            return
        p = profiles[name]
        self.start_ip.delete(0, "end")
        self.start_ip.insert(0, p.get("start_ip", ""))
        self.end_ip.delete(0, "end")
        self.end_ip.insert(0, p.get("end_ip", ""))
        self.cidr.delete(0, "end")
        self.cidr.insert(0, p.get("cidr", ""))
        self.ports.delete(0, "end")
        self.ports.insert(0, p.get("ports", "25565"))
        self.threads.set(p.get("threads", 50))
        self.timeout.set(p.get("timeout", "1000"))
        self.retries.set(p.get("retries", "2"))

    def _ip_export(self) -> None:
        if not self.results:
            messagebox.showinfo("Экспорт", "Нет результатов")
            return
        path = filedialog.asksaveasfilename(
            filetypes=[("TXT", "*.txt"), ("JSON", "*.json"), ("CSV", "*.csv")]
        )
        if not path:
            return
        ScannerEngine.export(self.results, path, path.rsplit(".", 1)[-1])
        messagebox.showinfo("Экспорт", f"Сохранено: {path}")
