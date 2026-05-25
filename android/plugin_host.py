"""Android plugin loader (Kivy screens)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
_parent = ROOT.parent
for p in (ROOT, _parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from core.plugins import discover_plugins, register_all  # noqa: E402


class AndroidPluginApp:
    """Minimal host API exposed to android/plugins/*/plugin.py."""

    def __init__(self, main_screen_factory: Callable[[], Any]) -> None:
        self._main_factory = main_screen_factory
        self._screens: dict[str, tuple[str, Callable[[], Any]]] = {}
        self._loaded: list = []
        self._plugin_configs: dict[str, dict] = {}

    def register_plugin_screen(self, key: str, title: str, factory: Callable[[], Any]) -> None:
        if key in self._screens:
            return
        self._screens[key] = (title, factory)

    def show_main(self) -> None:
        from kivy.app import App

        app = App.get_running_app()
        if app and hasattr(app, "show_screen"):
            app.show_screen("main")

    def show_screen(self, key: str) -> None:
        from kivy.app import App

        app = App.get_running_app()
        if app and hasattr(app, "show_screen"):
            app.show_screen(key)

    @property
    def platform(self) -> str:
        return "android"

    def plugin_data_dir(self, plugin_id: str) -> Path:
        from app_paths import app_data_dir

        path = app_data_dir() / "plugin_data" / plugin_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def log(self, action: str, detail: str = "") -> None:
        pass

    def build_root_with_plugins(self) -> Any:
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.screenmanager import Screen, ScreenManager

        sm = ScreenManager()
        main = Screen(name="main")
        main.add_widget(self._main_factory())
        sm.add_widget(main)

        nav_h = dp(48) if self._screens else 0
        for key, (title, factory) in self._screens.items():
            screen = Screen(name=key)
            wrapper = BoxLayout(orientation="vertical")
            if nav_h:
                top = BoxLayout(size_hint_y=None, height=nav_h, spacing=dp(6), padding=(dp(8), dp(4)))
                top.add_widget(
                    Button(
                        text="← Чат",
                        size_hint_x=None,
                        width=dp(100),
                        on_press=lambda *_: self.show_main(),
                    )
                )
                top.add_widget(Button(text=title, disabled=True))
                wrapper.add_widget(top)
            wrapper.add_widget(factory())
            screen.add_widget(wrapper)
            sm.add_widget(screen)

        if self._screens:
            bar = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(44),
                spacing=dp(6),
                padding=(dp(8), dp(4)),
            )
            bar.add_widget(
                Button(text="Чат", size_hint_x=None, width=dp(90), on_press=lambda *_: self.show_screen("main"))
            )
            for key, (title, _) in self._screens.items():
                bar.add_widget(
                    Button(
                        text=title[:14],
                        on_press=lambda _b, k=key: self.show_screen(k),
                    )
                )
            outer = BoxLayout(orientation="vertical")
            outer.add_widget(bar)
            outer.add_widget(sm)
            self._screen_manager = sm
            return outer

        self._screen_manager = sm
        return sm

    def load_plugins(self, data_dir: Path) -> list:
        extra = [ROOT / "plugins"]
        self._loaded = register_all(
            self,
            data_dir,
            platform="android",  # type: ignore[arg-type]
            extra_dirs=extra,
        )
        return self._loaded


def load_android_plugins(data_dir: Path, main_factory: Callable[[], Any]) -> AndroidPluginApp:
    host = AndroidPluginApp(main_factory)
    host.load_plugins(data_dir)
    return host
