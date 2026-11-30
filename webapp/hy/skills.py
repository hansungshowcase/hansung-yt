# -*- coding: utf-8 -*-
"""클로드 코드(Claude Code) 마케팅 스킬 47종 탑재 및 기능별 라우팅 엔진.

각 기능(수요·질문 조사, 제목·훅 패키징, 썸네일 시안 A/B/C 설계, 6단 대본·스토리보드 작성,
부분 피드백 재작업, 규칙·브랜드 검수, 8단계 영상 제작·메타데이터 발행)마다
`skills/claude_marketing/<skill>/SKILL.md` 원본 지침과 핵심 프레임워크
(CHAIN, CLICK, TEACH, SCENE, STYLE, FACTS, INDEX, TALK, CLIP, JTBD/VOC, Opportunity Score)를
자동으로 로드하여 프롬프트와 실행 파이프라인에 주입한다.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import common as C

SKILLS_ROOT = C.ROOT / "skills" / "claude_marketing"

# 기능별 클로드 코드 마케팅 스킬 매핑 및 핵심 프레임워크 정의
FEATURE_SKILL_MAP: dict[str, dict[str, Any]] = {
    "research": {
        "title": "① 소비자 질문·키워드·인기영상 역설계 조사",
        "module": "webapp/hy/researcher.py",
        "frameworks": ["JTBD & VOC Language Bank", "Keyword Opportunity Score", "Viral Mechanism Teardown", "FACTS Primary Source Verification"],
        "skills": [
            "audience-research",
            "customer-research",
            "keyword-research",
            "youtube",
            "viral-reverse-engineering",
            "content-research-and-sourcing",
            "competitor-analysis",
            "competitor-profiling",
            "content-opportunity-brief",
        ],
        "action_rules": [
            "[audience-research / customer-research] 인구통계학적 추측 금지. 정육점 대표님의 실제 업무(JTBD: 고기 선도·수분 유지, 갈변 방지, 마블링 쇼윙, 오픈 제작비 절감, 하절기 고장 시 육류 폐기 방지)와 실제 소비자 언어(VOC)를 수집한다.",
            "[keyword-research] 검색량(Volume 0.35) × 구매/정보 의도 적합도(Intent 0.35) × 경쟁 강도(Winnability 0.30) 기준으로 핵심 키워드와 연관 질문 클러스터를 선정한다.",
            "[youtube / viral-reverse-engineering] 인기 영상의 표면(단순 포맷)이 아니라 조회수와 댓글을 움직인 핵심 메커니즘(Load-bearing Hook + 실전 비교 + 공유/저장 트리거)을 역설계한다.",
            "[content-research-and-sourcing (FACTS)] 수치와 주장은 반드시 1차 근거(한성 블로그·공식 스펙·검증된 업계 사실)로 교차 검증하고, 미확인 수치는 지어내지 않고 '확인이 필요한 사실'로 분리한다.",
        ],
    },
    "title_hook": {
        "title": "② 유튜브 제목 5안 & 오프닝 30초 훅(Hook) 패키징",
        "module": "webapp/hy/generator.py",
        "frameworks": ["CHAIN (Click → Hook → AVD → Iterate → Next)", "Hook Mechanism Taxonomy & Scoring", "INDEX Search Metadata"],
        "skills": [
            "youtube-long-form",
            "hook-writer",
            "youtube-publishing-and-metadata",
            "social-seo",
            "ai-search-optimization",
            "contrarian-and-opinion",
        ],
        "action_rules": [
            "[youtube-long-form (CHAIN)] 대본 작성 전 패키징(제목+썸네일)을 먼저 확정한다. CTR(클릭)과 AVD(시청 지속)를 동시에 잡도록 낚시성 과장을 배제하고 첫 30초 안에 제목의 약속을 즉시 이행한다.",
            "[hook-writer] 서로 다른 5가지 훅 메커니즘(① 손실 회피/비용 절감, ② 호기심 격차, ③ 구체적 숫자·기준, ④ 통념 반박/실수 방지, ⑤ 현장 자가진단)으로 제목 5안을 설계하고 작은따옴표('숫자') 강조 + 'ㅣ쇼케이스 클래스 EP.NN (한성쇼케이스 김포 공장)' 형식을 지킨다.",
            "[youtube-publishing-and-metadata (INDEX)] 제목 앞 40자 안에 핵심 검색 키워드(정육 쇼케이스, 정육 평대 등)를 배치해 유튜브 검색 노출과 클릭률을 동시에 확보한다.",
        ],
    },
    "thumbnail": {
        "title": "③ 썸네일 문구 3안(A/B/C) & 지식인사이드 레이아웃 검증",
        "module": "webapp/hy/generator.py · tools/thumb_jisik.py",
        "frameworks": ["CLICK (Clarify → Lead → Invoke → Contrast → Keep testing)"],
        "skills": [
            "thumbnail-design",
            "hook-writer",
            "brand-profile",
            "platform-specs-and-validation",
        ],
        "action_rules": [
            "[thumbnail-design (CLICK - Clarify & Contrast)] 썸네일과 제목은 하나의 세트다. 제목을 그대로 복붙하지 않고, 썸네일은 직관적 약속과 위기감을 보여주고(Show) 제목은 구체적 기준을 설명한다(Tell).",
            "[thumbnail-design (CLICK - Concise Text)] 모바일 소형 화면(168×94)에서도 1초 안에 읽히도록 상단 따옴표 훅(2~4어절) + 하단 노란/흰색 핵심 2줄 구조로 고대비(검정 배경·노란 강조·흰색 본문)를 유지한다.",
            "[thumbnail-design (CLICK - Keep Testing)] A안(손실 회피·경고형), B안(실전 비교·체크리스트형), C안(현장 기준·직설형) 3가지 서로 다른 심리 변수로 시안 3종을 제작하고 픽셀 겹침/잘림을 자동 검수한다.",
        ],
    },
    "script": {
        "title": "④ 6단 유튜브 대본(원고) & 2단 AV 스토리보드 작성",
        "module": "webapp/hy/generator.py",
        "frameworks": [
            "TEACH (Target → Earn → Arrange → Carry → Harvest)",
            "SCENE (Spine → Columns Audio+Visual → Envision → Number → Edit on paper)",
            "STYLE (Sound → Tune → Yank dead weight → Let rhythm breathe → Edit against AI tells)",
        ],
        "skills": [
            "educational-content-and-how-to",
            "scripting-and-storyboarding",
            "writing-style-and-tone",
            "voice-builder",
            "brand-profile",
            "storytelling-and-narrative",
            "listicle-and-roundup",
            "before-after-and-transformation",
            "behind-the-scenes-and-founder",
            "draft-content",
            "hansung-yt-daily-script",
        ],
        "action_rules": [
            "[educational-content-and-how-to (TEACH)] 재탕 일반론 금지. 정육점 대표님이 저장·공유하고 싶을 만큼 실전적인 구매 기준을 '문제 공감 → 얻는 것 → 해결 방법(각 항목마다 두 종류 비교 → 어떤 정육점이면 어느 쪽 결론 + 공장 실물 증거) → 구독·댓글 유도 → 하나·둘·셋 내용 정리 → 마무리'로 가르친다.",
            "[scripting-and-storyboarding (SCENE)] 반쪽짜리 글자 대본 금지. 모든 섹션마다 **대사**(Audio/VO)와 **화면**(Visual: 김포 공장 실사 IMG_XXXX 클로즈업 + 종이 질감 비교 스티커 + 손글씨 동그라미 모션) 2단 구성을 1:1로 대응시키고, 로직남 음성 속도(초당 6.9자)에 맞춰 대사 2,800~3,200자(약 7.5~8분) 분량을 엄수한다.",
            "[writing-style-and-tone (STYLE)] AI 상투어(또한, 통해, 다양한, 여러분, 함께, 놓치지 마세요), 기계적 대조문('A가 아니라 B'), 줄표(—)·말줄임(…)·물결(~), 지어낸 경험담을 완전히 제거한다. 현장 고유 수치(4자 1200·5자 1500·6자 1800·8자 2400, 페어 유리+열선, 직냉식 자동 제상, 정육 전용 LED 등)와 옆에서 말해주는 구어체('~거든요', '~잖아요', '보셔야 돼요')로 리듬감을 살린다.",
        ],
    },
    "partial_rewrite": {
        "title": "⑤ 파트별 컨펌 & 부분 피드백 핀셋 재작업",
        "module": "webapp/hy/generator.py (partial_rewrite_section)",
        "frameworks": ["STYLE 4-Pass Edit", "TEACH Accuracy Gate", "SCENE Paper-Cut"],
        "skills": [
            "writing-style-and-tone",
            "educational-content-and-how-to",
            "scripting-and-storyboarding",
            "brand-review",
            "content-research-and-sourcing",
        ],
        "action_rules": [
            "[writing-style-and-tone / brand-review] 이미 컨펌된 다른 파트는 1글자도 건드리지 않고, 대표님이 피드백을 남긴 해당 파트의 **대사**와 **화면**만 STYLE 4단계 편집(군더더기 제거 → 리듬 낭독 → 현장 구체성 보강 → AI티 제거)으로 정밀 재작성한다.",
        ],
    },
    "audit": {
        "title": "⑥ 5대 품질 규칙 & 브랜드·플랫폼 자동 검수",
        "module": "webapp/hy/rules.py",
        "frameworks": ["FACTS Verification", "STYLE Cluster Sweep", "Platform Specs Validation"],
        "skills": [
            "content-audit",
            "brand-review",
            "platform-specs-and-validation",
            "seo-audit",
            "content-research-and-sourcing",
            "writing-style-and-tone",
        ],
        "action_rules": [
            "[content-audit / brand-review / platform-specs-and-validation] ① 지식인사이드 제목 형식, ② 6단 대본 구조+근거/미확인 사실 꼬리말, ③ 대사 2,800~3,200자 러닝타임, ④ 100% 정보성(판매/전화번호/사용요령 0건)·'대표님' 호칭·AI 금지어 0건, ⑤ 썸네일 1280×720 픽셀 잘림/겹침 0건을 통과해야 최종 묶음을 발행한다.",
        ],
    },
    "production": {
        "title": "⑦ 8단계 영상 제작 & 유튜브 SEO 메타데이터 패키징",
        "module": "webapp/hy/stages.py · webapp/hy/youtube.py",
        "frameworks": ["SCENE Shot Setup", "TALK (HeyGen Voice)", "CLIP (Burned-in Captions)", "INDEX (YouTube Metadata)"],
        "skills": [
            "scripting-and-storyboarding",
            "heygen",
            "ai-voiceover",
            "infographic-and-data-viz",
            "quote-cards-and-text-graphics",
            "ai-music-and-sound",
            "captions-and-clipping",
            "youtube-publishing-and-metadata",
        ],
        "action_rules": [
            "[scripting-and-storyboarding (1~2단계)] 섹션별 **화면** 지시문과 구글 드라이브 실물 영상(IMG_XXXX)을 자동 매칭한다.",
            "[heygen / ai-voiceover (3단계 TALK)] 동의된 로직남 복제 음성(10fade2c248642a5a0ad06c81408bb89)으로 섹션별 낭독 오디오와 대사 싱크 SRT 자막을 생성한다.",
            "[infographic-and-data-viz / quote-cards-and-text-graphics (4~6단계)] 세로 원본 색보정(핑크 조명 채도 안정화) 및 1920×1080 크림색 종이 질감 + 사진 스티커 + 손글씨 강조 장면 카드를 렌더링한다.",
            "[ai-music-and-sound (7단계)] 내레이션 대사를 방해하지 않는 잔잔한 배경음과 포인트 효과음을 설계하고 출처를 기록한다.",
            "[captions-and-clipping / youtube-publishing-and-metadata (8단계 CLIP & INDEX)] 세로 영상 양옆 검은 여백 없이 종이 배경 위에 합성하고, 하단 중앙 맑은고딕 자막 번인 + INDEX 기반 유튜브 설명란(챕터 타임스탬프·핵심 키워드·태그)을 자동 생성한다.",
        ],
    },
}


def _parse_skill_frontmatter(md_text: str) -> dict[str, str]:
    name = ""
    desc = ""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", md_text, flags=re.S)
    if m:
        fm = m.group(1)
        nm = re.search(r"^name:\s*(.+)$", fm, flags=re.M)
        if nm:
            name = nm.group(1).strip().strip("'\"")
        dm = re.search(r"^description:\s*(.+)$", fm, flags=re.M)
        if dm:
            desc = dm.group(1).strip().strip("'\"")
    return {"name": name, "description": desc}


def load_skill_doc(skill_name: str, max_chars: int = 1800) -> dict[str, Any]:
    """번들된 클로드 코드 마케팅 스킬(`skills/claude_marketing/<skill_name>/SKILL.md`)을 읽는다."""
    p = SKILLS_ROOT / skill_name / "SKILL.md"
    if not p.exists():
        return {"name": skill_name, "exists": False, "description": "", "excerpt": ""}
    txt = p.read_text(encoding="utf-8", errors="ignore")
    fm = _parse_skill_frontmatter(txt)
    body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", txt, flags=re.S).strip()
    return {
        "name": fm.get("name") or skill_name,
        "exists": True,
        "path": str(p.relative_to(C.ROOT)).replace("\\", "/"),
        "description": fm.get("description", "")[:260],
        "excerpt": body[:max_chars],
    }


def list_all_loaded_skills() -> list[dict[str, Any]]:
    """탑재된 전체 클로드 코드 마케팅 스킬 목록을 반환한다."""
    items: list[dict[str, Any]] = []
    if not SKILLS_ROOT.exists():
        return items
    for d in sorted(SKILLS_ROOT.iterdir()):
        if d.is_dir() and (d / "SKILL.md").exists():
            info = load_skill_doc(d.name, max_chars=400)
            used_in = [
                f_info["title"]
                for f_key, f_info in FEATURE_SKILL_MAP.items()
                if d.name in f_info.get("skills", [])
            ]
            info["used_in"] = used_in
            items.append(info)
    return items


def get_feature_skill_bundle(feature_key: str) -> dict[str, Any]:
    """특정 기능(`research`, `title_hook`, `thumbnail`, `script`, `partial_rewrite`, `audit`, `production`)의 스킬 묶음 반환."""
    cfg = FEATURE_SKILL_MAP.get(feature_key, {})
    skill_names = cfg.get("skills", [])
    loaded = [load_skill_doc(s, max_chars=900) for s in skill_names]
    return {
        "feature": feature_key,
        "title": cfg.get("title", feature_key),
        "module": cfg.get("module", ""),
        "frameworks": cfg.get("frameworks", []),
        "skills": skill_names,
        "action_rules": cfg.get("action_rules", []),
        "loaded_docs": loaded,
    }


def build_skill_prompt_block(feature_keys: list[str], include_raw_excerpts: bool = True) -> str:
    """생성/수정 프롬프트에 직접 주입할 클로드 코드 마케팅 스킬 지침 블록을 생성한다."""
    lines: list[str] = [
        "## [클로드 코드(Claude Code) 마케팅 스킬 탑재 지침 — 각 단계에서 아래 프레임워크를 반드시 적용할 것]"
    ]
    seen_skills: set[str] = set()
    for fk in feature_keys:
        cfg = FEATURE_SKILL_MAP.get(fk)
        if not cfg:
            continue
        lines.append(f"\n### {cfg['title']}")
        lines.append(f"- 적용 스킬: {', '.join(cfg.get('skills', []))}")
        lines.append(f"- 핵심 프레임워크: {' / '.join(cfg.get('frameworks', []))}")
        for rule in cfg.get("action_rules", []):
            lines.append(f"  * {rule}")
        if include_raw_excerpts:
            for sname in cfg.get("skills", [])[:4]:
                if sname in seen_skills:
                    continue
                seen_skills.add(sname)
                doc = load_skill_doc(sname, max_chars=550)
                if doc.get("exists") and doc.get("excerpt"):
                    compact = re.sub(r"\s+", " ", doc["excerpt"]).strip()
                    lines.append(f"  * [{sname} SKILL.md 핵심]: {compact[:420]}")
    return "\n".join(lines)


def build_youtube_metadata_from_skills(ep: str, title: str, keyword: str, sections: list[dict[str, Any]]) -> dict[str, Any]:
    """`youtube-publishing-and-metadata` (INDEX 프레임워크) 및 `social-seo` 스킬을 적용해
    유튜브 설명란(Above-the-fold 요약 + 타임스탬프 챕터 + 핵심 키워드)과 태그를 자동 생성한다."""
    kw = (keyword or "정육 쇼케이스").strip()
    # 챕터 타임스탬프 추정 (로직남 초당 6.9자 + 장면 쉼 1.5초)
    chapters: list[str] = []
    cur_sec = 0.0
    for sec in sections:
        mm = int(cur_sec // 60)
        ss = int(cur_sec % 60)
        sec_title = re.sub(r"^\d+\.\s*", "", sec.get("title", "")).strip()
        chapters.append(f"{mm:02d}:{ss:02d} {sec_title}")
        speech_chars = len(re.sub(r"\s+", "", sec.get("speech", "")))
        cur_sec += max(12.0, speech_chars / 6.9 + 2.0)

    above_fold = (
        f"{kw} 고르실 때 제작 비용은 아끼고 고기 선도·때깔은 살리는 실전 기준을 한성쇼케이스 김포 공장 실물로 정리했습니다.\n"
        f"직냉식·간냉식 차이부터 쇼윙·보관 목적 구분, 꼭 필요한 장비 선택, 기성 사이즈(4자·5자·6자·8자) 비용 절감, "
        f"정육 전용 LED 조명, 지역 A/S와 공장 실물 마감 확인까지 한 번에 확인하세요."
    )
    chapter_block = "\n".join(chapters)
    tags = [
        kw,
        "정육쇼케이스",
        "정육평대",
        "정육점오픈",
        "정육점쇼케이스",
        "직냉식간냉식",
        "정육점조명",
        "쇼케이스클래스",
        "한성쇼케이스",
        "김포공장",
    ]
    description = (
        f"{above_fold}\n\n"
        f"[타임스탬프 챕터]\n{chapter_block}\n\n"
        f"#정육쇼케이스 #정육평대 #정육점오픈 #쇼케이스클래스 #한성쇼케이스"
    )
    return {
        "skill": "youtube-publishing-and-metadata (INDEX)",
        "primary_keyword": kw,
        "title": title,
        "description": description,
        "chapters": chapters,
        "tags": tags,
        "category_id": "27",  # Education / Howto
        "made_for_kids": False,
    }


def summary_for_ui() -> dict[str, Any]:
    """웹앱 화면에서 각 기능별 탑재된 클로드 코드 마케팅 스킬 현황을 보여주기 위한 요약."""
    all_skills = list_all_loaded_skills()
    features = []
    for fk, cfg in FEATURE_SKILL_MAP.items():
        features.append({
            "key": fk,
            "title": cfg["title"],
            "module": cfg["module"],
            "frameworks": cfg["frameworks"],
            "skills": cfg["skills"],
            "action_rules": cfg["action_rules"],
        })
    return {
        "total_loaded_count": len(all_skills),
        "features": features,
        "all_skills": [
            {"name": s["name"], "description": s["description"], "used_in": s["used_in"]}
            for s in all_skills
        ],
    }
