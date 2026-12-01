# -*- coding: utf-8 -*-
"""공통: 경로·파이썬·ffmpeg·자격 증명·안전한 파일 쓰기. (logicnam_insta lib/state.py·lib/cred.py 방식 재사용)"""
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent.parent          # hansung_yt/webapp
ROOT = WEBAPP.parent                                     # hansung_yt
SOURCE = ROOT / "source"
TOOLS = ROOT / "tools"
if os.environ.get("VERCEL"):
    import shutil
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

_WIN_PY = Path(r"C:\Users\123123\AppData\Local\Programs\Python\Python313\python.exe")
PYTHON = str(_WIN_PY) if _WIN_PY.exists() else sys.executable
FFMPEG_DIR = r"C:\Users\123123\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin"
CRED_PS1 = Path.home() / ".claude" / "tools" / "cred.ps1"
HYPERFRAMES = Path(r"C:\Users\123123\AgentWork\logicnam_insta\tools\hyperframes")
_LOCAL_FONTS = Path(r"C:\Users\123123\AgentWork\logicnam_insta\fonts")
FONT_DIR = _LOCAL_FONTS if _LOCAL_FONTS.exists() else (WEBAPP / "fonts")

# 로직남 목소리 (PIPELINE.md '목소리' 절)
VOICE_ID = "10fade2c248642a5a0ad06c81408bb89"
TTS_FREE_MODEL = "heygen-voice-1-turbo-free"
TTS_FREE_UNTIL = dt.date(2026, 11, 30)


def env():
    """하위 프로세스용 환경: ffmpeg 를 PATH 앞에, 출력은 UTF-8."""
    e = dict(os.environ)
    e["PATH"] = FFMPEG_DIR + os.pathsep + e.get("PATH", "")
    e["PYTHONIOENCODING"] = "utf-8"
    e["PYTHONUTF8"] = "1"
    return e


def ffmpeg():
    p = Path(FFMPEG_DIR) / "ffmpeg.exe"
    return str(p) if p.exists() else "ffmpeg"


def ffprobe():
    p = Path(FFMPEG_DIR) / "ffprobe.exe"
    return str(p) if p.exists() else "ffprobe"


def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


def now_ko():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def cred_get(service, user):
    """cred.ps1 get 래퍼. 값은 메모리에서만 쓰고 출력·로그에 남기지 않는다. 없으면 None."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(CRED_PS1), "get", service, user],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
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
