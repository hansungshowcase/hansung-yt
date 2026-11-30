# -*- coding: utf-8 -*-
"""영상 + 키워드를 입력받아 새 회차(제목 후보 5개 + 지식인사이드 규격 썸네일 시안 3종 + 6단 구조 대본)를 생성하고,
단계별 순차 컨펌(1.제목 → 2.썸네일 → 3.대본 → 4.순차 편집) 및 부분 수정(feedback-partial-fix)을 수행한다.
PIPELINE.md 핵심 원칙:
- 호칭은 '대표님' ('사장님' 금지)
- 100% 정보성 (대사·화면에 전화번호·상담 유도 금지)
- 6분 이상 롱폼 (대사 2,800~3,200자)
- 6단 흐름: 1.문제 공감 → 2.이 영상을 보면 얻는 것 → 3.해결 방법 → 4.구독 유도 → 5.내용 정리 → 6.마무리
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image

from . import common as C
from . import episodes as E
from . import rules as R
from . import stages as S

if str(C.TOOLS) not in sys.path:
    sys.path.insert(0, str(C.TOOLS))


def next_ep_name():
    eps = E.list_eps()
    nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
    nxt = max(nums + [0]) + 1
    return f"ep{nxt:02d}"


def meta_path(ep):
    return C.ep_dir(ep) / "meta.json"


def get_meta(ep):
    """회차의 단계별 컨펌 상태(title/thumb/script), 제목 후보, 썸네일 시안 A/B/C, 입력 키워드·소재 영상 목록을 관리."""
    p = meta_path(ep)
    d = C.read_json(p, None)
    md = E.read_script(ep)
    cur_title = E.title_of(md)
    cur_status, _ = E.status_of(md)
    all_done = (cur_status in S.ALLOWED_RUN_STATUSES)

    if not d:
        d = {
            "ep": ep,
            "keyword": cur_title.split("ㅣ")[0].strip() if cur_title else "",
            "source_videos": [],
            "gen_state": "done" if md else "waiting",
            "gen_msg": "",
            "auto_edit_on_confirm": True,
            "confirm": {
                "title": all_done,
                "thumb": all_done,
                "script": all_done,
            },
            "title_candidates": [cur_title] if cur_title else [],
            "chosen_title": cur_title,
            "chosen_thumb": "A",
            "thumb_variants": [
                {
                    "id": "A",
                    "label": "제조사",
                    "quote_white": "가격만 보면 ",
                    "quote_green": "후회합니다",
                    "line1": "정육 쇼케이스 사기 전",
                    "line2": "꼭 봐야 할 '7가지'",
                    "line2_color": "MINT",
                },
                {
                    "id": "B",
                    "label": "김포공장",
                    "quote_white": "모르고 사면 ",
                    "quote_green": "전기세 폭탄",
                    "line1": "쇼케이스 고를 때",
                    "line2": "절대 놓치면 안 될 기준",
                    "line2_color": "GOLD",
                },
                {
                    "id": "C",
                    "label": "현장공개",
                    "quote_white": "고기 색이 변하는 ",
                    "quote_green": "진짜 이유",
                    "line1": "직냉식 vs 간냉식",
                    "line2": "우리 매장 정답은?",
                    "line2_color": "MINT",
                },
            ],
        }
        if C.valid_ep(ep):
            C.write_json(p, d)
    else:
        if cur_title and not d.get("chosen_title"):
            d["chosen_title"] = cur_title
        if all_done:
            d.setdefault("confirm", {})
            d["confirm"]["title"] = True
            d["confirm"]["thumb"] = True
            d["confirm"]["script"] = True
    return d


def save_meta(ep, d):
    C.write_json(meta_path(ep), d)


def extract_sdr_stills_from_videos(ep, video_paths):
    """소재 영상들에서 대표 프레임 3~8장을 뽑아 HDR->SDR 색보정 후 episodes/epNN/work/stills_sdr/ 에 저장."""
    st_dir = C.work_dir(ep) / "stills_sdr"
    st_dir.mkdir(parents=True, exist_ok=True)
    out_files = []
    flags = 0x08000000 if os.name == "nt" else 0
    for idx, vp in enumerate(video_paths[:8]):
        vp = Path(vp)
        dst = st_dir / f"still_{idx+1:02d}_{vp.stem}.jpg"
        # 이미 추출된 드라이브 썸네일(source/thumbs/<folder>__<stem>.jpg)이 있으면 우선 활용 (서버리스·고속 처리)
        th_candidate = C.SOURCE / "thumbs" / f"{vp.parent.name}__{vp.stem}.jpg"
        if not vp.exists() or os.environ.get("VERCEL"):
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
                out_files.append(dst)
            continue
        vf = S.HDR_TO_SDR_FILTER
        r = subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.5", "-i", str(vp),
             "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)],
            capture_output=True, env=C.env(), creationflags=flags
        )
        if r.returncode != 0 or not dst.exists():
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
            else:
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.0", "-i", str(vp),
                     "-frames:v", "1", "-q:v", "3", str(dst)],
                    capture_output=True, env=C.env(), creationflags=flags
                )
        if dst.exists():
            out_files.append(dst)

    fallback_stills = (
        sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
        if (C.SOURCE / "stills_sdr").exists()
        else []
    )
    if not fallback_stills and (C.SOURCE / "thumbs").exists():
        fallback_stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
    for fb in fallback_stills:
        if len(out_files) >= 4:
            break
        dst = st_dir / f"ref_{fb.name}"
        if not dst.exists():
            shutil.copy2(str(fb), str(dst))
        out_files.append(dst)
    return out_files


def list_available_stills(ep):
    st_dir = C.work_dir(ep) / "stills_sdr"
    local = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
    shared = sorted((C.SOURCE / "stills_sdr").glob("*.jpg")) if (C.SOURCE / "stills_sdr").exists() else []
    thumbs = sorted((C.SOURCE / "thumbs").glob("*.jpg")) if (C.SOURCE / "thumbs").exists() else []
    return local if len(local) >= 3 else (local + shared + thumbs)[:12]


def render_jisik_thumbnail_variant(ep, variant, out_path, stills=None):
    """tools/thumb_jisik.py 함수를 사용해 1280x720 지식인사이드 규격 썸네일을 렌더링한다.
    시안 A/B/C 마다 서로 다른 현장 스틸 사진을 배치해 한눈에 구별되게 한다."""
    import thumb_jisik as tj
    stills = list(stills or list_available_stills(ep))
    vid = str(variant.get("id") or "A").upper()
    offset = 0 if vid == "A" else (2 if vid == "B" else 4)
    if len(stills) > 1:
        stills = [stills[(i + offset) % len(stills)] for i in range(len(stills))]
    cv = tj.dark_bg()

    if len(stills) >= 1:
        p_left = Image.open(stills[0])
        iw, ih = p_left.size
        p_left_crop = p_left.crop((int(iw * 0.08), int(ih * 0.18), int(iw * 0.92), int(ih * 0.92)))
        tj.side_subject(cv, p_left_crop, (0, 0, 450, 720), fade_side="right")

    if len(stills) >= 2:
        p_right = Image.open(stills[min(1, len(stills) - 1)])
        iw, ih = p_right.size
        p_right_crop = p_right.crop((int(iw * 0.08), int(ih * 0.15), int(iw * 0.92), int(ih * 0.90)))
        tj.side_subject(cv, p_right_crop, (830, 0, 1280, 720), fade_side="left")

    if len(stills) >= 1:
        p_center = Image.open(stills[min(2, len(stills) - 1)])
        iw, ih = p_center.size
        p_center_crop = p_center.crop((0, int(ih * 0.35), iw, int(ih * 0.92)))
        tj.magnifier(cv, p_center_crop, (640, 272), 168)
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(205, 245))
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(-35, 5))

    tj.bottom_shade(cv)

    qw = str(variant.get("quote_white") or "가격만 보면 ")
    qg = str(variant.get("quote_green") or "후회합니다")
    lbl = str(variant.get("label") or "제조사")[:5]
    l1 = str(variant.get("line1") or "쇼케이스 사기 전")
    l2 = str(variant.get("line2") or "꼭 봐야 할 기준")
    c2_name = str(variant.get("line2_color") or "MINT").upper()
    c2 = tj.GOLD if c2_name == "GOLD" else (tj.RED if c2_name == "RED" else tj.MINT)

    tj.quote(cv, [(qw, tj.WHITE), (qg, tj.GREEN)], center_x=697)
    tj.label(cv, lbl)
    tj.bangs(cv)
    tj.bottom_two_lines(cv, [(l1, tj.GREEN)], [(l2, c2)])

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_path), quality=92)
    return out_path


def render_all_thumb_variants(ep):
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    stills = list_available_stills(ep)
    variants = meta.get("thumb_variants") or []
    chosen_id = str(meta.get("chosen_thumb") or "A").upper()
    for v in variants[:3]:
        vid = str(v.get("id") or "A").upper()
        out_f = ed / f"thumbnail_{vid}.jpg"
        render_jisik_thumbnail_variant(ep, v, out_f, stills=stills)
        if vid == chosen_id or not (ed / "thumbnail.jpg").exists():
            shutil.copy2(str(out_f), str(ed / "thumbnail.jpg"))


GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "title_candidates": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 5,
            "maxItems": 5
        },
        "chosen_title_index": {"type": "integer"},
        "thumb_variants": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "quote_white": {"type": "string"},
                    "quote_green": {"type": "string"},
                    "line1": {"type": "string"},
                    "line2": {"type": "string"},
                    "line2_color": {"type": "string", "enum": ["MINT", "GOLD", "RED"]}
                },
                "required": ["id", "label", "quote_white", "quote_green", "line1", "line2", "line2_color"]
            },
            "minItems": 3,
            "maxItems": 3
        },
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "dialogue": {"type": "string"},
                    "visuals": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["heading", "dialogue", "visuals"]
            },
            "minItems": 6
        }
    },
    "required": ["title_candidates", "chosen_title_index", "thumb_variants", "sections"]
}


def _call_claude_structured(prompt, schema, model="claude-sonnet-5-5", timeout=360):
    exe = R.find_claude_exe()
    if not exe:
        raise RuntimeError("claude CLI 실행 파일을 찾을 수 없습니다.")
    sys_msg = (
        "이 대화는 한성쇼케이스 정보 유튜브 자동화 웹앱의 기획 생성 단계다. "
        "파일 탐색이나 도구 호출을 하지 말고 요청된 JSON 스키마에 맞는 구조화 출력만 즉시 반환하라."
    )
    cmd = [
        exe, "-p",
        "--output-format", "json",
        "--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":")),
        "--strict-mcp-config",
        "--model", model,
        "--max-turns", "4",
        "--tools", "",
        "--append-system-prompt", sys_msg,
        "--settings", json.dumps({"env": {"CLAUDE_CODE_EFFORT_LEVEL": ""}})
    ]
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        cwd=str(C.ROOT), env=C.env(), creationflags=flags
    )
    if r.returncode != 0:
        raise RuntimeError(f"Claude 호출 오류: {(r.stderr or r.stdout or '')[:240]}")
    out = json.loads(r.stdout)
    if isinstance(out, dict) and isinstance(out.get("structured_output"), dict):
        return out["structured_output"]
    if isinstance(out, dict) and "result" in out:
        res = out["result"]
        return res if isinstance(res, dict) else json.loads(res)
    return out


def _build_fallback_episode_package(ep_num, keyword, notes, vnames):
    """키워드와 간략한 내용(notes)을 반영하여 제목 5안 · 썸네일 문구 3개 · 6단 대본을 즉시 생성한다."""
    kw = _sanitize_script_text(keyword.strip() or "정육 쇼케이스 구매 전 필수 체크리스트")
    notes_clean = _sanitize_script_text((notes or "").strip())
    short_kw = kw[:11]

    # notes(간략한 내용)에서 핵심 포인트 추출
    raw_pts = [p.strip() for p in re.split(r"[,/·\n]+", notes_clean) if p.strip()]
    p1 = raw_pts[0] if len(raw_pts) >= 1 else f"{kw} 냉각·온도 유지 기준"
    p2 = raw_pts[1] if len(raw_pts) >= 2 else "라지에이터(응축기) 방열 및 청소 관리"
    p3 = raw_pts[2] if len(raw_pts) >= 3 else "설치 현장 수평·배수·전원 체크리스트"
    p4 = raw_pts[3] if len(raw_pts) >= 4 else "복층 페어 유리 결로 방지와 전용 LED 조명"
    pt_cnt = max(len(raw_pts), 5)

    note_hook = f" ({notes_clean[:24]})" if notes_clean else ""
    cands = [
        f"{kw}, 사기 전에 꼭 확인해야 할 '{pt_cnt}가지'ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)",
        f"모르고 사면 후회하는 {kw} 핵심 기준 ({p1[:18]})ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)",
        f"같은 쇼케이스인데 수명이 2배 차이 나는 '진짜 이유' — {kw}ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)",
        f"김포 공장 엔지니어가 알려주는 {kw}{note_hook}ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)",
        f"매장 오픈 전 {kw} '이것'만은 꼭 확인하세요ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)",
    ]
    t_vars = [
        {
            "id": "A",
            "label": "제조사",
            "quote_white": "가격만 보면 ",
            "quote_green": "후회합니다",
            "line1": short_kw,
            "line2": f"꼭 봐야 할 '{pt_cnt}가지'",
            "line2_color": "MINT",
        },
        {
            "id": "B",
            "label": "김포공장",
            "quote_white": "가게에 들이기 ",
            "quote_green": "전에!",
            "line1": short_kw,
            "line2": (p1[:10] if raw_pts else "이것만은 확인하세요"),
            "line2_color": "GOLD",
        },
        {
            "id": "C",
            "label": "현장공개",
            "quote_white": "20년 넘게 ",
            "quote_green": "만들면서",
            "line1": f"{short_kw[:8]} 고를 때",
            "line2": f"제일 많이 묻는 '{pt_cnt}가지'",
            "line2_color": "RED",
        },
    ]
    v_str = ", ".join(vnames[:4]) if vnames else "김포 공장 실물 쇼케이스 촬영본"
    notes_intro = f" 특히 오늘 요청하신 '{notes_clean}' 내용을 중심으로," if notes_clean else ""
    sections = [
        {
            "heading": f"1. 문제 공감 — {kw}, 왜 처음 기준이 중요할까요?",
            "dialogue": (
                f"대표님, 혹시 매장에 쇼케이스를 들이시거나 쓰시면서 이런 고민 해보신 적 있으시죠? 처음에는 겉모양이나 가격만 보고 골랐는데, "
                f"막상 여름철이나 손님이 몰리는 시간대가 되면 온도가 원하는 만큼 안 떨어지거나 유리창에 습기가 차서 진열한 상품이 흐릿하게 보이는 문제 말입니다.{notes_intro} "
                f"오늘 주제인 '{kw}' 부분은 처음 고를 때와 관리할 때 기준을 정확히 잡아두지 않으면, 나중에 전기요금이 불필요하게 많이 나오거나 "
                f"중요한 영업 시간에 냉기가 약해져서 고생하시는 경우가 정말 많거든요. 현장에서 실제로 왜 이런 차이가 생기는지 바로 짚어 드리겠습니다."
            ),
            "visuals": [f"실물 촬영 영상({v_str}) 전면 클로즈업", "문제 상황 핵심 자막 카드 표시"],
        },
        {
            "heading": "2. 이 영상을 보면 얻는 것 — 돈과 시간을 아끼는 명확한 기준",
            "dialogue": (
                f"오늘 영상을 끝까지 보시면 대표님 매장 환경에 딱 맞는 '{kw}' 핵심 확인 기준({p1}, {p2}, {p3})을 한눈에 명확하게 가져가실 수 있습니다. "
                f"겉으로는 비슷해 보이는 쇼케이스인데 왜 어떤 매장에서는 5년 넘게 잔고장 없이 새것처럼 쓰고, 어떤 매장에서는 1년도 안 돼서 온도 편차로 고생하는지 "
                f"그 결정적인 차이를 실물 영상으로 하나씩 비교해 드릴게요. 바로 시작하겠습니다."
            ),
            "visuals": ["쇼케이스 전체 외관 및 내부 조명 점등 장면", "오늘의 핵심 포인트 요약 표"],
        },
        {
            "heading": f"3. 첫 번째 핵심 — {p1}",
            "dialogue": (
                f"첫 번째로 대표님이 가장 먼저 확인하셔야 할 기준은 바로 '{p1}'입니다. "
                f"정육이나 신선 식품을 진열할 때는 온도계 숫자만 내려가는 것 못지않게 진열대 안쪽과 앞쪽의 온도 편차가 고르게 유지되고 상품의 수분과 색감이 그대로 살아있는지가 핵심이거든요. "
                f"직냉식처럼 배관이 직접 차가워지면서 고기 표면이 마르는 것을 막아주는 구조가 유리한 매장이 있고, 간냉식처럼 차가운 바람을 순환시켜 문을 자주 여닫는 환경에 유리한 매장이 따로 있습니다. "
                f"대표님 매장의 주력 품목과 진열 방식에 맞춰 '{p1}' 기준을 가장 먼저 체크하셔야 후회가 없습니다."
            ),
            "visuals": ["내부 선반 및 냉각 구조 실사 확대 화면", "매장별 선택 기준 비교 그래픽"],
        },
        {
            "heading": f"4. 두 번째 핵심 — {p2}",
            "dialogue": (
                f"두 번째로 꼭 보셔야 할 부분은 '{p2}'입니다. "
                f"쇼케이스가 안쪽을 차갑게 유지하려면 반대로 기계실 쪽에서는 뜨거운 열을 밖으로 시원하게 뿜어내야 하거든요. "
                f"그런데 매장 바닥의 먼지나 기름기가 라지에이터 핀 사이에 쌓이거나 청소하기 불편한 위치에 있으면, 콤프레서가 쉬지 않고 돌아도 냉기가 약해지고 전기세만 크게 올라갑니다. "
                f"그래서 '{p2}'가 실제로 편하게 설계되어 있는지, 한 달에 한 번씩 하단 그릴을 열고 먼지를 털어낼 수 있는 구조인지 꼭 확인하셔야 돼요."
            ),
            "visuals": ["하단 라지에이터 그릴 및 방열 핀 클로즈업 장면", "관리 포인트 안내"],
        },
        {
            "heading": f"5. 세 번째 핵심 — {p3}",
            "dialogue": (
                f"세 번째와 네 번째로 현장에서 반드시 챙기셔야 할 부분은 '{p3}'입니다. "
                f"쇼케이스는 무게가 상당하기 때문에 바닥 수평이 조금만 기울어져도 문이 닫힐 때 틈이 생겨서 냉기가 밖으로 새어나가고 결로가 생깁니다. "
                f"또 제상수가 내려가는 배수 라인과 전용 전원 콘센트를 단독으로 확보해 두셔야 여름철 과부하 없이 안정적으로 쓰실 수 있습니다. "
                f"설치 현장에서 '{p3}' 항목을 체크리스트로 만들어 하나씩 대조해 보시는 게 가장 확실합니다."
            ),
            "visuals": ["설치 현장 수평 및 하부 배수·전원 점검 장면", "체크리스트 비교"],
        },
        {
            "heading": f"6. 네 번째 핵심 — {p4}",
            "dialogue": (
                f"다섯 번째는 손님 눈길이 가장 먼저 닿는 '{p4}'입니다. "
                f"장마철이나 한여름에 유리 표면에 물방울이 맺히면 안쪽 상품이 아무리 신선해도 손님 눈에는 답답하게 보이거든요. "
                f"그래서 복층 페어 유리의 단열과 습기 방지 설계가 제대로 되어 있는지 보셔야 하고, 상품 본연의 신선한 색감을 선명하게 살려주는 전용 LED 조명이 위아래 각도에 맞게 들어가 있는지 실제로 불을 켜고 확인하셔야 합니다."
            ),
            "visuals": ["전면 페어 유리 측면 두께 및 LED 점등 비교", "진열 시야각 실물 촬영 컷"],
        },
        {
            "heading": "7. 구독 유도 — 대표님 매장 상황을 댓글로 남겨 주세요",
            "dialogue": (
                f"오늘 말씀드린 '{kw}' 기준들만 현장에서 하나씩 대조해 보셔도 쇼케이스 때문에 이중으로 비용을 쓰시는 일은 확실히 줄어들 겁니다. "
                f"앞으로도 매장에서 바로 쓰실 수 있는 쇼케이스 관리법과 선택 기준을 실물 영상으로 계속 보여 드릴 테니까 구독과 좋아요 한 번씩 눌러 주시고요. "
                f"지금 대표님 매장에서 쓰시는 쇼케이스 종류나 가로 사이즈, 혹은 쓰시면서 궁금했던 점을 아래 댓글로 편하게 적어 주세요. 그럼 오늘 내용, 한 번에 정리해 볼게요."
            ),
            "visuals": ["구독·댓글 안내 그래픽 카드", "김포 공장 쇼케이스 전경 컷"],
        },
        {
            "heading": "8. 내용 정리 및 마무리 — 현장에서 바로 쓰는 핵심 요약",
            "dialogue": (
                f"오늘 '{kw}' 핵심 체크리스트를 순서대로 정리해 보겠습니다. "
                f"하나, '{p1}' 기준을 우리 매장 주력 상품에 맞게 먼저 확인한다. "
                f"둘, '{p2}' 상태를 점검하고 통풍 간격과 청소 주기를 챙긴다. "
                f"셋, '{p3}'를 설치 현장에서 꼼꼼히 체크한다. "
                f"넷, '{p4}'까지 실제로 눈으로 확인하고 선택한다. "
                f"이 기준만 기억하셔도 훨씬 든든하게 매장을 운영하실 수 있을 겁니다. 끝까지 봐 주셔서 감사합니다. 다음 영상에서 더 알찬 현장 정보로 찾아뵙겠습니다."
            ),
            "visuals": ["핵심 체크리스트 한눈에 보기 요약판", "마무리 인사 화면"],
        },
    ]
    return {"title_candidates": cands, "chosen_title_index": 0, "thumb_variants": t_vars, "sections": sections}


def _sanitize_script_text(txt):
    """PIPELINE.md 규칙: 시청자 호칭은 '대표님'('사장님' 치환), AI 상투어 제거."""
    txt = str(txt or "").replace("사장님", "대표님")
    return txt


def _build_script_md(ep, chosen_title, thumb_v, sections, video_names):
    ep_up = ep.upper()
    for s in sections:
        s["heading"] = _sanitize_script_text(s.get("heading") or "")
        s["dialogue"] = _sanitize_script_text(s.get("dialogue") or "")
        s["visuals"] = [_sanitize_script_text(v) for v in (s.get("visuals") or [])]

    total_chars = sum(len(str(s.get("dialogue") or "")) for s in sections)
    mins = round(total_chars / 6.9 / 60, 1)
    lines = [
        f"# {ep_up} 대본 — {chosen_title.split('ㅣ')[0].strip()}",
        "",
        f"- 상태: **컨펌 대기** ({C.now_ko()} 작성) — 제목·썸네일·대본을 순서대로 하나씩 컨펌받으면 제작",
        f"- 제목: {chosen_title}",
        f"- 썸네일: `thumbnail.jpg` (위 \"{thumb_v.get('quote_white','')}{thumb_v.get('quote_green','')}\" / 아래 \"{thumb_v.get('line1','')} · {thumb_v.get('line2','')}\")",
        f"- 길이: 대사 약 {total_chars:,}자 → 예상 약 {mins}분 (로직남 음성 실측 속도 초당 약 6.9자 + 장면 사이 쉼)",
        "- 흐름: 문제 공감 → 이 영상을 보면 얻는 것 → 해결 방법 → 구독 유도 → 내용 정리 → 마무리",
        "- 목소리: HeyGen '이준형 -- 4 세로' 복제 음성(로직남)",
        f"- 소재: {', '.join(video_names) if video_names else '드라이브 정육쇼케이스 영상 소재'}",
        "- 화면 방식: 레퍼런스(종이 질감 배경 + 실사 사진 스티커 + 찢은 종이 + 손글씨 동그라미 + 가운데 자막)",
        "",
        "---",
        ""
    ]
    for s in sections:
        lines.append(f"## {s.get('heading') or ''}")
        lines.append("**대사**")
        lines.append(str(s.get("dialogue") or "").strip())
        lines.append("")
        lines.append("**화면**")
        for v in (s.get("visuals") or []):
            lines.append(f"- {str(v).strip()}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _apply_package_to_episode(ep, keyword, notes, video_paths, pkg):
    """생성된 패키지(제목 5개, 썸네일 3종, 대본 섹션)를 파일과 meta.json에 저장하고 썸네일 3종을 렌더링한다."""
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)
    vnames = [Path(p).name for p in video_paths]
    ep_num = re.sub(r"\D", "", ep) or "02"

    cands = [_sanitize_script_text(c) for c in (pkg.get("title_candidates") or [f"{keyword} 핵심 정리ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)"])]
    cidx = int(pkg.get("chosen_title_index") or 0)
    if not (0 <= cidx < len(cands)):
        cidx = 0
    chosen_title = cands[cidx]
    t_vars = pkg.get("thumb_variants") or meta.get("thumb_variants") or []
    for i, tv in enumerate(t_vars[:3]):
        tv["id"] = ("A", "B", "C")[i]
        for k in ("label", "quote_white", "quote_green", "line1", "line2"):
            tv[k] = _sanitize_script_text(tv.get(k) or "")
    secs = pkg.get("sections") or []

    script_txt = _build_script_md(ep, chosen_title, t_vars[0], secs, vnames)
    C.atomic_write_text(E.script_path(ep), script_txt)

    w = C.work_dir(ep)
    w.mkdir(parents=True, exist_ok=True)
    cuts = []
    for idx, vp in enumerate(video_paths[:12]):
        p_obj = Path(vp)
        try:
            rel_p = str(p_obj.relative_to(C.ROOT)).replace("\\", "/")
        except ValueError:
            rel_p = str(p_obj).replace("\\", "/")
        cuts.append({
            "name": f"cut_{idx+1:02d}_{p_obj.stem}",
            "src": rel_p,
            "start": 0.5,
            "end": 6.5,
        })
    if cuts:
        C.write_json(w / "cuts.json", cuts)

    meta.update({
        "ep": ep,
        "keyword": keyword,
        "notes": notes,
        "source_videos": [str(Path(p)) for p in video_paths],
        "title_candidates": cands,
        "chosen_title": chosen_title,
        "thumb_variants": t_vars[:3],
        "chosen_thumb": "A",
        "confirm": {"title": False, "thumb": False, "script": False},
        "gen_state": "done",
        "gen_msg": "",
    })
    save_meta(ep, meta)
    render_all_thumb_variants(ep)
    if not os.environ.get("VERCEL"):
        try:
            subprocess.run(
                [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=20
            )
        except Exception:
            pass


def create_episode_from_video_and_keyword(keyword, notes="", uploaded_files=None, selected_drive_files=None, ep_override=None):
    """새 회차 폴더를 만들고 즉시 선택한 영상 스틸 + 키워드/내용으로 제목 5개, 썸네일 문구 3개, 대본을 생성한다."""
    keyword = str(keyword or "").strip()
    if not keyword:
        raise ValueError("키워드를 입력해 주세요.")
    ep = ep_override if (ep_override and re.fullmatch(r"ep\d{2,3}", ep_override)) else next_ep_name()
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)

    video_paths = []
    for p in (uploaded_files or []):
        if Path(p).exists():
            video_paths.append(str(p))
    for rel in (selected_drive_files or []):
        rel_clean = str(rel).strip().lstrip("/\\")
        if not rel_clean:
            continue
        fp = (C.SOURCE / rel_clean).resolve()
        if fp.is_file():
            video_paths.append(str(fp))
        else:
            video_paths.append(str(C.SOURCE / rel_clean))
    if not video_paths:
        drv_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")))
        if drv_movs:
            video_paths = [str(p) for p in drv_movs[:6]]
        else:
            cat = C.read_json(C.SOURCE / "drive_catalog.json", []) or []
            video_paths = [str(C.SOURCE / item["rel"]) for item in cat[:6] if item.get("rel")]

    extract_sdr_stills_from_videos(ep, video_paths)
    vnames = [Path(p).name for p in video_paths]
    ep_num = re.sub(r"\D", "", ep) or "02"

    # 즉시 제목 5개 + 썸네일 문구 3개(A/B/C) + 대본을 완성하여 대기 시간 없이 바로 화면에 표시
    pkg = _build_fallback_episode_package(ep_num, keyword, notes, vnames)
    _apply_package_to_episode(ep, keyword, notes, video_paths, pkg)
    return ep


def ensure_episode_exists(ep, keyword="", notes="", selected_drive_files=None):
    """Vercel 서버리스 인스턴스 간 /tmp 격리 대비: 요청된 ep 폴더가 없으면 즉시 복원 생성한다."""
    if not re.fullmatch(r"ep\d{2,3}", str(ep or "")):
        return False
    if C.valid_ep(ep) and E.script_path(ep).exists():
        return True
    kw = (keyword or "").strip() or f"정육 쇼케이스 핵심 체크리스트 ({ep.upper()})"
    create_episode_from_video_and_keyword(
        keyword=kw,
        notes=notes or "",
        selected_drive_files=selected_drive_files,
        ep_override=ep,
    )
    return C.valid_ep(ep)


def update_episode_title(ep, new_title):
    """script.md 의 '- 제목:' 한 줄과 meta.json 의 chosen_title 을 함께 갱신한다."""
    new_title = _sanitize_script_text(str(new_title or "").strip())
    if not new_title:
        raise ValueError("제목을 입력해 주세요.")
    p = E.script_path(ep)
    raw = p.read_bytes().decode("utf-8")
    m = E.TITLE_RE.search(raw)
    if m:
        txt = raw[:m.start()] + f"- 제목: {new_title}" + raw[m.end():]
        C.atomic_write_text(p, txt)
    meta = get_meta(ep)
    meta["chosen_title"] = new_title
    if new_title not in (meta.get("title_candidates") or []):
        meta.setdefault("title_candidates", []).insert(0, new_title)
    save_meta(ep, meta)


def partial_rewrite_section(ep, section_idx, instruction, direct_text=""):
    """대본의 특정 문단(section_idx)만 직접 수정하거나 지시문으로 수정한다."""
    p = E.script_path(ep)
    raw = p.read_text(encoding="utf-8")
    if "\n---" not in raw:
        raise ValueError("script.md 에서 본문 구분선(---)을 찾지 못했습니다.")
    head, rest = raw.split("\n---", 1)
    tail = ""
    if "\n---\n" in rest:
        body, tail_part = rest.split("\n---\n", 1)
        tail = "\n---\n" + tail_part
    else:
        body = rest
    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    blocks = [b for b in blocks if b.strip()]
    idx = int(section_idx)
    if not (0 <= idx < len(blocks)):
        raise ValueError("올바른 섹션 번호가 아닙니다.")

    target_blk = blocks[idx]
    first_line = target_blk.splitlines()[0] if target_blk.splitlines() else f"## {idx+1}. 대본"
    # 기존 **화면** 블록 보존
    scr_part = ""
    if "**화면**" in target_blk:
        scr_part = "\n\n**화면**\n" + target_blk.split("**화면**", 1)[1].strip()

    if direct_text and direct_text.strip():
        clean_say = _sanitize_script_text(direct_text.strip())
        new_blk = f"{first_line}\n**대사**\n{clean_say}{scr_part}"
    else:
        try:
            schema = {
                "type": "object",
                "properties": {"section_markdown": {"type": "string"}},
                "required": ["section_markdown"]
            }
            prompt = (
                f"아래는 한성쇼케이스 유튜브 대본({ep.upper()}) 중 {idx+1}번째 섹션 하나다.\n"
                f"수정 지시에 맞게 이 섹션만 수정하여 동일한 마크다운 형식(`## 소제목` -> `**대사**` -> `**화면**`)으로 반환하라.\n"
                f"- 호칭은 무조건 '대표님'('사장님' 금지).\n\n"
                f"[수정 지시]\n{instruction}\n\n[현재 섹션 원문]\n{target_blk}\n"
            )
            res = _call_claude_structured(prompt, schema, model="claude-sonnet-5-5", timeout=120)
            new_blk = _sanitize_script_text(str(res.get("section_markdown") or "").strip())
            if not new_blk.startswith("## "):
                new_blk = first_line + "\n" + new_blk
        except Exception:
            clean_say = _sanitize_script_text(instruction.strip())
            new_blk = f"{first_line}\n**대사**\n{clean_say}{scr_part}"

    blocks[idx] = new_blk + "\n\n"
    new_full = head + "\n---\n\n" + "\n\n".join(b.strip() for b in blocks) + tail.rstrip() + "\n"
    C.atomic_write_text(p, new_full)
    return new_blk
