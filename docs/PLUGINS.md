# Полная документация по плагинам MSS Client

## На каком языке пишутся плагины?

**Python 3** (рекомендуется 3.10+).

### Почему не Lua?

Lua можно встроить (например `lupa`), но для MSS Client это **не даёт выгоды**:

- UI уже на Python (CustomTkinter / Kivy), плагины тоже на Python — второй язык усложняет код и отладку.
- **EXE (PyInstaller)** и **APK (Buildozer)** пришлось бы тащить отдельную Lua VM → размер, ошибки сборки, антивирусы.
- Оптимизация делается в Python: потоки, меньше перерисовки UI, debounce, инкрементальные обновления — без Lua.

Если нужна «логика без пересборки exe» — это как раз **плагины на Python** в `%APPDATA%/MSS Client/plugins/`.

| Платформа | UI-библиотека | Файл |
|-----------|---------------|------|
| **ПК** (Windows / Linux / macOS) | [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | `plugin.py` в папке плагина |
| **Android** (APK) | [Kivy](https://kivy.org/) | тот же `plugin.py` или отдельная папка в `android/plugins/` |

Других языков (C#, Java, JavaScript) нет — только Python. Можно подключать свои pip-пакеты, если они работают на целевой платформе.

---

## Содержание

1. [Как это работает](#как-это-работает)
2. [Структура плагина](#структура-плагина)
3. [Метаданные PLUGIN](#метаданные-plugin)
4. [Функция register](#функция-register)
5. [API для ПК (desktop)](#api-для-пк-desktop)
6. [API для Android](#api-для-android)
7. [Кросс-платформенный плагин](#кросс-платформенный-плагин)
8. [Создание плагина вручную](#создание-плагина-вручную)
9. [Мастер в приложении](#мастер-в-приложении)
10. [Шаблоны](#шаблоны)
11. [Данные и настройки плагина](#данные-и-настройки-плагина)
12. [Сборка в EXE](#сборка-в-exe)
13. [Сборка Android APK](#сборка-android-apk)
14. [Безопасность](#безопасность)
15. [Отладка](#отладка)
16. [Частые ошибки](#частые-ошибки)
17. [Примеры в проекте](#примеры-в-проекте)

---

## Как это работает

1. При старте приложение сканирует папки `plugins/`.
2. В каждой подпапке ищется файл **`plugin.py`**.
3. Читается словарь **`PLUGIN`** (метаданные).
4. Проверяется поле **`platforms`** — подходит ли плагин для текущей ОС.
5. Вызывается функция **`register(app)`** — плагин регистрирует вкладку, экран и т.д.
6. Если `register()` падает с ошибкой, в журнал пишется `plugin_fail`, **приложение не закрывается**.

Горячей перезагрузки нет — после изменений нужен **перезапуск** (или пересборка APK).

---

## Структура плагина

```
my_plugin/
  plugin.py       # обязательно
  README.md       # по желанию
  icon.png        # по желанию (если сами используете в UI)
```

**ID папки** желательно совпадает с `PLUGIN["id"]` (латиница, цифры, `_`).

---

## Метаданные PLUGIN

Обязательный словарь в `plugin.py`:

```python
PLUGIN = {
    "id": "my_plugin",           # уникальный идентификатор (латиница)
    "name": "Мой плагин",        # название в меню
    "version": "1.0.0",
    "author": "Ваше имя",
    "description": "Краткое описание",
    "platforms": ["desktop"],    # см. ниже
}
```

### Поле `platforms`

| Значение | Где загружается |
|----------|-----------------|
| `["desktop"]` | только ПК-версия |
| `["android"]` | только Android APK |
| `["desktop", "android"]` | обе версии (часто с `if sys.platform == "android"` в коде) |

Если **`platforms` не указано** — плагин считается **универсальным** (и на ПК, и на Android).

---

## Функция register

```python
def register(app):
    """Вызывается один раз при старте. app — хост приложения."""
    ...
```

Здесь вы:

- добавляете вкладку (`register_plugin_page` на ПК);
- добавляете экран Kivy (`register_plugin_screen` на Android);
- читаете `app.config` или свои файлы в `app.plugin_data_dir(...)`.

---

## API для ПК (desktop)

Объект `app` — это главное окно `MinecraftToolkitApp`.

### Навигация и UI

| Метод / свойство | Описание |
|------------------|----------|
| `app.platform` | Всегда `"desktop"` |
| `app.config` | Общий `config.json` (dict) |
| `app.tr("key")` | Перевод RU/EN |
| `app.show_page("scanner")` | Встроенные страницы: `scanner`, `downloader`, `analyzer`, `utilities`, `useless`, `settings` |
| `app.log("action", "detail")` | Запись в «Последние действия» |
| `app.register_plugin_page(id, name, factory, nav_key=None)` | Новая вкладка в боковом меню |
| `app.register_plugin_theme(id, name, spec, ...)` | Кастомная тема в настройках |

**factory** — функция `factory(master, application) -> ctk.CTkFrame`:

```python
def register(app):
    def build(master, application):
        frame = ctk.CTkFrame(master, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(frame, text="Привет!").grid(row=0, column=0, padx=20, pady=20)
        return frame

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
```

### Данные плагина

| Метод | Описание |
|-------|----------|
| `app.plugin_data_dir(plugin_id)` | `%APPDATA%/MSS Client/plugin_data/<id>/` (создаётся автоматически) |
| `app.plugin_config(plugin_id)` | dict из `config.json` внутри папки плагина |
| `app.set_plugin_config(plugin_id, {"key": "value"})` | Сохранить настройки плагина |

### Прочее

| Метод | Описание |
|-------|----------|
| `app.register_plugin_action(plugin_id, label, callback)` | Зарезервировано под будущие кнопки действий |
| `app.cache` | База кэша приложения |
| `app.lang` | `"ru"` или `"en"` |

### Зависимости на ПК

Используйте то, что уже есть в проекте: `customtkinter`, `requests`, `Pillow`, `mcstatus` и т.д.  
Свои пакеты: `pip install ...` — пользователь должен установить их в то же окружение, откуда запускается MSS Client.

---

## API для Android

Объект `app` — `AndroidPluginApp` (обёртка в `android/plugin_host.py`).

| Метод | Описание |
|-------|----------|
| `app.platform` | `"android"` |
| `app.register_plugin_screen(id, title, factory)` | Новый экран; `factory()` → корневой виджет Kivy |
| `app.show_main()` | Вернуться к экрану чата |
| `app.show_screen(id)` | Открыть экран плагина |
| `app.plugin_data_dir(plugin_id)` | Папка данных на устройстве |
| `app.log(action, detail)` | Заглушка (можно расширить позже) |

Пример:

```python
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.metrics import dp

PLUGIN = {
    "id": "my_android",
    "name": "Мой экран",
    "version": "1.0.0",
    "platforms": ["android"],
}


def register(app):
    def build_screen():
        box = BoxLayout(orientation="vertical", padding=dp(12))
        box.add_widget(Label(text="Привет, Android!"))
        return box

    app.register_plugin_screen(PLUGIN["id"], PLUGIN["name"], build_screen)
```

Плагины Android лежат в **`android/plugins/`** (вшиваются в APK через `buildozer.spec`).

---

## Кросс-платформенный плагин

Один `plugin.py` с разными ветками:

```python
import sys

PLUGIN = {
    "id": "cross_demo",
    "name": "Кросс-демо",
    "version": "1.0.0",
    "platforms": ["desktop", "android"],
}


def register(app):
    if sys.platform == "android":
        from kivy.uix.label import Label
        from kivy.uix.boxlayout import BoxLayout

        def build_screen():
            b = BoxLayout(orientation="vertical")
            b.add_widget(Label(text="Android"))
            return b

        app.register_plugin_screen(PLUGIN["id"], PLUGIN["name"], build_screen)
        return

    import customtkinter as ctk

    def build(master, application):
        f = ctk.CTkFrame(master, fg_color="transparent")
        ctk.CTkLabel(f, text="Desktop").pack(padx=20, pady=20)
        return f

    app.register_plugin_page(PLUGIN["id"], PLUGIN["name"], build)
```

---

## Создание плагина вручную

### ПК

1. Создайте папку  
   `%APPDATA%\MSS Client\plugins\my_plugin\`  
   или скопируйте `plugins/example_tab` в проекте.
2. Создайте `plugin.py` с `PLUGIN` и `register`.
3. Перезапустите MSS Client.

### Android

1. Создайте `android/plugins/my_plugin/plugin.py`.
2. Укажите `"platforms": ["android"]`.
3. Пересоберите APK: `buildozer android debug` из папки `android/`.

---

## Мастер в приложении

**Настройки → Плагины → Создать плагин**

| Шаблон | Платформа | Что делает |
|--------|-----------|------------|
| Вкладка (CustomTkinter) | ПК | Пустая вкладка |
| Заметки с сохранением | ПК | Текст в `plugin_data` |
| Discord webhook | ПК | Отправка в webhook |
| Кастомная тема | ПК | `THEME` + `register_plugin_theme` |
| Экран Android (Kivy) | Android | Отдельный экран |
| Кросс-платформа | Обе | Заготовка с `sys.platform` |

После создания **перезапустите** приложение.

---

## Шаблоны

Исходники шаблонов генерируются в `core/plugins.py` (`PLUGIN_TEMPLATES`, `create_plugin_scaffold`).  
Мастер копирует готовый код — можно править вручную.

---

## Данные и настройки плагина

| Путь (ПК) | Назначение |
|-------------|------------|
| `%APPDATA%\MSS Client\plugins\<id>\` | Сам плагин (если положили сюда) |
| `%APPDATA%\MSS Client\plugin_data\<id>\` | Данные через `plugin_data_dir()` |
| `plugin_data/<id>/config.json` | Настройки через `plugin_config()` / `set_plugin_config()` |

Не пишите в `config.json` приложения напрямую без согласования — лучше свой `config.json` в `plugin_data`.

---

## Сборка в EXE

- Исправления и плагины попадают в exe при пересборке PyInstaller.
- Встроенные плагины из `plugins/` нужно добавить в spec:  
  `--add-data "plugins;plugins"`.
- Пользовательские плагины: `%APPDATA%\MSS Client\plugins\`.
- Плагин = полный Python: осторожно с незнакомым кодом.

Сборка: `.\build_release.ps1` → `release\MSS Client\MSS Client.exe`.

---

## Сборка Android APK

```bash
cd android
buildozer android debug
```

В `buildozer.spec` указано:

- `source.include_dirs = plugins,../core`
- модуль `core.plugins` используется загрузчиком.

Свои плагины кладите в **`android/plugins/`** перед сборкой.

---

## Безопасность

- Плагин выполняется с **теми же правами**, что и приложение (файлы, сеть, микрофон).
- Ставьте только **доверенный** код.
- Не храните пароли в открытом виде в `plugin.py`.
- Для EXE/APK распространяйте плагины отдельно, если не доверяете автору.

---

## Отладка

### ПК

```bash
cd C:\Users\Bananchik\MinecraftServersScanner
python main.py
```

Ошибки — в консоли. Успешная загрузка — новая вкладка в меню. Ошибка — запись `plugin_fail` в боковом журнале.

### Android

```bash
cd android
buildozer android debug deploy run logcat
```

Ищите traceback Python в logcat.

### Чеклист

- [ ] Есть `plugin.py`?
- [ ] Есть `PLUGIN` с `id`?
- [ ] `platforms` совпадает с платформой?
- [ ] Есть `def register(app):`?
- [ ] ID уникален?
- [ ] Перезапуск после изменений?

---

## Частые ошибки

| Проблема | Решение |
|----------|---------|
| Вкладка не появилась | Проверьте `platforms`, консоль, журнал `plugin_fail` |
| `register()` падает | Запуск через `python main.py`, смотрите traceback |
| Дубликат id | Два плагина с одним `id` — второй игнорируется |
| Нет customtkinter у пользователя | На ПК CTk встроен в приложение; отдельно не нужен |
| Android не видит плагин | Плагин в `android/plugins/`, пересоберите APK |
| Импорт не найден в exe | Добавьте `--hidden-import` в PyInstaller |

---

## Примеры в проекте

| Путь | Платформа |
|------|-----------|
| `plugins/example_tab/` | ПК, вкладка CustomTkinter |
| `android/plugins/example_android/` | Android, экран Kivy |

---

## Идеи для плагинов

- Панель заметок / TODO  
- Сканер серверов через свой API  
- Интеграция Discord / Telegram  
- Статистика скачанных модов  
- Кастомные фильтры в сканере  
- Темы оформления  

---

## Краткая шпаргалка

```python
# Язык: Python 3
# ПК: customtkinter + register_plugin_page
# Android: kivy + register_plugin_screen
# Обязательно: PLUGIN = {...} и def register(app):

PLUGIN = {"id": "x", "name": "X", "version": "1.0.0", "platforms": ["desktop"]}

def register(app):
    ...
```

Вопросы по API — смотрите исходники `ui/app.py`, `core/plugins.py`, `android/plugin_host.py`.
