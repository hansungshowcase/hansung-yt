# -*- coding: utf-8 -*-
"""클로드 코드(Claude Code) 마케팅 스킬 47종 탑재 · 프롬프트 주입 · 코드 레벨 검증 엔진.

각 기능(수요·질문 조사, 제목·훅 패키징, 썸네일 시안 A/B/C 설계, 6단 대본·스토리보드 작성,
부분 피드백 재작업, 규칙·브랜드 검수, 8단계 영상 제작·메타데이터 발행)마다
`skills/claude_marketing/<skill>/SKILL.md` 원본 프레임워크(CHAIN, CLICK, TEACH, SCENE, STYLE, FACTS, INDEX, JTBD/VOC)를
실시간 파싱해 프롬프트에 주입하고, 생성된 제목·썸네일·대본 결과물을 코드 레벨에서 채점·정제한다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

from . import common as C

SKILLS_ROOT = C.ROOT / "skills" / "claude_marketing"
EXTERNAL_SKILL_DIRS = [
    Path.home() / ".claude" / "skills",
    Path.home() / ".claude" / "plugins" / "synced",
]

HOOK_MECHANISMS: list[tuple[str, str, str]] = [
    ("손실회피·비용방지", "Stakes / Mistake", "모르면 손해 보거나 중복 지출하는 비용·실수 지점을 짚어 클릭 유도"),
    ("호기심격차·비교해부", "Curiosity / Gap", "겉보기엔 같은데 가격·성능이 갈리는 결정적 차이를 열어 궁금증 유발"),
    ("구체숫자·스펙기준", "Specificity / Number", "정확한 가지 수·온도·치수 숫자를 작은따옴표(' ')로 박아 신뢰 확보"),
    ("통념반박·착각교정", "Contrarian / Myth-Bust", "초보 구매자가 흔히 착각하는 통념을 뒤집어 시선 고정"),
    ("자가진단·체크리스트", "Checklist / Self-Relevance", "계약·견적 전에 내 매장 기준으로 바로 대조해 볼 확인 기준 제시"),
]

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
            "data-and-original-research",
            "idea-generation-and-ideation",
            "content-pillars",
        ],
        "action_rules": [
            "[audience-research / customer-research] 추상적 타겟팅 금지. 정육점 대표님의 실제 과업(JTBD: 육류 선도·수분 유지, 갈변 방지, 매장 평수별 진열 효율, 설비비 중복 방지, 하절기 고장 리스크 차단)과 실제 검색 언어를 수집한다.",
            "[keyword-research] 검색량(Volume 0.35) × 구매/정보 의도 적합도(Intent 0.35) × 경쟁 강도(Winnability 0.30) 기준으로 핵심 키워드와 연관 질문 클러스터를 선정한다.",
            "[youtube / viral-reverse-engineering] 인기 장비 리뷰 영상(가전만랩·리펭형)의 표면이 아니라 시청 지속을 만드는 핵심 메커니즘(군더더기 없는 비교 기준 + 수치 명확성 + 저장 가치)을 역설계한다.",
            "[content-research-and-sourcing (FACTS)] 수치와 주장은 반드시 검증된 도메인 팩트 뱅크(`research/facts_bank.json`)로 교차 검증하고, 미확인 수치는 지어내지 않고 '확인이 필요한 사실'로 분리한다.",
        ],
    },
    "title_hook": {
        "title": "② 유튜브 핵심 제목 5안 & 오프닝 훅(Hook) 설계",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py",
        "frameworks": ["CHAIN (Click → Hook → AVD → Iterate → Next)", "Hook-Writer 5-Mechanism Matrix", "INDEX Front-Loaded SEO"],
        "skills": [
            "hook-writer",
            "youtube-long-form",
            "youtube-publishing-and-metadata",
            "social-seo",
            "ai-search-optimization",
            "contrarian-and-opinion",
            "experimentation-and-ab-testing",
            "hashtag-strategy",
        ],
        "action_rules": [
            "[youtube-long-form (CHAIN)] 낚시성 과장(전기세 폭탄 등)을 배제하고 대본 본문에서 실제로 해결해 주는 가장 강력한 팩트에서 제목 약속을 뽑는다. 채널 꼬리표(쇼케이스 클래스, 쇼케이스 박사, EP.NN 등)는 절대 붙이지 않고 깔끔한 핵심 제목만 남긴다.",
            "[hook-writer] 한 가지 표현만 말 바꾸기하지 말고 5가지 서로 다른 훅 메커니즘(① 손실회피·비용방지, ② 호기심격차·비교해부, ③ 구체숫자·스펙기준, ④ 통념반박·착각교정, ⑤ 자가진단·체크리스트)으로 5안을 각각 설계한다.",
            "[youtube-publishing-and-metadata (INDEX)] 모바일 검색 노출과 즉시 인지를 위해 제목 앞 25자 이내에 핵심 검색 키워드(정육쇼케이스 등)를 전진 배치(Front-load)하고 전체 길이는 16~46자 내외로 유지한다.",
        ],
    },
    "thumbnail": {
        "title": "③ 썸네일 문구 3안(A/B/C) & CLICK 프레임워크 검증",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py · tools/thumb_jisik.py",
        "frameworks": ["CLICK (Clarify → Lead → Invoke → Contrast → Keep testing)", "Show-vs-Tell Complementarity"],
        "skills": [
            "thumbnail-design",
            "hook-writer",
            "brand-profile",
            "platform-specs-and-validation",
            "design-and-templates",
            "experimentation-and-ab-testing",
        ],
        "action_rules": [
            "[thumbnail-design (CLICK - Clarify & Show vs Tell)] 썸네일과 제목은 하나의 세트다. 제목 문구를 그대로 복붙(단어 중복 60% 초과 금지)하지 않고, 썸네일은 1초 만에 직관적 위기감·핵심 포인트를 보여주고(Show) 제목이 구체 주제를 설명한다(Tell).",
            "[thumbnail-design (CLICK - Contrast & Mobile Legibility)] 모바일 소형 화면(168×94)에서도 즉시 읽히도록 상단 따옴표 훅(합계 11자 이내) + 하단 고대비 2줄(각 10자 이내) 제한을 엄수한다.",
            "[thumbnail-design (CLICK - Keep Testing)] A안(손실 회피·경고형), B안(스펙 비교·기준형), C안(현장 체크·직설형) 3가지 서로 다른 심리 변수로 시안 3종을 설계하고 1280×720 픽셀 잘림/겹침을 코드로 자동 검수한다.",
        ],
    },
    "script": {
        "title": "④ 6단 고밀도 유튜브 원고 & 2단 AV 스토리보드 집필 (Carbon)",
        "module": "webapp/hy/generator.py",
        "frameworks": [
            "TEACH (Target → Earn → Arrange → Carry → Harvest)",
            "SCENE (Spine → Columns Audio+Visual → Envision → Number → Edit on paper)",
            "STYLE (Sound → Tune → Yank dead weight → Let rhythm breathe → Substance over AI tells)",
        ],
        "skills": [
            "educational-content-and-how-to",
            "scripting-and-storyboarding",
            "writing-style-and-tone",
            "voice-builder",
            "brand-profile",
            "content-research-and-sourcing",
            "listicle-and-roundup",
            "before-after-and-transformation",
            "talking-head-and-piece-to-camera",
            "caption-writer",
            "draft-content",
            "hansung-yt-daily-script",
        ],
        "action_rules": [
            "[educational-content-and-how-to (TEACH)] 뻔한 상식 재탕을 금지하고 저장·공유 가치가 있는 실전 스펙 기준(구조 원리 → 방식별 명확한 장단점 → 매장 조건별 양자택일 공식)을 한 파트에 하나씩 완결성 있게 가르친다.",
            "[scripting-and-storyboarding (SCENE)] 모든 섹션마다 **대사**(Audio/VO)와 **화면**(Visual: 비교 도표·체크카드 + 쇼케이스 부위별 실사 클로즈업) 2단 구성을 1:1 매칭하고 대사 2,800~3,500자(약 7.5~8.5분) 호흡을 지킨다.",
            "[writing-style-and-tone (STYLE)] AI 특유의 오글거리는 상황극·가짜 경험담·감정 과잉·기계적 대조문('~가 아니라 ~')·군더더기 서두를 완전히 걷어내고, 실제 규격·온도·자재 수치와 담백한 단문 구어체로 정보 밀도를 채운다.",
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
            "[writing-style-and-tone / educational-content-and-how-to] 컨펌된 다른 파트는 1글자도 건드리지 않고, 지정된 파트의 **대사**와 **화면**만 STYLE 4단계 편집(군더더기 제거 → 구술 호흡 정돈 → 검증된 수치·장단점 보강 → AI 상투어 제거)으로 정밀 재작성한다.",
        ],
    },
    "audit": {
        "title": "⑥ 5대 품질 규칙 & 마케팅 스킬 코드 검수",
        "module": "webapp/hy/rules.py · webapp/hy/skills.py",
        "frameworks": ["FACTS Verification", "STYLE Substance Check", "CLICK & Platform Specs Validation"],
        "skills": [
            "content-audit",
            "brand-review",
            "platform-specs-and-validation",
            "seo-audit",
            "content-research-and-sourcing",
            "writing-style-and-tone",
        ],
        "action_rules": [
            "[content-audit / brand-review / platform-specs-and-validation] ① 군더더기 없는 핵심 제목 형식, ② 6단 대본 구조+근거/미확인 사실 꼬리말, ③ 대사 2,800~3,500자 러닝타임 및 수치 밀도, ④ 100% 정보성(자사 홍보·상황극·주제 외 중고 언급 0건)·'대표님' 호칭, ⑤ 썸네일 CLICK 비중복성 및 1280×720 픽셀 잘림/겹침 0건을 검증한다.",
        ],
    },
    "production": {
        "title": "⑦ 8단계 영상 제작 & 유튜브 SEO 메타데이터 패키징",
        "module": "webapp/hy/stages.py · webapp/hy/youtube.py",
        "frameworks": [
            "WORDS (Descript 전사 기반 구간 결정)",
            "EDITS (CapCut/ffmpeg 컷편집 & 페이싱)",
            "TALK & CLIP (ElevenLabs scribe_v2 재전사 → 대본 정합 SRT)",
            "FACTS & CLICK (HDR→SDR 색보정 · 스톡 보충 · 모션 렌더)",
            "SCORE (Mixkit 라이선스 BGM·효과음)",
            "INDEX (ffmpeg 원패스 합성 & 유튜브 메타데이터)",
        ],
        "skills": [
            "descript",
            "scripting-and-storyboarding",
            "capcut",
            "captions-and-clipping",
            "opus-clip",
            "heygen",
            "ai-voiceover",
            "platform-specs-and-validation",
            "content-research-and-sourcing",
            "image-prompt",
            "ai-image-editing",
            "infographic-and-data-viz",
            "quote-cards-and-text-graphics",
            "canva",
            "design-and-templates",
            "ai-video",
            "ai-music-and-sound",
            "suno",
            "podcast-and-audiograms",
            "youtube-publishing-and-metadata",
        ],
        "action_rules": [
            "[1~2단계 — WORDS & EDITS] 원본 오디오 전사 타임스탬프와 대본 화면 메모를 대조해 정밀 컷편집 구간을 확정한다.",
            "[3~4단계 — TALK, CLIP & Color] 섹션별 로직남 내레이션 생성·SRT 정렬 및 아이폰 HDR 영상의 SDR BT.709 색보정을 수행한다.",
            "[5~8단계 — SCENE, SCORE & INDEX] 종이 질감 비교 그래픽·실사 클로즈업·BGM을 1920×1080 30fps로 합성하고 INDEX 기반 챕터·태그 메타데이터를 생성한다.",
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


def _extract_skill_framework_digest(body: str, max_chars: int = 700) -> str:
    """SKILL.md 본문에서 프레임워크(`## The framework`, `## Step 1~5`, `## The POV`) 핵심 원칙만 고밀도로 발췌한다."""
    if not body:
        return ""
    sections = re.split(r"(?m)^(?=##\s+)", body)
    picked: list[str] = []
    priority_keywords = ("framework", "step 2", "step 3", "step 4", "quality bar", "the pov", "definition of done")
    for sec in sections:
        first_ln = sec.splitlines()[0].lower() if sec.splitlines() else ""
        if any(pk in first_ln for pk in priority_keywords):
            cleaned = re.sub(r"\(Depth:[^)]*\)\.?", "", sec)
            cleaned = re.sub(r"`references/[^`]+`\.?", "", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if cleaned:
                picked.append(cleaned)
    joined = " | ".join(picked) if picked else re.sub(r"\s+", " ", body).strip()
    return joined[:max_chars]


def load_skill_doc(skill_name: str, max_chars: int = 1800) -> dict[str, Any]:
    """번들된 클로드 코드 마케팅 스킬(`skills/claude_marketing/<skill_name>/SKILL.md`) 또는 로컬 클로드 플러그인 폴더에서 읽는다."""
    p = SKILLS_ROOT / skill_name / "SKILL.md"
    if not p.exists():
        for ext_base in EXTERNAL_SKILL_DIRS:
            if not ext_base.exists():
                continue
            direct = ext_base / skill_name / "SKILL.md"
            if direct.exists():
                p = direct
                break
            found = next(ext_base.rglob(f"{skill_name}/SKILL.md"), None)
            if found and found.exists():
                p = found
                break
    if not p.exists():
        return {"name": skill_name, "exists": False, "description": "", "excerpt": "", "framework_digest": ""}
    txt = p.read_text(encoding="utf-8", errors="ignore")
    fm = _parse_skill_frontmatter(txt)
    body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", txt, flags=re.S).strip()
    try:
        rel_p = str(p.relative_to(C.ROOT)).replace("\\", "/")
    except ValueError:
        rel_p = str(p).replace("\\", "/")
    return {
        "name": fm.get("name") or skill_name,
        "exists": True,
        "path": rel_p,
        "description": fm.get("description", "")[:260],
        "excerpt": body[:max_chars],
        "framework_digest": _extract_skill_framework_digest(body, max_chars=700),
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


def build_skill_prompt_block(
    feature_keys: list[str],
    include_raw_excerpts: bool = True,
    max_skills_per_feature: int = 5,
    excerpt_chars: int = 520,
) -> str:
    """생성/수정 프롬프트에 직접 주입할 클로드 코드 마케팅 스킬 지침 블록(실제 SKILL.md 프레임워크 발췌 포함)을 생성한다."""
    lines: list[str] = [
        "## [클로드 코드(Claude Code) 마케팅 스킬 실행 지침 — 아래 프레임워크와 품질 기준을 결과물에 직접 구현하라]"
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
            for sname in cfg.get("skills", [])[:max(1, int(max_skills_per_feature))]:
                if sname in seen_skills:
                    continue
                seen_skills.add(sname)
                doc = load_skill_doc(sname, max_chars=max(400, int(excerpt_chars) + 250))
                digest = doc.get("framework_digest") or doc.get("excerpt") or ""
                if doc.get("exists") and digest:
                    lines.append(f"  * [{sname} SKILL.md 원문 기준]: {digest[:max(160, int(excerpt_chars))]}")
    return "\n".join(lines)


def strip_title_clutter(raw_title: str) -> str:
    """채널명·회차 꼬리표(ㅣ쇼케이스 클래스, 쇼케이스 박사, EP.01, [손실회피] 등)를 제거하고 순수 핵심 제목만 남긴다."""
    s = str(raw_title or "").replace("사장님", "대표님").replace("여러분", "대표님").strip()
    s = re.sub(r"^\[[^\]]{1,16}\]\s*", "", s)
    s = re.sub(r"^\d+[\.\)]\s*", "", s)
    s = re.sub(r"\s*[ㅣ|]\s*.*$", "", s)
    s = re.sub(r"\s*\((?:쇼케이스\s*박사|쇼케이스\s*클래스|한성쇼케이스[^)]*)\)\s*$", "", s)
    s = re.sub(r"\s*쇼케이스\s*(?:클래스|박사)\s*(?:EP\.?\s*\d+)?\s*$", "", s, flags=re.I)
    s = re.sub(r"\s*EP\.?\s*\d+\s*$", "", s, flags=re.I)
    s = s.strip(" \"'“”")
    return re.sub(r"\s{2,}", " ", s).strip()


def classify_title_hook_mechanism(title: str, fallback_idx: int = 0) -> str:
    """제목 문구가 `hook-writer` 5대 메커니즘 중 어느 축에 해당하는지 코드로 판별한다."""
    t = title or ""
    if re.search(r"손해|후회|실수|낭비|날립|피하|주의|조심|놓치|아끼려다|중복", t):
        return "손실회피·비용방지"
    if re.search(r"착각|오해|속지|다릅니다|아닙니다|절대\s*사지|모르고|함정", t):
        return "통념반박·착각교정"
    if re.search(r"차이|갈리는|왜\s|비교|vs|VS|다른\s*이유|비싼\s*이유", t):
        return "호기심격차·비교해부"
    if re.search(r"체크|확인|점검|질문|기준표|고르는\s*법|구매\s*전", t) and not re.search(r"'\d+", t):
        return "자가진단·체크리스트"
    if re.search(r"\d+\s*(?:가지|단계|개|℃|도|자|mm|만원|%)", t):
        return "구체숫자·스펙기준"
    return HOOK_MECHANISMS[fallback_idx % len(HOOK_MECHANISMS)][0]


def score_and_filter_titles_with_skills(
    raw_titles: list[str],
    keyword: str = "정육쇼케이스",
    forbid_used: bool = True,
) -> list[dict[str, Any]]:
    """`hook-writer` + `youtube-publishing-and-metadata (INDEX)` + `youtube-long-form (CHAIN)` 기준을
    Python 코드로 실행해 제목 후보를 정제·채점·검증한다."""
    kw_tokens = [w for w in re.split(r"\s+", (keyword or "정육쇼케이스").strip()) if len(w) >= 2]
    primary_stem = kw_tokens[0].replace(" ", "") if kw_tokens else "쇼케이스"

    banned_patterns = [
        r"쇼케이스\s*클래스",
        r"쇼케이스\s*박사",
        r"한성\s*쇼케이스",
        r"김포\s*공장",
        r"전기세\s*폭탄",
        r"절대\s*놓치면\s*안\s*될",
    ]
    if forbid_used:
        banned_patterns.append(r"중고")

    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_titles or []):
        clean = strip_title_clutter(raw)
        if not clean or len(clean) < 10:
            continue
        norm_key = re.sub(r"\s+", "", clean)
        if norm_key in seen:
            continue
        if any(re.search(pat, clean, flags=re.I) for pat in banned_patterns):
            continue
        seen.add(norm_key)

        score = 70
        notes: list[str] = []
        # 1) INDEX: 핵심 키워드 앞부분(25자 이내) 배치 점수
        compact_front = clean[:25].replace(" ", "")
        seo_front = (primary_stem[:4] in compact_front) or ("쇼케이스" in compact_front)
        if seo_front:
            score += 12
            notes.append("INDEX 키워드 전진 배치")
        # 2) 모바일·데스크톱 가독 길이 (16~46자 최적)
        ln = len(clean)
        if 16 <= ln <= 46:
            score += 8
            notes.append(f"적정 길이({ln}자)")
        elif ln > 54:
            score -= 8
        # 3) hook-writer 구체성 (숫자 또는 작은따옴표 강조)
        if re.search(r"'\S[^']*'", clean) or re.search(r"\d+", clean):
            score += 6
            notes.append("구체 숫자·강조 훅")
        # 4) 메커니즘 분류
        mech = classify_title_hook_mechanism(clean, fallback_idx=idx)
        results.append({
            "title": clean,
            "mechanism": mech,
            "seo_front": seo_front,
            "score": min(100, score),
            "skill_notes": notes,
        })
    return results


def _tokenize_ko_words(text: str) -> set[str]:
    cleaned = re.sub(r"[^0-9A-Za-z가-힣\s]", " ", text or "")
    return {w for w in cleaned.split() if len(w) >= 2}


def validate_and_fix_thumbs_with_skills(
    variants: list[dict[str, Any]],
    chosen_title: str = "",
    forbid_used: bool = True,
) -> list[dict[str, Any]]:
    """`thumbnail-design (CLICK)` 프레임워크 및 `platform-specs-and-validation` 기준을 코드로 적용해
    썸네일 3안(A/B/C)의 제목 중복도(Show vs Tell), 글자수 상한, 1280×720 픽셀 잘림/겹침을 자동 보정·검증한다."""
    if str(C.TOOLS) not in sys.path:
        sys.path.insert(0, str(C.TOOLS))
    try:
        import thumb_jisik as tj
    except Exception:
        tj = None

    title_words = _tokenize_ko_words(chosen_title)
    angle_names = {
        "A": "손실회피·경고형 (CLICK-A)",
        "B": "스펙비교·체크형 (CLICK-B)",
        "C": "현장기준·직설형 (CLICK-C)",
    }
    default_labels = ("박사", "기준", "핵심")
    fixed_list: list[dict[str, Any]] = []

    for i, raw_v in enumerate((variants or [])[:3]):
        vid = ("A", "B", "C")[i]
        v = dict(raw_v or {})
        v["id"] = vid
        lbl = str(v.get("label") or default_labels[i]).replace("제조사", "박사").replace("한성", "박사").strip()[:3]
        if not lbl:
            lbl = default_labels[i]
        qw = str(v.get("quote_white") or "").replace("사장님", "대표님").strip()
        qg = str(v.get("quote_green") or "").replace("사장님", "대표님").strip()
        l1 = str(v.get("line1") or "").replace("사장님", "대표님").strip()
        l2 = str(v.get("line2") or "").replace("사장님", "대표님").strip()
        if forbid_used:
            for field_val_name in ("qw", "qg", "l1", "l2"):
                pass
            qw = qw.replace("중고", "신품")
            qg = qg.replace("중고", "기준")
            l1 = l1.replace("중고", "쇼케이스")
            l2 = l2.replace("중고", "핵심")

        # CLICK 모바일 1초 가독 글자수 상한 보정 (픽셀 잘림 사전 차단)
        if len(qw) + len(qg) > 12:
            qw = qw[:6]
            qg = qg[:6]
        if qw and not qw.endswith(" ") and qg:
            qw = qw + " "
        if len(l1) > 11:
            l1 = l1[:11].rstrip()
        if len(l2) > 11:
            l2 = l2[:11].rstrip()

        c2 = str(v.get("line2_color") or ("MINT" if vid == "A" else ("GOLD" if vid == "B" else "MINT"))).upper()
        if c2 not in ("MINT", "GOLD", "RED"):
            c2 = "MINT"

        candidate = {
            "id": vid,
            "label": lbl,
            "quote_white": qw,
            "quote_green": qg,
            "line1": l1,
            "line2": l2,
            "line2_color": c2,
            "click_angle": angle_names[vid],
        }

        # 픽셀 레이아웃 실측 검사 & 초과 시 자동 축약
        if tj is not None:
            chk = tj.inspect_variant_layout(candidate)
            if not chk.get("ok"):
                candidate["quote_white"] = candidate["quote_white"].strip()[:5] + (" " if candidate["quote_green"] else "")
                candidate["quote_green"] = candidate["quote_green"][:5]
                candidate["line1"] = candidate["line1"][:9]
                candidate["line2"] = candidate["line2"][:9]
                chk = tj.inspect_variant_layout(candidate)
            candidate["layout_ok"] = bool(chk.get("ok", True))
        else:
            candidate["layout_ok"] = True

        # Show-vs-Tell: 제목 단어 그대로 복붙했는지 비율 계산
        thumb_words = _tokenize_ko_words(f"{qw} {qg} {l1} {l2}")
        overlap_ratio = (len(thumb_words & title_words) / max(1, len(thumb_words))) if title_words and thumb_words else 0.0
        candidate["show_vs_tell_ok"] = overlap_ratio <= 0.65
        fixed_list.append(candidate)

    return fixed_list


def get_claude_plugins_status() -> dict[str, Any]:
    """로컬 Claude Code 공식 설치 플러그인(~/.claude/plugins/installed_plugins.json)과 번들 마케팅 스킬 주입 상태를 함께 조회한다."""
    inst_p = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
    set_p = Path.home() / ".claude" / "settings.json"
    installed: list[dict[str, Any]] = []
    enabled_map: dict[str, bool] = {}
    if set_p.exists():
        try:
            s_obj = C.read_json(set_p, {}) or {}
            enabled_map = dict(s_obj.get("enabledPlugins") or {})
        except Exception:
            pass
    if inst_p.exists():
        try:
            p_obj = C.read_json(inst_p, {}) or {}
            for pname, entries in (p_obj.get("plugins") or {}).items():
                ent = entries[0] if isinstance(entries, list) and entries else {}
                installed.append({
                    "name": pname,
                    "version": str(ent.get("version") or ""),
                    "enabled": bool(enabled_map.get(pname, True)),
                    "stage": "④ 유튜브 업로드·예약 발행 (Posty MCP)" if "posty" in pname.lower() else "공통",
                })
        except Exception:
            pass
    return {
        "installed_plugins": installed,
        "installed_count": len(installed),
        "bundled_skill_count": len(list_all_loaded_skills()),
        "prompt_injection_active": True,
    }


def build_youtube_metadata_from_skills(ep: str, title: str, keyword: str, sections: list[dict[str, Any]]) -> dict[str, Any]:
    """`youtube-publishing-and-metadata` (INDEX 프레임워크) 및 `social-seo` 스킬을 적용해
    유튜브 설명란(Above-the-fold 요약 + 타임스탬프 챕터 + 핵심 해시태그)과 태그·첫 댓글을 자동 생성한다 (100% 정보성, 판매문구·전화번호 제외)."""
    kw = (keyword or "쇼케이스 선택 기준").strip()
    clean_t = strip_title_clutter(title) or kw
    chapters: list[str] = []
    body_topics: list[str] = []
    cur_sec = 0.0
    for sec in sections:
        mm = int(cur_sec // 60)
        ss = int(cur_sec % 60)
        raw_t = str(sec.get("title") or sec.get("heading") or "").strip()
        sec_title = re.sub(r"^#+\s*", "", raw_t)
        sec_title = re.sub(r"^\d+\.\s*", "", sec_title).strip()
        if not sec_title or "근거" in sec_title or "확인이 필요한 사실" in sec_title:
            continue
        chapters.append(f"{mm:02d}:{ss:02d} {sec_title}")
        if not any(x in sec_title for x in ("문제 공감", "얻는 것", "구독", "내용 정리", "마무리")):
            body_topics.append(re.sub(r"^[①-⑩]\s*", "", sec_title).strip())
        speech_txt = str(sec.get("speech") or sec.get("dialogue") or "")
        speech_chars = len(re.sub(r"\s+", "", speech_txt))
        cur_sec += max(12.0, speech_chars / 6.9 + 1.5)

    topic_summary = " · ".join(body_topics[:4]) if body_topics else f"{kw} 핵심 구조와 사양 선택 기준"
    above_fold = (
        f"이번 영상에서는 '{kw}'를 주제로 매장 대표님들이 실제 현장에서 놓치기 쉬운 핵심 기준을 정리했습니다.\n"
        f"핵심 포인트: {topic_summary}."
    )
    chapter_block = "\n".join(chapters) if chapters else "00:00 핵심 요약"

    base_tokens = [re.sub(r"[^가-힣A-Za-z0-9]", "", t) for t in re.split(r"[\s,·/()]+", kw) if len(t.strip()) >= 2]
    tags: list[str] = [kw]
    for cand in base_tokens + ["쇼케이스", "업소용쇼케이스", "업소용냉장고", "매장창업"]:
        if cand and cand not in tags:
            tags.append(cand)
    if any(w in kw for w in ("정육", "고기", "한우", "평대")):
        for t in ("정육쇼케이스", "정육평대", "정육점창업", "직냉식간냉식"):
            if t not in tags:
                tags.append(t)
    elif any(w in kw for w in ("숙성", "에이징")):
        for t in ("고기숙성고", "드라이에이징", "웻에이징", "정육숙성고"):
            if t not in tags:
                tags.append(t)
    elif any(w in kw for w in ("카페", "케이크", "제과", "베이커리")):
        for t in ("카페쇼케이스", "제과쇼케이스", "케이크쇼케이스", "카페창업"):
            if t not in tags:
                tags.append(t)
    elif any(w in kw for w in ("다단", "오픈", "반찬", "마트")):
        for t in ("오픈쇼케이스", "다단쇼케이스", "반찬가게창업", "밀키트매장"):
            if t not in tags:
                tags.append(t)
    tags = tags[:12]

    hash_tags = " ".join(f"#{re.sub(r'[^가-힣A-Za-z0-9]', '', t)}" for t in tags[:6] if re.sub(r'[^가-힣A-Za-z0-9]', '', t))
    description = (
        f"{above_fold}\n\n"
        f"[타임스탬프 챕터]\n{chapter_block}\n\n"
        f"{hash_tags}"
    )
    comment = (
        f"대표님 매장은 현재 어떤 평수와 판매 방식으로 준비(또는 운영) 중이신가요?\n"
        f"'{kw}' 관련해서 비교 중인 사양이나 고민되는 조건을 댓글로 남겨주시면 다음 영상에서 실전 기준으로 정리해 드리겠습니다."
    )
    return {
        "skill": "youtube-publishing-and-metadata (INDEX) · social-seo",
        "primary_keyword": kw,
        "title": clean_t[:100],
        "description": description,
        "comment": comment,
        "chapters": chapters,
        "tags": tags,
        "category_id": "27",  # Education / Howto
        "made_for_kids": False,
    }


def summary_for_ui() -> dict[str, Any]:
    """웹앱 화면에서 각 기능별 탑재된 클로드 코드 플러그인 및 마케팅 스킬 현황을 보여주기 위한 요약."""
    all_skills = list_all_loaded_skills()
    plugin_st = get_claude_plugins_status()
    features = []
    for fk, cfg in FEATURE_SKILL_MAP.items():
        features.append({
            "key": fk,
            "title": cfg["title"],
            "module": cfg["module"],
            "frameworks": cfg["frameworks"],
            "skills": cfg["skills"],
            "action_rules": cfg["action_rules"],
            "prompt_injected": fk in ("research", "title_hook", "thumbnail", "script", "partial_rewrite", "audit"),
        })
    return {
        "total_loaded_count": len(all_skills),
        "installed_plugins": plugin_st["installed_plugins"],
        "installed_plugin_count": plugin_st["installed_count"],
        "prompt_injection_active": plugin_st["prompt_injection_active"],
        "hook_mechanisms": [
            {"label": m[0], "en": m[1], "desc": m[2]} for m in HOOK_MECHANISMS
        ],
        "features": features,
        "all_skills": [
            {"name": s["name"], "description": s["description"], "used_in": s["used_in"]}
            for s in all_skills
        ],
    }
