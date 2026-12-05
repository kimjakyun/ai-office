@echo off
chcp 65001 > nul
title AI Office PC Worker - 24H Auto Factory
cd /d "%~dp0"

echo ==================================================
echo   AI Office PC Worker (24H Auto Factory)
echo ==================================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [1/4] Installing Python 3.11...
    winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
    echo Please close this window and double-click again after Python installation finishes.
    pause
    exit /b
)

where ffmpeg >nul 2>&1
if %errorlevel% neq 0 (
    echo [2/4] Installing FFmpeg...
    winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
)

if not exist ".venv" (
    echo [3/4] Creating virtual environment and installing packages...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    playwright install chromium
) else (
    call .venv\Scripts\activate.bat
)

echo [4/4] Starting AI Office PC Worker on http://127.0.0.1:8787 ...
start "" "http://127.0.0.1:8787"
python server.py
pause
