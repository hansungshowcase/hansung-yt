# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 웹앱(47870) 및 상시 가디언(keep_alive.py) 기동 보장 스크립트."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("HANSUNG_PORT", "47870"))
GUARD_PORT = int(os.environ.get("HANSUNG_GUARD_PORT", "47879"))
DETACHED_FLAGS = (0x08000000 | 0x00000008) if os.name == "nt" else 0


def _is_listening(p: int) -> bool:
    s = socket.socket()
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", p))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _pythonw() -> str:
    exe = sys.executable
    if os.name == "nt" and exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"
        if os.path.exists(cand):
            return cand
    return exe


def ensure_all():
    env = dict(os.environ, PYTHONUTF8="1")
    pyw = _pythonw()
    (HERE / "logs").mkdir(parents=True, exist_ok=True)
    popen_kw = {"creationflags": DETACHED_FLAGS} if os.name == "nt" else {"start_new_session": True}

    if not _is_listening(PORT):
        with open(HERE / "logs" / "server.out.log", "ab") as log_f, open(HERE / "logs" / "server.err.log", "ab") as err_f:
            subprocess.Popen(
                [pyw, "-X", "utf8", str(HERE / "server.py")],
                cwd=str(HERE), env=env,
                stdin=subprocess.DEVNULL, stdout=log_f, stderr=err_f,
                **popen_kw,
            )
        for _ in range(20):
            if _is_listening(PORT):
                break
            time.sleep(0.25)

    if not _is_listening(GUARD_PORT):
        subprocess.Popen(
            [pyw, "-X", "utf8", str(HERE / "keep_alive.py")],
            cwd=str(HERE), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **popen_kw,
        )


if __name__ == "__main__":
    ensure_all()
    for _ in range(15):
        if _is_listening(PORT):
            break
        time.sleep(0.2)
