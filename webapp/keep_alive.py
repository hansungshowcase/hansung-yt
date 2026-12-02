# -*- coding: utf-8 -*-
"""24시간 상시 구동 가디언 데몬 (Single-Instance Watchdog).

로컬 가드 포트(127.0.0.1:47879)를 단독 점유해 중복 실행을 원천 차단하고,
1.5초마다 http://127.0.0.1:47870/hansung/ping 상태를 점검해
프로세스가 꺼졌거나 응답 불능이면 즉시 pythonw.exe 로 server.py 를 백그라운드 재기동한다.
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("HANSUNG_PORT", "47870"))
GUARD_PORT = int(os.environ.get("HANSUNG_GUARD_PORT", "47879"))
DETACHED_FLAGS = (0x08000000 | 0x00000008) if os.name == "nt" else 0


def _pythonw_exe() -> str:
    exe = sys.executable
    if os.name == "nt" and exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"
        if os.path.exists(cand):
            return cand
    return exe


def _port_open() -> bool:
    s = socket.socket()
    s.settimeout(1.2)
    try:
        s.connect(("127.0.0.1", PORT))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _ping_ok() -> bool:
    for _ in range(3):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/hansung/ping", timeout=6) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def _kill_hung_server():
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-NetTCPConnection -LocalPort {PORT} -State Listen -ErrorAction SilentlyContinue).OwningProcess"],
                capture_output=True, text=True, creationflags=0x08000000
            ).stdout.split()
            for pid in set(out):
                if pid.isdigit() and int(pid) > 0:
                    subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True, creationflags=0x08000000)
        else:
            out = subprocess.run(["lsof", "-ti", f"tcp:{PORT}"], capture_output=True, text=True).stdout.split()
            for pid in set(out):
                if pid.isdigit() and int(pid) > 0:
                    subprocess.run(["kill", "-9", pid], capture_output=True)
    except Exception:
        pass


def _spawn_server():
    (HERE / "logs").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONUTF8="1")
    popen_kw = {"creationflags": DETACHED_FLAGS} if os.name == "nt" else {"start_new_session": True}
    with open(HERE / "logs" / "server.out.log", "ab") as log_f, open(HERE / "logs" / "server.err.log", "ab") as err_f:
        subprocess.Popen(
            [_pythonw_exe(), "-X", "utf8", str(HERE / "server.py")],
            cwd=str(HERE),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log_f,
            stderr=err_f,
            **popen_kw,
        )


def main():
    guard_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        guard_sock.bind(("127.0.0.1", GUARD_PORT))
        guard_sock.listen(1)
    except OSError:
        # 이미 다른 keep_alive 가디언이 돌고 있음
        return

    fail_streak = 0
    while True:
        try:
            if not _port_open():
                _spawn_server()
                for _ in range(16):
                    if _port_open():
                        break
                    time.sleep(0.25)
                fail_streak = 0
            elif not _ping_ok():
                fail_streak += 1
                if fail_streak >= 6:
                    _kill_hung_server()
                    time.sleep(0.5)
                    _spawn_server()
                    for _ in range(16):
                        if _port_open():
                            break
                        time.sleep(0.25)
                    fail_streak = 0
            else:
                fail_streak = 0
        except Exception:
            pass
        time.sleep(2.0)


if __name__ == "__main__":
    main()
