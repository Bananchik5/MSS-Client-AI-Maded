"""Load Python plugins from plugins/ folders (desktop + Android)."""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any, Callable, Literal

ROOT = Path(__file__).resolve().parent.parent
Platform = Literal["desktop", "android"]
VALID_PLATFORMS = frozenset({"desktop", "android"})


class PluginInfo:
    def __init__(self, meta: dict[str, Any], module: Any, path: Path) -> None:
        self.id = str(meta.get("id") or path.parent.name)
        self.name = str(meta.get("name") or self.id)
        self.version = str(meta.get("version") or "0.0")
        self.author = str(meta.get("author") or "")
        self.description = str(meta.get("description") or "")
        self.platforms = _normalize_platforms(meta.get("platforms"))
        self.meta = meta
        self.module = module
        self.path = path


def current_platform() -> Platform:
    if sys.platform == "android":
        return "android"
    return "desktop"


def _normalize_platforms(raw: Any) -> list[Platform]:
    if raw is None:
        return ["desktop", "android"]
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return ["desktop", "android"]
    out: list[Platform] = []
    for item in raw:
        p = str(item).strip().lower()
        if p in VALID_PLATFORMS and p not in out:
            out.append(p)  # type: ignore[arg-type]
    return out or ["desktop", "android"]


def plugin_supports(info: PluginInfo, platform: Platform | None = None) -> bool:
    platform = platform or current_platform()
    return platform in info.platforms


def plugin_search_dirs(data_dir: Path, extra_dirs: list[Path] | None = None) -> list[Path]:
    dirs = [ROOT / "plugins", data_dir / "plugins"]
    if extra_dirs:
        dirs.extend(extra_dirs)
    out: list[Path] = []
    for d in dirs:
        if d.is_dir():
            out.append(d)
    return out


def discover_plugins(
    data_dir: Path,
    platform: Platform | None = None,
    extra_dirs: list[Path] | None = None,
) -> list[PluginInfo]:
    platform = platform or current_platform()
    found: list[PluginInfo] = []
    seen: set[str] = set()
    for base in plugin_search_dirs(data_dir, extra_dirs):
        for entry in sorted(base.iterdir()):
            if not entry.is_dir():
                continue
            main = entry / "plugin.py"
            if not main.is_file():
                continue
            info = _load_plugin_file(main)
            if not info or info.id in seen:
                continue
            if not plugin_supports(info, platform):
                continue
            seen.add(info.id)
            found.append(info)
    return found


def _load_plugin_file(path: Path) -> PluginInfo | None:
    try:
        spec = importlib.util.spec_from_file_location(f"mss_plugin_{path.parent.name}", path)
        if not spec or not spec.loader:
            return None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        meta = getattr(mod, "PLUGIN", None) or getattr(mod, "PLUGIN_META", None)
        if not isinstance(meta, dict):
            return None
        return PluginInfo(meta, mod, path)
    except Exception:
        return None


def _register_plugin_theme(app, info: PluginInfo) -> None:
    mod = info.module
    base = info.path.parent
    theme_meta = getattr(mod, "THEME", None)
    if isinstance(theme_meta, dict):
        tid = str(theme_meta.get("id") or f"{info.id}_theme")
        label = str(theme_meta.get("name") or tid)
        register_fn = getattr(app, "register_plugin_theme", None)
        if callable(register_fn):
            register_fn(tid, label, theme_meta, plugin_id=info.id, source_dir=base)
    theme_file = base / "theme.json"
    if theme_file.is_file():
        try:
            import json

            data = json.loads(theme_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                tid = str(data.get("id") or f"{info.id}_theme")
                label = str(data.get("name") or tid)
                register_fn = getattr(app, "register_plugin_theme", None)
                if callable(register_fn):
                    spec = dict(data)
                    spec.setdefault("ctk_theme_file", "theme.json")
                    register_fn(tid, label, spec, plugin_id=info.id, source_dir=base)
        except (OSError, json.JSONDecodeError):
            pass


def register_all(
    app,
    data_dir: Path,
    platform: Platform | None = None,
    extra_dirs: list[Path] | None = None,
) -> list[PluginInfo]:
    loaded: list[PluginInfo] = []
    for info in discover_plugins(data_dir, platform, extra_dirs):
        fn: Callable | None = getattr(info.module, "register", None)
        if callable(fn):
            try:
                fn(app)
                _register_plugin_theme(app, info)
                loaded.append(info)
            except Exception as exc:
                app.log("plugin_fail", f"{info.id}: {exc}")
    refresh = getattr(app, "refresh_theme_menu", None)
    if callable(refresh):
        refresh()
    return loaded


def sanitize_plugin_id(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower())
    slug = slug.strip("_")
    return slug or "my_plugin"


PLUGIN_TEMPLATES: dict[str, dict[str, Any]] = {
    "tab": {
        "label_key": "plugin_tpl_tab",
        "platforms": ["desktop"],
        "requires": ["customtkinter"],
    },
    "notes": {
        "label_key": "plugin_tpl_notes",
        "platforms": ["desktop"],
        "requires": ["customtkinter"],
    },
    "webhook": {
        "label_key": "plugin_tpl_webhook",
        "platforms": ["desktop"],
        "requires": ["customtkinter", "requests"],
    },
    "android_tab": {
        "label_key": "plugin_tpl_android_tab",
        "platforms": ["android"],
        "requires": ["kivy"],
    },
    "cross_tab": {
        "label_key": "plugin_tpl_cross",
        "platforms": ["desktop", "android"],
        "requires": [],
    },
    "theme": {
        "label_key": "plugin_tpl_theme",
        "platforms": ["desktop"],
        "requires": ["customtkinter"],
    },
}


def _template_tab(plugin_id: str, name: str, author: str, description: str) -> str:
    return f'''"""{name} — вкладка MSS Client."""
from __future__ import annotations

import customtkinter as ctk

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["desktop"],
}}


def register(app) -> None:
    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            frame,
            text="{name}\\nИзмените plugin.py под свою задачу.",
            font=ctk.CTkFont(size=15),
            justify="left",
        ).grid(row=0, column=0, padx=20, pady=20, sticky="nw")
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
'''


def _template_notes(plugin_id: str, name: str, author: str, description: str) -> str:
    storage_hint = f"app.plugin_data_dir(PLUGIN['id'])"
    return f'''"""{name} — заметки с сохранением в папку плагина."""
from __future__ import annotations

import json
from pathlib import Path

import customtkinter as ctk

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["desktop"],
}}

_NOTES_FILE = "notes.json"


def register(app) -> None:
    data_dir = app.plugin_data_dir(PLUGIN["id"])

    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        path = data_dir / _NOTES_FILE

        def load_text() -> str:
            try:
                if path.exists():
                    data = json.loads(path.read_text(encoding="utf-8"))
                    return str(data.get("text") or "")
            except (OSError, json.JSONDecodeError):
                pass
            return ""

        def save_text() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({{"text": box.get("1.0", "end").strip()}}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            application.log("plugin_notes", PLUGIN["id"])

        box = ctk.CTkTextbox(frame, font=ctk.CTkFont(size=13))
        box.grid(row=1, column=0, sticky="nsew", padx=12, pady=8)
        box.insert("1.0", load_text())
        ctk.CTkButton(frame, text="Сохранить", command=save_text).grid(row=0, column=0, padx=12, pady=8, sticky="w")
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
'''


def _template_webhook(plugin_id: str, name: str, author: str, description: str) -> str:
    return f'''"""{name} — отправка текста в Discord webhook."""
from __future__ import annotations

import customtkinter as ctk
import requests

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["desktop"],
    "settings": {{
        "webhook_url": "",
    }},
}}

def register(app) -> None:
    cfg = app.plugin_config(PLUGIN["id"])
    url = str(cfg.get("webhook_url") or "")

    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        hook = ctk.CTkEntry(frame, width=420, placeholder_text="https://discord.com/api/webhooks/...")
        hook.insert(0, url)
        hook.grid(row=0, column=0, padx=12, pady=8, sticky="ew")
        msg = ctk.CTkTextbox(frame, height=120)
        msg.grid(row=1, column=0, padx=12, pady=8, sticky="ew")
        status = ctk.CTkLabel(frame, text="")
        status.grid(row=2, column=0, padx=12, pady=4, sticky="w")

        def send() -> None:
            target = hook.get().strip()
            if not target:
                status.configure(text="Укажите URL webhook")
                return
            application.set_plugin_config(PLUGIN["id"], {{"webhook_url": target}})
            text = msg.get("1.0", "end").strip()
            if not text:
                status.configure(text="Введите сообщение")
                return
            try:
                requests.post(target, json={{"content": text[:1900]}}, timeout=15).raise_for_status()
                status.configure(text="Отправлено")
                application.log("plugin_webhook", PLUGIN["id"])
            except requests.RequestException as exc:
                status.configure(text=f"Ошибка: {{exc}}")

        ctk.CTkButton(frame, text="Отправить", command=send).grid(row=3, column=0, padx=12, pady=8, sticky="w")
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
'''


def _template_android_tab(plugin_id: str, name: str, author: str, description: str) -> str:
    return f'''"""{name} — экран Kivy для Android."""
from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["android"],
}}


def register(app) -> None:
    def build_screen():
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.add_widget(Label(text="{name}", size_hint_y=None, height=dp(36)))
        root.add_widget(Label(text="Плагин Android. Измените plugin.py.", size_hint_y=None, height=dp(48)))
        root.add_widget(Button(text="В общий чат", size_hint_y=None, height=dp(44), on_press=lambda *_: app.show_main()))
        return root

    app.register_plugin_screen(PLUGIN["id"], PLUGIN["name"], build_screen)
'''


def _template_cross(plugin_id: str, name: str, author: str, description: str) -> str:
    return f'''"""{name} — один id, разная реализация desktop / android."""
from __future__ import annotations

import sys

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["desktop", "android"],
}}


def register(app) -> None:
    if sys.platform == "android":
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.label import Label

        def build_screen():
            box = BoxLayout(orientation="vertical", padding=dp(12))
            box.add_widget(Label(text=f"{{PLUGIN['name']}} (Android)"))
            return box

        app.register_plugin_screen(PLUGIN["id"], PLUGIN["name"], build_screen)
        return

    import customtkinter as ctk

    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        ctk.CTkLabel(frame, text=f"{{PLUGIN['name']}} (Desktop)").pack(padx=20, pady=20)
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
'''


def _template_theme(plugin_id: str, name: str, author: str, description: str) -> str:
    return f'''"""{name} — кастомная тема MSS Client."""
from __future__ import annotations

PLUGIN = {{
    "id": "{plugin_id}",
    "name": "{name}",
    "version": "1.0.0",
    "author": "{author}",
    "description": "{description}",
    "platforms": ["desktop"],
}}

THEME = {{
    "id": "{plugin_id}_theme",
    "name": "{name}",
    "mode": "dark",
    "color": "blue",
    "tree_bg": "#1a1b26",
    "tree_fg": "#c0caf5",
    "tree_head": "#24283b",
    "tree_sel": "#7aa2f7",
    "ctk_theme_file": "theme.json",
}}


def register(app) -> None:
    app.register_plugin_theme(
        THEME["id"],
        THEME["name"],
        THEME,
        plugin_id=PLUGIN["id"],
        source_dir=__import__("pathlib").Path(__file__).resolve().parent,
    )
'''


_TEMPLATE_BUILDERS = {
    "tab": _template_tab,
    "notes": _template_notes,
    "webhook": _template_webhook,
    "android_tab": _template_android_tab,
    "cross_tab": _template_cross,
    "theme": _template_theme,
}


def render_plugin_template(
    template: str,
    plugin_id: str,
    name: str,
    author: str = "",
    description: str = "",
) -> str:
    builder = _TEMPLATE_BUILDERS.get(template) or _TEMPLATE_BUILDERS["tab"]
    safe_name = name.replace('"', "'")
    safe_author = author.replace('"', "'")
    safe_desc = description.replace('"', "'")
    return builder(sanitize_plugin_id(plugin_id), safe_name, safe_author, safe_desc)


def create_plugin_scaffold(
    base_dir: Path,
    template: str,
    plugin_id: str,
    name: str,
    author: str = "",
    description: str = "",
    target: Platform | Literal["both"] = "desktop",
) -> Path:
    """Create plugin folder with plugin.py and README. Returns plugin directory."""
    pid = sanitize_plugin_id(plugin_id)
    tpl = PLUGIN_TEMPLATES.get(template, PLUGIN_TEMPLATES["tab"])
    platforms = tpl["platforms"]
    if target == "desktop":
        platforms = [p for p in platforms if p == "desktop"] or ["desktop"]
    elif target == "android":
        platforms = [p for p in platforms if p == "android"] or ["android"]

    if target == "android" or (target == "both" and template in ("android_tab",)):
        root = base_dir / "android" / "plugins" if (base_dir / "android").is_dir() else base_dir / "plugins"
    else:
        root = base_dir / "plugins"

    dest = root / pid
    if dest.exists():
        raise FileExistsError(str(dest))
    dest.mkdir(parents=True)
    code = render_plugin_template(template, pid, name, author, description)
    if target != "both":
        code = code.replace(
            '"platforms": ["desktop", "android"]',
            f'"platforms": {platforms!r}',
        )
        for old in ('["desktop"]', '["android"]', '["desktop", "android"]'):
            if old != repr(platforms):
                code = code.replace(f'"platforms": {old}', f'"platforms": {platforms!r}', 1)
    (dest / "plugin.py").write_text(code, encoding="utf-8")
    readme = (
        f"# {name}\n\n"
        f"ID: `{pid}`\n\n"
        f"Платформы: {', '.join(platforms)}\n\n"
        "Перезапустите MSS Client после изменений.\n"
    )
    (dest / "README.md").write_text(readme, encoding="utf-8")
    return dest
