@echo off
setlocal
chcp 65001 >nul
title 반짝반짝홈케어 PC 작업실 - 업데이트
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 - 업데이트
echo   설정 data 로그 브라우저 로그인은 그대로 둡니다.
echo ==================================================
echo.

if not exist "tools\self_update.py" goto :no_tool

set PY_CMD=
if exist ".venv\Scripts\python.exe" set PY_CMD=.venv\Scripts\python.exe
if defined PY_CMD goto :run

py -3 -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" >nul 2>&1
if not errorlevel 1 set PY_CMD=py -3
if defined PY_CMD goto :run

python -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 else 1)" >nul 2>&1
if not errorlevel 1 set PY_CMD=python
if defined PY_CMD goto :run
goto :no_python

:run
%PY_CMD% tools\self_update.py
echo.
pause
exit /b 0

:no_tool
echo [tools\self_update.py] 가 없습니다.
echo pc-worker.zip 을 새로 받아 압축을 풀어 주세요.
pause
exit /b 1

:no_python
echo 파이썬을 찾지 못했습니다. [설치하기.bat]을 먼저 실행해 주세요.
pause
exit /b 1
