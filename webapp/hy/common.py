# -*- coding: utf-8 -*-
"""공통: 경로·파이썬·ffmpeg·자격 증명·안전한 파일 쓰기. (logicnam_insta lib/state.py·lib/cred.py 방식 재사용)"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent.parent          # hansung_yt/webapp
ROOT = WEBAPP.parent                                     # hansung_yt
SOURCE = ROOT / "source"
TOOLS = ROOT / "tools"
ASSETS = WEBAPP / "assets"


def _load_dotenv():
    """프로젝트 루트(.env) 및 webapp/.env 를 외부 패키지 없이 자동 로드한다."""
    for env_file in (ROOT / ".env", WEBAPP / ".env"):
        if not env_file.is_file():
            continue
        try:
            for raw in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                ln = raw.strip()
                if not ln or ln.startswith("#"):
                    continue
                if ln.startswith("export "):
                    ln = ln[7:].strip()
                if "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                k = k.strip()
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                if k and k not in os.environ:
                    os.environ[k] = v
        except Exception:
            pass


_load_dotenv()

if os.environ.get("VERCEL"):
    _TMP_BASE = Path("/tmp/hansung_yt")
    EPISODES = _TMP_BASE / "episodes"
    STATE = _TMP_BASE / "state"
    LOGS = _TMP_BASE / "logs"
    UPLOADS = _TMP_BASE / "drive_uploads"
    if not EPISODES.exists() and (ROOT / "episodes").exists():
        shutil.copytree(ROOT / "episodes", EPISODES, dirs_exist_ok=True)
    if not STATE.exists() and (WEBAPP / "state").exists():
        shutil.copytree(WEBAPP / "state", STATE, dirs_exist_ok=True)
    EPISODES.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(parents=True, exist_ok=True)
else:
    EPISODES = ROOT / "episodes"
    STATE = WEBAPP / "state"
    LOGS = WEBAPP / "logs"
    UPLOADS = SOURCE / "drive_uploads"


def _resolve_python() -> str:
    """현재 실행 중인 Python 인터프리터를 기준으로 콘솔용 python 경로를 결정한다(어떤 PC에서도 동작)."""
    exe = sys.executable or shutil.which("python3") or shutil.which("python") or "python"
    if os.name == "nt" and exe.lower().endswith("pythonw.exe"):
        cand = exe[:-11] + "python.exe"
        if os.path.exists(cand):
            return cand
    return exe


def _resolve_ffmpeg_dir() -> str:
    """환경변수 → PATH(shutil.which) → OS별 표준 설치 경로(WinGet/Homebrew 등) 순서로 ffmpeg 폴더를 찾는다."""
    env_dir = (os.environ.get("FFMPEG_DIR") or "").strip()
    if env_dir and Path(env_dir).is_dir():
        return env_dir
    found = shutil.which("ffmpeg")
    if found:
        return str(Path(found).resolve().parent)
    if os.name == "nt":
        winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
        if winget_root.is_dir():
            for exe in sorted(winget_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"), reverse=True):
                return str(exe.parent)
            for exe in sorted(winget_root.glob("Gyan.FFmpeg*/**/ffmpeg.exe"), reverse=True):
                return str(exe.parent)
        for cand in (Path(r"C:\ffmpeg\bin"), Path(r"C:\Program Files\ffmpeg\bin")):
            if (cand / "ffmpeg.exe").is_file():
                return str(cand)
    else:
        for cand in (Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/usr/bin")):
            if (cand / "ffmpeg").is_file():
                return str(cand)
    return ""


def _resolve_dir_candidates(env_key: str, *candidates: Path) -> Path:
    env_v = (os.environ.get(env_key) or "").strip()
    if env_v:
        return Path(env_v)
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


PYTHON = _resolve_python()
FFMPEG_DIR = _resolve_ffmpeg_dir()
CRED_PS1 = Path(os.environ.get("CRED_PS1_PATH") or (Path.home() / ".claude" / "tools" / "cred.ps1"))
HYPERFRAMES = _resolve_dir_candidates(
    "HYPERFRAMES_DIR",
    ROOT / "tools" / "hyperframes",
    ROOT.parent / "logicnam_insta" / "tools" / "hyperframes",
)
FONT_DIR = _resolve_dir_candidates(
    "HANSUNG_FONT_DIR",
    WEBAPP / "fonts",
    ROOT.parent / "logicnam_insta" / "fonts",
)

# 로직남 목소리 (PIPELINE.md '목소리' 절)
VOICE_ID = os.environ.get("HANSUNG_VOICE_ID") or "10fade2c248642a5a0ad06c81408bb89"
TTS_FREE_MODEL = "heygen-voice-1-turbo-free"
TTS_FREE_UNTIL = dt.date(2026, 11, 30)


def env():
    """하위 프로세스용 환경: ffmpeg 를 PATH 앞에, 출력은 UTF-8."""
    e = dict(os.environ)
    if FFMPEG_DIR:
        e["PATH"] = FFMPEG_DIR + os.pathsep + e.get("PATH", "")
    e["PYTHONIOENCODING"] = "utf-8"
    e["PYTHONUTF8"] = "1"
    return e


def ffmpeg():
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    if FFMPEG_DIR:
        p = Path(FFMPEG_DIR) / exe
        if p.exists():
            return str(p)
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe():
    exe = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    if FFMPEG_DIR:
        p = Path(FFMPEG_DIR) / exe
        if p.exists():
            return str(p)
    return shutil.which("ffprobe") or "ffprobe"


def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


def now_ko():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


_CRED_ENV_ALIASES = {
    ("gemini", "api"): ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    ("heygen", "api"): ("HEYGEN_API_KEY",),
    ("elevenlabs", "api"): ("ELEVENLABS_API_KEY",),
    ("unsplash", "api"): ("UNSPLASH_ACCESS_KEY", "UNSPLASH_API_KEY"),
    ("pexels", "api"): ("PEXELS_API_KEY",),
    ("posty", "api"): ("POSTY_API_KEY",),
    ("posty", "health-read"): ("POSTY_HEALTH_READ", "POSTY_READ_KEY", "POSTY_API_KEY"),
    ("hansung-youtube", "client_id"): ("HANSUNG_YT_CLIENT_ID", "YOUTUBE_CLIENT_ID"),
    ("hansung-youtube", "client_secret"): ("HANSUNG_YT_CLIENT_SECRET", "YOUTUBE_CLIENT_SECRET"),
    ("hansung-youtube", "refresh_token"): ("HANSUNG_YT_REFRESH_TOKEN", "YOUTUBE_REFRESH_TOKEN"),
    ("google-oauth-app", "client_id"): ("GOOGLE_OAUTH_CLIENT_ID", "YOUTUBE_CLIENT_ID"),
    ("google-oauth-app", "client_secret"): ("GOOGLE_OAUTH_CLIENT_SECRET", "YOUTUBE_CLIENT_SECRET"),
}


def cred_get(service, user):
    """환경변수(.env 포함) 우선 조회 → 없으면 Windows cred.ps1 fallback.
    어떤 OS/PC에서도 .env 만 있으면 동작하며, 값은 메모리에서만 쓰고 로그에 남기지 않는다."""
    s_key = str(service or "").strip().lower()
    u_key = str(user or "").strip().lower()
    env_cands = list(_CRED_ENV_ALIASES.get((s_key, u_key), ()))
    norm_s = re.sub(r"[^A-Z0-9]+", "_", s_key.upper()).strip("_")
    norm_u = re.sub(r"[^A-Z0-9]+", "_", u_key.upper()).strip("_")
    if norm_s and norm_u:
        env_cands.extend([f"{norm_s}_{norm_u}", f"HANSUNG_{norm_s}_{norm_u}"])
    for ek in env_cands:
        v = (os.environ.get(ek) or "").strip()
        if v:
            return v

    if os.name == "nt" and CRED_PS1.is_file():
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CRED_PS1), "get", service, user],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                creationflags=0x08000000,
            )
            v = (r.stdout or "").strip()
            if r.returncode == 0 and v and "not found" not in v.lower() and "없" not in v:
                return v
        except Exception:  # noqa: BLE001
            pass
    return None


_WLOCK = threading.Lock()


def atomic_write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.%d.tmp" % (os.getpid(), threading.get_ident()))
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    for i in range(20):   # 윈도우: 다른 프로세스가 읽는 순간 교체가 거부될 수 있다
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.15)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {} if default is None else default


def write_json(path, data):
    with _WLOCK:
        atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


_NVENC_CACHE = None
_NVENC_LOCK = threading.Lock()


def has_nvenc() -> bool:
    """NVIDIA 하드웨어 인코더(h264_nvenc) 실동작 여부를 프로세스당 1회 검사해 캐싱한다."""
    global _NVENC_CACHE
    if _NVENC_CACHE is not None:
        return _NVENC_CACHE
    with _NVENC_LOCK:
        if _NVENC_CACHE is not None:
            return _NVENC_CACHE
        if os.environ.get("HANSUNG_DISABLE_NVENC") == "1" or os.environ.get("VERCEL"):
            _NVENC_CACHE = False
            return False
        flags = 0x08000000 if os.name == "nt" else 0
        try:
            r = subprocess.run(
                [ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "color=c=black:s=320x240:r=30:d=0.1", "-pix_fmt", "yuv420p",
                 "-c:v", "h264_nvenc", "-f", "null", "-"],
                capture_output=True, timeout=6, env=env(), creationflags=flags,
            )
            _NVENC_CACHE = (r.returncode == 0)
        except Exception:
            _NVENC_CACHE = False
        return _NVENC_CACHE


def h264_enc_args(cq: int = 19, preset_nvenc: str = "p4", preset_cpu: str = "fast", maxrate_kbps: int = 0) -> list[str]:
    """GPU(h264_nvenc) 가능 시 하드웨어 인코딩 인자를, 아니면 CPU(libx264) 인자를 반환한다."""
    if has_nvenc():
        args = ["-c:v", "h264_nvenc", "-preset", preset_nvenc, "-rc", "vbr", "-cq", str(cq)]
        if maxrate_kbps > 0:
            args += ["-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{maxrate_kbps * 2}k"]
        else:
            args += ["-b:v", "0"]
        return args
    args = ["-c:v", "libx264", "-preset", preset_cpu, "-crf", str(cq)]
    if maxrate_kbps > 0:
        args += ["-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{maxrate_kbps * 2}k"]
    return args


def link_or_copy(src, dst):
    """동일 볼륨에서는 하드링크(0바이트 복사)로 즉시 연결하고, 실패 시에만 파일 복사한다."""
    src_p, dst_p = Path(src), Path(dst)
    if not src_p.exists():
        return
    dst_p.parent.mkdir(parents=True, exist_ok=True)
    if dst_p.exists():
        try:
            if dst_p.stat().st_ino == src_p.stat().st_ino and dst_p.stat().st_size == src_p.stat().st_size:
                return
            dst_p.unlink()
        except OSError:
            pass
    try:
        os.link(src_p, dst_p)
    except OSError:
        shutil.copy2(src_p, dst_p)


def ep_dir(ep):
    return EPISODES / ep


def work_dir(ep):
    return ep_dir(ep) / "work"


def valid_ep(ep):
    import re
    return bool(re.fullmatch(r"ep\d{2,3}", ep or "")) and ep_dir(ep).is_dir()


AUTOMATION_CFG_FILE = STATE / "automation_config.json"

DEFAULT_AUTOMATION_CFG = {
    "auto_plan_on_new_drive": False,
    "auto_edit_on_confirm": True,
    "allow_paid_tts_default": False,
    "auto_upload_on_produce": False,
    "auto_upload_privacy": "unlisted",
}


def get_automation_config():
    cfg = dict(DEFAULT_AUTOMATION_CFG)
    saved = read_json(AUTOMATION_CFG_FILE, {}) or {}
    if isinstance(saved, dict):
        cfg.update(saved)
    if cfg.get("auto_upload_privacy") not in ("private", "unlisted", "public"):
        cfg["auto_upload_privacy"] = "unlisted"
    return cfg


def save_automation_config(updates):
    cfg = get_automation_config()
    if isinstance(updates, dict):
        for k in DEFAULT_AUTOMATION_CFG:
            if k in updates:
                cfg[k] = updates[k]
    if cfg.get("auto_upload_privacy") not in ("private", "unlisted", "public"):
        cfg["auto_upload_privacy"] = "unlisted"
    write_json(AUTOMATION_CFG_FILE, cfg)
    return cfg
