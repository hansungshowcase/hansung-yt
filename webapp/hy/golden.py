# -*- coding: utf-8 -*-
"""대표님 확정(컨펌 완료) 기준본 자동 축적 및 전 단계 프롬프트·설정 주입 엔진.

역할:
1. 모든 회차(`episodes/epNN`)에서 대표님이 직접 컨펌 완료(`confirm.* == True`, `section_confirms.* == True`)한
   제목, 썸네일 문구(A/B/C 중 선택안), 전체 대본 및 개별 컨펌 파트, 유튜브 SEO 설명란·태그·고정 댓글,
   영상 렌더링 스타일(`produce_style_overrides`)을 전수 수집해 `research/confirmed_golden_bank.json`에 동기화한다.
2. 새 회차(`ep03+`) 생성이나 제목·썸네일·대본 부분 재작업, 유튜브 SEO 생성 시 이 확정 기준본을
   프롬프트 최상단 골든 앵커(Few-Shot Reference)와 기본 설정값으로 자동 주입하여 작업물 품질을 일정하게 유지한다.
"""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any

from . import common as C
from . import episodes as E
from . import rules as R

GOLDEN_BANK_PATH = C.ROOT / "research" / "confirmed_golden_bank.json"

DEFAULT_PRODUCE_STYLE = {
    "visual_engine": "collage",
    "narration_tempo": 1.10,
    "narration_max_gap": 0.20,
    "narration_section_pause": 0.38,
}


def _split_clean_script_blocks(md: str) -> list[dict[str, str]]:
    main_body = R._script_main_body(md or "")
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    out: list[dict[str, str]] = []
    for idx, blk in enumerate(blocks):
        first_ln = blk.splitlines()[0].lstrip("# ").strip() if blk.splitlines() else f"{idx + 1}번 파트"
        if "근거" in first_ln or "확인이 필요한 사실" in first_ln:
            continue
        dlg = R._extract_dialogue_only(blk)
        out.append({"index": idx, "heading": first_ln, "dialogue": dlg})
    return out


def collect_confirmed_golden_bank(persist: bool = False) -> dict[str, Any]:
    """현재 `episodes/`의 컨펌 완료 항목과 기존 `confirmed_golden_bank.json`을 병합해 최신 기준본 사전을 반환한다."""
    prev = C.read_json(GOLDEN_BANK_PATH, {}) if GOLDEN_BANK_PATH.exists() else {}
    titles_by_ep: dict[str, dict[str, Any]] = {
        str(it.get("ep")): it for it in (prev.get("confirmed_titles") or []) if isinstance(it, dict) and it.get("ep")
    }
    thumbs_by_ep: dict[str, dict[str, Any]] = {
        str(it.get("ep")): it for it in (prev.get("confirmed_thumbs") or []) if isinstance(it, dict) and it.get("ep")
    }
    scripts_by_ep: dict[str, dict[str, Any]] = {
        str(it.get("ep")): it for it in (prev.get("confirmed_scripts") or []) if isinstance(it, dict) and it.get("ep")
    }
    sections_by_key: dict[str, dict[str, Any]] = {
        f"{it.get('ep')}:{it.get('index')}": it
        for it in (prev.get("confirmed_sections") or [])
        if isinstance(it, dict) and it.get("ep") is not None
    }
    seo_by_ep: dict[str, dict[str, Any]] = {
        str(it.get("ep")): it for it in (prev.get("confirmed_seo") or []) if isinstance(it, dict) and it.get("ep")
    }
    latest_style = dict(prev.get("produce_style_overrides") or DEFAULT_PRODUCE_STYLE)

    live_eps = E.list_eps()
    for ep in live_eps:
        mp = C.ep_dir(ep) / "meta.json"
        if not mp.exists():
            continue
        meta = C.read_json(mp, {}) or {}
        if meta.get("gen_state") == "running":
            continue
        md = E.read_script(ep)
        cfm = meta.get("confirm") or {}
        kw = str(meta.get("keyword") or "").strip()
        chosen_title = str(meta.get("chosen_title") or E.title_of(md) or "").strip()

        # 1) 확정 제목 동기화 (컨펌 해제된 경우 현재 회차 항목 제거)
        if cfm.get("title") and chosen_title:
            titles_by_ep[ep] = {
                "ep": ep,
                "keyword": kw,
                "title": chosen_title,
            }
        else:
            titles_by_ep.pop(ep, None)

        # 2) 확정 썸네일 동기화
        if cfm.get("thumb"):
            chosen_tid = str(meta.get("chosen_thumb") or "A").upper()
            tvs = meta.get("thumb_variants") or []
            chosen_tv = next((v for v in tvs if str(v.get("id")).upper() == chosen_tid), tvs[0] if tvs else None)
            if isinstance(chosen_tv, dict):
                thumbs_by_ep[ep] = {
                    "ep": ep,
                    "keyword": kw,
                    "variant_id": chosen_tid,
                    "label": str(chosen_tv.get("label") or "박사"),
                    "quote_white": str(chosen_tv.get("quote_white") or ""),
                    "quote_green": str(chosen_tv.get("quote_green") or ""),
                    "line1": str(chosen_tv.get("line1") or ""),
                    "line2": str(chosen_tv.get("line2") or ""),
                    "line2_color": str(chosen_tv.get("line2_color") or "MINT"),
                }
        else:
            thumbs_by_ep.pop(ep, None)

        # 3) 확정 전체 대본 및 파트별 컨펌 동기화
        blocks = _split_clean_script_blocks(md)
        sec_cfm = meta.get("section_confirms") or {}
        # 현재 회차의 기존 섹션 기록 초기화 후 최신 컨펌 상태 반영
        for k in [k for k in sections_by_key if k.startswith(f"{ep}:")]:
            sections_by_key.pop(k, None)

        if cfm.get("script") and blocks:
            scripts_by_ep[ep] = {
                "ep": ep,
                "keyword": kw,
                "title": chosen_title,
                "chars": E.dialogue_chars(md),
                "sections": blocks,
            }
            for b in blocks:
                sections_by_key[f"{ep}:{b['index']}"] = {
                    "ep": ep,
                    "keyword": kw,
                    "index": b["index"],
                    "heading": b["heading"],
                    "dialogue": b["dialogue"],
                }
        else:
            scripts_by_ep.pop(ep, None)
            for b in blocks:
                if sec_cfm.get(str(b["index"])):
                    sections_by_key[f"{ep}:{b['index']}"] = {
                        "ep": ep,
                        "keyword": kw,
                        "index": b["index"],
                        "heading": b["heading"],
                        "dialogue": b["dialogue"],
                    }

        # 4) 확정 유튜브 SEO 설명란·태그·고정 댓글 동기화
        yt = meta.get("youtube_metadata") or {}
        if cfm.get("seo_desc") and cfm.get("seo_tags") and cfm.get("seo_comm") and yt.get("description"):
            seo_by_ep[ep] = {
                "ep": ep,
                "keyword": kw,
                "title": chosen_title,
                "description": str(yt.get("description") or ""),
                "tags": list(yt.get("tags") or [])[:22],
                "hashtags": list(yt.get("hashtags") or [])[:8],
                "comment": str(yt.get("comment") or ""),
            }
        else:
            seo_by_ep.pop(ep, None)

        # 5) 컨펌된 회차의 영상 제작 스타일 설정 계승
        ov = meta.get("produce_style_overrides") or {}
        if ov and (cfm.get("script") or cfm.get("title") or cfm.get("thumb")):
            for k in ("visual_engine", "narration_tempo", "narration_max_gap", "narration_section_pause"):
                if ov.get(k) is not None:
                    latest_style[k] = ov[k]

    bank = {
        "updated_at": C.now_ko(),
        "produce_style_overrides": latest_style,
        "confirmed_titles": [titles_by_ep[k] for k in sorted(titles_by_ep.keys())],
        "confirmed_thumbs": [thumbs_by_ep[k] for k in sorted(thumbs_by_ep.keys())],
        "confirmed_scripts": [scripts_by_ep[k] for k in sorted(scripts_by_ep.keys())],
        "confirmed_sections": [
            sections_by_key[k]
            for k in sorted(sections_by_key.keys(), key=lambda x: (x.split(":")[0], int(x.split(":")[1])))
        ],
        "confirmed_seo": [seo_by_ep[k] for k in sorted(seo_by_ep.keys())],
    }
    if persist and not os.environ.get("VERCEL"):
        # 테스트 중 임시 EPISODES 디렉터리 격리 상태일 때는 실제 운영 파일 덮어쓰기 방지
        if C.EPISODES.resolve() == (C.ROOT / "episodes").resolve():
            GOLDEN_BANK_PATH.parent.mkdir(parents=True, exist_ok=True)
            C.write_json(GOLDEN_BANK_PATH, bank)
    return bank


def sync_confirmed_golden_bank() -> dict[str, Any]:
    """컨펌 버튼 클릭 직후 호출되어 `research/confirmed_golden_bank.json`을 즉시 최신 상태로 갱신한다."""
    return collect_confirmed_golden_bank(persist=True)


def get_confirmed_produce_style() -> dict[str, Any]:
    bank = collect_confirmed_golden_bank(persist=False)
    return copy.deepcopy(bank.get("produce_style_overrides") or DEFAULT_PRODUCE_STYLE)


def summary_for_ui() -> dict[str, Any]:
    bank = collect_confirmed_golden_bank(persist=False)
    return {
        "updated_at": bank.get("updated_at") or "",
        "title_count": len(bank.get("confirmed_titles") or []),
        "thumb_count": len(bank.get("confirmed_thumbs") or []),
        "script_count": len(bank.get("confirmed_scripts") or []),
        "section_count": len(bank.get("confirmed_sections") or []),
        "seo_count": len(bank.get("confirmed_seo") or []),
        "titles": [f"{x['ep'].upper()}: {x['title']}" for x in (bank.get("confirmed_titles") or [])],
        "thumbs": [
            f"{x['ep'].upper()}({x['variant_id']}안): \"{x['quote_white']}{x['quote_green']}\" / {x['line1']} · {x['line2']}"
            for x in (bank.get("confirmed_thumbs") or [])
        ],
    }


def build_confirmed_titles_prompt_block(exclude_ep: str = "") -> str:
    """대표님이 실제 컨펌 완료한 제목들을 제목 생성 프롬프트의 기준점으로 주입한다."""
    bank = collect_confirmed_golden_bank(persist=False)
    items = [x for x in (bank.get("confirmed_titles") or []) if x.get("ep") != exclude_ep]
    if not items:
        items = list(bank.get("confirmed_titles") or [])
    if not items:
        return ""
    lines = [
        "[대표님 실제 최종 컨펌 완료 제목 기준본 — 이 직설 손실회피 결·구어 호흡·간결함을 그대로 계승하라!]",
        "※ 아래 문구를 단어만 바꿔 복붙하지 말고, '모르고 샀을 때 겪는 현실 손실을 한 호흡 일상 구어로 툭 던지는 감각'을 100% 동일하게 유지하라:",
    ]
    for it in items[-6:]:
        lines.append(f"- ({it['ep'].upper()} 확정 · 키워드 '{it.get('keyword') or '쇼케이스'}') \"{it['title']}\"")
    return "\n".join(lines)


def build_confirmed_thumbs_prompt_block(exclude_ep: str = "") -> str:
    """대표님이 실제 컨펌 완료한 썸네일 문구들을 썸네일 생성 프롬프트의 기준점으로 주입한다."""
    bank = collect_confirmed_golden_bank(persist=False)
    items = [x for x in (bank.get("confirmed_thumbs") or []) if x.get("ep") != exclude_ep]
    if not items:
        items = list(bank.get("confirmed_thumbs") or [])
    if not items:
        return ""
    lines = [
        "[대표님 실제 최종 컨펌 완료 썸네일 기준본 — 이 문법·글자수·직관성을 100% 동일하게 재현하라!]",
        "※ 공통 확정 공식: label='박사' 고정 / 상단 말풍선('~만 보면 ' + '손해 봅니다·후회합니다' 10~11자 손실회피) / line1('[장비명] 구매 전·사기 전' 0.3초 장비 식별) / line2(\"꼭 봐야 할 '4가지'\"·\"핵심 스펙 '4가지'\" 작은따옴표 강조):",
    ]
    for it in items[-6:]:
        lines.append(
            f"- ({it['ep'].upper()} 확정 {it['variant_id']}안) label=\"{it['label']}\" | "
            f"말풍선=\"{it['quote_white']}\"+\"{it['quote_green']}\" | "
            f"line1=\"{it['line1']}\" | line2=\"{it['line2']}\" ({it['line2_color']})"
        )
    return "\n".join(lines)


def build_confirmed_script_prompt_block(exclude_ep: str = "", target_ep: str = "", target_sec_idx: int | None = None) -> str:
    """대표님이 컨펌 완료한 전체 원고 및 개별 컨펌 완료 파트들을 대본 집필·부분 수정 프롬프트의 기준본으로 주입한다."""
    bank = collect_confirmed_golden_bank(persist=False)
    scripts = [x for x in (bank.get("confirmed_scripts") or []) if x.get("ep") != exclude_ep]
    if not scripts and bank.get("confirmed_scripts"):
        scripts = list(bank["confirmed_scripts"])

    chunks: list[str] = []
    if scripts:
        # 가장 최근 확정 완료된 원고 최대 2편까지 기준본으로 제공 (최신 컨펌 톤 우선 계승)
        picked = scripts[-2:]
        chunks.append(
            "[대표님 최종 컨펌 완료 실물 원고 기준본 — 초등학생 눈높이 쉬운 비유·이득/손실회피 리텐션·문단 호흡·내용정리·마무리 감동의 절대 기준]\n"
            "※ 주의: 아래 원고의 '이전 회차 고유 소재'를 그대로 베끼지 말고 이번 회차 키워드와 검증된 팩트 팩에 맞춰 새로 쓰되, "
            "① 초등학생도 1초 만에 그림을 그릴 만큼 쉬운 일상 비유와 짧은 문장, "
            "② 초반(1·2번)과 각 본론 첫 문장에서 이득·손실회피를 건드려 끝까지 보게 만드는 리텐션 흐름, "
            "③ 본론 2~3문단 줄바꿈과 숫자·규격 밀도, "
            "④ '내용 정리'만 들어도 전체가 한눈에 이해되는 4단 요약과 진심 어린 '마무리' 응원을 100% 동일하게 재현하라!"
        )
        for sc in picked:
            sec_txt = "\n\n".join(f"## {s['heading']}\n{s['dialogue']}" for s in (sc.get("sections") or []))
            chunks.append(f"--- [{sc['ep'].upper()} 확정 원고 ({sc.get('keyword') or sc.get('title')})] ---\n{sec_txt}\n---")

    # 부분 컨펌된 개별 파트(특히 현재 수정 중인 회차 안에서 이미 대표님이 컨펌한 옆 파트들)가 있으면 최우선 톤 앵커로 추가
    confirmed_secs = bank.get("confirmed_sections") or []
    same_ep_secs = [
        s for s in confirmed_secs
        if target_ep and s.get("ep") == target_ep and (target_sec_idx is None or int(s.get("index", -1)) != int(target_sec_idx))
    ]
    other_partial_secs = [
        s for s in confirmed_secs
        if s.get("ep") != exclude_ep and s.get("ep") not in {sc["ep"] for sc in scripts}
    ]
    ref_secs = (same_ep_secs + other_partial_secs)[:4]
    if ref_secs:
        lines = ["[대표님이 개별 파트 컨펌(✓) 완료한 최신 문단 톤 기준 — 이 쉬운 입말과 호흡을 그대로 맞춰라]"]
        for s in ref_secs:
            lines.append(f"- ({s['ep'].upper()} {int(s['index']) + 1}번 확정 파트 · {s['heading']}): {s['dialogue'][:320]}")
        chunks.append("\n".join(lines))

    return "\n\n".join(chunks)


def build_confirmed_seo_prompt_block(exclude_ep: str = "") -> str:
    """대표님이 직접 다듬어 컨펌 완료한 유튜브 설명란·태그 구성을 SEO 생성 프롬프트의 기준본으로 주입한다."""
    bank = collect_confirmed_golden_bank(persist=False)
    items = [x for x in (bank.get("confirmed_seo") or []) if x.get("ep") != exclude_ep]
    if not items:
        items = list(bank.get("confirmed_seo") or [])
    if not items:
        return ""
    latest = items[-1]
    return (
        f"[대표님 최종 컨펌 완료 유튜브 설명란 기준본 ({latest['ep'].upper()}) — 이 2줄 끊어 읽기 가독성과 핵심 정리 구성을 그대로 재현하라!]\n"
        f"{latest['description'][:1100]}"
    )
