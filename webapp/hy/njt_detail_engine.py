# -*- coding: utf-8 -*-
"""NJT_BOOK + @thedalbee 30fps 디테일 모션 엔진 (1:1 자막 싱크 · 실사↔도해 교차).

핵심 원칙:
1. 모든 컷 경계(t0, t1)는 narration.srt 자막 큐 시각에 정확히 스냅 — 자막만 먼저 뜨거나 그래픽이 늦게 따라오는 현상 0%.
2. 14종 전용 #FAF7F0 단면·비교 일러스트에 각 주제별 30fps HyperFrames Canvas 애니메이션(흐르는 냉기/열기 화살표, 손그림 동그라미, 스포트라이트, 체크 스탬프 등) 결합.
3. 실제 촬영 SDR 영상(work/sdr/*.mp4)과 2.4~4.2초 리듬으로 교차해 지루함 0%, 어두운 블러 박스·글씨 가림 0%.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import common as C

# 17가지 디테일 모션 모드 -> (일러스트 파일명, 좌상단 깔끔한 라벨, 포인트 컬러)
DIAGRAM_SPECS = {
    "cost_trap": ("exp_cost_trap.png", "350만 원 본체값 vs 실제 누적 총액", "#DC2626"),
    "air_open": ("exp_air_open.png", "오픈형 · 에어커튼 냉기 유출", "#DC2626"),
    "rollscreen_breaker": ("exp_rollscreen_breaker.png", "오픈형 필수 · 롤스크린 & 차단기", "#D97706"),
    "air_closed": ("exp_air_closed.png", "앞문형 미닫이 · 유리문 냉기 밀폐", "#0D9488"),
    "rear_service": ("exp_rear_service.png", "앞문형 vs 뒷문형 · 매장 동선 비교", "#0D9488"),
    "size_guide": ("exp_size_guide.png", "기성 규격 · 4~8자(1200~2400mm)", "#0284C7"),
    "door_fit": ("exp_door_fit.png", "출입구 폭(850mm) vs 본체 깊이 체크", "#DC2626"),
    "light_6500": ("exp_light_compare.png", "6500K 주광색 · 밀키트·샐러드·해물", "#0284C7"),
    "light_4000": ("exp_light_compare.png", "4000K 주백색 · 종합 반찬가게 표준", "#0D9488"),
    "light_3000": ("exp_light_compare.png", "3000K 전구색 · 전·튀김·구이 윤기", "#D97706"),
    "led_shadow": ("exp_led_shadow.png", "천장 1줄 그늘 vs 선반별·세로 LED", "#0D9488"),
    "heat_in": ("exp_heat_inout.png", "내치형 · 실내 열기·소음 & 이격거리", "#DC2626"),
    "heat_out": ("exp_heat_inout.png", "외치형 · 실외기 배관 외부 배출", "#0D9488"),
    "drain_compare": ("exp_drain_compare.png", "배수 방식 · 자동증발 vs 바닥 직배수", "#0284C7"),
    "quote_check": ("exp_quote_check.png", "견적서 필수 5항목 · 최종 총액 비교", "#0D9488"),
    "summer_as": ("exp_summer_as.png", "한여름 폭염 고장 대비 · 당일 AS망", "#DC2626"),
    "checklist_final": ("exp_checklist_final.png", "반찬쇼케이스 구매 4대 핵심 기준", "#0D9488"),
}


def _parse_srt(srt_path: Path) -> list[dict]:
    if not srt_path.exists():
        return []
    txt = srt_path.read_text(encoding="utf-8", errors="replace").strip()
    out = []
    for blk in re.split(r"\r?\n\r?\n+", txt):
        lines = [l.strip() for l in blk.splitlines() if l.strip()]
        if len(lines) < 3:
            continue
        m = re.match(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
            lines[1],
        )
        if not m:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        t0 = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        t1 = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        out.append({"t0": t0, "t1": t1, "text": " ".join(lines[2:])})
    return out


def detect_cue_mode(text: str, sec_idx: int, prev_mode: str | None) -> str:
    """자막 1줄의 핵심 키워드로 정확한 설명 도해 모드를 1:1 판별한다."""
    t = text.replace(" ", "")

    # 1. 명확한 주제 전환 키워드 (최우선)
    if any(k in t for k in ("롤스크린", "차단기", "마감후덮")):
        return "rollscreen_breaker"
    if any(k in t for k in ("앞문형", "미닫이", "보온병", "유리문이", "냉기를가둬", "2도에서5도", "2도~5도", "앞문미닫이")):
        return "air_closed"
    if any(k in t for k in ("오픈형", "앞유리가없는", "바람막", "찬공기가밖으로", "에어컨바람이닿")):
        return "air_open"
    if any(k in t for k in ("출입문폭", "850", "900밀리", "앞뒤깊이", "유리를분해", "사다리차", "문폭을미리")):
        return "door_fit"
    if any(k in t for k in ("네다섯자", "여섯자에서", "여덟자", "1200", "1500", "2100", "2400", "기본규격", "기본치수", "기성규격", "한자가약", "목공전", "주문제작보다")):
        return "size_guide"
    if any(k in t for k in ("주광색", "6000", "6500", "형광등", "실링팩", "셀프픽업", "창백하고")):
        return "light_6500"
    if any(k in t for k in ("주백색", "4000", "아이보리", "낮햇살", "종합반찬", "시금치", "무생채", "원래색감")):
        return "light_4000"
    if any(k in t for k in ("전구색", "2700", "3000", "백열등", "모둠전", "생선구이", "돈가스", "튀김", "족발", "강정", "구움색", "델리풍", "백김치", "연두부")):
        return "light_3000"
    if any(k in t for k in ("천장에만", "아랫단이", "선반아래", "양기둥", "세로로", "엘이디", "그늘없이", "단별")):
        return "led_shadow"
    if any(k in t for k in ("배수방식", "살얼음", "증발접시", "바닥배수", "바닥을다시깨", "물빠지는")):
        return "drain_compare"
    if any(k in t for k in ("외치형", "벽밖으로", "벽을뚫", "배관을잇", "실외기놓을", "밖으로내보내", "건물밖으로")):
        return "heat_out"
    if any(k in t for k in ("내치형", "본체위나", "코드만꽂", "뜨거운바람", "모터소리", "에어컨을틀어도", "15에서20", "통풍구", "과열을막", "뜨거운열기")):
        return "heat_in"
    if any(k in t for k in ("폭염", "7월", "8월", "콤프레셔", "무상보증", "출장비", "수리망", "국산호환", "냉동기사", "한여름고장", "한여름에어디서", "장마철")):
        return "summer_as"
    if any(k in t for k in ("부가세", "운송비", "안착비", "배관비", "최종총액", "총액으로", "총액계산", "견적서", "본체기계값", "본체값")):
        return "quote_check"
    if any(k in t for k in ("350만원", "550만원", "백만원이상", "전기세와수리비", "돈새는구멍", "돈아껴")):
        return "cost_trap"
    if any(k in t for k in ("네가지기준", "네가지만", "한번에정리", "첫째,", "둘째,", "셋째,", "넷째,", "구독과좋아요")):
        return "checklist_final"
    if any(k in t for k in ("열평에서", "열다섯평", "매장동선", "손님이바로")):
        return "rear_service"

    # 2. 문맥 유지(Sticky) — 직전 모드가 같은 섹션 주제면 유지
    if prev_mode:
        return prev_mode

    # 3. 섹션별 기본 도해
    defaults = {
        0: "cost_trap",
        1: "checklist_final",
        2: "air_open",
        3: "light_4000",
        4: "heat_in",
        5: "quote_check",
        6: "checklist_final",
        7: "checklist_final",
        8: "rear_service",
    }
    return defaults.get(sec_idx, "checklist_final")


def _list_sdr_clips(w: Path) -> list[dict]:
    sdrs = sorted((w / "sdr").glob("*.mp4"))
    out = []
    for p in sdrs:
        try:
            dur = float(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=nw=1:nk=1", str(p)],
                    text=True,
                ).strip()
            )
        except Exception:
            dur = 5.0
        # 섹션 번호 추출 (sec03_1_IMG_0475_sdr.mp4 -> 2)
        m = re.match(r"sec(\d+)_", p.name)
        sec_hint = int(m.group(1)) - 1 if m else -1
        out.append({"path": p, "name": p.name, "dur": dur, "sec_hint": sec_hint})
    return out


def build_section_plan(
    ep: str,
    sec_idx: int,
    sec_start: float,
    seg_dur: float,
    all_cues: list[dict],
    sdr_clips: list[dict],
) -> dict:
    """자막 큐 타임스탬프에 100% 스냅된 섹션 컷 플랜(도해 ↔ 실사 교차)을 생성한다."""
    sec_end = sec_start + seg_dur
    cues = []
    for c in all_cues:
        mid = 0.5 * (c["t0"] + c["t1"])
        if sec_start - 0.15 <= mid <= sec_end + 0.15:
            lt0 = max(0.0, c["t0"] - sec_start)
            lt1 = min(seg_dur, c["t1"] - sec_start)
            if lt1 > lt0 + 0.05:
                cues.append({"t0": lt0, "t1": lt1, "text": c["text"]})

    if not cues:
        cues = [{"t0": 0.0, "t1": seg_dur, "text": ""}]

    # 각 자막 큐에 정확한 도해 모드 태깅
    prev_m = None
    for c in cues:
        m = detect_cue_mode(c["text"], sec_idx, prev_m)
        c["mode"] = m
        prev_m = m

    # 자막 큐 경계에 맞춰 2.4~4.2초 단위 비트로 묶기 (주제 바뀌면 즉시 새 비트!)
    beats = []
    cur_cues = [cues[0]]
    for c in cues[1:]:
        cur_dur = cur_cues[-1]["t1"] - cur_cues[0]["t0"]
        mode_changed = (c["mode"] != cur_cues[0]["mode"])
        # 주제 바뀌었으면 기존 비트가 1.3초 이상일 때 즉시 컷 (자막과 100% 동시 전환!)
        if mode_changed and cur_dur >= 1.2:
            beats.append(cur_cues)
            cur_cues = [c]
        elif cur_dur >= 2.4:
            beats.append(cur_cues)
            cur_cues = [c]
        else:
            cur_cues.append(c)
    if cur_cues:
        # 마지막 비트가 너무 짧으면(<1.5s) 직전 비트에 합치기 (단, 모드가 같을 때)
        if beats and (cur_cues[-1]["t1"] - cur_cues[0]["t0"]) < 1.4 and cur_cues[0]["mode"] == beats[-1][0]["mode"]:
            beats[-1].extend(cur_cues)
        else:
            beats.append(cur_cues)

    # 타임라인을 빈틈없이 0.0 .. seg_dur 로 연결 (각 비트의 시작은 첫 자막 큐의 정확한 t0!)
    # 단, 첫 비트는 0.0 시작, 이후 비트 i는 cues[0].t0 시작, 이전 비트 i-1은 비트 i의 t0에서 종료
    beat_objs = []
    for i, b_cues in enumerate(beats):
        t0 = 0.0 if i == 0 else b_cues[0]["t0"]
        t1 = seg_dur if i == len(beats) - 1 else beats[i + 1][0]["t0"]
        if t1 <= t0 + 0.1:
            continue
        # 가장 많이 등장하거나 첫 자막의 모드 채택
        mode = b_cues[0]["mode"]
        beat_objs.append({
            "idx": len(beat_objs),
            "t0": round(t0, 3),
            "t1": round(t1, 3),
            "dur": round(t1 - t0, 3),
            "mode": mode,
            "cues": [c["text"] for c in b_cues],
        })

    # 도해 ↔ 실사 교차 배정 (주제가 새로 바뀔 때는 무조건 도해(diagram)로 설명! 같은 주제가 이어지면 실사(real)로 교차!)
    # 단, 섹션 8(마무리)은 감성 실사 비중을 조금 높임
    sec_sdrs = [s for s in sdr_clips if s["sec_hint"] == sec_idx]
    other_sdrs = [s for s in sdr_clips if s["sec_hint"] != sec_idx]
    sdr_pool = sec_sdrs + other_sdrs
    sdr_cursor = 0
    seen_modes = set()

    for i, b in enumerate(beat_objs):
        mode = b["mode"]
        prev_kind = beat_objs[i - 1]["kind"] if i > 0 else None
        prev_mode = beat_objs[i - 1]["mode"] if i > 0 else None

        if sec_idx == 8 and i in (0, 2, 4):
            kind = "real"
        elif mode != prev_mode and mode not in seen_modes:
            # 새로운 핵심 개념이 처음 나오면 무조건 해당 맞춤 애니메이션 도해로 즉각 설명!
            kind = "diagram"
        elif prev_kind == "diagram":
            # 도해 다음엔 실사 움직이는 컷으로 리듬 전환!
            kind = "real"
        else:
            # 실사 다음엔 다시 도해!
            kind = "diagram"

        b["kind"] = kind
        if kind == "diagram":
            seen_modes.add(mode)
            spec = DIAGRAM_SPECS.get(mode, DIAGRAM_SPECS["checklist_final"])
            b["img"] = spec[0]
            b["label"] = spec[1]
            b["accent"] = spec[2]
        else:
            clip = sdr_pool[sdr_cursor % len(sdr_pool)]
            # 같은 원본 파일이라도 매번 다른 시작점(0s, 1.8s, 3.2s)으로 슬라이스해 중복 느낌 제거
            max_ss = max(0.0, clip["dur"] - b["dur"] - 0.1)
            ss_step = (sdr_cursor // max(1, len(sdr_pool))) * 1.7 + (i % 3) * 0.9
            ss = round(ss_step % max(0.01, max_ss), 2) if max_ss > 0.4 else 0.0
            b["sdr_path"] = str(clip["path"])
            b["sdr_name"] = clip["name"]
            b["sdr_ss"] = ss
            sdr_cursor += 1

    return {
        "ep": ep,
        "sec_idx": sec_idx,
        "sec_start": round(sec_start, 3),
        "seg_dur": round(seg_dur, 3),
        "beats": beat_objs,
    }


def _img_data_uri(p: Path) -> str:
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _build_section_hf_html(comp_id: str, diagram_beats: list[dict], explain_dir: Path) -> str:
    """섹션 내 모든 도해 비트를 하나의 30fps HyperFrames HTML5 Canvas 컴포지션으로 묶는다."""
    # 필요한 이미지만 data URI로 내장
    needed_imgs = sorted({b["img"] for b in diagram_beats})
    img_map = {}
    for fname in needed_imgs:
        p = explain_dir / fname
        if p.exists():
            img_map[fname] = _img_data_uri(p)

    # 타임라인상 도해 비트 연속 배치 (각 비트 사이에 0.0s 간격, 정확히 b["dur"] 길이)
    packed = []
    cur = 0.0
    for b in diagram_beats:
        d = float(b["dur"])
        packed.append({
            "beat_idx": b["idx"],
            "mode": b["mode"],
            "img": b["img"],
            "label": b["label"],
            "accent": b["accent"],
            "t0": round(cur, 4),
            "t1": round(cur + d, 4),
            "dur": round(d, 4),
        })
        cur += d
    total_dur = max(0.5, round(cur, 4))

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<style>
@font-face {{ font-family:'PT'; font-weight:800; src:url('assets/Pretendard-ExtraBold.otf'); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1920px; height:1080px; overflow:hidden; background:#FAF7F0; }}
canvas {{ display:block; width:1920px; height:1080px; }}
</style>
</head>
<body>
<div id="root" data-composition-id="{comp_id}" data-start="0" data-duration="{total_dur:.4f}" data-width="1920" data-height="1080">
  <canvas id="c" width="1920" height="1080"></canvas>
</div>
<script src="assets/gsap.min.js"></script>
<script>
const COMP_ID = {json.dumps(comp_id)};
const DUR = {total_dur:.4f};
const BEATS = {json.dumps(packed, ensure_ascii=False)};
const IMG_SRC = {json.dumps(img_map)};

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
const W = 1920, H = 1080;

const IMGS = {{}};
const loadPromises = Object.keys(IMG_SRC).map(k => new Promise(res => {{
  const im = new Image();
  im.onload = () => {{ IMGS[k] = im; res(); }};
  im.onerror = () => res();
  im.src = IMG_SRC[k];
}}));

function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}
function easeOutCubic(x) {{ return 1 - Math.pow(1 - clamp(x, 0, 1), 3); }}
function easeOutBack(x) {{
  const t = clamp(x, 0, 1) - 1;
  return 1 + t * t * (2.7 * t + 1.7);
}}

function bezier(p0, p1, p2, p3, t) {{
  const u = 1 - t;
  return {{
    x: u*u*u*p0.x + 3*u*u*t*p1.x + 3*u*t*t*p2.x + t*t*t*p3.x,
    y: u*u*u*p0.y + 3*u*u*t*p1.y + 3*u*t*t*p2.y + t*t*t*p3.y
  }};
}}
function bezierTangent(p0, p1, p2, p3, t) {{
  const u = 1 - t;
  const dx = 3*u*u*(p1.x-p0.x) + 6*u*t*(p2.x-p1.x) + 3*t*t*(p3.x-p2.x);
  const dy = 3*u*u*(p1.y-p0.y) + 6*u*t*(p2.y-p1.y) + 3*t*t*(p3.y-p2.y);
  return Math.atan2(dy, dx);
}}

function drawChevron(x, y, ang, size, color, alpha) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(ang);
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = 6.0;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(-size*0.75, -size*0.68);
  ctx.lineTo(size*0.48, 0);
  ctx.lineTo(-size*0.75, size*0.68);
  ctx.stroke();
  ctx.restore();
}}

function drawGlowingDot(x, y, r, color, alpha) {{
  ctx.save();
  ctx.globalAlpha = alpha;
  const g = ctx.createRadialGradient(x, y, 0, x, y, r*2.4);
  g.addColorStop(0, color);
  g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.arc(x, y, r*2.4, 0, Math.PI*2);
  ctx.fill();
  ctx.restore();
}}

function drawHandCircle(cx, cy, rx, ry, progress, color, lw=7.5) {{
  if (progress <= 0) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = lw;
  ctx.lineCap = 'round';
  ctx.globalAlpha = 0.90;
  ctx.beginPath();
  const steps = Math.max(4, Math.floor(80 * clamp(progress, 0, 1)));
  for (let i = 0; i <= steps; i++) {{
    const u = i / 80;
    const a = -Math.PI * 0.65 + u * Math.PI * 2.12;
    const wobble = 1 + 0.032 * Math.sin(a * 3.0) + 0.018 * Math.cos(a * 5.0);
    const x = cx + Math.cos(a) * rx * wobble;
    const y = cy + Math.sin(a) * ry * wobble;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }}
  ctx.stroke();
  ctx.restore();
}}

function drawHandUnderline(x0, x1, y, progress, color, lw=7) {{
  if (progress <= 0) return;
  const p = clamp(progress, 0, 1);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = lw;
  ctx.lineCap = 'round';
  ctx.globalAlpha = 0.88;
  ctx.beginPath();
  const steps = Math.max(3, Math.floor(40 * p));
  for (let i = 0; i <= steps; i++) {{
    const u = i / 40;
    const x = x0 + (x1 - x0) * u;
    const yy = y + Math.sin(u * Math.PI * 2.5) * 4;
    if (i === 0) ctx.moveTo(x, yy);
    else ctx.lineTo(x, yy);
  }}
  ctx.stroke();
  ctx.restore();
}}

function drawPulseRing(cx, cy, baseR, lt, color) {{
  for (let k = 0; k < 2; k++) {{
    const u = (lt * 0.85 + k * 0.5) % 1.0;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = 5 * (1 - u);
    ctx.globalAlpha = (1 - u) * 0.72;
    ctx.beginPath();
    ctx.arc(cx, cy, baseR + u * 65, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }}
}}

function drawCheckBadge(cx, cy, r, sc, color) {{
  if (sc <= 0.01) return;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(sc, sc);
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = '#FFFFFF';
  ctx.lineWidth = 5.5;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(-r * 0.42, 0);
  ctx.lineTo(-r * 0.08, r * 0.34);
  ctx.lineTo(r * 0.44, -r * 0.32);
  ctx.stroke();
  ctx.restore();
}}

function drawOverlayForMode(mode, lt, dur) {{
  if (mode === 'air_open') {{
    const coldPaths = [
      [{{x:1010,y:175}}, {{x:1015,y:390}}, {{x:1060,y:660}}, {{x:1350,y:925}}],
      [{{x:1055,y:175}}, {{x:1065,y:405}}, {{x:1115,y:675}}, {{x:1375,y:860}}],
      [{{x:1088,y:175}}, {{x:1095,y:370}}, {{x:1100,y:580}}, {{x:1145,y:765}}],
    ];
    for (let pIdx = 0; pIdx < coldPaths.length; pIdx++) {{
      const [p0, p1, p2, p3] = coldPaths[pIdx];
      for (let k = 0; k < 6; k++) {{
        const u = ((lt * 0.75 + k / 6 + pIdx * 0.11) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u);
        const ang = bezierTangent(p0, p1, p2, p3, u);
        const fade = Math.sin(u * Math.PI);
        drawGlowingDot(pt.x, pt.y, 13, 'rgba(56,189,248,0.65)', fade * 0.85);
        drawChevron(pt.x, pt.y, ang, 18, '#0284C7', fade * 0.96);
      }}
    }}
    const warmPaths = [
      [{{x:1415,y:365}}, {{x:1320,y:335}}, {{x:1240,y:390}}, {{x:1135,y:365}}],
      [{{x:1415,y:505}}, {{x:1285,y:460}}, {{x:1175,y:535}}, {{x:970,y:460}}],
      [{{x:1415,y:630}}, {{x:1320,y:605}}, {{x:1235,y:645}}, {{x:1145,y:625}}],
    ];
    for (let wIdx = 0; wIdx < warmPaths.length; wIdx++) {{
      const [p0, p1, p2, p3] = warmPaths[wIdx];
      for (let k = 0; k < 4; k++) {{
        const u = ((lt * 0.88 + k / 4 + wIdx * 0.17) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u);
        const ang = bezierTangent(p0, p1, p2, p3, u);
        const fade = Math.sin(u * Math.PI);
        drawGlowingDot(pt.x, pt.y, 13, 'rgba(239,68,68,0.55)', fade * 0.85);
        drawChevron(pt.x, pt.y, ang, 18, '#DC2626', fade * 0.96);
      }}
    }}
    drawHandCircle(1065, 510, 145, 115, easeOutCubic((lt - 0.35) / 0.75), '#DC2626');
  }}
  else if (mode === 'air_closed') {{
    const loops = [
      {{cx: 885, cy: 350, rx: 165, ry: 52}},
      {{cx: 885, cy: 550, rx: 165, ry: 52}},
      {{cx: 885, cy: 760, rx: 165, ry: 58}},
    ];
    for (let lIdx = 0; lIdx < loops.length; lIdx++) {{
      const lp = loops[lIdx];
      for (let k = 0; k < 5; k++) {{
        const a = (lt * 2.25 + k * (Math.PI * 2 / 5) + lIdx * 0.6);
        const x = lp.cx + Math.cos(a) * lp.rx;
        const y = lp.cy + Math.sin(a) * lp.ry;
        const ang = Math.atan2(Math.cos(a) * lp.ry, -Math.sin(a) * lp.rx);
        drawGlowingDot(x, y, 12, 'rgba(14,165,233,0.60)', 0.82);
        drawChevron(x, y, ang, 16, '#0284C7', 0.95);
      }}
    }}
    const bounces = [
      [{{x:1525,y:375}}, {{x:1165,y:375}}, {{x:1355,y:265}}],
      [{{x:1525,y:545}}, {{x:1165,y:545}}, {{x:1345,y:445}}],
      [{{x:1525,y:705}}, {{x:1165,y:705}}, {{x:1345,y:815}}],
    ];
    for (let bIdx = 0; bIdx < bounces.length; bIdx++) {{
      const [p0, p2, p3] = bounces[bIdx];
      for (let k = 0; k < 3; k++) {{
        const u = ((lt * 0.92 + k / 3 + bIdx * 0.2) % 1.0);
        let x, y, ang;
        if (u < 0.45) {{
          const s = u / 0.45;
          x = p0.x + (p2.x - p0.x) * s;
          y = p0.y + Math.sin(s * Math.PI * 2) * 10;
          ang = Math.PI;
        }} else {{
          const s = (u - 0.45) / 0.55;
          x = p2.x + (p3.x - p2.x) * s;
          y = p2.y + (p3.y - p2.y) * s;
          ang = Math.atan2(p3.y - p2.y, p3.x - p2.x);
        }}
        const fade = Math.sin(u * Math.PI);
        drawGlowingDot(x, y, 13, 'rgba(239,68,68,0.55)', fade * 0.82);
        drawChevron(x, y, ang, 16, '#DC2626', fade * 0.95);
      }}
    }}
    const barP = easeOutCubic((lt - 0.3) / 0.65);
    if (barP > 0) {{
      ctx.save();
      ctx.strokeStyle = '#0D9488';
      ctx.lineWidth = 8;
      ctx.lineCap = 'round';
      ctx.globalAlpha = 0.8;
      ctx.beginPath();
      ctx.moveTo(1128, 220);
      ctx.lineTo(1128, 220 + 685 * barP);
      ctx.stroke();
      ctx.restore();
    }}
  }}
  else if (mode === 'light_6500' || mode === 'light_4000' || mode === 'light_3000') {{
    const activeCol = mode === 'light_6500' ? 0 : (mode === 'light_4000' ? 1 : 2);
    const colColors = ['#0284C7', '#0D9488', '#D97706'];
    const colW = W / 3;
    // Soft warm-cream veil over inactive columns so active Kelvin column pops cleanly
    for (let c = 0; c < 3; c++) {{
      if (c !== activeCol) {{
        ctx.fillStyle = 'rgba(250, 247, 240, 0.54)';
        ctx.fillRect(c * colW, 115, colW, H - 220);
      }}
    }}
    const ax = activeCol * colW + colW * 0.5;
    const bounce = Math.sin(lt * 7.5) * 10;
    // Bouncing top pointer chevron
    drawChevron(ax, 155 + bounce, Math.PI / 2, 22, colColors[activeCol], 0.95);
    drawHandCircle(ax, 540, 255, 310, easeOutCubic((lt - 0.25) / 0.7), colColors[activeCol], 7.5);
  }}
  else if (mode === 'led_shadow') {{
    // Left side red warning pulse on bottom shadow
    drawPulseRing(560, 680, 48, lt, '#DC2626');
    drawHandCircle(560, 680, 180, 120, easeOutCubic((lt - 0.25) / 0.65), '#DC2626', 6.5);
    // Right side animated golden LED shelf beams
    const beamY = [340, 520, 700];
    for (let i = 0; i < beamY.length; i++) {{
      const p = easeOutCubic((lt - 0.35 - i * 0.18) / 0.45);
      if (p > 0) {{
        ctx.save();
        ctx.strokeStyle = '#F59E0B';
        ctx.lineWidth = 7;
        ctx.lineCap = 'round';
        ctx.globalAlpha = 0.85;
        ctx.beginPath();
        ctx.moveTo(1160, beamY[i]);
        ctx.lineTo(1160 + 380 * p, beamY[i]);
        ctx.stroke();
        ctx.restore();
      }}
    }}
    drawCheckBadge(1560, 250, 34, easeOutBack((lt - 0.85) / 0.35), '#0D9488');
  }}
  else if (mode === 'door_fit') {{
    // Pulsing collision warning at center doorway
    drawPulseRing(960, 520, 58, lt, '#DC2626');
    drawHandCircle(960, 520, 210, 165, easeOutCubic((lt - 0.25) / 0.7), '#DC2626', 8);
    // Animated measuring chevrons left/right
    for (let k = 0; k < 4; k++) {{
      const u = (lt * 0.9 + k * 0.25) % 1.0;
      const fade = Math.sin(u * Math.PI);
      drawChevron(720 + u * 480, 825, 0, 15, '#0284C7', fade * 0.9);
    }}
  }}
  else if (mode === 'size_guide') {{
    // Sequential highlight sweeps across the 4 showcase widths
    const xs = [340, 690, 1090, 1530];
    const rxs = [125, 145, 175, 200];
    for (let i = 0; i < 4; i++) {{
      const p = easeOutCubic((lt - i * 0.32) / 0.45);
      drawHandUnderline(xs[i] - rxs[i]*0.75, xs[i] + rxs[i]*0.75, 845, p, i === 2 ? '#0D9488' : '#0284C7', i === 2 ? 9 : 6);
    }}
    drawHandCircle(1090, 535, 215, 245, easeOutCubic((lt - 0.85) / 0.7), '#0D9488', 7.5);
  }}
  else if (mode === 'rollscreen_breaker') {{
    // Downward blind pull chevrons on left
    for (let k = 0; k < 5; k++) {{
      const u = (lt * 0.8 + k * 0.2) % 1.0;
      const fade = Math.sin(u * Math.PI);
      drawChevron(540, 260 + u * 480, Math.PI / 2, 18, '#0284C7', fade * 0.92);
    }}
    // Pulsing amber ring on right circuit breaker
    drawPulseRing(1360, 520, 55, lt, '#D97706');
    drawHandCircle(1360, 520, 185, 185, easeOutCubic((lt - 0.35) / 0.7), '#D97706', 7.5);
  }}
  else if (mode === 'heat_in') {{
    // Dim right side subtly so indoor overheating pops
    ctx.fillStyle = 'rgba(250, 247, 240, 0.45)';
    ctx.fillRect(W * 0.52, 110, W * 0.48, H - 210);
    // Rising red heat chevrons on left indoor side
    for (let c = 0; c < 3; c++) {{
      for (let k = 0; k < 4; k++) {{
        const u = (lt * 0.85 + k * 0.25 + c * 0.15) % 1.0;
        const x = 360 + c * 170 + Math.sin(u * Math.PI * 3 + c) * 22;
        const y = 780 - u * 460;
        const fade = Math.sin(u * Math.PI);
        drawGlowingDot(x, y, 13, 'rgba(239,68,68,0.5)', fade * 0.8);
        drawChevron(x, y, -Math.PI / 2, 17, '#DC2626', fade * 0.94);
      }}
    }}
    drawHandCircle(520, 540, 270, 250, easeOutCubic((lt - 0.3) / 0.7), '#DC2626', 7.5);
  }}
  else if (mode === 'heat_out') {{
    // Dim left side subtly so outdoor condenser + copper pipe pops
    ctx.fillStyle = 'rgba(250, 247, 240, 0.45)';
    ctx.fillRect(0, 110, W * 0.48, H - 210);
    // Heat-rejection chevrons flowing left->right through wall to outdoor unit
    for (let k = 0; k < 6; k++) {{
      const u = (lt * 0.9 + k / 6) % 1.0;
      const x = 1040 + u * 560;
      const y = 585 + Math.sin(u * Math.PI * 2) * 18;
      const fade = Math.sin(u * Math.PI);
      drawGlowingDot(x, y, 12, 'rgba(13,148,136,0.55)', fade * 0.85);
      drawChevron(x, y, 0, 17, '#0D9488', fade * 0.95);
    }}
    drawCheckBadge(1580, 260, 34, easeOutBack((lt - 0.55) / 0.35), '#0D9488');
  }}
  else if (mode === 'drain_compare') {{
    // Left evaporation pan subtle amber pulse
    drawPulseRing(540, 740, 42, lt, '#D97706');
    // Right floor drain animated blue water droplets flowing down
    for (let k = 0; k < 6; k++) {{
      const u = (lt * 0.95 + k / 6) % 1.0;
      const x = 1360 + Math.sin(u * Math.PI) * 55;
      const y = 420 + u * 410;
      const fade = Math.sin(u * Math.PI);
      drawGlowingDot(x, y, 12, 'rgba(2,132,199,0.58)', fade * 0.85);
      drawChevron(x, y, Math.PI / 2, 16, '#0284C7', fade * 0.94);
    }}
    drawHandCircle(1380, 760, 170, 110, easeOutCubic((lt - 0.35) / 0.7), '#0284C7', 7);
  }}
  else if (mode === 'cost_trap') {{
    // Left rising cost red chevrons + circle
    for (let k = 0; k < 4; k++) {{
      const u = (lt * 0.85 + k * 0.25) % 1.0;
      const fade = Math.sin(u * Math.PI);
      drawChevron(540, 760 - u * 420, -Math.PI / 2, 18, '#DC2626', fade * 0.92);
    }}
    drawHandCircle(540, 560, 240, 230, easeOutCubic((lt - 0.25) / 0.7), '#DC2626', 7.5);
    // Right clean checkmark badge
    drawCheckBadge(1520, 275, 36, easeOutBack((lt - 0.6) / 0.35), '#0D9488');
  }}
  else if (mode === 'quote_check') {{
    // Sequential checkmarks popping around the 5 quote medallions
    const pts = [[520, 310], [1400, 310], [440, 620], [1480, 620], [960, 825]];
    for (let i = 0; i < pts.length; i++) {{
      const sc = easeOutBack((lt - 0.2 - i * 0.28) / 0.32);
      drawCheckBadge(pts[i][0], pts[i][1], 28, sc, '#0D9488');
    }}
    drawHandCircle(960, 525, 220, 250, easeOutCubic((lt - 0.3) / 0.8), '#0D9488', 7);
  }}
  else if (mode === 'summer_as') {{
    // Left heatwave pulse
    drawPulseRing(520, 480, 55, lt, '#DC2626');
    // Right fast service route chevrons
    for (let k = 0; k < 5; k++) {{
      const u = (lt * 0.95 + k * 0.2) % 1.0;
      const fade = Math.sin(u * Math.PI);
      drawChevron(1080 + u * 480, 680, 0, 18, '#0D9488', fade * 0.94);
    }}
    drawCheckBadge(1580, 280, 34, easeOutBack((lt - 0.55) / 0.35), '#0D9488');
  }}
  else if (mode === 'rear_service') {{
    // Left green customer flow + right blue staff refill flow
    for (let k = 0; k < 4; k++) {{
      const u = (lt * 0.85 + k * 0.25) % 1.0;
      const fade = Math.sin(u * Math.PI);
      drawChevron(340 + u * 360, 680, 0, 16, '#0D9488', fade * 0.92);
      drawChevron(1220 + u * 360, 360, 0, 16, '#0284C7', fade * 0.92);
    }}
    drawHandCircle(520, 535, 250, 220, easeOutCubic((lt - 0.35) / 0.7), '#0D9488', 7);
  }}
  else {{
    // checklist_final: 5-step animated progress line + pop-in checkmarks
    const stepX = [320, 640, 960, 1280, 1600];
    const lineP = easeOutCubic(lt / 1.4);
    ctx.save();
    ctx.strokeStyle = '#0D9488';
    ctx.lineWidth = 7;
    ctx.setLineDash([16, 12]);
    ctx.lineDashOffset = -lt * 90;
    ctx.beginPath();
    ctx.moveTo(stepX[0], 540);
    ctx.lineTo(stepX[0] + (stepX[4] - stepX[0]) * lineP, 540);
    ctx.stroke();
    ctx.restore();
    for (let i = 0; i < 5; i++) {{
      const sc = easeOutBack((lt - 0.15 - i * 0.26) / 0.32);
      drawCheckBadge(stepX[i], 370, 26, sc, '#0D9488');
    }}
  }}
}}

function renderAt(t) {{
  ctx.fillStyle = '#FAF7F0';
  ctx.fillRect(0, 0, W, H);

  let b = BEATS[BEATS.length - 1];
  for (let i = 0; i < BEATS.length; i++) {{
    if (t >= BEATS[i].t0 - 1e-4 && t < BEATS[i].t1) {{
      b = BEATS[i];
      break;
    }}
  }}
  if (!b) return;

  const lt = clamp(t - b.t0, 0, b.dur);
  const prog = b.dur > 0 ? lt / b.dur : 0;
  const zoom = 1.0 + 0.042 * prog;

  ctx.save();
  ctx.translate(W / 2, H / 2);
  ctx.scale(zoom, zoom);
  ctx.translate(-W / 2, -H / 2);

  const im = IMGS[b.img];
  if (im && im.naturalWidth > 0) {{
    ctx.drawImage(im, 0, 0, W, H);
  }}

  drawOverlayForMode(b.mode, lt, b.dur);
  ctx.restore();

  // Clean minimal top-left editorial label in empty cream margin (zero overlap!)
  const lblP = easeOutCubic(lt / 0.28);
  ctx.save();
  ctx.globalAlpha = lblP;
  ctx.translate(74, 62 + (1 - lblP) * 12);
  ctx.fillStyle = b.accent || '#0D9488';
  ctx.fillRect(0, 6, 8, 42);
  ctx.font = '800 38px "PT", "Malgun Gothic", sans-serif';
  ctx.fillStyle = '#1E293B';
  ctx.fillText(b.label || '', 24, 41);
  ctx.restore();
}}

const tl = gsap.timeline({{ paused: true }});
const clock = {{ t: 0 }};
tl.to(clock, {{ t: DUR, duration: DUR, ease: 'none', onUpdate: () => renderAt(clock.t) }}, 0);
window.__timelines = window.__timelines || {{}};
window.__timelines[COMP_ID] = tl;
window.addEventListener('hf-seek', (ev) => {{
  const st = (ev && ev.detail && typeof ev.detail.time === 'number') ? ev.detail.time : tl.time();
  renderAt(st);
}});
window.__hf = window.__hf || {{ buildReady: {{}} }};
window.__hf.buildReady[COMP_ID] = Promise.all([document.fonts.ready, ...loadPromises]).then(() => {{
  tl.seek(0, false);
  renderAt(0);
}});
renderAt(0);
</script>
</body>
</html>
"""


def render_section_njt(
    ep: str,
    sec_idx: int,
    section_timings: list[dict],
    seg_out: Path,
    log=print,
) -> tuple[Path, list[float], float]:
    """단일 섹션의 NJT+디테일모션 30fps 세그먼트를 정확히 seg_dur 길이로 렌더링한다."""
    w = C.work_dir(ep)
    explain_dir = w / "explain_cards"
    sc_dir = w / "njt_detail" / f"sec_{sec_idx+1:02d}"
    sc_dir.mkdir(parents=True, exist_ok=True)

    # 정확한 섹션 시작·길이 계산 (stages._section_seg_dur 동일 로직)
    t_info = section_timings[sec_idx]
    sec_start = float(t_info.get("start_sec", 0.0))
    if sec_idx + 1 < len(section_timings):
        seg_dur = float(section_timings[sec_idx + 1]["start_sec"]) - sec_start
    else:
        seg_dur = float(t_info.get("duration_sec", 20.0))
    seg_dur = max(1.0, round(seg_dur, 3))

    all_cues = _parse_srt(w / "narration.srt")
    sdr_clips = _list_sdr_clips(w)
    plan = build_section_plan(ep, sec_idx, sec_start, seg_dur, all_cues, sdr_clips)
    (sc_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    beats = plan["beats"]
    diag_beats = [b for b in beats if b["kind"] == "diagram"]
    diag_master = sc_dir / "diag_master.mp4"

    # 1. 섹션 내 모든 도해 비트를 HyperFrames 1회 호출로 30fps 일괄 렌더링
    if diag_beats:
        hf_proj = sc_dir / "hf_proj"
        if hf_proj.exists():
            shutil.rmtree(hf_proj)
        (hf_proj / "assets").mkdir(parents=True)
        root_dir = Path(__file__).resolve().parents[2]
        gsap_src = next(root_dir.rglob("gsap.min.js"))
        font_src = next(root_dir.rglob("Pretendard-ExtraBold.otf"))
        shutil.copy2(gsap_src, hf_proj / "assets/gsap.min.js")
        shutil.copy2(font_src, hf_proj / "assets/Pretendard-ExtraBold.otf")

        comp_id = f"njt_sec{sec_idx+1:02d}"
        html = _build_section_hf_html(comp_id, diag_beats, explain_dir)
        (hf_proj / "index.html").write_text(html, encoding="utf-8")

        hf_cli = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
        log(f"[NJT 섹션 {sec_idx+1}] HyperFrames 30fps 도해 {len(diag_beats)}컷 렌더 중...")
        flags = 0x08000000 if os.name == "nt" else 0
        subprocess.run(
            [str(hf_cli), "render", str(hf_proj), "-o", str(diag_master),
             "--fps", "30", "--quality", "high", "--quiet"],
            check=True,
            creationflags=flags,
        )

    # 2. 도해 마스터 + 실사 SDR 클립을 비트 순서대로 1920x1080 30fps 합성 (0.16초 매끄러운 전환, 자막 싱크 0 오차)
    inputs = []
    next_in_idx = 0
    if diag_beats:
        inputs.extend(["-i", str(diag_master)])
        diag_input_idx = 0
        next_in_idx = 1
    else:
        diag_input_idx = -1

    real_input_map = {}
    for b in beats:
        if b["kind"] == "real":
            p_str = b["sdr_path"]
            if p_str not in real_input_map:
                real_input_map[p_str] = next_in_idx
                next_in_idx += 1
                inputs.extend(["-stream_loop", "-1", "-i", p_str])

    xf = 0.16  # 0.16초 타이트 크로스디졸브 -> 자막 전환과 시각 전환이 칼같이 맞음!
    fc_parts = []
    diag_cursor = 0.0
    for i, b in enumerate(beats):
        d = float(b["dur"])
        # 마지막 비트 제외하고 xfade 오버랩만큼 꼬리 연장
        pad_d = d + (xf if i < len(beats) - 1 else 0.0)
        if b["kind"] == "diagram":
            # diag_master에서 해당 구간 슬라이스 (꼬리는 tpad clone으로 안전 연장)
            s0 = diag_cursor
            s1 = diag_cursor + d
            diag_cursor += d
            extra = xf if i < len(beats) - 1 else 0.0
            fc_parts.append(
                f"[{diag_input_idx}:v]trim=start={s0:.4f}:end={s1:.4f},setpts=PTS-STARTPTS,"
                f"tpad=stop_mode=clone:stop_duration={extra:.4f},trim=0:{pad_d:.4f},"
                f"fps=30,format=yuv420p[v{i}]"
            )
        else:
            in_idx = real_input_map[b["sdr_path"]]
            ss = float(b.get("sdr_ss", 0.0))
            fc_parts.append(
                f"[{in_idx}:v]trim=start={ss:.3f}:duration={pad_d:.4f},setpts=PTS-STARTPTS,"
                f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
                f"fps=30,format=yuv420p[v{i}]"
            )

    if len(beats) == 1:
        last_lbl = "v0"
    else:
        prev_lbl = "v0"
        cum_t = 0.0
        for i in range(1, len(beats)):
            cum_t += float(beats[i - 1]["dur"])
            offset = max(0.05, cum_t)
            out_lbl = f"x{i}"
            fc_parts.append(
                f"[{prev_lbl}][v{i}]xfade=transition=fade:duration={xf:.3f}:offset={offset:.4f}[{out_lbl}]"
            )
            prev_lbl = out_lbl
        last_lbl = prev_lbl

    fc_parts.append(f"[{last_lbl}]trim=0:{seg_dur:.4f},setpts=PTS-STARTPTS,format=yuv420p[vout]")
    fc = ";".join(fc_parts)

    seg_out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        *inputs,
        "-filter_complex", fc,
        "-map", "[vout]",
        "-c:v", "libx264", "-profile:v", "main", "-level", "4.1", "-pix_fmt", "yuv420p",
        "-preset", "veryfast", "-crf", "18", "-r", "30",
        str(seg_out),
    ]
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.run(cmd, check=True, creationflags=flags)

    # 전환 효과음 타임스탬프 (도해로 전환되는 시점만 살짝)
    trans_sec = [float(b["t0"]) for b in beats[1:] if b["kind"] == "diagram"]
    log(f"[NJT 섹션 {sec_idx+1}] 완료: {len(beats)}컷 (도해 {len(diag_beats)} / 실사 {len(beats)-len(diag_beats)}), {seg_dur:.2f}초")
    return seg_out, trans_sec, seg_dur
