@echo off
chcp 65001 > nul
title 반짝반짝홈케어 PC 작업실 v2
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 v2
echo   대전·세종 에어컨·냉난방기 분해세척 '반짝반짝홈케어'
echo ==================================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo 파이썬이 없습니다. [설치하기.bat]을 먼저 실행해 주세요.
    pause
    exit /b
)

if not exist ".venv" (
    echo 처음 실행입니다. [설치하기.bat]을 먼저 실행해 주세요.
    pause
    exit /b
)

call .venv\Scripts\activate.bat
if %errorlevel% neq 0 (
    echo 설치 공간(.venv)을 열지 못했습니다. [설치하기.bat]을 다시 실행해 주세요.
    pause
    exit /b
)

echo 대시보드를 엽니다: http://127.0.0.1:8787
echo (이 창을 닫으면 프로그램이 꺼집니다. 24시간 돌리려면 창을 그대로 두세요.)
echo.

rem 서버가 뜬 뒤에 브라우저를 엽니다 (3초 대기)
start "" /min cmd /c "timeout /t 3 >nul && start http://127.0.0.1:8787"
python server.py

echo.
echo 프로그램이 멈췄습니다. 위에 빨간 오류가 있으면 화면을 캡처해서 보내 주세요.
echo 로그 폴더: %%LOCALAPPDATA%%\BanjjakPcWorker\logs
pause
