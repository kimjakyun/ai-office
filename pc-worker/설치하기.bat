@echo off
chcp 65001 > nul
title 반짝반짝홈케어 PC 작업실 - 설치
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 v2 - 설치
echo ==================================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [1/4] 파이썬이 없습니다. 자동 설치를 시작합니다...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo.
    echo 설치가 끝나면 이 창을 닫고 [설치하기.bat]를 다시 더블클릭해 주세요.
    pause
    exit /b
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if %errorlevel% neq 0 (
    echo 파이썬 3.10 이상이 필요합니다. python.org 에서 3.12를 설치한 뒤 다시 실행해 주세요.
    pause
    exit /b
)

if not exist ".venv" (
    echo [2/4] 전용 공간(.venv)을 만듭니다...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo .venv 생성에 실패했습니다. 파이썬 설치 상태를 확인해 주세요.
        pause
        exit /b
    )
)

call .venv\Scripts\activate.bat

echo [3/4] 필요한 프로그램을 내려받습니다 (2~4분)...
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo.
    echo 패키지 설치에 실패했습니다.
    echo  - 인터넷 연결을 확인해 주세요.
    echo  - 회사/학교 네트워크라면 잠시 다른 와이파이로 바꿔 보세요.
    pause
    exit /b
)

echo 크롬 자동화 엔진을 내려받습니다...
playwright install chromium
if %errorlevel% neq 0 (
    echo.
    echo 크롬 엔진 설치에 실패했습니다. 다시 한 번 실행해 보시고,
    echo 계속 실패하면 화면을 캡처해서 보내 주세요.
    pause
    exit /b
)

where ffmpeg >nul 2>&1
if %errorlevel% neq 0 (
    echo [4/4] 영상용 FFmpeg가 없습니다. 자동 설치를 시도합니다...
    winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
    echo FFmpeg 설치는 새 창을 열고 진행될 수 있습니다. 끝나면 이 창을 닫아도 됩니다.
)

echo.
echo ==================================================
echo  설치 완료!
echo  이제 [시작하기.bat]을 더블클릭하세요.
echo ==================================================
pause
