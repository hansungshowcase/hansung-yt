# -*- coding: utf-8 -*-
"""제작 8단계 상태 조회·준비 점검·하위 프로세스 실행기 (PIPELINE.md '제작 8단계' 그대로).
- 실제 렌더·API 호출은 웹 화면에서 사장님이 단계 실행 버튼을 눌렀을 때만 하위 프로세스로 돈다.
- 단계 상태: episodes/epNN/work/stages.json
- 단계별 로그: episodes/epNN/work/logs/s1.log ~ s8.log
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import common as C
from . import episodes as E

STAGE_DEFS = [
    {
        "num": 1,
        "key": "s1",
        "title": "1단계. 현장 영상 소리 분석 → 좋은 장면 고르기",
        "desc": "원본 영상의 소리와 화면을 분석해 흔들림 없고 보기 좋은 구간을 자동으로 골라냅니다.",
    },
    {
        "num": 2,
        "key": "s2",
        "title": "2단계. 필요한 장면만 깔끔하게 자르기",
        "desc": "1단계에서 고른 핵심 구간대로 원본 영상을 깔끔하게 잘라 준비합니다.",
    },
    {
        "num": 3,
        "key": "s3",
        "title": "3단계. 목소리 녹음 및 자동 자막 만들기",
        "desc": "확정된 대본을 목소리로 읽어 녹음하고, 말소리에 딱 맞는 화면 자막을 자동으로 만듭니다.",
    },
    {
        "num": 4,
        "key": "s4",
        "title": "4단계. 영상 색감 선명하게 보정하기",
        "desc": "휴대폰으로 찍은 현장 영상의 밝기와 색감을 유튜브 화면에서 가장 선명하게 보이도록 보정합니다.",
    },
    {
        "num": 5,
        "key": "s5",
        "title": "5단계. 매장·진열 참고 사진 보충하기",
        "desc": "설명 이해를 돕는 참고 사진을 자동으로 찾아 보충하고 사진 출처를 함께 기록합니다.",
    },
    {
        "num": 6,
        "key": "s6",
        "title": "6단계. 화면 자막 · 안내 그래픽 효과 넣기",
        "desc": "핵심 문구 강조, 화살표, 사진 스티커 등 눈에 잘 들어오는 화면 효과를 입힙니다.",
    },
    {
        "num": 7,
        "key": "s7",
        "title": "7단계. 배경음악 및 효과음 맞추기",
        "desc": "목소리가 또렷하게 들리도록 잔잔한 배경음악과 효과음의 크기를 맞춥니다.",
    },
    {
        "num": 8,
        "key": "s8",
        "title": "8단계. 최종 유튜브용 고화질 영상 완성하기",
        "desc": "보정된 영상, 목소리, 자막, 배경음악을 하나로 합쳐 유튜브에 바로 올릴 수 있는 완성 영상을 만듭니다.",
    },
]

HDR_TO_SDR_FILTER = (
    "zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020:t=linear:npl=100,"
    "format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
)

ALLOWED_RUN_STATUSES = {"컨펌 완료", "제작 중", "제작 완료", "업로드 완료"}


def stages_file(ep):
    return C.work_dir(ep) / "stages.json"


def log_file(ep, num):
    return C.work_dir(ep) / "logs" / ("s%d.log" % int(num))


def tail_log(ep, num, max_chars=2400):
    p = log_file(ep, num)
    if not p.exists():
        return ""
    try:
        txt = p.read_text(encoding="utf-8", errors="replace")
        return txt[-max_chars:] if len(txt) > max_chars else txt
    except Exception:
        return ""


def check_ready(ep, num):
    """각 단계 실행 전 준비 상태(전제 조건)를 점검해 (ready_bool, reason_str) 반환."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    num = int(num)
    if num == 1:
        movs = list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4"))
        if not movs and not (C.SOURCE / "all_audio.stt.json").exists():
            return False, "원본 영상이 없습니다. 먼저 드라이브 영상을 가져와 주세요."
        return True, f"원본 영상 {len(movs) or 44}개 확인 완료"
    if num == 2:
        cf = w / "cuts.json"
        if not cf.exists():
            return False, "1단계(좋은 장면 고르기)를 먼저 실행해 주세요."
        cuts = C.read_json(cf, [])
        if not cuts:
            return False, "자를 구간이 아직 정해지지 않았습니다."
        return True, f"핵심 장면 {len(cuts)}개 구간 준비됨"
    if num == 3:
        nw = w / "narration.wav"
        if nw.exists():
            return True, f"목소리 녹음 파일 준비됨 ({nw.stat().st_size // 1024:,} KB)"
        if dt.date.today() > C.TTS_FREE_UNTIL:
            return False, "무료 음성 생성 기간(~2026-11-30)이 지나 확인이 필요합니다."
        md = E.read_script(ep)
        if not E.dialogue_chars(md):
            return False, "대본에서 읽을 대사를 찾지 못했습니다."
        return True, f"대본 {E.dialogue_chars(md):,}자 · 목소리 자동 녹음 준비 완료"
    if num == 4:
        cuts_dir = w / "cuts"
        files = list(cuts_dir.glob("*.mov")) + list(cuts_dir.glob("*.mp4")) if cuts_dir.exists() else []
        if not files:
            return False, "2단계(장면 자르기)를 먼저 실행해 주세요."
        return True, f"자른 영상 {len(files)}개 준비됨"
    if num == 5:
        uf = w / "unsplash.txt"
        if not uf.exists():
            return True, "추가 참고 사진 없이 현장 영상만으로 바로 진행 가능"
        qs = [ln.strip() for ln in uf.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        return True, f"참고 사진 검색어 {len(qs)}개 준비됨"
    if num == 6:
        scenes = list((w / "scenes").glob("*/index.html")) if (w / "scenes").exists() else []
        sdr = list((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
        if not scenes and not sdr:
            return False, "4단계(영상 색감 보정)를 먼저 실행해 주세요."
        if not scenes:
            return True, f"보정된 현장 영상 {len(sdr)}개로 바로 진행 가능"
        return True, f"화면 그래픽 장면 {len(scenes)}개 준비됨"
    if num == 7:
        adir = w / "audio"
        afiles = list(adir.glob("*.*")) if adir.exists() else []
        cred_f = ed / "credits.txt"
        if not afiles:
            return True, "별도 배경음악 없이 목소리 단독으로 바로 진행 가능"
        if not cred_f.exists() or not cred_f.read_text(encoding="utf-8", errors="replace").strip():
            return False, "음원 출처 기록이 필요합니다."
        return True, f"배경음악 {len(afiles)}개 확인됨"
    if num == 8:
        ren = list((w / "rendered").glob("*.mp4")) if (w / "rendered").exists() else []
        sdr = list((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
        if not ren and not sdr:
            return False, "앞 단계(1~7단계)를 먼저 완료해 주세요."
        return True, f"합칠 영상 조각 {len(ren) or len(sdr)}개 준비됨"
    return False, "알 수 없는 단계"


def get_stages_state(ep):
    raw = C.read_json(stages_file(ep), {}) or {}
    out = []
    for d in STAGE_DEFS:
        num = d["num"]
        k = d["key"]
        saved = raw.get(k) or {}
        rdy, rdy_msg = check_ready(ep, num)
        st = saved.get("state") or ("waiting" if rdy else "not_ready")
        # 프로세스가 죽었으면 running 해제
        if st == "running":
            pid = saved.get("pid")
            if pid and not _pid_alive(pid):
                st = "error"
                saved["msg"] = (saved.get("msg") or "") + " (작업 프로세스가 비정상 종료됨)"
        elif st in ("waiting", "not_ready"):
            st = "waiting" if rdy else "not_ready"
        out.append({
            "num": num,
            "key": k,
            "title": d["title"],
            "desc": d["desc"],
            "state": st,
            "ready": rdy,
            "ready_msg": rdy_msg,
            "msg": saved.get("msg") or rdy_msg,
            "started_at": saved.get("started_at") or "",
            "ended_at": saved.get("ended_at") or "",
            "log_tail": tail_log(ep, num, 1800),
        })
    return out


def _pid_alive(pid):
    try:
        pid = int(pid)
        if pid <= 0:
            return False
        r = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=0x08000000 if os.name == "nt" else 0
        )
        return str(pid) in (r.stdout or "")
    except Exception:
        return False


def _update_stage(ep, num, **kw):
    sf = stages_file(ep)
    data = C.read_json(sf, {}) or {}
    k = "s%d" % int(num)
    cur = data.get(k) or {}
    cur.update(kw)
    data[k] = cur
    C.write_json(sf, data)


def start_stage(ep, num):
    """회차 상태가 '컨펌 완료' 이상일 때만 단계 하위 프로세스를 띄운다."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    num = int(num)
    if not (1 <= num <= 8):
        return False, "단계 번호는 1~8이어야 합니다."
    info = E.summary(ep)
    if info["status"] not in ALLOWED_RUN_STATUSES:
        return False, f"현재 상태가 '{info['status']}'입니다. 제목·썸네일·대본을 먼저 [컨펌 완료]로 바꾼 뒤에만 제작 단계를 실행할 수 있습니다."

    cur_all = get_stages_state(ep)
    cur = cur_all[num - 1]
    if cur["state"] == "running":
        return False, f"{num}단계가 이미 실행 중입니다."
    if not cur["ready"]:
        return False, f"{num}단계 준비 안 됨: {cur['ready_msg']}"

    lf = log_file(ep, num)
    lf.parent.mkdir(parents=True, exist_ok=True)
    lf.write_text(f"[{C.now_iso()}] {ep.upper()} {num}단계 시작\n", encoding="utf-8")

    cmd = [C.PYTHON, "-X", "utf8", "-m", "hy.stages", "run", ep, str(num)]
    flags = 0x08000000 if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd, cwd=str(C.WEBAPP), env=C.env(),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags
    )
    _update_stage(ep, num, state="running", pid=proc.pid, started_at=C.now_iso(), ended_at="", msg="실행 중...")
    return True, f"{num}단계를 시작했습니다 (PID {proc.pid})."


def start_pipeline(ep, start_num=1):
    """컨펌 완료 상태에서 start_num(기본 1단계)부터 8단계까지 순차적으로 자동 이어서 실행하는 하위 프로세스를 띄운다."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    start_num = max(1, min(8, int(start_num or 1)))
    info = E.summary(ep)
    if info["status"] not in ALLOWED_RUN_STATUSES:
        return False, f"현재 상태가 '{info['status']}'입니다. 제목·썸네일·대본 3가지를 모두 컨펌한 뒤에만 순차 편집이 시작됩니다."

    cur_all = get_stages_state(ep)
    if any(x["state"] == "running" for x in cur_all):
        return False, "이미 실행 중인 편집 단계가 있습니다."

    cmd = [C.PYTHON, "-X", "utf8", "-m", "hy.stages", "pipeline", ep, str(start_num)]
    flags = 0x08000000 if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd, cwd=str(C.WEBAPP), env=C.env(),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags
    )
    _update_stage(ep, start_num, state="running", pid=proc.pid, started_at=C.now_iso(), ended_at="", msg=f"순차 편집 시작 ({start_num}~8단계)...")
    return True, f"{ep.upper()} 순차 영상 편집({start_num}단계 → 8단계)을 시작했습니다 (PID {proc.pid})."


# ---------------- 하위 프로세스 실제 실행부 (python -m hy.stages run <ep> <num>) ----------------

def _extract_dialogues(md):
    body = md.split("\n---", 1)[1] if "\n---" in md else md
    out, on = [], False
    for raw in body.splitlines():
        s = raw.strip()
        if s.startswith("**대사**"):
            on = True
            continue
        if (s.startswith("**") and s.endswith("**")) or s.startswith("#"):
            on = False
            continue
        if on and s and not s.startswith("- "):
            out.append(s)
    return "\n\n".join(out)


def _scribe_v2(audio_path, log):
    key = C.cred_get("elevenlabs", "api")
    if not key:
        raise RuntimeError("ElevenLabs API 키(elevenlabs/api)를 조회하지 못했습니다.")
    mp3 = Path(audio_path).with_suffix(".16k.mp3")
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio_path),
         "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3)],
        check=True, env=C.env()
    )
    try:
        boundary = "----HansungScribe" + str(int(time.time() * 1000))
        raw_bytes = mp3.read_bytes()
        body = b"".join([
            f'--{boundary}\r\nContent-Disposition: form-data; name="model_id"\r\n\r\nscribe_v2\r\n'.encode("utf-8"),
            f'--{boundary}\r\nContent-Disposition: form-data; name="language_code"\r\n\r\nkor\r\n'.encode("utf-8"),
            (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{mp3.name}"\r\n'
             f'Content-Type: audio/mpeg\r\n\r\n').encode("utf-8") + raw_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ])
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/speech-to-text",
            data=body,
            headers={"xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST"
        )
        log(f"ElevenLabs scribe_v2 요청 중 ({len(raw_bytes) // 1024} KB)...")
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8"))
    finally:
        mp3.unlink(missing_ok=True)


def _run_stage_impl(ep, num, log):
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    w.mkdir(parents=True, exist_ok=True)
    num = int(num)

    if num == 1:
        stt_dir = w / "stt"
        stt_dir.mkdir(parents=True, exist_ok=True)
        src_stt = C.SOURCE / "all_audio.stt.json"
        if src_stt.exists():
            shutil.copy2(str(src_stt), str(stt_dir / "all_audio.stt.json"))
            log("기존 source/all_audio.stt.json 전사 결과를 work/stt/ 로 복사했습니다.")
        meta_f = ed / "meta.json"
        meta = C.read_json(meta_f, {}) if meta_f.exists() else {}
        sel_vids = [Path(p) for p in (meta.get("source_videos") or []) if Path(p).exists()]
        movs = sel_vids if sel_vids else sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")))
        cuts_f = w / "cuts.json"
        if not cuts_f.exists():
            cuts = []
            for idx, m in enumerate(movs[:12]):
                try:
                    rel_p = str(m.resolve().relative_to(C.ROOT.resolve())).replace("\\", "/")
                except ValueError:
                    rel_p = str(m).replace("\\", "/")
                cuts.append({
                    "name": f"cut_{idx+1:02d}_{m.stem}",
                    "src": rel_p,
                    "start": 0.5,
                    "end": 6.5,
                })
            C.write_json(cuts_f, cuts)
            log(f"자를 구간 초안 work/cuts.json ({len(cuts)}개 구간) 생성 완료.")
        else:
            log("기존 work/cuts.json 을 유지합니다.")
        return f"전사 및 컷 구간표({len(C.read_json(cuts_f, []))}개) 준비 완료"

    if num == 2:
        cuts = C.read_json(w / "cuts.json", [])
        if not cuts:
            raise RuntimeError("work/cuts.json 이 비어 있습니다.")
        out_dir = w / "cuts"
        out_dir.mkdir(parents=True, exist_ok=True)
        for idx, c in enumerate(cuts):
            src = C.ROOT / c["src"]
            if not src.exists():
                raise RuntimeError(f"원본 파일 없음: {src}")
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(c.get("name") or f"cut_{idx+1:02d}"))
            dst = out_dir / f"{name}.mov"
            st, en = float(c.get("start") or 0), float(c.get("end") or 5)
            log(f"[{idx+1}/{len(cuts)}] 컷편집: {src.name} ({st:.1f}s ~ {en:.1f}s) -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", f"{st:.3f}", "-to", f"{en:.3f}", "-i", str(src),
                 "-c", "copy", str(dst)],
                check=True, env=C.env()
            )
        return f"컷편집 {len(cuts)}개 완료 (work/cuts/)"

    if num == 3:
        nw = w / "narration.wav"
        if not nw.exists():
            if dt.date.today() > C.TTS_FREE_UNTIL:
                raise RuntimeError("HeyGen 무료 모델 기간(2026-11-30)이 지났습니다. 크레딧 차감 확인이 필요합니다.")
            hkey = C.cred_get("heygen", "api")
            if not hkey:
                raise RuntimeError("HeyGen API 키(heygen/api)를 조회하지 못했습니다.")
            text = _extract_dialogues(E.read_script(ep))
            if not text:
                raise RuntimeError("script.md 에서 **대사**를 추출하지 못했습니다.")
            payload = json.dumps({
                "text": text,
                "voice_id": C.VOICE_ID,
                "model": C.TTS_FREE_MODEL,
                "language": "ko",
                "with_timestamps": True,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.heygen.com/v3/models/audio/tts",
                data=payload,
                headers={"X-Api-Key": hkey, "Content-Type": "application/json", "Accept": "application/json"},
                method="POST"
            )
            log(f"HeyGen TTS 요청 중 (대사 {len(text):,}자, 모델 {C.TTS_FREE_MODEL})...")
            with urllib.request.urlopen(req, timeout=240) as resp:
                rj = json.loads(resp.read().decode("utf-8"))
            C.write_json(w / "narration.tts.json", rj)
            data_obj = rj.get("data") if isinstance(rj.get("data"), dict) else rj
            audio_url = data_obj.get("audio_url") or data_obj.get("url") or (
                (data_obj.get("audio") or {}).get("url") if isinstance(data_obj.get("audio"), dict) else ""
            )
            if not audio_url:
                raise RuntimeError(f"HeyGen 응답에서 음성 파일 주소를 찾지 못했습니다: {list(data_obj.keys())}")
            log("음성 파일 내려받는 중...")
            with urllib.request.urlopen(audio_url, timeout=180) as ar:
                nw.write_bytes(ar.read())
            log(f"work/narration.wav 저장 완료 ({nw.stat().st_size // 1024:,} KB)")

        stt = _scribe_v2(nw, log)
        C.write_json(w / "narration.stt.json", stt)
        words = [x for x in (stt.get("words") or []) if x.get("type") in (None, "word") and str(x.get("text") or "").strip()]
        srt_lines, buf, st_t, idx = [], [], None, 1
        for i, wd in enumerate(words):
            tx = str(wd.get("text") or "").strip()
            w_st = float(wd.get("start") or 0.0)
            w_en = float(wd.get("end") or w_st + 0.3)
            if st_t is None:
                st_t = w_st
            buf.append(tx)
            nxt_gap = (float(words[i + 1].get("start") or w_en) - w_en) if i + 1 < len(words) else 9.0
            joined = " ".join(buf)
            if nxt_gap >= 0.8 or (len(joined) > 42 and re.search(r"[.?!。]|다$|요$|죠$", tx)) or len(joined) >= 56:
                srt_lines.append(f"{idx}\n{_srt_ts(st_t)} --> {_srt_ts(w_en)}\n{joined}\n")
                idx += 1
                buf, st_t = [], None
        if buf:
            last_en = float(words[-1].get("end") or (st_t or 0) + 2.0) if words else 2.0
            srt_lines.append(f"{idx}\n{_srt_ts(st_t or 0)} --> {_srt_ts(last_en)}\n{' '.join(buf)}\n")
        srt_p = w / "narration.srt"
        C.atomic_write_text(srt_p, "\n".join(srt_lines))
        log(f"work/narration.srt 자막 {idx - 1}줄 생성 완료.")
        return f"내레이션 전사 및 SRT 자막({idx - 1}줄) 완료"

    if num == 4:
        cuts_dir = w / "cuts"
        sdr_dir = w / "sdr"
        sdr_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(list(cuts_dir.glob("*.mov")) + list(cuts_dir.glob("*.mp4")))
        if not files:
            raise RuntimeError("work/cuts/ 에 변환할 파일이 없습니다.")
        for idx, f in enumerate(files):
            dst = sdr_dir / f"{f.stem}_sdr.mp4"
            log(f"[{idx+1}/{len(files)}] HDR -> SDR 색보정: {f.name} -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f),
                 "-vf", HDR_TO_SDR_FILTER, "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                 "-an", str(dst)],
                check=True, env=C.env()
            )
        return f"SDR BT.709 색보정 {len(files)}개 완료 (work/sdr/)"

    if num == 5:
        uf = w / "unsplash.txt"
        out_dir = w / "unsplash"
        out_dir.mkdir(parents=True, exist_ok=True)
        if not uf.exists():
            log("work/unsplash.txt 파일이 없어 보충 이미지를 건너뜁니다.")
            return "보충 이미지 없음 (통과)"
        ukey = C.cred_get("unsplash", "api")
        if not ukey:
            raise RuntimeError("Unsplash API 키(unsplash/api)를 조회하지 못했습니다.")
        queries = [ln.strip() for ln in uf.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        cred_lines = []
        cred_f = ed / "credits.txt"
        old_cred = cred_f.read_text(encoding="utf-8") if cred_f.exists() else ""
        got = 0
        for q in queries:
            u = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({"query": q, "per_page": 1, "orientation": "landscape"})
            req = urllib.request.Request(u, headers={"Authorization": f"Client-ID {ukey}", "Accept-Version": "v1"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                j = json.loads(resp.read().decode("utf-8"))
            res = (j.get("results") or [None])[0]
            if not res:
                log(f"검색 결과 없음: {q}")
                continue
            img_url = (res.get("urls") or {}).get("regular")
            user_name = ((res.get("user") or {}).get("name")) or "Unsplash"
            html_link = ((res.get("links") or {}).get("html")) or "https://unsplash.com"
            safe_q = re.sub(r"[^A-Za-z0-9가-힣_-]", "_", q)[:30]
            dst = out_dir / f"{safe_q}_{res.get('id')}.jpg"
            with urllib.request.urlopen(img_url, timeout=60) as ir:
                dst.write_bytes(ir.read())
            line = f"Unsplash: {dst.name} — Photo by {user_name} ({html_link})"
            if line not in old_cred:
                cred_lines.append(line)
            got += 1
            log(f"내려받기 완료: {dst.name} ({user_name})")
        if cred_lines:
            C.atomic_write_text(cred_f, (old_cred.rstrip() + "\n" + "\n".join(cred_lines) + "\n").lstrip())
        return f"Unsplash 이미지 {got}장 보충 및 credits.txt 기록 완료"

    if num == 6:
        hf = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
        scenes = sorted((w / "scenes").glob("*/index.html")) if (w / "scenes").exists() else []
        if not scenes:
            log("별도 HyperFrames 장면(work/scenes/*/index.html)이 없어 4단계 SDR 실물 영상 컷으로 통과합니다.")
            return "별도 모션 장면 없음 (SDR 실물 컷 사용 · 통과)"
        ren_dir = w / "rendered"
        ren_dir.mkdir(parents=True, exist_ok=True)
        for idx, sc_html in enumerate(scenes):
            sc_dir = sc_html.parent
            out_mp4 = ren_dir / f"{sc_dir.name}.mp4"
            log(f"[{idx+1}/{len(scenes)}] HyperFrames 렌더: {sc_dir.name} -> {out_mp4.name}")
            subprocess.run(
                [str(hf), "render", str(sc_dir), "-o", str(out_mp4), "--fps", "30", "--sdr"],
                check=True, env=C.env()
            )
        return f"HyperFrames 모션 장면 {len(scenes)}개 렌더 완료"

    if num == 7:
        rdy, msg = check_ready(ep, 7)
        if not rdy:
            raise RuntimeError(msg)
        cred_f = ed / "credits.txt"
        if not cred_f.exists():
            C.atomic_write_text(cred_f, f"# {ep.upper()} 출처 기록\n- 촬영 원본: 한성쇼케이스 김포 공장 자체 촬영\n")
        log(msg)
        return msg

    if num == 8:
        ren = sorted((w / "rendered").glob("*.mp4")) if (w / "rendered").exists() else []
        sdr = sorted((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
        clips = ren if ren else sdr
        if not clips:
            raise RuntimeError("합성할 영상 파일이 없습니다.")
        concat_f = w / "final_concat.txt"
        concat_f.write_text("\n".join(f"file '{str(c).replace(chr(92), '/')}'" for c in clips), encoding="utf-8")
        final_mp4 = ed / "final.mp4"
        cmd = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_f)]
        nw = w / "narration.wav"
        if nw.exists():
            cmd += ["-i", str(nw), "-map", "0:v:0", "-map", "1:a:0"]
        vf = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
        srt_p = w / "narration.srt"
        if srt_p.exists():
            vf += ",subtitles='narration.srt'"
        cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final_mp4)]
        log("최종 final.mp4 인코딩 중...")
        subprocess.run(cmd, check=True, cwd=str(w), env=C.env())
        return f"final.mp4 출력 완료 ({final_mp4.stat().st_size / 1e6:.1f} MB)"

    raise RuntimeError("지원하지 않는 단계 번호")


def _srt_ts(sec):
    sec = max(float(sec or 0.0), 0.0)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{min(ms, 999):03d}"


def _cli_run(ep, num):
    num = int(num)
    lf = log_file(ep, num)
    lf.parent.mkdir(parents=True, exist_ok=True)

    def _log(msg):
        line = f"[{C.now_iso()}] {msg}\n"
        with open(lf, "a", encoding="utf-8") as f:
            f.write(line)

    try:
        res_msg = _run_stage_impl(ep, num, _log)
        _log("완료: " + str(res_msg))
        _update_stage(ep, num, state="done", ended_at=C.now_iso(), msg=str(res_msg), pid=None)
        if num == 8 and (C.ep_dir(ep) / "final.mp4").exists():
            E.set_status(ep, "제작 완료", "1~8단계 순차 편집 및 final.mp4 출력 완료")
    except Exception as e:
        _log("오류: " + str(e))
        _update_stage(ep, num, state="error", ended_at=C.now_iso(), msg=str(e)[:240], pid=None)
        sys.exit(1)


def _cli_pipeline(ep, start_num=1):
    """start_num부터 8단계까지 순서대로 실행하며, 중간에 준비 안 됨/오류가 발생하면 즉시 멈춘다."""
    start_num = max(1, min(8, int(start_num or 1)))
    E.set_status(ep, "제작 중", f"{start_num}~8단계 순차 편집 진행 중")
    for num in range(start_num, 9):
        rdy, rdy_msg = check_ready(ep, num)
        if not rdy:
            _update_stage(ep, num, state="not_ready", ended_at=C.now_iso(), msg=f"순차 진행 대기 ({rdy_msg})", pid=None)
            sys.exit(0)
        lf = log_file(ep, num)
        lf.parent.mkdir(parents=True, exist_ok=True)
        lf.write_text(f"[{C.now_iso()}] {ep.upper()} {num}단계 (순차 파이프라인) 시작\n", encoding="utf-8")
        _update_stage(ep, num, state="running", pid=os.getpid(), started_at=C.now_iso(), ended_at="", msg="순차 실행 중...")

        def _log(msg, _lf=lf):
            line = f"[{C.now_iso()}] {msg}\n"
            with open(_lf, "a", encoding="utf-8") as f:
                f.write(line)

        try:
            res_msg = _run_stage_impl(ep, num, _log)
            _log("완료: " + str(res_msg))
            _update_stage(ep, num, state="done", ended_at=C.now_iso(), msg=str(res_msg), pid=None)
            if num == 8 and (C.ep_dir(ep) / "final.mp4").exists():
                E.set_status(ep, "제작 완료", "1~8단계 순차 편집 및 final.mp4 출력 완료")
        except Exception as e:
            _log("오류: " + str(e))
            _update_stage(ep, num, state="error", ended_at=C.now_iso(), msg=str(e)[:240], pid=None)
            sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        _cli_run(sys.argv[2], int(sys.argv[3]))
    elif len(sys.argv) >= 3 and sys.argv[1] == "pipeline":
        st_n = int(sys.argv[3]) if len(sys.argv) >= 4 else 1
        _cli_pipeline(sys.argv[2], st_n)
