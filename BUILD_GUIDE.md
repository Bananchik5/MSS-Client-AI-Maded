# Сборка MSS Client

## Windows EXE

Открой PowerShell:

```powershell
cd C:\Users\Bananchik\MinecraftServersScanner
powershell -ExecutionPolicy Bypass -File .\build_release.ps1
```

Готовый exe будет здесь:

```text
C:\Users\Bananchik\MinecraftServersScanner\release\MSS Client\MSS Client.exe
```

## Android APK

Android-версия лежит отдельно:

```text
C:\Users\Bananchik\MinecraftServersScanner\android
```

Собирать APK удобнее в Linux или WSL2 Ubuntu:

```bash
cd /mnt/c/Users/Bananchik/MinecraftServersScanner/android
python3 -m pip install --user buildozer
buildozer android debug
```

Готовый APK появится в:

```text
C:\Users\Bananchik\MinecraftServersScanner\android\bin
```

Установка на подключённый телефон с USB-отладкой:

```bash
buildozer android deploy run logcat
```

Android-версия сейчас поддерживает общий чат, ЛС по ID и список собеседников. Desktop-версия дополнительно поддерживает отправку фото/видео.
