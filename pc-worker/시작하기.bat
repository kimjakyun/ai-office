@echo off
setlocal
chcp 65001 >nul
title 반짝반짝홈케어 PC 작업실 v2
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 v2
echo   대전 세종 에어컨 냉난방기 분해세척 반짝반짝홈케어
echo ==================================================
echo.

if not exist ".venv\Scripts\python.exe" goto :no_install
goto :run

:run
set PY_CMD=.venv\Scripts\python.exe
call ".venv\Scripts\activate.bat" >nul 2>&1

echo 대시보드를 엽니다 : http://127.0.0.1:8787
echo 이 창을 닫으면 프로그램이 꺼집니다. 24시간 돌리려면 창을 그대로 두세요.
echo.

rem 서버가 뜬 뒤에 브라우저를 엽니다 - 3초 대기
start "" /min cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8787"
%PY_CMD% server.py

echo.
echo 프로그램이 멈췄습니다.
echo 위에 오류가 있으면 화면을 캡처해서 보내 주세요.
echo 로그 폴더 : %%LOCALAPPDATA%%\BanjjakPcWorker\logs
pause
exit /b 0

:no_install
echo [설치하기.bat]을 먼저 한 번 실행해 주세요.
echo 설치 공간 .venv 가 아직 없습니다.
pause
exit /b 1
