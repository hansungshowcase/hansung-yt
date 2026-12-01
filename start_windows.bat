@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ============================================================
echo   한성쇼케이스 유튜브 자동화 웹앱 (어느 Windows PC에서나 실행)
echo ============================================================

:: 1. Python 탐색 (PATH python -> py 런처 -> 사용자 설치 폴더)
set "PY_CMD="
for %%P in (python.exe) do (
    if not "%%~$PATH:P"=="" (
        "%%~$PATH:P" -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
        if !errorlevel! equ 0 set "PY_CMD=%%~$PATH:P"
    )
)
if "%PY_CMD%"=="" (
    where py >nul 2>&1
    if !errorlevel! equ 0 set "PY_CMD=py -3"
)
if "%PY_CMD%"=="" (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%D\python.exe" set "PY_CMD=%%D\python.exe"
    )
)
if "%PY_CMD%"=="" (
    echo [오류] Python 3.10 이상을 찾을 수 없습니다.
    echo https://www.python.org/downloads/ 에서 설치 후 다시 실행해 주세요.
    pause
    exit /b 1
)
echo [OK] Python: %PY_CMD%

:: 2. 필수 Python 패키지 자동 점검 및 설치
%PY_CMD% -c "import PIL, numpy" >nul 2>&1
if errorlevel 1 (
    echo [설치] 필수 패키지(requirements.txt)를 설치합니다...
    %PY_CMD% -m pip install --upgrade pip -q
    %PY_CMD% -m pip install -r requirements.txt
)

:: 3. FFmpeg 설치 여부 안내 (영상 편집 3~8단계에 필요)
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo [안내] PATH에 ffmpeg가 없습니다. 영상 편집 기능을 쓰려면 아래 명령으로 설치하세요:
    echo        winget install Gyan.FFmpeg
)

:: 4. .env 파일 안내
if not exist ".env" (
    echo [안내] .env 파일이 없습니다. API 키를 설정하려면 .env.example 을 .env 로 복사해 입력해 주세요.
)

:: 5. 서버 + 상시 가디언 기동 후 브라우저 열기
echo [시작] 웹앱 서버를 시작합니다 (http://127.0.0.1:47870/hansung) ...
%PY_CMD% -X utf8 webapp\ensure_server.py
start "" "http://127.0.0.1:47870/hansung"
echo [완료] 브라우저가 열리지 않으면 http://127.0.0.1:47870/hansung 으로 접속하세요.
endlocal
