@echo off
chcp 65001 > nul
title 반짝반짝홈케어 PC 작업실 - 업데이트
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 - 업데이트
echo   설정·data·로그·브라우저 로그인은 그대로 둡니다.
echo ==================================================
echo.

if not exist "tools\self_update.py" (
    echo [tools\self_update.py] 가 없습니다. pc-worker.zip 을 새로 받아 압축을 풀어 주세요.
    pause
    exit /b
)

set PY=python
if exist ".venv\Scripts\python.exe" set PY=.venv\Scripts\python.exe

"%PY%" tools\self_update.py
echo.
pause
