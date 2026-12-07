@echo off
setlocal
chcp 65001 >nul
title 반짝반짝홈케어 PC 작업실 - 설치
cd /d "%~dp0"

echo ==================================================
echo   반짝반짝홈케어 PC 작업실 v2 - 설치
echo ==================================================
echo.

rem ---- 1단계 : 파이썬 3.10 이상 찾기 - py 런처 먼저, 그다음 python ----
set PY_CMD=

py -3 -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 and sys.version_info[1] >= 10 else 1)" >nul 2>&1
if not errorlevel 1 set PY_CMD=py -3
if defined PY_CMD goto :python_ready

rem where python 이 윈도우 스토어 껍데기면 건너뛰고 진짜 경로만 확인합니다
for /f "delims=" %%P in ('where python 2^>nul') do call :find_python "%%P"
if defined PY_CMD goto :python_ready
goto :python_missing

:python_ready
echo 파이썬을 찾았습니다 : %PY_CMD%

rem ---- 2단계 : 전용 공간 .venv ----
if not exist ".venv\Scripts\python.exe" goto :make_venv
.venv\Scripts\python.exe -c "import sys" >nul 2>&1
if errorlevel 1 goto :make_venv
goto :venv_ready

:make_venv
echo [2/4] 전용 공간 .venv 를 만듭니다...
%PY_CMD% -m venv .venv
if errorlevel 1 goto :venv_fail

:venv_ready
set PY_CMD=.venv\Scripts\python.exe
if not exist ".venv\Scripts\python.exe" goto :venv_fail

rem ---- 3단계 : 필요한 프로그램 내려받기 ----
echo [3/4] 필요한 프로그램을 내려받습니다. 2~4분 걸립니다...
%PY_CMD% -m pip install --upgrade pip
%PY_CMD% -m pip install -r requirements.txt
if errorlevel 1 goto :pip_fail

echo 크롬 자동화 엔진을 내려받습니다...
%PY_CMD% -m playwright install chromium
if errorlevel 1 goto :pw_fail

rem ---- 4단계 : FFmpeg ----
where ffmpeg >nul 2>&1
if not errorlevel 1 goto :done
echo [4/4] 영상용 FFmpeg 가 없습니다. 자동 설치를 시도합니다...
where winget >nul 2>&1
if errorlevel 1 goto :ffmpeg_skip
winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
echo FFmpeg 설치는 새 창에서 진행될 수 있습니다. 끝나면 이 창을 닫아도 됩니다.
goto :done

:ffmpeg_skip
echo winget 이 없어 FFmpeg 는 건너뜁니다. 영상 만들 때만 필요한 프로그램입니다.

:done
echo.
echo ==================================================
echo  설치 완료
echo  이제 [시작하기.bat]을 더블클릭하세요.
echo ==================================================
pause
exit /b 0

rem ---- 안내가 필요한 경우 ----
:python_missing
echo [1/4] 파이썬 3.10 이상을 찾지 못했습니다.
where winget >nul 2>&1
if errorlevel 1 goto :python_manual
echo 자동 설치를 시작합니다. 잠시 기다려 주세요...
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo.
echo 설치가 끝나면 이 창을 닫고 [설치하기.bat]를 다시 더블클릭해 주세요.
pause
exit /b 1

:python_manual
echo winget 이 없어 자동 설치를 할 수 없습니다.
echo python.org 에서 파이썬 3.12를 내려받아 설치하실 때
echo 첫 화면의 [Add python.exe to PATH] 를 꼭 체크해 주세요.
echo 설치가 끝나면 이 창을 닫고 [설치하기.bat]를 다시 더블클릭해 주세요.
pause
exit /b 1

:venv_fail
echo [2/4] 전용 공간 .venv 를 만들지 못했습니다.
echo 파이썬 설치 상태를 확인한 뒤 [설치하기.bat]를 다시 실행해 주세요.
pause
exit /b 1

:pip_fail
echo.
echo [3/4] 패키지 설치에 실패했습니다.
echo  - 인터넷 연결을 확인해 주세요.
echo  - 회사나 학교 네트워크라면 잠시 다른 와이파이로 바꿔 보세요.
echo  - 잠시 뒤 [설치하기.bat]를 다시 실행해 주세요.
echo  - 계속 실패하면 폴더 안의 .venv 폴더를 지우고 다시 실행해 주세요.
pause
exit /b 1

:pw_fail
echo.
echo 크롬 엔진 설치에 실패했습니다. 다시 한 번 실행해 보시고,
echo 계속 실패하면 화면을 캡처해서 보내 주세요.
pause
exit /b 1

rem ---- where python 결과를 하나씩 확인 ----
:find_python
if defined PY_CMD goto :eof
echo %~1 | findstr /i /c:"\WindowsApps\python.exe" >nul
if not errorlevel 1 goto :eof
"%~1" -c "import sys; sys.exit(0 if sys.version_info[0] >= 3 and sys.version_info[1] >= 10 else 1)" >nul 2>&1
if not errorlevel 1 set PY_CMD="%~1"
goto :eof
