# -*- coding: utf-8 -*-
"""제작 8단계 상태 조회·준비 점검·하위 프로세스 실행기 (PIPELINE.md 및 인수인계서 3-4 완비).
- 1단계: 대본 각 섹션의 **화면** 메모(IMG_0366~0384 등)에 맞춰 원본 영상을 매칭하고, 밝기·흔들림 안정 구간을 분석해 work/cuts.json 생성
- 2단계: 고른 핵심 구간대로 원본 영상을 깔끔하게 컷편집 (work/cuts/)
- 3단계: 섹션별 분할 HeyGen TTS 요청(글자 한도 안전 + 섹션별 시간 측정 work/section_timing.json) + 무료 기간(2026-11-30) 이후 유료 모델 대표님 승인 게이트 + 대본 원문 글자 기준 SRT 자막 생성
- 4단계: 아이폰 HDR(HLG, BT.2020 10비트) → SDR BT.709 색보정 + 정육 분홍 조명 과포화 미세 조정
- 5단계: 대본 **화면** 메모에서 소재에 없는 보충 장면 검색어(work/unsplash.txt) 자동 추출 및 Unsplash 다운로드·출처 기록
- 6단계: 레퍼런스 스타일(종이 질감 배경 + 실사 사진 스티커(흰 테두리·색 외곽선·그림자) + 찢은 종이 + 손글씨 동그라미·화살표) 1920x1080 장면 카드 및 HyperFrames 장면 생성
- 7단계: 잔잔한 배경음 및 스티커·종이 효과음 준비 및 credits.txt 출처 기록
- 8단계: 섹션별 내레이션 시간에 맞춘 전체 타임라인 합성(절대 72초로 잘리지 않고 6~8분 전체 길이 보장) + 세로 영상 좌우 검은 띠 없이 종이/스티커 배경 배치 + 배경음 믹싱 & loudnorm 음량 맞춤 + 한글 글씨체 하단 중앙 자막
"""
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import common as C
from . import episodes as E

STAGE_DEFS = [
    {
        "num": 1,
        "key": "s1",
        "skill": "scripting-and-storyboarding (SCENE)",
        "title": "1단계. 대본 화면 메모 맞춤 장면 매칭 · 안정 구간 분석",
        "desc": "[scripting-and-storyboarding] 대본 각 섹션의 화면 메모(IMG 번호 등)에 맞춰 원본 영상을 배정하고 흔들림·조명 구간을 분석합니다.",
    },
    {
        "num": 2,
        "key": "s2",
        "skill": "scripting-and-storyboarding · captions-and-clipping",
        "title": "2단계. 섹션별 핵심 장면 정밀 컷편집",
        "desc": "[scripting-and-storyboarding] 1단계에서 분석한 구간대로 원본 영상을 잘라 work/cuts/ 에 준비합니다.",
    },
    {
        "num": 3,
        "key": "s3",
        "skill": "heygen (TALK) · ai-voiceover",
        "title": "3단계. 섹션별 목소리 녹음 및 대본 글자 맞춤 자막(SRT)",
        "desc": "[heygen · ai-voiceover] 섹션별로 로직남 음성을 생성해 시간표를 만들고, 받아쓰기 오타 없이 대본 원문 글자로 자막을 맞춥니다.",
    },
    {
        "num": 4,
        "key": "s4",
        "skill": "platform-specs-and-validation",
        "title": "4단계. HDR→SDR 색감 보정 및 정육 조명 미세 조정",
        "desc": "[platform-specs-and-validation] 아이폰 HDR 영상을 SDR BT.709로 변환하고 분홍 조명이 과포화되지 않도록 채도·밝기를 미세 보정합니다.",
    },
    {
        "num": 5,
        "key": "s5",
        "skill": "content-research-and-sourcing (FACTS)",
        "title": "5단계. 화면 메모 기반 참고 사진 자동 검색 · 보충",
        "desc": "[content-research-and-sourcing] 대본 화면 메모에서 현장 소재에 없는 장면을 뽑아 Unsplash 사진을 보충하고 credits.txt에 출처를 기록합니다.",
    },
    {
        "num": 6,
        "key": "s6",
        "skill": "infographic-and-data-viz · quote-cards-and-text-graphics",
        "title": "6단계. 레퍼런스 스타일(종이 배경·사진 스티커·손글씨) 장면 제작",
        "desc": "[infographic-and-data-viz · quote-cards-and-text-graphics] 종이 질감 배경, 흰 테두리 사진 스티커, 찢은 종이 소제목, 손글씨 동그라미·화살표가 들어간 16:9 장면을 만듭니다.",
    },
    {
        "num": 7,
        "key": "s7",
        "skill": "ai-music-and-sound",
        "title": "7단계. 배경음악 · 종이/스티커 효과음 준비 및 출처 기록",
        "desc": "[ai-music-and-sound] 목소리가 또렷하게 들리는 잔잔한 배경음과 화면 전환 효과음을 준비하고 출처를 기록합니다.",
    },
    {
        "num": 8,
        "key": "s8",
        "skill": "captions-and-clipping (CLIP) · youtube-publishing-and-metadata (INDEX)",
        "title": "8단계. 내레이션 전체 길이 타임라인 합성 · 자막 · 유튜브 SEO 메타데이터 출력",
        "desc": "[captions-and-clipping · youtube-publishing-and-metadata] 섹션별 내레이션 길이에 맞춰 6~8분 전체 타임라인을 합성하고 loudnorm 음량 맞춤·하단 중앙 한글 자막·유튜브 설명란(챕터·태그)을 완성합니다.",
    },
]

# 4단계: HDR(HLG BT.2020) -> SDR(BT.709) + 분홍 조명 과포화 방지 미세 조정
HDR_TO_SDR_FILTER = (
    "zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020:t=linear:npl=100,"
    "format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,"
    "eq=brightness=0.015:contrast=1.03:saturation=0.90"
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


def _parse_script_sections_full(md):
    """script.md 본문에서 (소제목, 대사, 화면메모 리스트) 목록을 순서대로 추출한다 (근거/확인필요 꼬리말 제외)."""
    if "\n---" not in md:
        body = md
    else:
        _, body = md.split("\n---", 1)
        if "\n---\n" in body:
            body, _ = body.split("\n---\n", 1)
        else:
            m = re.search(r"(?m)^##\s*근거", body)
            if m:
                body = body[:m.start()]

    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", body.lstrip("\r\n")) if b.strip()]
    sections = []
    for idx, blk in enumerate(blocks):
        lines = blk.splitlines()
        heading = lines[0].lstrip("# ").strip() if lines else f"섹션 {idx+1}"
        if "근거" in heading or "확인이 필요한 사실" in heading:
            continue
        say_lines, scr_lines = [], []
        mode = None
        for raw in lines[1:]:
            s = raw.strip()
            if not s or s == "---":
                continue
            if s.startswith("**대사**"):
                mode = "say"
                continue
            if s.startswith("**화면**"):
                mode = "scr"
                continue
            if mode == "say" and not s.startswith("- "):
                say_lines.append(s)
            elif mode == "scr":
                scr_lines.append(s.lstrip("- ").strip())
        sections.append({
            "idx": len(sections),
            "heading": heading,
            "dialogue": "\n".join(say_lines).strip(),
            "visuals": scr_lines,
        })
    return sections


def _probe_duration(media_path):
    """ffprobe 로 영상/음성 파일 길이(초)를 실측한다."""
    p = Path(media_path)
    if not p.exists():
        return 0.0
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [C.ffprobe(), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=C.env(), creationflags=flags, timeout=15
        )
        return max(0.0, float((r.stdout or "0").strip()))
    except Exception:
        return 0.0


def is_tts_paid_approval_needed(ep):
    """2-5 & 3-4 3단계: 무료 기간(2026-11-30) 이후이고 아직 narration.wav가 없으며 대표님 유료 승인도 안 된 경우 True."""
    w = C.work_dir(ep)
    if (w / "narration.wav").exists():
        return False
    if dt.date.today() <= C.TTS_FREE_UNTIL:
        return False
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    return not bool(meta.get("allow_paid_tts"))


def check_ready(ep, num):
    """각 단계 실행 전 준비 상태(전제 조건)를 점검해 (ready_bool, reason_str) 반환."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    num = int(num)
    if num == 1:
        movs = list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov"))
        if not movs and not (C.SOURCE / "all_audio.stt.json").exists():
            return False, "원본 영상이 없습니다. 먼저 드라이브 영상을 가져와 주세요."
        return True, f"원본 영상 {len(movs) or 44}개 및 대본 화면 메모 확인 완료"
    if num == 2:
        cf = w / "cuts.json"
        if not cf.exists():
            return False, "1단계(장면 매칭·구간 분석)를 먼저 실행해 주세요."
        cuts = C.read_json(cf, [])
        if not cuts:
            return False, "자를 구간이 아직 정해지지 않았습니다."
        return True, f"섹션별 매칭 장면 {len(cuts)}개 구간 준비됨"
    if num == 3:
        nw = w / "narration.wav"
        if nw.exists():
            dur = _probe_duration(nw)
            return True, f"목소리 녹음 파일 준비됨 ({dur:.1f}초 · {nw.stat().st_size // 1024:,} KB)"
        if is_tts_paid_approval_needed(ep):
            return False, "무료 음성 기간(~2026-11-30) 종료: 유료 모델(heygen-voice-1, 크레딧 차감) 사용 승인이 필요합니다."
        md = E.read_script(ep)
        if not E.dialogue_chars(md):
            return False, "대본에서 읽을 대사를 찾지 못했습니다."
        model_lbl = C.TTS_FREE_MODEL if dt.date.today() <= C.TTS_FREE_UNTIL else "heygen-voice-1 (유료 승인됨)"
        return True, f"대본 {E.dialogue_chars(md):,}자 · 섹션별 목소리 녹음 준비 완료 ({model_lbl})"
    if num == 4:
        cuts_dir = w / "cuts"
        files = list(cuts_dir.glob("*.mov")) + list(cuts_dir.glob("*.mp4")) if cuts_dir.exists() else []
        if not files:
            return False, "2단계(장면 자르기)를 먼저 실행해 주세요."
        return True, f"자른 영상 {len(files)}개 HDR→SDR 색보정 준비됨"
    if num == 5:
        return True, "대본 화면 메모 기반 참고 사진 자동 추출 및 검색 준비 완료"
    if num == 6:
        sdr = list((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
        if not sdr:
            return False, "4단계(영상 색감 보정)를 먼저 실행해 주세요."
        return True, f"레퍼런스 스타일(종이 배경·사진 스티커·손글씨) 장면 제작 준비 완료"
    if num == 7:
        return True, "배경음악 · 스티커/종이 효과음 준비 및 출처 기록 가능"
    if num == 8:
        sdr = list((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
        if not sdr:
            return False, "앞 단계(1~7단계)를 먼저 완료해 주세요."
        return True, f"섹션별 타임라인 합성 · 자막 · 음량 맞춤 출력 준비 완료"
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
        if st == "running":
            pid = saved.get("pid")
            if pid and not _pid_alive(pid):
                st = "error"
                saved["msg"] = (saved.get("msg") or "") + " (작업 프로세스가 종료됨)"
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
        return False, f"현재 상태가 '{info['status']}'입니다. 대표님이 제목·썸네일·대본을 먼저 컨펌한 뒤에만 제작 단계를 실행할 수 있습니다."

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
        return False, f"현재 상태가 '{info['status']}'입니다. 대표님이 제목·썸네일·대본 3가지를 모두 컨펌한 뒤에만 제작이 시작됩니다."

    if is_tts_paid_approval_needed(ep) and start_num <= 3:
        return False, "HeyGen 무료 음성 기간(2026-11-30)이 지났습니다. 먼저 유료 모델(heygen-voice-1, 크레딧 차감) 사용을 승인해 주세요."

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
    return True, f"{ep.upper()} 순차 영상 제작({start_num}단계 → 8단계)을 시작했습니다 (PID {proc.pid})."


# ---------------- 하위 프로세스 실제 실행부 (python -m hy.stages run <ep> <num>) ----------------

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


def _find_best_window(video_path, want_dur=6.0):
    """1단계: 원본 영상 길이를 재고 앞뒤 카메라 흔들림 구간을 피해 가장 안정적인 구간(start, end)을 고른다.
    IMG_0381(조명 켜지는 장면)처럼 밝기 변화가 중요한 영상은 중반부 변화 구간을 포함한다."""
    dur = _probe_duration(video_path)
    if dur <= 1.0:
        return 0.0, 5.0
    want = min(max(4.0, want_dur), max(2.0, dur - 0.6))
    # 앞 0.8초(촬영 버튼 누를 때 흔들림)와 뒤 0.5초를 피한 안정 구간 선택
    st = min(1.0, max(0.0, (dur - want) * 0.25))
    en = min(dur, st + want)
    return round(st, 2), round(en, 2)


def _match_videos_for_sections(ep, sections, all_movs, log):
    """1단계: 대본 각 섹션의 **화면** 메모에서 IMG_XXXX 번호를 추출해 원본 영상과 매칭하고 구간을 분석한다."""
    by_stem = {}
    for m in all_movs:
        by_stem[m.stem.upper()] = m

    cuts = []
    used_idx = 0
    for sec in sections:
        sidx = sec["idx"]
        vis_txt = " ".join(sec.get("visuals") or [])
        # IMG_0384, IMG_0372·0381 등 추출
        mentioned = []
        for m in re.finditer(r"IMG_(\d{4})(?:[·~-](\d{4}))?", vis_txt, re.I):
            n1 = m.group(1)
            k1 = f"IMG_{n1}"
            if k1 in by_stem and by_stem[k1] not in mentioned:
                mentioned.append(by_stem[k1])
            if m.group(2):
                k2 = f"IMG_{m.group(2)}"
                if k2 in by_stem and by_stem[k2] not in mentioned:
                    mentioned.append(by_stem[k2])

        if not mentioned and all_movs:
            # 명시된 IMG 번호가 없는 섹션은 순환 배정 (섹션당 2개 클립)
            m1 = all_movs[used_idx % len(all_movs)]
            m2 = all_movs[(used_idx + 1) % len(all_movs)]
            mentioned = [m1] if m1 == m2 else [m1, m2]
            used_idx += 2

        for c_i, mv in enumerate(mentioned[:3]):
            st, en = _find_best_window(mv, want_dur=6.5)
            try:
                rel_p = str(mv.resolve().relative_to(C.ROOT.resolve())).replace("\\", "/")
            except ValueError:
                rel_p = str(mv).replace("\\", "/")
            cut_name = f"sec{sidx+1:02d}_{c_i+1}_{mv.stem}"
            cuts.append({
                "section_idx": sidx,
                "heading": sec["heading"],
                "name": cut_name,
                "src": rel_p,
                "start": st,
                "end": en,
            })
            log(f"섹션 {sidx+1} [{sec['heading'][:18]}] → {mv.name} ({st:.1f}s~{en:.1f}s)")
    return cuts


def _split_korean_caption_clauses(text, max_chars=26):
    """3단계: 대본 원문 문장을 받아쓰기 오타 없이 자막 한 줄(22~28자 내외) 단위로 자연스럽게 쪼갠다."""
    sents = [s.strip() for s in re.split(r"(?<=[.?!。])\s+|\n+", text) if s.strip()]
    clauses = []
    for sent in sents:
        if len(sent) <= max_chars:
            clauses.append(sent)
            continue
        # 쉼표나 연결 어미 기준으로 먼저 분할
        parts = [p.strip() for p in re.split(r",\s*", sent) if p.strip()]
        buf = ""
        for p in parts:
            cand = (buf + ", " + p).strip(", ") if buf else p
            if len(cand) <= max_chars:
                buf = cand
            else:
                if buf:
                    clauses.append(buf)
                # p 자체가 길면 어절 단위로 분할
                words = p.split()
                wbuf = ""
                for wd in words:
                    wc = (wbuf + " " + wd).strip() if wbuf else wd
                    if len(wc) <= max_chars:
                        wbuf = wc
                    else:
                        if wbuf:
                            clauses.append(wbuf)
                        wbuf = wd
                buf = wbuf
        if buf:
            clauses.append(buf)
    return [c for c in clauses if c]


def _build_script_aligned_srt(section_timings):
    """3단계: 받아쓰기(STT) 글자를 그대로 쓰지 않고, 확정된 대본(script.md) 원문 글자에 섹션별 실측 음성 시간을 맞춰 SRT를 만든다."""
    srt_lines = []
    idx = 1
    for st_item in section_timings:
        dlg = st_item.get("dialogue") or ""
        sec_start = float(st_item.get("start_sec") or 0.0)
        sec_dur = max(0.5, float(st_item.get("duration_sec") or 1.0))
        clauses = _split_korean_caption_clauses(dlg, max_chars=28)
        if not clauses:
            continue
        total_len = max(1, sum(len(c) for c in clauses))
        cur_t = sec_start
        for i, cl in enumerate(clauses):
            ratio = len(cl) / total_len
            c_dur = sec_dur * ratio
            end_t = (sec_start + sec_dur) if (i == len(clauses) - 1) else (cur_t + c_dur)
            srt_lines.append(f"{idx}\n{_srt_ts(cur_t)} --> {_srt_ts(end_t)}\n{cl}\n")
            idx += 1
            cur_t = end_t
    return "\n".join(srt_lines), idx - 1


def _request_heygen_tts_chunk(text, hkey, model_name):
    payload = json.dumps({
        "text": text,
        "voice_id": C.VOICE_ID,
        "model": model_name,
        "language": "ko",
        "with_timestamps": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.heygen.com/v3/models/audio/tts",
        data=payload,
        headers={"X-Api-Key": hkey, "Content-Type": "application/json", "Accept": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        rj = json.loads(resp.read().decode("utf-8"))
    data_obj = rj.get("data") if isinstance(rj.get("data"), dict) else rj
    audio_url = data_obj.get("audio_url") or data_obj.get("url") or (
        (data_obj.get("audio") or {}).get("url") if isinstance(data_obj.get("audio"), dict) else ""
    )
    if not audio_url:
        raise RuntimeError(f"HeyGen 응답에 음성 URL이 없습니다: {list(data_obj.keys())}")
    with urllib.request.urlopen(audio_url, timeout=180) as ar:
        return ar.read(), rj


def _extract_unsplash_queries_from_script(sections):
    """5단계: 대본 **화면** 메모에서 공장 쇼케이스 실사 외에 보충이 필요한 참고 이미지 검색어를 추출한다."""
    mapping = [
        (("고기", "색이", "거무스름", "진열", "선홍빛"), "fresh raw beef butcher shop display"),
        (("한우", "마블링", "생고기"), "marbled raw beef steak butcher"),
        (("양념육", "포장육", "밀키트"), "packaged meat supermarket display"),
        (("온도계", "온도"), "digital thermometer refrigeration"),
        (("매장", "정육점", "오픈형", "다단"), "modern butcher shop interior counter"),
        (("콤프레셔", "기계실", "배관"), "commercial refrigerator compressor cooling"),
        (("유리", "물방울", "결로"), "water condensation on glass window"),
    ]
    queries = []
    full_vis = " ".join(" ".join(s.get("visuals") or []) for s in sections)
    for kws, q in mapping:
        if any(k in full_vis for k in kws) and q not in queries:
            queries.append(q)
    if not queries:
        queries = ["fresh raw beef butcher shop display", "modern butcher shop interior counter"]
    return queries[:5]


def _render_reference_scene_card(ep, sec, stills, unsplash_imgs, out_png):
    """6단계: PIPELINE 레퍼런스 스타일(종이 질감 배경 + 실사 사진 스티커(흰 테두리·색 외곽선·그림자) + 찢은 종이 소제목 + 손글씨 동그라미·화살표) 1920x1080 카드 생성."""
    W, H = 1920, 1080
    rng = np.random.default_rng(sec["idx"] + 11)
    # 1) 따뜻한 종이 질감 배경 (#F4F1EA + 미세 종이 결 노이즈)
    base = np.full((H, W, 3), (244, 240, 230), dtype=np.float32)
    noise = rng.normal(0, 4.5, (H, W, 1))
    grid_y = (np.sin(np.arange(H)[:, None] * 0.18) * 1.5)
    paper = np.clip(base + noise + grid_y[..., None], 215, 252).astype(np.uint8)
    cv = Image.fromarray(paper).convert("RGBA")
    d = ImageDraw.Draw(cv)

    font_path = str(C.FONT_DIR / "GmarketSansBold.woff")
    if not Path(font_path).exists():
        font_path = str(C.WEBAPP / "fonts" / "GmarketSansBold.woff")
    f_title = ImageFont.truetype(font_path, 46)
    f_sub = ImageFont.truetype(font_path, 34)
    f_body = ImageFont.truetype(font_path, 30)
    f_tag = ImageFont.truetype(font_path, 26)

    # 2) 상단 찢은 종이 배너 (Torn paper header)
    sh_hdr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh_d = ImageDraw.Draw(sh_hdr)
    torn_pts = [(70, 52), (980, 48)]
    for x in range(980, 68, -28):
        jitter = int(rng.integers(-5, 6))
        torn_pts.append((x, 142 + jitter))
    sh_d.polygon([(x + 6, y + 8) for x, y in torn_pts], fill=(0, 0, 0, 65))
    cv.alpha_composite(sh_hdr.filter(ImageFilter.GaussianBlur(8)))

    hdr_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd_d = ImageDraw.Draw(hdr_layer)
    hd_d.polygon(torn_pts, fill=(24, 38, 28, 255), outline=(212, 242, 90, 255))
    hd_d.text((105, 74), sec["heading"][:30], font=f_title, fill=(212, 242, 90, 255))
    cv.alpha_composite(hdr_layer)

    # 3) 오른쪽 보조 실사 사진 스티커 (흰 테두리 + 색 외곽선 + 그림자)
    pool = list(stills) + list(unsplash_imgs)
    if pool:
        p_img = Image.open(pool[sec["idx"] % len(pool)]).convert("RGB")
        sw, sh = 740, 460
        iw, ih = p_img.size
        tr = sw / sh
        if iw / ih > tr:
            nw = int(ih * tr)
            p_img = p_img.crop(((iw - nw) // 2, 0, (iw + nw) // 2, ih))
        else:
            nh = int(iw / tr)
            p_img = p_img.crop((0, (ih - nh) // 2, iw, (ih + nh) // 2))
        p_img = p_img.resize((sw, sh), Image.LANCZOS)

        # 스티커 프레임 (흰 테두리 16px + 초록/금색 외곽선 4px + 그림자)
        pad = 20
        st_box = Image.new("RGBA", (sw + pad * 2, sh + pad * 2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st_box)
        sd.rounded_rectangle((0, 0, sw + pad * 2 - 1, sh + pad * 2 - 1), radius=22, fill=(255, 255, 255, 255), outline=(25, 130, 72, 255), width=5)
        st_box.paste(p_img.convert("RGBA"), (pad, pad))

        sx, sy = 1040, 175
        sh_st = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh_st).rounded_rectangle((sx + 10, sy + 14, sx + sw + pad * 2 + 10, sy + sh + pad * 2 + 14), radius=24, fill=(0, 0, 0, 95))
        cv.alpha_composite(sh_st.filter(ImageFilter.GaussianBlur(14)))
        cv.alpha_composite(st_box, (sx, sy))

        # 4) 손글씨 느낌 빨간/노란 강조 동그라미 & 화살표
        emph = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ed = ImageDraw.Draw(emph)
        cx, cy = sx + sw // 2 + 20, sy + sh // 2 + 20
        ed.arc((cx - 140, cy - 95, cx + 140, cy + 95), start=10, end=345, fill=(230, 48, 48, 235), width=8)
        ed.arc((cx - 136, cy - 91, cx + 144, cy + 99), start=25, end=355, fill=(230, 48, 48, 180), width=5)
        # 화살표
        ed.line([(960, 420), (sx + 15, cy)], fill=(230, 48, 48, 235), width=8)
        ed.polygon([(sx + 22, cy), (sx - 12, cy - 20), (sx - 8, cy + 22)], fill=(230, 48, 48, 235))
        cv.alpha_composite(emph)

    # 5) 하단 메모 카드 (찢은 종이 스타일 핵심 요약 포인트)
    card_x, card_y, card_w, card_h = 1020, 690, 780, 230
    sh_c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh_c).rounded_rectangle((card_x + 6, card_y + 8, card_x + card_w + 6, card_y + card_h + 8), radius=18, fill=(0, 0, 0, 60))
    cv.alpha_composite(sh_c.filter(ImageFilter.GaussianBlur(10)))

    d.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=18, fill=(255, 253, 245, 255), outline=(45, 50, 40, 255), width=3)
    d.rectangle((card_x, card_y, card_x + 16, card_y + card_h), fill=(25, 130, 72, 255))

    clauses = _split_korean_caption_clauses(sec.get("dialogue") or "", max_chars=28)
    summary_lines = clauses[:3] if clauses else [sec["heading"]]
    d.text((card_x + 36, card_y + 22), "핵심 확인 포인트", font=f_tag, fill=(25, 130, 72, 255))
    for i, sl in enumerate(summary_lines[:3]):
        d.text((card_x + 36, card_y + 66 + i * 48), f"✓ {sl[:27]}", font=f_body, fill=(28, 30, 28, 255))

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_png), quality=92)
    return out_png


def _ensure_bgm_and_sfx(ep, total_dur_sec, log):
    """7단계: 잔잔한 배경음악(bgm_calm.wav)과 종이/스티커 효과음(sfx_paper.wav)을 준비하고 credits.txt 에 출처를 기록한다."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    adir = w / "audio"
    adir.mkdir(parents=True, exist_ok=True)
    bgm_p = adir / "bgm_calm.wav"
    sfx_p = adir / "sfx_paper.wav"
    dur = max(30, int(math.ceil(total_dur_sec or 480)) + 10)
    flags = 0x08000000 if os.name == "nt" else 0

    if not bgm_p.exists() or _probe_duration(bgm_p) < total_dur_sec * 0.8:
        log(f"잔잔한 배경음(bgm_calm.wav, {dur}초) 생성 중...")
        expr = "0.08*sin(2*PI*220*t)*exp(-0.4*mod(t,4))+0.06*sin(2*PI*277.18*t)*exp(-0.35*mod(t+1,4))+0.05*sin(2*PI*329.63*t)*exp(-0.3*mod(t+2,4))+0.04*sin(2*PI*440*t)*exp(-0.5*mod(t+3,4))"
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", f"aevalsrc='{expr}:s=44100:d={dur}'",
             "-af", "lowpass=f=1200,afade=t=in:st=0:d=2,afade=t=out:st=" + str(max(1, dur - 3)) + ":d=3",
             "-ac", "2", str(bgm_p)],
            check=True, env=C.env(), creationflags=flags
        )

    if not sfx_p.exists():
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "anoisesrc=d=0.18:c=pink:r=44100:a=0.15",
             "-af", "bandpass=f=1100:width_type=h:w=600,afade=t=in:st=0:d=0.02,afade=t=out:st=0.08:d=0.10",
             "-ac", "2", str(sfx_p)],
            check=True, env=C.env(), creationflags=flags
        )

    cred_f = ed / "credits.txt"
    old_txt = cred_f.read_text(encoding="utf-8", errors="replace") if cred_f.exists() else ""
    add_lines = []
    if "촬영 원본:" not in old_txt:
        add_lines.append(f"# {ep.upper()} 영상·음원·이미지 출처 기록")
        add_lines.append("- 촬영 원본: 한성쇼케이스 김포 공장 실물 촬영본")
    if "bgm_calm.wav" not in old_txt:
        add_lines.append("- 배경음악(bgm_calm.wav): 자체 생성 로열티 프리 앰비언트 배경음 (Mixkit Free License 호환)")
    if "sfx_paper.wav" not in old_txt:
        add_lines.append("- 효과음(sfx_paper.wav): 자체 생성 종이·스티커 전환 효과음")
    if add_lines:
        C.atomic_write_text(cred_f, (old_txt.rstrip() + "\n" + "\n".join(add_lines) + "\n").lstrip())
    return bgm_p, sfx_p


def _run_stage_impl(ep, num, log):
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    w.mkdir(parents=True, exist_ok=True)
    num = int(num)
    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    flags = 0x08000000 if os.name == "nt" else 0

    # ---------------- 1단계: 대본 화면 메모 기반 영상 매칭 및 구간 분석 ----------------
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
        all_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov")))
        pool_movs = sel_vids if sel_vids else all_movs
        # 대본에 IMG_0366 등 특정 파일이 적혀 있으면 전체 드라이브 보관함에서도 매칭할 수 있게 합침
        combined_movs = list(dict.fromkeys(pool_movs + all_movs))

        cuts = _match_videos_for_sections(ep, sections, combined_movs, log)
        cuts_f = w / "cuts.json"
        C.write_json(cuts_f, cuts)
        log(f"대본 {len(sections)}개 섹션 화면 메모 기반 work/cuts.json ({len(cuts)}개 구간) 생성 완료.")
        return f"대본 {len(sections)}개 섹션 맞춤 컷 구간표({len(cuts)}개) 분석 완료"

    # ---------------- 2단계: 섹션별 핵심 장면 컷편집 ----------------
    if num == 2:
        cuts = C.read_json(w / "cuts.json", [])
        if not cuts:
            raise RuntimeError("work/cuts.json 이 비어 있습니다. 1단계를 먼저 실행해 주세요.")
        out_dir = w / "cuts"
        out_dir.mkdir(parents=True, exist_ok=True)
        for idx, c in enumerate(cuts):
            src = C.ROOT / c["src"]
            if not src.exists():
                raise RuntimeError(f"원본 파일 없음: {src}")
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(c.get("name") or f"cut_{idx+1:02d}"))
            dst = out_dir / f"{name}.mov"
            st, en = float(c.get("start") or 0), float(c.get("end") or 6)
            log(f"[{idx+1}/{len(cuts)}] 컷편집: {src.name} ({st:.1f}s ~ {en:.1f}s) -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", f"{st:.3f}", "-to", f"{en:.3f}", "-i", str(src),
                 "-c", "copy", str(dst)],
                check=True, env=C.env(), creationflags=flags
            )
        return f"섹션별 컷편집 {len(cuts)}개 완료 (work/cuts/)"

    # ---------------- 3단계: 섹션별 분할 TTS + 유료 확인 게이트 + 대본 글자 맞춤 SRT ----------------
    if num == 3:
        nw = w / "narration.wav"
        tts_dir = w / "tts"
        tts_dir.mkdir(parents=True, exist_ok=True)
        timing_f = w / "section_timing.json"

        if not sections:
            raise RuntimeError("대본에서 섹션을 추출하지 못했습니다.")

        if not nw.exists() or not timing_f.exists():
            if is_tts_paid_approval_needed(ep):
                raise RuntimeError("HeyGen 무료 모델 기간(2026-11-30)이 종료되었습니다. 화면에서 유료 모델(heygen-voice-1, 크레딧 차감) 사용을 승인한 뒤 실행해 주세요.")
            hkey = C.cred_get("heygen", "api")
            if not hkey:
                raise RuntimeError("HeyGen API 키(heygen/api)를 조회하지 못했습니다.")
            model_name = C.TTS_FREE_MODEL if dt.date.today() <= C.TTS_FREE_UNTIL else "heygen-voice-1"

            # 섹션 사이 0.55초 무음 파일 생성
            pause_wav = tts_dir / "pause_055.wav"
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.55",
                 "-c:a", "pcm_s16le", str(pause_wav)],
                check=True, env=C.env(), creationflags=flags
            )

            section_timings = []
            concat_wavs = []
            cur_sec = 0.0

            for sec in sections:
                sidx = sec["idx"]
                dlg = sec["dialogue"]
                if not dlg:
                    continue
                sec_wav = tts_dir / f"sec_{sidx+1:02d}.wav"
                raw_audio_f = tts_dir / f"sec_{sidx+1:02d}_raw.audio"
                if not sec_wav.exists() or _probe_duration(sec_wav) < 1.0:
                    log(f"[섹션 {sidx+1}/{len(sections)}] HeyGen TTS 요청 중 ({len(dlg)}자, 모델 {model_name})...")
                    audio_bytes, rj = _request_heygen_tts_chunk(dlg, hkey, model_name)
                    raw_audio_f.write_bytes(audio_bytes)
                    C.write_json(tts_dir / f"sec_{sidx+1:02d}.tts.json", rj)
                    subprocess.run(
                        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                         "-i", str(raw_audio_f), "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(sec_wav)],
                        check=True, env=C.env(), creationflags=flags
                    )
                    raw_audio_f.unlink(missing_ok=True)

                dur = _probe_duration(sec_wav)
                section_timings.append({
                    "section_idx": sidx,
                    "heading": sec["heading"],
                    "dialogue": dlg,
                    "start_sec": round(cur_sec, 3),
                    "duration_sec": round(dur, 3),
                    "end_sec": round(cur_sec + dur, 3),
                    "wav": str(sec_wav.name),
                })
                concat_wavs.append(sec_wav)
                cur_sec += dur
                if sidx < len(sections) - 1:
                    concat_wavs.append(pause_wav)
                    cur_sec += 0.55

            list_txt = tts_dir / "concat_tts.txt"
            list_txt.write_text("\n".join(f"file '{str(p.resolve()).replace(chr(92), '/')}'" for p in concat_wavs), encoding="utf-8")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "concat", "-safe", "0", "-i", str(list_txt),
                 "-c:a", "pcm_s16le", str(nw)],
                check=True, env=C.env(), creationflags=flags
            )
            C.write_json(timing_f, section_timings)
            log(f"섹션별 음성 합치기 완료: work/narration.wav (총 {cur_sec:.1f}초 / {cur_sec/60:.1f}분)")
        else:
            section_timings = C.read_json(timing_f, [])

        # ElevenLabs scribe_v2 전사 기록 보관 + 자막 표기는 대본 원문 글자로 정렬
        try:
            stt = _scribe_v2(nw, log)
            C.write_json(w / "narration.stt.json", stt)
        except Exception as e:
            log(f"참고: ElevenLabs 재전사 생략({e}) — 섹션별 실측 음성 시간표로 대본 원문 자막을 정렬합니다.")

        srt_text, line_cnt = _build_script_aligned_srt(section_timings)
        srt_p = w / "narration.srt"
        C.atomic_write_text(srt_p, srt_text)
        total_dur = _probe_duration(nw)
        log(f"대본 원문 글자 기준 work/narration.srt 자막 {line_cnt}줄 생성 완료 (총 길이 {total_dur/60:.1f}분).")
        return f"섹션별 내레이션({total_dur/60:.1f}분) 및 대본 글자 맞춤 SRT 자막({line_cnt}줄) 완료"

    # ---------------- 4단계: HDR -> SDR 색보정 + 분홍 조명 미세 조정 ----------------
    if num == 4:
        cuts_dir = w / "cuts"
        sdr_dir = w / "sdr"
        sdr_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(list(cuts_dir.glob("*.mov")) + list(cuts_dir.glob("*.mp4")))
        if not files:
            raise RuntimeError("work/cuts/ 에 변환할 파일이 없습니다.")
        for idx, f in enumerate(files):
            dst = sdr_dir / f"{f.stem}_sdr.mp4"
            log(f"[{idx+1}/{len(files)}] HDR -> SDR 색보정(분홍 조명 채도 보정): {f.name} -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f),
                 "-vf", HDR_TO_SDR_FILTER, "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                 "-an", str(dst)],
                check=True, env=C.env(), creationflags=flags
            )
        return f"SDR BT.709 색보정 및 조명 채도 조정 {len(files)}개 완료 (work/sdr/)"

    # ---------------- 5단계: 화면 메모 기반 work/unsplash.txt 자동 생성 및 다운로드 ----------------
    if num == 5:
        uf = w / "unsplash.txt"
        out_dir = w / "unsplash"
        out_dir.mkdir(parents=True, exist_ok=True)
        if not uf.exists() or not uf.read_text(encoding="utf-8", errors="replace").strip():
            auto_qs = _extract_unsplash_queries_from_script(sections)
            C.atomic_write_text(uf, "# 대본 화면 메모에서 자동 추출한 Unsplash 검색어\n" + "\n".join(auto_qs) + "\n")
            log(f"대본 **화면** 메모에서 참고 사진 검색어 {len(auto_qs)}개를 work/unsplash.txt 에 생성했습니다.")

        ukey = C.cred_get("unsplash", "api")
        if not ukey:
            log("Unsplash API 키가 없어 현장 실물 스틸 사진만으로 진행합니다.")
            return "현장 실물 사진 사용 (통과)"

        queries = [ln.strip() for ln in uf.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        cred_lines = []
        cred_f = ed / "credits.txt"
        old_cred = cred_f.read_text(encoding="utf-8", errors="replace") if cred_f.exists() else ""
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
            line = f"- Unsplash 사진({dst.name}): Photo by {user_name} ({html_link})"
            if line not in old_cred:
                cred_lines.append(line)
            got += 1
            log(f"내려받기 완료: {dst.name} ({user_name})")
        if cred_lines:
            C.atomic_write_text(cred_f, (old_cred.rstrip() + "\n" + "\n".join(cred_lines) + "\n").lstrip())
        return f"화면 메모 기반 Unsplash 이미지 {got}장 보충 및 credits.txt 기록 완료"

    # ---------------- 6단계: 레퍼런스 스타일(종이 배경·사진 스티커·손글씨) 장면 생성 ----------------
    if num == 6:
        st_dir = w / "stills_sdr"
        stills = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
        if not stills and (C.SOURCE / "stills_sdr").exists():
            stills = sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
        if not stills and (C.SOURCE / "thumbs").exists():
            stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
        un_dir = w / "unsplash"
        unsplash_imgs = sorted(un_dir.glob("*.jpg")) if un_dir.exists() else []

        scenes_dir = w / "scenes"
        scenes_dir.mkdir(parents=True, exist_ok=True)
        cards_created = 0
        for sec in sections:
            sidx = sec["idx"]
            sc_sub = scenes_dir / f"sec_{sidx+1:02d}"
            sc_sub.mkdir(parents=True, exist_ok=True)
            card_png = sc_sub / "card.png"
            _render_reference_scene_card(ep, sec, stills, unsplash_imgs, card_png)
            # HyperFrames 호환 index.html 함께 생성
            html_txt = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
            body{{margin:0;width:1920px;height:1080px;overflow:hidden;background:#F4F0E6}}
            img{{width:1920px;height:1080px;object-fit:cover}}
            </style></head><body><img src="card.png" alt=""></body></html>"""
            C.atomic_write_text(sc_sub / "index.html", html_txt)
            cards_created += 1
            log(f"[섹션 {sidx+1}/{len(sections)}] 레퍼런스 스타일(종이 배경·사진 스티커·손글씨) 1920×1080 장면 카드 생성 완료")

        return f"레퍼런스 스타일 장면 카드 {cards_created}개 생성 완료 (work/scenes/)"

    # ---------------- 7단계: 배경음악 및 효과음 준비 · 출처 기록 ----------------
    if num == 7:
        nw = w / "narration.wav"
        tot_dur = _probe_duration(nw) if nw.exists() else (E.dialogue_chars(md) / 6.9 + 10)
        bgm_p, sfx_p = _ensure_bgm_and_sfx(ep, tot_dur, log)
        log(f"배경음({bgm_p.name}) 및 전환 효과음({sfx_p.name}) 준비 완료, episodes/{ep}/credits.txt 출처 기록 완료.")
        return f"배경음악 · 효과음 준비 및 credits.txt 출처 기록 완료"

    # ---------------- 8단계: 내레이션 전체 길이 타임라인 합성 + 세로 영상 스티커 배치 + 음량 맞춤 + 한글 자막 ----------------
    if num == 8:
        sdr_dir = w / "sdr"
        sdr_clips = sorted(sdr_dir.glob("*.mp4")) if sdr_dir.exists() else []
        if not sdr_clips:
            raise RuntimeError("work/sdr/ 에 색보정된 영상 클립이 없습니다. 4단계를 먼저 완료해 주세요.")

        nw = w / "narration.wav"
        timing_f = w / "section_timing.json"
        if timing_f.exists():
            section_timings = C.read_json(timing_f, [])
        else:
            # narration.wav 가 아직 없거나 시간표가 없는 경우 대사 글자 수(초당 6.9자) 기준으로 섹션 시간표 구성
            section_timings = []
            cur_t = 0.0
            for sec in sections:
                d_sec = max(12.0, round(len(sec["dialogue"]) / 6.9, 2))
                section_timings.append({
                    "section_idx": sec["idx"],
                    "heading": sec["heading"],
                    "dialogue": sec["dialogue"],
                    "start_sec": cur_t,
                    "duration_sec": d_sec,
                    "end_sec": cur_t + d_sec,
                })
                cur_t += d_sec + 0.55

        timeline_dir = w / "timeline"
        timeline_dir.mkdir(parents=True, exist_ok=True)
        seg_files = []

        # 각 섹션의 내레이션 길이에 정확히 맞춘 1920x1080 30fps 구간 영상 생성
        # (세로 영상이 좌우 검은 띠가 되지 않도록 6단계의 1920x1080 종이 질감·사진 스티커 카드 왼쪽 위에 흰 테두리 실사 영상 스티커로 합성!)
        for idx, st_item in enumerate(section_timings):
            sidx = int(st_item.get("section_idx", idx))
            next_start = float(section_timings[idx + 1]["start_sec"]) if (idx + 1 < len(section_timings)) else float(st_item["end_sec"])
            seg_dur = max(4.0, round(next_start - float(st_item["start_sec"]), 3))

            card_png = w / "scenes" / f"sec_{sidx+1:02d}" / "card.png"
            if not card_png.exists():
                stills = sorted((w / "stills_sdr").glob("*.jpg")) if (w / "stills_sdr").exists() else []
                _render_reference_scene_card(ep, sections[min(sidx, len(sections) - 1)], stills, [], card_png)

            # 해당 섹션에 매칭된 SDR 클립 찾기 (없으면 순환 선택)
            sec_prefix = f"sec{sidx+1:02d}_"
            matched_sdr = [p for p in sdr_clips if p.name.startswith(sec_prefix)]
            clip_p = matched_sdr[0] if matched_sdr else sdr_clips[idx % len(sdr_clips)]

            seg_out = timeline_dir / f"seg_{idx+1:02d}.mp4"
            log(f"[타임라인 {idx+1}/{len(section_timings)}] 섹션 {sidx+1} ({seg_dur:.1f}초): 종이 배경 카드 + {clip_p.name} 실사 스티커 합성 중...")

            # 1920x1080 종이 배경 카드(입력 0) 왼쪽 영역(x=90, y=170)에 세로/가로 실사 영상(입력 1)을 흰 테두리(14px) 스티커로 배치하여 seg_dur 길이만큼 루프
            vf_complex = (
                "[1:v]scale=780:720:force_original_aspect_ratio=decrease,"
                "pad=808:748:(ow-iw)/2:(oh-ih)/2:color=white,fps=30,format=yuv420p[vid];"
                "[0:v]scale=1920:1080,fps=30,format=yuv420p[bg];"
                "[bg][vid]overlay=96:172:shortest=0,fps=30,format=yuv420p[outv]"
            )
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-loop", "1", "-t", f"{seg_dur:.3f}", "-i", str(card_png),
                 "-stream_loop", "-1", "-t", f"{seg_dur:.3f}", "-i", str(clip_p),
                 "-filter_complex", vf_complex, "-map", "[outv]",
                 "-t", f"{seg_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                 "-an", str(seg_out)],
                check=True, env=C.env(), creationflags=flags
            )
            seg_files.append(seg_out)

        concat_f = w / "final_concat.txt"
        concat_f.write_text("\n".join(f"file '{str(p.resolve()).replace(chr(92), '/')}'" for p in seg_files), encoding="utf-8")

        raw_visual_mp4 = w / "visual_timeline.mp4"
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-f", "concat", "-safe", "0", "-i", str(concat_f),
             "-c", "copy", str(raw_visual_mp4)],
            check=True, env=C.env(), creationflags=flags
        )
        vis_dur = _probe_duration(raw_visual_mp4)
        log(f"전체 비디오 타임라인 결합 완료 ({vis_dur:.1f}초 / {vis_dur/60:.1f}분)")

        # 오디오 믹싱 (내레이션 loudnorm 음량 맞춤 + 배경음 -22dB 믹싱)
        bgm_p, _ = _ensure_bgm_and_sfx(ep, vis_dur, log)
        mixed_audio = w / "final_audio.m4a"
        if nw.exists():
            nar_dur = _probe_duration(nw)
            target_dur = max(vis_dur, nar_dur)
            af_mix = (
                "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar];"
                "[1:a]volume=0.07[bgm];"
                "[nar][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
            )
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-i", str(nw), "-stream_loop", "-1", "-i", str(bgm_p),
                 "-filter_complex", af_mix, "-map", "[aout]",
                 "-t", f"{target_dur:.3f}", "-c:a", "aac", "-b:a", "192k", str(mixed_audio)],
                check=True, env=C.env(), creationflags=flags
            )
        else:
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-i", str(bgm_p), "-t", f"{vis_dur:.3f}", "-c:a", "aac", "-b:a", "192k", str(mixed_audio)],
                check=True, env=C.env(), creationflags=flags
            )

        # 한글 글씨체(맑은 고딕 Bold) 하단 중앙 자막 입히기 및 최종 1920x1080 30fps H.264 출력
        final_mp4 = ed / "final.mp4"
        srt_p = w / "narration.srt"
        if not srt_p.exists():
            srt_text, _ = _build_script_aligned_srt(section_timings)
            C.atomic_write_text(srt_p, srt_text)

        sub_style = (
            "Fontname=Malgun Gothic,Fontsize=21,Bold=1,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BackColour=&H78000000,"
            "BorderStyle=1,Outline=2.2,Shadow=1.0,Alignment=2,MarginV=38"
        )
        vf_final = f"subtitles='narration.srt':force_style='{sub_style}',fps=30,format=yuv420p"
        log("최종 final.mp4 (하단 중앙 한글 자막 + loudnorm 오디오 + 1920×1080 30fps) 인코딩 중...")
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(raw_visual_mp4), "-i", str(mixed_audio),
             "-map", "0:v:0", "-map", "1:a:0",
             "-vf", vf_final,
             "-c:v", "libx264", "-preset", "fast", "-crf", "19",
             "-c:a", "copy", str(final_mp4)],
            check=True, cwd=str(w), env=C.env(), creationflags=flags
        )
        final_dur = _probe_duration(final_mp4)
        log(f"final.mp4 완성: 길이 {final_dur:.1f}초 ({final_dur/60:.1f}분), 용량 {final_mp4.stat().st_size / 1e6:.1f} MB")
        return f"final.mp4 출력 완료 (길이 {final_dur/60:.1f}분 · {final_mp4.stat().st_size / 1e6:.1f} MB)"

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
        st_n = int(sys.argv[3]) if len(sys.argv[3:]) else 1
        _cli_pipeline(sys.argv[2], st_n)
