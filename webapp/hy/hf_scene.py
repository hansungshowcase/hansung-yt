"""HyperFrames 실사 다큐멘터리 엔진(hf v4): 편별 명세(hf_spec.json) → 다크 스튜디오·광학 셰이더 HTML → GPU 렌더 → 실물 뷰포트 합성."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import collage_scene as CS
from . import common as C

TEMPLATE_VERSION = "6"
TPL = C.WEBAPP / "hf_templates"
VAULT = C.SOURCE / "real_rig_vault"
SDR_POOL = C.SOURCE / "sdr_pool"
NOWIN = 0x08000000 if sys.platform == "win32" else 0
FPS = 30
QUALITY = "looks"
WORKERS = 3
MAX_GAP = 4.0

# 템플릿별 실사 다큐멘터리 공용 볼트 자산 매핑
TEMPLATE_VAULT_ASSETS = {
    "airflow": (
        "p94_0.png", "p100_0.png", "p100_1.png", "p110_0.png",
        "vault_cutaway_shop.jpg", "vault_outdoor_unit.png", "vault_fan_blade.png",
        "vault_open_multideck.png", "vault_frost_overlay.png", "vault_hanwoo_macro.jpg",
        "macro_radiator_coil.jpg", "macro_controller_off.jpg", "macro_plug_220v.jpg",
        "macro_fan_slots.jpg", "macro_glass_shelf.jpg", "real_pack_meat.jpg",
    ),
    "floorplan": (
        "p93_2.jpg", "p94_0.png", "p103_0.png", "p110_0.png", "p110_2.png",
        "vault_iso_floor.jpg", "vault_meat_cartons.png", "macro_install_site.jpg",
    ),
    "glass_section": (
        "p94_0.png", "p110_2.png", "vault_hanwoo_macro.jpg", "real_beef_display.jpg",
        "macro_pair_glass.jpg", "macro_glass_shelf.jpg",
    ),
    "light_swatch": (
        "p100_0.png", "vault_hanwoo_macro.jpg", "real_beef_marbled.jpg",
        "real_beef_display.jpg", "macro_glass_shelf.jpg", "real_led_off.jpg", "real_led_on.jpg",
    ),
    "size_ruler": (
        "p94_0.png", "p110_0.png", "macro_tape_width.jpg", "macro_tape_height.jpg",
    ),
    "price_tags": (
        "p100_0.png", "p100_1.png", "p94_0.png", "macro_pair_glass.jpg",
        "macro_controller_off.jpg", "macro_radiator_coil.jpg", "vault_hanwoo_macro.jpg",
    ),
    "receipt_sum": (
        "vault_desk_slate.jpg", "macro_install_site.jpg", "macro_plug_220v.jpg", "p100_2.png",
    ),
    "secret_cards": (
        "p94_0.png", "macro_radiator_coil.jpg", "macro_pair_glass.jpg", "macro_install_site.jpg",
    ),
    "compare_2col": (
        "vault_hanwoo_macro.jpg", "real_pack_meat.jpg", "p94_0.png",
        "vault_outdoor_unit.png", "macro_plug_220v.jpg",
    ),
    "checklist": (
        "vault_desk_slate.jpg", "macro_pair_glass.jpg", "macro_radiator_coil.jpg",
    ),
    "chapter_title": (
        "macro_glass_shelf.jpg",
    ),
}


def load_base_spec(ep):
    p = C.ep_dir(ep) / "hf_spec.json"
    if p.exists():
        return C.read_json(p, None)
    auto_p = C.work_dir(ep) / "hf_spec_auto.json"
    return C.read_json(auto_p, None) if auto_p.exists() else None


def load_spec(ep):
    ov = C.work_dir(ep) / "hf_spec_override.json"
    if ov.exists():
        data = C.read_json(ov, None)
        if data:
            return data
    return load_base_spec(ep)


# ───────────────────────── 새 편 자동 명세 ─────────────────────────

def _fill_beats(beats, start, end, el):
    """비트 사이가 MAX_GAP 을 넘으면 강조 비트를 채운다."""
    out = sorted(beats, key=lambda b: b["at"])
    if not out or out[0]["at"] > start + 0.1:
        out.insert(0, {"at": start, "el": el})
    full = []
    for i, b in enumerate(out):
        full.append(b)
        nxt = out[i + 1]["at"] if i + 1 < len(out) else end
        t, last = b["at"], b["el"]
        while nxt - t > MAX_GAP - 0.2:
            t = round(t + 2.5, 3)
            if t >= nxt - 0.4:
                break
            full.append({"at": t, "el": last, "act": "hl"})
    return full


def _episode_still_files(ep) -> list[Path]:
    st_dir = C.work_dir(ep) / "stills_sdr"
    if st_dir.exists():
        return sorted(st_dir.glob("still_*.jpg"))
    return []


def _episode_still_file(ep, idx: int = 0) -> Path | None:
    cands = _episode_still_files(ep)
    if cands:
        return cands[idx % len(cands)]
    return None


_STRUCTURAL_HEADS = {
    "문제 공감", "이 영상을 보면 얻는 것", "핵심 실전 기준", "구독 유도", "내용 정리", "마무리", "도입", "인트로", "결론"
}

_LEAD_FILLER_RE = re.compile(
    r"^(?:대표님[,\s]*|그래서|근데|그런데|하지만|반대로|결국|만약|일단|먼저|또한|그리고|다만|단,|이때|특히|게다가|심지어|보통|사실|정작|실제로|"
    r"첫째[,\s]*|둘째[,\s]*|셋째[,\s]*|넷째[,\s]*|첫\s*번째(?:로|는)?[,\s]*|두\s*번째(?:로|는)?[,\s]*|세\s*번째(?:로|는)?[,\s]*|네\s*번째(?:로|는)?[,\s]*)\s*"
)
_TRAIL_STUB_RE = re.compile(
    r"(?:\s*(?:입니다|습니다|합니다|됩니다|있어요|없어요|거예요|겁니다|방식이에요|나옵니다|많습니다|좋습니다|같아요|거든요|잖아요|보세요|하세요|드릴게요|볼게요|주시고요|챙기세요|고르세요|확인하세요|보셔야|하셔야|않습니다|않아요|어울려요|어울립니다|낫습니다|높습니다|줄어들어요|살아요|줍니다|줘요)[.?!~]*)$"
)


def _clean_phrase(raw: str, max_chars: int = 20) -> str:
    s = re.sub(r"\s+", " ", str(raw or "")).strip(" .,·-—:;'\"")
    for _ in range(3):
        ns = _LEAD_FILLER_RE.sub("", s).strip(" .,·-—:;'\"")
        if ns == s:
            break
        s = ns
    s = _TRAIL_STUB_RE.sub("", s).strip(" .,·-—:;'\"")
    # 20자 초과 시 조사·쉼표·공백 경계에서 깔끔하게 자름
    if len(s) > max_chars:
        cut = s[:max_chars]
        sp = cut.rfind(" ")
        if sp >= max_chars // 2:
            cut = cut[:sp]
        s = cut.rstrip(" ,·-—을를이가은는의에도로와과")
    return s.strip()


def _distill_chips(g, max_items: int = 3, max_chars: int = 20) -> list[dict]:
    """자막 조각(g)을 레퍼런스 스타일의 완결된 핵심 키워드 칩 목록으로 정제한다 (자막 토막 복붙 방지)."""
    joined = " ".join(str(c.get("text") or "").strip() for c in (g or []) if str(c.get("text") or "").strip())
    # 문장/절 단위 분리
    parts = [p.strip() for p in re.split(r"[.?!]+|\s*,\s*", joined) if p.strip()]
    out = []
    seen = set()
    t0 = float(g[0]["start"]) if g else 0.0
    t1 = float(g[-1]["end"]) if g else (t0 + 3.0)
    span = max(0.6, t1 - t0)
    for idx_p, part in enumerate(parts):
        cleaned = _clean_phrase(part, max_chars=max_chars)
        if len(cleaned) < 4 or cleaned in seen:
            continue
        seen.add(cleaned)
        at = round(t0 + span * (len(out) / max(1, min(len(parts), max_items))), 3)
        out.append({"text": cleaned, "start": at})
        if len(out) >= max_items:
            break
    if not out:
        for c in (g or [])[:max_items]:
            cl = _clean_phrase(c.get("text") or "", max_chars=max_chars)
            if len(cl) >= 2 and cl not in seen:
                seen.add(cl)
                out.append({"text": cl, "start": float(c.get("start") or t0)})
    if not out:
        out = [{"text": "핵심 체크 포인트", "start": t0}]
    return out


def _clean_scene_title(clean_head: str, joined: str, sec_idx: int, k: int, is_summary: bool, is_ending: bool, total_secs: int) -> str:
    """'문제 공감' 같은 원고 구조 라벨 대신 레퍼런스급 장면별 핵심 헤드라인을 생성한다."""
    h = re.sub(r"\([^)]*\)", "", str(clean_head or "")).strip()
    if h and h not in _STRUCTURAL_HEADS and len(h) >= 4:
        if len(h) > 19:
            for sep in (" 선택과 ", "와 ", "과 ", " 및 "):
                if sep in h:
                    cand = h.split(sep)[0].strip()
                    if 5 <= len(cand) <= 19:
                        return cand
            # 공백 어절 경계에서만 안전하게 절단(단어 중간 절단 방지)
            words = h.split()
            acc = ""
            for w in words:
                nxt = (acc + " " + w).strip()
                if len(nxt) <= 19:
                    acc = nxt
                else:
                    break
            return acc if len(acc) >= 4 else h[:19]
        return h
    if sec_idx == 0:
        if re.search(r"350|550|견적|가격|만\s*원", joined):
            return "같은 규격, 왜 가격 다를까"
        if re.search(r"파는\s*곳|좋다고|안\s*알려", joined):
            return "파는 곳마다 안 알려 주는 것"
        if re.search(r"모양|금액|계약|전기세|수리비", joined):
            return "모양·금액만 보고 계약하면"
        return "쇼케이스 견적, 왜 다를까"
    if sec_idx == 1:
        if re.search(r"네\s*가지|4가지|기준", joined):
            return "계약 전 꼭 볼 4가지"
        return "영상 하나로 기준 끝내기"
    if is_summary:
        return "오늘 핵심 4가지 요약"
    if is_ending:
        return "성공적인 매장 오픈 응원"
    if total_secs >= 6 and sec_idx == total_secs - 3:
        return "돈 아끼는 실전 선택 기준"
    cl = _clean_phrase(joined, max_chars=18)
    return cl if len(cl) >= 4 else "핵심 선택 기준"


def _parse_checklist_items(joined: str, chips: list[dict]) -> list[dict]:
    """'첫째 … 둘째 … 셋째 …' 문장을 깔끔한 체크리스트 항목으로 분리한다."""
    m_parts = re.split(r"(?:첫째|둘째|셋째|넷째)[,\s:·]*", joined)
    raw_items = [x.strip() for x in m_parts[1:] if len(x.strip()) >= 4]
    if len(raw_items) >= 2:
        res = []
        for idx_r, raw in enumerate(raw_items[:4]):
            first_sent = re.split(r"[.?!]", raw)[0].strip()
            txt = _clean_phrase(first_sent, max_chars=24)
            if len(txt) >= 4:
                res.append({"el": f"p{len(res)}", "text": txt})
        if len(res) >= 2:
            return res
    return [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(chips[:3])]


def _parse_receipt_rows(joined: str, chips: list[dict]) -> list[dict]:
    """견적서 템플릿용 깔끔한 항목 리스트를 추출한다."""
    rows = []
    checks = [
        (r"부가세", "부가세 10% 별도 여부"),
        (r"운송비|트럭", "화물·트럭 운송비"),
        (r"안착비|인건비|앉혀", "매장 안착·설치 인건비"),
        (r"배관비|타공", "외치형 배관·타공비"),
        (r"총액|최종", "모든 비용 합친 최종 총액"),
    ]
    for pat, lbl in checks:
        if re.search(pat, joined):
            rows.append({"el": f"p{len(rows)}", "text": lbl})
        if len(rows) >= 4:
            break
    if len(rows) >= 2:
        return rows
    return [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(chips[:4])]


def _is_meat_episode(ep, sections=None) -> bool:
    from . import router as RT
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    cat = str((meta.get("quality_audit") or {}).get("category") or "")
    if not cat:
        kw = str(meta.get("keyword") or meta.get("chosen_title") or "")
        notes = " ".join(str(s.get("heading") or "") for s in (sections or [])[:4])
        cat = RT.classify_episode(kw, notes).category
    return cat in ("meat_counter", "meat_aging")


AUTO_SPEC_VER = "v6_ref_parity"


def _group_section_captions(caps, s0: float, s1: float, target_dur: float = 6.8, min_dur: float = 2.4):
    """자막 리스트를 기준 레퍼런스 호흡(평균 7~8초 장면 전환, 최소 2.2초 이상)에 맞춰 자연스럽게 묶는다."""
    groups, cur = [], []
    for c in caps:
        cur.append(c)
        if c["end"] - cur[0]["start"] >= target_dur:
            groups.append(cur)
            cur = []
    if cur:
        if groups and (s1 - cur[0]["start"]) < min_dur:
            groups[-1].extend(cur)
        else:
            groups.append(cur)
    if not groups:
        groups = [[{"start": s0, "end": max(s1, s0 + 2.4), "text": " "}]]

    merged = []
    for idx_g, g in enumerate(groups):
        ga = s0 if idx_g == 0 else g[0]["start"]
        gb = groups[idx_g + 1][0]["start"] if idx_g + 1 < len(groups) else s1
        if merged and (gb - ga) < 2.2:
            merged[-1].extend(g)
        else:
            merged.append(list(g))
    if len(merged) >= 2 and (merged[1][0]["start"] - s0) < 2.2:
        merged[0].extend(merged[1])
        del merged[1]
    return merged


def _make_real_cutin(clips, cursor: int, dur: float, win=None):
    """실물 쇼케이스 클립을 배정하되, 장면이 6.8초 이상이고 클립이 2개 이상이면 중간에 다른 각도로 한 번 더 전환한다."""
    if not clips:
        return None, cursor
    w_box = list(win or [90, 210, 1000, 640])
    c1 = clips[cursor % len(clips)]
    cursor += 1
    if dur >= 6.8 and len(clips) >= 2:
        c2 = clips[cursor % len(clips)]
        if c2 != c1:
            cursor += 1
            mid = round(dur * 0.52, 3)
            return [
                {"clip": c1, "win": w_box, "from": 0.0, "to": mid},
                {"clip": c2, "win": w_box, "from": mid, "to": round(dur, 3)},
            ], cursor
    return {"clip": c1, "win": w_box}, cursor


def auto_spec(ep, sections, timings, captions, clips=()):
    """손 명세가 없는 편: 기준 레퍼런스와 동일한 화면전환 주기(약 7초 안팎), 짧은 본론 챕터 오프너(2.5~4초),
    풍부한 실물 쇼케이스 교차 컷인(15~20회), 도메인 맞춤 비교 템플릿으로 자동 구성한다."""
    scenes = []
    is_meat = _is_meat_episode(ep, sections)
    ep_stills = _episode_still_files(ep)
    n_stills = len(ep_stills)
    still_cursor = 0

    def _next_hero():
        nonlocal still_cursor
        if n_stills > 0:
            idx = (still_cursor % n_stills) + 1
            still_cursor += 1
            return "ep_still.jpg" if idx == 1 else f"ep_still_{idx}.jpg"
        return "p100_0.png" if is_meat else "macro_glass_shelf.jpg"

    def _non_meat_props():
        if is_meat:
            return {}
        h1 = _next_hero()
        h2 = _next_hero() if n_stills >= 2 else h1
        return {"isMeat": False, "heroImg": h1, "heroImg2": h2}

    n_secs = len(timings)
    clip_cursor = 0

    def _short_tab_label(raw_h: str, idx_num: int) -> str:
        h0 = re.sub(r"\([^)]*\)", "", raw_h).strip()
        pairs = [
            (r"미닫이|오픈형|규격|사이즈|동선", "외형 · 규격"),
            (r"조명|색온도|주광색|주백색|전구색|LED", "조명 · 색온도"),
            (r"직냉|간냉|냉각|성에", "냉각 · 제상"),
            (r"열선|페어|유리|선반", "유리 · 구조"),
            (r"실외기|내치|외치|배수", "실외기 · 배수"),
            (r"총액|본체값|부가세|운송|수리|보증", "총액 · 수리망"),
        ]
        for pat, lbl in pairs:
            if re.search(pat, h0):
                return lbl
        toks = [w.rstrip("을를이가은는과와로에") for w in re.findall(r"[가-힣A-Za-z0-9]{2,6}", h0)]
        toks = [t for t in toks if len(t) >= 2 and t not in ("선택법", "기준", "방법", "확인", "맞추는", "만드는", "보이는", "살리는", "피하는")]
        if len(toks) >= 2:
            return f"{toks[0]} · {toks[1]}"[:10]
        return toks[0][:8] if toks else f"기준 {idx_num}"

    body_card_labels = []
    if n_secs >= 6 and sections:
        for bi in range(2, n_secs - 3):
            bh = CS._clean_heading(sections[min(bi, len(sections) - 1)].get("heading") or "")
            bh = re.sub(r"^[①-⑩]\s*", "", bh).strip()
            short_bh = _short_tab_label(bh, bi - 1)
            nums = "①②③④⑤⑥"
            mark = nums[bi - 2] if (bi - 2) < len(nums) else f"{bi - 1}."
            body_card_labels.append(f"{mark} {short_bh}")
    if len(body_card_labels) < 4:
        body_card_labels = ["① 외형 · 규격", "② 핵심 사양", "③ 설치 · 배수", "④ 총액 · 수리망"]

    for i, st in enumerate(timings):
        s0 = float(st["start_sec"])
        s1 = float(timings[i + 1]["start_sec"]) if i + 1 < n_secs else float(st["end_sec"])
        sidx = int(st.get("section_idx", i))
        heading = CS._clean_heading(sections[min(sidx, len(sections) - 1)].get("heading") or "") if sections else ""
        clean_head = re.sub(r"^[①-⑩]\s*", "", heading).strip()
        caps = [c for c in captions if s0 - 0.05 <= c["start"] < s1 - 0.05]

        is_body_sec = (n_secs >= 6 and 2 <= i < n_secs - 3)
        is_summary_sec = ("정리" in heading or "요약" in heading)
        is_ending_sec = ("마무리" in heading or (n_secs >= 6 and i == n_secs - 1))

        # 1) 내용 정리 섹션: 첫째/둘째/셋째/넷째 흐름에 맞춰 4단계 summary_grid(focus 1..4) 구성
        if is_summary_sec and caps and (s1 - s0) >= 10.0:
            sum_groups = []
            cur_sg = []
            for c in caps:
                if cur_sg and re.search(r"^(?:둘째|셋째|넷째)", c["text"].strip()):
                    sum_groups.append(cur_sg)
                    cur_sg = [c]
                else:
                    cur_sg.append(c)
            if cur_sg:
                sum_groups.append(cur_sg)
            if len(sum_groups) < 2:
                sum_groups = _group_section_captions(caps, s0, s1, target_dur=max(5.0, (s1 - s0) / 4.0), min_dur=2.4)

            valid_sg = []
            for idx_sg, g in enumerate(sum_groups):
                ga = s0 if idx_sg == 0 else g[0]["start"]
                gb = sum_groups[idx_sg + 1][0]["start"] if idx_sg + 1 < len(sum_groups) else s1
                if valid_sg and (gb - ga) < 2.2:
                    valid_sg[-1].extend(g)
                else:
                    valid_sg.append(list(g))
            if len(valid_sg) >= 2 and (valid_sg[1][0]["start"] - s0) < 2.2:
                valid_sg[0].extend(valid_sg[1])
                del valid_sg[1]

            for k_sg, g in enumerate(valid_sg):
                a = s0 if k_sg == 0 else g[0]["start"]
                b = valid_sg[k_sg + 1][0]["start"] if k_sg + 1 < len(valid_sg) else s1
                picks = g[:: max(1, (len(g) + 3) // 4)][:4]
                sid = f"a{len(scenes)+1:03d}"
                foc = min(4, k_sg + 1)
                real_sg = None
                if clips and k_sg == min(2, len(valid_sg) - 1) and (b - a) >= 4.0:
                    real_sg, clip_cursor = _make_real_cutin(clips, clip_cursor, round(b - a, 3), win=[1160, 215, 670, 610])
                chips_sg = _distill_chips(g, max_items=3, max_chars=24)
                props = {
                    "focus": foc,
                    "cards": body_card_labels[:4],
                    "rows": [{"el": f"p{n}", "text": c["text"], "color": "good" if n == len(chips_sg) - 1 else ""} for n, c in enumerate(chips_sg)],
                }
                beats = [{"at": a, "el": "panel"}] + [
                    {"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips_sg)
                ]
                scenes.append({
                    "id": sid, "start": round(a, 3), "end": round(b, 3), "template": "summary_grid",
                    "bg": "cream" if len(scenes) % 2 == 0 else "olive",
                    "intro": "brush" if k_sg == 0 else "snap", "grow": False, "props": props,
                    "beats": _fill_beats(beats, round(a, 3), round(b, 3), "panel"),
                    "real": real_sg,
                })
            continue

        # 2) 본론 섹션(①~④)은 앞 2.4~4.0초만 짧은 chapter_title 로 분리하고 곧바로 본론 도식·실물로 전환
        chap_group = None
        rem_caps = list(caps)
        rem_s0 = s0
        if is_body_sec and len(caps) >= 3 and (s1 - s0) >= 8.0:
            acc = []
            for idx_c, c in enumerate(caps[:3]):
                acc.append(c)
                nxt_start = caps[idx_c + 1]["start"] if idx_c + 1 < len(caps) else s1
                if (nxt_start - s0) >= 2.4 and (s1 - nxt_start) >= 3.2:
                    if (nxt_start - s0) <= 4.4 or idx_c == 0:
                        chap_group = list(acc)
                        rem_caps = caps[idx_c + 1:]
                        rem_s0 = nxt_start
                    break

        groups = _group_section_captions(rem_caps, rem_s0, s1, target_dur=6.8, min_dur=2.4)
        if chap_group:
            groups = [chap_group] + groups

        # 본론마다 최소 2회(그 외 섹션은 최소 1회) 실물 쇼케이스 컷인이 고르게 들어가도록 슬롯 예약
        real_slots = set()
        if clips and len(groups) >= 2:
            if is_body_sec:
                s_idx_a = min(2, len(groups) - 1)
                real_slots.add(s_idx_a)
                if len(groups) >= 4:
                    real_slots.add(len(groups) - 1 if (len(groups) - 1) != s_idx_a else len(groups) - 2)
            elif i == 0:
                real_slots.add(len(groups) - 1)
            elif not is_ending_sec and i != 1:
                real_slots.add(len(groups) - 1)

        for k, g in enumerate(groups):
            a = s0 if k == 0 else g[0]["start"]
            b = groups[k + 1][0]["start"] if k + 1 < len(groups) else s1
            dur_sc = round(b - a, 3)
            picks = g[:: max(1, (len(g) + 3) // 4)][:4]
            chips = _distill_chips(g, max_items=3, max_chars=22)
            joined = " ".join(c["text"] for c in g)
            sid = f"a{len(scenes)+1:03d}"
            real = None
            sc_title = _clean_scene_title(clean_head, joined, i, k, is_summary_sec, is_ending_sec, n_secs)
            nm_extra = _non_meat_props()

            if chap_group and k == 0:
                tpl = "chapter_title"
                raw_kw = [t.rstrip("을를이가은는과와로에") for t in re.findall(r"[가-힣A-Za-z0-9]{2,6}", sc_title)]
                kw_toks = [t for t in raw_kw if len(t) >= 2 and t not in ("선택법", "기준", "방법", "확인", "맞추는", "선택", "피하는", "살리는", "보이는", "좁은")][:2]
                if len(kw_toks) < 2:
                    kw_toks = [c["text"][:8] for c in chips[:2]]
                props = {
                    "num": str(max(1, i - 1)),
                    "title": sc_title,
                    "parts": [{"el": f"p{n}", "text": tx, "type": "chip"} for n, tx in enumerate(kw_toks[:2])],
                }
                beats = [{"at": a, "el": "title"}] + [
                    {"at": min(b - 0.35, a + 0.45 * (n + 1)), "el": f"p{n}"} for n, _ in enumerate(kw_toks[:2])
                ]
                scenes.append({
                    "id": sid, "start": round(a, 3), "end": round(b, 3), "template": tpl,
                    "bg": "cream" if len(scenes) % 2 == 0 else "olive",
                    "intro": "brush", "grow": False, "props": props,
                    "typo": kw_toks[0][:2] if kw_toks else "",
                    "shapes": True,
                    "beats": _fill_beats(beats, round(a, 3), round(b, 3), "title"),
                    "real": None,
                })
                continue

            # 3) 오프닝 가격 격차 카드 (350만 vs 550만 등 두 금액 비교 시)
            prev_tpl = scenes[-1]["template"] if scenes else ""
            price_nums = [int(m) for m in re.findall(r"(\d{2,4})\s*만\s*원", joined)]
            if i == 0 and len(price_nums) >= 2 and price_nums[0] != price_nums[1]:
                tpl = "price_tags"
                lo_p, hi_p = min(price_nums[:2]), max(price_nums[:2])
                props = {
                    "title": "같은 6자(1800mm)인데",
                    "left": {"value": lo_p, "unit": "만 원", "src": "p100_1.png" if is_meat else nm_extra.get("heroImg", "ep_still.jpg")},
                    "right": {"value": hi_p, "unit": "만 원+", "src": "p100_0.png" if is_meat else nm_extra.get("heroImg2", "ep_still.jpg")},
                    "why": "왜?",
                    **nm_extra,
                }
                beats = [
                    {"at": a, "el": "cut"},
                    {"at": min(b - 0.9, a + max(0.5, dur_sc * 0.28)), "el": "left", "sfx": True},
                    {"at": min(b - 0.6, a + max(1.0, dur_sc * 0.56)), "el": "right", "sfx": True},
                    {"at": min(b - 0.35, a + max(1.4, dur_sc * 0.78)), "el": "why"},
                ]
            # 4) 약속 섹션 마지막: 4가지 시크릿 오픈 카드
            elif i == 1 and n_secs >= 6 and k == len(groups) - 1 and dur_sc >= 2.6:
                tpl = "secret_cards"
                clean_hints = [re.sub(r"^[①-⑩]\s*", "", x).strip() for x in body_card_labels[:4]]
                props = {"title": "계약 전 꼭 볼 4가지", "count": 4, "hints": clean_hints, "start": "지금 바로 시작합니다", **nm_extra}
                beats = [
                    {"at": a, "el": "c1", "sfx": True},
                    {"at": min(b - 0.9, a + dur_sc * 0.20), "el": "c2"},
                    {"at": min(b - 0.7, a + dur_sc * 0.38), "el": "c3"},
                    {"at": min(b - 0.5, a + dur_sc * 0.56), "el": "c4"},
                    {"at": min(b - 0.32, a + dur_sc * 0.78), "el": "start", "sfx": True},
                ]
            # 5) 마무리 마지막 장면: 풀프레임 실물 쇼케이스 엔딩
            elif clips and is_ending_sec and k == len(groups) - 1:
                tpl = "real_full"
                props = {"band": [{"el": f"p{n}", "text": c["text"], "type": "chip", "color": "yellow" if n == 0 else ""} for n, c in enumerate(chips[:3])]}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips[:3])]
                real, clip_cursor = _make_real_cutin(clips, clip_cursor, dur_sc, win=[74, 54, 1772, 610])
            # 6) 예약된 실물 쇼케이스 컷인 슬롯 (기준 레퍼런스처럼 섹션마다 실물 영상이 시원하게 교차 등장)
            elif clips and k in real_slots:
                tpl = "real_split"
                props = {
                    "title": sc_title,
                    "right": [{"el": f"p{n}", "text": c["text"], "type": "stamp" if n == len(chips) - 1 else "chip", "color": "yellow" if n == 0 else ""} for n, c in enumerate(chips)],
                }
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n in (0, len(chips) - 1)} for n, c in enumerate(chips)]
                real, clip_cursor = _make_real_cutin(clips, clip_cursor, dur_sc, win=[90, 210, 1000, 640])
            # 7) 도메인 맞춤 설명 그래픽 템플릿 (동일 도표 연속 중복 방지)
            elif is_body_sec and prev_tpl != "size_ruler" and re.search(r"1200|1500|1800|2400|한\s*자|여섯\s*자", joined) and re.search(r"밀리|센티|규격|사이즈|자", joined):
                tpl = "size_ruler"
                props = {
                    "title": "기성 규격 치수 비교 (1자 = 30cm)",
                    "bars": [
                        {"el": "b4", "label": "4자", "mm": 1200},
                        {"el": "b5", "label": "5자", "mm": 1500},
                        {"el": "b6", "label": "6자", "mm": 1800},
                        {"el": "b8", "label": "8자", "mm": 2400},
                    ],
                    "notes": [{"el": f"n{n}", "text": c["text"], "type": "stamp" if n == 0 else "chip", "color": "good" if n else ""} for n, c in enumerate(chips[:2])],
                    **nm_extra,
                }
                beats = [
                    {"at": a, "el": "ruler"},
                    {"at": min(b - 1.1, a + dur_sc * 0.18), "el": "b4"},
                    {"at": min(b - 0.9, a + dur_sc * 0.32), "el": "b5"},
                    {"at": min(b - 0.7, a + dur_sc * 0.46), "el": "b6", "sfx": True},
                    {"at": min(b - 0.5, a + dur_sc * 0.62), "el": "b8"},
                ] + [{"at": min(b - 0.32, a + dur_sc * (0.76 + 0.1 * n)), "el": f"n{n}"} for n in range(len(chips[:2]))]
            elif prev_tpl != "light_swatch" and re.search(r"주광색|주백색|전구색|켈빈|색온도|조명|엘이디|LED|연색", joined):
                tpl = "light_swatch"
                if (not is_meat) and re.search(r"주광색|주백색|전구색|켈빈|색온도", joined) and not re.search(r"아랫단|그늘|천장에만", joined):
                    props = {
                        "title": "반찬·매장별 LED 색온도 비교",
                        "panels": [
                            {"el": "p_day", "mode": "daylight", "items": [{"el": "i_day", "text": "6000~6500K 밀키트·샐러드", "type": "chip"}]},
                            {"el": "p_neu", "mode": "neutral", "items": [{"el": "i_neu", "text": "4000K 종합 반찬가게 표준", "type": "chip", "color": "good"}]},
                            {"el": "p_wrm", "mode": "warm", "items": [{"el": "i_wrm", "text": "3000K 전·구이·튀김 윤기", "type": "chip", "color": "yellow"}]},
                        ],
                        **nm_extra,
                    }
                    beats = [
                        {"at": a, "el": "p_day", "sfx": True},
                        {"at": min(b - 1.1, a + dur_sc * 0.22), "el": "i_day"},
                        {"at": min(b - 0.9, a + dur_sc * 0.42), "el": "p_neu", "sfx": True},
                        {"at": min(b - 0.7, a + dur_sc * 0.58), "el": "i_neu"},
                        {"at": min(b - 0.5, a + dur_sc * 0.74), "el": "p_wrm", "sfx": True},
                        {"at": min(b - 0.32, a + dur_sc * 0.88), "el": "i_wrm"},
                    ]
                else:
                    sw_mode = "good" if is_meat else "shelf"
                    props = {
                        "title": "아랫단 그늘 막는 단별 LED" if sw_mode == "shelf" else sc_title,
                        "panels": [{"el": "p0", "mode": sw_mode, "items": [{"el": f"p0_{n}", "text": c["text"], "type": "chip"} for n, c in enumerate(chips[:2])]}],
                        **nm_extra,
                    }
                    beats = [{"at": a, "el": "p0", "sfx": True}]
                    if sw_mode == "shelf":
                        beats.extend([
                            {"at": min(b - 0.9, a + dur_sc * 0.28), "el": "shelf1"},
                            {"at": min(b - 0.65, a + dur_sc * 0.50), "el": "shelf2"},
                            {"at": min(b - 0.45, a + dur_sc * 0.70), "el": "shelf3"},
                        ])
                    beats.extend([{"at": min(b - 0.32, c["start"] if n else a + 0.5), "el": f"p0_{n}"} for n, c in enumerate(chips[:2])])
            elif prev_tpl != "receipt_sum" and re.search(r"부가세|운송비|안착비|총액|견적서", joined):
                tpl = "receipt_sum"
                r_rows = _parse_receipt_rows(joined, chips)
                props = {"title": "견적서 최종 안착 총액 비교", "rows": r_rows,
                         "labels": [{"el": "tot", "type": "stamp", "text": "최종 총액 비교"}], **nm_extra}
                beats = [{"at": min(b - 0.45, a + dur_sc * (n / max(1, len(r_rows) + 1))), "el": r["el"], "sfx": n == 0} for n, r in enumerate(r_rows)] + [
                    {"at": min(b - 0.32, a + dur_sc * 0.82), "el": "tot", "sfx": True}
                ]
            elif re.search(r"페어|열선|결로|김서림", joined):
                tpl = "glass_section"
                props = {"title": sc_title, "variant": "pair" if "페어" in joined or "열선" in joined else "single",
                         "labels": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(chips[:3])], **nm_extra}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips[:3])]
            elif re.search(r"직냉|간냉|성에|실외기|내치|외치|오픈형|대면형|찬\s*바람|열기", joined):
                tpl = "airflow"
                var_m = ("fan" if "간냉" in joined else "direct_frost" if "성에" in joined else "direct" if "직냉" in joined
                         else "cond_out" if "외치" in joined else "cond_in" if "내치" in joined or "열기" in joined
                         else "open" if "오픈형" in joined or "찬 바람 막" in joined else "closed")
                props = {"title": sc_title, "variant": var_m,
                         "labels": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(chips[:3])], **nm_extra}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips[:3])]
            elif re.search(r"목공|출입문|문\s*폭|통로|배수|증발접시|재고", joined):
                tpl = "floorplan"
                var_f = ("door" if "출입문" in joined or "문 폭" in joined else "aisle" if "통로" in joined or "배수" in joined or "증발접시" in joined
                         else "wall_gap" if "목공" in joined or "벽" in joined else "storage")
                props = {"title": sc_title, "variant": var_f,
                         "labels": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(chips[:3])], **nm_extra}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips[:3])]
            elif prev_tpl != "checklist" and re.search(r"첫째|둘째|셋째", joined):
                tpl = "checklist"
                chk_items = _parse_checklist_items(joined, chips)
                props = {"title": "계약 전 필수 확인 3가지", "items": chk_items, **nm_extra}
                beats = [{"at": min(b - 0.35, a + dur_sc * (n / max(1, len(chk_items)))), "el": it["el"], "sfx": n == 0} for n, it in enumerate(chk_items)]
            elif len(chips) > 1 and re.search(r"vs|반대로|차이|비교", joined):
                tpl = "compare_2col"
                half = (len(chips) + 1) // 2
                m_vs = re.search(r"([가-힣A-Za-z0-9·\s]{2,10})\s+vs\s+([가-힣A-Za-z0-9·\s]{2,10})", f"{clean_head} {joined}", re.I)
                head_l = m_vs.group(1).strip() if m_vs else "비교 기준 A"
                head_r = m_vs.group(2).strip() if m_vs else "비교 기준 B"
                props = {"title": sc_title, **nm_extra}
                for side, part, off in (("left", chips[:half], 0), ("right", chips[half:], half)):
                    props[side] = {"head": head_l if side == "left" else head_r,
                                   "items": [{"el": f"p{off + n}", "text": c["text"]} for n, c in enumerate(part)]}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips)]
            else:
                # 레퍼런스 스타일 2단 구성(좌측 실물 쇼케이스 사진 + 우측 핵심 키워드 칩) — 거대 흰 텍스트 박스 덤프 폐지
                tpl = "kinetic"
                cut_img = _next_hero()
                props = {
                    "title": sc_title,
                    "left": [{"el": "cut", "type": "cut", "src": cut_img, "height": 520}],
                    "right": [{"el": f"p{n}", "type": "stamp" if (n == len(chips) - 1 and len(chips) >= 2) else "chip",
                               "text": c["text"], "color": "yellow" if n == 0 else ""} for n, c in enumerate(chips)],
                }
                beats = [{"at": a, "el": "cut"}] + [
                    {"at": a + 0.18 if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(chips)
                ]

            scenes.append({
                "id": sid, "start": round(a, 3), "end": round(b, 3), "template": tpl,
                "bg": "cream" if len(scenes) % 2 == 0 else "olive",
                "intro": "snap" if k % 2 else "slide",
                "grow": tpl == "kinetic", "props": props,
                "shapes": (len(scenes) % 3 == 0),
                "beats": _fill_beats(beats, round(a, 3), round(b, 3), beats[0]["el"]),
                "real": real,
            })
    return {"version": 1, "fps": FPS, "timebase": "live", "scenes": scenes}


# ───────────────────────── 시각·검증 ─────────────────────────

def _norm(s):
    return re.sub(r"[\s,.?!~'\"]", "", s or "")


def resolve_times(spec, words, timings=None):
    """anchor 낱말을 words.json 초성 발화 시각(-67ms)으로 바꾸고 프레임 경계에 맞춘다. 장면 경계(start/end)는 바꾸지 않는다."""
    out = json.loads(json.dumps(spec))
    fps = int(out.get("fps") or FPS)
    for sc in out["scenes"]:
        for b in sc["beats"]:
            a = _norm(b.get("anchor"))
            if a:
                cand = [w for w in words if a in _norm(w["w"]) and abs(w["start"] - b["at"]) <= 3.0]
                if cand:
                    hit = min(cand, key=lambda w: abs(w["start"] - b["at"]))["start"] - 0.067
                    b["at"] = min(max(hit, sc["start"]), sc["end"] - 0.3)
            b["at"] = round(round(b["at"] * fps) / fps, 4)
        sc["beats"].sort(key=lambda b: b["at"])
    return out


def scene_frames(scene, fps=FPS):
    return int(round(scene["end"] * fps) - round(scene["start"] * fps))


def _resolve_photo_path(ep, name):
    m_st = re.fullmatch(r"ep_still(?:_(\d+))?\.jpg", str(name or ""))
    if m_st:
        idx = (int(m_st.group(1)) - 1) if m_st.group(1) else 0
        st = _episode_still_file(ep, idx)
        if st and st.exists():
            return st
    for base in (showcase_dir(ep), VAULT / "plates", VAULT / "parts", VAULT):
        p = base / name
        if p.exists():
            return p
    return showcase_dir(ep) / name


def validate_spec(spec, total_dur, timings, photos_dir=None):
    bad = []
    sc = spec.get("scenes") or []
    if not sc:
        return ["장면이 없습니다"]
    if abs(sc[0]["start"]) > 0.001:
        bad.append("첫 장면이 0초가 아닙니다")
    for a, b in zip(sc, sc[1:]):
        if abs(a["end"] - b["start"]) > 0.001:
            bad.append(f"{a['id']}→{b['id']} 빈틈/겹침")
    if abs(sc[-1]["end"] - total_dur) > 0.05:
        bad.append(f"끝 시각 {sc[-1]['end']} != {total_dur}")
    starts = [s["start"] for s in sc]
    for t in timings:
        if not any(abs(float(t["start_sec"]) - x) <= 0.001 for x in starts):
            bad.append(f"섹션 경계 {t['start_sec']} 에서 시작하는 장면 없음")
    for s in sc:
        if not (TPL / f"t_{s['template']}.js").exists():
            bad.append(f"{s['id']} 템플릿 없음 {s['template']}")
        if s["end"] - s["start"] < 2.0:
            bad.append(f"{s['id']} 장면이 2초보다 짧음")
        if photos_dir:
            for n in _all_photos(s):
                ep_still_ok = (
                    bool(re.fullmatch(r"ep_still(?:_\d+)?\.jpg", str(n or "")))
                    and (photos_dir.parent / "work" / "stills_sdr").exists()
                    and any((photos_dir.parent / "work" / "stills_sdr").glob("still_*.jpg"))
                )
                if not (
                    ep_still_ok
                    or (photos_dir / n).exists()
                    or (VAULT / "plates" / n).exists()
                    or (VAULT / "parts" / n).exists()
                    or (VAULT / n).exists()
                ):
                    bad.append(f"{s['id']} 사진 없음 {n}")
        for ph in s.get("photos") or []:
            dock = ph.get("dock")
            if dock and dock[1] + dock[2] / 2 > 890:
                bad.append(f"{s['id']} 사진 {ph['src']} 이 자막 영역 침범({dock[1] + dock[2] / 2:.0f})")
        ats = sorted(b["at"] for b in s["beats"])
        if not ats or ats[0] - s["start"] > 0.1:
            bad.append(f"{s['id']} 첫 비트 늦음")
        for x, y in zip(ats, ats[1:] + [s["end"]]):
            if y - x > MAX_GAP + 0.05:
                bad.append(f"{s['id']} 비트 간격 {y - x:.2f}초 ({x:.2f})")
        if ats and (ats[0] < s["start"] - 0.05 or ats[-1] > s["end"] - 0.1):
            bad.append(f"{s['id']} 비트가 장면 밖")
    return bad


# ───────────────────────── 말속도 시각 사상 ─────────────────────────

def map_spec(spec, tmap, mt=None):
    """기준 시각으로 적힌 손 명세를 빠른 나레이션 시각으로 옮긴다. 원본 명세는 바꾸지 않는다."""
    out = json.loads(json.dumps(spec))
    if out.get("timebase") == "live" or not tmap:
        return out
    if mt is None:
        from . import tempo as T
        mt = T.map_time
    fps = int(out.get("fps") or FPS)

    def f(t):
        return round(mt(float(t), tmap), 3)

    for sc in out["scenes"]:
        s0 = float(sc["start"])
        sc["start"], sc["end"] = f(s0), f(sc["end"])
        for r in _reals(sc):
            for k in ("from", "to"):
                if r.get(k) is not None:
                    r[k] = round(f(s0 + float(r[k])) - sc["start"], 3)
        for ph in sc.get("photos") or []:
            for d in [ph, ph.get("circle") or {}] + list(ph.get("swap") or []):
                if d.get("at") is not None:
                    d["at"] = f(d["at"])
        beats = sorted(sc["beats"], key=lambda b: b["at"])
        for b in beats:
            b["at"] = f(b["at"])
        sc["beats"] = _tidy_beats(beats, sc["start"], sc["end"], fps)
    return out


def _tidy_beats(beats, start, end, fps=FPS):
    """사상·낱말 맞춤 뒤: 비트를 장면 안에 가두고, 너무 붙은 비트를 벌리고, 겹친 강조는 지운다."""
    out = []
    for b in sorted(beats, key=lambda b: b["at"]):
        b["at"] = min(max(b["at"], start), end - 0.3)
        if b.get("act") == "hl" and any(p["el"] == b["el"] and b["at"] - p["at"] < 0.6 for p in out):
            continue
        if out and b["at"] > start + 0.001 and out[-1]["el"] != b["el"] and -0.001 < b["at"] - out[-1]["at"] < 0.18:
            b["at"] = min(out[-1]["at"] + 0.18, end - 0.3)
        b["at"] = round(round(b["at"] * fps) / fps, 4)
        out.append(b)
    return out


# ───────────────────────── 무손실 실물 자산 & 스튜디오 배경 ─────────────────────────

CROP_TOP = {}
TYPO_PAD = 0.12


def showcase_dir(ep):
    return C.ep_dir(ep) / "showcase"


def photo_sources(node):
    """장면 안의 사진 파일 이름(src/heroImg/heroImg2/caseImg/openImg). 실물 창의 img 는 따로 합성하므로 제외한다."""
    out = set()

    def walk(n):
        if isinstance(n, dict):
            for ik in ("src", "heroImg", "heroImg2", "caseImg", "openImg"):
                if isinstance(n.get(ik), str) and n.get(ik):
                    out.add(n[ik])
            for k, v in n.items():
                if k != "real":
                    walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(node)
    return sorted(out)


def _all_photos(scene):
    return photo_sources(scene) + [r["img"] for r in _reals(scene) if r.get("img")]


def _stk_paths(ep, name):
    d = C.work_dir(ep) / "hf" / "_stk_v4"
    return [d / f"{Path(name).stem}_v0.png"]


_STK_LOCK = threading.Lock()


def prepare_stickers(ep, names):
    """종이 테두리 훼손 없이 원본 무손실 실사(투명 누끼 PNG 또는 라운드 글래스 베젤 실사 플레이트)를 준비한다."""
    from PIL import Image, ImageDraw
    with _STK_LOCK:
        for name in names:
            src = _resolve_photo_path(ep, name)
            out = _stk_paths(ep, name)[0]
            if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            im = Image.open(src)
            has_alpha = im.mode in ("RGBA", "LA") or ("transparency" in im.info)
            im = im.convert("RGBA")
            cut = CROP_TOP.get(name)
            if cut:
                im = im.crop((0, int(im.height * cut), im.width, im.height))
            if im.height > 960:
                im.thumbnail((int(960 * im.width / im.height), 960), Image.LANCZOS)
            if not has_alpha or src.suffix.lower() in (".jpg", ".jpeg"):
                mask = Image.new("L", im.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=22, fill=255)
                im.putalpha(mask)
                rim = Image.new("RGBA", im.size, (0, 0, 0, 0))
                ImageDraw.Draw(rim).rounded_rectangle(
                    (1, 1, im.width - 2, im.height - 2), radius=21, outline=(226, 232, 240, 95), width=2
                )
                im = Image.alpha_composite(im, rim)
            im.save(out)


def _typo_file(ep, scene):
    """챕터 오프너용 메탈릭 다크 스튜디오 워드마크 생성 (오려붙이기 종이 콜라주 폐기)."""
    text = scene.get("typo")
    if not text:
        return None
    tag = hashlib.sha1(f"v4|{text}|{TYPO_PAD}".encode("utf-8")).hexdigest()[:8]
    p = C.work_dir(ep) / "hf" / "_typo_v4" / f"{scene['id']}_{tag}.png"
    if not p.exists():
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
        p.parent.mkdir(parents=True, exist_ok=True)
        W, H = 1690, 330
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        font_p = C.WEBAPP / "fonts" / "Pretendard-ExtraBold.otf"
        if not font_p.exists():
            font_p = C.FONT_DIR / "Pretendard-ExtraBold.otf"
        fnt = ImageFont.truetype(str(font_p), 210)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        bb = gd.textbbox((0, 0), text, font=fnt)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx, ty = (W - tw) // 2, (H - th) // 2 - 12
        gd.text((tx, ty), text, font=fnt, fill=(56, 189, 248, 70))
        glow = glow.filter(ImageFilter.GaussianBlur(18))
        im = Image.alpha_composite(im, glow)
        d = ImageDraw.Draw(im)
        d.text((tx, ty), text, font=fnt, fill=(30, 41, 59, 170), stroke_width=3, stroke_fill=(148, 163, 184, 110))
        im.save(p)
    return p


def _asset_info(ep, scene):
    from PIL import Image
    names = photo_sources(scene)
    if not names:
        return {}
    prepare_stickers(ep, names)
    info = {}
    for n in names:
        with Image.open(_stk_paths(ep, n)[0]) as im:
            info[n] = {"stem": Path(n).stem, "ar": round(im.width / im.height, 4)}
    return info


def _photo_data(scene, info):
    dur = scene["end"] - scene["start"]

    def rel(t, tail):
        return round(min(max(0.0, float(t) - scene["start"]), max(0.0, dur - tail)), 4)

    out = []
    for ph in scene.get("photos") or []:
        q = json.loads(json.dumps(ph))
        q["at"] = rel(q.get("at", scene["start"]), 0.4)
        for sw in q.get("swap") or []:
            sw["at"] = rel(sw["at"], 0.2)
        c = q.get("circle")
        if c:
            c["at"] = rel(c.get("at", scene["start"]), 0.4)
            if q.get("big"):
                c["at"] = round(min(max(c["at"], q["at"] + float(q.get("hold") or 0.8) + 0.3), max(0.0, dur - 0.4)), 4)
            cx, cy, h = q.get("dock") or q["big"]
            w = h * info.get(q["src"], {}).get("ar", 1.0)
            pts = CS.circle_points((cx - w * .56, cy - h * .54, cx + w * .56, cy + h * .54), 1.6, seed=5)
            c["d"] = "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in pts)
        out.append(q)
    return out


# ───────────────────────── HTML·렌더 ─────────────────────────

def _read(name):
    return (TPL / name).read_text(encoding="utf-8")


def build_scene_html(scene, prev_bg, asset_names=None, info=None):
    dur = scene_frames(scene) / FPS
    rel = [dict(b, at=round(max(0.0, b["at"] - scene["start"]), 4)) for b in scene["beats"]]
    data = {"id": scene["id"], "dur": round(dur, 4), "props": scene["props"], "beats": rel,
            "intro": scene.get("intro") or "snap", "grow": bool(scene.get("grow")), "real": _reals(scene) or None,
            "rig": scene.get("rig") or None,
            "cutout": (asset_names or {}).get("cutout", "cutout.png"),
            "info": info or {}, "photos": _photo_data(scene, info or {}), "typo": bool(scene.get("typo")),
            "lineDots": bool(scene.get("line_dots"))}
    html = _read("scene.html")
    for k, v in (("/*__BASE_CSS__*/", _read("base.css")), ("__ID__", scene["id"]), ("__DUR__", f"{dur:.4f}"),
                 ("__BG__", (scene.get("bg") or "cream") + ("_s" if scene.get("shapes") else "")), ("__PREV__", prev_bg or "olive"),
                 ("/*__BASE_JS__*/", _read("base.js")),
                 ("/*__TEMPLATE_JS__*/", _read(f"t_{scene['template']}.js")),
                 ("/*__SCENE_JSON__*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))):
        html = html.replace(k, v)
    return html


def _reals(scene):
    r = scene.get("real")
    if not r:
        return []
    return r if isinstance(r, list) else [r]


def scene_cache_key(scene, fps=FPS, quality=QUALITY, prev_bg="", ep=None):
    h = hashlib.sha1()
    if scene.get("typo"):
        h.update(f"typo-v4|{TYPO_PAD}".encode())
    if ep:
        for n in _all_photos(scene):
            p = _resolve_photo_path(ep, n)
            if p.exists():
                st = p.stat()
                h.update(f"{n}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8"))
    h.update(json.dumps(scene, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for n in ("scene.html", "base.css", "base.js", f"t_{scene['template']}.js"):
        h.update(_read(n).encode("utf-8"))
    h.update(f"{TEMPLATE_VERSION}|{fps}|{quality}|{prev_bg}".encode())
    return h.hexdigest()


def _cli():
    if os.name == "nt":
        glob_cli = Path.home() / "AppData" / "Roaming" / "npm" / "hyperframes.cmd"
        if glob_cli.exists():
            return glob_cli
    return C.HYPERFRAMES / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")


def _cutout_file(ep):
    for fn in ("p94_0.png", "ep_case.png"):
        p = showcase_dir(ep) / fn
        if p.exists():
            return p
    d = C.work_dir(ep) / "cutouts"
    cand = sorted(d.glob("clip_*_v0.png"))
    if cand:
        return cand[0]
    if not _is_meat_episode(ep):
        st = _episode_still_file(ep, 0)
        if st and st.exists():
            return st
    fb = VAULT / "parts" / "p94_0.png"
    return fb if fb.exists() else None


def _make_studio_bg(kind):
    """3.5% 미세 필름 그레인 + 스튜디오 라디얼 조명 + 반사 호라이즌을 가진 1920x1080 다큐멘터리 배경 생성."""
    import numpy as np
    from PIL import Image
    W, H = 1920, 1080
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.62)
    ny = (yy - H * 0.36) / (H * 0.58)
    dist2 = nx * nx + ny * ny
    glow = np.exp(-dist2 * 1.15)

    if kind == "cream":
        base = np.array([9.0, 14.0, 22.0], dtype=np.float32)
        key = np.array([28.0, 41.0, 60.0], dtype=np.float32)
    else:
        base = np.array([10.0, 13.0, 19.0], dtype=np.float32)
        key = np.array([30.0, 38.0, 50.0], dtype=np.float32)

    img = base[None, None, :] + glow[:, :, None] * (key - base)[None, None, :]

    # 스튜디오 바닥 반사 호라이즌 (y=775 아래 은은한 스테인리스 반사광)
    floor_mask = np.clip((yy - 775.0) / 305.0, 0.0, 1.0)
    img += (1.0 - floor_mask)[:, :, None] * (yy > 775)[:, :, None] * np.array([6.0, 9.0, 14.0])
    horizon = np.exp(-((yy - 775.0) / 2.2) ** 2)
    img += horizon[:, :, None] * np.array([22.0, 32.0, 46.0])

    if kind == "olive":
        # 정밀 엔지니어링 밀리미터 그리드 (미세 4% 불투명도)
        gx = ((xx.astype(np.int32) % 60) == 0).astype(np.float32)
        gy = ((yy.astype(np.int32) % 60) == 0).astype(np.float32)
        grid = np.clip(gx + gy, 0.0, 1.0) * (1.0 - floor_mask * 0.7)
        img += grid[:, :, None] * np.array([7.0, 10.0, 15.0])

    # 시드 고정 3.5% 필름 그레인 (H.264 다크 밴딩 완벽 방지)
    rng = np.random.default_rng(401 if kind == "cream" else 402)
    grain = rng.normal(0.0, 2.8, size=(H, W, 1)).astype(np.float32)
    img = np.clip(img + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(img, mode="RGB")


def _prepare_backgrounds(ep):
    root = C.work_dir(ep) / "hf"
    root.mkdir(parents=True, exist_ok=True)
    for kind in ("cream", "olive"):
        p = root / f"_bg5_{kind}.png"
        if not p.exists():
            CS.make_bg(kind, shapes=False)[0].convert("RGB").save(p)
        ps = root / f"_bg5_{kind}_s.png"
        if not ps.exists():
            CS.make_bg(kind, shapes=True)[0].convert("RGB").save(ps)
    if not (root / "_dots.png").exists():
        CS.make_line_dots().save(root / "_dots.png")
    if not (root / "_brush.png").exists():
        CS.make_brush().save(root / "_brush.png")
    return root


def _prev_bg(spec, i):
    return spec["scenes"][i - 1].get("bg", "cream") if i else "olive"


def _run_tree(cmd, timeout, env):
    p = subprocess.Popen(cmd, cwd=str(C.HYPERFRAMES), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace", creationflags=NOWIN, env=env)
    try:
        o, e = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)
        else:
            p.kill()
        o, e = p.communicate()
        return subprocess.CompletedProcess(cmd, 1, o, (e or "") + " (시간 초과)")
    return subprocess.CompletedProcess(cmd, p.returncode, o, e)


def _copy_vault_asset(ep, name, dst_dir):
    dst = dst_dir / name
    if dst.exists():
        return
    src = _resolve_photo_path(ep, name)
    if src.exists():
        C.link_or_copy(src, dst)


def _run_ffmpeg_with_fallback(base_cmd_before_enc, enc_args, tail_args):
    cmd = list(base_cmd_before_enc) + list(enc_args) + list(tail_args)
    r = subprocess.run(cmd, capture_output=True, env=C.env(), creationflags=NOWIN)
    if r.returncode == 0:
        return
    if "h264_nvenc" in enc_args:
        cpu_cmd = list(base_cmd_before_enc) + ["-c:v", "libx264", "-preset", "fast", "-crf", "18"] + list(tail_args)
        subprocess.run(cpu_cmd, check=True, env=C.env(), creationflags=NOWIN)
        return
    raise subprocess.CalledProcessError(r.returncode, cmd, output=r.stdout, stderr=r.stderr)


def render_scene(ep, scene, prev_bg, fps=FPS, quality=QUALITY, log=print):
    root = _prepare_backgrounds(ep)
    d = root / scene["id"]
    assets = d / "assets"
    out = d / "out.mp4"
    key_f = d / "out.key"
    key = scene_cache_key(scene, fps, quality, prev_bg, ep)
    if out.exists() and key_f.exists() and key_f.read_text().strip() == key:
        return out
    assets.mkdir(parents=True, exist_ok=True)
    key_f.unlink(missing_ok=True)
    for fn in ("Pretendard-Bold.otf", "Pretendard-ExtraBold.otf"):
        src = C.WEBAPP / "fonts" / fn
        C.link_or_copy(src if src.exists() else C.FONT_DIR / fn, assets / fn)
    C.link_or_copy(TPL / "gsap.min.js", assets / "gsap.min.js")
    for kind in ("cream", "olive"):
        C.link_or_copy(root / f"_bg5_{kind}.png", assets / f"bg_{kind}.png")
        C.link_or_copy(root / f"_bg5_{kind}_s.png", assets / f"bg_{kind}_s.png")
    if (root / "_dots.png").exists():
        C.link_or_copy(root / "_dots.png", assets / "dots.png")
    if (root / "_brush.png").exists():
        C.link_or_copy(root / "_brush.png", assets / "brush.png")
    info = _asset_info(ep, scene)
    for n in info:
        for f in _stk_paths(ep, n):
            C.link_or_copy(f, assets / f.name)
        _copy_vault_asset(ep, n, assets)
    for vname in TEMPLATE_VAULT_ASSETS.get(scene["template"], ()):
        _copy_vault_asset(ep, vname, assets)
    if (scene.get("props") or {}).get("isMeat") is False:
        ep_sts = _episode_still_files(ep)
        for st_i, ep_st in enumerate(ep_sts):
            if ep_st.exists():
                C.link_or_copy(ep_st, assets / ("ep_still.jpg" if st_i == 0 else f"ep_still_{st_i + 1}.jpg"))
    rig = scene.get("rig") or {}
    for rk in ("plate", "hero", "secondary", "loupe"):
        if isinstance(rig.get(rk), str):
            _copy_vault_asset(ep, rig[rk], assets)
    for rp in rig.get("assets") or []:
        if isinstance(rp, str):
            _copy_vault_asset(ep, rp, assets)
    typo = _typo_file(ep, scene)
    if typo:
        C.link_or_copy(typo, assets / "typo.png")
    cut = _cutout_file(ep)
    if cut:
        C.link_or_copy(cut, assets / "cutout.png")
    C.atomic_write_text(d / "index.html", build_scene_html(scene, prev_bg, {"cutout": "cutout.png"}, info))
    env = C.env()
    env["HYPERFRAMES_RENDER_LOCK"] = "off"
    limit = scene_frames(scene, fps) / 2 + 130
    err = ""
    for attempt in range(2):
        cmd = [
            str(_cli()), "render", str(d), "--format", "mp4", "-o", str(out), "--fps", str(fps),
            "--quality", quality, "--browser-gpu", "--workers", "2", "--quiet", "--no-best-effort",
        ]
        r = _run_tree(cmd, limit * (attempt + 1), env)
        if r.returncode == 0 and out.exists() and out.stat().st_size > 10_000:
            key_f.write_text(key)
            return out
        err = (r.stderr or r.stdout or "")[-1500:]
        log(f"hf 장면 {scene['id']} 렌더 재시도({attempt + 1}): {err[-300:]}")
    raise RuntimeError(f"HyperFrames 장면 {scene['id']} 렌더 실패: {err}")


def _find_clip(ep, clip):
    for d in (C.work_dir(ep) / "sdr", SDR_POOL):
        if d.exists():
            exact = d / f"{clip}_sdr.mp4"
            if exact.exists():
                return exact
            hit = sorted(p for p in d.glob(f"*{clip}_sdr.mp4") if "_override_" not in p.name)
            if hit:
                return hit[0]
    # 에피소드 지정 원본(내 컴퓨터 업로드 영상 포함) 및 드라이브 폴더에서 찾아 즉시 BT.709 SDR 변환·캐싱
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    ep_srcs = [Path(p) for p in (meta.get("source_videos") or []) if p and Path(p).exists() and clip in Path(p).stem]
    up_srcs = (
        sorted(p for p in C.UPLOADS.iterdir() if p.is_file() and clip in p.stem)
        if getattr(C, "UPLOADS", None) and C.UPLOADS.exists()
        else []
    )
    cand = ep_srcs + up_srcs + sorted(
        list(C.SOURCE.glob(f"drive_*/{clip}.MOV"))
        + list(C.SOURCE.glob(f"drive_*/{clip}.mov"))
        + list(C.SOURCE.glob(f"drive_*/{clip}.mp4"))
    )
    if cand:
        from . import stages as S
        src = cand[0]
        SDR_POOL.mkdir(parents=True, exist_ok=True)
        dst = SDR_POOL / f"{src.stem}_sdr.mp4"
        vf = S.HDR_TO_SDR_FILTER if S._is_hdr_video(src) else S.SDR_GRADE_FILTER
        _run_ffmpeg_with_fallback(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-vf", vf + ",fps=30"],
            C.h264_enc_args(cq=18),
            ["-an", str(dst)],
        )
        return dst
    raise RuntimeError(f"실물 영상 {clip} 이 work/sdr 또는 source/sdr_pool 에 없습니다")


def _ensure_round_mask(w, h, radius=16):
    mdir = VAULT / "_masks"
    mdir.mkdir(parents=True, exist_ok=True)
    mp = mdir / f"mask_{w}x{h}_r{radius}.png"
    if not mp.exists():
        from PIL import Image, ImageDraw
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
        im.save(mp)
    return mp


def overlay_real(ep, scene, hf_mp4, out_mp4, log=print):
    """다크 스튜디오 모니터 베젤 안에 라운드 마스크 처리된 실물 촬영 영상을 심리스 합성한다."""
    reals = _reals(scene)
    n = scene_frames(scene)
    cmd = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(hf_mp4)]
    mask_inputs = {}
    inp_idx = 1
    real_inp_map = []
    for r in reals:
        if r.get("img"):
            cmd += ["-i", str(_resolve_photo_path(ep, r["img"]))]
        else:
            cmd += ["-stream_loop", "-1", "-ss", f"{float(r.get('ss') or 0):.2f}", "-i", str(_find_clip(ep, r["clip"]))]
        v_i = inp_idx
        inp_idx += 1
        w, h = r["win"][2], r["win"][3]
        if (w, h) not in mask_inputs:
            mp = _ensure_round_mask(w, h, 16)
            cmd += ["-loop", "1", "-i", str(mp)]
            mask_inputs[(w, h)] = inp_idx
            inp_idx += 1
        real_inp_map.append((r, v_i, mask_inputs[(w, h)]))

    chain = []
    used_masks = {wh: 0 for wh in mask_inputs}
    total_masks = {}
    for r, _vi, mi in real_inp_map:
        total_masks[mi] = total_masks.get(mi, 0) + 1
    for mi, cnt in total_masks.items():
        if cnt > 1:
            outs = "".join(f"[mk_{mi}_{k}]" for k in range(cnt))
            chain.append(f"[{mi}:v]format=gray,split={cnt}{outs}")
        else:
            chain.append(f"[{mi}:v]format=gray[mk_{mi}_0]")

    last = "[0:v]"
    mask_cursor = {}
    for idx_r, (r, v_i, m_i) in enumerate(real_inp_map, 1):
        x, y, w, h = r["win"]
        a = float(r.get("from") or 0)
        b = float(r.get("to") or n / FPS + 1)
        mc = mask_cursor.get(m_i, 0)
        mask_cursor[m_i] = mc + 1
        mk_lbl = f"[mk_{m_i}_{mc}]"
        if r.get("img"):
            src = (
                f"[{v_i}:v]scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},"
                f"zoompan=z='1+0.07*on/{n}':x='(iw-iw/zoom)*(0.5+0.18*on/{n})':y='(ih-ih/zoom)/2'"
                f":d={n}:s={w}x{h}:fps={FPS},format=rgba,setpts=PTS-STARTPTS+{a}/TB[rv{idx_r}]"
            )
        else:
            src = (
                f"[{v_i}:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"format=rgba,setpts=PTS-STARTPTS+{a}/TB[rv{idx_r}]"
            )
        chain.append(src)
        chain.append(f"[rv{idx_r}]{mk_lbl}alphamerge[va{idx_r}]")
        chain.append(f"{last}[va{idx_r}]overlay={x}:{y}:eof_action=pass:enable='gte(t,{a})*lt(t,{b})'[o{idx_r}]")
        last = f"[o{idx_r}]"

    base_cmd = cmd + ["-filter_complex", ";".join(chain), "-map", last, "-frames:v", str(n), "-an"]
    _run_ffmpeg_with_fallback(
        base_cmd,
        C.h264_enc_args(cq=18),
        ["-pix_fmt", "yuv420p", "-r", str(FPS), str(out_mp4)],
    )
    return Path(out_mp4)


def resolve_spec_obj(ep, raw_spec, timings=None):
    w = C.work_dir(ep)
    if timings is None:
        timings = C.read_json(w / "section_timing.json", []) or []
        if isinstance(timings, dict):
            timings = timings.get("sections") or []
    spec = json.loads(json.dumps(raw_spec))
    words = C.read_json(w / "words.json", []) or []
    tmap_f = w / "tempo" / "tempo_map.json"
    if spec.get("timebase") != "live" and tmap_f.exists():
        spec = map_spec(spec, C.read_json(tmap_f, None))
    spec = resolve_times(spec, words, timings)
    for sc in spec["scenes"]:
        sc["beats"] = _tidy_beats(sc["beats"], sc["start"], sc["end"])
    bad = validate_spec(spec, float(timings[-1]["end_sec"]), timings, showcase_dir(ep))
    return spec, timings, bad


def _auto_spec_sig(ep, timings, clips) -> str:
    payload = json.dumps({
        "ver": AUTO_SPEC_VER,
        "timings": [(round(float(t.get("start_sec") or 0), 3), round(float(t.get("end_sec") or 0), 3)) for t in (timings or [])],
        "script_sha1": hashlib.sha1(C_read_script(ep).encode("utf-8", errors="ignore")).hexdigest()[:16],
        "clips": list(clips or []),
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _load_resolved(ep):
    w = C.work_dir(ep)
    timings = C.read_json(w / "section_timing.json", []) or []
    if isinstance(timings, dict):
        timings = timings.get("sections") or []
    ov_p = w / "hf_spec_override.json"
    if ov_p.exists():
        ov_raw = C.read_json(ov_p, None)
        if ov_raw and timings:
            spec_ov, timings_ov, bad_ov = resolve_spec_obj(ep, ov_raw, timings)
            if not bad_ov:
                return spec_ov, timings_ov
    hand_p = C.ep_dir(ep) / "hf_spec.json"
    spec = load_base_spec(ep)
    if not hand_p.exists():
        from . import stages as S
        sections = S._parse_script_sections_full(C_read_script(ep))
        if not timings:
            timings = S._load_or_estimate_section_timings(ep, sections)
        raw_sdr = [p for p in (w / "sdr").glob("*_sdr.mp4") if "_override_" not in p.name] if (w / "sdr").exists() else []
        clips = sorted({
            (m.group(1) if m else p.stem[:-4])
            for p in raw_sdr
            for m in [re.match(r"^sec\d+_\d+_(.+)_sdr$", p.stem)]
            if (m.group(1) if m else p.stem[:-4])
        })
        want_sig = _auto_spec_sig(ep, timings, clips)
        if not spec or spec.get("auto_sig") != want_sig:
            spec = auto_spec(ep, sections, timings, CS.parse_srt(w / "narration.srt"), clips)
            spec["auto_sig"] = want_sig
            C.write_json(w / "hf_spec_auto.json", spec)
    spec, timings, bad = resolve_spec_obj(ep, spec, timings)
    if bad:
        raise RuntimeError("hf 장면 명세 위반: " + " / ".join(bad[:12]))
    return spec, timings


def C_read_script(ep):
    from . import episodes as E
    return E.read_script(ep)


def _produce(ep, spec, i, fps, quality, log):
    sc = spec["scenes"][i]
    mp4 = render_scene(ep, sc, _prev_bg(spec, i), fps, quality, log)
    if _reals(sc):
        comp = mp4.parent / "real_v4.mp4"
        return overlay_real(ep, sc, mp4, comp, log)
    return mp4


def render_all(ep, log=print, workers=WORKERS, fps=None, quality=None, only=None):
    fps, quality = fps or FPS, quality or QUALITY
    t0 = time.time()
    spec, _timings = _load_resolved(ep)
    _prepare_backgrounds(ep)
    idx = [i for i, s in enumerate(spec["scenes"]) if only is None or s["id"] in only]
    cached = 0
    for i in idx:
        d = C.work_dir(ep) / "hf" / spec["scenes"][i]["id"]
        k = d / "out.key"
        if k.exists() and k.read_text().strip() == scene_cache_key(spec["scenes"][i], fps, quality, _prev_bg(spec, i), ep):
            cached += 1
    idx.sort(key=lambda i: -scene_frames(spec["scenes"][i]))
    failed = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(render_scene, ep, spec["scenes"][i], _prev_bg(spec, i), fps, quality, log): i for i in idx}
        for n, f in enumerate(as_completed(futs), 1):
            sid = spec["scenes"][futs[f]]["id"]
            try:
                f.result()
                log(f"hf 장면 {sid} 렌더 완료 ({n}/{len(idx)}, {time.time() - t0:.0f}초)")
            except Exception as e:
                failed.append(f"{sid}: {e}")
                log(f"hf 장면 {sid} 실패: {str(e)[:400]}")
    if failed:
        raise RuntimeError("hf 렌더 실패 장면: " + " | ".join(x[:200] for x in failed))
    return {"scenes": len(idx), "cached": cached, "sec": round(time.time() - t0, 1)}


def _section_range(idx, timings):
    s0 = float(timings[idx]["start_sec"])
    s1 = float(timings[idx + 1]["start_sec"]) if idx + 1 < len(timings) else float(timings[idx]["end_sec"])
    return s0, s1


def section_scene_indexes(spec, idx, timings):
    s0, s1 = _section_range(idx, timings)
    return [i for i, s in enumerate(spec["scenes"]) if s0 - 0.001 <= s["start"] < s1 - 0.001]


def render_section_scenes(ep, idx, section_timings, log=print):
    spec, _t = _load_resolved(ep)
    ids = {spec["scenes"][i]["id"] for i in section_scene_indexes(spec, idx, section_timings)}
    return render_all(ep, log, only=ids)


def sfx_times(spec, indexes, section_start, min_gap=1.2):
    raw = []
    for i in indexes:
        s = spec["scenes"][i]
        raw.append(s["start"])
        raw += [b["at"] for b in s["beats"] if b.get("sfx")]
    out = []
    for t in sorted(raw):
        r = t - section_start
        if not out or r - out[-1] >= min_gap:
            out.append(round(r, 3))
    return out


def build_section_segment(ep, idx, section_timings, log=print):
    spec, _t = _load_resolved(ep)
    w = C.work_dir(ep)
    tdir = w / "timeline"
    tdir.mkdir(parents=True, exist_ok=True)
    indexes = section_scene_indexes(spec, idx, section_timings)
    parts = [_produce(ep, spec, i, FPS, QUALITY, log) for i in indexes]
    lst = tdir / f"hf_concat_{idx+1:02d}.txt"
    lst.write_text("\n".join(f"file '{str(p.resolve()).replace(chr(92), '/')}'" for p in parts), encoding="utf-8")
    seg = tdir / f"seg_{idx+1:02d}_b1_hf.mp4"
    frames = sum(scene_frames(spec["scenes"][i]) for i in indexes)
    _run_ffmpeg_with_fallback(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-vf", f"fps={FPS},format=yuv420p", "-frames:v", str(frames), "-an"],
        C.h264_enc_args(cq=18),
        [str(seg)],
    )
    s0, _s1 = _section_range(idx, section_timings)
    log(f"hf 섹션 {idx+1} 세그먼트 {len(parts)}장면 · {frames}프레임")
    return seg, sfx_times(spec, indexes, s0), round(frames / FPS, 3)
