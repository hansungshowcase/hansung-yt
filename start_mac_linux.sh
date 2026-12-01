#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "============================================================"
echo "  한성쇼케이스 유튜브 자동화 웹앱 (macOS / Linux 원클릭 실행)"
echo "============================================================"

PY_BIN="${PYTHON_BIN:-$(command -v python3 || command -v python || true)}"
if [ -z "$PY_BIN" ]; then
  echo "[오류] python3 (3.10 이상)가 필요합니다. 먼저 설치해 주세요."
  exit 1
fi

# 가상환경 자동 생성 및 패키지 설치
if [ ! -d ".venv" ]; then
  echo "[설치] .venv 가상환경을 생성합니다..."
  "$PY_BIN" -m venv .venv
fi
source .venv/bin/activate

python -c "import PIL, numpy" >/dev/null 2>&1 || {
  echo "[설치] requirements.txt 패키지를 설치합니다..."
  pip install -q -r requirements.txt
}

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[안내] ffmpeg가 설치되어 있지 않습니다. 영상 편집 기능을 쓰려면 설치해 주세요:"
  echo "       macOS: brew install ffmpeg   |   Ubuntu: sudo apt install ffmpeg"
fi

if [ ! -f ".env" ]; then
  echo "[안내] .env 파일이 없습니다. API 키 설정이 필요하면 .env.example 을 .env 로 복사해 입력해 주세요."
fi

PORT="${HANSUNG_PORT:-47870}"
echo "[시작] 웹앱 서버를 기동합니다: http://127.0.0.1:${PORT}/hansung"
python -X utf8 webapp/ensure_server.py

URL="http://127.0.0.1:${PORT}/hansung"
if command -v open >/dev/null 2>&1; then
  open "$URL" || true
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 || true
fi
echo "[완료] 접속 주소: $URL"
