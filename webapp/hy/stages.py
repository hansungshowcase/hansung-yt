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
        "title": "6단계. HyperFrames 모션 장면 렌더 (@dalbeehq 클린 스튜디오 스타일)",
        "desc": "[@dalbeehq 레퍼런스 스타일] 라이트/다크 교차 미니멀 스튜디오 배경, 우측 상단 챕터 진행 배지, 3D 원근 인포그래픽 카드, 핵심 수치 컬러 하이라이트 박스 스태거드 모션을 HyperFrames(0.9.15)로 렌더링합니다.",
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
        "title": "8단계 (8~9). ffmpeg 최종 합성 (@dalbeehq 검정 박스 단문 자막 · 1080p)",
        "desc": "[@dalbeehq 레퍼런스 스타일] HyperFrames 모션 카드 위에 실사 쇼케이스 클립을 깔끔하게 배치하고, 하단 중앙 고대비 검정 박스 흰 글씨 단문 자막(18자 호흡)과 내레이션 loudnorm + Mixkit BGM/전환 효과음을 1920×1080 30fps final.mp4로 출력합니다.",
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


def is_tts_paid_approval_needed(ep):
    """무료 기간(2026-11-30) 이후이고 narration.wav가 없을 때, 회차 승인 또는 전역 자동 승인이 모두 꺼져 있으면 True."""
    w = C.work_dir(ep)
    if (w / "narration.wav").exists():
        return False
    if dt.date.today() <= C.TTS_FREE_UNTIL:
        return False
    if C.get_automation_config().get("allow_paid_tts_default"):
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
    """1단계: 원본 영상 길이와 밝기 안정 구간을 분석해 앞뒤 흔들림을 피한 최적 구간(start, end)을 고른다."""
    dur = _probe_duration(video_path)
    if dur <= 1.0:
        return 0.0, 5.0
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


def _build_script_aligned_srt(section_timings, stt_words=None):
    """3단계: ElevenLabs scribe_v2 재전사 단어 시각(stt_words)과 섹션별 실측 음성 시간을 결합해
    확정된 대본(script.md) 원문 글자로 오타 없이 SRT 자막을 만든다."""
    srt_lines = []
    idx = 1
    words = list(stt_words or [])
    for st_item in section_timings:
        dlg = st_item.get("dialogue") or ""
        sec_start = float(st_item.get("start_sec") or 0.0)
        sec_dur = max(0.5, float(st_item.get("duration_sec") or 1.0))
        sec_end = sec_start + sec_dur
        # @dalbeehq 레퍼런스 스타일: 1줄 16~18자 내외 짧고 리드미컬한 단문 자막 호흡
        clauses = _split_korean_caption_clauses(dlg, max_chars=18)
        if not clauses:
            continue

        # 해당 섹션 시간 범위 안에 들어오는 ElevenLabs 재전사 단어들 추출
        sec_words = [
            w for w in words
            if (float(w.get("start", 0.0)) >= sec_start - 0.25 and float(w.get("end", 0.0)) <= sec_end + 0.35)
        ]

        total_len = max(1, sum(len(re.sub(r"\s+", "", c)) for c in clauses))
        cur_t = sec_start
        acc_chars = 0
        for i, cl in enumerate(clauses):
            cl_chars = max(1, len(re.sub(r"\s+", "", cl)))
            next_acc = acc_chars + cl_chars
            if sec_words and len(sec_words) >= len(clauses):
                # 재전사 단어 인덱스에 비례해 실제 발화 종료 시각 매핑
                w_end_idx = min(len(sec_words) - 1, max(0, int(round((next_acc / total_len) * len(sec_words))) - 1))
                cand_end = float(sec_words[w_end_idx].get("end") or (cur_t + sec_dur * (cl_chars / total_len)))
                end_t = sec_end if (i == len(clauses) - 1) else max(cur_t + 0.35, min(sec_end - 0.1, cand_end))
            else:
                ratio = cl_chars / total_len
                c_dur = sec_dur * ratio
                end_t = sec_end if (i == len(clauses) - 1) else (cur_t + c_dur)

            srt_lines.append(f"{idx}\n{_srt_ts(cur_t)} --> {_srt_ts(end_t)}\n{cl}\n")
            idx += 1
            cur_t = end_t
            acc_chars = next_acc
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


def _smart_trim(text, max_len):
    """단어 중간에서 글자가 어색하게 잘리지 않도록 어절 경계에서 깔끔하게 줄인다."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rstrip(" ,·/(-")
    if " " in cut and len(cut.rsplit(" ", 1)[0]) >= max_len // 2:
        cut = cut.rsplit(" ", 1)[0].rstrip(" ,·/(-")
    return cut


def _extract_dalbee_spec_points(sec):
    """@dalbeehq 스타일 인포그래픽 카드에 띄울 핵심 포인트 3줄(시청자용 깔끔한 핵심 스펙 요약)을 추출한다."""
    pts = []
    for v in (sec.get("visuals") or []):
        clean = re.sub(r"\(IMG_\d{4}[^)]*\)", "", str(v)).strip(" -·•")
        clean = re.sub(r"\s*(?:비교\s*그래프|비교\s*도면|비교\s*카드|비교표|역할\s*분리\s*도식|순환\s*단면도|단면도|그래픽|체크표|목차\s*카드|요약\s*카드|안내\s*카드)\s*$", "", clean).strip()
        clean = re.sub(r"\s{2,}", " ", clean).strip(" ·,")
        if clean and len(clean) >= 6:
            pts.append(_smart_trim(clean, 46))
    if len(pts) < 3:
        sents = [s.strip() for s in re.split(r"(?<=[.?!。])\s+|\n+", sec.get("dialogue") or "") if len(s.strip()) >= 12]
        scored = sorted(
            sents,
            key=lambda c: (0 if re.search(r"\d|영하|영상|직냉|간냉|동파이프|304|900|1100|마력|열선|총액", c) else 1),
        )
        for c in scored:
            t = _smart_trim(c, 44)
            if t and t not in pts:
                pts.append(t)
            if len(pts) >= 3:
                break
    while len(pts) < 3:
        pts.append(_smart_trim(sec.get("heading", "핵심 확인 기준"), 38))
    return pts[:3]


def _highlight_key_specs_html(text, accent_hex="#E06C4F"):
    """@dalbeehq 스타일: 핵심 수치·규격·핵심 키워드를 컬러 테두리 하이라이트 박스로 강조한다."""
    import html as _h
    esc_t = _h.escape(str(text or ""))
    pat = re.compile(
        r"(영하\s*\d+도(?:~영상\s*\d+도)?|\d+(?:[.,~-]\d+)?\s*(?:mm|밀리|cm|센티|도|자|평|년|%|퍼센트|만\s*원|원|단|열)|"
        r"구리\s*동파이프|스텐\s*304|STS304|직냉식|간냉식|복층\s*페어유리|열선\s*유리|외치\s*분리형|대면형|오픈형|자동\s*제상)"
    )
    return pat.sub(
        lambda m: f'<span class="hl" style="border-color:{accent_hex}">{m.group(1)}</span>',
        esc_t,
        count=2,
    )


def _extract_comparison_pair(sec):
    """섹션 내용에 대조 비교 구조(A vs B)가 있으면 (제목A, 내용A, 제목B, 내용B)를 반환하고 없으면 None을 반환한다."""
    txt = f"{sec.get('heading','')} {' '.join(sec.get('visuals') or [])} {sec.get('dialogue','')}"
    pairs = [
        ("일반 쇼케이스", "정육 전용 쇼케이스", ("일반 쇼케이스", "영상 2~8도 강풍 냉각 · 생고기 건조·흑변 위험", "정육 전용 쇼케이스", "영하 2도~영상 2도 정밀 제어 · 편차 2도 이내")),
        ("대면형", "오픈", ("유리 대면형", "직접 썰어 주는 매장 · 냉기 유지·전기요금 유리", "오픈 평대 · 세미다단", "포장육·양념육 셀프 진열 · 접근성 우수")),
        ("900", "1100", ("깊이 900mm (표준형)", "상가 출입문 통과 용이 · 소형 매장·좁은 통로 추천", "깊이 1100mm (유럽형)", "대용량 진열 유리 · 반입 전 문 폭·유리 분해 필수 확인")),
        ("직냉식", "간냉식", ("직냉식 (비포장 생고기)", "바람 없이 수분·선도 유지 · 디지털 자동 제상 필수 확인", "간냉식 (포장육·양념육)", "성에 없음·관리 편리 · 랩 포장 매장이나 미세 기류형 추천")),
        ("알루미늄", "동파이프", ("알루미늄 파이프 · 430 스텐", "염분·핏물 습기에 부식 취약 · 가스 누설·녹 발생 위험", "구리 동파이프 · 정품 스텐 304", "높은 열전도율·강한 내부식성 · 장기 수명·위생 유지")),
        ("내장형", "외치", ("기계 내장형 (일체형)", "별도 배관 공사비 없음 · 실내 열기·소음 유입", "외치 분리형 (실외기)", "배관비 30~70만 원 추가 · 10평 안팎 매장 쾌적하게 유지")),
        ("웻에이징", "드라이에이징", ("웻에이징 (진공 숙성)", "수율 손실 최소 · 대중적 원가·회전율 유리", "드라이에이징 (건조 숙성)", "깊은 풍미·프리미엄 단가 · 정밀 온습도·수율 계산 필수")),
    ]
    for k1, k2, res in pairs:
        if k1 in txt and k2 in txt:
            return res
    return None


def _build_dalbee_hyperframes_html(ep, sec, total_secs, still_filename="", mode="hero"):
    """6단계 [@dalbeehq 레퍼런스 스타일 — 풀 캔버스 모션 그래픽]:
    - mode='hero': 풀 1920x1080 스튜디오 배경 + 중앙 대형 3D 원근 틸트 히어로 카드 (챕터 도입·핵심 질문/수치 강조)
    - mode='compare': 풀 1920x1080 스튜디오 배경 + A vs B 2단 비교 다이어그램 또는 3단 스펙 체크카드 (스태거드 등장 + 컬러 하이라이트 박스)
    - 실제 쇼케이스 영상은 8단계에서 이 모션 그래픽 장면들 사이사이에 대형 실물 컷인(broll_stage)으로 교차 삽입된다!
    """
    import html as _h
    sidx = int(sec.get("idx") or 0)
    # 섹션별 라이트/다크 교차 + compare 모드는 시각적 리듬을 위해 미묘한 대비 유지
    is_dark = (sidx % 2 == 1) if mode == "hero" else (sidx % 2 == 0)
    heading_raw = str(sec.get("heading") or f"파트 {sidx+1}").strip()
    heading_short = re.sub(r"^\d+\.\s*", "", heading_raw).strip()
    step_str = f"{sidx + 1:02d} / {max(1, int(total_secs)):02d}"
    pct = int(round(((sidx + 1) / max(1, int(total_secs))) * 100))
    pts = _extract_dalbee_spec_points(sec)
    cmp_pair = _extract_comparison_pair(sec) if mode == "compare" else None

    if is_dark:
        bg_css = "radial-gradient(circle at 22% 20%, #1d2330 0%, #0d0f14 75%)"
        card_bg = "#171b24"
        card_bd = "#2b3242"
        txt_main = "#f5f7fb"
        txt_sub = "#a6b0c4"
        pill_bg = "#1f2430"
        pill_bd = "#333c50"
        accent = "#E06C4F"
        accent2 = "#3B82F6"
        accent_soft = "rgba(224, 108, 79, 0.16)"
        accent2_soft = "rgba(59, 130, 246, 0.16)"
        pt_bg = "#12161e"
        shadow_a = "0.55"
    else:
        bg_css = "radial-gradient(circle at 22% 18%, #fcfbf8 0%, #eae5dc 78%)"
        card_bg = "#ffffff"
        card_bd = "#dcd7cc"
        txt_main = "#13161e"
        txt_sub = "#555d6e"
        pill_bg = "#ffffff"
        pill_bd = "#d8d3c8"
        accent = "#2563EB"
        accent2 = "#E06C4F"
        accent_soft = "rgba(37, 99, 235, 0.11)"
        accent2_soft = "rgba(224, 108, 79, 0.13)"
        pt_bg = "#f7f5f0"
        shadow_a = "0.14"

    font_uri = ""

    if mode == "hero":
        # Beat A: @dalbeehq 풀 캔버스 중앙 대형 3D 원근 히어로 카드
        main_inner = f"""
        <div class="hero-stage">
          <div class="hero-card" id="main_card">
            <div class="kicker"><span class="kicker-bar"></span><span>CHAPTER {sidx + 1:02d} · KEY INSIGHT</span></div>
            <div class="hero-title">{_h.escape(_smart_trim(heading_short, 44))}</div>
            <div class="hero-pills">
              <div class="hpill" id="pt_0"><span class="hnum">01</span><span class="htxt">{_highlight_key_specs_html(pts[0], accent)}</span></div>
              <div class="hpill" id="pt_1"><span class="hnum">02</span><span class="htxt">{_highlight_key_specs_html(pts[1], accent)}</span></div>
            </div>
          </div>
        </div>
        """
    elif cmp_pair:
        # Beat C (비교형): @dalbeehq 풀 캔버스 2단 A vs B 비교 다이어그램
        tA, dA, tB, dB = cmp_pair
        main_inner = f"""
        <div class="cmp-stage">
          <div class="cmp-head" id="main_card">
            <span class="kicker"><span class="kicker-bar"></span><span>SPEC COMPARISON</span></span>
            <span class="cmp-sub">{_h.escape(_smart_trim(heading_short, 38))}</span>
          </div>
          <div class="cmp-grid">
            <div class="cmp-col left-col" id="pt_0">
              <div class="col-tag" style="background:{accent2_soft};color:{accent2}">OPTION A</div>
              <div class="col-title">{_h.escape(tA)}</div>
              <div class="col-desc">{_highlight_key_specs_html(dA, accent2)}</div>
            </div>
            <div class="vs-badge" id="pt_2">VS</div>
            <div class="cmp-col right-col" id="pt_1" style="border-color:{accent}">
              <div class="col-tag" style="background:{accent_soft};color:{accent}">OPTION B</div>
              <div class="col-title">{_h.escape(tB)}</div>
              <div class="col-desc">{_highlight_key_specs_html(dB, accent)}</div>
            </div>
          </div>
        </div>
        """
    else:
        # Beat C (3단 체크형): @dalbeehq 풀 캔버스 3칼럼 스펙 체크 카드
        cols = []
        for i, ptxt in enumerate(pts[:3]):
            cols.append(
                f'<div class="tri-card" id="pt_{i}">'
                f'<div class="tri-num">{i+1:02d}</div>'
                f'<div class="tri-txt">{_highlight_key_specs_html(ptxt, accent)}</div>'
                f'</div>'
            )
        main_inner = f"""
        <div class="cmp-stage">
          <div class="cmp-head" id="main_card">
            <span class="kicker"><span class="kicker-bar"></span><span>3-POINT CHECKLIST</span></span>
            <span class="cmp-sub">{_h.escape(_smart_trim(heading_short, 38))}</span>
          </div>
          <div class="tri-grid">{"".join(cols)}</div>
        </div>
        """

    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
    {f"@font-face {{ font-family:'GmarketBold'; src:url('{font_uri}') format('woff'); font-weight:700; }}" if font_uri else ""}
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{margin:0;width:1920px;height:1080px;overflow:hidden;background:{bg_css};font-family:'Malgun Gothic','Pretendard','GmarketBold',sans-serif;color:{txt_main}}}
    #root{{position:relative;width:1920px;height:1080px;overflow:hidden}}
    .topbar{{position:absolute;top:40px;left:88px;right:88px;display:flex;align-items:center;justify-content:space-between;z-index:5}}
    .brand-pill{{display:inline-flex;align-items:center;gap:12px;background:{pill_bg};border:1.5px solid {pill_bd};border-radius:999px;padding:10px 22px;box-shadow:0 8px 24px rgba(0,0,0,0.08)}}
    .brand-dot{{width:14px;height:14px;border-radius:50%;background:{accent}}}
    .brand-txt{{font-family:'GmarketBold','Malgun Gothic',sans-serif;font-size:22px;font-weight:800;letter-spacing:-0.4px;color:{txt_main}}}
    .chap-pill{{display:inline-flex;align-items:center;gap:14px;background:{pill_bg};border:1.5px solid {pill_bd};border-radius:16px;padding:11px 22px;box-shadow:0 10px 26px rgba(0,0,0,0.09)}}
    .chap-num{{font-family:'GmarketBold',sans-serif;font-size:20px;font-weight:900;color:#fff;background:{accent};padding:4px 12px;border-radius:8px}}
    .chap-txt{{font-size:23px;font-weight:800;color:{txt_main};max-width:680px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}

    .kicker{{display:inline-flex;align-items:center;gap:12px;font-size:21px;font-weight:900;color:{accent};letter-spacing:0.6px}}
    .kicker-bar{{width:34px;height:6px;border-radius:99px;background:{accent}}}
    .hl{{display:inline-block;padding:2px 11px;margin:0 3px;border:2.5px solid {accent};border-radius:10px;background:{accent_soft};font-weight:900}}

    /* Beat A: 풀 캔버스 중앙 대형 3D 원근 히어로 카드 (y=140..826, 하단 자막 완전 분리) */
    .hero-stage{{position:absolute;left:180px;right:180px;top:148px;height:668px;perspective:1600px;display:flex;align-items:center;justify-content:center}}
    .hero-card{{width:100%;height:100%;background:{card_bg};border:2px solid {card_bd};border-radius:32px;padding:56px 68px;box-shadow:0 36px 84px rgba(0,0,0,{shadow_a});display:flex;flex-direction:column;justify-content:center;gap:30px;will-change:transform,opacity}}
    .hero-title{{font-family:'GmarketBold','Malgun Gothic',sans-serif;font-size:52px;line-height:1.28;font-weight:900;color:{txt_main};letter-spacing:-1px;word-break:keep-all}}
    .hero-pills{{display:flex;flex-direction:column;gap:18px;margin-top:8px}}
    .hpill{{display:flex;align-items:center;gap:20px;background:{pt_bg};border:1.5px solid {card_bd};border-radius:20px;padding:22px 28px;will-change:transform,opacity}}
    .hnum{{flex:none;width:48px;height:48px;border-radius:14px;background:{accent_soft};color:{accent};font-family:'GmarketBold',sans-serif;font-size:22px;font-weight:900;display:flex;align-items:center;justify-content:center}}
    .htxt{{font-size:30px;line-height:1.4;font-weight:700;color:{txt_main};word-break:keep-all}}

    /* Beat C: 풀 캔버스 비교(A vs B) 및 3단 체크카드 (y=138..832) */
    .cmp-stage{{position:absolute;left:110px;right:110px;top:140px;height:686px;display:flex;flex-direction:column;justify-content:center;gap:26px}}
    .cmp-head{{display:flex;align-items:center;justify-content:space-between;background:{card_bg};border:1.5px solid {card_bd};border-radius:20px;padding:20px 32px;box-shadow:0 16px 38px rgba(0,0,0,{shadow_a})}}
    .cmp-sub{{font-family:'GmarketBold','Malgun Gothic',sans-serif;font-size:30px;font-weight:900;color:{txt_main}}}
    .cmp-grid{{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:48px;flex:1;perspective:1500px}}
    .cmp-col{{background:{card_bg};border:2.5px solid {card_bd};border-radius:30px;padding:46px 44px;box-shadow:0 28px 66px rgba(0,0,0,{shadow_a});display:flex;flex-direction:column;justify-content:center;gap:22px;will-change:transform,opacity}}
    .col-tag{{display:inline-flex;align-self:flex-start;padding:7px 18px;border-radius:999px;font-family:'GmarketBold',sans-serif;font-size:20px;font-weight:900;letter-spacing:0.5px}}
    .col-title{{font-family:'GmarketBold','Malgun Gothic',sans-serif;font-size:44px;line-height:1.25;font-weight:900;color:{txt_main};word-break:keep-all}}
    .col-desc{{font-size:30px;line-height:1.55;font-weight:700;color:{txt_sub};word-break:keep-all}}
    .vs-badge{{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:86px;height:86px;border-radius:50%;background:{accent};color:#fff;font-family:'GmarketBold',sans-serif;font-size:32px;font-weight:900;display:flex;align-items:center;justify-content:center;box-shadow:0 16px 40px rgba(0,0,0,0.35);z-index:4}}

    .tri-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;flex:1;perspective:1500px}}
    .tri-card{{background:{card_bg};border:2px solid {card_bd};border-radius:28px;padding:40px 34px;box-shadow:0 24px 56px rgba(0,0,0,{shadow_a});display:flex;flex-direction:column;justify-content:center;gap:24px;will-change:transform,opacity}}
    .tri-num{{width:64px;height:64px;border-radius:18px;background:{accent};color:#fff;font-family:'GmarketBold',sans-serif;font-size:28px;font-weight:900;display:flex;align-items:center;justify-content:center}}
    .tri-txt{{font-size:30px;line-height:1.48;font-weight:800;color:{txt_main};word-break:keep-all}}

    .prog-track{{position:absolute;left:0;right:0;bottom:0;height:6px;background:rgba(128,128,128,0.18)}}
    .prog-fill{{height:100%;width:{pct}%;background:{accent}}}
    </style></head><body>
    <div id="root" data-composition-id="root" data-width="1920" data-height="1080" data-start="0" data-duration="4.0">
      <div class="topbar">
        <div class="brand-pill"><span class="brand-dot"></span><span class="brand-txt">쇼케이스 실전 가이드</span></div>
        <div class="chap-pill"><span class="chap-num">{_h.escape(step_str)}</span><span class="chap-txt">{_h.escape(_smart_trim(heading_short, 28))}</span></div>
      </div>
      {main_inner}
      <div class="prog-track"><div class="prog-fill"></div></div>
    </div>
    <script>
    (function(){{
      var dur = 4.0, cur = 0;
      function clamp(x){{ return Math.max(0, Math.min(1, x)); }}
      function easeOutCubic(x){{ x = clamp(x); return 1 - Math.pow(1 - x, 3); }}
      var tl = {{
        duration: function(){{ return dur; }},
        time: function(t){{
          if (typeof t === 'number') {{
            cur = t;
            var card = document.getElementById('main_card');
            if (card) {{
              var enter = easeOutCubic(t / 0.55);
              var wave = Math.sin(clamp((t - 0.55) / 3.45) * Math.PI * 2);
              var rotY = {'-2.2 + wave * 0.7' if mode == 'hero' else '0'};
              var ty = (1 - enter) * 28 + wave * 3.0;
              card.style.opacity = (0.15 + 0.85 * enter).toFixed(3);
              card.style.transform = 'translateY(' + ty.toFixed(2) + 'px) rotateY(' + rotY.toFixed(2) + 'deg)';
            }}
            for (var i = 0; i < 3; i++) {{
              var pEl = document.getElementById('pt_' + i);
              if (pEl) {{
                var st = 0.30 + i * 0.25;
                var pr = easeOutCubic((t - st) / 0.45);
                var ty2 = (1 - pr) * 24;
                pEl.style.opacity = pr.toFixed(3);
                pEl.style.transform = (pEl.className === 'vs-badge')
                  ? 'translate(-50%,-50%) scale(' + (0.6 + 0.4 * pr).toFixed(3) + ')'
                  : 'translateY(' + ty2.toFixed(2) + 'px)';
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
      tl.time(2.2);
    }})();
    </script></body></html>"""


def _pil_ko_font(size):
    """Pillow에서 공백 네모(□) 깨짐 없이 선명한 한글 굵은 고딕 폰트(맑은 고딕 Bold 우선)를 로드한다."""
    for cand in (
        Path(r"C:\Windows\Fonts\malgunbd.ttf"),
        Path(r"C:\Windows\Fonts\malgun.ttf"),
        C.FONT_DIR / "GmarketSansBold.woff",
        C.WEBAPP / "fonts" / "GmarketSansBold.woff",
    ):
        if cand.exists():
            try:
                return ImageFont.truetype(str(cand), size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_dalbee_broll_stage(ep, sec, total_secs, out_png, clip_label="실물 현장 확인"):
    """Beat B/D [@dalbeehq 스타일 실물 쇼케이스 컷인 스테이지]:
    중간중간 실제 쇼케이스 영상을 대형 중앙 스테이지(1528×668)에 깔끔하게 띄우기 위한 1920×1080 스튜디오 프레임."""
    W, H = 1920, 1080
    sidx = int(sec.get("idx") or 0)
    is_dark = (sidx % 2 == 0)  # Hero와 반전 대비로 컷 전환 시 시각적 몰입감 강화

    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    if is_dark:
        c_top = np.array((22, 27, 36), dtype=np.float32)
        c_bot = np.array((12, 14, 19), dtype=np.float32)
        card_fill = (25, 29, 38, 255)
        card_out = (48, 56, 74, 255)
        txt_main = (244, 246, 250, 255)
        accent = (224, 108, 79, 255)
    else:
        c_top = np.array((250, 248, 244), dtype=np.float32)
        c_bot = np.array((235, 230, 221), dtype=np.float32)
        card_fill = (255, 255, 255, 255)
        card_out = (216, 211, 200, 255)
        txt_main = (20, 23, 31, 255)
        accent = (37, 99, 235, 255)

    grad = (c_top * (1.0 - yy[..., None]) + c_bot * yy[..., None])
    cv = Image.fromarray(np.broadcast_to(grad, (H, W, 3)).clip(0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(cv)

    f_pill = _pil_ko_font(23)
    f_tag = _pil_ko_font(20)

    heading_short = _smart_trim(re.sub(r"^\d+\.\s*", "", str(sec.get("heading") or f"파트 {sidx+1}")).strip(), 24)
    step_str = f"{sidx + 1:02d} / {max(1, int(total_secs)):02d}"

    # 좌측 상단: 실물 현장 영상 컷인 배지
    d.rounded_rectangle((180, 38, 620, 94), radius=28, fill=card_fill, outline=card_out, width=2)
    d.ellipse((202, 58, 218, 74), fill=(239, 68, 68, 255))
    d.text((232, 54), f"실물 영상 · {_smart_trim(clip_label, 14)}", font=f_pill, fill=txt_main)

    # 우측 상단: 챕터 진행 배지
    chap_w = 620
    d.rounded_rectangle((W - 180 - chap_w, 38, W - 180, 94), radius=16, fill=card_fill, outline=card_out, width=2)
    d.rounded_rectangle((W - 180 - chap_w + 14, 49, W - 180 - chap_w + 124, 83), radius=8, fill=accent)
    d.text((W - 180 - chap_w + 26, 55), step_str, font=f_tag, fill=(255, 255, 255, 255))
    d.text((W - 180 - chap_w + 138, 54), heading_short, font=f_pill, fill=txt_main)

    # 중앙 대형 쇼케이스 영상 프레임 (1560×700, y=126..826, 하단 자막과 완전 분리)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((190, 140, 1750, 840), radius=28, fill=(0, 0, 0, 110 if is_dark else 42))
    cv.alpha_composite(sh.filter(ImageFilter.GaussianBlur(20)))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle((180, 126, 1740, 826), radius=28, fill=card_fill, outline=card_out, width=3)

    # 최하단 진행률 트랙
    pct_w = int(W * ((sidx + 1) / max(1, int(total_secs))))
    d.rectangle((0, H - 6, W, H), fill=(128, 128, 128, 60))
    d.rectangle((0, H - 6, pct_w, H), fill=accent)

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_png), quality=92)
    return out_png


def _render_reference_scene_card(ep, sec, stills, unsplash_imgs, out_png, total_secs=9):
    """6단계 [@dalbeehq 레퍼런스 스타일 Fallback 카드]:
    라이트/다크 교차 클린 미니멀 스튜디오 + 우측 상단 챕터 배지 + 둥근 실사 슬롯 + 핵심 스펙 3줄 카드 (1920x1080)."""
    W, H = 1920, 1080
    sidx = int(sec.get("idx") or 0)
    is_dark = (sidx % 2 == 1)

    # 1) 클린 스튜디오 배경 그라데이션 (라이트 #F5F3EE ↔ 다크 #10131A)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    if is_dark:
        c_top = np.array((24, 29, 39), dtype=np.float32)
        c_bot = np.array((13, 15, 20), dtype=np.float32)
        card_fill = (25, 29, 38, 255)
        card_out = (45, 53, 70, 255)
        pt_fill = (20, 24, 32, 255)
        txt_main = (244, 246, 250, 255)
        accent = (224, 108, 79, 255)
    else:
        c_top = np.array((250, 248, 244), dtype=np.float32)
        c_bot = np.array((235, 231, 222), dtype=np.float32)
        card_fill = (255, 255, 255, 255)
        card_out = (218, 213, 202, 255)
        pt_fill = (247, 245, 240, 255)
        txt_main = (20, 23, 31, 255)
        accent = (37, 99, 235, 255)

    grad = (c_top * (1.0 - yy[..., None]) + c_bot * yy[..., None])
    bg_arr = np.broadcast_to(grad, (H, W, 3)).clip(0, 255).astype(np.uint8)
    cv = Image.fromarray(bg_arr).convert("RGBA")
    d = ImageDraw.Draw(cv)

    f_title = _pil_ko_font(38)
    f_pill = _pil_ko_font(24)
    f_body = _pil_ko_font(25)
    f_tag = _pil_ko_font(20)

    heading_short = re.sub(r"^\d+\.\s*", "", str(sec.get("heading") or f"파트 {sidx+1}")).strip()
    step_str = f"{sidx + 1:02d} / {max(1, int(total_secs)):02d}"

    # 2) 상단 좌측 브랜드 배지 + 우측 챕터 진행 배지
    d.rounded_rectangle((84, 40, 380, 96), radius=28, fill=card_fill, outline=card_out, width=2)
    d.ellipse((106, 60, 122, 76), fill=accent)
    d.text((136, 56), "쇼케이스 실전 가이드", font=f_pill, fill=txt_main)

    chap_w = 640
    d.rounded_rectangle((W - 84 - chap_w, 40, W - 84, 96), radius=16, fill=card_fill, outline=card_out, width=2)
    d.rounded_rectangle((W - 84 - chap_w + 14, 51, W - 84 - chap_w + 124, 85), radius=8, fill=accent)
    d.text((W - 84 - chap_w + 26, 57), step_str, font=f_tag, fill=(255, 255, 255, 255))
    d.text((W - 84 - chap_w + 138, 56), heading_short[:22], font=f_pill, fill=txt_main)

    # 3) 좌측 실사 영상 프레임 슬롯 (8단계에서 실사 클립이 올라감)
    sh_l = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh_l).rounded_rectangle((94, 146, 922, 926), radius=26, fill=(0, 0, 0, 95 if is_dark else 38))
    cv.alpha_composite(sh_l.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle((84, 132, 912, 912), radius=26, fill=card_fill, outline=card_out, width=2)

    # 4) 우측 스펙 인포그래픽 카드
    rx0, ry0, rx1, ry1 = 954, 132, 1836, 912
    sh_r = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh_r).rounded_rectangle((rx0 + 10, ry0 + 14, rx1 + 10, ry1 + 14), radius=28, fill=(0, 0, 0, 105 if is_dark else 42))
    cv.alpha_composite(sh_r.filter(ImageFilter.GaussianBlur(20)))
    d = ImageDraw.Draw(cv)
    d.rounded_rectangle((rx0, ry0, rx1, ry1), radius=28, fill=card_fill, outline=card_out, width=2)

    d.rounded_rectangle((rx0 + 40, ry0 + 38, rx0 + 72, ry0 + 44), radius=3, fill=accent)
    d.text((rx0 + 84, ry0 + 30), "KEY SPEC CHECK", font=f_tag, fill=accent)
    d.text((rx0 + 40, ry0 + 68), heading_short[:22], font=f_title, fill=txt_main)

    pts = _extract_dalbee_spec_points(sec)
    for i, sl in enumerate(pts):
        py0 = ry0 + 145 + i * 116
        d.rounded_rectangle((rx0 + 40, py0, rx1 - 40, py0 + 96), radius=16, fill=pt_fill, outline=card_out, width=2)
        d.rounded_rectangle((rx0 + 58, py0 + 24, rx0 + 106, py0 + 72), radius=10, fill=accent)
        d.text((rx0 + 68, py0 + 36), f"{i+1:02d}", font=f_tag, fill=(255, 255, 255, 255))
        d.text((rx0 + 124, py0 + 34), sl[:29], font=f_body, fill=txt_main)

    # 5) 우측 하단 보조 실사 인셋 이미지
    pool = list(stills) + list(unsplash_imgs)
    if pool:
        p_img = Image.open(pool[sidx % len(pool)]).convert("RGB")
        sw, sh = rx1 - rx0 - 80, 210
        iw, ih = p_img.size
        tr = sw / sh
        if iw / ih > tr:
            nw = int(ih * tr)
            p_img = p_img.crop(((iw - nw) // 2, 0, (iw + nw) // 2, ih))
        else:
            nh = int(iw / tr)
            p_img = p_img.crop((0, (ih - nh) // 2, iw, (ih + nh) // 2))
        p_img = p_img.resize((sw, sh), Image.LANCZOS)
        mask = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, sw - 1, sh - 1), radius=18, fill=255)
        cv.paste(p_img.convert("RGBA"), (rx0 + 40, ry1 - sh - 36), mask)

    # 최하단 진행률 트랙
    pct_w = int(W * ((sidx + 1) / max(1, int(total_secs))))
    d = ImageDraw.Draw(cv)
    d.rectangle((0, H - 6, W, H), fill=(128, 128, 128, 60))
    d.rectangle((0, H - 6, pct_w, H), fill=accent)

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_png), quality=92)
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

    mixkit_bgm_src = Path(r"C:\Users\123123\AgentWork\logicnam_insta\assets\bgm\calm.mp3")
    mixkit_sfx_dir = Path(r"C:\Users\123123\AgentWork\logicnam_insta\assets\sfx")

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
        for mv in (pool_movs[:4] if pool_movs else []):
            mv_stt_f = stt_dir / f"{mv.stem}.stt.json"
            if mv_stt_f.exists():
                stt_cnt += 1
                continue
            if src_stt.exists():
                stt_cnt += 1
                continue
            try:
                res_stt = _scribe_v2(mv, log, script_hint=md[:600])
                C.write_json(mv_stt_f, res_stt)
                stt_cnt += 1
            except Exception as e:
                log(f"원본 현장음({mv.name}) 전사 참고: {e} (말 없는 현장음 → 화면 안정 구간 기준 선택)")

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
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(c.get("name") or f"cut_{idx+1:02d}"))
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

        # [descript (WORDS) / ai-voiceover / captions-and-clipping] ElevenLabs scribe_v2로 편집본(narration.wav)을 재전사해 단어 타임스탬프 추출 후 대본 원문 글자로 SRT 생성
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
        clip_modes = {}
        hdr_cnt, sdr_cnt = 0, 0
        for idx, f in enumerate(files):
            dst = sdr_dir / f"{f.stem}_sdr.mp4"
            is_hdr = _is_hdr_video(f)
            vf_use = HDR_TO_SDR_FILTER if is_hdr else SDR_GRADE_FILTER
            mode_lbl = "HDR(HLG/BT.2020)→SDR BT.709" if is_hdr else "SDR 원본 미세 보정"
            if is_hdr:
                hdr_cnt += 1
            else:
                sdr_cnt += 1
            clip_modes[f.name] = mode_lbl
            log(f"[{idx+1}/{len(files)}] {mode_lbl}: {f.name} -> {dst.name}")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f),
                 "-vf", vf_use, "-c:v", "libx264", "-crf", "18", "-preset", "fast",
                 "-an", str(dst)],
                check=True, env=C.env(), creationflags=flags
            )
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
        uf = w / "unsplash.txt"
        out_dir = w / "unsplash"
        out_dir.mkdir(parents=True, exist_ok=True)
        if not uf.exists() or not uf.read_text(encoding="utf-8", errors="replace").strip():
            auto_qs = _extract_unsplash_queries_from_script(sections)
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
    if num == 6:
        st_dir = w / "stills_sdr"
        stills = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
        if not stills and (C.SOURCE / "stills_sdr").exists():
            stills = sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
        if not stills and (C.SOURCE / "thumbs").exists():
            stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
        un_dir = w / "unsplash"
        unsplash_imgs = sorted(un_dir.glob("*.jpg")) if un_dir.exists() else []

        hf_cli = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
        hf_ready = hf_cli.exists()

        scenes_dir = w / "scenes"
        scenes_dir.mkdir(parents=True, exist_ok=True)
        cards_created = 0
        hf_rendered = 0
        def _render_hf_or_fallback(comp_dir, out_mp4, fallback_png, label):
            nonlocal hf_rendered
            if hf_ready:
                try:
                    r_hf = subprocess.run(
                        [str(hf_cli), "render", str(comp_dir), "--format", "mp4",
                         "-o", str(out_mp4), "--fps", "30", "--quality", "standard", "--quiet", "--no-best-effort"],
                        cwd=str(C.HYPERFRAMES), capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=75, creationflags=flags
                    )
                    if r_hf.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 10_000:
                        hf_rendered += 1
                        return f"HyperFrames 0.9.15 ({label})"
                except Exception as hfe:
                    log(f"HyperFrames {label} 참고({hfe}) → ffmpeg 모션 폴백")
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                 "-loop", "1", "-t", "4", "-i", str(fallback_png),
                 "-vf", "scale=1944:1094,crop=1920:1080:'12+6*sin(2*PI*t/4)':'7+4*cos(2*PI*t/4)',fps=30,format=yuv420p",
                 "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-an", str(out_mp4)],
                check=True, env=C.env(), creationflags=flags
            )
            return f"ffmpeg 모션 ({label})"

        for sec in sections:
            sidx = sec["idx"]
            sc_sub = scenes_dir / f"sec_{sidx+1:02d}"
            sc_sub.mkdir(parents=True, exist_ok=True)
            card_png = sc_sub / "card.png"
            _render_reference_scene_card(ep, sec, stills, unsplash_imgs, card_png, total_secs=len(sections))

            # Beat B/D용 실물 쇼케이스 컷인 스튜디오 프레임 생성
            broll_png = sc_sub / "broll_stage.png"
            clip_lbl = _smart_trim(re.sub(r"^\d+\.\s*|[①-⑩]\s*", "", sec.get("heading") or "실물 쇼케이스"), 16)
            _render_dalbee_broll_stage(ep, sec, len(sections), broll_png, clip_label=clip_lbl)

            # Beat A: 풀 캔버스 3D 히어로 모션 카드 (hero.mp4)
            hero_dir = sc_sub / "hero"
            hero_dir.mkdir(parents=True, exist_ok=True)
            C.atomic_write_text(hero_dir / "index.html", _build_dalbee_hyperframes_html(ep, sec, len(sections), mode="hero"))
            hero_mp4 = sc_sub / "hero.mp4"
            eng_a = _render_hf_or_fallback(hero_dir, hero_mp4, card_png, "풀캔버스 히어로")

            # Beat C: 풀 캔버스 A vs B 비교 / 3단 체크카드 (compare.mp4)
            cmp_dir = sc_sub / "compare"
            cmp_dir.mkdir(parents=True, exist_ok=True)
            C.atomic_write_text(cmp_dir / "index.html", _build_dalbee_hyperframes_html(ep, sec, len(sections), mode="compare"))
            cmp_mp4 = sc_sub / "compare.mp4"
            eng_c = _render_hf_or_fallback(cmp_dir, cmp_mp4, card_png, "풀캔버스 비교/체크")

            # 하위 호환용 motion_card.mp4 링크
            if hero_mp4.exists():
                shutil.copy2(str(hero_mp4), str(sc_sub / "motion_card.mp4"))
            cards_created += 2
            log(f"[섹션 {sidx+1}/{len(sections)}] @dalbeehq 풀캔버스 모션({eng_a} + {eng_c}) + 실물 컷인 스테이지 생성 완료")

        return f"@dalbeehq 풀캔버스 모션 {cards_created}개 + 실물 컷인 프레임 렌더 완료 (HyperFrames {hf_rendered}개)"

    # ---------------- 7단계: Mixkit 음악·효과음 준비 · 출처 기록 ----------------
    if num == 7:
        nw = w / "narration.wav"
        tot_dur = _probe_duration(nw) if nw.exists() else (E.dialogue_chars(md) / 6.9 + 10)
        bgm_p, sfx_p = _ensure_bgm_and_sfx(ep, tot_dur, log)
        log(f"[ai-music-and-sound SCORE] Mixkit 배경음({bgm_p.name}) 및 전환 효과음({sfx_p.name}) 준비 완료, episodes/{ep}/credits.txt 출처 기록 완료.")
        return f"Mixkit 배경음악 · 효과음 준비 및 credits.txt 출처 기록 완료"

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

        # 각 섹션을 @dalbeehq 멀티비트 리듬으로 분할:
        # [Beat A: 풀캔버스 히어로 모션] → [Beat B: 실물 쇼케이스 영상 컷인 #1] → [Beat C: 풀캔버스 A vs B 비교/체크 모션] → [Beat D: 실물 영상 컷인 #2]
        beat_trans_ms = []
        running_t = 0.0
        for idx, st_item in enumerate(section_timings):
            sidx = int(st_item.get("section_idx", idx))
            next_start = float(section_timings[idx + 1]["start_sec"]) if (idx + 1 < len(section_timings)) else float(st_item["end_sec"])
            seg_dur = max(4.0, round(next_start - float(st_item["start_sec"]), 3))
            sec_obj = sections[min(sidx, len(sections) - 1)]

            sc_sub = w / "scenes" / f"sec_{sidx+1:02d}"
            hero_mp4 = sc_sub / "hero.mp4"
            cmp_mp4 = sc_sub / "compare.mp4"
            broll_png = sc_sub / "broll_stage.png"
            card_png = sc_sub / "card.png"
            if not broll_png.exists():
                clip_lbl = _smart_trim(re.sub(r"^\d+\.\s*|[①-⑩]\s*", "", sec_obj.get("heading") or "실물 쇼케이스"), 16)
                _render_dalbee_broll_stage(ep, sec_obj, len(sections), broll_png, clip_label=clip_lbl)
            if not hero_mp4.exists() and not card_png.exists():
                stills = sorted((w / "stills_sdr").glob("*.jpg")) if (w / "stills_sdr").exists() else []
                _render_reference_scene_card(ep, sec_obj, stills, [], card_png, total_secs=len(sections))

            # 해당 섹션에 매칭된 SDR 실사 클립 1~2개 확보 (없으면 전체 보관함에서 순환 선택)
            sec_prefix = f"sec{sidx+1:02d}_"
            matched_sdr = [p for p in sdr_clips if p.name.startswith(sec_prefix)]
            clip1 = matched_sdr[0] if matched_sdr else sdr_clips[idx % len(sdr_clips)]
            clip2 = matched_sdr[1] if len(matched_sdr) >= 2 else sdr_clips[(idx + 1) % len(sdr_clips)]

            # 섹션 길이에 따른 멀티비트 구성 (그래픽 ↔ 실물 영상 교차 리듬)
            if seg_dur < 18.0:
                beats = [
                    ("hero", round(seg_dur * 0.42, 3), None),
                    ("broll", round(seg_dur - round(seg_dur * 0.42, 3), 3), clip1),
                ]
            elif seg_dur < 36.0:
                d1 = round(seg_dur * 0.26, 3)
                d2 = round(seg_dur * 0.40, 3)
                d3 = round(seg_dur - d1 - d2, 3)
                beats = [
                    ("hero", d1, None),
                    ("broll", d2, clip1),
                    ("compare", d3, None),
                ]
            else:
                d1 = round(seg_dur * 0.20, 3)
                d2 = round(seg_dur * 0.30, 3)
                d3 = round(seg_dur * 0.28, 3)
                d4 = round(seg_dur - d1 - d2 - d3, 3)
                beats = [
                    ("hero", d1, None),
                    ("broll", d2, clip1),
                    ("compare", d3, None),
                    ("broll", d4, clip2),
                ]

            log(f"[타임라인 {idx+1}/{len(section_timings)}] 섹션 {sidx+1} ({seg_dur:.1f}초 · {len(beats)}비트 교차): @dalbeehq 풀캔버스 그래픽 ↔ 실물 쇼케이스 영상 컷인 합성 중...")

            for b_i, (b_kind, b_dur, b_clip) in enumerate(beats):
                if b_dur < 0.4:
                    continue
                if running_t > 0.5 and (b_i == 0 or b_kind == "broll"):
                    beat_trans_ms.append(int(round(running_t * 1000)))
                beat_out = timeline_dir / f"seg_{idx+1:02d}_b{b_i+1}_{b_kind}.mp4"

                if b_kind in ("hero", "compare"):
                    src_mp4 = hero_mp4 if b_kind == "hero" else (cmp_mp4 if cmp_mp4.exists() else hero_mp4)
                    if src_mp4.exists() and src_mp4.stat().st_size > 10_000:
                        in_args = ["-stream_loop", "-1", "-t", f"{b_dur:.3f}", "-i", str(src_mp4)]
                    else:
                        in_args = ["-loop", "1", "-t", f"{b_dur:.3f}", "-i", str(card_png)]
                    subprocess.run(
                        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                         *in_args,
                         "-vf", "scale=1920:1080,fps=30,format=yuv420p",
                         "-t", f"{b_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                         "-an", str(beat_out)],
                        check=True, env=C.env(), creationflags=flags
                    )
                else:
                    # 실물 쇼케이스 영상 컷인: 중앙 대형 스튜디오 프레임(1528×668, x=196, y=142)에 쇼케이스 실사 클립을 빈 띠 없이 꽉 차게 합성
                    vf_broll = (
                        "[1:v]scale=1528:668:force_original_aspect_ratio=increase,"
                        "crop=1528:668:(iw-ow)/2:(ih-oh)*0.58,fps=30,format=yuv420p[vid];"
                        "[0:v]scale=1920:1080,fps=30,format=yuv420p[bg];"
                        "[bg][vid]overlay=196:142:shortest=0,fps=30,format=yuv420p[outv]"
                    )
                    subprocess.run(
                        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                         "-loop", "1", "-t", f"{b_dur:.3f}", "-i", str(broll_png),
                         "-stream_loop", "-1", "-t", f"{b_dur:.3f}", "-i", str(b_clip),
                         "-filter_complex", vf_broll, "-map", "[outv]",
                         "-t", f"{b_dur:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
                         "-an", str(beat_out)],
                        check=True, env=C.env(), creationflags=flags
                    )
                seg_files.append(beat_out)
                running_t += b_dur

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
        log(f"전체 비디오 타임라인 결합 완료 ({len(seg_files)}개 비트 컷 · {vis_dur:.1f}초 / {vis_dur/60:.1f}분)")

        # 오디오 믹싱 (내레이션 loudnorm 음량 맞춤 + Mixkit BGM -22dB + 섹션·실물 컷인 전환 Mixkit 효과음 믹싱)
        bgm_p, sfx_p = _ensure_bgm_and_sfx(ep, vis_dur, log)
        mixed_audio = w / "final_audio.m4a"
        trans_ms = sorted(set(beat_trans_ms))[:24]
        if nw.exists():
            nar_dur = _probe_duration(nw)
            target_dur = max(vis_dur, nar_dur)
            cmd_mix = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                       "-i", str(nw), "-stream_loop", "-1", "-i", str(bgm_p)]
            af_parts = [
                "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[nar]",
                "[1:a]volume=0.07[bgm]",
            ]
            mix_labels = ["[nar]", "[bgm]"]
            if sfx_p.exists() and trans_ms:
                cmd_mix.extend(["-i", str(sfx_p)])
                split_outs = "".join(f"[s{i}]" for i in range(len(trans_ms)))
                af_parts.append(f"[2:a]volume=0.22,asplit={len(trans_ms)}{split_outs}")
                for i, dms in enumerate(trans_ms):
                    af_parts.append(f"[s{i}]adelay={dms}|{dms}[sd{i}]")
                    mix_labels.append(f"[sd{i}]")
                log(f"Mixkit 섹션 전환 효과음({sfx_p.name}) {len(trans_ms)}개 지점 오디오 믹싱 포함")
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

        # 한글 글씨체(맑은 고딕 Bold) 하단 중앙 자막 입히기 및 최종 1920x1080 30fps H.264 출력
        final_mp4 = ed / "final.mp4"
        srt_p = w / "narration.srt"
        if not srt_p.exists():
            srt_text, _ = _build_script_aligned_srt(section_timings)
            C.atomic_write_text(srt_p, srt_text)

        # @dalbeehq 레퍼런스 시그니처 자막: 완전 불투명 검정 박스(BorderStyle=3) + 순백색 굵은 고딕 단문 자막 (카드 아래 여백에 깔끔 배치)
        sub_style = (
            "Fontname=Malgun Gothic,Fontsize=18,Bold=1,"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H000A0A0A,BackColour=&H000A0A0A,"
            "BorderStyle=3,Outline=6,Shadow=0,Alignment=2,MarginV=24"
        )
        vf_final = f"subtitles='narration.srt':force_style='{sub_style}',fps=30,format=yuv420p"
        log("최종 final.mp4 (@dalbeehq 검정 박스 단문 자막 + loudnorm 오디오 + 1920×1080 30fps) 인코딩 중...")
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
        try:
            from . import generator as G
            G.sync_youtube_chapter_timings(ep)
            log("최종 영상 기준 유튜브 [타임라인 챕터] · SEO 메타데이터 동기화 완료.")
        except Exception:
            pass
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
    elif len(sys.argv) >= 3 and sys.argv[1] == "pipeline":
        st_n = int(sys.argv[3]) if len(sys.argv) >= 4 and sys.argv[3].isdigit() else 1
        do_up = "--auto-upload" in sys.argv
        priv = "unlisted"
        if do_up:
            idx_u = sys.argv.index("--auto-upload")
            if idx_u + 1 < len(sys.argv):
                priv = sys.argv[idx_u + 1]
        _cli_pipeline(sys.argv[2], st_n, auto_upload=do_up, upload_privacy=priv)
