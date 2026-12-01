@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ====================================================================
echo   한성쇼케이스 유튜브 렌더 전용 PC 원클릭 실행 (사내망 원격 접속 지원)
echo ====================================================================

:: 1. Python 탐색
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
    echo        https://www.python.org/downloads/ 에서 설치 후 다시 실행해 주세요.
    pause
    exit /b 1
)
echo [OK] Python: %PY_CMD%

:: 2. 필수 패키지 점검 및 자동 설치
%PY_CMD% -c "import PIL, numpy" >nul 2>&1
if errorlevel 1 (
    echo [설치] 필수 Python 패키지(requirements.txt)를 설치합니다...
    %PY_CMD% -m pip install --upgrade pip -q
    %PY_CMD% -m pip install -r requirements.txt
)

:: 3. FFmpeg 점검 (없으면 winget 안내)
where ffmpeg >nul 2>&1
if errorlevel 1 (
    powershell -NoProfile -Command "if (Get-ChildItem -Path \"$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Gyan.FFmpeg*\" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >nul 2>&1
    if errorlevel 1 (
        echo [안내] ffmpeg가 설치되어 있지 않습니다. 영상 렌더를 위해 아래 명령으로 설치하세요:
        echo        winget install Gyan.FFmpeg
    ) else (
        echo [OK] WinGet FFmpeg 자동 감지 완료
    )
) else (
    echo [OK] FFmpeg 감지 완료
)

:: 4. .env 파일 준비 및 HANSUNG_HOST=0.0.0.0 설정
set "HANSUNG_HOST=0.0.0.0"
if "%HANSUNG_PORT%"=="" set "HANSUNG_PORT=47870"

if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul
        powershell -NoProfile -Command "(Get-Content -Raw -Encoding UTF8 '.env') -replace '(?m)^HANSUNG_HOST=.*$','HANSUNG_HOST=0.0.0.0' | Set-Content -Encoding UTF8 '.env'"
        echo [안내] .env 파일을 자동 생성했습니다. API 키(Gemini/HeyGen/YouTube 등)를 .env 에 입력해 주세요.
    )
) else (
    powershell -NoProfile -Command "$c = Get-Content -Raw -Encoding UTF8 '.env'; if ($c -match '(?m)^HANSUNG_HOST=') { $c = $c -replace '(?m)^HANSUNG_HOST=.*$','HANSUNG_HOST=0.0.0.0' } else { $c = $c.TrimEnd() + \"`r`nHANSUNG_HOST=0.0.0.0`r`n\" }; Set-Content -Encoding UTF8 '.env' $c"
)

:: 5. Windows 방화벽 인바운드 규칙(TCP 47870) 확인 및 자동 등록 (최초 1회만 관리자 권한 요청)
powershell -NoProfile -Command "if (Get-NetFirewallRule -DisplayName 'Hansung YT WebApp %HANSUNG_PORT%' -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >nul 2>&1
if errorlevel 1 (
    echo [방화벽] 다른 PC 접속을 위해 TCP %HANSUNG_PORT% 포트 방화벽 규칙을 등록합니다... (관리자 승인 창이 뜨면 '예' 클릭)
    powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile -Command \"New-NetFirewallRule -DisplayName ''Hansung YT WebApp %HANSUNG_PORT%'' -Direction Inbound -Protocol TCP -LocalPort %HANSUNG_PORT% -Action Allow\"'"
) else (
    echo [OK] 방화벽 TCP %HANSUNG_PORT% 이미 허용됨
)

:: 6. 기존 127.0.0.1 바인딩 서버가 있으면 재기동해 0.0.0.0 으로 즉시 전환
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort %HANSUNG_PORT% -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalAddress -eq '127.0.0.1' }; if ($c) { $c.OwningProcess | Sort-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }" >nul 2>&1

echo [시작] 렌더 전용 PC 서버를 기동합니다 (0.0.0.0:%HANSUNG_PORT%) ...
%PY_CMD% -X utf8 webapp\ensure_server.py

:: 7. 위 PC / 모바일에서 접속할 사내망 IP 주소 출력
echo.
echo ====================================================================
echo   [실행 완료] 아래 주소로 위 PC(로직남 편집 PC)나 폰에서 접속하세요!
echo ====================================================================
for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -ExpandProperty IPAddress -Unique"`) do (
    echo   ▶ 원격 접속 주소 : http://%%I:%HANSUNG_PORT%/hansung
)
echo   ▶ 이 PC 로컬 주소: http://127.0.0.1:%HANSUNG_PORT%/hansung
echo ====================================================================
echo.
start "" "http://127.0.0.1:%HANSUNG_PORT%/hansung"
pause
endlocal
