# -*- coding: utf-8 -*-
"""종이 콜라주 스톱모션 화면 엔진 (레퍼런스 https://www.threads.com/@thedalbee/post/DbfwnUGiBxx).

장면 = 자막 3~4줄 = 배경색 1개(크림 <-> 올리브 교차) = 컷아웃 1~3개 누적.
자막 한 줄이 시작할 때마다 새 요소 1개, 장면 끝은 마른붓 와이프, 섹션 끝은 대형 핵심어 정리 장면.
PIL 프레임(12fps 상태, 초당 6회 boil)을 ffmpeg 에 바로 흘려 넣고, 실물 영상은 사진 스티커 창에 얹는다.
화면 글자는 자막(8단계)과 대형 핵심어뿐이며 숫자·상호·전화번호는 그리지 않는다.
"""
import io
import json
import math
import random
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import common as C

_TOOLS = str(C.ROOT / "tools")
if _TOOLS not in sys.path:
    sys.path.append(_TOOLS)
import collage as K  # noqa: E402  (tools/collage.py: 종이결·찢은 종이·스티커)

W, H = 1920, 1080
STATE_FPS = 12          # 느리면 6 으로 내린다
BOIL_FPS = 6
NOWIN = 0x08000000 if sys.platform == "win32" else 0

CREAM = (240, 234, 214)
OLIVE = (63, 80, 37)
OLIVE_DOT = (44, 58, 26)
CORAL = (232, 80, 58)
TEAL = (108, 135, 124)
BLUE = (91, 134, 160)
YELLOW = (242, 210, 31)
INK = (21, 21, 21)
NAVY = (31, 58, 74)
PAPER_WHITE = (250, 247, 240)

ENTER_ALPHA = (0.78, 1.0, 1.0, 1.0)
ENTER_SCALE = (0.94, 1.0, 1.0, 1.0)
CIRCLE_FRAC = (0.22, 0.48, 0.74, 0.92, 1.0)
WIPE_FRAC = (0.25, 0.55, 0.85, 1.0)
WIPE_SEC = 0.34

# (키, 자막 낱말 정규식, 사진 검색어, 대형 핵심어). 장비군이 달라도 같은 사전을 쓰고 낱말은 뒤에 추가만 한다.
LEXICON = [
    ("money", r"만\s?원|가격|비용|돈|지출|전기세|요금", "stack of coins white background", "가격"),
    ("ruler", r"사이즈|규격|밀리|센티|줄자|폭|길이|자짜리", "tape measure isolated white background", "규격"),
    ("thermo", r"온도|냉기|성에|차갑|시원", "thermometer isolated white background", "온도"),
    ("plug", r"전기|콘센트|소비전력|전원", "power plug white background", "전기"),
    ("meat", r"고기|정육|한우|삼겹|소고기|돼지", "raw steak on white background", "정육"),
    ("contract", r"계약|도장|견적|서류|보증", "clipboard white background", "계약"),
    ("phone", r"전화|업체|업자|상담|문의", "vintage telephone white background", "업체"),
    ("door", r"문 폭|반입|동선|출입", "wooden door isolated white background", "동선"),
    ("calendar", r"년|기간|개월|오래|수명", "desk calendar white background", "수명"),
    ("tools", r"수리|고장|교체|공사|설치|목공", "wrench white background", "설치"),
    ("light", r"조명|엘이디|LED|불빛", "light bulb white background", "조명"),
    ("glass", r"유리|결로|김 서", "glass pane isolated", "유리"),
]
LEX_BY_KEY = {k: (rx, q, ko) for k, rx, q, ko in LEXICON}

HERO_SLOTS = [(920, 445, 820, 590), (1505, 690, 460, 340), (415, 690, 460, 340)]
ROW_SLOTS = [(400, 495, 600, 470), (960, 500, 500, 480), (1520, 495, 480, 470)]
VIDEO_PORT = {"win": (240, 145, 490, 650), "slots": [(1160, 405, 580, 440), (1530, 710, 360, 280)]}
VIDEO_LAND = {"win": (140, 165, 1040, 585), "slots": [(1530, 520, 480, 480)]}
SUM_SLOTS = [(400, 520, 580, 430), (960, 535, 480, 440), (1520, 520, 460, 430)]
TYPO_BIG_BOX = (48, 108, 1872, 620)
TYPO_SUB_SLOT = (960, 815, 1180, 128)


# 일반 장면(전용 도해 외)에서도 자막 발화에 맞춰 즉각 설명을 돕는 핵심 키워드·수치 매칭 사전
CALLOUT_RULES = [
    (r"350만|550만", "350만 vs 550만", CORAL, PAPER_WHITE),
    (r"백만\s*원|100만\s*원", "100만 원 이상 차이!", YELLOW, INK),
    (r"자기\s*기계.*좋", '"우리 기계가 좋아요"', PAPER_WHITE, INK),
    (r"네\s*가지|4가지", "계약 전 필수 기준 4가지", YELLOW, INK),
    (r"장마철|한여름|폭염|7.*8월", "한여름 폭염 고장 주의!", CORAL, PAPER_WHITE),
    (r"반찬.*버리|통째로\s*버리|전량\s*폐기", "진열 반찬 전량 손실!", CORAL, PAPER_WHITE),
    (r"롤스크린|덮개", "마감 후 롤스크린 덮개", BLUE, PAPER_WHITE),
    (r"차단기|전기\s*소모|전기요금", "전기요금·차단기 용량 ↑", CORAL, PAPER_WHITE),
    (r"2도|5도|냉장\s*온도", "2°C ~ 5°C 신선 유지 ✓", TEAL, PAPER_WHITE),
    (r"목공|인테리어\s*벽", "목공 전 사이즈 확정 ✓", YELLOW, INK),
    (r"주문\s*제작", "주문제작비 +100만 원!", CORAL, PAPER_WHITE),
    (r"통유리|사다리차|반입", "통유리 분해·사다리차 주의!", CORAL, PAPER_WHITE),
    (r"단별\s*LED|아랫단|그늘|선반\s*아래", "선반별 LED 필수 (그늘 X)", YELLOW, INK),
    (r"김치|나물|조림|무생채", "나물·김치 본연의 색감 ✓", TEAL, PAPER_WHITE),
    (r"밀키트|샐러드|포장", "밀키트·샐러드 → 시원한 빛", BLUE, PAPER_WHITE),
    (r"전[·,\s]|튀김|구이|족발", "전·튀김·구이 → 노릇한 빛", CORAL, PAPER_WHITE),
    (r"배수|증발\s*접시|물\s*빠지", "배수관 vs 자동 증발접시", BLUE, PAPER_WHITE),
    (r"30.*70만|70만\s*원", "배관 공사비 30~70만 원", YELLOW, INK),
    (r"1년\s*무상|콤프레셔|보증", "1년 무상 · 콤프레셔 보증", TEAL, PAPER_WHITE),
    (r"당일|다음\s*날|수리|출동|A/S", "폭염 시 당일 A/S 필수 ✓", YELLOW, INK),
    (r"구독|댓글|질문", "구독 · 궁금한 점 댓글로!", YELLOW, INK),
    (r"첫\s*오픈|성공|응원", "성공적인 반찬가게 오픈 ✓", TEAL, PAPER_WHITE),
    (r"견적|가격|비용|돈", "실제 안착 총액 기준 확인", YELLOW, INK),
    (r"조명|불빛|색온도|색감|빛", "반찬 색감 = 매출 직결!", YELLOW, INK),
    (r"온도|신선|냉기|식히", "신선도 지키는 냉각 설계", BLUE, PAPER_WHITE),
    (r"매장|가게|공간|자리|동선", "내 매장 환경에 딱 맞게 ✓", TEAL, PAPER_WHITE),
    (r"계약|기준|체크|확인|정리", "계약 전 필수 체크 ✓", YELLOW, INK),
]


def _extract_scene_callouts(lines, max_items=3):
    """장면 내 자막 줄들에서 발화 시각(j)에 딱 맞는 핵심 설명 키워드 콜아웃을 추출한다."""
    out, seen = [], set()
    for j, ln in enumerate(lines):
        txt = ln.get("text", "")
        for rx, lbl, fill_c, txt_c in CALLOUT_RULES:
            if lbl not in seen and re.search(rx, txt):
                seen.add(lbl)
                out.append({"j": j, "label": lbl, "fill": list(fill_c), "fg": list(txt_c)})
                break
        if len(out) >= max_items:
            break
    return out


def _detect_explain_mode(text):
    """자막 1줄의 문맥에 정확히 일치하는 전용 설명 도해 모드를 반환한다."""
    t = text or ""
    if re.search(r"오픈형.*미닫이|미닫이.*오픈형|내치형.*외치형|외치형.*내치형", t):
        return None
    if re.search(r"부가세|운송비|안착비|안착\s*인건비|최종\s*총액|총액으로", t):
        return "quote_stamps"
    if re.search(r"에어커튼|앞유리.*없|찬 바람 막|바람 막이 깨|오픈형은|오픈형으로", t):
        return "air_open"
    if re.search(r"단별\s*LED|아랫단|그늘|선반\s*아래|세로\s*LED", t):
        return "led_shadow"
    if re.search(r"주백색|4000", t):
        return "light_4000"
    if re.search(r"전구색|2700|3000", t):
        return "light_3000"
    if re.search(r"주광색|6000|6500", t):
        return "light_6500"
    if re.search(r"배수|증발\s*접시|물\s*빠지", t):
        return "drain"
    if re.search(r"폭염|7.*8월|고장.*반찬|1년\s*무상|콤프레셔|당일.*출동|수리망|호환\s*부품", t):
        return "summer_as"
    if re.search(r"내치형|더운 바람|뜨거운 열기|열기가\s*실내|실내가\s*덥", t) and not re.search(r"350만|550만|가격|견적", t):
        return "heat_in"
    if re.search(r"외치형|실외기|바깥으로\s*빼", t) and not re.search(r"350만|550만|가격|견적", t):
        return "heat_out"
    if re.search(r"미닫이는|앞문형\s*미닫이|보온병|유리문이|자동\s*닫힘|앞유리.*막", t):
        return "air_closed"
    if re.search(r"출입문\s*폭|문\s*폭|통유리|사다리차|반입|가로만\s*재", t):
        return "door_fit"
    if re.search(r"기성\s*규격|줄자|1200|1500|1800|2400|한\s*자가\s*약", t) and not re.search(r"350만|550만|견적|가격", t):
        return "ruler_dim"
    return None


EXPLAIN_CARD_FILES = {
    "air_open": "exp_air_open.png",
    "air_closed": "exp_air_closed.png",
    "door_fit": "exp_door_fit.png",
    "light_6500": "exp_light_compare.png",
    "light_4000": "exp_light_compare.png",
    "light_3000": "exp_light_compare.png",
    "led_shadow": "exp_led_shadow.png",
    "heat_in": "exp_heat_inout.png",
    "heat_out": "exp_heat_inout.png",
    "drain": "exp_drain_compare.png",
    "summer_as": "exp_summer_as.png",
}


def _preferred_key_for_explain(mode, show_ids, lex_ok):
    """설명 모션에 가장 어울리는 주연 오브젝트(오픈형/미닫이/견적서 등)를 고른다."""
    def find_show(substr):
        for s in show_ids:
            if substr in s:
                return s
        return show_ids[0] if show_ids else None

    if mode in ("air_open", "light_6500"):
        return find_show("open")
    if mode in ("air_closed", "light_4000", "light_3000", "heat_in", "heat_out", "ruler_dim"):
        return find_show("sliding")
    if mode == "quote_stamps":
        if "contract" in lex_ok:
            return "lex:contract"
    return None


def _secondary_key_for_explain(mode, used, show_ids, lex_ok):
    """설명 모션의 보조 오브젝트(예: 외치형->실외기, 규격->줄자)를 고른다."""
    if mode == "heat_out" and "plug" in lex_ok and "lex:plug" not in used:
        return "lex:plug"
    if mode == "ruler_dim" and "ruler" in lex_ok and "lex:ruler" not in used:
        return "lex:ruler"
    if mode in ("air_open", "air_closed") and "thermo" in lex_ok and "lex:thermo" not in used:
        return "lex:thermo"
    return None


def lex_match(text):
    for k, rx, _q, _ko in LEXICON:
        if re.search(rx, text or ""):
            return k
    return None


def _snap(t):
    return math.floor(t * STATE_FPS + 1e-6) / STATE_FPS


def _run(cmd, **kw):
    subprocess.run(cmd, check=True, env=C.env(), creationflags=NOWIN, **kw)


def media_duration(p):
    r = subprocess.run([C.ffmpeg(), "-hide_banner", "-i", str(p)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NOWIN, env=C.env())
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def grab_frame(video, t, vf=None):
    cmd = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video),
           "-frames:v", "1"]
    if vf:
        cmd += ["-vf", vf]
    cmd += ["-f", "image2pipe", "-vcodec", "png", "-"]
    r = subprocess.run(cmd, capture_output=True, env=C.env(), creationflags=NOWIN)
    if r.returncode != 0 or not r.stdout:
        return None
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


# ───────────────────────── 대본 → 장면 명세 ─────────────────────────

def parse_srt(path):
    out = []
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    for blk in re.split(r"\r?\n\r?\n+", raw.strip()):
        lines = [x.strip() for x in blk.splitlines() if x.strip()]
        i = next((n for n, x in enumerate(lines) if "-->" in x), -1)
        if i < 0 or i + 1 >= len(lines):
            continue
        ts = []
        for s in lines[i].split("-->"):
            h, m, sec = s.strip().replace(",", ".").split(":")
            ts.append(int(h) * 3600 + int(m) * 60 + float(sec))
        out.append({"start": ts[0], "end": ts[1], "text": " ".join(lines[i + 1:])})
    return out


def section_captions(captions, start, seg_dur):
    """섹션 구간의 자막을 섹션 시작 기준 초로 바꾼다."""
    return [{"start": max(0.0, c["start"] - start), "end": c["end"] - start, "text": c["text"]}
            for c in captions if start - 0.05 <= c["start"] < start + seg_dur - 0.05]


def group_scenes(caps, seg_dur):
    """자막 4줄 묶음(4~9초, 마지막 장면만 12초까지). 반환 [(첫 줄, 끝 줄+1, t0, t1)]."""
    n = len(caps)
    if n == 0:
        return [(0, 0, 0.0, seg_dur)]

    def at(i):
        if i <= 0:
            return 0.0
        return _snap(caps[i]["start"]) if i < n else seg_dur

    groups, i = [], 0
    while i < n:
        j = min(n, i + 4)
        while j < n and at(j) - at(i) < 4.0:
            j += 1
        while j - i > 1 and at(j) - at(i) > 9.0:
            j -= 1
        # 화제 전환점(예: 오픈형->미닫이, 예고->오픈형, 주광색->주백색)이 4초 이후에 있으면 그 자막 시작 시각에 정확히 컷 분할
        first_topic = _detect_explain_mode(caps[i]["text"])
        for k in range(i + 1, j):
            tk = _detect_explain_mode(caps[k]["text"])
            is_pivot = bool(re.search(r"반대로|첫\s*번째로|두\s*번째로|세\s*번째로|편의점처럼", caps[k]["text"]))
            if ((tk and tk != first_topic) or is_pivot) and at(k) - at(i) >= 4.0:
                j = k
                break
        groups.append([i, j])
        i = j
    # 짧은 장면은 이웃과 합치거나 줄을 나눠 갖는다
    k = 0
    while k < len(groups) and len(groups) > 1:
        a, b = groups[k]
        last = k == len(groups) - 1
        if at(b) - at(a) >= 4.0 and not (last and b - a <= 2):
            k += 1
            continue
        p = k - 1 if k > 0 else 0
        s, e = groups[p][0], groups[p + 1][1]
        limit = 12.0 if p + 1 == len(groups) - 1 else 9.0
        if at(e) - at(s) <= limit:
            groups[p:p + 2] = [[s, e]]
            k = p
            continue
        cut = [c for c in range(s + 1, e) if 4.0 <= at(c) - at(s) <= 9.0 and 4.0 <= at(e) - at(c) <= limit]
        if cut:
            c = min(cut, key=lambda c: abs((at(c) - at(s)) - (at(e) - at(c))))
            groups[p:p + 2] = [[s, c], [c, e]]
        k += 1
    return [(a, b, at(a), at(b)) for a, b in groups]


def video_scene_indexes(n_scenes, broll_ratio):
    if broll_ratio == "only_graphic":
        return set()
    step = {"more_video": 2, "more_graphic": 4}.get(broll_ratio, 3)
    idx = {i for i in range(n_scenes - 1) if i % step == 1}
    if not idx:
        idx = {1} if n_scenes > 2 else {0}
    return idx


def _clean_heading(heading):
    s = re.sub(r"^\s*\d+\.\s*", "", heading or "")
    return re.sub(r"[①-⑳0-9]", "", s).strip()


# 대본 흐름의 표지 제목(제작용 말)은 화면에 그대로 쓰지 않는다. 값이 있으면 대형 핵심어, None 이면 자막 낱말로 정한다.
FLOW_LABELS = {"문제 공감": None, "이 영상을 보면 얻는 것": None, "구독 유도": "구독", "내용 정리": "정리", "마무리": "마무리"}


def typo_sub_text(heading, limit=14):
    if _clean_heading(heading) in FLOW_LABELS:
        return ""
    s = _clean_heading(heading)
    m = re.search(r"(\S+)\s+vs\s+([^\s,·]+)", s)
    if m and len(m.group(0)) <= limit + 2:
        return m.group(0)
    if len(s) <= limit:
        return s
    out = []
    for w in reversed(s.split()):
        if len(" ".join([w] + out)) > limit:
            break
        out.insert(0, w)
    return " ".join(out) or s.split()[-1][:limit]


def typo_big_text(heading, caps):
    cnt = {}
    for c in caps:
        for k, rx, _q, _ko in LEXICON:
            cnt[k] = cnt.get(k, 0) + len(re.findall(rx, c["text"]))
    best = max(cnt, key=cnt.get) if cnt else None
    head = _clean_heading(heading)
    if FLOW_LABELS.get(head):
        return FLOW_LABELS[head]
    if best and cnt[best] > 0:
        return LEX_BY_KEY[best][2]
    return (head.split() or ["정리"])[0][:4]


def build_scene_plan(ep, sec, st_item, captions, assets, seg_dur=None, scene_offset=0, is_last_section=False,
                     custom=None, broll_ratio="normal"):
    """한 섹션의 장면 명세. captions 는 section_captions() 결과, assets = {"lex": {키: 경로목록},
    "show": [{"id", "sec", "paths"}], "clips": [{"path", "portrait"}]}"""
    custom = custom or {}
    seg_dur = float(seg_dur if seg_dur is not None else st_item.get("duration_sec") or 10.0)
    sidx = int(sec.get("idx", 0))
    groups = group_scenes(captions, seg_dur)
    vids = video_scene_indexes(len(groups), broll_ratio) if assets.get("clips") else set()

    show = list(assets.get("show") or [])
    show_ids = [s["id"] for s in show if s.get("sec") == sidx] + [s["id"] for s in show if s.get("sec") != sidx]
    # 기본 대표 쇼케이스는 미닫이(sliding)를 우선 배치해 일반 반찬쇼케이스 대사에 오픈형이 오노출되지 않게 한다
    show_ids.sort(key=lambda x: (0 if "sliding" in x else 1))
    if not show_ids:
        show_ids = ["show:a", "show:b", "show:c", "show:d"]
    show_cur = [0]
    lex_ok = assets.get("lex") or {}
    used_count = {}
    last_key = [None]
    sticky_show = [show_ids[0] if show_ids else None]

    def pick(text, used, allow_open=False):
        t = text or ""
        if re.search(r"미닫이|앞문|유리문|보온병|2도|5도", t):
            for s in show_ids:
                if "sliding" in s and s not in used:
                    sticky_show[0] = s
                    return s
        if re.search(r"오픈형|에어커튼|앞유리.*없|롤스크린", t) and not re.search(r"미닫이|앞문", t):
            for s in show_ids:
                if "open" in s and s not in used:
                    sticky_show[0] = s
                    return s
        for k, rx, _q, _ko in LEXICON:
            if k in lex_ok and "lex:" + k not in used and re.search(rx, t):
                return "lex:" + k
        for n in range(len(show_ids)):
            cand = show_ids[(show_cur[0] + n) % len(show_ids)]
            if "open" in cand and not allow_open and ("sliding" in str(sticky_show[0])):
                continue
            if cand not in used:
                show_cur[0] += n + 1
                return cand
        return None

    scenes, clip_n, plain_n = [], 0, 0
    # 직전 섹션 마지막 컷아웃 승계
    last_key[0] = custom.get("_carry_key")
    for si, (a, b, t0, t1) in enumerate(groups):
        lines = captions[a:b]
        summary = si == len(groups) - 1 and len(groups) > 1
        if summary:
            kind = "summary"
        elif si in vids:
            kind = "video"
        else:
            kind = "hero" if plain_n % 2 == 0 else "row3"
            plain_n += 1
        bg = "cream" if (scene_offset + si) % 2 == 0 else "olive"
        events, used, video = [], set(), None

        def ev_t(j):
            return t0 if j == 0 else _snap(lines[j]["start"])

        def add(j, kind_, slot=None, key=None, target=None, t=None):
            e = {"t": ev_t(j) if t is None else t, "kind": kind_}
            if slot:
                e["slot"] = list(slot)
            if key:
                e["key"] = key
                used.add(key)
                used_count[key] = used_count.get(key, 0) + 1
                last_key[0] = key
            if target is not None:
                e["target"] = target
            events.append(e)
            return len(events) - 1

        def first_key(j):
            txt = lines[j]["text"] if j < len(lines) else ""
            # 현재 장면 대사가 미닫이/오픈형을 명시하면 직전 승계보다 대사 일치 쇼케이스를 최우선
            if re.search(r"미닫이|앞문|유리문|2도|5도", txt):
                for s in show_ids:
                    if "sliding" in s:
                        sticky_show[0] = s
                        return s
            if re.search(r"오픈형|에어커튼|롤스크린", txt) and not re.search(r"미닫이|앞문", txt):
                for s in show_ids:
                    if "open" in s:
                        sticky_show[0] = s
                        return s
            k = last_key[0]
            if k and ("open" in k) and not re.search(r"오픈형|에어커튼|롤스크린", " ".join(x.get("text", "") for x in lines)):
                k = sticky_show[0]
            if k and (k.startswith("show:") and k in show_ids or k.startswith("lex:") and k[4:] in lex_ok):
                return k
            return pick(txt, used)

        n = max(1, len(lines))
        if not lines:
            lines = [{"start": t0, "text": ""}]
        # 줄 단위로 정확한 설명 모션과 발화 시작 줄(exp_j)을 찾는다 (해당 대사가 나오기 전에는 절대 띄우지 않음)
        exp_mode, exp_j = None, 0
        if kind in ("hero", "row3"):
            for lj, ln in enumerate(lines):
                m_ln = _detect_explain_mode(ln.get("text", ""))
                if m_ln:
                    exp_mode, exp_j = m_ln, lj
                    break
        pref_k = _preferred_key_for_explain(exp_mode, show_ids, lex_ok) if exp_mode else None
        exp_cards = assets.get("explain_cards") or {}
        has_exp_card = bool(exp_mode and exp_mode in exp_cards)

        if kind in ("hero", "row3") and has_exp_card:
            # 1장면 = 1전용 도해: 뜬금없는 보조 그림 완전 차단 + 문맥 승계 갱신
            if exp_mode == "air_closed":
                for s in show_ids:
                    if "sliding" in s:
                        sticky_show[0] = s
                        last_key[0] = s
            elif exp_mode == "air_open":
                for s in show_ids:
                    if "open" in s:
                        sticky_show[0] = s
                        last_key[0] = s
            ei_ec = add(0, "explain_card", [960, 495, 1340, 680])
            events[ei_ec]["mode"] = exp_mode
            events[ei_ec]["card_path"] = exp_cards[exp_mode]
            events[ei_ec]["hl_t"] = ev_t(exp_j)
        elif kind == "hero":
            if exp_mode in ("ruler_dim", "quote_stamps"):
                # 치수·견적 도해는 좌측에 주연 오브젝트 1개만 깔끔하게 배치(우측은 비례 막대/덧셈 스택 전용, 겹침 0건)
                k0 = pref_k or first_key(0)
                main = add(0, "cutout", [520, 505, 680, 540], k0)
                ei_exp = add(exp_j, "explain", target=main)
                events[ei_exp]["mode"] = exp_mode
            else:
                k0 = pref_k or first_key(0)
                main = add(0, "cutout", HERO_SLOTS[0], k0)
                small = None
                if n > 1:
                    k = _secondary_key_for_explain(exp_mode, used, show_ids, lex_ok) or pick(lines[1]["text"], used)
                    if k:
                        small = add(1, "cutout", HERO_SLOTS[1], k)
                if exp_mode and main is not None:
                    ei_exp = add(exp_j, "explain", target=main)
                    events[ei_exp]["mode"] = exp_mode
                    if small is not None:
                        events[ei_exp]["extra_target"] = small
                else:
                    c_items = _extract_scene_callouts(lines, max_items=3)
                    if c_items:
                        ei_c = add(c_items[0]["j"], "callout", target=main)
                        events[ei_c]["chips"] = [
                            {"t": ev_t(ci["j"]), "label": ci["label"], "fill": ci["fill"], "fg": ci["fg"]}
                            for ci in c_items
                        ]
                    elif n > 2:
                        k = pick(lines[2]["text"], used)
                        if k and main is not None:
                            add(2, "swap", HERO_SLOTS[0], k, target=main)
                if n > 3 and not exp_mode and not any(e["kind"] == "callout" for e in events):
                    add(3, "circle", target=small if small is not None else main)
        elif kind == "row3":
            if exp_mode in ("ruler_dim", "quote_stamps"):
                k0 = pref_k or first_key(0)
                main = add(0, "cutout", [520, 505, 680, 540], k0)
                ei_exp = add(exp_j, "explain", target=main)
                events[ei_exp]["mode"] = exp_mode
            else:
                ids = []
                for j in range(min(3, n)):
                    if j == 0:
                        k = pref_k or first_key(0)
                    elif j == 1:
                        k = _secondary_key_for_explain(exp_mode, used, show_ids, lex_ok) or pick(lines[j]["text"], used)
                    else:
                        k = pick(lines[j]["text"], used)
                    if k:
                        ids.append(add(j, "cutout", ROW_SLOTS[j], k))
                if exp_mode and ids:
                    ei_exp = add(exp_j, "explain", target=ids[0])
                    events[ei_exp]["mode"] = exp_mode
                    if len(ids) > 1:
                        events[ei_exp]["extra_target"] = ids[1]
                else:
                    c_items = _extract_scene_callouts(lines, max_items=2)
                    if c_items and ids:
                        ei_c = add(c_items[0]["j"], "callout", target=ids[0])
                        events[ei_c]["chips"] = [
                            {"t": ev_t(ci["j"]), "label": ci["label"], "fill": ci["fill"], "fg": ci["fg"]}
                            for ci in c_items
                        ]
                if n > 3:
                    add(3, "linedots")
                if n > 4 and ids and not exp_mode and not any(e["kind"] == "callout" for e in events):
                    want = lex_match(lines[4]["text"])
                    tgt = next((i for i in ids if events[i].get("key") == "lex:" + str(want)), ids[0])
                    add(4, "circle", target=tgt)
        elif kind == "video":
            clips = assets["clips"]
            clip = clips[clip_n % len(clips)]
            clip_n += 1
            lay = VIDEO_PORT if clip.get("portrait") else VIDEO_LAND
            video = {"clip": str(clip["path"]), "win": list(lay["win"]), "t_on": _snap(t0 + 4 / STATE_FPS),
                     "portrait": bool(clip.get("portrait"))}
            first = None
            for j, slot in enumerate(lay["slots"], start=1):
                if j < n:
                    k = first_key(j) if first is None else pick(lines[j]["text"], used)
                    if k:
                        i = add(j, "cutout", slot, k)
                        first = i if first is None else first
            if n > 3 and first is not None:
                add(3, "circle", target=first)
        else:
            big = typo_sub = None
            big = custom.get("typo_big") or typo_big_text(sec.get("heading"), captions)
            typo_sub = (custom.get("typo_sub") or
                        (typo_sub_text(custom["headline"]) if custom.get("headline") else "") or
                        typo_sub_text(sec.get("heading")))
            k0 = first_key(0) or (max(used_count, key=used_count.get) if used_count else None)
            add(0, "typo_big", [0, 0, 0, 0], t=t0)
            events[-1]["text"] = re.sub(r"\d", "", str(big))[:6]
            if k0:
                add(0, "cutout", SUM_SLOTS[0], k0)
            if n > 1:
                k = pick(lines[1]["text"], used)
                if k:
                    add(1, "cutout", SUM_SLOTS[1], k)
                sub = re.sub(r"\d", "", str(typo_sub)).strip()
                if sub and sub.replace(" ", "") != events[0]["text"]:
                    add(1, "typo_sub", TYPO_SUB_SLOT)
                    events[-1]["text"] = sub
            if n > 2:
                k = pick(lines[2]["text"], used)
                if k:
                    add(2, "cutout", SUM_SLOTS[2], k)
            if n > 3:
                add(3, "linedots")
        next_is_summary = (si + 1 == len(groups) - 1 and len(groups) > 1)
        wipe = None if (is_last_section and si == len(groups) - 1) or next_is_summary else round(t1 - WIPE_SEC, 4)
        scenes.append({"type": kind, "bg": bg, "t0": round(t0, 4), "t1": round(t1, 4), "wipe": wipe,
                       "video": video, "events": events,
                       "lines": [round(_snap(x["start"]), 4) for x in lines]})
    return {"section_idx": sidx, "heading": sec.get("heading"), "seg_dur": round(seg_dur, 3),
            "scene_offset": scene_offset, "scenes": scenes,
            "carry_key": last_key[0], "wipes": [s["wipe"] for s in scenes if s["wipe"] is not None]}


# ───────────────────────── 그림 재료 ─────────────────────────

def _lowfreq_noise(w, h, cell, rng):
    small = rng.integers(0, 256, (h // cell + 2, w // cell + 2), dtype=np.uint8)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BILINEAR), np.float32) / 127.5 - 1.0


def make_sticker_cutout(rgba, seed=1):
    """누끼 -> 크림 여백 + 산호 거친 외곽선 스티커 3변형(boil). 그림자 없음."""
    im = rgba.crop(rgba.split()[3].point(lambda v: 255 if v > 60 else 0).getbbox() or (0, 0) + rgba.size)
    s = 860 / max(im.size)
    im = im.resize((max(8, int(im.width * s)), max(8, int(im.height * s))), Image.LANCZOS)
    pad = 34
    base = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
    base.paste(im, (pad, pad))
    alpha = base.split()[3].point(lambda v: 255 if v > 110 else 0)
    cream_m = alpha.filter(ImageFilter.MaxFilter(23))
    coral_m = cream_m.filter(ImageFilter.MaxFilter(23))
    out = []
    for v in range(3):
        rng = np.random.default_rng(seed * 10 + v)
        masks = []
        for m in (cream_m, coral_m):
            a = np.asarray(m.filter(ImageFilter.GaussianBlur(3)), np.float32)
            a = a + _lowfreq_noise(m.width, m.height, 9, rng) * 60
            masks.append(Image.fromarray(((a > 128) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)))
        card = Image.new("RGBA", base.size, CORAL + (0,))
        card.putalpha(masks[1])
        layer = Image.new("RGBA", base.size, PAPER_WHITE + (0,))
        layer.putalpha(masks[0])
        card.alpha_composite(layer)
        card.alpha_composite(base)
        out.append(card)
    return out


def make_bg(kind, shapes=True):
    """배경 3변형. cream = 종이결(+색종이 3장), olive = 종이 + 점 격자."""
    out = []
    base = K.paper(W, H, base=CREAM if kind == "cream" else OLIVE, seed=11)
    base = base.filter(ImageFilter.GaussianBlur(0.7))
    for v in range(3):
        rng = np.random.default_rng(100 + v)
        n = _lowfreq_noise(W, H, 3, rng)[..., None] * (3.0 if kind == "cream" else 2.4)
        im = Image.fromarray(np.clip(np.asarray(base, np.float32) + n, 0, 255).astype(np.uint8))
        if kind == "olive":
            d = ImageDraw.Draw(im)
            for y in range(20, H, 48):
                for x in range(20, W, 48):
                    d.ellipse((x, y, x + 4, y + 4), fill=OLIVE_DOT)
        elif shapes:
            cv = im.convert("RGBA")
            m = Image.new("L", (620, 520), 0)
            md = ImageDraw.Draw(m)
            rr = random.Random(40 + v)
            pts = []
            for i in range(90):
                t = i / 90 * math.pi * 2
                c, s_ = math.cos(t), math.sin(t)
                k = 1 + rr.uniform(-0.008, 0.008)
                pts.append((310 + 302 * k * math.copysign(abs(c) ** 0.75, c),
                            260 + 252 * k * math.copysign(abs(s_) ** 0.75, s_)))
            md.polygon(pts, fill=255)
            oval = K.paper(620, 520, base=TEAL, seed=21 + v).convert("RGBA")
            oval.putalpha(m)
            cv.alpha_composite(oval, (410, 210))
            cv.alpha_composite(K.torn_shape(630, 400, BLUE, seed=31 + v, rough=7), (1200, 90))
            cv.alpha_composite(K.torn_shape(800, 130, CORAL, seed=51 + v, rough=7), (90, 790))
            im = cv.convert("RGB")
        out.append(im)
    return out


def circle_points(box, loops, seed=3):
    rr = random.Random(seed)
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    n, start = 120, rr.uniform(0, math.pi * 2)
    pts = []
    for i in range(int(n * loops)):
        t = start + i / n * math.pi * 2
        k = 1 + 0.05 * math.sin(t * 3 + rr.uniform(0, 0.15)) + i / n * 0.045
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    return pts


def draw_hand_circle(canvas, box, bg, frac=1.0, seed=3):
    pts = circle_points(box, 1.25 if bg == "cream" else 2.1, seed)
    cut = max(2, int(len(pts) * frac))
    ImageDraw.Draw(canvas).line(pts[:cut], fill=CORAL if bg == "cream" else YELLOW, width=9, joint="curve")


def _arrow_head(draw, p1, p2, color, size=22, width=8):
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    a1 = ang + math.pi * 0.78
    a2 = ang - math.pi * 0.78
    draw.line([(p2[0] + size * math.cos(a1), p2[1] + size * math.sin(a1)), p2,
               (p2[0] + size * math.cos(a2), p2[1] + size * math.sin(a2))],
              fill=color, width=width, joint="curve")


def _dashed_curve(draw, pts, color, width=9, dash=2, gap=1, phase=0):
    n = len(pts)
    if n < 2:
        return
    period = dash + gap
    for i in range(n - 1):
        if ((i - phase) % period) < dash:
            draw.line([pts[i], pts[i + 1]], fill=color, width=width)


_TAG_CACHE = {}


def _hand_tag(canvas, cx, cy, label, fill_col, text_col=INK, angle=0, font_size=40):
    """@thedalbee 종이 콜라주 스타일 찢어진 색종이 라벨 (웹 UI 둥근 버튼 제거, 캐시 적용)."""
    ck = (label, tuple(fill_col), tuple(text_col), int(angle), int(font_size))
    tag = _TAG_CACHE.get(ck)
    if tag is None:
        f = _font(font_size)
        bb = f.getbbox(label)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + 56, th + 34
        seed_val = (abs(hash(label)) % 900) + 17
        tag = K.torn_shape(pw, ph, tuple(fill_col), seed=seed_val, rough=6)
        d = ImageDraw.Draw(tag)
        d.text((28 - bb[0], 17 - bb[1]), label, font=f, fill=tuple(text_col) + (255,))
        if angle:
            tag = tag.rotate(angle, resample=Image.BICUBIC, expand=True)
        _TAG_CACHE[ck] = tag
    px = max(16, min(W - tag.width - 16, int(cx - tag.width / 2)))
    py = max(16, min(H - 170 - tag.height, int(cy - tag.height / 2)))
    canvas.paste(tag, (px, py), tag)


def _draw_x_mark(draw, cx, cy, r=24, color=CORAL + (250,), width=9):
    draw.line([(cx - r, cy - r), (cx + r, cy + r)], fill=color, width=width)
    draw.line([(cx + r, cy - r), (cx - r, cy + r)], fill=color, width=width)


def draw_callout_overlay(canvas, chips, t, bg, phase):
    """일반 장면에서 자막 발화 시각에 맞춰 찢어진 색종이 핵심 키워드·수치·손그림 화살표를 순차 누적한다."""
    active = [c for c in chips if t >= c["t"] - 1e-6]
    if not active:
        return
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ink_a = (250, 247, 240, 235) if bg == "olive" else (21, 21, 21, 230)
    if len(chips) >= 3:
        xs, y0, dy = 1470, 200, 160
        for idx, c in enumerate(active):
            cy = y0 + idx * dy
            if idx > 0:
                py = y0 + (idx - 1) * dy + 54
                d.line([(xs, py), (xs, cy - 54)], fill=ink_a, width=8)
                _arrow_head(d, (xs, py), (xs, cy - 54), ink_a, size=20, width=7)
            _hand_tag(ov, xs, cy, c["label"], c["fill"], c["fg"], angle=(-2 if idx % 2 == 0 else 2), font_size=38)
    else:
        slots = [(960, 126), (1460, 250)]
        for idx, c in enumerate(active):
            sx, sy = slots[idx % len(slots)]
            _hand_tag(ov, sx, sy, c["label"], c["fill"], c["fg"], angle=(-2 if idx == 0 else 2), font_size=44)
    canvas.paste(ov, (0, 0), ov)


def draw_explain_overlay(canvas, mode, box, bg, phase, elapsed, extra_box=None, seed=3):
    """@thedalbee 종이 콜라주 오브젝트 위에 얹는 초구체 손그림 화살표·수치·비례 도해 6종."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bw, bh = max(80.0, x1 - x0), max(80.0, y1 - y0)
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ice = (95, 215, 255, 255) if bg == "olive" else (20, 122, 208, 255)
    warm = (242, 74, 44, 255)
    ink_a = (250, 247, 240, 240) if bg == "olive" else (21, 21, 21, 235)
    ph = int(phase)

    if mode == "air_open":
        # 오픈형 에어커튼: 굵은 파란 냉기 5줄이 수직 낙하하다 바닥 앞쪽으로 유출 + 빨간 맞바람 침투 + 충돌 X 마크
        for idx_a, fx in enumerate((-0.30, -0.15, 0.0, 0.15, 0.30)):
            sx = cx + bw * fx
            pts = []
            for k in range(16):
                u = k / 15.0
                px = sx + (bw * 0.30 * (u ** 1.9)) + 7 * math.sin(u * 8 + idx_a + ph * 0.6)
                py = y0 + bh * 0.05 + bh * 0.98 * u
                pts.append((px, py))
            _dashed_curve(d, pts, ice, width=12, dash=2, gap=1, phase=(ph + idx_a) % 3)
            _arrow_head(d, pts[-3], pts[-1], ice, size=28, width=10)
        for idx_w, fy in enumerate((0.26, 0.50, 0.72)):
            sy = y0 + bh * fy
            pts = [(x1 + 170 - k * 19, sy + 11 * math.sin(k * 0.9 + ph * 0.7 + idx_w)) for k in range(10)]
            _dashed_curve(d, pts, warm, width=11, dash=2, gap=1, phase=ph % 3)
            _arrow_head(d, pts[-2], pts[-1], warm, size=24, width=9)
            if idx_w == 1:
                _draw_x_mark(d, x1 - 10, sy, r=26, color=warm, width=10)
        _hand_tag(ov, cx, max(106, y0 - 34), "에어커튼 냉기 유출 ↓", CORAL, PAPER_WHITE, angle=-2, font_size=44)
        if elapsed > 0.5:
            _hand_tag(ov, min(W - 280, x1 + 260), cy - 110, "맞바람 침투 → 전기요금 ↑", YELLOW, INK, angle=2, font_size=36)

    elif mode == "air_closed":
        # 앞문 미닫이: 굵은 청록 유리 방패선 + 바깥 빨간 외기가 유리에 튕겨 나가는 반사 화살표 + 내부 냉기 순환 루프
        gx = x1 - bw * 0.06
        d.line([(gx, y0 + bh * 0.05), (gx, y1 - bh * 0.08)], fill=ice, width=16)
        # 바깥 열기가 유리문에 부딪혀 튕겨 나가는 반사 화살표 2개
        for fy in (0.34, 0.62):
            sy = y0 + bh * fy
            bounce = [(gx + 155, sy - 26), (gx + 22, sy), (gx + 145, sy + 42)]
            d.line(bounce, fill=warm, width=10, joint="curve")
            _arrow_head(d, bounce[1], bounce[2], warm, size=22, width=8)
        rx, ry = bw * 0.28, bh * 0.25
        pts = [(cx - bw * 0.06 + rx * math.cos((k / 24.0) * math.pi * 2 + ph * 0.35),
                cy - bh * 0.04 + ry * math.sin((k / 24.0) * math.pi * 2 + ph * 0.35)) for k in range(25)]
        _dashed_curve(d, pts, ice, width=12, dash=3, gap=1, phase=ph % 4)
        _arrow_head(d, pts[4], pts[5], ice, size=24, width=9)
        _arrow_head(d, pts[16], pts[17], ice, size=24, width=9)
        _hand_tag(ov, cx, max(106, y0 - 34), "앞유리 냉기 밀폐 ✓", TEAL, PAPER_WHITE, angle=2, font_size=44)
        if elapsed > 0.5:
            _hand_tag(ov, min(W - 280, x1 + 250), cy - 110, "2°C~5°C 유지 · 전기절약", YELLOW, INK, angle=-2, font_size=36)

    elif mode in ("light_6500", "light_4000", "light_3000"):
        cfg = {
            "light_6500": ((165, 222, 255, 128), (75, 190, 255, 250), 0),
            "light_4000": ((255, 246, 210, 128), (242, 210, 31, 250), 1),
            "light_3000": ((255, 180, 68, 138), (242, 135, 35, 255), 2),
        }[mode]
        cone_c, ray_c, active_i = cfg
        poly = [(cx - bw * 0.36, y0 + bh * 0.05), (cx + bw * 0.36, y0 + bh * 0.05),
                (x1 + 40, y1 - bh * 0.05), (x0 - 40, y1 - bh * 0.05)]
        d.polygon(poly, fill=cone_c)
        for rx_i in (-0.30, 0.0, 0.30):
            p0 = (cx + bw * rx_i * 0.6, y0 + bh * 0.04)
            p1 = (cx + bw * rx_i * 1.25, y1 - bh * 0.12)
            pts = [(p0[0] + (p1[0] - p0[0]) * k / 10, p0[1] + (p1[1] - p0[1]) * k / 10) for k in range(11)]
            _dashed_curve(d, pts, ray_c, width=9, dash=2, gap=1, phase=ph % 3)
            _arrow_head(d, pts[-2], pts[-1], ray_c, size=20, width=7)
        tiers = [
            ("6500K 주광색 · 밀키트/샐러드", BLUE, PAPER_WHITE),
            ("4000K 주백색 · 종합 반찬 표준", YELLOW, INK),
            ("3000K 전구색 · 전/튀김/구이", CORAL, PAPER_WHITE),
        ]
        sx = 1480 if cx < 1100 else 440
        for ti, (tlbl, tfill, tfg) in enumerate(tiers):
            ty = 225 + ti * 145
            is_act = (ti == active_i)
            _hand_tag(ov, sx, ty, ("▶ " + tlbl) if is_act else tlbl,
                      tfill if is_act else PAPER_WHITE, tfg if is_act else INK,
                      angle=(-1 if is_act else 0), font_size=(38 if is_act else 29))
            if is_act:
                ax0 = sx - 280 if sx > 1000 else sx + 280
                ax1 = x1 + 24 if sx > 1000 else x0 - 24
                d.line([(ax0, ty), (ax1, cy)], fill=ray_c, width=9)
                _arrow_head(d, (ax0, ty), (ax1, cy), ray_c, size=24, width=8)

    elif mode == "heat_in":
        base_y = y1 - bh * 0.14
        for idx_h, ang_deg in enumerate((-22, 0, 24, 158, 180, 202)):
            ang = math.radians(ang_deg)
            sx = x1 - 12 if abs(ang_deg) < 90 else x0 + 12
            pts = [(sx + k * 18 * math.cos(ang) - 12 * math.sin(k * 1.1 - ph * 0.8 + idx_h) * math.sin(ang),
                    base_y + k * 18 * math.sin(ang) + 12 * math.sin(k * 1.1 - ph * 0.8 + idx_h) * math.cos(ang))
                   for k in range(13)]
            _dashed_curve(d, pts, warm, width=11, dash=2, gap=1, phase=ph % 3)
            _arrow_head(d, pts[-2], pts[-1], warm, size=26, width=9)
        _hand_tag(ov, cx, max(106, y0 - 34), "하단 열기 38°C↑ 실내 방출!", CORAL, PAPER_WHITE, angle=-2, font_size=44)
        if elapsed > 0.5:
            _hand_tag(ov, min(W - 280, x1 + 250), cy - 110, "소음 + 에어컨 무력화!", YELLOW, INK, angle=2, font_size=36)

    elif mode == "heat_out":
        if extra_box:
            ex0, ey0, ex1, ey1 = extra_box
            ecx, ecy = (ex0 + ex1) / 2, (ey0 + ey1) / 2
            wall_x = (x1 + ex0) / 2
            for wy in range(int(min(y0, ey0)) - 25, int(max(y1, ey1)) + 25, 28):
                d.line([(wall_x, wy), (wall_x, wy + 16)], fill=ink_a, width=9)
            pipe = [(x1 - 20, y1 - bh * 0.18), (wall_x, y1 - bh * 0.18), (wall_x, ecy), (ex0 + 20, ecy)]
            d.line(pipe, fill=INK + (240,), width=20, joint="curve")
            d.line(pipe, fill=(214, 126, 62, 255), width=12, joint="curve")
            for idx_e, dy_e in enumerate((-80, -28, 28, 80)):
                pts = [(ex1 + 10 + k * 16, ecy + dy_e + 10 * math.sin(k * 0.9 - ph * 0.8 + idx_e)) for k in range(9)]
                _dashed_curve(d, pts, warm, width=10, dash=2, gap=1, phase=ph % 3)
                _arrow_head(d, pts[-2], pts[-1], warm, size=24, width=9)
            _hand_tag(ov, ecx, max(106, ey0 - 34), "열기 외부 배출 →", CORAL, PAPER_WHITE, angle=2, font_size=38)
            _hand_tag(ov, wall_x, max(y1, ey1) + 42, "배관 공사비 30~70만", YELLOW, INK, angle=0, font_size=32)
        _hand_tag(ov, cx, max(106, y0 - 34), "외치형 · 실내 22°C 쾌적 ✓", TEAL, PAPER_WHITE, angle=-1, font_size=42)

    elif mode == "ruler_dim":
        frac = min(1.0, max(0.25, elapsed / 0.48))
        ly = max(136, y0 - 24)
        rx1 = x0 + (x1 - x0) * frac
        d.line([(x0, ly - 22), (x0, ly + 22)], fill=ink_a, width=9)
        d.line([(x0, ly), (rx1, ly)], fill=ink_a, width=10)
        if frac > 0.82:
            d.line([(x1, ly - 22), (x1, ly + 22)], fill=ink_a, width=9)
            _arrow_head(d, (x0 + 36, ly), (x0, ly), ink_a, size=24, width=9)
            _arrow_head(d, (x1 - 36, ly), (x1, ly), ink_a, size=24, width=9)
        # 세로 깊이 치수 화살표 (좌측)
        lx = max(60, x0 - 34)
        d.line([(lx, y0 + 20), (lx, y1 - 20)], fill=ink_a, width=8)
        _arrow_head(d, (lx, y0 + 50), (lx, y0 + 20), ink_a, size=20, width=7)
        _arrow_head(d, (lx, y1 - 50), (lx, y1 - 20), ink_a, size=20, width=7)
        _hand_tag(ov, cx, max(104, ly - 46), "← 주력 6자 · 1800mm →", YELLOW, INK, angle=0, font_size=42)
        # 우측 비례 길이 막대 비교 (4자/5자/6자/8자 실제 길이 비례!)
        if elapsed > 0.4:
            bx0 = 1230 if cx < 1100 else 120
            bars = [("4자 · 1200mm", 0.50, PAPER_WHITE, INK),
                    ("5자 · 1500mm", 0.63, PAPER_WHITE, INK),
                    ("★ 6자 · 1800mm (주력)", 0.78, YELLOW, INK),
                    ("8자 · 2400mm (대형)", 1.00, BLUE, PAPER_WHITE)]
            max_w = 580
            for bi, (blbl, ratio, bf, bt) in enumerate(bars):
                by = 195 + bi * 108
                bw_bar = int(max_w * ratio)
                bar_im = K.torn_shape(bw_bar, 72, bf, seed=80 + bi, rough=5)
                bd = ImageDraw.Draw(bar_im)
                f_b = _font(32 if bi == 2 else 28)
                bb_b = f_b.getbbox(blbl)
                bd.text((22 - bb_b[0], (72 - (bb_b[3] - bb_b[1])) // 2 - bb_b[1]), blbl, font=f_b, fill=bt + (255,))
                ov.paste(bar_im, (bx0, by), bar_im)

    elif mode == "quote_stamps":
        stamps = [
            ("본체 350만 최저가?", PAPER_WHITE, INK, -2),
            ("+ 부가세 10% 별도", CORAL, PAPER_WHITE, 2),
            ("+ 화물·안착 인건비", YELLOW, INK, -2),
            ("+ 배관비 30~70만", BLUE, PAPER_WHITE, 2),
            ("= 최종 총액 비교!", TEAL, PAPER_WHITE, 0),
        ]
        cnt = min(len(stamps), 2 + int(elapsed / 0.45))
        sx = 1480 if cx < 1100 else 440
        for i_s in range(cnt):
            cy_s = 160 + i_s * 124
            if i_s > 0:
                py_s = 160 + (i_s - 1) * 124 + 42
                d.line([(sx, py_s), (sx, cy_s - 42)], fill=ink_a, width=7)
                _arrow_head(d, (sx, py_s), (sx, cy_s - 42), ink_a, size=18, width=6)
            lbl, bf, bt, ang = stamps[i_s]
            _hand_tag(ov, sx, cy_s, lbl, bf, bt, angle=ang, font_size=(40 if i_s == 4 else 35))

    canvas.paste(ov, (0, 0), ov)


def make_line_dots(xs=(310, 960, 1600), bg="olive", with_line=True):
    """y=835 가로선 + 원 3개(산호·검정·산호) 레이어. summary 에서는 가로선 없이 산호 원 2개만(@thedalbee t=14.0s)."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    line = (238, 228, 200) if bg == "olive" else (232, 208, 160)
    if with_line:
        d.rectangle((0, 822, W, 848), fill=line + (255,))
    cols = {310: CORAL, 960: INK, 1600: CORAL}
    rng = np.random.default_rng(7)
    for x in xs:
        r = 68 if not with_line else 74
        if with_line:
            d.ellipse((x - r - 5, 835 - r - 5, x + r + 5, 835 + r + 5), fill=line + (255,))
        d.ellipse((x - r, 835 - r, x + r, 835 + r), fill=cols.get(x, CORAL) + (255,))
        for _ in range(360):
            a, q = rng.uniform(0, 6.283), math.sqrt(rng.uniform(0, 1)) * r
            px, py = x + q * math.cos(a), 835 + q * math.sin(a)
            d.point((px, py), fill=line + (255,))
    if bg == "cream" and with_line:
        lay.putalpha(lay.split()[3].point(lambda v: int(v * 0.55)))
    return lay


def make_brush(w=1500, h=260, seed=5):
    """검은 마른붓 자국: 가운데는 진하고 위아래와 양 끝은 갈라진다."""
    rng = random.Random(seed)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(620):
        y = rng.gauss(h / 2, h / 6)
        if not 3 < y < h - 4:
            continue
        edge = min(1.0, abs(y - h / 2) / (h / 2))
        x = rng.uniform(0, w * (0.03 + 0.4 * edge))
        end = w - rng.uniform(0, w * (0.02 + 0.45 * edge))
        width = rng.choice((1, 2, 2, 3, 5 if edge < 0.3 else 2))
        while x < end:
            seg = rng.uniform(40, 420 - 300 * edge)
            x2 = min(end, x + seg)
            d.line([(x, y + rng.uniform(-3, 3)), ((x + x2) / 2, y + rng.uniform(-4, 4)), (x2, y + rng.uniform(-3, 3))],
                   fill=INK + (rng.randint(140, 255),), width=width)
            x = x2 + rng.uniform(4, 20 + 90 * edge)
    return im


def _font(size):
    for p in (C.WEBAPP / "fonts" / "Pretendard-Black.otf", Path(K.F_BLACK)):
        if p.exists():
            return ImageFont.truetype(str(p), size)
    raise RuntimeError("Pretendard-Black.otf 글꼴이 없습니다 (webapp/fonts).")


def _duotone(img, dark, light):
    g = np.asarray(img.convert("L"), np.float32) / 255.0
    g = np.clip((g - 0.5) * 1.35 + 0.5, 0, 1)[..., None]
    a = np.array(dark, np.float32) * (1 - g) + np.array(light, np.float32) * g
    return Image.fromarray(a.astype(np.uint8))


def make_collage_typo(text, box_w, box_h, photos, seed=4, outline=True):
    """콜라주 사진 조각으로 속을 채운 대형 핵심어(RGBA)."""
    size = int(box_h * 1.25)
    while size > 40:
        f = _font(size)
        bb = f.getbbox(text)
        if bb[2] - bb[0] <= box_w and bb[3] - bb[1] <= box_h:
            break
        size -= 6
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad = 10
    mask = Image.new("L", (tw + pad * 2, th + pad * 2), 0)
    ImageDraw.Draw(mask).text((pad - bb[0], pad - bb[1]), text, font=f, fill=255)
    stretch = min(1.85, box_w * 0.94 / mask.width)
    if box_h > 200 and stretch > 1.0:
        mask = mask.resize((int(mask.width * stretch), mask.height), Image.LANCZOS)
    w, h = mask.size
    rng = random.Random(seed)
    fill = Image.new("RGB", (w, h), (200, 190, 170))
    if photos:
        step = max(90, min(240, h // 2))
        y = 0
        while y < h:
            x = 0
            while x < w:
                tw_ = rng.randint(step * 3 // 4, step * 5 // 4)
                ph = Image.open(photos[rng.randrange(len(photos))]).convert("RGB")
                ph = K.cover_crop(ph, tw_ + 16, step + 16, rng.random(), rng.random())
                if x + tw_ / 2 < w / 2:
                    pal = rng.choice([(INK, CORAL), (INK, (244, 150, 135)), (CORAL, CREAM)])
                else:
                    pal = rng.choice([(NAVY, TEAL), (NAVY, (176, 212, 200)), ((30, 100, 110), CREAM)])
                tile = _duotone(ph, *pal).convert("RGBA")
                tm = Image.new("L", tile.size, 0)
                ImageDraw.Draw(tm).polygon(
                    [(rng.randint(0, 10), rng.randint(0, 10)), (tile.width - rng.randint(0, 10), rng.randint(0, 10)),
                     (tile.width - rng.randint(0, 10), tile.height - rng.randint(0, 10)),
                     (rng.randint(0, 10), tile.height - rng.randint(0, 10))], fill=255)
                fill.paste(tile.convert("RGB"), (x - 8, y - 8), tm)
                x += tw_
            y += step
    else:
        d = ImageDraw.Draw(fill)
        d.rectangle((0, 0, w // 2, h), fill=CORAL)
        d.rectangle((w // 2, 0, w, h), fill=NAVY)
    d = ImageDraw.Draw(fill)
    for yy in range(0, h, 7):
        for xx in range((yy // 7 % 2) * 3, w, 7):
            d.point((xx, yy), fill=(30, 26, 22))
    out = fill.convert("RGBA")
    out.putalpha(mask)
    if not outline:
        return out
    # 올리브 배경에서도 읽히게 크림 테두리를 두른다 (크림 배경은 @thedalbee MEDIA처럼 테두리 없이 깔끔하게)
    edge = mask.filter(ImageFilter.MaxFilter(11))
    back = Image.new("RGBA", (w, h), PAPER_WHITE + (0,))
    back.putalpha(edge)
    back.alpha_composite(out)
    return back


# ───────────────────────── 재료 확보 ─────────────────────────

def _score_mask(a, min_area=0.08):
    """누끼 품질 점수(0 이하면 버림)."""
    area = a.mean()
    if area < min_area or area > 0.80:
        return 0.0
    ys, xs = np.nonzero(a)
    solid = a.sum() / max(1, (ys.max() - ys.min() + 1) * (xs.max() - xs.min() + 1))
    edge = np.concatenate([a[:3].ravel(), a[-3:].ravel(), a[:, :3].ravel(), a[:, -3:].ravel()]).mean()
    return float(solid - 1.2 * edge + min(area, 0.35) * 0.5)


def _cut(img, session, min_area=0.08):
    from rembg import remove
    from scipy import ndimage
    if max(img.size) > 1400:
        img = img.copy()
        img.thumbnail((1400, 1400))
    o = remove(img.convert("RGB"), session=session).convert("RGBA")
    arr = np.array(o)
    m = arr[:, :, 3] > 110
    lab, n = ndimage.label(m)
    if n > 1:  # 떨어져 나간 부스러기 제거
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        keep = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s >= sizes.max() * 0.2])
        arr[:, :, 3] = np.where(keep, arr[:, :, 3], 0)
    return Image.fromarray(arr), _score_mask(arr[:, :, 3] > 110, min_area)


def _save_variants(rgba, stem, seed):
    paths = []
    for v, im in enumerate(make_sticker_cutout(rgba, seed)):
        p = stem.parent / f"{stem.name}_v{v}.png"
        im.save(p)
        paths.append(str(p))
    return paths


def _cut_white_bg(img, thr=240):
    """순백(#FFFFFF) 배경 위에 생성된 전용 에셋을 경계 훼손 없이 깔끔하게 누끼 딴다."""
    from scipy import ndimage
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, np.uint8)
    # 배경(가장자리와 연결된 거의 흰색 픽셀)만 flood-fill 방식으로 제거해 오브젝트 내부 흰색은 보존
    near_white = (arr[:, :, 0] >= thr) & (arr[:, :, 1] >= thr) & (arr[:, :, 2] >= thr)
    seed_mask = np.zeros_like(near_white)
    seed_mask[0, :] = near_white[0, :]
    seed_mask[-1, :] = near_white[-1, :]
    seed_mask[:, 0] = near_white[:, 0]
    seed_mask[:, -1] = near_white[:, -1]
    bg = ndimage.binary_propagation(seed_mask, mask=near_white)
    fg = ~bg
    # 자잘한 먼지 제거 및 구멍 채우기
    lab, n = ndimage.label(fg)
    if n > 1:
        sizes = ndimage.sum(fg, lab, range(1, n + 1))
        keep = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s >= sizes.max() * 0.04])
        fg = keep
    alpha = (fg.astype(np.uint8) * 255)
    alpha_im = Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(0.8))
    rgba = rgb.convert("RGBA")
    rgba.putalpha(alpha_im)
    return rgba


CURATED_LEX_MAP = {
    "tape_measure": ("ruler",),
    "led_lights": ("light",),
    "outdoor_ac": ("plug", "door"),
    "quotation_sheet": ("contract", "money"),
    "thermometer_ice": ("thermo", "glass"),
    "wrench_tools": ("tools", "calendar", "phone"),
}


def ensure_cutouts(ep, sections, log):
    """전용 생성 에셋(work/collage_assets)이 있으면 최우선 사용하고, 없으면 실물/사물 누끼를 사용한다."""
    w = C.work_dir(ep)
    sdir, ldir = w / "cutouts", C.SOURCE / "cutouts"
    sdir.mkdir(parents=True, exist_ok=True)
    ldir.mkdir(parents=True, exist_ok=True)

    curated_dir = w / "collage_assets"
    curated_imgs = sorted(curated_dir.glob("*.png")) if curated_dir.exists() else []
    if len(curated_imgs) >= 4:
        cdir = w / "cutouts_curated"
        cdir.mkdir(parents=True, exist_ok=True)
        show, lex = [], {}
        for idx_c, p in enumerate(curated_imgs):
            stem = p.stem
            vpaths = [cdir / f"{stem}_v{v}.png" for v in range(3)]
            if not all(vp.exists() and vp.stat().st_mtime >= p.stat().st_mtime for vp in vpaths):
                rgba = _cut_white_bg(Image.open(p))
                vpaths_str = _save_variants(rgba, cdir / stem, 30 + idx_c)
            else:
                vpaths_str = [str(vp) for vp in vpaths]
            if stem in CURATED_LEX_MAP:
                for lk in CURATED_LEX_MAP[stem]:
                    lex[lk] = vpaths_str
            else:
                show.append({"id": "show:" + stem, "sec": -1, "paths": vpaths_str})
        if not show:
            for p in curated_imgs[:3]:
                show.append({"id": "show:" + p.stem, "sec": -1,
                             "paths": [str(cdir / f"{p.stem}_v{v}.png") for v in range(3)]})
        if "light" not in lex:
            lv = [ldir / f"light_v{v}.png" for v in range(3)]
            if all(p.exists() for p in lv):
                lex["light"] = [str(p) for p in lv]
        ec_dir = w / "explain_cards"
        explain_cards = {}
        if ec_dir.exists():
            for mk, fname in EXPLAIN_CARD_FILES.items():
                fp = ec_dir / fname
                if fp.exists():
                    explain_cards[mk] = str(fp)
        log(f"전용 빈티지 콜라주 에셋 로드 완료 (쇼케이스 {len(show)}종 · 사물 {len(lex)}키 · 전용도해 {len(explain_cards)}종)")
        return {"show": show, "lex": lex, "explain_cards": explain_cards}

    sess = [None]

    def session():
        if sess[0] is None:
            from rembg import new_session
            sess[0] = new_session("u2net")
        return sess[0]

    # 1) 실물 쇼케이스
    sman_f = sdir / "manifest.json"
    sman = C.read_json(sman_f, {}) or {}
    stills = sorted((w / "stills_sdr").glob("*.jpg")) or sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
    for clip in sorted((w / "sdr").glob("sec*.mp4")) + stills:
        if clip.stem in sman:
            continue
        best = (0.0, None)
        try:
            still = clip.suffix.lower() == ".jpg"
            dur = 0.0 if still else media_duration(clip)
            for frac in (0.12,) if still else (0.12, 0.45, 0.8):
                fr = Image.open(clip).convert("RGB") if still else grab_frame(clip, dur * frac)
                if fr is None:
                    continue
                o, sc = _cut(fr, session())
                if sc > best[0]:
                    best = (sc, o)
        except Exception as e:
            log(f"누끼 참고({clip.name}): {e}")
            continue  # 도구 오류는 캐시에 남기지 않고 다음 실행에서 다시 시도한다
        paths = _save_variants(best[1], sdir / f"clip_{clip.stem}", len(sman) + 3) if best[1] is not None and best[0] >= 0.42 else []
        sman[clip.stem] = {"score": round(best[0], 3), "paths": paths}
        C.write_json(sman_f, sman)
        log(f"실물 누끼 {clip.name}: 점수 {best[0]:.2f} {'사용' if paths else '제외'}")

    show, seen_src = [], {}
    for stem, it in sorted(sman.items(), key=lambda kv: -kv[1]["score"]):
        if not it.get("paths") or it.get("reject") or not all(Path(p).exists() for p in it["paths"]):
            continue
        m = re.match(r"sec(\d+)_.*?(IMG_\d+)", stem)
        sm = re.match(r"s_(\d{4})_", stem)
        src = m.group(2) if m else (f"IMG_{sm.group(1)}" if sm else stem)
        if src in seen_src:
            continue
        seen_src[src] = 1
        show.append({"id": "show:" + src, "sec": int(m.group(1)) - 1 if m else -1, "paths": it["paths"]})
    # 누끼가 3개 미만이면 현장 스틸을 사각 사진 스티커로 보충
    if len(show) < 3:
        for st in stills[:4 - len(show)]:
            ph = Image.open(st).convert("RGB")
            ph.thumbnail((860, 860))
            p = sdir / f"rect_{st.stem}.png"
            K.sticker(ph, outline=CORAL).save(p)
            show.append({"id": "show:" + st.stem, "sec": -1, "paths": [str(p)] * 3})
    if not show:
        raise RuntimeError("실물 쇼케이스 컷아웃을 만들 재료가 없습니다 (work/sdr, stills_sdr).")

    # 2) 사물(대본에서 낱말이 맞은 키만)
    text = " ".join(s.get("dialogue", "") for s in sections)
    keys = [k for k, rx, _q, _ko in LEXICON if re.search(rx, text)]
    lman_f = ldir / "manifest.json"
    lman = C.read_json(lman_f, {}) or {}
    ukey = None
    ed = C.ep_dir(ep)
    for k in keys:
        if k in lman:
            continue
        if ukey is None:
            ukey = C.cred_get("unsplash", "api") or ""
        if not ukey:
            log("Unsplash 키가 없어 사물 컷아웃 없이 실물 컷아웃으로 진행합니다.")
            break
        try:
            u = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode({"query": LEX_BY_KEY[k][1], "per_page": 5})
            req = urllib.request.Request(u, headers={"Authorization": f"Client-ID {ukey}", "Accept-Version": "v1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.loads(r.read().decode("utf-8")).get("results") or []
            best = (0.0, None, None)
            for item in res[:5]:
                with urllib.request.urlopen(item["urls"]["regular"], timeout=45) as ir:
                    data = ir.read()
                o, sc = _cut(Image.open(io.BytesIO(data)).convert("RGB"), session(), 0.035)
                if sc > best[0]:
                    best = (sc, o, item)
            if best[1] is not None and best[0] >= 0.42:
                paths = _save_variants(best[1], ldir / k, 70 + len(lman))
                who = (best[2].get("user") or {}).get("name") or "Unsplash"
                lman[k] = {"paths": [Path(p).name for p in paths], "score": round(best[0], 3),
                           "credit": f"- Unsplash 사진({k}): Photo by {who} ({(best[2].get('links') or {}).get('html')})"}
            else:
                lman[k] = {"paths": [], "score": round(best[0], 3)}
            C.write_json(lman_f, lman)
            log(f"사물 누끼 {k}: 점수 {best[0]:.2f} {'사용' if lman[k]['paths'] else '제외'}")
        except Exception as e:
            log(f"사물 컷아웃 참고({k}): {e}")
    lex, credits = {}, []
    for k, it in lman.items():
        paths = [str(ldir / n) for n in it.get("paths") or []]
        if paths and not it.get("reject") and all(Path(p).exists() for p in paths):
            lex[k] = paths
            credits.append(it.get("credit"))
    cred_f = ed / "credits.txt"
    old = cred_f.read_text(encoding="utf-8", errors="replace") if cred_f.exists() else ""
    new = [c for c in credits if c and c not in old]
    if new:
        C.atomic_write_text(cred_f, (old.rstrip() + "\n" + "\n".join(new) + "\n").lstrip())
    return {"show": show, "lex": lex}


# ───────────────────────── 렌더 ─────────────────────────

def _fit(im, slot):
    cx, cy, bw, bh = slot
    if im.height / im.width > 1.6:
        im = im.rotate(-6, resample=Image.BICUBIC, expand=True)
    s = min(bw / im.width, bh / im.height)
    return im.resize((max(2, int(im.width * s)), max(2, int(im.height * s))), Image.LANCZOS)


def _faded(im, alpha, scale):
    if scale != 1.0:
        im = im.resize((max(2, int(im.width * scale)), max(2, int(im.height * scale))), Image.BILINEAR)
    if alpha < 1.0:
        im = im.copy()
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    return im


def _blit(cv, im, cx, cy):
    cv.paste(im, (int(round(cx - im.width / 2)), int(round(cy - im.height / 2))), im)


def _window_layers(win, still):
    """실물 영상 창: 크림 여백 16px + 산호 외곽선 8px (3변형)."""
    x, y, ww, wh = win
    pad = 30
    out = []
    for v in range(3):
        rr = random.Random(90 + v)
        lay = Image.new("RGBA", (ww + pad * 2, wh + pad * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        for off, col in ((24, CORAL), (16, PAPER_WHITE)):
            x0, y0, x1, y1 = pad - off, pad - off, pad + ww + off, pad + wh + off
            pts = []
            for ax, ay, bx, by in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
                for i in range(14):
                    pts.append((ax + (bx - ax) * i / 14 + rr.uniform(-3, 3), ay + (by - ay) * i / 14 + rr.uniform(-3, 3)))
            d.polygon(pts, fill=col + (255,))
        if still is not None:
            lay.paste(still, (pad, pad))
        out.append(lay)
    return out


def _has_shapes(scene):
    return scene is None or scene["type"] not in ("summary", "row3")


def _make_explain_card_layers(card_path, bw=1340, bh=680):
    """전용 설명 일러스트를 @thedalbee 거친 산호+크림 스티커 프레임(3변형 boil)으로 감싼다."""
    im = Image.open(card_path).convert("RGB")
    im = K.cover_crop(im, bw, bh, 0.5, 0.5)
    pad = 28
    out = []
    for v in range(3):
        rr = random.Random(140 + v)
        lay = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        for off, col in ((22, CORAL), (14, PAPER_WHITE)):
            x0, y0, x1, y1 = pad - off, pad - off, pad + bw + off, pad + bh + off
            pts = []
            for ax, ay, bx, by in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
                for i in range(18):
                    pts.append((ax + (bx - ax) * i / 18 + rr.uniform(-3.5, 3.5),
                                ay + (by - ay) * i / 18 + rr.uniform(-3.5, 3.5)))
            d.polygon(pts, fill=col + (255,))
        lay.paste(im, (pad, pad))
        out.append(lay)
    return out


EXPLAIN_CARD_LABELS = {
    "air_open": ("오픈형 에어커튼 · 맞바람 닿으면 냉기 유출 ↓", CORAL, PAPER_WHITE, None),
    "air_closed": ("앞문 미닫이 · 유리문이 2°C~5°C 냉기 밀폐 ✓", TEAL, PAPER_WHITE, None),
    "door_fit": ("출입문 폭(850~900mm) · 반입 실측 필수!", CORAL, PAPER_WHITE, None),
    "light_6500": ("① 6500K 주광색 · 밀키트·샐러드 (김치 창백 주의)", BLUE, PAPER_WHITE, (0, 3)),
    "light_4000": ("② 4000K 주백색 · 종합 반찬가게 표준 ★", YELLOW, INK, (1, 3)),
    "light_3000": ("③ 3000K 전구색 · 전·튀김·구이 노릇함 ↑", CORAL, PAPER_WHITE, (2, 3)),
    "led_shadow": ("상단 1줄 그늘 (X)   vs   선반별·세로 LED (O)", YELLOW, INK, None),
    "heat_in": ("내치형 · 하단 열기 38°C↑ 실내 방출 (에어컨 무력화)", CORAL, PAPER_WHITE, (0, 2)),
    "heat_out": ("외치형 · 구리 배관으로 열기 외부 배출 (10~15평 추천 ✓)", TEAL, PAPER_WHITE, (1, 2)),
    "drain": ("자동 증발접시(배수관 X)   vs   바닥 배수관 직결", BLUE, PAPER_WHITE, None),
    "summer_as": ("폭염 고장·반찬 폐기 (X)   vs   당일 A/S·국산 부품 (O)", CORAL, PAPER_WHITE, None),
}


def draw_explain_card_callout(canvas, mode, card_xy, bw, bh, bg, elapsed, phase=0):
    """전용 설명 일러스트 위에 찢어진 색종이 제목 + 살아 움직이는 6fps 화살표·수치 애니메이션 오버레이를 그린다."""
    cx, cy = card_xy
    x0, y0 = cx - bw // 2, cy - bh // 2
    x1, y1 = cx + bw // 2, cy + bh // 2
    lbl, bf, bt, col_spec = EXPLAIN_CARD_LABELS.get(mode, ("", YELLOW, INK, None))
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    ph = int(phase)
    ice = (35, 165, 240, 245)
    warm = (238, 72, 44, 245)
    pulse_w = 10 + (ph % 2) * 4

    if col_spec:
        ci, cn = col_spec
        cw = bw / cn
        hx0, hx1 = x0 + ci * cw + 12, x0 + (ci + 1) * cw - 12
        hy0, hy1 = y0 + 12, y0 + bh - 12
        hl_col = (242, 210, 31, 250) if bf != CORAL else (232, 80, 58, 250)
        d.rounded_rectangle((hx0, hy0, hx1, hy1), radius=14, outline=hl_col, width=pulse_w)
        # 활성 열 상단에서 아래로 꽂히는 움직이는 지시 화살표
        hcx = (hx0 + hx1) / 2
        ay_off = (ph % 3) * 8
        d.line([(hcx, hy0 - 24 + ay_off), (hcx, hy0 + 42 + ay_off)], fill=hl_col, width=10)
        _arrow_head(d, (hcx, hy0 - 24 + ay_off), (hcx, hy0 + 42 + ay_off), hl_col, size=24, width=9)

    # 모드별 살아 움직이는 화살표·핵심 수치 애니메이션
    if mode == "air_open":
        for idx_a, fx in enumerate((0.49, 0.54)):
            sx = x0 + bw * fx
            pts = [(sx + (k / 10.0) ** 1.8 * 65, y0 + bh * 0.14 + k * (bh * 0.072)) for k in range(11)]
            _dashed_curve(d, pts, ice, width=10, dash=2, gap=1, phase=(ph + idx_a) % 3)
            _arrow_head(d, pts[-2], pts[-1], ice, size=22, width=8)
        if elapsed > 0.45:
            _hand_tag(ov, x1 - 210, y1 - 78, "냉기 유출 → 전기세 ↑", CORAL, PAPER_WHITE, angle=-2, font_size=34)

    elif mode == "air_closed":
        rx, ry = bw * 0.11, bh * 0.20
        pts = [(cx - bw * 0.06 + rx * math.cos((k / 20.0) * math.pi * 2 + ph * 0.4),
                cy + ry * math.sin((k / 20.0) * math.pi * 2 + ph * 0.4)) for k in range(21)]
        _dashed_curve(d, pts, ice, width=9, dash=2, gap=1, phase=ph % 3)
        _arrow_head(d, pts[4], pts[5], ice, size=20, width=8)
        if elapsed > 0.45:
            _hand_tag(ov, x1 - 215, y1 - 78, "2°C ~ 5°C 밀폐 유지 ✓", TEAL, PAPER_WHITE, angle=2, font_size=34)

    elif mode == "door_fit":
        # 출입문 폭 양방향 치수 화살표 (하단 문틀)
        frac = min(1.0, max(0.25, elapsed / 0.5))
        ay = y1 - 54
        ax0, ax1 = x0 + bw * 0.24, x0 + bw * (0.24 + 0.26 * frac)
        d.line([(ax0, ay), (ax1, ay)], fill=warm, width=10)
        if frac > 0.8:
            _arrow_head(d, (ax0 + 28, ay), (ax0, ay), warm, size=20, width=8)
            _arrow_head(d, (ax1 - 28, ay), (ax1, ay), warm, size=20, width=8)
        _hand_tag(ov, x1 - 230, y0 + 76, "문 폭 850~900mm 실측!", YELLOW, INK, angle=2, font_size=34)

    elif mode in ("light_6500", "light_4000", "light_3000"):
        k_badge = {
            "light_6500": ("6500K · 밀키트/샐러드", BLUE, PAPER_WHITE, 0),
            "light_4000": ("4000K ★ 종합 반찬 표준", YELLOW, INK, 1),
            "light_3000": ("3000K · 전/튀김/구이", CORAL, PAPER_WHITE, 2),
        }[mode]
        klbl, kbf, kbt, ki = k_badge
        _hand_tag(ov, x0 + bw * (ki + 0.5) / 3.0, y1 - 54, klbl, kbf, kbt, angle=0, font_size=32)

    elif mode == "led_shadow":
        _hand_tag(ov, x0 + bw * 0.25, y1 - 54, "천장 1줄 → 아랫단 그늘", CORAL, PAPER_WHITE, angle=-1, font_size=32)
        if elapsed > 0.55:
            _hand_tag(ov, x0 + bw * 0.75, y1 - 54, "단별 LED → 전 단 환함 ✓", TEAL, PAPER_WHITE, angle=1, font_size=32)

    elif mode == "heat_in":
        _hand_tag(ov, x0 + bw * 0.25, y1 - 54, "실내 38°C↑ · 소음 · 에어컨 무력화", CORAL, PAPER_WHITE, angle=-1, font_size=30)

    elif mode == "heat_out":
        _hand_tag(ov, x0 + bw * 0.75, y1 - 54, "실내 22°C 쾌적 ✓ · 배관 30~70만", TEAL, PAPER_WHITE, angle=1, font_size=30)

    elif mode == "drain":
        _hand_tag(ov, x0 + bw * 0.25, y1 - 54, "자동 증발접시 (배수관 불필요)", YELLOW, INK, angle=-1, font_size=30)
        if elapsed > 0.55:
            _hand_tag(ov, x0 + bw * 0.75, y1 - 54, "바닥 배수관 직결 (위치 사전 확보)", BLUE, PAPER_WHITE, angle=1, font_size=30)

    elif mode == "summer_as":
        _hand_tag(ov, x0 + bw * 0.25, y1 - 54, "7~8월 폭염 고장 → 반찬 전량 폐기!", CORAL, PAPER_WHITE, angle=-1, font_size=30)
        if elapsed > 0.55:
            _hand_tag(ov, x0 + bw * 0.75, y1 - 54, "1년 무상 · 당일 출동 · 국산 부품 ✓", TEAL, PAPER_WHITE, angle=1, font_size=30)

    if lbl:
        _hand_tag(ov, cx, max(80, y0 - 44), lbl, bf, bt, angle=0, font_size=42)
    canvas.paste(ov, (0, 0), ov)


def _render_section_motion_30fps(plan, out_mp4):
    """30fps HTML5 Canvas + GSAP 물리 애니메이션(@thedalbee 종이 콜라주)로 섹션 영상을 렌더링한다."""
    import shutil
    hf_cmd = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
    tpl_html = C.WEBAPP / "hf_templates" / "motion_collage.html"
    if not hf_cmd.exists() or not tpl_html.exists():
        return None
    out_mp4 = Path(out_mp4)
    comp_id = f"mc_sec_{int(plan.get('section_idx', 0))+1:02d}"
    proj = out_mp4.parent / f"_mc_proj_{comp_id}"
    assets_dir = proj / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for src, dst_name in (
        (C.WEBAPP / "hf_templates" / "gsap.min.js", "gsap.min.js"),
        (C.WEBAPP / "fonts" / "Pretendard-ExtraBold.otf", "Pretendard-ExtraBold.otf"),
        (C.WEBAPP / "fonts" / "Pretendard-Black.otf", "Pretendard-Black.otf"),
    ):
        if src.exists():
            dst_f = assets_dir / dst_name
            if not dst_f.exists() or dst_f.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst_f)
    # 실사 투명 누끼 에셋 + 현장 스틸 + 전용 도해 카드를 assets/ 에 복사해 30fps 실사 모션그래픽에서 바로 사용
    work_dir = out_mp4.parent.parent.parent  # episodes/<ep>/work
    ep_dir = work_dir.parent
    for folder in (ep_dir / "showcase", work_dir / "explain_cards"):
        if folder.exists():
            for fp in folder.glob("*.png"):
                dst_f = assets_dir / fp.name
                if not dst_f.exists() or dst_f.stat().st_size != fp.stat().st_size:
                    shutil.copy2(fp, dst_f)
    stills_dir = work_dir / "stills_sdr"
    if stills_dir.exists():
        for idx_s, sp in enumerate(sorted(stills_dir.glob("*.jpg"))[:4], start=1):
            dst_f = assets_dir / f"still_{idx_s:02d}.jpg"
            if not dst_f.exists() or dst_f.stat().st_size != sp.stat().st_size:
                shutil.copy2(sp, dst_f)
    html = tpl_html.read_text(encoding="utf-8")
    html = html.replace("__COMP_ID__", comp_id)
    html = html.replace("__DUR__", f"{float(plan.get('seg_dur') or 10.0):.3f}")
    html = html.replace("__PLAN_JSON__", json.dumps(plan, ensure_ascii=False))
    (proj / "index.html").write_text(html, encoding="utf-8")
    tmp = out_mp4.with_name(out_mp4.stem + "_mc_part.mp4")
    r = subprocess.run(
        [str(hf_cmd), "render", str(proj), "-o", str(tmp), "--fps", "30", "--workers", "3", "--quality", "high"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=C.env(), creationflags=NOWIN, timeout=600,
    )
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 10_000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"30fps 물리 애니메이션 렌더 실패({comp_id}): {(r.stderr or r.stdout)[-400:]}")
    tmp.replace(out_mp4)
    return out_mp4


def render_section(plan, assets, out_mp4=None, only_states=None, boom_paths=None, photos=None, bgs=None):
    """상태 프레임을 그린다. only_states 가 없으면 30fps 물리 애니메이션 엔진으로 out_mp4 를 만든다."""
    if only_states is None and out_mp4 is not None:
        mc_res = _render_section_motion_30fps(plan, out_mp4)
        if mc_res is not None:
            return mc_res
    bgs = bgs if bgs is not None else {}

    def bg(kind, shapes):
        key = (kind, shapes and kind == "cream")
        if key not in bgs:
            bgs[key] = make_bg(kind, shapes)
        return bgs[key]

    paths = {s["id"]: s["paths"] for s in assets.get("show") or []}
    paths.update({"lex:" + k: v for k, v in (assets.get("lex") or {}).items()})
    raw = {}

    def stickers(key):
        if key not in raw:
            raw[key] = [Image.open(p).convert("RGBA") for p in paths[key]]
        return raw[key]

    brush = make_brush(w=1720, h=340, seed=5)
    built = []
    for sn, sc in enumerate(plan["scenes"]):
        items = []
        for ei, e in enumerate(sc["events"]):
            it = dict(e)
            if e["kind"] in ("cutout", "swap"):
                if e.get("key") not in paths:
                    continue
                it["imgs"] = [_fit(im, e["slot"]) for im in stickers(e["key"])]
                it["xy"] = (e["slot"][0], e["slot"][1])
            elif e["kind"] == "explain_card":
                cx, cy, bw, bh = e["slot"]
                it["imgs"] = _make_explain_card_layers(e["card_path"], bw, bh)
                it["xy"] = (cx, cy)
                it["card_wh"] = (bw, bh)
            elif e["kind"] == "typo_big":
                x0, y0, x1, y1 = TYPO_BIG_BOX
                im = make_collage_typo(e["text"], x1 - x0, y1 - y0, photos or [],
                                       seed=plan["section_idx"] + 4, outline=(sc["bg"] != "cream"))
                it["imgs"], it["xy"] = [im] * 3, ((x0 + x1) // 2, (y0 + y1) // 2)
            elif e["kind"] == "typo_sub":
                cx, cy, bw, bh = e["slot"]
                im = make_collage_typo(e["text"], bw, bh - 20, photos or [],
                                       seed=plan["section_idx"] + 14, outline=(sc["bg"] != "cream"))
                if any(x["kind"] == "linedots" for x in sc["events"]) and sc["type"] != "summary":
                    plate = K.torn_shape(im.width + 70, im.height + 24, CREAM, seed=61, rough=6)
                    plate.alpha_composite(im, (35, 12))
                    im = plate
                it["imgs"], it["xy"] = [im] * 3, (cx, cy)
            it["ei"] = ei
            it["frames"] = {}
            items.append(it)
        win = None
        v = sc.get("video")
        if v:
            _x, _y, ww, wh = v["win"]
            src = (boom_paths or {}).get(v["clip"], v["clip"])
            dur = media_duration(src) or 1.0
            vf = f"scale={ww}:{wh}:force_original_aspect_ratio=increase,crop={ww}:{wh}"
            t_off = sc["wipe"] if sc["wipe"] is not None else sc["t1"]
            first = grab_frame(src, 0.0, vf)
            last = grab_frame(src, max(0.0, (t_off - v["t_on"]) % dur), vf) or first
            win = {"first": _window_layers(v["win"], first), "last": _window_layers(v["win"], last),
                   "off": t_off, "on": v["t_on"], "xy": (v["win"][0] + ww // 2, v["win"][1] + wh // 2)}
        ld = None
        if any(i["kind"] == "linedots" for i in items):
            if sc["type"] == "summary":
                ld = make_line_dots((360, 1560), sc["bg"], with_line=False)
            else:
                ld = make_line_dots((310, 960, 1600), sc["bg"], with_line=True)
        built.append((items, win, ld))

    total = max(1, int(math.ceil(plan["seg_dur"] * STATE_FPS - 1e-6)))
    order = {"linedots": 0, "typo_big": 1, "explain_card": 2, "cutout": 3, "swap": 3, "typo_sub": 4, "explain": 5, "callout": 5, "circle": 6}

    def state(n):
        """(서명, 그리기 함수)"""
        t = n / STATE_FPS
        sn = 0
        for i, sc in enumerate(plan["scenes"]):
            if t >= sc["t0"] - 1e-6:
                sn = i
        sc = plan["scenes"][sn]
        items, win, ld = built[sn]
        boil = int(t * BOIL_FPS + 1e-6) % 3
        wipe = None
        if sc["wipe"] is not None and t >= sc["wipe"] - 1e-6:
            wipe = min(3, int((t - sc["wipe"]) * STATE_FPS + 1e-6))
        live = [i for i in items if t >= i["t"] - 1e-6]
        gone = {i["target"] for i in live if i["kind"] == "swap"}
        live = [i for i in live if i["ei"] not in gone]
        if sc["wipe"] is not None and not win and t >= sc["wipe"] - 2 / STATE_FPS - 1e-6:
            cuts = [i for i in live if i["kind"] in ("cutout", "swap")]
            if len(cuts) > 1:
                big = max(cuts, key=lambda i: i["imgs"][0].width * i["imgs"][0].height)
                live = [i for i in live if i is not big]
        draw = []
        for i in live:
            step = int(round((t - i["t"]) * STATE_FPS))
            if i["t"] <= sc["t0"] + 1e-6 or i["kind"] == "swap":
                step = 99  # 장면 첫 요소와 하드 스왑은 바로 놓인다
            if i["kind"] in ("explain", "callout", "explain_card"):
                step = int(t * BOIL_FPS + 1e-6)  # 6fps 애니메이션 위상
            else:
                step = min(step, 4 if i["kind"] == "circle" else 3)
            dy = int(round(1.5 * math.sin(2 * math.pi * (t + i["ei"] * 0.37)))) if "imgs" in i else 0
            draw.append((i, step, dy))
        draw.sort(key=lambda d: order[d[0]["kind"]])
        vstate = None
        if win:
            vstep = min(3, int(round((t - sc["t0"]) * STATE_FPS))) if sc["t0"] > 0 else 3
            vstate = (vstep, "first" if t < win["off"] - 1e-6 else "last")
        sig = (sn, boil, wipe, vstate, tuple((d[0]["ei"], d[1], d[2]) for d in draw))

        def paint():
            cv = bg(sc["bg"], _has_shapes(sc))[boil].copy()
            for i, step, _dy in draw:
                if i["kind"] == "linedots":
                    lay = ld if step >= 3 else _faded(ld, ENTER_ALPHA[step], 1.0)
                    cv.paste(lay, (0, 0), lay)
            if win:
                lay = win[vstate[1]][boil]
                if vstate[0] < 3:
                    lay = _faded(lay, ENTER_ALPHA[vstate[0]], ENTER_SCALE[vstate[0]])
                _blit(cv, lay, *win["xy"])
            for i, step, dy in draw:
                if "imgs" in i:
                    es = min(3, step)
                    key = (boil, es)
                    if key not in i["frames"]:
                        i["frames"][key] = _faded(i["imgs"][boil], ENTER_ALPHA[es], ENTER_SCALE[es])
                    _blit(cv, i["frames"][key], i["xy"][0], i["xy"][1] + dy)
                    if i["kind"] == "explain_card":
                        bw_c, bh_c = i["card_wh"]
                        draw_explain_card_callout(cv, i.get("mode"), i["xy"], bw_c, bh_c, sc["bg"],
                                                  max(0.0, t - i.get("hl_t", i["t"])), phase=step)
                elif i["kind"] == "explain":
                    tgt = next((d for d in draw if d[0]["ei"] == i.get("target")), None)
                    if tgt and "imgs" in tgt[0]:
                        im, (cx, cy) = tgt[0]["imgs"][0], tgt[0]["xy"]
                        box = (cx - im.width / 2, cy - im.height / 2, cx + im.width / 2, cy + im.height / 2)
                        ebox = None
                        if i.get("extra_target") is not None:
                            et = next((d for d in draw if d[0]["ei"] == i["extra_target"]), None)
                            if et and "imgs" in et[0]:
                                eim, (ecx, ecy) = et[0]["imgs"][0], et[0]["xy"]
                                ebox = (ecx - eim.width / 2, ecy - eim.height / 2,
                                        ecx + eim.width / 2, ecy + eim.height / 2)
                        draw_explain_overlay(cv, i.get("mode"), box, sc["bg"], step, max(0.0, t - i["t"]),
                                             extra_box=ebox, seed=plan["section_idx"] * 13 + sn)
                elif i["kind"] == "callout":
                    draw_callout_overlay(cv, i.get("chips") or [], t, sc["bg"], step)
                elif i["kind"] == "circle":
                    tgt = next((d for d in draw if d[0]["ei"] == i["target"]), None) or \
                        next((d for d in draw if d[0]["kind"] == "swap" and d[0]["target"] == i["target"]), None)
                    if tgt:
                        im, (cx, cy) = tgt[0]["imgs"][0], tgt[0]["xy"]
                        box = (cx - im.width / 2 - 24, cy - im.height / 2 - 24,
                               cx + im.width / 2 + 24, cy + im.height / 2 + 24)
                        draw_hand_circle(cv, box, sc["bg"], CIRCLE_FRAC[step], seed=plan["section_idx"] * 7 + sn)
            if wipe is not None:
                nxt = "olive" if sc["bg"] == "cream" else "cream"
                after = plan["scenes"][sn + 1] if sn + 1 < len(plan["scenes"]) else None
                bx = int(W * WIPE_FRAC[min(wipe, len(WIPE_FRAC) - 1)])
                panel = bg(nxt, _has_shapes(after))[boil].crop((0, 0, max(1, bx), H))
                by = H // 2 - brush.height // 2
                # @thedalbee t=3.5s 실측: 좌->우 새 배경 패널이 밀고 들어오며 선두 중앙에 거친 검정 마른붓이 붙어 쓸고 지나감
                if wipe < 3:
                    panel.paste(brush, (bx - brush.width + 80, by), brush)
                cv.paste(panel, (0, 0))
            return cv

        return sig, paint

    if only_states is not None:
        return [state(min(total - 1, max(0, n)))[1]() for n in only_states]

    out_mp4 = Path(out_mp4)
    tmp = out_mp4.with_name(out_mp4.stem + "_part.mp4")
    errf = out_mp4.with_suffix(".ffmpeg.log")
    with open(errf, "wb") as ef:
        proc = subprocess.Popen(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(STATE_FPS), "-i", "-", "-vf", "fps=30,format=yuv420p",
             "-t", f"{plan['seg_dur']:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", str(tmp)],
            stdin=subprocess.PIPE, stderr=ef, env=C.env(), creationflags=NOWIN)
        try:
            prev_sig, buf = None, b""
            for n in range(total):
                sig, paint = state(n)
                if sig != prev_sig:
                    buf, prev_sig = paint().tobytes(), sig
                proc.stdin.write(buf)
            proc.stdin.close()
            rc = proc.wait(timeout=600)
        except BaseException:
            proc.kill()
            raise
    if rc != 0:
        raise RuntimeError("콜라주 바탕 영상 인코딩 실패: " + errf.read_text(errors="replace")[-300:])
    errf.unlink(missing_ok=True)
    tmp.replace(out_mp4)
    return out_mp4


def ensure_boom(clip, timeline_dir):
    """짧은 실사 클립의 왕복(부메랑) 캐시."""
    clip = Path(clip)
    boom = Path(timeline_dir) / f"_boom_{clip.stem}.mp4"
    if not boom.exists() or boom.stat().st_size < 10_000:
        try:
            _run([C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip), "-filter_complex",
                  "[0:v]fps=30,scale='min(1920,iw)':-2,split[vf][vr];[vr]reverse[vrev];[vf][vrev]concat=n=2:v=1:a=0,format=yuv420p[vout]",
                  "-map", "[vout]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", "-an", str(boom)],
                 timeout=180)
        except Exception:
            boom.unlink(missing_ok=True)
            return clip
    return boom


def overlay_video(plan, base_mp4, out_mp4, boom_paths=None):
    """video 장면의 창에 실물 영상을 얹어 섹션 seg 1개를 만든다."""
    cmd = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(base_mp4)]
    chains, cur, k = [], "0:v", 0
    for sc in plan["scenes"]:
        v = sc.get("video")
        if not v:
            continue
        k += 1
        x, y, ww, wh = v["win"]
        t_on = v["t_on"]
        t_off = sc["wipe"] if sc["wipe"] is not None else sc["t1"]
        cmd += ["-stream_loop", "-1", "-t", f"{max(0.2, t_off - t_on) + 0.2:.3f}",
                "-i", str((boom_paths or {}).get(v["clip"], v["clip"]))]
        chains.append(f"[{k}:v]scale={ww}:{wh}:force_original_aspect_ratio=increase,crop={ww}:{wh},fps=30,"
                      f"setpts=PTS-STARTPTS+{t_on:.4f}/TB[v{k}]")
        chains.append(f"[{cur}][v{k}]overlay={x}:{y}:eof_action=pass:"
                      f"enable='between(t,{t_on:.4f},{t_off - 0.01:.4f})'[o{k}]")
        cur = f"o{k}"
    if k:
        cmd += ["-filter_complex", ";".join(chains) + f";[{cur}]format=yuv420p[outv]", "-map", "[outv]"]
    cmd += ["-t", f"{plan['seg_dur']:.3f}", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-an", str(out_mp4)]
    _run(cmd)
    return out_mp4


def make_preview(plan, assets, out_jpg, photos=None, boom_paths=None, bgs=None):
    sc = plan["scenes"][-1]
    end = sc["wipe"] if sc["wipe"] is not None else sc["t1"]
    n = int((end - 3 / STATE_FPS) * STATE_FPS)
    im = render_section(plan, assets, only_states=[n], photos=photos, boom_paths=boom_paths, bgs=bgs)[0]
    im.resize((640, 360), Image.LANCZOS).save(out_jpg, quality=88)
    return out_jpg
