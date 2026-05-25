# MSS Client Android

Отдельная Android-версия чата на Kivy. Она совместима с desktop-чатом через тот же `ntfy.sh` topic, поддерживает общий чат, ЛС по ID и список ЛС-собеседников.

Текущая Android-версия минимальная: текстовый чат и ЛС. Desktop-отправка фото/видео уже есть, Android-медиа лучше добавлять отдельным шагом через Android file picker.

## Запуск на ПК для проверки

```bash
cd android
python -m pip install kivy requests
python main.py
```

## Сборка APK

Buildozer удобнее запускать в Linux или WSL2:

```bash
cd /mnt/c/Users/Bananchik/MinecraftServersScanner/android
python3 -m pip install --user buildozer
buildozer android debug
```

APK появится в папке:

```text
android/bin/
```

Для установки на телефон с включённой отладкой по USB:

```bash
buildozer android deploy run logcat
```
