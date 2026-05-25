@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt -q
if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)
python main.py
if errorlevel 1 (
    echo Application exited with an error. See message above.
    pause
    exit /b 1
)
