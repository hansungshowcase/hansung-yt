# 한성쇼케이스 유튜브 자동화 웹앱 (`hansung_yt`)

기획 → 대본·제목·썸네일 생성 → 컨펌 → 유튜브 SEO(설명·챕터 타임라인·메타태그·고정 댓글) 자동 작성 → `@dalbeehq` 스타일 8단계 영상 편집 → 유튜브 업로드까지 한 화면에서 처리하는 크로스플랫폼(Windows · macOS · Linux) 자동화 웹앱입니다.

---

## 어느 PC에서나 3분 만에 실행하기

### 1. 저장소 받기
```bash
git clone https://github.com/hansungshowcase/hansung-yt.git
cd hansung-yt
```

### 2. API 키 설정 (`.env`)
`.env.example`을 복사해 `.env` 파일을 만들고 사용하는 API 키만 입력하세요.
- **Windows**: `copy .env.example .env`
- **macOS / Linux**: `cp .env.example .env`

> Windows에서 기존 `~/.claude/tools/cred.ps1` 자격 증명을 쓰고 있다면 `.env` 없이도 자동으로 기존 키를 읽어옵니다.

### 3. 원클릭 실행
- **Windows**: `start_windows.bat` 더블클릭 (또는 백그라운드 창 없이 실행: `webapp\run_hidden.vbs`)
- **macOS / Linux**:
  ```bash
  chmod +x start_mac_linux.sh
  ./start_mac_linux.sh
  ```

실행 후 브라우저에서 `http://127.0.0.1:47870/hansung` 으로 접속합니다.

---

## 필수/선택 도구
- **Python 3.10+** (필수 — 실행 스크립트가 `requirements.txt`의 `Pillow`, `numpy`, `yt-dlp`를 자동 설치)
- **FFmpeg** (영상 편집 3~8단계에 필요)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Ubuntu/Debian: `sudo apt install ffmpeg`
- **한글 폰트 / BGM / 효과음**: `webapp/fonts/` (Pretendard · GmarketSans) 및 `webapp/assets/` (Mixkit Free License BGM/SFX)에 프로젝트 내부 번들링 완료되어 별도 복사 불필요

## 같은 Wi-Fi / 사내망 다른 PC·모바일에서 접속하기
`.env`에서 아래 한 줄만 변경한 뒤 재실행하면 같은 네트워크의 다른 PC·스마트폰에서도 접속할 수 있습니다:
```env
HANSUNG_HOST=0.0.0.0
```
접속 주소: `http://<실행PC의_내부IP>:47870/hansung`
