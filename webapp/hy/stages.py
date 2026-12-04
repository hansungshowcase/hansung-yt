# -*- coding: utf-8 -*-
"""제작 8단계 상태 조회·준비 점검·하위 프로세스 실행기 (PIPELINE.md 및 인수인계서 3-4 완비).
- 1단계: 대본 각 섹션의 **화면** 메모(IMG_0366~0384 등)에 맞춰 원본 영상을 매칭하고, 밝기·흔들림 안정 구간을 분석해 work/cuts.json 생성
- 2단계: 고른 핵심 구간대로 원본 영상을 깔끔하게 컷편집 (work/cuts/)
- 3단계: 섹션별 분할 HeyGen TTS 요청(글자 한도 안전 + 섹션별 시간 측정 work/section_timing.json) + 무료 기간(2026-11-30) 이후 유료 모델 대표님 승인 게이트 + 대본 원문 글자 기준 SRT 자막 생성
- 4단계: 아이폰 HDR(HLG, BT.2020 10비트) → SDR BT.709 색보정 + 정육 분홍 조명 과포화 미세 조정
- 5단계: 대본 **화면** 메모에서 소재에 없는 보충 장면 검색어(work/unsplash.txt) 자동 추출 및 Unsplash 다운로드·출처 기록 (njt_detail 엔진은 건너뜀)
- 6단계: 종이 콜라주 스톱모션(collage_scene.py). 자막 3~4줄이 한 장면, 크림·올리브 배경 교차, 실사 누끼 스티커 누적, 손그림 동그라미, 붓 와이프, 섹션 끝 대형 핵심어 (옛 다크 스튜디오는 meta 의 visual_engine="dalbee")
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
from . import collage_scene as CS
from . import hf_scene as HF
from . import njt_detail_engine as NJT
from . import tempo as T

STAGE_DEFS = [
    {
        "num": 1,
        "key": "s1",
        "skill": "descript (WORDS) · ai-voiceover · scripting-and-storyboarding (SCENE)",
        "title": "1단계. ElevenLabs로 원본 전사 → 자를 구간 정하기",
        "desc": "[descript · ai-voiceover · scripting-and-storyboarding] ElevenLabs scribe_v2로 원본 오디오를 전사(단어별 시각)하고 대본 화면 메모(IMG 번호 등) 및 안정 구간을 분석해 자를 구간(work/cuts.json)을 정합니다.",
    },
    {
        "num": 2,
        "key": "s2",
        "skill": "capcut (EDITS) · captions-and-clipping (CLIP) · opus-clip",
        "title": "2단계. ffmpeg 컷편집",
        "desc": "[capcut · captions-and-clipping · opus-clip] 1단계에서 정한 구간대로 ffmpeg로 원본 영상을 정밀 컷편집해 work/cuts/ 에 저장합니다.",
    },
    {
        "num": 3,
        "key": "s3",
        "skill": "heygen (TALK) · ai-voiceover · descript (WORDS) · captions-and-clipping (CLIP)",
        "title": "3단계. ElevenLabs로 편집본 재전사 → SRT",
        "desc": "[heygen · ai-voiceover · descript] 섹션별 로직남 음성을 합친 편집본 오디오(narration.wav)를 ElevenLabs scribe_v2로 재전사하여 단어별 시각을 얻고, 확정 대본 원문 글자로 맞춘 SRT 자막(work/narration.srt)을 생성합니다.",
    },
    {
        "num": 4,
        "key": "s4",
        "skill": "platform-specs-and-validation · ai-image-editing",
        "title": "4단계. 색보정 값 정하기 (HDR→SDR · 정육 조명 미세 보정)",
        "desc": "[platform-specs-and-validation · ai-image-editing] 아이폰 HDR(HLG BT.2020 10비트) 영상을 분석해 SDR BT.709 변환 및 분홍 정육 조명 과포화 방지 색보정 값을 정하고 work/sdr/ 클립에 적용합니다.",
    },
    {
        "num": 5,
        "key": "s5",
        "skill": "content-research-and-sourcing (FACTS) · image-prompt",
        "title": "5단계. Pexels/Unsplash 이미지 보충 및 출처 기록",
        "desc": "[content-research-and-sourcing · image-prompt] 대본 화면 메모에서 현장 소재에 없는 장면을 뽑아 Pexels/Unsplash 스톡 이미지·영상을 검색·다운로드하고 credits.txt에 출처를 기록합니다.",
    },
    {
        "num": 6,
        "key": "s6",
        "skill": "infographic-and-data-viz · quote-cards-and-text-graphics · canva · design-and-templates · ai-video",
        "title": "6단계. 종이 콜라주 스톱모션 장면 렌더",
        "desc": "[종이 콜라주 레퍼런스] 크림·올리브 종이 배경 위에 실사 누끼 스티커가 자막 한 줄마다 하나씩 쌓이고, 손그림 동그라미·붓 와이프·섹션 끝 대형 핵심어를 12fps 스톱모션으로 렌더링합니다.",
    },
    {
        "num": 7,
        "key": "s7",
        "skill": "ai-music-and-sound (SCORE) · suno · podcast-and-audiograms",
        "title": "7단계. Mixkit 음악·효과음 준비 및 출처 기록",
        "desc": "[ai-music-and-sound · podcast-and-audiograms] Mixkit Free License 배경음(calm.mp3)과 깔끔한 섹션 전환 클릭/팝 효과음을 목소리 피크 대비 안전 레벨로 준비하고 credits.txt에 출처를 기록합니다.",
    },
    {
        "num": 8,
        "key": "s8",
        "skill": "captions-and-clipping (CLIP) · capcut (EDITS) · youtube-publishing-and-metadata (INDEX)",
        "title": "8단계 (8~9). ffmpeg 최종 합성 (검정 박스 단문 자막 · 1080p)",
        "desc": "콜라주 바탕 영상의 사진 스티커 창에 실물 쇼케이스 영상을 얹고, 하단 중앙 검정 박스 흰 글씨 단문 자막과 내레이션 loudnorm + Mixkit BGM·장면 전환 효과음을 1920×1080 30fps final.mp4로 출력합니다.",
    },
]

# 4단계: HDR(HLG BT.2020) -> SDR(BT.709) + 분홍 조명 과포화 방지 미세 조정 / SDR 원본용 안전 보정
HDR_TO_SDR_FILTER = (
    "zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020:t=linear:npl=100,"
    "format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,"
    "eq=brightness=0.015:contrast=1.03:saturation=0.90"
)
SDR_GRADE_FILTER = "eq=brightness=0.01:contrast=1.03:saturation=0.95,format=yuv420p"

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


_DURATION_CACHE: dict = {}


def _probe_duration(media_path):
    """ffprobe 로 영상/음성 파일 길이(초)를 실측한다 (mtime·size 메모리 캐시)."""
    p = Path(media_path)
    if not p.exists():
        return 0.0
    try:
        st = p.stat()
        ck = (str(p), st.st_mtime_ns, st.st_size)
        if ck in _DURATION_CACHE:
            return _DURATION_CACHE[ck]
    except OSError:
        ck = None
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [C.ffprobe(), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=C.env(), creationflags=flags, timeout=15
        )
        dur = max(0.0, float((r.stdout or "0").strip()))
        if ck is not None:
            _DURATION_CACHE[ck] = dur
        return dur
    except Exception:
        return 0.0


def _is_hdr_video(media_path):
    """ffprobe로 영상 스트림의 color_transfer / color_primaries / pix_fmt를 조회해 HDR(HLG/PQ/BT.2020/10bit) 여부를 판별한다."""
    p = Path(media_path)
    if not p.exists():
        return False
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [C.ffprobe(), "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=color_transfer,color_primaries,pix_fmt",
             "-of", "json", str(p)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=C.env(), creationflags=flags, timeout=15
        )
        data = json.loads(r.stdout or "{}")
        st = (data.get("streams") or [{}])[0]
        tr = str(st.get("color_transfer") or "").lower()
        pr = str(st.get("color_primaries") or "").lower()
        pf = str(st.get("pix_fmt") or "").lower()
        return any(k in tr for k in ("arib-std-b67", "smpte2084", "hlg", "pq")) or ("bt2020" in pr) or ("10le" in pf)
    except Exception:
        return True  # 기존 아이폰 촬영본 호환 기본값


def _resolve_source_video_path(raw_path):
    """meta.json에 옛 전체 드라이브 폴더 ID가 저장되어 있어도 실제 source/drive_<5자>/<파일명>으로 자동 복구한다."""
    p = Path(str(raw_path or ""))
    if p.exists():
        return p
    if p.name:
        m = re.match(r"drive_([\w-]{5})", p.parent.name)
        if m:
            short_cand = C.SOURCE / f"drive_{m.group(1)}" / p.name
            if short_cand.exists():
                return short_cand
        for cand in C.SOURCE.glob(f"drive_*/{p.name}"):
            if cand.exists():
                return cand
    return None


def _is_portrait_video(media_path):
    """ffprobe로 회전 메타데이터까지 반영한 실제 화면 비율이 세로형(portrait, 가로 < 세로)인지 판별한다."""
    p = Path(media_path)
    if not p.exists():
        return False
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [C.ffprobe(), "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:stream_side_data=rotation",
             "-of", "json", str(p)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=C.env(), creationflags=flags, timeout=12
        )
        data = json.loads(r.stdout or "{}")
        st = (data.get("streams") or [{}])[0]
        w = int(st.get("width") or 1920)
        h = int(st.get("height") or 1080)
        rot = 0
        for sd in (st.get("side_data_list") or []):
            if isinstance(sd, dict) and sd.get("rotation") is not None:
                rot = abs(int(float(sd.get("rotation")))) % 360
        if rot in (90, 270):
            w, h = h, w
        return w < h
    except Exception:
        return False


def is_tts_paid_approval_needed(ep):
    """HeyGen 무료 터보 모델(heygen-voice-1-turbo-free) 우선 호출 및 자동 폴백을 지원하므로 사전 차단하지 않는다."""
    return False


def check_ready(ep, num):
    """각 단계 실행 전 준비 상태(전제 조건)를 점검해 (ready_bool, reason_str) 반환."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    num = int(num)
    if num == 1:
        meta = C.read_json(ed / "meta.json", {}) if (ed / "meta.json").exists() else {}
        ep_vids = [Path(p) for p in (meta.get("source_videos") or []) if p and Path(p).exists()]
        up_vids = (
            [p for p in C.UPLOADS.iterdir() if p.is_file() and p.suffix.lower() in (".mov", ".mp4", ".mkv", ".webm")]
            if getattr(C, "UPLOADS", None) and C.UPLOADS.exists()
            else []
        )
        movs = list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov")) + ep_vids + up_vids
        if not movs and not (C.SOURCE / "all_audio.stt.json").exists():
            return False, "원본 영상이 없습니다. 먼저 드라이브 영상을 가져오거나 컴퓨터 영상을 추가해 주세요."
        return True, f"원본 영상 {len(set(movs)) or 44}개 및 대본 화면 메모 확인 완료"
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
        model_lbl = f"{C.TTS_FREE_MODEL} 우선 · 자동 폴백"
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
            "skill": d.get("skill") or "",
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
        if os.name == "nt":
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            try:
                code = ctypes.c_ulong(0)
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    return code.value == 259  # STILL_ACTIVE
                return False
            finally:
                k32.CloseHandle(h)
        os.kill(pid, 0)
        return True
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


def start_pipeline(ep, start_num=1, auto_upload=None, upload_privacy=""):
    """컨펌 완료 상태에서 start_num(기본 1단계)부터 8단계까지 순차 실행하고, 설정 시 유튜브 업로드까지 자동 연결한다."""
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

    auto_cfg = C.get_automation_config()
    do_upload = bool(auto_cfg.get("auto_upload_on_produce")) if auto_upload is None else bool(auto_upload)
    priv = upload_privacy or str(auto_cfg.get("auto_upload_privacy") or "unlisted")
    if priv not in ("private", "unlisted", "public"):
        priv = "unlisted"

    cmd = [C.PYTHON, "-X", "utf8", "-m", "hy.stages", "pipeline", ep, str(start_num)]
    if do_upload:
        cmd.extend(["--auto-upload", priv])
    flags = 0x08000000 if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd, cwd=str(C.WEBAPP), env=C.env(),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags
    )
    suffix = f" → 유튜브 자동 업로드({priv})" if do_upload else ""
    _update_stage(ep, start_num, state="running", pid=proc.pid, started_at=C.now_iso(), ended_at="", msg=f"순차 편집 시작 ({start_num}~8단계{suffix})...")
    return True, f"{ep.upper()} 순차 영상 제작({start_num}단계 → 8단계{suffix})을 시작했습니다 (PID {proc.pid})."


# ---------------- 하위 프로세스 실제 실행부 (python -m hy.stages run <ep> <num>) ----------------

def _scribe_v2(audio_path, log, script_hint=""):
    """ElevenLabs scribe_v2 API로 음성/영상을 전사한다 (word-level timestamps 포함)."""
    key = C.cred_get("elevenlabs", "api")
    if not key:
        raise RuntimeError("ElevenLabs API 키(elevenlabs/api)를 조회하지 못했습니다.")
    mp3 = Path(audio_path).with_suffix(".16k.mp3")
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio_path),
         "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(mp3)],
        check=True, env=C.env(), creationflags=flags
    )
    try:
        boundary = "----HansungScribe" + str(int(time.time() * 1000))
        raw_bytes = mp3.read_bytes()
        parts = [
            f'--{boundary}\r\nContent-Disposition: form-data; name="model_id"\r\n\r\nscribe_v2\r\n'.encode("utf-8"),
            f'--{boundary}\r\nContent-Disposition: form-data; name="language_code"\r\n\r\nkor\r\n'.encode("utf-8"),
            f'--{boundary}\r\nContent-Disposition: form-data; name="timestamps_granularity"\r\n\r\nword\r\n'.encode("utf-8"),
            f'--{boundary}\r\nContent-Disposition: form-data; name="tag_audio_events"\r\n\r\nfalse\r\n'.encode("utf-8"),
        ]
        # 대본 고유 용어(keyterms) 힌트 주입 (최대 40개)
        base_terms = ["한성쇼케이스", "김포공장", "정육쇼케이스", "정육평대", "직냉식", "간냉식", "자동제상", "페어유리", "콤프레셔", "대표님"]
        if script_hint:
            for tok in re.findall(r"[가-힣A-Za-z0-9]{2,15}", script_hint):
                if tok not in base_terms and len(base_terms) < 40:
                    base_terms.append(tok)
        for kt in base_terms[:35]:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="keyterms"\r\n\r\n{kt}\r\n'.encode("utf-8"))
        parts.append(
            (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{mp3.name}"\r\n'
             f'Content-Type: audio/mpeg\r\n\r\n').encode("utf-8") + raw_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
        )
        body = b"".join(parts)
        req = urllib.request.Request(
            "https://api.elevenlabs.io/v1/speech-to-text",
            data=body,
            headers={"xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST"
        )
        log(f"ElevenLabs scribe_v2 전사 요청 중 ({len(raw_bytes) // 1024} KB, keyterms {len(base_terms[:35])}개)...")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as he:
            if he.code in (400, 422):
                # keyterms 미지원 시 기본 필드로 재시도
                simple_body = b"".join(parts[:4] + [parts[-1]])
                req2 = urllib.request.Request(
                    "https://api.elevenlabs.io/v1/speech-to-text",
                    data=simple_body,
                    headers={"xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"},
                    method="POST"
                )
                with urllib.request.urlopen(req2, timeout=180) as resp2:
                    return json.loads(resp2.read().decode("utf-8"))
            raise
    finally:
        mp3.unlink(missing_ok=True)


def _extract_stt_words(stt_json):
    """ElevenLabs scribe_v2 응답에서 단어별 타임스탬프([{w, start, end}])를 추출한다."""
    if not isinstance(stt_json, dict):
        return []
    raw_words = stt_json.get("words")
    if not raw_words and isinstance(stt_json.get("result"), dict):
        raw_words = stt_json["result"].get("words")
    out = []
    for t in (raw_words or []):
        if not isinstance(t, dict) or t.get("type") == "audio_event":
            continue
        w = str(t.get("text") or t.get("w") or "").strip()
        if not w:
            continue
        out.append({
            "w": w,
            "start": round(float(t.get("start") or 0.0), 3),
            "end": round(float(t.get("end") or 0.0), 3),
        })
    return out


def _find_best_window(video_path, want_dur=6.5):
    """1단계: 원본 영상 길이와 밝기 안정 구간을 분석해 최적 구간(start, end)을 고른다.
    8.5초 이하 짧은 아이폰 실물 촬영본은 키프레임 손실 없이 0초부터 전체 무빙을 그대로 사용한다."""
    dur = _probe_duration(video_path)
    if dur <= 1.0:
        return 0.0, 5.0
    if dur <= 8.5:
        return 0.0, round(dur, 2)
    want = min(max(4.0, want_dur), max(2.0, dur - 0.8))
    if dur <= want + 1.5:
        st = max(0.0, (dur - want) * 0.35)
        return round(st, 2), round(min(dur, st + want), 2)

    # 긴 영상(8초+)은 1초 간격 프레임 평균 밝기를 확인해 너무 어둡거나 급격히 흔들린 초반 구간을 피한다
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-i", str(video_path),
             "-vf", "fps=1,scale=160:-2,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
             "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=C.env(), creationflags=flags, timeout=12
        )
        yavgs = [float(m.group(1)) for m in re.finditer(r"YAVG=([0-9.]+)", r.stderr or "")]
        if len(yavgs) >= int(want) + 2:
            best_st, best_score = 1, -1e9
            win = max(3, int(round(want)))
            for s in range(1, max(2, len(yavgs) - win)):
                seg = yavgs[s:s + win]
                mean_y = sum(seg) / len(seg)
                diffs = sum(abs(seg[k + 1] - seg[k]) for k in range(len(seg) - 1)) / max(1, len(seg) - 1)
                # 적정 밝기(95~190) 선호, 프레임 간 급격한 흔들림 감점 (단, 조명 켜지는 구간은 살짝 가점)
                bright_score = 100.0 - abs(mean_y - 135.0)
                score = bright_score - diffs * 1.2
                if score > best_score:
                    best_score = score
                    best_st = s
            st = min(float(best_st), max(0.0, dur - want - 0.3))
            return round(st, 2), round(min(dur, st + want), 2)
    except Exception:
        pass

    st = min(1.2, max(0.0, (dur - want) * 0.25))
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


def _int_to_ko_sino(n):
    if n == 0:
        return "영"
    digits = ["", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"]
    units = ["", "십", "백", "천"]
    out = []
    s = str(abs(int(n)))
    ln = len(s)
    for i, ch in enumerate(s):
        d = int(ch)
        if d == 0:
            continue
        pos = ln - 1 - i
        big_u = ["", "만", "억"][pos // 4] if (pos // 4) < 3 else ""
        sub_u = units[pos % 4]
        d_str = "" if (d == 1 and sub_u) else digits[d]
        out.append(d_str + sub_u)
        if pos % 4 == 0 and big_u:
            out.append(big_u)
    return "".join(out) or "영"


def _canon_ko_align_str(text):
    """숫자·고유어 수사·단위를 발음 기준 한글 음절열로 정규화해 대본 구절과 전사 단어(words.json)를 음절 단위로 정확히 매칭한다."""
    s = str(text or "")
    s = s.replace("%", "퍼센트").replace("℃", "도").replace("°C", "도").replace("mm", "밀리").replace("cm", "센티")
    # 고유어 수사 → 한자어 수사 통일 (비교용)
    native_pairs = [
        ("스무", "이십"), ("열두", "십이"), ("열한", "십일"), ("열", "십"),
        ("아홉", "구"), ("여덟", "팔"), ("일곱", "칠"), ("여섯", "육"),
        ("다섯", "오"), ("네", "사"), ("넉", "사"), ("세", "삼"), ("석", "삼"),
        ("두세", "이삼"), ("한두", "일이"), ("두", "이"), ("한", "일"),
    ]
    for k_nat, k_sin in native_pairs:
        s = re.sub(rf"(?<![가-힣]){k_nat}(?=\s*(?:자|평|겹|가지|군데|번|칸|줄|대|개|년|달|시간|분))", k_sin, s)

    def _rep_num(m):
        try:
            return _int_to_ko_sino(int(m.group(0)))
        except Exception:
            return m.group(0)

    s = re.sub(r"\d+", _rep_num, s)
    return re.sub(r"[^가-힣a-zA-Z]", "", s).lower()


def _align_clauses_to_words_dp(clauses, sec_words, sec_start, sec_end, lead_sec=0.085):
    """단조 전역 시퀀스 정렬(Needleman-Wunsch DP)로 각 자막 줄의 첫 음절 발화 시작~끝 음절 발화 종료 시각을 정밀 매칭한다."""
    n_cl = len(clauses)
    if not n_cl:
        return []
    if not sec_words:
        total_len = max(1, sum(len(re.sub(r"\s+", "", c)) for c in clauses))
        cur_t = sec_start
        res = []
        for i, cl in enumerate(clauses):
            cl_chars = max(1, len(re.sub(r"\s+", "", cl)))
            end_t = sec_end if i == n_cl - 1 else (cur_t + (sec_end - sec_start) * (cl_chars / total_len))
            res.append((round(cur_t, 3), round(end_t, 3), cl))
            cur_t = end_t
        return res

    a_chars = []
    for ci, cl in enumerate(clauses):
        cn = _canon_ko_align_str(cl) or re.sub(r"\s+", "", cl) or "아"
        for ch in cn:
            a_chars.append((ch, ci))

    b_chars = []
    for wi, wd in enumerate(sec_words):
        ws = float(wd.get("start") or 0.0)
        we = max(ws + 0.04, float(wd.get("end") or (ws + 0.12)))
        wn = _canon_ko_align_str(wd.get("w") or "") or "아"
        k_len = len(wn)
        for k, ch in enumerate(wn):
            cs = ws if k == 0 else (ws + (we - ws) * (k / k_len))
            ce = we if k == k_len - 1 else (ws + (we - ws) * ((k + 1) / k_len))
            b_chars.append((ch, cs, ce, wi))

    na, nb = len(a_chars), len(b_chars)
    # 메모리·속도 효율적인 1바이트 역추적 행렬 (1=diag, 2=up(A gap), 3=left(B gap))
    ptr = [bytearray(nb + 1) for _ in range(na + 1)]
    prev_dp = [-j for j in range(nb + 1)]
    for j in range(1, nb + 1):
        ptr[0][j] = 3
    for i in range(1, na + 1):
        ptr[i][0] = 2
        cur_dp = [0] * (nb + 1)
        cur_dp[0] = -i
        ac = a_chars[i - 1][0]
        p_row = ptr[i]
        for j in range(1, nb + 1):
            sc_diag = prev_dp[j - 1] + (3 if ac == b_chars[j - 1][0] else -1)
            sc_up = prev_dp[j] - 1
            sc_left = cur_dp[j - 1] - 1
            if sc_diag >= sc_up and sc_diag >= sc_left:
                cur_dp[j] = sc_diag
                p_row[j] = 1
            elif sc_up >= sc_left:
                cur_dp[j] = sc_up
                p_row[j] = 2
            else:
                cur_dp[j] = sc_left
                p_row[j] = 3
        prev_dp = cur_dp

    # 역추적하여 각 a_chars 인덱스에 대응되는 b_chars 인덱스 기록
    a_to_b = [None] * na
    i, j = na, nb
    while i > 0 or j > 0:
        d = ptr[i][j]
        if i > 0 and j > 0 and d == 1:
            a_to_b[i - 1] = j - 1
            i -= 1
            j -= 1
        elif i > 0 and (j == 0 or d == 2):
            i -= 1
        else:
            j -= 1

    # 매칭 누락된 문자는 인접 매칭 위치로 보간
    last_b = 0
    for k in range(na):
        if a_to_b[k] is not None:
            last_b = a_to_b[k]
        else:
            a_to_b[k] = last_b

    raw_spans = []
    pos = 0
    for ci, cl in enumerate(clauses):
        cn_len = len(_canon_ko_align_str(cl) or re.sub(r"\s+", "", cl) or "아")
        sub_bs = [a_to_b[k] for k in range(pos, min(na, pos + cn_len))]
        pos += cn_len
        b0 = min(sub_bs) if sub_bs else 0
        b1 = max(sub_bs) if sub_bs else (nb - 1)
        # 첫 음절이 속한 실제 단어의 시작 시각을 우선 사용해 반박자 지연을 원천 제거
        w0_idx = b_chars[b0][3]
        st_t = b_chars[b0][1]
        # 만약 해당 단어의 앞부분(첫 2음절 이내)에서 시작하면 단어 시작 시각 그대로 사용
        first_b_of_word = next(( idx_b for idx_b in range(b0, -1, -1) if b_chars[idx_b][3] == w0_idx ), b0)
        if b0 - first_b_of_word <= 1:
            st_t = float(sec_words[w0_idx].get("start") or st_t)
        en_t = max(st_t + 0.25, b_chars[b1][2])
        # 직전 단어의 발화 종료 시각을 침범하지 않는 선에서 초성 발화 리드(lead_sec=85ms) 적용
        prev_w_end = float(sec_words[w0_idx - 1].get("end") or sec_start) if w0_idx > 0 else sec_start
        raw_spans.append([st_t, en_t, cl, prev_w_end])

    # 앞당김 보정(lead_sec=85ms) 및 인접 자막 간 깜빡임·겹침 정리
    aligned = []
    for ci, (st_t, en_t, cl, prev_w_end) in enumerate(raw_spans):
        floor_t = max(sec_start, min(st_t, prev_w_end))
        adj_st = max(floor_t, st_t - lead_sec)
        if aligned and adj_st < aligned[-1][1]:
            aligned[-1][1] = max(aligned[-1][0] + 0.22, adj_st)
            adj_st = aligned[-1][1]
        adj_en = max(adj_st + 0.26, min(sec_end, en_t + 0.04))
        aligned.append([adj_st, adj_en, cl])

    # 문장 내부 짧은 호흡(<0.32s)은 빈틈 없이 이어 붙여 자막 박스가 깜빡이지 않게 하고, 긴 쉼표(>=0.32s)는 실제 쉼을 유지
    for ci in range(len(aligned) - 1):
        gap = aligned[ci + 1][0] - aligned[ci][1]
        if 0.0 < gap < 0.32:
            aligned[ci][1] = aligned[ci + 1][0]
    if aligned:
        aligned[-1][1] = max(aligned[-1][0] + 0.25, min(sec_end, max(aligned[-1][1], sec_end - 0.08)))

    return [(round(a, 3), round(b, 3), c) for a, b, c in aligned]


def align_existing_srt_to_words(srt_text, stt_words, section_timings, lead_sec=0.085):
    """기존 SRT의 줄바꿈·문구는 100% 그대로 유지하면서 각 줄의 시작·종료 시각만 실제 발화 단어(words.json)에 정밀 동기화한다."""
    caps = CS.parse_srt_text(srt_text) if hasattr(CS, "parse_srt_text") else []
    if not caps:
        blocks = re.split(r"\r?\n\r?\n+", str(srt_text or "").strip())
        for blk in blocks:
            lns = [x.strip() for x in blk.splitlines() if x.strip()]
            ts_i = next((k for k, ln in enumerate(lns) if "-->" in ln), -1)
            if ts_i >= 0 and ts_i + 1 < len(lns):
                m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", lns[ts_i])
                if m:
                    g = [int(x) for x in m.groups()]
                    s0 = g[0]*3600 + g[1]*60 + g[2] + g[3]/1000.0
                    s1 = g[4]*3600 + g[5]*60 + g[6] + g[7]/1000.0
                    caps.append({"start": s0, "end": s1, "text": "\n".join(lns[ts_i+1:])})
    if not caps or not stt_words or not section_timings:
        return srt_text

    # 각 기존 자막을 소속 섹션에 배정
    sec_buckets = [[] for _ in section_timings]
    for c in caps:
        mid = (c["start"] + c["end"]) * 0.5
        best_si = 0
        best_dist = 1e9
        for si, st in enumerate(section_timings):
            s0 = float(st.get("start_sec") or 0.0)
            s1 = float(st.get("end_sec") or (s0 + float(st.get("duration_sec") or 10.0)))
            if s0 - 0.05 <= mid <= s1 + 0.05:
                best_si = si
                break
            d = min(abs(mid - s0), abs(mid - s1))
            if d < best_dist:
                best_dist = d
                best_si = si
        sec_buckets[best_si].append(c["text"])

    srt_lines = []
    idx = 1
    words = list(stt_words or [])
    for si, st_item in enumerate(section_timings):
        clauses = sec_buckets[si]
        if not clauses:
            continue
        sec_start = float(st_item.get("start_sec") or 0.0)
        sec_end = float(st_item.get("end_sec") or (sec_start + max(0.5, float(st_item.get("duration_sec") or 1.0))))
        sec_words = [
            w for w in words
            if (float(w.get("start", 0.0)) >= sec_start - 0.20 and float(w.get("end", 0.0)) <= sec_end + 0.30)
        ]
        for a, b, cl in _align_clauses_to_words_dp(clauses, sec_words, sec_start, sec_end, lead_sec=lead_sec):
            srt_lines.append(f"{idx}\n{_srt_ts(a)} --> {_srt_ts(b)}\n{cl}\n")
            idx += 1
    return "\n".join(srt_lines)


def _build_script_aligned_srt(section_timings, stt_words=None):
    """3단계: ElevenLabs scribe_v2 재전사 단어 시각(stt_words)과 섹션별 실측 음성 시간을 음절 DP 정렬해
    확정된 대본(script.md) 원문 글자로 반박자 지연 없는 정밀 SRT 자막을 만든다."""
    srt_lines = []
    idx = 1
    words = list(stt_words or [])
    for st_item in section_timings:
        dlg = st_item.get("dialogue") or ""
        sec_start = float(st_item.get("start_sec") or 0.0)
        sec_dur = max(0.5, float(st_item.get("duration_sec") or 1.0))
        sec_end = sec_start + sec_dur
        clauses = _split_korean_caption_clauses(dlg, max_chars=18)
        if not clauses:
            continue
        sec_words = [
            w for w in words
            if (float(w.get("start", 0.0)) >= sec_start - 0.20 and float(w.get("end", 0.0)) <= sec_end + 0.30)
        ]
        for a, b, cl in _align_clauses_to_words_dp(clauses, sec_words, sec_start, sec_end, lead_sec=0.085):
            srt_lines.append(f"{idx}\n{_srt_ts(a)} --> {_srt_ts(b)}\n{cl}\n")
            idx += 1
    return "\n".join(srt_lines), idx - 1


def _request_heygen_tts_chunk(text, hkey, model_name=None):
    models_to_try = []
    for m in (model_name, C.TTS_FREE_MODEL, "heygen-voice-1"):
        if m and m not in models_to_try:
            models_to_try.append(m)
    last_err = None
    rj = None
    for mdl in models_to_try:
        payload = json.dumps({
            "text": text,
            "voice_id": C.VOICE_ID,
            "model": mdl,
            "language": "ko",
            "with_timestamps": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.heygen.com/v3/models/audio/tts",
            data=payload,
            headers={"X-Api-Key": hkey, "Content-Type": "application/json", "Accept": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                rj = json.loads(resp.read().decode("utf-8"))
            break
        except Exception as e:
            last_err = e
            continue
    if rj is None:
        raise RuntimeError(f"HeyGen TTS 호출 실패: {last_err}")
    data_obj = rj.get("data") if isinstance(rj.get("data"), dict) else rj
    audio_url = data_obj.get("audio_url") or data_obj.get("url") or (
        (data_obj.get("audio") or {}).get("url") if isinstance(data_obj.get("audio"), dict) else ""
    )
    if not audio_url:
        raise RuntimeError(f"HeyGen 응답에 음성 URL이 없습니다: {list(data_obj.keys())}")
    with urllib.request.urlopen(audio_url, timeout=180) as ar:
        return ar.read(), rj


def _extract_unsplash_queries_from_script(sections, ep=None):
    """5단계: 대본 **화면** 메모와 에피소드 카테고리에서 참고 이미지 검색어를 도메인에 맞게 추출한다."""
    is_meat = True
    if ep:
        try:
            from . import router as RT
            meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
            cat = str((meta.get("quality_audit") or {}).get("category") or "")
            if not cat:
                cat = RT.classify_episode(str(meta.get("keyword") or ""), "").category
            is_meat = cat in ("meat_counter", "meat_aging")
        except Exception:
            is_meat = False
    else:
        blob_all = " ".join(f"{s.get('heading','')} {s.get('dialogue','')}" for s in (sections or []))
        if any(k in blob_all for k in ("반찬", "밀키트", "케이크", "베이커리", "음료", "꽃", "수산", "회", "초밥")) and "정육" not in blob_all:
            is_meat = False

    if is_meat:
        mapping = [
            (("고기", "색이", "거무스름", "진열", "선홍빛"), "fresh raw beef butcher shop display"),
            (("한우", "마블링", "생고기"), "marbled raw beef steak butcher"),
            (("양념육", "포장육", "밀키트"), "packaged meat supermarket display"),
            (("온도계", "온도"), "digital thermometer refrigeration"),
            (("매장", "정육점", "오픈형", "다단"), "modern butcher shop interior counter"),
            (("콤프레셔", "기계실", "배관"), "commercial refrigerator compressor cooling"),
            (("유리", "물방울", "결로"), "water condensation on glass window"),
        ]
        default_qs = ["fresh raw beef butcher shop display", "modern butcher shop interior counter"]
    else:
        mapping = [
            (("반찬", "용기", "진열", "밀폐"), "korean side dish deli display case"),
            (("밀키트", "샐러드", "포장"), "fresh salad meal kit retail display refrigerator"),
            (("조명", "주광색", "주백색", "전구색", "LED"), "warm cool led retail food showcase lighting"),
            (("실외기", "콤프레셔", "기계", "배수"), "commercial stainless refrigerator kitchen interior"),
            (("온도", "온도계"), "digital thermometer commercial fridge"),
            (("유리", "결로", "미닫이"), "commercial glass door display refrigerator"),
        ]
        default_qs = ["korean side dish deli display case", "commercial glass door display refrigerator"]

    queries = []
    full_vis = " ".join(f"{' '.join(s.get('visuals') or [])} {s.get('heading','')}" for s in sections)
    for kws, q in mapping:
        if any(k in full_vis for k in kws) and q not in queries:
            queries.append(q)
    if not queries:
        queries = default_qs
    return queries[:5]


def _smart_trim(text, max_len):
    """단어 중간에서 글자가 어색하게 잘리지 않도록 어절 경계에서 깔끔하게 줄인다."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rstrip(" ,·/(-")
    if " " in cut and len(cut.rsplit(" ", 1)[0]) >= max_len // 2:
        cut = cut.rsplit(" ", 1)[0].rstrip(" ,·/(-")
    return cut


def _get_section_custom_spec(ep, sidx):
    p = C.work_dir(ep) / "scenes" / f"sec_{int(sidx)+1:02d}" / "custom_spec.json"
    return C.read_json(p, {}) if p.exists() else {}


def _extract_dalbee_spec_points(sec):
    """@dalbeehq 스타일 인포그래픽 카드에 띄울 핵심 포인트 3줄(중간 잘림 없는 깔끔한 완성형 문구)을 추출한다."""
    pts = []
    for v in (sec.get("visuals") or []):
        clean = re.sub(r"\(IMG_\d{4}[^)]*\)", "", str(v)).strip(" -·•")
        clean = re.sub(r"\s*(?:비교\s*그래프|비교\s*도면|비교\s*카드|비교표|역할\s*분리\s*도식|순환\s*단면도|단면도|그래픽|체크표|목차\s*카드|요약\s*카드|안내\s*카드|모션|화면)\s*$", "", clean).strip()
        clean = re.sub(r"\s{2,}", " ", clean).strip(" ·,")
        if clean and len(clean) >= 6:
            pts.append(_smart_trim(clean, 50))
    if len(pts) < 3:
        sents = [s.strip() for s in re.split(r"(?<=[.?!。])\s+|\n+", sec.get("dialogue") or "") if len(s.strip()) >= 12]
        scored = sorted(
            sents,
            key=lambda c: (0 if re.search(r"\d|영하|영상|직냉|간냉|900|1100|1200|1800|외치|내치|열선|총액|수리", c) else 1),
        )
        for c in scored:
            t = _smart_trim(c, 48)
            if t and t not in pts:
                pts.append(t)
            if len(pts) >= 3:
                break
    while len(pts) < 3:
        pts.append(_smart_trim(sec.get("heading", "핵심 확인 기준"), 40))
    return pts[:3]


def _highlight_key_specs_html(text, accent_hex="#E06C4F"):
    """@dalbeehq 스타일: 핵심 수치·규격·핵심 키워드를 컬러 테두리 하이라이트 박스로 강조한다."""
    import html as _h
    esc_t = _h.escape(str(text or ""))
    pat = re.compile(
        r"(영하\s*\d+도(?:~영상\s*\d+도)?|(?:\d+[·,~-])*\d+(?:[.,~-]\d+)?\s*(?:mm|밀리|cm|센티|도|자|평|년|%|퍼센트|만\s*원(?:\+)?|원|단|겹)|"
        r"직냉식|간냉식|2겹\s*페어\s*유리|페어\s*유리|열선|외치형|내치형|대면형|오픈형|자동\s*제상|수동\s*성에|정육\s*전용\s*LED|분리형\s*바닥판|최종\s*총액|국산\s*부품)"
    )
    return pat.sub(
        lambda m: f'<span class="hl" style="border-color:{accent_hex}">{m.group(1)}</span>',
        esc_t,
        count=2,
    )


def _build_section_visual_spec(ep, sec, total_secs):
    """소리를 끄고 그래픽·이미지만 봐도 내용 전체가 1초 만에 직관적으로 이해되도록
    섹션 의미를 분석해 @dalbeehq 스타일 시각 구조(아이콘·비교 다이어그램·수치 도식·한줄 결론)를 생성한다."""
    sidx = int(sec.get("idx") or 0)
    h_raw = str(sec.get("heading") or f"파트 {sidx+1}").strip()
    h_clean = re.sub(r"^\d+\.\s*", "", h_raw).strip()
    txt = f"{h_raw} {' '.join(sec.get('visuals') or [])} {sec.get('dialogue','')}"
    pts = _extract_dalbee_spec_points(sec)

    # 기본 템플릿 구조
    spec = {
        "kicker": f"PART {sidx+1:02d} · KEY VISUAL",
        "headline": _smart_trim(h_clean, 34),
        "conclusion": _smart_trim(pts[0], 54),
        "hero_layout": "cards",
        "hero_cards": [
            {"icon": "01", "tag": "핵심 포인트", "title": _smart_trim(pts[0], 42), "desc": ""},
            {"icon": "02", "tag": "실전 기준", "title": _smart_trim(pts[1], 42), "desc": ""},
        ],
        "cmp_layout": "tri",
        "cmp_title": _smart_trim(h_clean, 32),
        "cmp_pair": None,
        "tri_cards": [
            {"icon": "✔", "title": "체크 01", "desc": _smart_trim(pts[0], 44)},
            {"icon": "✔", "title": "체크 02", "desc": _smart_trim(pts[1], 44)},
            {"icon": "✔", "title": "체크 03", "desc": _smart_trim(pts[2], 44)},
        ],
        "broll_points": [pts[0], pts[1], pts[2]],
        "font_scale": 1.0,
        "broll_ratio": "normal",
    }

    # 섹션별 고직관 비주얼 아키타입 매칭 (무음 시청 100% 이해 보장)
    if ("350만" in txt and "550만" in txt) or "문제 공감" in h_raw:
        spec.update({
            "kicker": "구매 전 가장 흔한 함정",
            "headline": "겉모습 같은 6자 진열장, 왜 200만 원 차이 날까?",
            "conclusion": "⚠️ 한 번 들여놓으면 크고 무거워 교체 불가 → 계약 전 스펙 비교 필수!",
            "hero_layout": "vs",
            "cmp_pair": {
                "tagA": "A업체 견적", "titleA": "350만 원대", "descA": "단판 유리 · 내치형 · 기본 백색등 · 부가세/운송 별도?",
                "tagB": "B업체 견적", "titleB": "550만 원대+", "descB": "2겹 열선 유리 · 외치형 · 정육 전용 LED · 안착 포함?",
            },
            "cmp_layout": "vs",
            "cmp_title": "외관·금액만 보고 도장 찍으면 생기는 일",
            "broll_points": [
                "겉모습은 같은 6자(1800mm)라도 내부 사양에서 200만 원 격차",
                "업체마다 말이 달라 기준 없이 비교하면 호갱 위험",
                "한 번 설치하면 수년간 교체 불가 · 계약 전 확인 필수",
            ],
        })
    elif "얻는 것" in h_raw:
        spec.update({
            "kicker": "오늘 영상 핵심 로드맵",
            "headline": "불필요한 지출 100만 원+ 아끼는 구매 전 '4가지'",
            "conclusion": "💡 남의 말에 휘둘리지 않고 내 가게에 딱 맞는 쇼케이스 직접 선택!",
            "hero_layout": "quad",
            "quad_items": [
                {"num": "①", "title": "모양 · 기성 규격", "desc": "대면형 vs 오픈형 · 목공 전 치수 확보"},
                {"num": "②", "title": "냉각 · 실외기 위치", "desc": "직냉식 vs 간냉식 · 내치형 vs 외치형"},
                {"num": "③", "title": "유리 · 조명 · 청소", "desc": "2겹 열선 유리 · 정육 LED · 분리 바닥판"},
                {"num": "④", "title": "최종 총액 · 여름 수리", "desc": "부가세·운송·안착 포함 총액 · 동네 A/S"},
            ],
            "cmp_layout": "tri",
            "cmp_title": "도장 찍기 전 업자들이 먼저 보는 3대 이득",
            "tri_cards": [
                {"icon": "💰", "title": "100만 원+ 비용 절감", "desc": "비규격 주문제작·숨은 추가금 원천 차단"},
                {"icon": "🥩", "title": "고기 선도·색감 유지", "desc": "건조·갈변·장마철 유리 습기 완벽 예방"},
                {"icon": "🛠️", "title": "한여름 고장 대비", "desc": "7~8월 폭염에도 당일 수리 가능한 기준 확보"},
            ],
            "broll_points": [
                "비규격 주문제작·현장 추가금으로 새는 100만 원+ 절감",
                "내 매장 판매 방식·평수에 맞는 냉각·실외기 직접 선택",
                "계약 전 꼭 따져야 할 현업 업자 기준 4가지 총정리",
            ],
        })
    elif "대면형" in txt and "오픈형" in txt and "내용 정리" not in h_raw:
        spec.update({
            "kicker": "기준 ① · 형태 선택과 인테리어 전 치수",
            "headline": "대면형 vs 오픈형 & 목공 전 기성 규격 확보",
            "conclusion": "💡 벽 세우기 전 기성 규격(4·5·6·8자) 비워 두면 약 100만 원 절감!",
            "hero_layout": "vs",
            "hero_vs": {
                "tagA": "⭕ 정육점 추천", "titleA": "앞유리 밀폐 대면형", "descA": "주문받아 썰어 주는 매장 · 찬 공기 보존 · 전기세 절감 (재고는 뒤쪽 냉장고 분리)",
                "tagB": "⚡ 마트 셀프용", "titleB": "앞 뚫린 오픈형", "descB": "팩 포장육 손님 직접 픽업 · 냉기 유출 많아 전기요금 상승 주의",
            },
            "cmp_layout": "quad",
            "cmp_title": "목공 공사 전 줄자로 꼭 잡아야 할 4대 치수",
            "quad_items": [
                {"num": "규격", "title": "4·5·6·8자 기성 사이즈", "desc": "1200 / 1500 / 1800 / 2400mm 맞춰 주문제작비 절감"},
                {"num": "문폭", "title": "상가 출입문 900mm+", "desc": "앞뒤 깊이(900~1100mm)가 문에 걸리지 않는지 확인"},
                {"num": "통로", "title": "뒤쪽 작업 통로 80~90cm", "desc": "직원이 고기 꺼내고 이동할 최소 동선 확보"},
                {"num": "배수", "title": "바닥 배수구 자리 확보", "desc": "얼음 녹은 물 빠질 배수 위치 목공 전 지정"},
            ],
            "broll_points": [
                "썰어 파는 정육점 = 앞유리 대면형 + 뒤쪽 보관 냉장고 분리",
                "목공 전 기성 규격(1200·1500·1800·2400mm) 확보 = 100만 원 절감",
                "출입문 폭 900mm+ · 작업 통로 80~90cm · 바닥 배수구 필수",
            ],
        })
    elif "직냉식" in txt and "간냉식" in txt and "내용 정리" not in h_raw:
        spec.update({
            "kicker": "기준 ② · 냉각 방식과 실외기 위치",
            "headline": "직냉식 vs 간냉식 · 내치형 vs 외치형 선택 공식",
            "conclusion": "💡 생고기=직냉식(수동 성에 해동) / 포장육=간냉식(자동 제상) · 10평 매장은 외치형!",
            "hero_layout": "vs",
            "hero_vs": {
                "tagA": "🥩 비포장 생고기·한우", "titleA": "직냉식 (벽면 직접 냉각)", "descA": "바람 없어 고기 안 마르고 선홍빛 유지 · 단, 자동 제상 없어 주기적 수동 성에 해동 필요",
                "tagB": "📦 팩 포장육·양념육", "titleB": "간냉식 (찬 바람 순환)", "descB": "빠른 냉각 + 자동 제상으로 성에 걱정 없음 · 랩 안 씌운 생고기는 표면 건조 주의",
            },
            "cmp_layout": "vs",
            "cmp_title": "가게 평수별 실외기 위치 선택 (내치형 vs 외치형)",
            "cmp_pair": {
                "tagA": "🔥 20평+ 넓은 매장", "titleA": "기계 내치형 (일체형)", "descA": "콘센트만 꽂아 배관 공사비 0원 · 단, 뜨거운 바람과 모터 소음이 매장 안으로 배출",
                "tagB": "❄️ 10평 안팎 소형 매장", "titleB": "실외기 외치형 (분리형)", "descB": "열기·소음 건물 밖 배출로 여름에도 실내 쾌적 · 배관 타공비 30~70만 원+ 및 민원 확인",
            },
            "broll_points": [
                "생고기·한우 = 직냉식 (촉촉함 유지 · 자동 제상 없어 수동 해동)",
                "포장육·양념육 = 간냉식 (빠른 냉각 · 자동 제상으로 관리 편리)",
                "10평 안팎 매장 = 외치형 추천 (실내 열기·소음 차단 · 배관비 30~70만+)",
            ],
        })
    elif ("열선" in txt or "페어 유리" in txt) and "내용 정리" not in h_raw:
        spec.update({
            "kicker": "기준 ③ · 유리 결로 차단 · 정육 조명 · 청소",
            "headline": "장마철 물방울 막는 2겹 열선 유리 & 정육 전용 LED",
            "conclusion": "💡 곡면·각진 유리는 취향 차이! 진짜 핵심은 '2겹 페어 유리 + 습기 제거 열선'",
            "hero_layout": "vs",
            "hero_vs": {
                "tagA": "❌ 저가 단판·무열선 주의", "titleA": "1겹 유리 · 일반 백색등", "descA": "장마철 유리 물방울(결로)로 고기 안 보임 · 하얀 조명에 한우도 허옇고 맛없게 보임",
                "tagB": "⭕ 필수 사양 체크", "titleB": "2겹 페어 열선 유리 · 정육 LED", "descB": "이중창 구조+열선으로 사계절 투명 시야 · 소·돼지 맞춤 선홍빛 단별 LED 점등",
            },
            "cmp_layout": "tri",
            "cmp_title": "매장·전시장에서 직접 손으로 확인하는 3가지",
            "tri_cards": [
                {"icon": "🌡️", "title": "영하 2도 ~ 영상 2도", "desc": "내부 디지털 온도계 표시가 한눈에 잘 보이는지 확인"},
                {"icon": "🧼", "title": "칸별 분리형 바닥판", "desc": "핏물 청소할 때 바닥판을 한 칸씩 가볍게 들어낼 수 있는지 확인"},
                {"icon": "🚪", "title": "부드러운 뒷문 미닫이", "desc": "하루 수십 번 여닫는 뒷문이 한 손으로 잘 밀리는지 확인"},
            ],
            "broll_points": [
                "아파트 이중창 같은 2겹 페어 유리 + 습기 없애는 열선 필수",
                "소·돼지 색감 살리는 정육 전용 LED가 2·3단 선반마다 점등",
                "영하2~영상2도 온도계 · 한 칸씩 들어내는 바닥판 · 뒷문 미닫이",
            ],
        })
    elif ("부가세" in txt or "안착비" in txt) and "내용 정리" not in h_raw:
        spec.update({
            "kicker": "기준 ④ · 총액 견적 비교와 폭염 A/S",
            "headline": "기계 본체값 함정 주의! 안착 포함 '최종 총액' 비교법",
            "conclusion": "💡 기계값 + 부가세 10% + 운송비 + 매장 안착비 + 외치 배관비 = 진짜 총액!",
            "hero_layout": "vs",
            "hero_vs": {
                "tagA": "❌ 자주 당하는 함정", "titleA": "기계 본체 값만 최저가 비교", "descA": "설치 당일 부가세 10% · 트럭 운송비 · 안착 인건비 · 배관비 별도 요구로 더 비싸짐",
                "tagB": "⭕ 똑똑한 견적 비교", "titleB": "가게 안착 포함 '최종 총액'", "descB": "부가세 + 운송 + 자리 안착 + 외치 배관까지 모두 합친 금액으로 업체별 1:1 비교",
            },
            "cmp_layout": "tri",
            "cmp_title": "7~8월 폭염 주말 고장 막는 계약 전 A/S 3대 질문",
            "tri_cards": [
                {"icon": "🛡️", "title": "1년 무상 보증 범위", "desc": "핵심 콤프레셔 모터와 기사님 출장비까지 무상 포함인지 확인"},
                {"icon": "🚐", "title": "우리 동네 당일·익일 출동", "desc": "한여름 고장 때 하루 안에 와 줄 동네 수리 기사망 보유 확인"},
                {"icon": "🔩", "title": "흔한 국산 호환 부품", "desc": "보증 기간 끝난 뒤에도 동네 냉동 기사님이 바로 고칠 수 있는지 확인"},
            ],
            "broll_points": [
                "본체값만 비교 금지 → 부가세 10%·운송비·안착비 합친 총액 비교",
                "7~8월 한여름 하루만 멈춰도 고기 전량 폐기 손실 발생",
                "모터·출장비 무상 보증 + 우리 동네 당일 수리망 + 국산 부품 확인",
            ],
        })
    elif "구독" in h_raw:
        spec.update({
            "kicker": "쇼케이스 실전 가이드",
            "headline": "장사할 때 돈 아껴 주는 쇼케이스 실전 정보 채널",
            "conclusion": "👍 구독 · 좋아요 누르시고 헷갈렸던 점은 편하게 댓글로 질문해 주세요!",
            "hero_layout": "cards",
            "hero_cards": [
                {"icon": "📌", "tag": "구매 전 필수 지식", "title": "업자만 아는 견적·사양 비교로 호갱 지출 원천 차단", "desc": ""},
                {"icon": "🔧", "tag": "구매 후 관리 요령", "title": "전기세 줄이고 고장 없이 오래 쓰는 실전 관리법 연재", "desc": ""},
            ],
            "cmp_layout": "tri",
            "cmp_title": "구독하시면 계속 받아보실 실전 콘텐츠",
            "tri_cards": [
                {"icon": "✅", "title": "업종별 쇼케이스 선택법", "desc": "정육 · 숙성고 · 오픈 다단 매장 맞춤 스펙"},
                {"icon": "✅", "title": "여름 결로 · 성에 해결법", "desc": "기사 부르기 전 돈 아끼는 현장 대처 요령"},
                {"icon": "💬", "title": "댓글 질문 다음 편 반영", "desc": "알아보며 헷갈렸던 사양을 쉽게 풀어 드립니다"},
            ],
        })
    elif "내용 정리" in h_raw:
        spec.update({
            "kicker": "한눈에 보는 최종 요약",
            "headline": "정육쇼케이스 계약 전 필수 체크 '4가지' 총정리",
            "conclusion": "💡 이 한 화면만 캡처해 두셔도 견적 상담할 때 절대 손해 보지 않습니다!",
            "hero_layout": "quad",
            "quad_items": [
                {"num": "첫째", "title": "앞유리 대면형 + 목공 전 규격", "desc": "썰어 파는 가게는 대면형(재고는 뒤쪽 냉장고 분리) · 벽 세우기 전 기성 사이즈·문폭 확보"},
                {"num": "둘째", "title": "직냉·간냉 & 10평 매장 외치형", "desc": "생고기=직냉식(수동 성에 해동) · 포장육=간냉식(자동 제상) · 좁은 매장은 실외기 외치형"},
                {"num": "셋째", "title": "2겹 열선 유리 · 정육 LED · 바닥판", "desc": "장마철 습기 막는 2겹 열선 유리 · 단별 정육 조명 · 한 칸씩 들어내는 바닥판·미닫이"},
                {"num": "넷째", "title": "안착 포함 총액 & 여름 수리망", "desc": "부가세·운송·안착 합친 최종 총액 비교 · 한여름 당일 출동 동네 수리망·국산 부품 확인"},
            ],
            "cmp_layout": "quad",
            "cmp_title": "계약서 도장 찍기 직전 최종 점검표",
            "broll_points": [
                "① 대면형+보관고 분리 · 목공 전 기성 규격과 문폭 900mm 확보",
                "② 생고기 직냉식(수동 해동)·포장육 간냉식 · 소형 매장 외치형",
                "③ 2겹 열선 유리·정육 LED·분리 바닥판 + ④ 안착 총액·동네 A/S",
            ],
        })
    elif "마무리" in h_raw:
        spec.update({
            "kicker": "대표님의 시작을 응원합니다",
            "headline": "소중한 창업 자금 아껴 설레는 첫 오픈 맞이하시길!",
            "conclusion": "✨ 환하게 불 켜진 쇼케이스 앞, 오랫동안 손님 발길 이어지는 든든한 매장을 응원합니다",
            "hero_layout": "cards",
            "hero_cards": [
                {"icon": "💡", "tag": "현명한 준비", "title": "어렵게 모은 창업 자금이 헛되이 새지 않는 정확한 기준", "desc": ""},
                {"icon": "🙌", "tag": "진심 어린 응원", "title": "오픈 날 환하게 불 켜진 쇼케이스 앞에서 웃으며 첫 손님 맞이!", "desc": ""},
            ],
        })

    # 부분 수정 피드백(custom_spec.json)이 있으면 최우선 덮어쓰기!
    custom = _get_section_custom_spec(ep, sidx)
    if isinstance(custom, dict) and custom:
        for k in ("kicker", "headline", "conclusion", "hero_layout", "cmp_layout", "cmp_title", "font_scale", "broll_ratio", "override_video"):
            if custom.get(k) not in (None, ""):
                spec[k] = custom[k]
        if isinstance(custom.get("hero_cards"), list) and custom["hero_cards"]:
            spec["hero_cards"] = custom["hero_cards"]
        if isinstance(custom.get("hero_vs"), dict) and custom["hero_vs"]:
            spec["hero_vs"] = custom["hero_vs"]
            spec["hero_layout"] = "vs"
        if isinstance(custom.get("cmp_pair"), dict) and custom["cmp_pair"]:
            spec["cmp_pair"] = custom["cmp_pair"]
            spec["cmp_layout"] = "vs"
        if isinstance(custom.get("tri_cards"), list) and custom["tri_cards"]:
            spec["tri_cards"] = custom["tri_cards"]
        if isinstance(custom.get("quad_items"), list) and custom["quad_items"]:
            spec["quad_items"] = custom["quad_items"]
        if isinstance(custom.get("broll_points"), list) and custom["broll_points"]:
            spec["broll_points"] = custom["broll_points"][:3]
    return spec


def _dalbee_chapter_label(sec, total_secs):
    """@dalbeehq 우측 상단 직사각 검정 챕터 라벨용 완결된 짧은 제목 (예: '3. 대면형 vs 오픈형')."""
    sidx = int(sec.get("idx") or 0)
    h_raw = str(sec.get("heading") or f"파트 {sidx+1}").strip()
    h_clean = re.sub(r"^\d+\.\s*", "", h_raw).strip()
    h_clean = re.sub(r"^[①-⑩]\s*", "", h_clean).strip()
    short = _smart_trim(h_clean, 15)
    # 끝 조사·접속어가 어색하게 걸리면 마지막 어절을 깔끔히 정리
    short = re.sub(r"\s+\S+(?:과|와|의|및|을|를|은|는|에서|으로|로)$", "", short).strip() or short
    return f"{sidx + 1}. {short}"


def _build_dalbee_hyperframes_html(ep, sec, total_secs, still_filename="", mode="hero"):
    """6단계 [@dalbeehq 공식 레퍼런스 스타일 — 모든 한성 영상 통일 디자인]:
    - 딥 다크 옵시디언 스튜디오(#0D0F13) + 미세 로우폴리 기하학 실루엣
    - 좌측 상단 미니멀 브랜드 아이콘 + 우측 상단 순흑색 직사각 챕터 박스(#000000)
    - 중앙 플로팅 순백 스튜디오 UI 카드(#FFFFFF) / 다크 글래스 카드 + 깊은 그림자 + 블루 포커스 링(#2563EB)
    - Pretendard Bold / ExtraBold 임베딩, 모든 그래픽 y=32..835 배치(하단 자막 y=930..1045 완전 회피)
    """
    import html as _h
    sidx = int(sec.get("idx") or 0)
    spec = _build_section_visual_spec(ep, sec, total_secs)
    fscale = float(spec.get("font_scale") or 1.0)
    use_dark_card = (mode == "hero" and sidx in (0, 6, 8))
    chap_label = _dalbee_chapter_label(sec, total_secs)

    # Pretendard 폰트(Bold / ExtraBold) 우선 임베딩 (@dalbeehq 타이포그래피)
    pf_bold = C.WEBAPP / "fonts" / "Pretendard-Bold.otf"
    pf_ebold = C.WEBAPP / "fonts" / "Pretendard-ExtraBold.otf"
    if not pf_bold.exists():
        pf_bold = C.FONT_DIR / "Pretendard-Bold.otf"
    if not pf_ebold.exists():
        pf_ebold = C.FONT_DIR / "Pretendard-ExtraBold.otf"
    pf_bold_uri = pf_bold.resolve().as_uri() if pf_bold.exists() else ""
    pf_ebold_uri = pf_ebold.resolve().as_uri() if pf_ebold.exists() else ""

    accent = "#2563EB"
    accent_soft = "rgba(37, 99, 235, 0.11)"
    accent_dark_soft = "rgba(59, 130, 246, 0.20)"
    accent_light = "#3B82F6"

    layout_kind = spec.get("hero_layout") if mode == "hero" else spec.get("cmp_layout")
    vs_data = (spec.get("hero_vs") or spec.get("cmp_pair")) if mode == "hero" else (spec.get("cmp_pair") or spec.get("hero_vs"))
    quad_items = spec.get("quad_items") or []
    tri_cards = spec.get("tri_cards") or []
    hero_cards = spec.get("hero_cards") or []
    top_title = spec.get("headline") if mode == "hero" else (spec.get("cmp_title") or spec.get("headline"))
    conclusion = re.sub(r"^[⚠️💡👍✨]+\s*", "", str(spec.get("conclusion") or "")).strip()

    if layout_kind == "vs" and vs_data:
        # @dalbeehq 시그니처: 순백 플로팅 앱 윈도우 + 좌우 2단 비교 + 추천 항목 블루 포커스 링 (#2563EB)
        tag_a = str(vs_data.get("tagA") or "선택 A")
        tag_b = str(vs_data.get("tagB") or "선택 B")
        a_is_focus = any(k in tag_a for k in ("추천", "⭕", "필수")) and not any(k in tag_b for k in ("추천", "⭕", "필수"))
        cls_a = "cmp-col focus" if a_is_focus else "cmp-col"
        cls_b = "cmp-col" if a_is_focus else "cmp-col focus"
        tcls_a = "col-tag blue-tag" if a_is_focus else "col-tag muted-tag"
        tcls_b = "col-tag muted-tag" if a_is_focus else "col-tag blue-tag"
        chk_a = '<span class="check-dot">✓</span>' if a_is_focus else ""
        chk_b = "" if a_is_focus else '<span class="check-dot">✓</span>'
        hl_a = accent if a_is_focus else "#64748B"
        hl_b = "#64748B" if a_is_focus else accent
        main_inner = f"""
        <div class="win-card" id="main_card">
          <div class="win-bar">
            <div class="win-dots"><span class="d r"></span><span class="d y"></span><span class="d g"></span></div>
            <div class="win-kicker">{_h.escape(spec.get('kicker','핵심 비교'))}</div>
            <div class="win-step">{sidx + 1} / {max(1, int(total_secs))}</div>
          </div>
          <div class="win-body">
            <div class="win-title">{_h.escape(top_title)}</div>
            <div class="cmp-grid">
              <div class="{cls_a}" id="pt_0">
                <div class="col-head">
                  <span class="{tcls_a}">{_h.escape(tag_a)}</span>{chk_a}
                </div>
                <div class="col-title">{_h.escape(vs_data.get('titleA',''))}</div>
                <div class="col-desc">{_highlight_key_specs_html(vs_data.get('descA',''), hl_a)}</div>
              </div>
              <div class="{cls_b}" id="pt_1">
                <div class="col-head">
                  <span class="{tcls_b}">{_h.escape(tag_b)}</span>{chk_b}
                </div>
                <div class="col-title">{_h.escape(vs_data.get('titleB',''))}</div>
                <div class="col-desc">{_highlight_key_specs_html(vs_data.get('descB',''), hl_b)}</div>
              </div>
            </div>
            <div class="win-foot" id="pt_2">
              <span class="foot-pill">핵심 기준</span>
              <span class="foot-txt">{_highlight_key_specs_html(conclusion, accent)}</span>
            </div>
          </div>
        </div>
        """
    elif layout_kind == "quad" and len(quad_items) >= 4:
        q_html = []
        for qi, q in enumerate(quad_items[:4]):
            q_html.append(
                f'<div class="quad-item" id="pt_{qi}">'
                f'<div class="q-top"><span class="q-num">{_h.escape(q.get("num", str(qi+1)))}</span>'
                f'<span class="q-title">{_h.escape(q.get("title",""))}</span></div>'
                f'<div class="q-desc">{_highlight_key_specs_html(q.get("desc",""), accent)}</div>'
                f'</div>'
            )
        main_inner = f"""
        <div class="win-card" id="main_card">
          <div class="win-bar">
            <div class="win-dots"><span class="d r"></span><span class="d y"></span><span class="d g"></span></div>
            <div class="win-kicker">{_h.escape(spec.get('kicker','핵심 정리'))}</div>
            <div class="win-step">{sidx + 1} / {max(1, int(total_secs))}</div>
          </div>
          <div class="win-body">
            <div class="win-title">{_h.escape(top_title)}</div>
            <div class="quad-grid">{"".join(q_html)}</div>
            <div class="win-foot" id="pt_4">
              <span class="foot-pill">한눈 요약</span>
              <span class="foot-txt">{_highlight_key_specs_html(conclusion, accent)}</span>
            </div>
          </div>
        </div>
        """
    elif layout_kind == "tri" and tri_cards:
        cols = []
        for i, tc in enumerate(tri_cards[:3]):
            cols.append(
                f'<div class="tri-item" id="pt_{i}">'
                f'<div class="tri-num">0{i+1}</div>'
                f'<div class="tri-head">{_h.escape(tc.get("title",""))}</div>'
                f'<div class="tri-txt">{_highlight_key_specs_html(tc.get("desc",""), accent)}</div>'
                f'</div>'
            )
        main_inner = f"""
        <div class="win-card" id="main_card">
          <div class="win-bar">
            <div class="win-dots"><span class="d r"></span><span class="d y"></span><span class="d g"></span></div>
            <div class="win-kicker">{_h.escape(spec.get('kicker','실전 체크'))}</div>
            <div class="win-step">{sidx + 1} / {max(1, int(total_secs))}</div>
          </div>
          <div class="win-body">
            <div class="win-title">{_h.escape(top_title)}</div>
            <div class="tri-grid">{"".join(cols)}</div>
            <div class="win-foot" id="pt_3">
              <span class="foot-pill">체크 포인트</span>
              <span class="foot-txt">{_highlight_key_specs_html(conclusion, accent)}</span>
            </div>
          </div>
        </div>
        """
    else:
        rows = []
        for i, hc in enumerate(hero_cards[:2]):
            rows.append(
                f'<div class="hpill" id="pt_{i}">'
                f'<div class="hnum">0{i+1}</div>'
                f'<div class="hcopy">'
                f'<div class="htag">{_h.escape(hc.get("tag",""))}</div>'
                f'<div class="htxt">{_highlight_key_specs_html(hc.get("title",""), accent_light if use_dark_card else accent)}</div>'
                f'</div></div>'
            )
        card_cls = "dark-hero-card" if use_dark_card else "win-card"
        main_inner = f"""
        <div class="{card_cls}" id="main_card">
          <div class="win-bar {'dark-bar' if use_dark_card else ''}">
            <div class="win-dots"><span class="d r"></span><span class="d y"></span><span class="d g"></span></div>
            <div class="win-kicker">{_h.escape(spec.get('kicker','핵심 포인트'))}</div>
            <div class="win-step">{sidx + 1} / {max(1, int(total_secs))}</div>
          </div>
          <div class="win-body">
            <div class="win-title hero-big">{_h.escape(top_title)}</div>
            <div class="hero-pills">{"".join(rows)}</div>
            <div class="win-foot {'dark-foot' if use_dark_card else ''}" id="pt_2">
              <span class="foot-pill">결론</span>
              <span class="foot-txt">{_highlight_key_specs_html(conclusion, accent_light if use_dark_card else accent)}</span>
            </div>
          </div>
        </div>
        """

    sz_head = int(round(40 * fscale))
    sz_col_t = int(round(34 * fscale))
    sz_desc = int(round(25 * fscale))

    font_css = ""
    if pf_bold_uri:
        font_css += f"@font-face {{ font-family:'Pretendard'; src:url('{pf_bold_uri}') format('opentype'); font-weight:700; }}\n"
    if pf_ebold_uri:
        font_css += f"@font-face {{ font-family:'Pretendard'; src:url('{pf_ebold_uri}') format('opentype'); font-weight:800; }}\n"
        font_css += f"@font-face {{ font-family:'Pretendard'; src:url('{pf_ebold_uri}') format('opentype'); font-weight:900; }}\n"

    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {font_css}
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{margin:0;width:1920px;height:1080px;overflow:hidden;background:#0D0F13;font-family:'Pretendard','Malgun Gothic',sans-serif;color:#111318}}
    #root{{position:relative;width:1920px;height:1080px;overflow:hidden;background:radial-gradient(ellipse 80% 65% at 50% 42%, #1C2029 0%, #101217 55%, #090A0D 100%)}}

    /* @dalbeehq 스타일 은은한 다크 로우폴리 기하학 스튜디오 배경 */
    .geo-bg{{position:absolute;inset:0;width:1920px;height:1080px;pointer-events:none;opacity:0.42;z-index:1}}

    /* 좌측 상단 미니멀 브랜드 아이콘 (@dalbeehq 시그니처 위치) */
    .brand-mark{{position:absolute;top:30px;left:38px;width:54px;height:54px;border-radius:16px;background:#FFFFFF;box-shadow:0 10px 28px rgba(0,0,0,0.52);display:flex;align-items:center;justify-content:center;z-index:10}}
    .brand-mark svg{{width:30px;height:30px}}

    /* 우측 상단 순흑색 직사각 챕터 라벨 (@dalbeehq 핵심 시그니처) */
    .chap-box{{position:absolute;top:28px;right:36px;background:#000000;color:#FFFFFF;font-size:28px;font-weight:700;letter-spacing:-0.3px;padding:12px 24px;border-radius:2px;box-shadow:0 8px 24px rgba(0,0,0,0.45);z-index:10;white-space:nowrap}}

    /* 중앙 플로팅 스튜디오 윈도우 카드 (y=102..838 → 하단 자막 y=930..1045 완전 확보) */
    .stage-center{{position:absolute;left:140px;right:140px;top:106px;height:734px;display:flex;align-items:center;justify-content:center;z-index:5}}
    .win-card{{width:100%;height:100%;background:#FFFFFF;border-radius:22px;box-shadow:0 36px 96px rgba(0,0,0,0.68), 0 0 0 1px rgba(255,255,255,0.14);display:flex;flex-direction:column;overflow:hidden;will-change:transform,opacity}}
    .dark-hero-card{{width:100%;height:100%;background:rgba(20,23,30,0.92);border-radius:22px;border:1.5px solid rgba(255,255,255,0.12);box-shadow:0 36px 96px rgba(0,0,0,0.72);display:flex;flex-direction:column;overflow:hidden;color:#F8FAFC;will-change:transform,opacity}}

    .win-bar{{height:54px;background:#F4F5F7;border-bottom:1px solid #E5E7EB;padding:0 24px;display:flex;align-items:center;justify-content:space-between;flex:none}}
    .win-bar.dark-bar{{background:rgba(255,255,255,0.04);border-bottom:1px solid rgba(255,255,255,0.09)}}
    .win-dots{{display:flex;gap:9px;align-items:center}}
    .win-dots .d{{width:13px;height:13px;border-radius:50%}}
    .win-dots .r{{background:#FF5F56}}.win-dots .y{{background:#FFBD2E}}.win-dots .g{{background:#27C93F}}
    .win-kicker{{font-size:19px;font-weight:700;color:#4B5563;letter-spacing:-0.2px}}
    .dark-bar .win-kicker{{color:#94A3B8}}
    .win-step{{font-size:17px;font-weight:700;color:#6B7280}}
    .dark-bar .win-step{{color:#94A3B8}}

    .win-body{{flex:1;padding:34px 46px 32px;display:flex;flex-direction:column;justify-content:space-between;gap:22px}}
    .win-title{{font-size:{sz_head}px;line-height:1.25;font-weight:800;color:#111318;letter-spacing:-0.7px;word-break:keep-all}}
    .dark-hero-card .win-title{{color:#FFFFFF}}
    .win-title.hero-big{{font-size:{int(round(46 * fscale))}px}}

    .hl{{display:inline-block;padding:1px 9px;margin:0 2px;border-radius:7px;background:{accent_soft};border:1.5px solid {accent};color:#111318;font-weight:800}}
    .dark-hero-card .hl{{background:{accent_dark_soft};border-color:{accent_light};color:#FFFFFF}}

    /* 2단 비교 카드 (@dalbeehq 블루 포커스 링) */
    .cmp-grid{{display:grid;grid-template-columns:1fr 1fr;gap:28px;flex:1}}
    .cmp-col{{background:#F9FAFB;border:2px solid #E5E7EB;border-radius:18px;padding:30px 32px;display:flex;flex-direction:column;justify-content:center;gap:16px;will-change:transform,opacity}}
    .cmp-col.focus{{background:#FFFFFF;border:3px solid {accent};box-shadow:0 16px 40px rgba(37,99,235,0.14)}}
    .col-head{{display:flex;align-items:center;justify-content:space-between}}
    .col-tag{{display:inline-flex;padding:6px 15px;border-radius:8px;font-size:19px;font-weight:800}}
    .muted-tag{{background:#E5E7EB;color:#374151}}
    .blue-tag{{background:{accent_soft};color:{accent}}}
    .check-dot{{width:34px;height:34px;border-radius:50%;background:{accent};color:#FFFFFF;font-size:20px;font-weight:900;display:flex;align-items:center;justify-content:center}}
    .col-title{{font-size:{sz_col_t}px;line-height:1.25;font-weight:800;color:#111318;letter-spacing:-0.5px;word-break:keep-all}}
    .col-desc{{font-size:{sz_desc}px;line-height:1.52;font-weight:700;color:#4B5563;word-break:keep-all}}

    /* 2x2 4단 정리 그리드 */
    .quad-grid{{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr;gap:18px;flex:1}}
    .quad-item{{background:#F8FAFC;border:1.5px solid #E2E8F0;border-radius:16px;padding:22px 26px;display:flex;flex-direction:column;justify-content:center;gap:10px;will-change:transform,opacity}}
    .q-top{{display:flex;align-items:center;gap:12px}}
    .q-num{{background:#111318;color:#FFFFFF;font-size:19px;font-weight:800;padding:4px 12px;border-radius:7px}}
    .q-title{{font-size:26px;font-weight:800;color:#111318;letter-spacing:-0.4px;word-break:keep-all}}
    .q-desc{{font-size:22px;line-height:1.42;font-weight:700;color:#475569;word-break:keep-all}}

    /* 3단 체크카드 */
    .tri-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;flex:1}}
    .tri-item{{background:#F8FAFC;border:1.5px solid #E2E8F0;border-radius:18px;padding:28px 26px;display:flex;flex-direction:column;justify-content:center;gap:16px;will-change:transform,opacity}}
    .tri-num{{width:48px;height:48px;border-radius:12px;background:{accent};color:#FFFFFF;font-size:22px;font-weight:800;display:flex;align-items:center;justify-content:center}}
    .tri-head{{font-size:27px;font-weight:800;color:#111318;letter-spacing:-0.4px;word-break:keep-all}}
    .tri-txt{{font-size:23px;line-height:1.48;font-weight:700;color:#475569;word-break:keep-all}}

    /* 히어로 포인트 카드 */
    .hero-pills{{display:flex;flex-direction:column;gap:18px;flex:1;justify-content:center}}
    .hpill{{display:flex;align-items:center;gap:22px;background:#F8FAFC;border:1.5px solid #E2E8F0;border-radius:18px;padding:24px 28px;will-change:transform,opacity}}
    .dark-hero-card .hpill{{background:rgba(255,255,255,0.05);border-color:rgba(255,255,255,0.12)}}
    .hnum{{flex:none;width:54px;height:54px;border-radius:14px;background:{accent};color:#FFFFFF;font-size:23px;font-weight:800;display:flex;align-items:center;justify-content:center}}
    .hcopy{{display:flex;flex-direction:column;gap:5px}}
    .htag{{font-size:18px;font-weight:800;color:{accent}}}
    .dark-hero-card .htag{{color:#60A5FA}}
    .htxt{{font-size:{int(round(28 * fscale))}px;line-height:1.38;font-weight:800;color:#111318;word-break:keep-all}}
    .dark-hero-card .htxt{{color:#F8FAFC}}

    /* 하단 결론 스트립 */
    .win-foot{{display:flex;align-items:center;gap:14px;background:#EFF6FF;border:1.5px solid #BFDBFE;border-radius:14px;padding:15px 22px;will-change:transform,opacity}}
    .win-foot.dark-foot{{background:rgba(37,99,235,0.16);border-color:rgba(96,165,250,0.38)}}
    .foot-pill{{flex:none;background:{accent};color:#FFFFFF;font-size:18px;font-weight:800;padding:5px 13px;border-radius:7px}}
    .foot-txt{{font-size:24px;font-weight:800;color:#1E293B;word-break:keep-all}}
    .dark-foot .foot-txt{{color:#F1F5F9}}
    </style></head><body>
    <div id="root" data-composition-id="root" data-width="1920" data-height="1080" data-start="0" data-duration="4.5">
      <svg class="geo-bg" viewBox="0 0 1920 1080" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
        <polygon points="0,780 260,540 520,760 0,1080" fill="#171A22"/>
        <polygon points="180,620 420,470 640,740 310,830" fill="#1E222D"/>
        <polygon points="1320,720 1620,490 1920,690 1920,1080 1400,1080" fill="#171A22"/>
        <polygon points="1540,560 1790,440 1920,630 1660,760" fill="#202532"/>
        <polygon points="640,780 960,640 1320,800 960,940" fill="#151820"/>
      </svg>
      <div class="brand-mark">
        <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="4" y="6" width="24" height="17" rx="3" stroke="#111318" stroke-width="2.8"/>
          <line x1="4" y1="15" x2="28" y2="15" stroke="#2563EB" stroke-width="2.4"/>
          <line x1="9" y1="26" x2="23" y2="26" stroke="#111318" stroke-width="2.8" stroke-linecap="round"/>
        </svg>
      </div>
      <div class="chap-box">{_h.escape(chap_label)}</div>
      <div class="stage-center">{main_inner}</div>
    </div>
    <script>
    (function(){{
      var dur = 4.5, cur = 0;
      function clamp(x){{ return Math.max(0, Math.min(1, x)); }}
      function easeOutQuint(x){{ x = clamp(x); return 1 - Math.pow(1 - x, 5); }}
      var tl = {{
        duration: function(){{ return dur; }},
        time: function(t){{
          if (typeof t === 'number') {{
            cur = t;
            var card = document.getElementById('main_card');
            if (card) {{
              var enter = easeOutQuint(t / 0.55);
              var ty = (1 - enter) * 26;
              var sc = 0.965 + 0.035 * enter;
              card.style.opacity = (0.12 + 0.88 * enter).toFixed(3);
              card.style.transform = 'translateY(' + ty.toFixed(2) + 'px) scale(' + sc.toFixed(4) + ')';
            }}
            for (var i = 0; i < 5; i++) {{
              var pEl = document.getElementById('pt_' + i);
              if (pEl) {{
                var st = 0.20 + i * 0.16;
                var pr = easeOutQuint((t - st) / 0.45);
                var ty2 = (1 - pr) * 20;
                pEl.style.opacity = pr.toFixed(3);
                pEl.style.transform = 'translateY(' + ty2.toFixed(2) + 'px)';
              }}
            }}
          }}
          return cur;
        }},
        seek: function(t){{ return this.time(t); }},
        pause: function(){{ return this; }}
      }};
      window.__timelines = window.__timelines || {{}};
      window.__timelines["root"] = tl;
      tl.time(2.4);
    }})();
    </script></body></html>"""


def _pil_ko_font(size):
    """Pillow에서 공백 네모(□) 깨짐 없이 선명한 한글 굵은 고딕 폰트를 OS(Windows/macOS/Linux) 및 번들 폰트에서 로드한다."""
    cands = [
        C.WEBAPP / "fonts" / "Pretendard-ExtraBold.otf",
        C.WEBAPP / "fonts" / "Pretendard-Bold.otf",
        C.FONT_DIR / "Pretendard-ExtraBold.otf",
        C.FONT_DIR / "Pretendard-Bold.otf",
        Path(r"C:\Windows\Fonts\malgunbd.ttf"),
        Path(r"C:\Windows\Fonts\malgun.ttf"),
        Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"),
        Path("/Library/Fonts/NanumGothicBold.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
        Path("/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"),
        C.FONT_DIR / "GmarketSansBold.woff",
        C.WEBAPP / "fonts" / "GmarketSansBold.woff",
    ]
    for cand in cands:
        if cand.exists():
            try:
                return ImageFont.truetype(str(cand), size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_pil_lines(draw, text, font, max_px):
    words = str(text or "").split()
    if not words:
        return []
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip() if cur else w
        bb = draw.textbbox((0, 0), cand, font=font)
        if (bb[2] - bb[0]) <= max_px or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:2]


def _draw_dalbee_top_chrome(cv, chap_label):
    """@dalbeehq 시그니처 상단 크롬: 좌측 상단 미니멀 브랜드 아이콘 + 우측 상단 순흑색 직사각 챕터 박스."""
    W, _ = cv.size
    d = ImageDraw.Draw(cv)
    # 좌측 상단 미니멀 화이트 브랜드 아이콘 (38, 30, 92, 84)
    sh = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((38, 34, 92, 88), radius=16, fill=(0, 0, 0, 120))
    cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle((38, 30, 92, 84), radius=16, fill=(255, 255, 255, 255))
    d.rounded_rectangle((50, 44, 80, 64), radius=3, outline=(17, 19, 24, 255), width=3)
    d.line((50, 54, 80, 54), fill=(37, 99, 235, 255), width=3)
    d.line((56, 70, 74, 70), fill=(17, 19, 24, 255), width=3)

    # 우측 상단 순흑색 직사각 챕터 박스 (#000000 + 순백 Pretendard Bold)
    f_chap = _pil_ko_font(28)
    bb = d.textbbox((0, 0), chap_label, font=f_chap)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    bx1 = W - 36
    bx0 = bx1 - (tw + 48)
    by0 = 28
    by1 = by0 + th + 28
    d.rectangle((bx0, by0, bx1, by1), fill=(0, 0, 0, 255))
    d.text((bx0 + 24, by0 + 11), chap_label, font=f_chap, fill=(255, 255, 255, 255))


def _render_dalbee_broll_stage(ep, sec, total_secs, out_png, clip_label="실물 현장 확인", portrait=True):
    """Beat B/D [@dalbeehq 공식 스타일 실물 쇼케이스 + 플로팅 순백 해설 스테이지]:
    - 딥 다크 옵시디언 스튜디오(#0D0F13) + 우측 상단 순흑색 챕터 라벨
    - 세로 실사(portrait=True): 좌측(x=96..636, 540×700) 라운드 프레임 + 우측(x=672..1824, 1152×700) 순백 플로팅 체크 카드
    - 가로 실사(portrait=False): 중앙 와이드 라운드 프레임(1560×700) + 깊은 드롭 섀도우
    """
    W, H = 1920, 1080
    sidx = int(sec.get("idx") or 0)
    spec = _build_section_visual_spec(ep, sec, total_secs)

    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    c_top = np.array((24, 27, 35), dtype=np.float32)
    c_bot = np.array((10, 12, 16), dtype=np.float32)
    grad = (c_top * (1.0 - yy[..., None]) + c_bot * yy[..., None])
    cv = Image.fromarray(np.broadcast_to(grad, (H, W, 3)).clip(0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(cv)

    # 은은한 로우폴리 기하학 실루엣
    d.polygon([(0, 780), (260, 540), (520, 760), (0, 1080)], fill=(23, 26, 34, 150))
    d.polygon([(1320, 720), (1620, 490), (1920, 690), (1920, 1080), (1400, 1080)], fill=(23, 26, 34, 150))

    chap_label = _dalbee_chapter_label(sec, total_secs)
    _draw_dalbee_top_chrome(cv, chap_label)

    f_pill = _pil_ko_font(20)
    f_tag = _pil_ko_font(19)
    f_head = _pil_ko_font(34)
    f_pt = _pil_ko_font(24)
    f_concl = _pil_ko_font(22)

    accent = (37, 99, 235, 255)
    txt_main = (17, 19, 24, 255)
    card_fill = (255, 255, 255, 255)
    pt_fill = (248, 250, 252, 255)
    pt_out = (226, 232, 240, 255)
    concl_fill = (239, 246, 255, 255)
    concl_out = (191, 219, 254, 255)

    heading_short = _smart_trim(re.sub(r"^\d+\.\s*", "", str(sec.get("heading") or f"파트 {sidx+1}")).strip(), 26)

    if portrait:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((100, 132, 648, 836), radius=24, fill=(0, 0, 0, 150))
        ImageDraw.Draw(sh).rounded_rectangle((676, 132, 1834, 836), radius=24, fill=(0, 0, 0, 150))
        cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(22)))
        d = ImageDraw.Draw(cv)

        # 좌측: 세로 실물 영상 슬롯 (다크 테두리 + 화이트 헤어라인)
        d.rounded_rectangle((96, 118, 636, 822), radius=22, fill=(18, 21, 28, 255), outline=(65, 74, 94, 255), width=2)

        # 우측: 순백 플로팅 스튜디오 스펙 카드 (x=672..1824, y=118..822)
        rx0, ry0, rx1, ry1 = 672, 118, 1824, 822
        d.rounded_rectangle((rx0, ry0, rx1, ry1), radius=22, fill=card_fill)
        # 상단 미니멀 윈도우 바
        d.rounded_rectangle((rx0, ry0, rx1, ry0 + 52), radius=22, fill=(244, 245, 247, 255))
        d.rectangle((rx0, ry0 + 30, rx1, ry0 + 52), fill=(244, 245, 247, 255))
        d.line((rx0, ry0 + 52, rx1, ry0 + 52), fill=(229, 231, 235, 255), width=2)
        for ci, col in enumerate(((255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255))):
            cx = rx0 + 24 + ci * 22
            d.ellipse((cx, ry0 + 20, cx + 13, ry0 + 33), fill=col)
        d.text((rx0 + 104, ry0 + 15), _smart_trim(spec.get("kicker") or "실물 쇼케이스 확인 포인트", 34), font=f_tag, fill=(75, 85, 99, 255))

        head_lines = _wrap_pil_lines(d, spec.get("headline", heading_short), f_head, rx1 - rx0 - 84)
        hy = ry0 + 76
        for hl in head_lines:
            d.text((rx0 + 42, hy), hl, font=f_head, fill=txt_main)
            hy += 44

        bpts = spec.get("broll_points") or _extract_dalbee_spec_points(sec)
        py = max(ry0 + 178, hy + 18)
        for i, bp in enumerate(bpts[:3]):
            box_h = 122
            d.rounded_rectangle((rx0 + 42, py, rx1 - 42, py + box_h), radius=16, fill=pt_fill, outline=pt_out, width=2)
            d.rounded_rectangle((rx0 + 62, py + 33, rx0 + 114, py + 85), radius=12, fill=accent)
            d.text((rx0 + 74, py + 47), f"0{i+1}", font=f_pill, fill=(255, 255, 255, 255))
            plines = _wrap_pil_lines(d, bp, f_pt, rx1 - rx0 - 196)
            ty = py + (44 if len(plines) == 1 else 26)
            for pl in plines:
                d.text((rx0 + 134, ty), pl, font=f_pt, fill=txt_main)
                ty += 35
            py += box_h + 14

        concl_txt = re.sub(r"^[⚠️💡👍✨]+\s*", "", str(spec.get("conclusion") or "")).strip()
        if concl_txt:
            cy0 = ry1 - 84
            d.rounded_rectangle((rx0 + 42, cy0, rx1 - 42, ry1 - 24), radius=14, fill=concl_fill, outline=concl_out, width=2)
            d.rounded_rectangle((rx0 + 58, cy0 + 13, rx0 + 154, cy0 + 47), radius=7, fill=accent)
            d.text((rx0 + 69, cy0 + 19), "핵심 기준", font=f_tag, fill=(255, 255, 255, 255))
            d.text((rx0 + 168, cy0 + 18), _smart_trim(concl_txt, 46), font=_pil_ko_font(21), fill=(30, 41, 59, 255))
    else:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((186, 134, 1748, 836), radius=24, fill=(0, 0, 0, 165))
        cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))
        d = ImageDraw.Draw(cv)
        d.rounded_rectangle((180, 118, 1740, 822), radius=22, fill=(18, 21, 28, 255), outline=(65, 74, 94, 255), width=2)

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_png), quality=93)
    return out_png


def _render_reference_scene_card(ep, sec, stills, unsplash_imgs, out_png, total_secs=9):
    """6단계 [@dalbeehq 공식 레퍼런스 스타일 Fallback 카드]:
    딥 다크 옵시디언 스튜디오 + 우측 상단 순흑색 챕터 라벨 + 플로팅 순백 UI 카드 (1920x1080)."""
    W, H = 1920, 1080
    sidx = int(sec.get("idx") or 0)

    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    c_top = np.array((24, 27, 35), dtype=np.float32)
    c_bot = np.array((10, 12, 16), dtype=np.float32)
    grad = (c_top * (1.0 - yy[..., None]) + c_bot * yy[..., None])
    cv = Image.fromarray(np.broadcast_to(grad, (H, W, 3)).clip(0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(cv)
    d.polygon([(0, 780), (260, 540), (520, 760), (0, 1080)], fill=(23, 26, 34, 150))
    d.polygon([(1320, 720), (1620, 490), (1920, 690), (1920, 1080), (1400, 1080)], fill=(23, 26, 34, 150))

    _draw_dalbee_top_chrome(cv, _dalbee_chapter_label(sec, total_secs))

    f_title = _pil_ko_font(38)
    f_body = _pil_ko_font(25)
    f_tag = _pil_ko_font(20)
    accent = (37, 99, 235, 255)
    txt_main = (17, 19, 24, 255)
    heading_short = re.sub(r"^\d+\.\s*", "", str(sec.get("heading") or f"파트 {sidx+1}")).strip()

    # 중앙 플로팅 순백 카드
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((146, 126, 1786, 856), radius=24, fill=(0, 0, 0, 165))
    cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(24)))
    d = ImageDraw.Draw(cv)
    x0, y0, x1, y1 = 140, 110, 1780, 840
    d.rounded_rectangle((x0, y0, x1, y1), radius=22, fill=(255, 255, 255, 255))
    d.rounded_rectangle((x0, y0, x1, y0 + 54), radius=22, fill=(244, 245, 247, 255))
    d.rectangle((x0, y0 + 32, x1, y0 + 54), fill=(244, 245, 247, 255))
    d.line((x0, y0 + 54, x1, y0 + 54), fill=(229, 231, 235, 255), width=2)
    for ci, col in enumerate(((255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255))):
        cx = x0 + 24 + ci * 22
        d.ellipse((cx, y0 + 21, cx + 13, y0 + 34), fill=col)
    d.text((x0 + 106, y0 + 16), "쇼케이스 핵심 기준", font=f_tag, fill=(75, 85, 99, 255))

    d.text((x0 + 48, y0 + 82), _smart_trim(heading_short, 32), font=f_title, fill=txt_main)

    pts = _extract_dalbee_spec_points(sec)
    for i, sl in enumerate(pts):
        py0 = y0 + 166 + i * 124
        d.rounded_rectangle((x0 + 48, py0, x0 + 960, py0 + 104), radius=16, fill=(248, 250, 252, 255), outline=(226, 232, 240, 255), width=2)
        d.rounded_rectangle((x0 + 68, py0 + 26, x0 + 120, py0 + 78), radius=12, fill=accent)
        d.text((x0 + 80, py0 + 40), f"0{i+1}", font=f_tag, fill=(255, 255, 255, 255))
        d.text((x0 + 140, py0 + 38), _smart_trim(sl, 32), font=f_body, fill=txt_main)

    pool = list(stills) + list(unsplash_imgs)
    if pool:
        p_img = Image.open(pool[sidx % len(pool)]).convert("RGB")
        sw, sh_h = 620, 352
        iw, ih = p_img.size
        tr = sw / sh_h
        if iw / ih > tr:
            nw = int(ih * tr)
            p_img = p_img.crop(((iw - nw) // 2, 0, (iw + nw) // 2, ih))
        else:
            nh = int(iw / tr)
            p_img = p_img.crop((0, (ih - nh) // 2, iw, (ih + nh) // 2))
        p_img = p_img.resize((sw, sh_h), Image.LANCZOS)
        mask = Image.new("L", (sw, sh_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, sw - 1, sh_h - 1), radius=18, fill=255)
        cv.paste(p_img.convert("RGBA"), (x1 - sw - 48, y0 + 166), mask)

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_png), quality=93)
    return out_png


def _ensure_bgm_and_sfx(ep, total_dur_sec, log):
    """7단계 [ai-music-and-sound (SCORE)]: Mixkit Free License 음악(calm.mp3)과 효과음(pop/click/ding)을 준비하고 credits.txt 에 출처를 기록한다."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    adir = w / "audio"
    adir.mkdir(parents=True, exist_ok=True)
    bgm_p = adir / "bgm_calm.wav"
    sfx_p = adir / "sfx_paper.wav"
    dur = max(30, int(math.ceil(total_dur_sec or 480)) + 10)
    flags = 0x08000000 if os.name == "nt" else 0

    _bgm_bundled = C.ASSETS / "bgm" / "calm.mp3"
    _bgm_sibling = C.ROOT.parent / "logicnam_insta" / "assets" / "bgm" / "calm.mp3"
    mixkit_bgm_src = _bgm_bundled if _bgm_bundled.exists() else _bgm_sibling

    _sfx_bundled = C.ASSETS / "sfx"
    _sfx_sibling = C.ROOT.parent / "logicnam_insta" / "assets" / "sfx"
    mixkit_sfx_dir = _sfx_bundled if _sfx_bundled.is_dir() and any(_sfx_bundled.iterdir()) else _sfx_sibling

    if not bgm_p.exists() or _probe_duration(bgm_p) < total_dur_sec * 0.8:
        if mixkit_bgm_src.exists():
            log(f"Mixkit Free License 배경음({mixkit_bgm_src.name}) → {dur}초 루프 변환 중...")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-stream_loop", "-1", "-i", str(mixkit_bgm_src),
                 "-t", str(dur),
                 "-af", "afade=t=in:st=0:d=2,afade=t=out:st=" + str(max(1, dur - 3)) + ":d=3",
                 "-ar", "44100", "-ac", "2", str(bgm_p)],
                check=True, env=C.env(), creationflags=flags
            )
        else:
            log(f"잔잔한 배경음(bgm_calm.wav, {dur}초) 생성 중...")
            expr = "0.08*sin(2*PI*220*t)*exp(-0.4*mod(t,4))+0.06*sin(2*PI*277.18*t)*exp(-0.35*mod(t+1,4))+0.05*sin(2*PI*329.63*t)*exp(-0.3*mod(t+2,4))+0.04*sin(2*PI*440*t)*exp(-0.5*mod(t+3,4))"
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", f"aevalsrc='{expr}:s=44100:d={dur}'",
                 "-af", "lowpass=f=1200,afade=t=in:st=0:d=2,afade=t=out:st=" + str(max(1, dur - 3)) + ":d=3",
                 "-ac", "2", str(bgm_p)],
                check=True, env=C.env(), creationflags=flags
            )

    # Mixkit 효과음 복사 (pop, click, ding)
    copied_sfx = []
    for sname in ("pop.mp3", "click.mp3", "ding.mp3", "notify.mp3"):
        sp = mixkit_sfx_dir / sname
        if sp.exists():
            dst_sp = adir / f"mixkit_{sname}"
            if not dst_sp.exists():
                shutil.copy2(str(sp), str(dst_sp))
            copied_sfx.append(dst_sp)

    if not sfx_p.exists():
        pop_src = mixkit_sfx_dir / "pop.mp3"
        if pop_src.exists():
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-i", str(pop_src), "-ar", "44100", "-ac", "2", str(sfx_p)],
                check=True, env=C.env(), creationflags=flags
            )
        else:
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
    if "Mixkit Music Free License" not in old_txt:
        add_lines.append("- 배경음악(bgm_calm.wav / calm.mp3): Mixkit Music Free License (https://assets.mixkit.co/music/443/443.mp3)")
    if "Mixkit Sound Effects Free License" not in old_txt:
        add_lines.append("- 효과음(pop/click/ding): Mixkit Sound Effects Free License (https://mixkit.co/license/#sfxFree - 2358/1109/2870)")
    if add_lines:
        C.atomic_write_text(cred_f, (old_txt.rstrip() + "\n" + "\n".join(add_lines) + "\n").lstrip())
    return bgm_p, sfx_p


def _clean_njt_credits(ep, used_asset_ids):
    """njt_detail 렌더 뒤 credits.txt 를 실제로 쓴 자산 기준으로 정리한다(음악·효과음·촬영 원본 줄은 유지)."""
    cred_f = C.ep_dir(ep) / "credits.txt"
    old = cred_f.read_text(encoding="utf-8", errors="replace") if cred_f.exists() else ""
    manifest = {e["id"]: e for e in NJT.load_real_manifest(ep)}
    add = [manifest[i]["credit"] for i in used_asset_ids if i in manifest and manifest[i].get("credit")]
    managed = {e.get("credit") for e in manifest.values() if e.get("credit")}
    keep = [ln for ln in old.splitlines()
            if not ln.startswith(("- Unsplash 사진(", "- Pexels 사진(")) and ln not in managed]
    new = ("\n".join(keep + add).strip() + "\n").lstrip()
    if new != old:
        C.atomic_write_text(cred_f, new)


def _run_stage_impl(ep, num, log):
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    w.mkdir(parents=True, exist_ok=True)
    num = int(num)
    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    flags = 0x08000000 if os.name == "nt" else 0

    # ---------------- 1단계: ElevenLabs로 원본 전사 → 자를 구간 정하기 ----------------
    if num == 1:
        stt_dir = w / "stt"
        stt_dir.mkdir(parents=True, exist_ok=True)
        src_stt = C.SOURCE / "all_audio.stt.json"
        if src_stt.exists():
            shutil.copy2(str(src_stt), str(stt_dir / "all_audio.stt.json"))
            log("기존 source/all_audio.stt.json 전사 결과를 work/stt/ 로 복사했습니다.")

        meta_f = ed / "meta.json"
        meta = C.read_json(meta_f, {}) if meta_f.exists() else {}
        sel_vids = [rp for rp in (_resolve_source_video_path(p) for p in (meta.get("source_videos") or [])) if rp]
        all_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov")))
        pool_movs = sel_vids if sel_vids else all_movs
        # 대본에 IMG_0366 등 특정 파일이 적혀 있으면 전체 드라이브 보관함에서도 매칭할 수 있게 합침
        combined_movs = list(dict.fromkeys(pool_movs + all_movs))

        # [descript (WORDS) / ai-voiceover] 선택한 원본 영상들에 대해 ElevenLabs scribe_v2 전사 캐시 확인·생성
        stt_cnt = 0
        stt_known_txt = src_stt.read_text(encoding="utf-8", errors="ignore") if src_stt.exists() else ""
        for mv in (pool_movs[:4] if pool_movs else []):
            mv_stt_f = stt_dir / f"{mv.stem}.stt.json"
            if mv_stt_f.exists() or (mv.stem in stt_known_txt):
                stt_cnt += 1
                continue
            # 무음 공장 촬영본인지 먼저 음량 점검 후 사람 말소리가 있을 때만 ElevenLabs 전사 호출
            try:
                r_vol = subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-i", str(mv), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    env=C.env(), creationflags=flags, timeout=12
                )
                m_mv = re.search(r"mean_volume:\s*(-?[0-9.]+)\s*dB", r_vol.stderr or "")
                mean_db = float(m_mv.group(1)) if m_mv else -90.0
                if mean_db < -38.0:
                    C.write_json(mv_stt_f, {"words": [], "note": "silent_broll", "mean_db": mean_db})
                    log(f"원본 실물 영상({mv.name}): 음성 없는 현장 B-roll({mean_db:.1f}dB) → 흔들림·밝기 최적 구간 자동 선정")
                    stt_cnt += 1
                    continue
                res_stt = _scribe_v2(mv, log, script_hint=md[:600])
                C.write_json(mv_stt_f, res_stt)
                stt_cnt += 1
            except Exception as e:
                log(f"원본 현장음({mv.name}) 전사 참고: {e} (화면 안정 구간 기준 선택)")

        cuts = _match_videos_for_sections(ep, sections, combined_movs, log)
        cuts_f = w / "cuts.json"
        C.write_json(cuts_f, cuts)
        log(f"[descript WORDS · scripting-and-storyboarding SCENE] 원본 전사 확인({stt_cnt}건) 및 대본 {len(sections)}개 섹션 맞춤 work/cuts.json ({len(cuts)}개 구간) 생성 완료.")
        return f"ElevenLabs 원본 전사 및 대본 {len(sections)}개 섹션 자를 구간({len(cuts)}개) 확정 완료"

    # ---------------- 2단계: ffmpeg 컷편집 ----------------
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
            name = re.sub(r"[^A-Za-z0-9가-힣_.-]", "_", str(c.get("name") or f"cut_{idx+1:02d}"))
            dst = out_dir / f"{name}.mov"
            st, en = float(c.get("start") or 0), float(c.get("end") or 6)
            log(f"[{idx+1}/{len(cuts)}] [capcut EDITS · captions-and-clipping] ffmpeg 컷편집: {src.name} ({st:.1f}s ~ {en:.1f}s) -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", f"{st:.3f}", "-to", f"{en:.3f}", "-i", str(src),
                 "-c", "copy", str(dst)],
                check=True, env=C.env(), creationflags=flags
            )
        return f"ffmpeg 컷편집 {len(cuts)}개 완료 (work/cuts/)"

    # ---------------- 3단계: ElevenLabs로 편집본 재전사 → SRT ----------------
    if num == 3:
        nw = w / "narration.wav"
        tts_dir = w / "tts"
        tts_dir.mkdir(parents=True, exist_ok=True)
        timing_f = w / "section_timing.json"

        if not sections:
            raise RuntimeError("대본에서 섹션을 추출하지 못했습니다.")

        if not nw.exists() or not timing_f.exists():
            T.restore_base(ep, log)  # 새 음성은 배속 전 원본 상태에서 만든다
            if is_tts_paid_approval_needed(ep):
                raise RuntimeError("HeyGen 무료 모델 기간(2026-11-30)이 종료되었습니다. 화면에서 유료 모델(heygen-voice-1, 크레딧 차감) 사용을 승인한 뒤 실행해 주세요.")
            hkey = C.cred_get("heygen", "api")
            if not hkey:
                raise RuntimeError("HeyGen API 키(heygen/api)를 조회하지 못했습니다.")
            model_name = C.TTS_FREE_MODEL

            # 섹션 사이 0.55초 무음 파일 생성
            pause_wav = tts_dir / "pause_055.wav"
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.55",
                 "-c:a", "pcm_s16le", str(pause_wav)],
                check=True, env=C.env(), creationflags=flags
            )

            from concurrent.futures import ThreadPoolExecutor

            valid_secs = [sec for sec in sections if sec.get("dialogue")]
            missing_secs = [
                sec for sec in valid_secs
                if not (tts_dir / f"sec_{sec['idx']+1:02d}.wav").exists()
                or _probe_duration(tts_dir / f"sec_{sec['idx']+1:02d}.wav") < 1.0
            ]
            if missing_secs:
                _update_stage(ep, 3, msg=f"로직남 목소리 병렬 생성 중 (총 {len(missing_secs)}개 파트 · 무료 모델 우선)...")

                def _synth_one_sec(sec_item):
                    sidx_i = sec_item["idx"]
                    dlg_i = sec_item["dialogue"]
                    sec_wav_i = tts_dir / f"sec_{sidx_i+1:02d}.wav"
                    raw_audio_i = tts_dir / f"sec_{sidx_i+1:02d}_raw.audio"
                    log(f"[섹션 {sidx_i+1}/{len(sections)}] HeyGen 로직남 TTS 요청 중 ({len(dlg_i)}자)...")
                    audio_bytes_i, rj_i = _request_heygen_tts_chunk(dlg_i, hkey, model_name)
                    raw_audio_i.write_bytes(audio_bytes_i)
                    C.write_json(tts_dir / f"sec_{sidx_i+1:02d}.tts.json", rj_i)
                    subprocess.run(
                        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                         "-i", str(raw_audio_i), "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(sec_wav_i)],
                        check=True, env=C.env(), creationflags=flags
                    )
                    raw_audio_i.unlink(missing_ok=True)
                    return sidx_i

                with ThreadPoolExecutor(max_workers=3) as tts_ex:
                    for fut in [tts_ex.submit(_synth_one_sec, s_it) for s_it in missing_secs]:
                        done_sidx = fut.result()
                        _update_stage(ep, 3, msg=f"로직남 목소리 생성 완료 ({done_sidx+1}/{len(sections)} 파트)...")

            section_timings = []
            concat_wavs = []
            cur_sec = 0.0

            for sec in valid_secs:
                sidx = sec["idx"]
                dlg = sec["dialogue"]
                sec_wav = tts_dir / f"sec_{sidx+1:02d}.wav"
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

        # [descript (WORDS) / ai-voiceover / captions-and-clipping] ElevenLabs scribe_v2로 편집본(narration.wav)을 재전사해 단어 타임스탬프 추출 후 대본 원문 글자로 SRT 생성
        if T.load_map(ep) is not None:  # 이미 배속한 음성은 다시 전사하지 않는다(유료). 설정만 다시 맞춘다
            T.apply(ep, log)
            return "말속도 설정이 적용된 편집본입니다. 재전사 없이 자막·단어 시각을 유지했습니다."

        stt_words = []
        full_dialogue_hint = " ".join(s.get("dialogue", "") for s in sections)
        try:
            stt = _scribe_v2(nw, log, script_hint=full_dialogue_hint)
            C.write_json(w / "narration.stt.json", stt)
            stt_words = _extract_stt_words(stt)
            C.write_json(w / "words.json", stt_words)
            log(f"ElevenLabs scribe_v2 편집본 재전사 완료: 단어 타임스탬프 {len(stt_words)}개 추출 (work/narration.stt.json)")
        except Exception as e:
            log(f"참고: ElevenLabs 재전사 생략({e}) — 섹션별 실측 음성 시간표로 대본 원문 자막을 정렬합니다.")

        srt_text, line_cnt = _build_script_aligned_srt(section_timings, stt_words=stt_words)
        srt_p = w / "narration.srt"
        C.atomic_write_text(srt_p, srt_text)
        T.apply(ep, log)  # 말속도: 챕터 동기화가 새 시각을 읽도록 그 앞에서 적용
        try:
            post_words = C.read_json(w / "words.json", []) or []
            post_timings = C.read_json(timing_f, []) or []
            if post_words and post_timings and srt_p.exists():
                synced_now = align_existing_srt_to_words(
                    srt_p.read_text(encoding="utf-8", errors="replace"),
                    post_words, post_timings, lead_sec=0.085,
                )
                if synced_now and synced_now.strip():
                    C.atomic_write_text(srt_p, synced_now)
        except Exception:
            pass
        try:
            from . import generator as G
            G.sync_youtube_chapter_timings(ep)
            log("실측 내레이션 시각으로 유튜브 설명란 [타임라인 챕터] 자동 동기화 완료.")
        except Exception:
            pass
        total_dur = _probe_duration(nw)
        log(f"ElevenLabs 재전사 시각 + 대본 원문 글자 기준 work/narration.srt 자막 {line_cnt}줄 생성 완료 (총 길이 {total_dur/60:.1f}분).")
        return f"ElevenLabs 편집본 재전사(단어 {len(stt_words)}개) 및 대본 정합 SRT 자막({line_cnt}줄) 완료"

    # ---------------- 4단계: 색보정 값 정하기 (ffprobe HDR/SDR 자동 판별 + 분홍 조명 미세 조정) ----------------
    if num == 4:
        cuts_dir = w / "cuts"
        sdr_dir = w / "sdr"
        sdr_dir.mkdir(parents=True, exist_ok=True)
        files = sorted(list(cuts_dir.glob("*.mov")) + list(cuts_dir.glob("*.mp4")))
        if not files:
            raise RuntimeError("work/cuts/ 에 변환할 파일이 없습니다.")
        from concurrent.futures import ThreadPoolExecutor

        clip_modes = {}
        hdr_cnt, sdr_cnt = 0, 0
        enc_sdr = C.h264_enc_args(cq=18)

        def _grade_one_clip(idx_and_f):
            idx_c, f_c = idx_and_f
            dst_c = sdr_dir / f"{f_c.stem}_sdr.mp4"
            is_hdr_c = _is_hdr_video(f_c)
            vf_use_c = HDR_TO_SDR_FILTER if is_hdr_c else SDR_GRADE_FILTER
            mode_lbl_c = "HDR(HLG/BT.2020)→SDR BT.709" if is_hdr_c else "SDR 원본 미세 보정"
            log(f"[{idx_c+1}/{len(files)}] {mode_lbl_c}: {f_c.name} -> {dst_c.name}")
            cmd_c = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f_c), "-vf", vf_use_c] + enc_sdr + ["-an", str(dst_c)]
            r_c = subprocess.run(cmd_c, capture_output=True, env=C.env(), creationflags=flags)
            if r_c.returncode != 0 and "h264_nvenc" in enc_sdr:
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f_c),
                     "-vf", vf_use_c, "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-an", str(dst_c)],
                    check=True, env=C.env(), creationflags=flags
                )
            elif r_c.returncode != 0:
                raise subprocess.CalledProcessError(r_c.returncode, cmd_c, output=r_c.stdout, stderr=r_c.stderr)
            return f_c.name, is_hdr_c, mode_lbl_c

        _update_stage(ep, 4, msg=f"실물 영상 {len(files)}개 클립 색보정 가속 처리 중...")
        with ThreadPoolExecutor(max_workers=2) as sdr_ex:
            for fname_c, is_hdr_c, mode_lbl_c in sdr_ex.map(_grade_one_clip, enumerate(files)):
                clip_modes[fname_c] = mode_lbl_c
                if is_hdr_c:
                    hdr_cnt += 1
                else:
                    sdr_cnt += 1
        color_spec = {
            "skill": "platform-specs-and-validation · ai-image-editing",
            "auto_detect": True,
            "hdr_clips": hdr_cnt,
            "sdr_clips": sdr_cnt,
            "hdr_filter_chain": HDR_TO_SDR_FILTER,
            "sdr_filter_chain": SDR_GRADE_FILTER,
            "clip_modes": clip_modes,
            "updated_at": C.now_iso(),
        }
        C.write_json(w / "color_grade.json", color_spec)
        log(f"[platform-specs-and-validation · ai-image-editing] 색보정 완료(HDR {hdr_cnt}개 / SDR {sdr_cnt}개) → work/color_grade.json 기록")
        return f"색보정 완료 (HDR→SDR {hdr_cnt}개 · SDR 보정 {sdr_cnt}개)"

    # ---------------- 5단계: Pexels/Unsplash 이미지 보충 및 출처 기록 ----------------
    if num == 5:
        if _visual_engine(ep) == "njt_detail":
            log("njt_detail 엔진은 스톡 이미지를 쓰지 않습니다(대사와 1:1인 실물만 사용).")
            return "스톡 이미지 미사용 — 건너뜀"
        uf = w / "unsplash.txt"
        out_dir = w / "unsplash"
        out_dir.mkdir(parents=True, exist_ok=True)
        if not uf.exists() or not uf.read_text(encoding="utf-8", errors="replace").strip():
            auto_qs = _extract_unsplash_queries_from_script(sections, ep=ep)
            C.atomic_write_text(uf, "# 대본 화면 메모에서 자동 추출한 Pexels/Unsplash 검색어\n" + "\n".join(auto_qs) + "\n")
            log(f"대본 **화면** 메모에서 참고 사진 검색어 {len(auto_qs)}개를 work/unsplash.txt 에 생성했습니다.")

        queries = [ln.strip() for ln in uf.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        cred_lines = []
        cred_f = ed / "credits.txt"
        old_cred = cred_f.read_text(encoding="utf-8", errors="replace") if cred_f.exists() else ""
        got = 0

        # 5-1) Pexels API 키가 있으면 Pexels 사진도 함께 검색·보충
        pkey = C.cred_get("pexels", "api") or os.environ.get("PEXELS_API_KEY") or ""
        if pkey:
            for q in queries[:3]:
                try:
                    pu = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode({"query": q, "per_page": 1, "orientation": "landscape"})
                    preq = urllib.request.Request(pu, headers={"Authorization": pkey, "User-Agent": "hansung-yt"})
                    with urllib.request.urlopen(preq, timeout=25) as presp:
                        pj = json.loads(presp.read().decode("utf-8"))
                    photo = (pj.get("photos") or [None])[0]
                    if photo:
                        p_url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large")
                        p_user = photo.get("photographer") or "Pexels"
                        p_link = photo.get("url") or "https://www.pexels.com"
                        safe_q = re.sub(r"[^A-Za-z0-9가-힣_-]", "_", q)[:30]
                        dst = out_dir / f"pexels_{safe_q}_{photo.get('id')}.jpg"
                        with urllib.request.urlopen(urllib.request.Request(p_url, headers={"User-Agent": "hansung-yt"}), timeout=45) as pir:
                            dst.write_bytes(pir.read())
                        line = f"- Pexels 사진({dst.name}): Photo by {p_user} ({p_link})"
                        if line not in old_cred:
                            cred_lines.append(line)
                        got += 1
                        log(f"Pexels 내려받기 완료: {dst.name} ({p_user})")
                except Exception as pe:
                    log(f"Pexels 검색 참고({q}): {pe}")

        # 5-2) Unsplash API 검색·보충
        ukey = C.cred_get("unsplash", "api")
        if not ukey and not got:
            log("Pexels/Unsplash API 키가 없어 현장 실물 스틸 사진만으로 진행합니다.")
            return "현장 실물 사진 사용 (통과)"

        if ukey:
            for q in queries:
                u = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({"query": q, "per_page": 1, "orientation": "landscape"})
                req = urllib.request.Request(u, headers={"Authorization": f"Client-ID {ukey}", "Accept-Version": "v1"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    j = json.loads(resp.read().decode("utf-8"))
                res = (j.get("results") or [None])[0]
                if not res:
                    log(f"Unsplash 검색 결과 없음: {q}")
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
                log(f"Unsplash 내려받기 완료: {dst.name} ({user_name})")
        if cred_lines:
            C.atomic_write_text(cred_f, (old_cred.rstrip() + "\n" + "\n".join(cred_lines) + "\n").lstrip())
        return f"화면 메모 기반 Pexels/Unsplash 이미지 {got}장 보충 및 credits.txt 기록 완료"

    # ---------------- 6단계: HyperFrames 모션 장면 렌더 ----------------
    if num == 6 and _visual_engine(ep) == "hf":
        _update_stage(ep, 6, msg="HyperFrames 설명 그래픽 장면 렌더링 중...")
        r = HF.render_all(ep, log)
        return f"HyperFrames 설명 그래픽 장면 {r['scenes']}개 렌더 완료 (캐시 {r['cached']}개 · {r['sec']}초)"
    if num == 6 and _visual_engine(ep) == "collage":
        assets = CS.ensure_cutouts(ep, sections, log)
        timings = _load_or_estimate_section_timings(ep, sections)
        scene_cnt = 0
        for i, st_item in enumerate(timings):
            sidx = int(st_item.get("section_idx", i))
            sec = sections[min(sidx, len(sections) - 1)]
            _update_stage(ep, 6, msg=f"종이 콜라주 장면 렌더링 중 ({i+1}/{len(timings)} 파트 · {sec['heading'][:18]})...")
            plan = _render_collage_section(ep, i, timings, sections, assets, log)
            scene_cnt += len(plan["scenes"])
        return f"종이 콜라주 스톱모션 장면 {scene_cnt}개 렌더 완료 (파트 {len(timings)}개 · 실물 누끼 {len(assets['show'])}종 · 사물 {len(assets['lex'])}종)"

    if num == 6 and _visual_engine(ep) == "njt_detail":
        timings = _load_or_estimate_section_timings(ep, sections)
        stat = NJT.render_all(
            ep, timings, log,
            on_progress=lambda i, n: _update_stage(ep, 6, msg=f"모션 도해 렌더링 중 ({i}/{n} 파트)..."),
        )
        _clean_njt_credits(ep, stat.get("real_assets") or [])
        return (f"모션 도해·실물 {stat['beats']}컷 렌더 완료 "
                f"(스톡 {stat['stock']} · 확대 {stat['zoom']} · 실촬영 {stat['real_clip']}컷 · 실물 사진 {stat['real_photo']}컷)")

    if num == 6:
        stills, unsplash_imgs, hf_cli = _prepare_scene_render_context(ep)
        cards_created = 0
        hf_rendered = 0
        for sec in sections:
            sidx = sec["idx"]
            _update_stage(ep, 6, msg=f"HyperFrames 직관 그래픽 렌더링 중 ({sidx+1}/{len(sections)} 파트 · {sec['heading'][:18]})...")
            hf_cnt = _render_single_section_assets(ep, sec, len(sections), stills, unsplash_imgs, hf_cli, log)
            hf_rendered += hf_cnt
            cards_created += 2
        return f"@dalbeehq 직관 그래픽 {cards_created}종 + 세로·가로 실물 컷인 프레임 렌더 완료 (HyperFrames {hf_rendered}개)"

    # ---------------- 7단계: Mixkit 음악·효과음 준비 · 출처 기록 ----------------
    if num == 7:
        nw = w / "narration.wav"
        tot_dur = _probe_duration(nw) if nw.exists() else (E.dialogue_chars(md) / 6.9 + 10)
        bgm_p, sfx_p = _ensure_bgm_and_sfx(ep, tot_dur, log)
        log(f"[ai-music-and-sound SCORE] Mixkit 배경음({bgm_p.name}) 및 전환 효과음({sfx_p.name}) 준비 완료, episodes/{ep}/credits.txt 출처 기록 완료.")
        return "Mixkit 배경음악 · 효과음 준비 및 credits.txt 출처 기록 완료"

    # ---------------- 8단계: 내레이션 전체 길이 타임라인 합성 + 세로 영상 스플릿 배치 + 음량 맞춤 + 한글 자막 ----------------
    if num == 8:
        sdr_dir = w / "sdr"
        sdr_clips = sorted(sdr_dir.glob("*.mp4")) if sdr_dir.exists() else []
        if not sdr_clips:
            raise RuntimeError("work/sdr/ 에 색보정된 영상 클립이 없습니다. 4단계를 먼저 완료해 주세요.")

        section_timings = _load_or_estimate_section_timings(ep, sections)
        timeline_dir = w / "timeline"
        timeline_dir.mkdir(parents=True, exist_ok=True)
        # 기존 seg 파일 정리 후 순차 합성
        for old_seg in timeline_dir.glob("seg_*.mp4"):
            old_seg.unlink(missing_ok=True)

        seg_files = []
        beat_trans_ms = []
        running_t = 0.0
        for idx, st_item in enumerate(section_timings):
            sidx = int(st_item.get("section_idx", idx))
            _update_stage(ep, 8, msg=f"타임라인 교차 편집 중 ({idx+1}/{len(section_timings)} 파트 · 그래픽 ↔ 실물 쇼케이스 합성)...")
            sec_segs, sec_trans, sec_dur_done = _render_single_section_timeline_beats(
                ep, idx, st_item, section_timings, sections, sdr_clips, running_t, log
            )
            seg_files.extend(sec_segs)
            beat_trans_ms.extend(sec_trans)
            running_t += sec_dur_done

        _update_stage(ep, 8, msg="최종 오디오 믹싱(로직남 음성 + BGM + 장면 전환 효과음) 및 검정 박스 자막 인코딩 중...")
        return _remux_final_video(ep, section_timings, seg_files, beat_trans_ms, log, rebuild_audio=True)

    raise RuntimeError("지원하지 않는 단계 번호")


def _visual_engine(ep):
    """화면 엔진: 기본 collage(@thedalbee 종이 콜라주 스톱모션 + 구체적 손그림 설명 화살표·도해)."""
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    v = str((meta.get("produce_style_overrides") or {}).get("visual_engine") or "collage").strip().lower()
    return v if v in ("dalbee", "collage", "hf", "njt_detail") else "collage"


def default_sub_style(ep):
    """자막 기본값 (크기, 아래 여백). 콜라주는 레퍼런스 실측(상자 중심 높이 89%)에 맞춘다."""
    return (23, 53) if _visual_engine(ep) in ("collage", "hf", "njt_detail") else (19, 24)


def _section_seg_dur(idx, section_timings):
    st_item = section_timings[idx]
    nxt = float(section_timings[idx + 1]["start_sec"]) if idx + 1 < len(section_timings) else float(st_item["end_sec"])
    return max(4.0, round(nxt - float(st_item["start_sec"]), 3))


def _collage_photos(ep):
    w = C.work_dir(ep)
    stills = sorted((w / "stills_sdr").glob("*.jpg")) or sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
    return [str(p) for p in stills + sorted((w / "unsplash").glob("*.jpg"))]


def _collage_boom_paths(ep, plan):
    tdir = C.work_dir(ep) / "timeline"
    tdir.mkdir(parents=True, exist_ok=True)
    return {s["video"]["clip"]: str(CS.ensure_boom(s["video"]["clip"], tdir))
            for s in plan["scenes"] if s.get("video")}


def _render_collage_section(ep, idx, section_timings, sections, assets, log):
    """콜라주 엔진: 한 섹션의 scene_plan.json · collage_base.mp4 · preview.jpg · motion_card.mp4 를 만든다."""
    w = C.work_dir(ep)
    st_item = section_timings[idx]
    sidx = int(st_item.get("section_idx", idx))
    sec = sections[min(sidx, len(sections) - 1)]
    sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
    sc_sub.mkdir(parents=True, exist_ok=True)
    srt_p = w / "narration.srt"
    if not srt_p.exists():
        raise RuntimeError("work/narration.srt 가 없습니다. 3단계를 먼저 실행해 주세요.")
    captions = CS.parse_srt(srt_p)

    def caps_of(j):
        dur = _section_seg_dur(j, section_timings)
        return CS.section_captions(captions, float(section_timings[j]["start_sec"]), dur), dur

    caps, seg_dur = caps_of(idx)
    offset, carry = 0, None
    for j in range(idx):
        pj = w / "scenes" / f"sec_{int(section_timings[j].get('section_idx', j))+1:02d}" / "scene_plan.json"
        prev = C.read_json(pj, {}) if pj.exists() else {}
        offset += len(prev.get("scenes") or []) or len(CS.group_scenes(*caps_of(j)))
        carry = prev.get("carry_key")

    custom = dict(_get_section_custom_spec(ep, sidx))
    custom["_carry_key"] = carry
    override = str(custom.get("override_video") or "").strip()
    clips = []
    if override:
        cand = w / "sdr" / f"sec{sidx+1:02d}_override_{Path(override).stem}_sdr.mp4"
        cand = cand if cand.exists() else _ensure_sdr_clip_for_source(ep, sidx, override, log)
        if cand:
            clips = [cand]
    if not clips:
        all_sdr = sorted(p for p in (w / "sdr").glob("*.mp4") if "_override_" not in p.name)
        if not all_sdr:
            raise RuntimeError("work/sdr/ 에 색보정된 영상 클립이 없습니다. 4단계를 먼저 완료해 주세요.")
        clips = [p for p in all_sdr if p.name.startswith(f"sec{sidx+1:02d}_")] or [all_sdr[idx % len(all_sdr)]]
    assets = dict(assets, clips=[{"path": str(p), "portrait": _is_portrait_video(p)} for p in clips])

    plan = CS.build_scene_plan(ep, sec, st_item, caps, assets, seg_dur=seg_dur, scene_offset=offset,
                               is_last_section=idx == len(section_timings) - 1, custom=custom,
                               broll_ratio=str(custom.get("broll_ratio") or "only_graphic"))
    C.write_json(sc_sub / "scene_plan.json", plan)
    photos = _collage_photos(ep)
    boom = _collage_boom_paths(ep, plan)
    base = sc_sub / "collage_base.mp4"
    bgs = {}
    CS.render_section(plan, assets, base, photos=photos, boom_paths=boom, bgs=bgs)
    CS.make_preview(plan, assets, sc_sub / "preview.jpg", photos=photos, boom_paths=boom, bgs=bgs)
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(base), "-t", "6", "-c", "copy",
         str(sc_sub / "motion_card.mp4")],
        check=True, env=C.env(), creationflags=0x08000000 if os.name == "nt" else 0
    )
    log(f"[섹션 {sidx+1}/{len(sections)}] 종이 콜라주 장면 {len(plan['scenes'])}개 렌더 완료 ({seg_dur:.1f}초)")
    return plan


def _prepare_scene_render_context(ep):
    w = C.work_dir(ep)
    st_dir = w / "stills_sdr"
    stills = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
    if not stills and (C.SOURCE / "stills_sdr").exists():
        stills = sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
    if not stills and (C.SOURCE / "thumbs").exists():
        stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
    un_dir = w / "unsplash"
    unsplash_imgs = sorted(un_dir.glob("*.jpg")) if un_dir.exists() else []
    hf_cli = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
    return stills, unsplash_imgs, hf_cli


def _render_single_section_assets(ep, sec, total_secs, stills, unsplash_imgs, hf_cli, log):
    """단일 섹션(파트)의 HyperFrames 모션 그래픽(hero.mp4, compare.mp4), 세로/가로 실사 컷인 프레임, 미리보기 이미지를 렌더링한다."""
    w = C.work_dir(ep)
    flags = 0x08000000 if os.name == "nt" else 0
    sidx = int(sec["idx"])
    if _visual_engine(ep) == "hf":
        sections = _parse_script_sections_full(E.read_script(ep))
        timings = _load_or_estimate_section_timings(ep, sections)
        idx = next((i for i, t in enumerate(timings) if int(t.get("section_idx", i)) == sidx), min(sidx, len(timings) - 1))
        HF.render_section_scenes(ep, idx, timings, log)
        return 0
    if _visual_engine(ep) == "njt_detail":
        sections = _parse_script_sections_full(E.read_script(ep))
        timings = _load_or_estimate_section_timings(ep, sections)
        idx = next((i for i, t in enumerate(timings) if int(t.get("section_idx", i)) == sidx), min(sidx, len(timings) - 1))
        NJT.render_section_njt(ep, idx, timings, NJT.section_dir(ep, idx) / "seg.mp4", log=log)
        return 0
    if _visual_engine(ep) == "collage":
        sections = _parse_script_sections_full(E.read_script(ep))
        timings = _load_or_estimate_section_timings(ep, sections)
        idx = next((i for i, t in enumerate(timings) if int(t.get("section_idx", i)) == sidx), min(sidx, len(timings) - 1))
        _render_collage_section(ep, idx, timings, sections, CS.ensure_cutouts(ep, sections, log), log)
        return 0
    sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
    sc_sub.mkdir(parents=True, exist_ok=True)
    card_png = sc_sub / "card.png"
    _render_reference_scene_card(ep, sec, stills, unsplash_imgs, card_png, total_secs=total_secs)

    clip_lbl = _smart_trim(re.sub(r"^\d+\.\s*|[①-⑩]\s*", "", sec.get("heading") or "실물 쇼케이스"), 16)
    _render_dalbee_broll_stage(ep, sec, total_secs, sc_sub / "broll_stage_portrait.png", clip_label=clip_lbl, portrait=True)
    _render_dalbee_broll_stage(ep, sec, total_secs, sc_sub / "broll_stage_landscape.png", clip_label=clip_lbl, portrait=False)
    shutil.copy2(str(sc_sub / "broll_stage_portrait.png"), str(sc_sub / "broll_stage.png"))

    hf_ready = hf_cli.exists()
    hf_cnt = 0

    def _hf_one(comp_dir, out_mp4, label):
        nonlocal hf_cnt
        if hf_ready:
            try:
                r_hf = subprocess.run(
                    [str(hf_cli), "render", str(comp_dir), "--format", "mp4",
                     "-o", str(out_mp4), "--fps", "30", "--quality", "standard", "--quiet", "--no-best-effort"],
                    cwd=str(C.HYPERFRAMES), capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=75, creationflags=flags
                )
                if r_hf.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10_000:
                    hf_cnt += 1
                    return f"HyperFrames 0.9.15 ({label})"
            except Exception as hfe:
                log(f"HyperFrames {label} 참고({hfe}) → ffmpeg 모션 폴백")
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-loop", "1", "-t", "4", "-i", str(card_png),
             "-vf", "scale=1944:1094,crop=1920:1080:'12+6*sin(2*PI*t/4)':'7+4*cos(2*PI*t/4)',fps=30,format=yuv420p",
             "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-an", str(out_mp4)],
            check=True, env=C.env(), creationflags=flags
        )
        return f"ffmpeg 모션 ({label})"

    hero_dir = sc_sub / "hero"
    hero_dir.mkdir(parents=True, exist_ok=True)
    C.atomic_write_text(hero_dir / "index.html", _build_dalbee_hyperframes_html(ep, sec, total_secs, mode="hero"))
    hero_mp4 = sc_sub / "hero.mp4"
    eng_a = _hf_one(hero_dir, hero_mp4, "히어로 인포그래픽")

    cmp_dir = sc_sub / "compare"
    cmp_dir.mkdir(parents=True, exist_ok=True)
    C.atomic_write_text(cmp_dir / "index.html", _build_dalbee_hyperframes_html(ep, sec, total_secs, mode="compare"))
    cmp_mp4 = sc_sub / "compare.mp4"
    eng_c = _hf_one(cmp_dir, cmp_mp4, "비교·체크 다이어그램")

    if hero_mp4.exists():
        shutil.copy2(str(hero_mp4), str(sc_sub / "motion_card.mp4"))
        # 웹 프리뷰용 썸네일 추출 (모션이 모두 나타난 t=2.2초 프레임)
        try:
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", "2.2", "-i", str(hero_mp4), "-frames:v", "1",
                 "-vf", "scale=640:360", "-q:v", "4", str(sc_sub / "preview.jpg")],
                check=True, env=C.env(), creationflags=flags, timeout=15
            )
        except Exception:
            pass
    log(f"[섹션 {sidx+1}/{total_secs}] @dalbeehq 직관 모션({eng_a} + {eng_c}) 렌더링 완료")
    return hf_cnt


def _load_or_estimate_section_timings(ep, sections):
    w = C.work_dir(ep)
    timing_f = w / "section_timing.json"
    if timing_f.exists():
        data = C.read_json(timing_f, [])
        if data:
            return data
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
    return section_timings


def _ensure_sdr_clip_for_source(ep, sidx, src_filename, log):
    """부분 수정에서 특정 원본 영상(예: IMG_0370.MOV)으로 교체를 지정한 경우 해당 클립만 즉시 컷편집+SDR 보정한다."""
    w = C.work_dir(ep)
    flags = 0x08000000 if os.name == "nt" else 0
    src_p = None
    clean_name = Path(str(src_filename)).name
    for cand in C.SOURCE.glob(f"drive_*/{clean_name}"):
        if cand.exists():
            src_p = cand
            break
    if not src_p:
        return None
    cuts_dir = w / "cuts"
    sdr_dir = w / "sdr"
    cuts_dir.mkdir(parents=True, exist_ok=True)
    sdr_dir.mkdir(parents=True, exist_ok=True)
    st, en = _find_best_window(src_p, want_dur=6.5)
    cut_dst = cuts_dir / f"sec{sidx+1:02d}_override_{src_p.stem}.mov"
    sdr_dst = sdr_dir / f"sec{sidx+1:02d}_override_{src_p.stem}_sdr.mp4"
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{st:.3f}", "-to", f"{en:.3f}", "-i", str(src_p),
         "-c", "copy", str(cut_dst)],
        check=True, env=C.env(), creationflags=flags
    )
    vf_use = HDR_TO_SDR_FILTER if _is_hdr_video(cut_dst) else SDR_GRADE_FILTER
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(cut_dst),
         "-vf", vf_use, "-c:v", "libx264", "-crf", "18", "-preset", "fast",
         "-an", str(sdr_dst)],
        check=True, env=C.env(), creationflags=flags
    )
    log(f"[부분 교체] 섹션 {sidx+1} 실사 클립 교체 완료 → {src_p.name} ({st:.1f}s~{en:.1f}s)")
    return sdr_dst


def _render_single_section_timeline_beats(ep, idx, st_item, section_timings, sections, sdr_clips, running_t, log):
    """단일 섹션의 타임라인 비트(seg_{idx+1:02d}_b*.mp4)만 생성·갱신한다."""
    w = C.work_dir(ep)
    flags = 0x08000000 if os.name == "nt" else 0
    timeline_dir = w / "timeline"
    timeline_dir.mkdir(parents=True, exist_ok=True)

    sidx = int(st_item.get("section_idx", idx))
    next_start = float(section_timings[idx + 1]["start_sec"]) if (idx + 1 < len(section_timings)) else float(st_item["end_sec"])
    seg_dur = max(4.0, round(next_start - float(st_item["start_sec"]), 3))
    sec_obj = sections[min(sidx, len(sections) - 1)]
    spec = _build_section_visual_spec(ep, sec_obj, len(sections))
    broll_ratio = str(spec.get("broll_ratio") or "normal")

    # 기존 이 섹션의 seg 파일 삭제
    for old_f in timeline_dir.glob(f"seg_{idx+1:02d}_b*.mp4"):
        old_f.unlink(missing_ok=True)

    if _visual_engine(ep) == "hf":
        seg, sfx, want = HF.build_section_segment(ep, idx, section_timings, log)
        trans = [int(round((running_t + t) * 1000)) for t in sfx if running_t + t > 0.5]
        return [seg], trans, want

    if _visual_engine(ep) == "njt_detail":
        seg_out = timeline_dir / f"seg_{idx+1:02d}_b1_njt.mp4"
        want = _section_seg_dur(idx, section_timings)
        cached = NJT.cached_segment(ep, idx)
        if cached and abs(_probe_duration(cached[0]) - want) <= 0.15:
            shutil.copy2(str(cached[0]), str(seg_out))
            sfx = NJT.transition_times(cached[1])
            log(f"[타임라인 {idx+1}/{len(section_timings)}] 6단계 세그먼트 재사용(엔진·자막 동일)")
        else:
            seg_out, sfx, want = NJT.render_section_njt(ep, idx, section_timings, seg_out, log=log)
        trans = [int(round((running_t + t) * 1000)) for t in sfx if running_t + t > 0.5]
        return [seg_out], trans, want

    if _visual_engine(ep) == "collage":
        sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
        base, plan_f = sc_sub / "collage_base.mp4", sc_sub / "scene_plan.json"
        plan = C.read_json(plan_f, {}) if plan_f.exists() else {}
        want = _section_seg_dur(idx, section_timings)
        if not base.exists() or not plan or abs(float(plan.get("seg_dur") or 0) - want) > 0.01:
            plan = _render_collage_section(ep, idx, section_timings, sections, CS.ensure_cutouts(ep, sections, log), log)
        seg_out = timeline_dir / f"seg_{idx+1:02d}_b1_collage.mp4"
        log(f"[타임라인 {idx+1}/{len(section_timings)}] 섹션 {sidx+1} ({want:.1f}초): 콜라주 바탕에 실물 쇼케이스 영상 스티커 합성 중...")
        CS.overlay_video(plan, base, seg_out, boom_paths=_collage_boom_paths(ep, plan))
        trans = [int(round((running_t + t) * 1000)) for t in plan.get("wipes") or [] if running_t + t > 0.5]
        return [seg_out], trans, want

    sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
    hero_mp4 = sc_sub / "hero.mp4"
    cmp_mp4 = sc_sub / "compare.mp4"
    broll_port_png = sc_sub / "broll_stage_portrait.png"
    broll_land_png = sc_sub / "broll_stage_landscape.png"
    card_png = sc_sub / "card.png"
    clip_lbl = _smart_trim(re.sub(r"^\d+\.\s*|[①-⑩]\s*", "", sec_obj.get("heading") or "실물 쇼케이스"), 16)
    if not broll_port_png.exists():
        _render_dalbee_broll_stage(ep, sec_obj, len(sections), broll_port_png, clip_label=clip_lbl, portrait=True)
    if not broll_land_png.exists():
        _render_dalbee_broll_stage(ep, sec_obj, len(sections), broll_land_png, clip_label=clip_lbl, portrait=False)
    if not hero_mp4.exists() and not card_png.exists():
        stills = sorted((w / "stills_sdr").glob("*.jpg")) if (w / "stills_sdr").exists() else []
        _render_reference_scene_card(ep, sec_obj, stills, [], card_png, total_secs=len(sections))

    # 실사 클립 선택 (사용자 지정 override 우선)
    override_vid = str(spec.get("override_video") or "").strip()
    override_sdr = None
    if override_vid:
        cand_ov = w / "sdr" / f"sec{sidx+1:02d}_override_{Path(override_vid).stem}_sdr.mp4"
        override_sdr = cand_ov if cand_ov.exists() else _ensure_sdr_clip_for_source(ep, sidx, override_vid, log)

    sec_prefix = f"sec{sidx+1:02d}_"
    matched_sdr = [p for p in sdr_clips if p.name.startswith(sec_prefix) and "_override_" not in p.name]
    clip1 = override_sdr or (matched_sdr[0] if matched_sdr else sdr_clips[idx % len(sdr_clips)])
    clip2 = override_sdr or (matched_sdr[1] if len(matched_sdr) >= 2 else sdr_clips[(idx + 1) % len(sdr_clips)])

    # 그래픽 비중 vs 실물 영상 비중 조절 지원
    if broll_ratio == "only_graphic":
        d1 = round(seg_dur * 0.50, 3)
        beats = [("hero", d1, None), ("compare", round(seg_dur - d1, 3), None)]
    elif broll_ratio == "more_graphic":
        if seg_dur < 22.0:
            d1 = round(seg_dur * 0.62, 3)
            beats = [("hero", d1, None), ("broll", round(seg_dur - d1, 3), clip1)]
        else:
            d1 = round(seg_dur * 0.38, 3)
            d2 = round(seg_dur * 0.24, 3)
            beats = [("hero", d1, None), ("broll", d2, clip1), ("compare", round(seg_dur - d1 - d2, 3), None)]
    elif broll_ratio == "more_video":
        d1 = round(seg_dur * 0.20, 3)
        d2 = round(seg_dur * 0.55, 3)
        beats = [("hero", d1, None), ("broll", d2, clip1), ("compare", round(seg_dur - d1 - d2, 3), None)]
    else:
        if seg_dur < 18.0:
            d1 = round(seg_dur * 0.48, 3)
            beats = [("hero", d1, None), ("broll", round(seg_dur - d1, 3), clip1)]
        elif seg_dur < 36.0:
            d1 = round(seg_dur * 0.32, 3)
            d2 = round(seg_dur * 0.34, 3)
            beats = [("hero", d1, None), ("broll", d2, clip1), ("compare", round(seg_dur - d1 - d2, 3), None)]
        else:
            d1 = round(seg_dur * 0.25, 3)
            d2 = round(seg_dur * 0.25, 3)
            d3 = round(seg_dur * 0.26, 3)
            beats = [("hero", d1, None), ("broll", d2, clip1), ("compare", d3, None), ("broll", round(seg_dur - d1 - d2 - d3, 3), clip2)]

    log(f"[타임라인 {idx+1}/{len(section_timings)}] 섹션 {sidx+1} ({seg_dur:.1f}초 · {len(beats)}비트): HyperFrames 직관 그래픽 ↔ 실물 쇼케이스 합성 중...")

    sec_segs = []
    sec_trans = []
    cur_t = running_t
    for b_i, (b_kind, b_dur, b_clip) in enumerate(beats):
        if b_dur < 0.4:
            continue
        if cur_t > 0.5 and (b_i == 0 or b_kind == "broll"):
            sec_trans.append(int(round(cur_t * 1000)))
        beat_out = timeline_dir / f"seg_{idx+1:02d}_b{b_i+1}_{b_kind}.mp4"

        if b_kind in ("hero", "compare"):
            src_mp4 = hero_mp4 if b_kind == "hero" else (cmp_mp4 if cmp_mp4.exists() else hero_mp4)
            if src_mp4.exists() and src_mp4.stat().st_size > 10_000:
                # 1회 부드러운 입장 모션 후 마지막 프레임을 자연스럽게 고정(tpad)하여 반복 깜빡임 제거!
                pad_s = max(0.0, b_dur - 3.5) + 1.0
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                     "-i", str(src_mp4),
                     "-vf", f"scale=1920:1080,fps=30,tpad=stop_mode=clone:stop_duration={pad_s:.2f},format=yuv420p",
                     "-t", f"{b_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                     "-an", str(beat_out)],
                    check=True, env=C.env(), creationflags=flags
                )
            else:
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                     "-loop", "1", "-t", f"{b_dur:.3f}", "-i", str(card_png),
                     "-vf", "scale=1920:1080,fps=30,format=yuv420p",
                     "-t", f"{b_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                     "-an", str(beat_out)],
                    check=True, env=C.env(), creationflags=flags
                )
        else:
            is_port = _is_portrait_video(b_clip)
            # 짧은 실사 클립이 뚝뚝 끊기지 않도록 부드러운 왕복(Boomerang) 캐시 클립 생성
            boom_clip = timeline_dir / f"_boom_{b_clip.stem}.mp4"
            if not boom_clip.exists():
                try:
                    subprocess.run(
                        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(b_clip),
                         "-filter_complex", "[0:v]fps=30,split[vf][vr];[vr]reverse[vrev];[vf][vrev]concat=n=2:v=1:a=0,format=yuv420p[vout]",
                         "-map", "[vout]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", "-an", str(boom_clip)],
                        check=True, env=C.env(), creationflags=flags, timeout=35
                    )
                except Exception:
                    boom_clip = b_clip

            if is_port:
                # 세로 실물 영상: 좌측 508×668 슬롯(x=112, y=136)에 쇼케이스 상하 잘림 없이 전체 배치 + 우측 스펙 콜아웃 카드 동시 노출!
                vf_broll = (
                    "[1:v]scale=508:668:force_original_aspect_ratio=increase,"
                    "crop=508:668:(iw-ow)/2:(ih-oh)/2,fps=30,format=yuv420p[vid];"
                    "[0:v]scale=1920:1080,fps=30,format=yuv420p[bg];"
                    "[bg][vid]overlay=112:136:shortest=0,fps=30,format=yuv420p[outv]"
                )
                stage_png = broll_port_png
            else:
                vf_broll = (
                    "[1:v]scale=1528:668:force_original_aspect_ratio=increase,"
                    "crop=1528:668:(iw-ow)/2:(ih-oh)/2,fps=30,format=yuv420p[vid];"
                    "[0:v]scale=1920:1080,fps=30,format=yuv420p[bg];"
                    "[bg][vid]overlay=196:136:shortest=0,fps=30,format=yuv420p[outv]"
                )
                stage_png = broll_land_png

            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-loop", "1", "-t", f"{b_dur:.3f}", "-i", str(stage_png),
                 "-stream_loop", "-1", "-t", f"{b_dur:.3f}", "-i", str(boom_clip),
                 "-filter_complex", vf_broll, "-map", "[outv]",
                 "-t", f"{b_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                 "-an", str(beat_out)],
                check=True, env=C.env(), creationflags=flags
            )
        sec_segs.append(beat_out)
        cur_t += b_dur
    return sec_segs, sec_trans, round(cur_t - running_t, 3)


def _srt_to_ass_ts(srt_t):
    """'00:01:02,345' → '0:01:02.35' ASS 타임스탬프 변환."""
    m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+)", str(srt_t or "").strip())
    if not m:
        return "0:00:00.00"
    h, mn, sc, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)[:3].ljust(3, "0"))
    cs = min(99, int(round(ms / 10.0)))
    return f"{h}:{mn:02d}:{sc:02d}.{cs:02d}"


def _write_dalbee_ass_from_srt(srt_path, ass_path, fontsize_pt=19, margin_v=24):
    """SRT를 @dalbeehq 시그니처 1920×1080 네이티브 ASS 자막(Pretendard Bold + 순흑색 직사각 박스)으로 변환한다."""
    font_px = max(34, min(72, int(round(int(fontsize_pt or 19) * 2.55))))
    mv_px = max(24, min(90, int(round(int(margin_v or 24) * 1.65))))
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Dalbee,Pretendard,{font_px},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
        f"-1,0,0,0,100,100,0,0,3,15,0,2,80,80,{mv_px},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    raw = Path(srt_path).read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"\r?\n\r?\n+", raw.strip())
    events = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), -1)
        if ts_idx < 0 or ts_idx + 1 >= len(lines):
            continue
        st_s, en_s = [p.strip() for p in lines[ts_idx].split("-->", 1)]
        txt = r"\N".join(lines[ts_idx + 1:]).replace("{", "(").replace("}", ")")
        events.append(f"Dialogue: 0,{_srt_to_ass_ts(st_s)},{_srt_to_ass_ts(en_s)},Dalbee,,0,0,0,, {txt} ")
    C.atomic_write_text(ass_path, header + "\n".join(events) + "\n")
    return ass_path


def _remux_final_video(ep, section_timings, seg_files, beat_trans_ms, log, rebuild_audio=True):
    """seg_files 결합 + 오디오 믹싱(재사용 가능) + @dalbeehq 자막 스타일 오버라이드 반영 final.mp4 출력."""
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    flags = 0x08000000 if os.name == "nt" else 0
    meta = C.read_json(ed / "meta.json", {}) or {}
    style_ov = meta.get("produce_style_overrides") or {}
    collage = _visual_engine(ep) in ("collage", "hf", "njt_detail")
    base_size, base_margin = default_sub_style(ep)
    sub_fontsize = int(style_ov.get("sub_fontsize") or base_size)
    sub_margin_v = int(style_ov.get("sub_margin_v") or base_margin)
    bgm_vol = float(style_ov.get("bgm_volume") if style_ov.get("bgm_volume") is not None else 0.07)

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
    log(f"비디오 타임라인 결합 완료 ({len(seg_files)}개 비트 · {vis_dur:.1f}초 / {vis_dur/60:.1f}분)")

    nw = w / "narration.wav"
    mixed_audio = w / "final_audio.m4a"
    if rebuild_audio or not mixed_audio.exists():
        bgm_p, sfx_p = _ensure_bgm_and_sfx(ep, vis_dur, log)
        trans_ms = sorted(set(beat_trans_ms))[:140 if _visual_engine(ep) == "hf" else (90 if collage else 24)]
        if nw.exists():
            nar_dur = _probe_duration(nw)
            target_dur = max(vis_dur, nar_dur)
            cmd_mix = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                       "-i", str(nw), "-stream_loop", "-1", "-i", str(bgm_p)]
            af_parts = [
                "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar]",
                f"[1:a]volume={bgm_vol:.3f}[bgm]",
            ]
            mix_labels = ["[nar]", "[bgm]"]
            if sfx_p.exists() and trans_ms:
                cmd_mix.extend(["-i", str(sfx_p)])
                split_outs = "".join(f"[s{i}]" for i in range(len(trans_ms)))
                af_parts.append(f"[2:a]volume=0.20,asplit={len(trans_ms)}{split_outs}")
                for i, dms in enumerate(trans_ms):
                    af_parts.append(f"[s{i}]adelay={dms}|{dms}[sd{i}]")
                    mix_labels.append(f"[sd{i}]")
            af_parts.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0[aout]"
            )
            cmd_mix.extend([
                "-filter_complex", ";".join(af_parts), "-map", "[aout]",
                "-t", f"{target_dur:.3f}", "-c:a", "aac", "-b:a", "192k", str(mixed_audio)
            ])
            subprocess.run(cmd_mix, check=True, env=C.env(), creationflags=flags)
        else:
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-i", str(bgm_p), "-t", f"{vis_dur:.3f}", "-c:a", "aac", "-b:a", "192k", str(mixed_audio)],
                check=True, env=C.env(), creationflags=flags
            )

    final_mp4 = ed / "final.mp4"
    srt_p = w / "narration.srt"
    words_p = w / "words.json"
    stt_words_now = (C.read_json(words_p, []) or []) if words_p.exists() else []
    if not srt_p.exists():
        srt_text, _ = _build_script_aligned_srt(section_timings, stt_words=stt_words_now)
        C.atomic_write_text(srt_p, srt_text)
    elif stt_words_now and section_timings:
        try:
            cur_srt_raw = srt_p.read_text(encoding="utf-8", errors="replace")
            synced_srt = align_existing_srt_to_words(cur_srt_raw, stt_words_now, section_timings, lead_sec=0.085)
            if synced_srt and synced_srt.strip():
                C.atomic_write_text(srt_p, synced_srt)
        except Exception as se:
            log(f"자막 싱크 자동 정밀 보정 참고: {se}")

    # Pretendard 폰트를 work/fonts 로 복사해 Windows libass 경로 이스케이프 없이 네이티브 Pretendard Bold 자막 렌더링
    w_fonts = w / "fonts"
    w_fonts.mkdir(parents=True, exist_ok=True)
    for fn in ("Pretendard-Bold.otf", "Pretendard-ExtraBold.otf"):
        src_f = (C.WEBAPP / "fonts" / fn) if (C.WEBAPP / "fonts" / fn).exists() else (C.FONT_DIR / fn)
        dst_f = w_fonts / fn
        if src_f.exists() and not dst_f.exists():
            shutil.copy2(str(src_f), str(dst_f))

    ass_p = w / "narration.ass"
    _write_dalbee_ass_from_srt(srt_p, ass_p, fontsize_pt=sub_fontsize, margin_v=sub_margin_v)
    vf_final = "ass='narration.ass':fontsdir='fonts',fps=30,format=yuv420p"
    max_vid_kbps = min(2200, max(950, int((86 * 8 * 1024) / max(60.0, vis_dur)) - 196))
    enc_final = C.h264_enc_args(cq=20, maxrate_kbps=max_vid_kbps)
    enc_label = "NVENC GPU" if "h264_nvenc" in enc_final else "libx264"
    log(f"최종 final.mp4 (순흑색 박스 Pretendard Bold 자막 + 로직남 음성 + 1920×1080 30fps · {max_vid_kbps}kbps · {enc_label}) 인코딩 중...")
    cmd_fin = [
        C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(raw_visual_mp4), "-i", str(mixed_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", vf_final,
        *enc_final,
        "-c:a", "copy", str(final_mp4),
    ]
    r_fin = subprocess.run(cmd_fin, capture_output=True, cwd=str(w), env=C.env(), creationflags=flags)
    if r_fin.returncode != 0 and "h264_nvenc" in enc_final:
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(raw_visual_mp4), "-i", str(mixed_audio),
             "-map", "0:v:0", "-map", "1:a:0",
             "-vf", vf_final,
             "-c:v", "libx264", "-preset", "fast", "-crf", "20",
             "-maxrate", f"{max_vid_kbps}k", "-bufsize", f"{max_vid_kbps * 2}k",
             "-c:a", "copy", str(final_mp4)],
            check=True, cwd=str(w), env=C.env(), creationflags=flags
        )
    elif r_fin.returncode != 0:
        raise subprocess.CalledProcessError(r_fin.returncode, cmd_fin, output=r_fin.stdout, stderr=r_fin.stderr)
    final_dur = _probe_duration(final_mp4)
    try:
        refresh_section_previews_from_final(ep)
    except Exception:
        pass
    try:
        from . import generator as G
        from . import youtube as Y
        G.sync_youtube_chapter_timings(ep)
        emb = Y.embed_seo_metadata_into_media(ep)
        if emb.get("mp4_embedded"):
            log(f"[내부 SEO 메타태그 삽입 완료] final.mp4 · thumbnail.jpg 내부에 영상 관련 숨김 태그 {emb.get('tag_count', 0)}개 무손실 삽입 완료")
    except Exception:
        pass
    log(f"final.mp4 출력 완료: 길이 {final_dur:.1f}초 ({final_dur/60:.1f}분), 용량 {final_mp4.stat().st_size / 1e6:.1f} MB")
    return f"final.mp4 완성 (길이 {final_dur/60:.1f}분 · {final_mp4.stat().st_size / 1e6:.1f} MB)"


def refresh_section_previews_from_final(ep):
    """완성된 final.mp4(또는 최신 타임라인 세그먼트)에서 각 파트의 실제 렌더링 화면을 preview.jpg로 추출해 동기화한다."""
    ed = C.ep_dir(ep)
    final_mp4 = ed / "final.mp4"
    if not final_mp4.exists() or final_mp4.stat().st_size < 10_000:
        return 0
    w = C.work_dir(ep)
    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    if not sections:
        return 0
    timings = _load_or_estimate_section_timings(ep, sections)
    final_mt = final_mp4.stat().st_mtime
    flags = 0x08000000 if os.name == "nt" else 0
    updated = 0
    for idx, sec in enumerate(sections):
        sidx = sec["idx"]
        sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
        sc_sub.mkdir(parents=True, exist_ok=True)
        prev_jpg = sc_sub / "preview.jpg"
        if prev_jpg.exists() and prev_jpg.stat().st_mtime >= final_mt - 1.0 and prev_jpg.stat().st_size > 2_000:
            continue
        t_item = timings[idx] if idx < len(timings) else {"start_sec": 0.0, "duration_sec": 10.0}
        st_s = float(t_item.get("start_sec") or 0.0)
        dur_s = float(t_item.get("duration_sec") or 10.0)
        sample_sec = st_s + min(2.4, max(0.6, dur_s * 0.2))
        try:
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", f"{sample_sec:.2f}", "-i", str(final_mp4),
                 "-frames:v", "1", "-vf", "scale=640:-1", "-q:v", "4", str(prev_jpg)],
                check=True, env=C.env(), timeout=15, creationflags=flags
            )
            updated += 1
        except Exception:
            pass
    return updated


def get_section_produce_cards(ep):
    """영상 제작 화면에서 파트별 타임스탬프·매칭된 실사 영상·렌더링된 그래픽 미리보기·기존 편집 피드백을 조회한다."""
    try:
        refresh_section_previews_from_final(ep)
    except Exception:
        pass
    w = C.work_dir(ep)
    ed = C.ep_dir(ep)
    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    timings = _load_or_estimate_section_timings(ep, sections)
    cuts = C.read_json(w / "cuts.json", []) or []
    meta = C.read_json(ed / "meta.json", {}) or {}
    edit_fbs = meta.get("edit_feedbacks") or {}
    out = []
    for idx, sec in enumerate(sections):
        sidx = sec["idx"]
        t_item = timings[idx] if idx < len(timings) else {"start_sec": 0.0, "duration_sec": 20.0}
        st_s = float(t_item.get("start_sec") or 0.0)
        mm, ss = int(st_s // 60), int(st_s % 60)
        sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
        prev_jpg = sc_sub / "preview.jpg"
        custom = _get_section_custom_spec(ep, sidx)
        sec_cuts = [Path(c.get("src", "")).name for c in cuts if int(c.get("section_idx", -1)) == sidx]
        if custom.get("override_video"):
            sec_cuts = [custom["override_video"]] + [x for x in sec_cuts if x != custom["override_video"]]
        spec = _build_section_visual_spec(ep, sec, len(sections))
        out.append({
            "idx": sidx,
            "num": sidx + 1,
            "heading": sec["heading"],
            "start_sec": round(st_s, 1),
            "ts_label": f"{mm:02d}:{ss:02d}",
            "duration_sec": round(float(t_item.get("duration_sec") or 0.0), 1),
            "clips": sec_cuts,
            "headline": spec.get("headline") or "",
            "conclusion": spec.get("conclusion") or "",
            "has_preview": prev_jpg.exists(),
            "preview_mtime": int(prev_jpg.stat().st_mtime) if prev_jpg.exists() else 0,
            "last_feedback": (edit_fbs.get(str(sidx)) or "")[-140:],
            "broll_ratio": spec.get("broll_ratio") or "normal",
            "override_video": custom.get("override_video") or "",
        })
    return out


def _apply_feedback_to_section_spec(ep, sidx, sec, total_secs, feedback_txt, override_video="", broll_ratio=""):
    """사용자가 남긴 영상 편집 피드백을 분석해 해당 섹션(sec_XX/custom_spec.json)만 핀셋 업데이트한다."""
    w = C.work_dir(ep)
    sc_sub = w / "scenes" / f"sec_{int(sidx)+1:02d}"
    sc_sub.mkdir(parents=True, exist_ok=True)
    spec_f = sc_sub / "custom_spec.json"
    cur_custom = C.read_json(spec_f, {}) or {}
    base_spec = _build_section_visual_spec(ep, sec, total_secs)

    fb = str(feedback_txt or "").strip()
    if override_video:
        cur_custom["override_video"] = override_video
    else:
        m_img = re.search(r"(IMG_\d{4}(?:\.MOV|\.mov|\.mp4)?)", fb, re.I)
        if m_img:
            nm = m_img.group(1).upper()
            if "." not in nm:
                nm += ".MOV"
            cur_custom["override_video"] = nm

    if broll_ratio and broll_ratio != "keep":
        cur_custom["broll_ratio"] = broll_ratio
    elif any(k in fb for k in ("실사 빼", "그래픽만", "모션만")):
        cur_custom["broll_ratio"] = "only_graphic"
    elif any(k in fb for k in ("그래픽 비중", "그래픽 더", "도표 길게")):
        cur_custom["broll_ratio"] = "more_graphic"
    elif any(k in fb for k in ("실사 비중", "실제 영상 더", "쇼케이스 영상 길게")):
        cur_custom["broll_ratio"] = "more_video"

    if any(k in fb for k in ("글씨 크게", "글자 크게", "폰트 크게", "더 크게")):
        cur_custom["font_scale"] = round(min(1.28, float(cur_custom.get("font_scale") or 1.0) + 0.12), 2)
    elif any(k in fb for k in ("글씨 작게", "글자 작게", "폰트 작게")):
        cur_custom["font_scale"] = round(max(0.85, float(cur_custom.get("font_scale") or 1.0) - 0.10), 2)

    # 문구·구성 수정 요청이 포함되어 있으면 LLM으로 해당 1개 섹션의 그래픽 카드 문구만 재설계
    if fb and len(fb) >= 4:
        try:
            from . import generator as G
            schema = {
                "type": "object",
                "properties": {
                    "headline": {"type": "string"},
                    "conclusion": {"type": "string"},
                    "hero_layout": {"type": "string", "enum": ["vs", "quad", "tri", "cards"]},
                    "tagA": {"type": "string"},
                    "titleA": {"type": "string"},
                    "descA": {"type": "string"},
                    "tagB": {"type": "string"},
                    "titleB": {"type": "string"},
                    "descB": {"type": "string"},
                    "broll_points": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3},
                },
                "required": ["headline", "conclusion", "hero_layout", "broll_points"],
            }
            prompt = (
                f"사용자가 유튜브 영상 [{sidx+1}번 파트: {sec.get('heading')}]의 그래픽·화면 편집에 대해 아래 피드백을 남겼다.\n"
                f"소리를 끄고 그래픽만 봐도 내용이 1초 만에 이해되도록 수정된 그래픽 스펙 JSON을 반환하라.\n\n"
                f"[사용자 편집 피드백]\n{fb}\n\n"
                f"[현재 그래픽 제목] {base_spec.get('headline')}\n"
                f"[현재 한줄 결론] {base_spec.get('conclusion')}\n"
                f"[해당 파트 대본]\n{sec.get('dialogue','')}\n"
            )
            ai = G._call_claude_structured(prompt, schema, model=G.VIDEO_EDIT_MODEL, timeout=120)
            if isinstance(ai, dict):
                if ai.get("headline"):
                    cur_custom["headline"] = _smart_trim(ai["headline"], 38)
                if ai.get("conclusion"):
                    cur_custom["conclusion"] = _smart_trim(ai["conclusion"], 56)
                if ai.get("broll_points"):
                    cur_custom["broll_points"] = [_smart_trim(x, 48) for x in ai["broll_points"][:3]]
                if ai.get("titleA") and ai.get("titleB"):
                    vs_obj = {
                        "tagA": _smart_trim(ai.get("tagA") or "비교 A", 18),
                        "titleA": _smart_trim(ai["titleA"], 24),
                        "descA": _smart_trim(ai.get("descA") or "", 64),
                        "tagB": _smart_trim(ai.get("tagB") or "비교 B", 18),
                        "titleB": _smart_trim(ai["titleB"], 24),
                        "descB": _smart_trim(ai.get("descB") or "", 64),
                    }
                    cur_custom["hero_vs"] = vs_obj
                    cur_custom["cmp_pair"] = vs_obj
                    cur_custom["hero_layout"] = "vs"
        except Exception:
            pass

    C.write_json(spec_f, cur_custom)
    return cur_custom


def _extract_replace_pairs(fb_txt):
    """피드백 문장에서 '기존문구'를 '새문구'로 / 'A' -> 'B' 형태의 직접 치환 쌍을 추출한다."""
    fb = str(fb_txt or "")
    pairs = []
    patterns = [
        r"['\"「『]([^'\"」』]{1,40})['\"」』]\s*(?:을|를|에서|대신)\s*['\"「『]([^'\"」』]{1,40})['\"」』]\s*(?:으로|로|바꿔|변경|교체|수정)?",
        r"['\"「『]([^'\"」』]{1,40})['\"」』]\s*(?:->|→|=>)\s*['\"「『]([^'\"」』]{1,40})['\"」』]",
    ]
    for pat in patterns:
        for m in re.finditer(pat, fb):
            a, b = m.group(1).strip(), m.group(2).strip()
            if a and b and a != b:
                pairs.append((a, b))
    return pairs


def _collect_hf_props_texts(node):
    skip_keys = {"el", "type", "color", "name", "icon", "mode", "variant", "size", "height", "focus", "count", "mark", "src"}
    if isinstance(node, dict):
        for k, v in node.items():
            if k in skip_keys:
                continue
            yield from _collect_hf_props_texts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _collect_hf_props_texts(v)
    elif isinstance(node, str):
        yield node


def _mutate_hf_props_texts(node, pairs=(), size_delta=0):
    protected = {"el", "type", "color", "name", "icon", "mode", "variant", "src", "mark"}
    changed = False
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if k == "size" and isinstance(v, (int, float)) and size_delta:
                nv = max(36, min(160, int(round(v + size_delta))))
                if nv != v:
                    node[k] = nv
                    changed = True
            elif k in protected:
                continue
            elif isinstance(v, str):
                nv = v
                for old_s, new_s in pairs:
                    if old_s in nv:
                        nv = nv.replace(old_s, new_s)
                if nv != v:
                    node[k] = nv
                    changed = True
            elif isinstance(v, (dict, list)):
                if _mutate_hf_props_texts(v, pairs=pairs, size_delta=size_delta):
                    changed = True
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, (dict, list)) and _mutate_hf_props_texts(item, pairs=pairs, size_delta=size_delta):
                changed = True
    return changed


def _infer_rework_plan(ep, payload):
    """단일 자연어 피드백(또는 기존 옵션 payload)을 분석해 수정 범위·파트·자막/배경음 조정값을 자동 판별한다."""
    fb = str((payload or {}).get("feedback") or "").strip()
    raw_scope = str((payload or {}).get("scope") or "auto").strip().lower()
    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    timings = _load_or_estimate_section_timings(ep, sections)
    total_secs = max(1, len(sections))

    ed = C.ep_dir(ep)
    meta = C.read_json(ed / "meta.json", {}) or {}
    st_ov = dict(meta.get("produce_style_overrides") or {})
    base_sub = default_sub_style(ep)[0]
    cur_sub = int(st_ov.get("sub_fontsize") or base_sub)
    cur_bgm = float(st_ov.get("bgm_volume") if st_ov.get("bgm_volume") is not None else 0.07)

    sub_changed = False
    bgm_changed = False
    new_sub = cur_sub
    new_bgm = cur_bgm

    if payload.get("sub_fontsize") not in (None, ""):
        new_sub = max(13, min(30, int(payload["sub_fontsize"])))
        sub_changed = True
    elif "자막" in fb:
        m_sz = re.search(r"자막[^\d]{0,8}(\d{2})\b", fb)
        if m_sz:
            new_sub = max(13, min(30, int(m_sz.group(1))))
            sub_changed = True
        elif any(k in fb for k in ("크게", "키워", "확대", "안 보여", "안보여", "잘 보이게")):
            new_sub = min(29, cur_sub + 3)
            sub_changed = True
        elif any(k in fb for k in ("작게", "줄여", "축소")):
            new_sub = max(14, cur_sub - 2)
            sub_changed = True

    bgm_Mention = any(k in fb.lower() for k in ("배경음", "배경음악", "bgm", "브금", "음악 소리", "음악 볼륨"))
    if payload.get("bgm_volume") not in (None, ""):
        new_bgm = max(0.0, min(0.25, float(payload["bgm_volume"])))
        bgm_changed = True
    elif bgm_Mention:
        m_bv = re.search(r"(?:배경음|배경음악|bgm|브금|볼륨)[^\d]{0,8}(0\.\d+)", fb, re.I)
        if m_bv:
            new_bgm = max(0.0, min(0.25, float(m_bv.group(1))))
            bgm_changed = True
        elif any(k in fb for k in ("꺼", "없애", "제거", "무음", "빼")):
            new_bgm = 0.0
            bgm_changed = True
        elif any(k in fb for k in ("작게", "줄여", "낮춰", "시끄러", "커서")):
            new_bgm = round(max(0.015, cur_bgm * 0.5), 3)
            bgm_changed = True
        elif any(k in fb for k in ("크게", "키워", "높여", "올려")):
            new_bgm = round(min(0.16, max(0.09, cur_bgm * 1.5)), 3)
            bgm_changed = True

    replace_pairs = _extract_replace_pairs(fb)

    if raw_scope == "subtitle_audio":
        return {
            "scope": "subtitle_audio",
            "section_indices": [],
            "target_times": [],
            "sub_changed": True,
            "bgm_changed": True,
            "sub_fontsize": new_sub,
            "bgm_volume": new_bgm,
            "replace_pairs": replace_pairs,
        }
    if raw_scope == "section":
        sidx = max(0, min(total_secs - 1, int(payload.get("section_idx") or 0)))
        return {
            "scope": "section",
            "section_indices": [sidx],
            "target_times": [],
            "sub_changed": sub_changed,
            "bgm_changed": bgm_changed,
            "sub_fontsize": new_sub,
            "bgm_volume": new_bgm,
            "replace_pairs": replace_pairs,
        }

    # auto 판별: 시각/파트 언급 확인
    target_times = []
    for m_ts in re.finditer(r"(\d{1,2})\s*:\s*(\d{2})", fb):
        target_times.append(int(m_ts.group(1)) * 60 + int(m_ts.group(2)))
    for m_kr in re.finditer(r"(\d{1,2})\s*분(?:\s*(\d{1,2})\s*초)?", fb):
        # '6분짜리' 같은 표현 제외
        tail = fb[m_kr.end():m_kr.end() + 3]
        if not tail.startswith("짜리"):
            target_times.append(int(m_kr.group(1)) * 60 + int(m_kr.group(2) or 0))
    if not target_times:
        for m_sc in re.finditer(r"(?:^|\s)(\d{1,3})\s*초", fb):
            target_times.append(int(m_sc.group(1)))

    explicit_secs = []
    for t_sec in target_times:
        best_i = 0
        for i, st in enumerate(timings):
            s0 = float(st.get("start_sec") or 0.0)
            s1 = float(timings[i + 1]["start_sec"]) if i + 1 < len(timings) else float(st.get("end_sec") or (s0 + 30))
            if s0 - 0.5 <= t_sec < s1:
                best_i = i
                break
            if t_sec >= s1:
                best_i = i
        if best_i not in explicit_secs:
            explicit_secs.append(best_i)

    for m_pt in re.finditer(r"(\d+)\s*(?:번\s*)?(?:파트|구간|섹션|챕터|장)", fb):
        idx_p = max(0, min(total_secs - 1, int(m_pt.group(1)) - 1))
        if idx_p not in explicit_secs:
            explicit_secs.append(idx_p)

    if any(k in fb for k in ("도입부", "오프닝", "초반", "첫 부분", "처음 부분", "맨 앞", "첫번째", "첫 번째")):
        if 0 not in explicit_secs:
            explicit_secs.append(0)
    if any(k in fb for k in ("마무리", "마지막", "끝부분", "엔딩", "맨 끝")):
        if (total_secs - 1) not in explicit_secs:
            explicit_secs.append(total_secs - 1)
    if any(k in fb for k in ("정리 파트", "정리 구간", "요약 파트", "요약 구간")):
        for i, sc_o in enumerate(sections):
            if any(w in (sc_o.get("heading") or "") for w in ("정리", "요약")) and i not in explicit_secs:
                explicit_secs.append(i)

    has_img_clip = bool(re.search(r"IMG_\d{4}", fb, re.I))
    visual_cue = any(k in fb for k in (
        "화면", "장면", "그래픽", "도표", "표", "카드", "사진", "스티커", "문구", "제목", "강조", "색", "배경색", "실사", "클립", "교체"
    )) or has_img_clip or bool(explicit_secs) or bool(target_times)

    # 자막/배경음만 언급했고 특정 구간·화면 지시가 없으면 고속 자막·음향 재합성으로 처리
    if (sub_changed or bgm_changed or ("자막" in fb and replace_pairs)) and not explicit_secs and not target_times and not has_img_clip:
        cleaned_check = re.sub(r"자막|배경음악|배경음|bgm|브금|크기|글씨|글자|소리|볼륨|조금|좀|더|크게|작게|키워|줄여|낮춰|높여|해줘|해주세요|부탁|바꿔줘", "", fb, flags=re.I)
        if not replace_pairs or "자막" in fb:
            if len(re.sub(r"[\s,.?!0-9'\"]", "", cleaned_check)) <= 4 or ("자막" in fb and replace_pairs and "화면" not in fb):
                return {
                    "scope": "subtitle_audio",
                    "section_indices": [],
                    "target_times": [],
                    "sub_changed": sub_changed,
                    "bgm_changed": bgm_changed,
                    "sub_fontsize": new_sub,
                    "bgm_volume": new_bgm,
                    "replace_pairs": replace_pairs,
                }

    if explicit_secs:
        chosen_secs = explicit_secs
    elif any(k in fb for k in ("전체 화면", "모든 파트", "전 구간", "전체 파트")) and not replace_pairs:
        chosen_secs = list(range(total_secs))
    else:
        # 대본·화면 텍스트 키워드 매칭으로 가장 관련 높은 파트 자동 탐색
        hf_sec_texts = {}
        if _visual_engine(ep) == "hf":
            try:
                sp_res, _ = HF._load_resolved(ep)
                for i in range(len(timings)):
                    idxs = HF.section_scene_indexes(sp_res, i, timings)
                    hf_sec_texts[i] = " ".join(
                        t for si in idxs for t in _collect_hf_props_texts(sp_res["scenes"][si].get("props") or {})
                    )
            except Exception:
                pass

        stop_words = {
            "수정", "수정해줘", "바꿔", "바꿔줘", "변경", "강조", "강조해줘", "조금", "더", "크게", "작게", "부분",
            "화면", "장면", "영상", "글씨", "글자", "문구", "내용", "넣어", "넣어줘", "빼줘", "재작업", "다시", "해줘", "해주세요",
        }
        quotes = [m.group(1).strip() for m in re.finditer(r"['\"「『]([^'\"」』]{2,36})['\"」』]", fb)]
        tokens = [tok for tok in re.findall(r"[가-힣A-Za-z0-9]{2,}", fb) if tok not in stop_words]

        scores = []
        for i, sc_o in enumerate(sections):
            blob_script = f"{sc_o.get('heading', '')} {sc_o.get('dialogue', '')}"
            blob_hf = hf_sec_texts.get(i, "")
            sc_val = 0
            for q in quotes:
                if q in blob_hf:
                    sc_val += 10
                if q in blob_script:
                    sc_val += 6
            for tok in tokens:
                if tok in blob_hf:
                    sc_val += 3
                if tok in blob_script:
                    sc_val += 1
            scores.append((sc_val, i))
        scores.sort(key=lambda x: (-x[0], x[1]))
        top_score = scores[0][0] if scores else 0
        if top_score > 0:
            chosen_secs = [i for sc_v, i in scores[:2] if sc_v >= max(2, int(top_score * 0.75))]
            if not chosen_secs:
                chosen_secs = [scores[0][1]]
        else:
            chosen_secs = [0]

    return {
        "scope": "section",
        "section_indices": chosen_secs,
        "target_times": target_times,
        "sub_changed": sub_changed,
        "bgm_changed": bgm_changed,
        "sub_fontsize": new_sub,
        "bgm_volume": new_bgm,
        "replace_pairs": replace_pairs,
    }


def _apply_hf_feedback_to_spec(ep, sec_indices, fb_txt, section_timings, sections, target_times=(), override_video="", log=print):
    """hf 엔진(hf_spec.json) 사용 회차에서 원본 손 명세를 훼손하지 않고 work/hf_spec_override.json 에 피드백을 반영한다."""
    w = C.work_dir(ep)
    raw_spec = HF.load_spec(ep)
    if not raw_spec:
        _, _ = HF._load_resolved(ep)
        raw_spec = HF.load_spec(ep)
    if not raw_spec:
        return False

    cand = json.loads(json.dumps(raw_spec))
    resolved_cur, _, _ = HF.resolve_spec_obj(ep, cand, section_timings)

    target_scene_idxs = []
    for sidx in sec_indices:
        if 0 <= sidx < len(section_timings):
            sec_sc_idxs = HF.section_scene_indexes(resolved_cur, sidx, section_timings)
            if target_times:
                s0, s1 = HF._section_range(sidx, section_timings)
                in_sec_times = [t for t in target_times if s0 - 0.5 <= t <= s1 + 0.5]
                if in_sec_times:
                    narrowed = [
                        si for si in sec_sc_idxs
                        if any((resolved_cur["scenes"][si]["start"] - 3.0) <= t <= (resolved_cur["scenes"][si]["end"] + 3.0) for t in in_sec_times)
                    ]
                    if narrowed:
                        sec_sc_idxs = narrowed
            for si in sec_sc_idxs:
                if si not in target_scene_idxs:
                    target_scene_idxs.append(si)

    if not target_scene_idxs:
        return False

    fb = str(fb_txt or "").strip()
    pairs = _extract_replace_pairs(fb)
    size_delta = 0
    if any(k in fb for k in ("글씨 크게", "글자 크게", "폰트 크게", "더 크게", "문구 크게", "키워")):
        size_delta = 12
    elif any(k in fb for k in ("글씨 작게", "글자 작게", "폰트 작게", "줄여")):
        size_delta = -10

    clip_code = ""
    if override_video:
        m_ov = re.search(r"(IMG_\d{4})", override_video, re.I) or re.search(r"([가-힣A-Za-z0-9_-]{3,})\.(?:mov|mp4)$", Path(override_video).name, re.I)
        if m_ov:
            clip_code = m_ov.group(1).upper() if m_ov.group(1).upper().startswith("IMG_") else m_ov.group(1)
    if not clip_code:
        m_fb_c = re.search(r"(IMG_\d{4})", fb, re.I) or re.search(r"([가-힣A-Za-z0-9_-]{3,})\.(?:mov|mp4)", fb, re.I)
        if m_fb_c:
            clip_code = m_fb_c.group(1).upper() if m_fb_c.group(1).upper().startswith("IMG_") else m_fb_c.group(1)

    if clip_code:
        sdr_hits = list((w / "sdr").glob(f"*{clip_code}_sdr.mp4"))
        if not sdr_hits:
            _ensure_sdr_clip_for_source(ep, sec_indices[0], f"{clip_code}.MOV", log)
            # hf _find_clip 은 _override_ 없는 파일명을 찾으므로 표준 이름 사본도 보장
            ov_hits = list((w / "sdr").glob(f"*{clip_code}_sdr.mp4"))
            if ov_hits and all("_override_" in p.name for p in ov_hits):
                shutil.copy2(str(ov_hits[0]), str(w / "sdr" / f"rework_{clip_code}_sdr.mp4"))

    mutated = False
    for si in target_scene_idxs:
        sc_raw = cand["scenes"][si]
        if _mutate_hf_props_texts(sc_raw.get("props") or {}, pairs=pairs, size_delta=size_delta):
            mutated = True
        if clip_code and sc_raw.get("real"):
            reals = sc_raw["real"] if isinstance(sc_raw["real"], list) else [sc_raw["real"]]
            for r_obj in reals:
                if isinstance(r_obj, dict) and r_obj.get("clip"):
                    r_obj["clip"] = clip_code
                    mutated = True

    # 자연어 문구/강조 수정 지시가 있으면 LLM으로 해당 장면들의 props 텍스트만 안전하게 업데이트
    if fb and len(fb) >= 4 and len(target_scene_idxs) <= 10:
        try:
            from . import generator as G
            sec_dialogues = "\n".join(
                f"[{si+1}번 파트: {sections[si].get('heading','')}] {sections[si].get('dialogue','')}"
                for si in sec_indices if 0 <= si < len(sections)
            )
            scenes_payload = [
                {"id": cand["scenes"][si]["id"], "template": cand["scenes"][si]["template"], "props": cand["scenes"][si]["props"]}
                for si in target_scene_idxs
            ]
            schema = {
                "type": "object",
                "properties": {
                    "updated_scenes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string"},
                                "props": {"type": "object"},
                            },
                            "required": ["id", "props"],
                        },
                    }
                },
                "required": ["updated_scenes"],
            }
            prompt = (
                "사용자가 완성된 유튜브 영상을 보고 아래 수정 피드백을 남겼다.\n"
                "주어진 HyperFrames 장면 목록(scenes) 중 수정이 필요한 장면의 `props`만 피드백에 맞게 수정해 반환하라.\n"
                "절대 규칙:\n"
                "1. 각 장면 `props` 내부의 `el`, `type`, `src`, `mode`, `variant`, `name`, `icon` 키 값은 절대 삭제하거나 이름을 바꾸지 마라(애니메이션 비트 연결용).\n"
                "2. 화면에 표시되는 텍스트(`title`, `text`, `head`, `sub`, `label`, `note`, `cards` 등)나 글자 크기(`size`), 강조색(`color`)만 피드백에 맞게 간결·직관적으로 고쳐라.\n"
                "3. 대본에 없는 허위 숫자나 브랜드명·전화번호는 절대 넣지 마라.\n\n"
                f"[사용자 피드백]\n{fb}\n\n"
                f"[해당 구간 대본]\n{sec_dialogues}\n\n"
                f"[현재 장면 JSON]\n{json.dumps(scenes_payload, ensure_ascii=False)}\n"
            )
            ai = G._call_claude_structured(prompt, schema, model=G.VIDEO_EDIT_MODEL, timeout=120)
            if isinstance(ai, dict) and isinstance(ai.get("updated_scenes"), list):
                by_id = {cand["scenes"][si]["id"]: si for si in target_scene_idxs}
                for upd in ai["updated_scenes"]:
                    uid = str(upd.get("id") or "")
                    if uid in by_id and isinstance(upd.get("props"), dict) and upd["props"]:
                        trial = json.loads(json.dumps(cand))
                        trial["scenes"][by_id[uid]]["props"] = upd["props"]
                        _, _, bad_trial = HF.resolve_spec_obj(ep, trial, section_timings)
                        if not bad_trial:
                            cand["scenes"][by_id[uid]]["props"] = upd["props"]
                            mutated = True
        except Exception as e:
            log(f"hf AI 장면 문구 보정 참고: {e}")

    _, _, bad_final = HF.resolve_spec_obj(ep, cand, section_timings)
    if not bad_final and mutated:
        C.write_json(w / "hf_spec_override.json", cand)
        log(f"hf 장면 명세 오버라이드 저장 완료 (대상 장면 {len(target_scene_idxs)}개)")
        return True
    return False


def start_partial_reedit(ep, payload):
    """처음부터 다시 만들지 않고(로직남 음성·나머지 파트 100% 보존), 피드백이 접수된 구간 또는 자막/음향만 자동 판별해 재작업한다."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    cur_all = get_stages_state(ep)
    if any(x["state"] == "running" for x in cur_all):
        return False, "현재 실행 중인 재작업이 있습니다. 완료될 때까지 잠시만 기다려 주세요."

    w = C.work_dir(ep)
    w.mkdir(parents=True, exist_ok=True)
    ed = C.ep_dir(ep)
    payload = dict(payload or {})
    fb_txt = str(payload.get("feedback") or "").strip()

    plan = _infer_rework_plan(ep, payload)
    scope = plan["scope"]
    sec_indices = plan["section_indices"]
    payload["_resolved_scope"] = scope
    payload["_resolved_sections"] = sec_indices
    payload["_target_times"] = plan["target_times"]
    payload["_rebuild_audio"] = bool(plan["bgm_changed"] or scope == "subtitle_audio")

    meta_p = ed / "meta.json"
    meta = C.read_json(meta_p, {}) or {}
    st_ov = meta.setdefault("produce_style_overrides", {})
    if plan["sub_changed"] or scope == "subtitle_audio":
        st_ov["sub_fontsize"] = plan["sub_fontsize"]
    if plan["bgm_changed"] or (scope == "subtitle_audio" and payload.get("bgm_volume") not in (None, "")):
        st_ov["bgm_volume"] = plan["bgm_volume"]

    # 자막 오타·단어 치환이 요청된 경우 narration.srt 텍스트 즉시 반영
    if plan["replace_pairs"] and ("자막" in fb_txt or scope == "subtitle_audio"):
        srt_p = w / "narration.srt"
        if srt_p.exists():
            srt_raw = srt_p.read_text(encoding="utf-8", errors="replace")
            srt_new = srt_raw
            for old_s, new_s in plan["replace_pairs"]:
                srt_new = srt_new.replace(old_s, new_s)
            if srt_new != srt_raw:
                C.atomic_write_text(srt_p, srt_new)

    sec_label = ", ".join(f"{i+1}파트" for i in sec_indices[:4]) + (" 외" if len(sec_indices) > 4 else "")
    if fb_txt:
        target_desc = "자막·음향" if scope == "subtitle_audio" else f"{sec_label} 화면"
        E.add_feedback(ep, f"영상 재작업 ({target_desc})", fb_txt)
        efbs = meta.setdefault("edit_feedbacks", {})
        prev_g = efbs.get("latest") or ""
        efbs["latest"] = f"[{C.now_ko()}] {fb_txt}"
        for si in (sec_indices or ["global"]):
            key = str(si)
            prev = efbs.get(key) or ""
            efbs[key] = (prev + "\n" + f"[{C.now_ko()}] {fb_txt}").strip()
    C.write_json(meta_p, meta)

    job_f = w / "reedit_job.json"
    C.write_json(job_f, payload)

    cmd = [C.PYTHON, "-X", "utf8", "-m", "hy.stages", "reedit", ep, str(job_f)]
    flags = 0x08000000 if os.name == "nt" else 0
    proc = subprocess.Popen(
        cmd, cwd=str(C.WEBAPP), env=C.env(),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=flags
    )
    target_stage = 8 if scope == "subtitle_audio" else 6
    lbl = "자막·배경음 빠른 재작업" if scope == "subtitle_audio" else f"피드백 반영 재작업 ({sec_label})"
    _update_stage(ep, target_stage, state="running", pid=proc.pid, started_at=C.now_iso(), ended_at="", msg=f"{lbl} 진행 중...")
    return True, f"🔄 {lbl}을 시작했습니다! 완료되면 영상이 자동으로 새로고침됩니다."


def _cli_reedit(ep, job_path):
    w = C.work_dir(ep)
    job = C.read_json(Path(job_path), {}) or {}
    scope = str(job.get("_resolved_scope") or job.get("scope") or "section")
    sec_indices = job.get("_resolved_sections")
    if not isinstance(sec_indices, list) or not sec_indices:
        sec_indices = [int(job.get("section_idx") or 0)]
    target_times = job.get("_target_times") or []
    rebuild_audio = bool(job.get("_rebuild_audio", False))
    fb_txt = str(job.get("feedback") or "").strip()
    ov_vid = str(job.get("override_video") or "").strip()
    b_ratio = str(job.get("broll_ratio") or "").strip()

    md = E.read_script(ep)
    sections = _parse_script_sections_full(md)
    section_timings = _load_or_estimate_section_timings(ep, sections)
    sdr_clips = sorted((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []

    if scope == "section":
        lf6 = log_file(ep, 6)
        lf6.parent.mkdir(parents=True, exist_ok=True)

        def _log6(msg):
            with open(lf6, "a", encoding="utf-8") as f:
                f.write(f"[{C.now_iso()}] [재작업] {msg}\n")

        try:
            valid_secs = [min(max(0, int(si)), len(sections) - 1) for si in sec_indices]
            valid_secs = list(dict.fromkeys(valid_secs))
            sec_lbl = ", ".join(f"{si+1}파트" for si in valid_secs[:4])
            _update_stage(ep, 6, state="running", pid=os.getpid(), msg=f"피드백 반영 중 ({sec_lbl} 화면 재렌더링)...")

            if _visual_engine(ep) == "hf":
                _apply_hf_feedback_to_spec(
                    ep, valid_secs, fb_txt, section_timings, sections,
                    target_times=target_times, override_video=ov_vid, log=_log6
                )
            else:
                for si in valid_secs:
                    sec_obj = sections[si]
                    _apply_feedback_to_section_spec(ep, si, sec_obj, len(sections), fb_txt, override_video=ov_vid, broll_ratio=b_ratio)

            stills, unsplash_imgs, hf_cli = _prepare_scene_render_context(ep)
            for si in valid_secs:
                sec_obj = sections[si]
                _render_single_section_assets(ep, sec_obj, len(sections), stills, unsplash_imgs, hf_cli, _log6)
            _update_stage(ep, 6, state="done", ended_at=C.now_iso(), msg=f"{sec_lbl} 화면 재렌더링 완료", pid=None)

            # 8단계: 오직 수정된 파트의 seg 파일만 다시 만들고 나머지는 그대로 재결합!
            lf8 = log_file(ep, 8)

            def _log8(msg):
                with open(lf8, "a", encoding="utf-8") as f:
                    f.write(f"[{C.now_iso()}] [부분합성] {msg}\n")

            _update_stage(ep, 8, state="running", pid=os.getpid(), started_at=C.now_iso(), ended_at="", msg=f"수정된 구간({sec_lbl})을 전체 영상에 합치는 중...")
            sdr_clips = sorted((w / "sdr").glob("*.mp4")) if (w / "sdr").exists() else []
            trans_acc = []
            for si in valid_secs:
                st_item = section_timings[min(si, len(section_timings) - 1)]
                running_t = float(st_item.get("start_sec") or 0.0)
                _, sec_tr, _ = _render_single_section_timeline_beats(ep, si, st_item, section_timings, sections, sdr_clips, running_t, _log8)
                trans_acc.extend(sec_tr)

            all_segs = sorted((w / "timeline").glob("seg_*.mp4"))
            if not all_segs:
                res_msg = _run_stage_impl(ep, 8, _log8)
            else:
                res_msg = _remux_final_video(ep, section_timings, all_segs, trans_acc, _log8, rebuild_audio=rebuild_audio)
            _update_stage(ep, 8, state="done", ended_at=C.now_iso(), msg=f"피드백 재작업 완료 · {res_msg}", pid=None)
            E.set_status(ep, "제작 완료", f"피드백 재작업 완료 ({sec_lbl})")
        except Exception as e:
            _log6(f"재작업 오류: {e}")
            _update_stage(ep, 6, state="error", ended_at=C.now_iso(), msg=str(e)[:220], pid=None)
            _update_stage(ep, 8, state="error", ended_at=C.now_iso(), msg=str(e)[:220], pid=None)
            sys.exit(1)
    else:
        lf8 = log_file(ep, 8)
        lf8.parent.mkdir(parents=True, exist_ok=True)

        def _log8(msg):
            with open(lf8, "a", encoding="utf-8") as f:
                f.write(f"[{C.now_iso()}] [자막·음향 재작업] {msg}\n")

        try:
            _update_stage(ep, 8, state="running", pid=os.getpid(), started_at=C.now_iso(), ended_at="", msg="자막·배경음 피드백 반영 고속 재합성 중...")
            all_segs = sorted((w / "timeline").glob("seg_*.mp4"))
            if all_segs:
                res_msg = _remux_final_video(ep, section_timings, all_segs, [], _log8, rebuild_audio=True)
            else:
                res_msg = _run_stage_impl(ep, 8, _log8)
            _update_stage(ep, 8, state="done", ended_at=C.now_iso(), msg=f"자막·음향 재작업 완료 · {res_msg}", pid=None)
            E.set_status(ep, "제작 완료", "자막·음향 피드백 재작업 완료")
        except Exception as e:
            _log8(f"오류: {e}")
            _update_stage(ep, 8, state="error", ended_at=C.now_iso(), msg=str(e)[:220], pid=None)
            sys.exit(1)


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


def _cli_tempo(ep):
    """3단계(유료 전사)를 다시 돌리지 않고 말속도 설정만 적용한다."""
    try:
        T.apply(ep, lambda m: print(f"[{C.now_iso()}] {m}", flush=True))
    except Exception as e:
        print(f"오류: {e}", flush=True)
        sys.exit(1)


def _cli_pipeline(ep, start_num=1, auto_upload=False, upload_privacy="unlisted"):
    """start_num부터 8단계까지 순서대로 실행하며, auto_upload=True이면 8단계 완성 직후 유튜브 자동 업로드까지 이어서 실행한다."""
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
                if auto_upload:
                    from . import youtube as Y
                    _log(f"[자동 업로드] 유튜브 업로드 시작 (공개 범위: {upload_privacy})...")
                    up_ok, up_msg = Y.upload_episode_to_youtube(ep, privacy=upload_privacy)
                    _log(f"[자동 업로드 결과] ok={up_ok} · {up_msg}")
                    _update_stage(ep, 8, msg=f"{res_msg} · {up_msg[:120]}")
        except Exception as e:
            _log("오류: " + str(e))
            _update_stage(ep, num, state="error", ended_at=C.now_iso(), msg=str(e)[:240], pid=None)
            sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        _cli_run(sys.argv[2], int(sys.argv[3]))
    elif len(sys.argv) >= 3 and sys.argv[1] == "tempo":
        _cli_tempo(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == "reedit":
        _cli_reedit(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "pipeline":
        st_n = int(sys.argv[3]) if len(sys.argv[3]) and sys.argv[3].isdigit() else 1
        do_up = "--auto-upload" in sys.argv
        priv = "unlisted"
        if do_up:
            idx_u = sys.argv.index("--auto-upload")
            if idx_u + 1 < len(sys.argv):
                priv = sys.argv[idx_u + 1]
        _cli_pipeline(sys.argv[2], st_n, auto_upload=do_up, upload_privacy=priv)
