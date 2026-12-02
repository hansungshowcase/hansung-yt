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
    Path.home() / ".agents" / "skills",
]

HOOK_MECHANISMS: list[tuple[str, str, str]] = [
    ("손실회피·돈낭비경고", "Loss Aversion / Cost Trap", "모르고 계약하면 수백만 원 날리거나 두 번 돈 쓰는 손실 지점 직격"),
    ("후회방지·실패차단훅", "Mistake / Regret Block", "겉모습·길이만 보고 샀다가 바꿀 수도 없어 땅을 치는 실패 상황 차단"),
    ("통념반박·착각격파훅", "Contrarian / Myth-Bust", "초보 창업자가 영업사원 말만 믿고 가장 많이 속는 착각 반박"),
    ("수명·선도격차후킹", "High-Stakes Gap Hook", "겉은 똑같은데 고기 색깔과 기계 수명이 극단적으로 갈리는 결정적 이유"),
    ("계약직전·긴급제동훅", "Stop-Before-Sign Hook", "견적서에 도장 찍기 직전 이거 안 따지면 고스란히 손해 보는 급소"),
]

LOSS_AVERSION_RE = re.compile(
    r"손해|후회|실패|낭비|날립|날리|두\s*번|중복|더\s*냅니다|더\s*듭니다|더\s*씁니다|불어납|백만\s*원|수백만\s*원|\d+만\s*원|못\s*바꿉|되돌리|버립|버리|속지|속습|속는|함정|실수|조심|피하|치명적|수명|변색|갈변|마릅|마를|고장|아끼려다|잘못|물방울|결로|김\s*서림|찜통|더운\s*바람|전기요금|전기세|추가금|별도|미끼|헛돈|다시\s*사|뜯어|고생|수업료|늦습|끝장"
)
STRONG_HOOK_RE = re.compile(
    r"모르면|안\s*정하면|만\s*보면|보고\s*고르면|보고\s*사면|사셨나요|보셨나요|멈추|멈칫|찍기\s*전|사기\s*전|들이기\s*전|착각|절대|왜\s|왜$|다릅니다|아닙니다|바뀝니다|뒤집|갈리는|가르는|갈립니다|진짜\s*이유|진짜\s*봐|숨은|이유|결말|진실|실체|비밀|공통점|차이점|놓치|몰랐던|아무도|업자|기사님|거꾸로|반대로|오히려|뜻밖|의외|단\s*하나|딱\s*하나|한\s*줄|한\s*군데|한\s*끗|\?|'|“"
)
DRY_TEXTBOOK_RE = re.compile(
    r"(?:온도부터[^,]*까지|출입문\s*치수부터[^,]*까지|구매\s*가이드$|완벽\s*정리$|총정리$|종류와\s*특징$)"
)
CLICHE_TITLE_RE = re.compile(
    r"확인할\s*\d+\s*가지|주의사항\s*\d+\s*가지|필수\s*체크|체크리스트|구매\s*가이드|완벽\s*가이드|완벽\s*정리|총정리|알아보겠|모르고\s*사면\s*후회합니다|잘못\s*고르면\s*후회합니다"
)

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
        "title": "② 유튜브 제목 카피라이팅 5안 (손실회피 · 강력 후킹 기본 탑재)",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py",
        "frameworks": [
            "Loss-Aversion & High-Tension Copywriting",
            "Caption-Writer Scroll-Stop First Line",
            "STAND Contrarian Hook",
            "CHAIN & INDEX Front-Loaded SEO",
        ],
        "skills": [
            "hook-writer",
            "caption-writer",
            "contrarian-and-opinion",
            "before-after-and-transformation",
            "viral-reverse-engineering",
            "writing-style-and-tone",
            "youtube-long-form",
            "youtube-publishing-and-metadata",
            "social-seo",
        ],
        "action_rules": [
            "[hook-writer + caption-writer (카피라이팅 제1원칙)] 밋밋한 교과서식 요약형 제목('~스펙 정리', '~부터 ~까지', '~체크리스트')은 전면 금지한다. **5개 후보 전부 기본적으로 손실회피 심리(모르면 돈 낭비·재구매 불가·고기 변색·중복 지출) 또는 강력한 스크롤 정지 후킹(착각 격파·결정적 격차·계약 직전 제동)**이 반드시 들어가야 한다.",
            "[contrarian-and-opinion (STAND) + before-after] 초보 구매자가 흔히 저지르는 실수('가로 길이만 보고 계약', '일반 냉장고랑 같겠지')를 정면으로 뒤집고, 알고 살 때와 모르고 살 때의 결과 격차를 선명한 구어 카피로 압축한다.",
            "[youtube-long-form (CHAIN) + INDEX] 저급 낚시어('전기세 폭탄', '충격')나 채널 꼬리표('쇼케이스 클래스', '박사', 'EP.01') 없이, 대본 본문이 실제로 증명하는 팩트 기반 손실회피 카피만 쓰며 앞 22자 안에 핵심 키워드를 배치한다.",
        ],
    },
    "thumbnail": {
        "title": "③ 썸네일 카피라이팅 3안(A/B/C) & CLICK 손실회피·후킹 검증",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py · tools/thumb_jisik.py",
        "frameworks": [
            "CLICK (Clarify → Lead → Invoke → Contrast → Keep testing)",
            "Loss-Aversion Micro-Copywriting (0.8초 위기감·후킹)",
            "Show-vs-Tell Complementarity",
        ],
        "skills": [
            "thumbnail-design",
            "hook-writer",
            "caption-writer",
            "quote-cards-and-text-graphics",
            "contrarian-and-opinion",
            "platform-specs-and-validation",
        ],
        "action_rules": [
            "[thumbnail-design (CLICK) + caption-writer + quote-cards] 썸네일에 건조한 부품명 나열('동파이프·스텐304 / 4대 스펙') 금지! **A/B/C 3안 모두 0.8초 만에 손실회피 성향을 건드리거나 클릭하지 않고는 못 배기는 후킹 카피**를 상단 말풍선과 하단 2줄에 장착한다.",
            "[Show vs Tell] 제목 문구를 그대로 복붙하지 않고 썸네일은 직관적 위기감·반전 질문을 던지고(Show) 제목이 구체 대상을 짚어 준다(Tell).",
            "[A/B/C 3대 후킹 각도 & 픽셀 검수] A안(손실회피·돈낭비 경고 카피), B안(착각반박·함정폭로 카피), C안(계약제동·강력후킹 카피) 3종을 모바일 가독 글자수(말풍선 11자·하단 10자 이내) 및 1280×720 픽셀 무결성으로 자동 검증한다.",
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
            "[educational-content-and-how-to (TEACH)] 소비자가 뜯어볼 수 없는 공장 내부 원부자재 나열(동파이프, 철판 번호 등)을 배제하고, 직냉·간냉, 내치·외치, 대면·오픈, 기성 규격·반입 동선, 유리·조명·총액 견적처럼 구매자가 실제로 고민하고 체크할 수 있는 선택지와 현업 업자 실무 조언만 가르친다.",
            "[scripting-and-storyboarding (SCENE)] 모든 섹션마다 **대사**(Audio/VO)와 **화면**(Visual: 비교 도표·체크카드 + 쇼케이스 부위별 실사 클로즈업) 2단 구성을 1:1 매칭하고 대사 2,800~3,500자(약 7.5~8.5분) 호흡을 지킨다.",
            "[writing-style-and-tone (STYLE)] AI 특유의 오글거리는 상황극·가짜 경험담·감정 과잉·기계적 대조문('~가 아니라 ~')·군더더기 서두를 완전히 걷어내고, 담백한 단문 구어체로 방식별 장단점과 매장 조건별 선택 기준을 또렷하게 짚어 준다.",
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
            "hyperframes",
            "hyperframes-cli",
            "hyperframes-registry",
            "media-use",
            "ai-music-and-sound",
            "suno",
            "podcast-and-audiograms",
            "youtube-publishing-and-metadata",
        ],
        "action_rules": [
            "[1~2단계 — WORDS & EDITS] ElevenLabs scribe_v2 원본 전사 타임스탬프와 대본 화면 메모를 대조해 ffmpeg 정밀 컷편집 구간을 확정한다.",
            "[3~4단계 — TALK, CLIP & Color] 섹션별 로직남(HeyGen) 내레이션 생성·ElevenLabs 재전사 SRT 정렬 및 아이폰 HDR 영상의 SDR BT.709 색보정을 수행한다.",
            "[5~8단계 — HyperFrames, SCORE & INDEX] Pexels/Unsplash 보충 + @dalbeehq 다크 스튜디오 HyperFrames 플로팅 UI 그래픽·실사 교차 컷인 + Mixkit BGM/SFX + 순흑색 박스 Pretendard 자막을 1920×1080 30fps로 합성한다.",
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
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'") or (s[0] == "“" and s[-1] == "”")):
        s = s[1:-1].strip()
    return re.sub(r"\s{2,}", " ", s).strip()


def evaluate_loss_aversion_and_hook(text: str) -> dict[str, Any]:
    """제목·썸네일 문구에 손실회피(Loss Aversion) 또는 강력한 스크롤 정지 후킹(Hook) 카피라이팅이 탑재되었는지 판별한다."""
    t = str(text or "").strip()
    has_loss = bool(LOSS_AVERSION_RE.search(t))
    has_hook = bool(STRONG_HOOK_RE.search(t))
    is_dry = bool(DRY_TEXTBOOK_RE.search(t)) and not has_loss
    passed = (has_loss or has_hook) and not is_dry
    if has_loss and has_hook:
        badge = "🔥 손실회피+강력후킹"
    elif has_loss:
        badge = "💸 손실회피 타격"
    elif has_hook:
        badge = "⚡ 호기심·반전 후킹"
    else:
        badge = "⚠ 후킹 약함"
    return {
        "has_loss_aversion": has_loss,
        "has_hook": has_hook,
        "is_dry_textbook": is_dry,
        "passed": passed,
        "badge": badge,
    }


def classify_title_hook_mechanism(title: str, fallback_idx: int = 0) -> str:
    """제목 문구가 손실회피·후킹 카피라이팅 5대 축 중 어디에 해당하는지 코드로 판별한다."""
    t = title or ""
    if re.search(r"못\s*바꿉|후회|실패|망합|버립|잘못\s*들이면", t):
        return "후회방지·실패차단훅"
    if re.search(r"돈|손해|낭비|날립|두\s*번|중복|아끼려다", t):
        return "손실회피·돈낭비경고"
    if re.search(r"착각|오해|속지|속는|보고\s*고르면|보고\s*사면|다릅니다|함정", t):
        return "통념반박·착각격파훅"
    if re.search(r"찍기\s*전|계약\s*전|사기\s*전|멈추|안\s*물어보면|모르면", t):
        return "계약직전·긴급제동훅"
    if re.search(r"차이|갈리는|가르는|수명|왜\s", t):
        return "수명·선도격차후킹"
    return HOOK_MECHANISMS[fallback_idx % len(HOOK_MECHANISMS)][0]


def _title_novelty_tokens(title: str, keyword: str = "") -> set[str]:
    """키워드 명사와 기능어를 제외한 제목 고유 소재·표현 어절 집합을 반환해 상투적 반복을 탐지한다."""
    kw_compact = re.sub(r"\s+", "", keyword or "")
    stop = {
        "쇼케이스", "정육쇼케이스", "반찬쇼케이스", "정육평대", "구매", "계약", "사기", "고르기",
        "고르면", "사면", "하면", "때문", "이유", "기준", "방법", "확인", "주의사항", "전", "후",
        "더", "꼭", "안", "못", "잘", "가장", "진짜", "정말", "바로", "이것", "여기",
    }
    if kw_compact:
        stop.add(kw_compact)
        for w in re.split(r"\s+", keyword or ""):
            if len(w) >= 2:
                stop.add(w)
    raw_words = re.findall(r"[0-9A-Za-z가-힣]{2,}", title or "")
    out: set[str] = set()
    for w in raw_words:
        stem = re.sub(r"(은|는|이|가|을|를|에|에서|으로|로|과|와|도|만|까지|부터|이라|라도|에는|엔)$", "", w)
        if len(stem) >= 2 and stem not in stop and stem not in kw_compact:
            out.add(stem[:4])
    return out


def _jaccard_overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, min(len(a), len(b)))


def score_and_filter_titles_with_skills(
    raw_titles: list[str],
    keyword: str = "정육쇼케이스",
    forbid_used: bool = True,
    previous_titles: list[str] | None = None,
    target_count: int = 5,
) -> list[dict[str, Any]]:
    """`hook-writer` + `caption-writer` + `contrarian-and-opinion` + `INDEX` 카피라이팅 기준을
    Python 코드로 실행해 뻔한 양산형 상투구와 이전 후보 중복을 걸러내고, 문장 구조가 서로 다른 고클릭 제목만 선별한다."""
    kw_tokens = [w for w in re.split(r"\s+", (keyword or "정육쇼케이스").strip()) if len(w) >= 2]
    primary_stem = kw_tokens[0].replace(" ", "") if kw_tokens else "쇼케이스"
    prev_token_sets = [_title_novelty_tokens(pt, keyword) for pt in (previous_titles or []) if str(pt).strip()]
    prev_norm_set = {re.sub(r"[^0-9A-Za-z가-힣]", "", str(pt)) for pt in (previous_titles or []) if str(pt).strip()}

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
    pool: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_titles or []):
        clean = strip_title_clutter(raw)
        if not clean or len(clean) < 12:
            continue
        norm_key = re.sub(r"[^0-9A-Za-z가-힣]", "", clean)
        if norm_key in seen or norm_key in prev_norm_set:
            continue
        if any(re.search(pat, clean, flags=re.I) for pat in banned_patterns):
            continue
        seen.add(norm_key)

        hk = evaluate_loss_aversion_and_hook(clean)
        score = 64
        notes: list[str] = []
        if hk["has_loss_aversion"]:
            score += 14
            notes.append("손실회피 타격")
        if hk["has_hook"]:
            score += 12
            notes.append("스크롤 정지 훅")
        if hk["is_dry_textbook"] or not hk["passed"]:
            score -= 22
            notes.append("평이한 나열형 감점")

        # 양산형 상투구 감점 ('확인할 4가지', '필수 체크', 기계적 '~하면 ~합니다' 등)
        is_cliche = bool(CLICHE_TITLE_RE.search(clean))
        if is_cliche:
            score -= 22
            notes.append("상투적 양산형 감점")

        compact_all = clean.replace(" ", "")
        compact_front = clean[:28].replace(" ", "")
        has_kw = (primary_stem[:4] in compact_all) or ("쇼케이스" in compact_all)
        seo_front = (primary_stem[:4] in compact_front) or ("쇼케이스" in compact_front)
        starts_with_kw = compact_all.startswith(primary_stem)
        if has_kw:
            score += 8
            notes.append("핵심 검색어 포함")
        if not starts_with_kw and has_kw:
            score += 4
            notes.append("비정형 선두 훅")

        # 의외성 질문·현장 대사 인용·역설 반전 가점
        if "?" in clean or re.search(r"['“”\"]", clean):
            score += 5
            notes.append("현장감·궁금증 유발")

        ln = len(clean)
        if 18 <= ln <= 46:
            score += 4
        elif ln > 54:
            score -= 8

        nov_tokens = _title_novelty_tokens(clean, keyword)
        max_prev_ov = max((_jaccard_overlap(nov_tokens, ps) for ps in prev_token_sets), default=0.0)
        if max_prev_ov >= 0.55:
            score -= 24
            notes.append("이전 후보 유사 감점")
        elif max_prev_ov >= 0.40:
            score -= 10

        mech = classify_title_hook_mechanism(clean, fallback_idx=idx)
        arch = (
            "quote" if re.search(r"['“”\"]", clean)
            else ("question" if "?" in clean else mech)
        )
        pool.append({
            "title": clean,
            "mechanism": mech,
            "copy_badge": hk["badge"],
            "hook_passed": hk["passed"],
            "seo_front": seo_front,
            "score": max(30, min(100, score)),
            "skill_notes": notes,
            "_nov_tokens": nov_tokens,
            "_starts_kw": starts_with_kw,
            "_arch": arch,
            "_is_cliche": is_cliche,
        })

    # 1차: 상투구가 아닌 후보들 중에서 아키타입이 골고루 섞이도록 버킷당 최고점 1개씩 우선 선발
    pool.sort(key=lambda x: (0 if x.get("_is_cliche") else 1, 1 if x.get("hook_passed") else 0, x.get("score", 0)), reverse=True)
    selected: list[dict[str, Any]] = []
    used_archs: set[str] = set()
    kw_start_cnt = 0
    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand["_is_cliche"] or not cand["hook_passed"]:
            continue
        if cand["_arch"] in used_archs:
            continue
        if cand["_starts_kw"] and kw_start_cnt >= 2 and len(pool) > target_count:
            continue
        if any(_jaccard_overlap(cand["_nov_tokens"], s["_nov_tokens"]) >= 0.48 for s in selected):
            continue
        selected.append(cand)
        used_archs.add(cand["_arch"])
        if cand["_starts_kw"]:
            kw_start_cnt += 1

    # 2차: 상투구가 아닌 남은 우수 후보 채우기 (소재 중복 여전히 차단)
    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand in selected or cand["_is_cliche"]:
            continue
        if cand["_starts_kw"] and kw_start_cnt >= 2 and len(pool) > target_count:
            continue
        if any(_jaccard_overlap(cand["_nov_tokens"], s["_nov_tokens"]) >= 0.48 for s in selected):
            continue
        selected.append(cand)
        if cand["_starts_kw"]:
            kw_start_cnt += 1

    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand not in selected:
            selected.append(cand)

    for it in selected:
        it.pop("_nov_tokens", None)
        it.pop("_starts_kw", None)
        it.pop("_arch", None)
        it.pop("_is_cliche", None)
    return selected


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
        "A": "손실회피·돈낭비 경고 카피",
        "B": "착각반박·함정폭로 카피",
        "C": "계약제동·강력후킹 카피",
    }
    fallback_hooks = (
        ("모르고 사면 ", "돈 날립니다"),
        ("길이만 보고 ", "사셨나요?"),
        ("도장 찍기 전 ", "멈추세요"),
    )
    default_labels = ("박사", "박사", "박사")
    fixed_list: list[dict[str, Any]] = []

    for i, raw_v in enumerate((variants or [])[:3]):
        vid = ("A", "B", "C")[i]
        v = dict(raw_v or {})
        v["id"] = vid
        lbl = "박사"
        qw = str(v.get("quote_white") or "").replace("사장님", "대표님").strip()
        qg = str(v.get("quote_green") or "").replace("사장님", "대표님").strip()
        l1 = str(v.get("line1") or "").replace("사장님", "대표님").strip()
        l2 = str(v.get("line2") or "").replace("사장님", "대표님").strip()
        if forbid_used:
            qw = qw.replace("중고", "신품")
            qg = qg.replace("중고", "기준")
            l1 = l1.replace("중고", "쇼케이스")
            l2 = l2.replace("중고", "핵심")

        # 손실회피·후킹 카피라이팅 코드 검증: 건조한 부품명만 나열해 훅이 없으면 상단 말풍선을 손실회피 후킹 문구로 보강
        full_copy_txt = f"{qw} {qg} {l1} {l2}"
        hk_eval = evaluate_loss_aversion_and_hook(full_copy_txt)
        if not hk_eval["passed"]:
            qw, qg = fallback_hooks[i]
            hk_eval = evaluate_loss_aversion_and_hook(f"{qw} {qg} {l1} {l2}")

        # CLICK 모바일 1초 가독 글자수 상한 보정 (과도한 길이만 정돈하고 실제 픽셀 폭은 아래 inspect_variant_layout으로 판별)
        if len(qw) + len(qg) > 15:
            qw = qw[:8].rstrip()
            qg = qg[:7].rstrip()
        if qw and not qw.endswith(" ") and qg:
            qw = qw + " "
        if len(l1) > 12:
            l1 = l1[:12].rstrip()
        if len(l2) > 12:
            l2 = l2[:12].rstrip()

        c2 = str(v.get("line2_color") or ("MINT" if vid == "A" else ("GOLD" if vid == "B" else "MINT"))).upper()
        if c2 not in ("MINT", "GOLD"):
            c2 = "GOLD" if vid == "B" else "MINT"

        candidate = {
            "id": vid,
            "label": lbl,
            "quote_white": qw,
            "quote_green": qg,
            "line1": l1,
            "line2": l2,
            "line2_color": c2,
            "click_angle": angle_names[vid],
            "copy_badge": hk_eval["badge"],
            "hook_passed": hk_eval["passed"],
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


def _format_yt_ts(sec: float) -> str:
    s = max(0, int(round(float(sec or 0.0))))
    hh = s // 3600
    mm = (s % 3600) // 60
    ss = s % 60
    return f"{hh}:{mm:02d}:{ss:02d}" if hh > 0 else f"{mm:02d}:{ss:02d}"


def build_chapter_timeline(
    sections: list[dict[str, Any]],
    section_timings: list[dict[str, Any]] | None = None,
    custom_labels: list[str] | None = None,
) -> tuple[list[str], str]:
    """YouTube 공식 챕터 규칙(00:00 시작, 최소 10초 간격, MM:SS 제목)을 만족하는 챕터 타임라인 리스트와 기준 출처를 반환한다."""
    chapters: list[str] = []
    timing_map: dict[int, float] = {}
    if section_timings:
        for i, item in enumerate(section_timings):
            sidx = int(item.get("section_idx", i))
            timing_map[sidx] = float(item.get("start_sec", 0.0))

    has_measured = bool(timing_map)
    cur_sec = 0.0
    last_ts = -999.0
    clean_idx = 0
    for i, sec in enumerate(sections or []):
        raw_t = str(sec.get("title") or sec.get("heading") or "").strip()
        sec_title = re.sub(r"^#+\s*", "", raw_t)
        sec_title = re.sub(r"^\d+\.\s*", "", sec_title).strip()
        if not sec_title or "근거" in sec_title or "확인이 필요한 사실" in sec_title:
            continue

        if custom_labels and clean_idx < len(custom_labels) and str(custom_labels[clean_idx]).strip():
            label = str(custom_labels[clean_idx]).strip()[:42]
        else:
            label = sec_title[:42]

        sec_idx = int(sec.get("idx", i))
        ts = timing_map.get(sec_idx, cur_sec) if has_measured else cur_sec
        if clean_idx == 0:
            ts = 0.0
        elif ts - last_ts < 10.0:
            ts = last_ts + 10.0

        chapters.append(f"{_format_yt_ts(ts)} {label}")
        last_ts = ts
        clean_idx += 1

        speech_txt = str(sec.get("speech") or sec.get("dialogue") or "")
        speech_chars = len(re.sub(r"\s+", "", speech_txt))
        cur_sec += max(12.0, speech_chars / 6.9 + 0.55)

    if not chapters:
        chapters = ["00:00 인트로 및 핵심 요약"]
    src_lbl = "실측 내레이션 시각 기준" if has_measured else "대본 분량 추정 시각 (제작 완료 시 실측 자동 동기화)"
    return chapters, src_lbl


def _extract_script_seo_tags(title: str, keyword: str, full_script_text: str) -> list[str]:
    """확정 대본 본문과 제목·키워드에서 실제 유튜브 검색 수요가 높은 메타태그(총 460자 이내)를 자동 추출한다."""
    kw = (keyword or "쇼케이스 선택 기준").strip()
    corpus = f"{title} {kw} {full_script_text}"
    tags: list[str] = []

    def _add(t: str):
        t = re.sub(r"[#\"'“”‘’<>]", "", str(t or "")).strip()
        t = re.sub(r"\s{2,}", " ", t)
        if not t or len(t) < 2 or len(t) > 35:
            return
        if any(bad in t for bad in ("한성쇼케이스", "김포공장", "031-", "사장님")):
            return
        if t.lower() not in {x.lower() for x in tags}:
            tags.append(t)

    _add(kw)
    _weak_single_tokens = {
        "구매할", "구매", "주의사항", "방법", "이유", "고르는", "고르는법", "알아보기",
        "정리", "비교", "선택", "기준", "하는", "되는", "위한", "완벽", "총정리", "필수",
    }
    for tok in re.split(r"[\s,·/()]+", kw):
        t_clean = tok.strip()
        if len(t_clean) >= 3 and t_clean not in _weak_single_tokens and not re.search(r"(할|하는|되는|위한)$", t_clean):
            _add(t_clean)

    is_meat_topic = bool(re.search(r"정육|식육|한우|한돈|고기|평대|숙성고", f"{title} {keyword}"))
    # 대본 내 실제 등장한 도메인 스펙·비교·검색어 매핑 (주제 키워드 도메인 우선 배치)
    domain_patterns = [
        (r"앞문|미닫이|슬라이딩", ["앞문형 쇼케이스", "미닫이 반찬쇼케이스", "슬라이딩 도어 쇼케이스"]),
        (r"반찬|밀키트|마트", ["반찬쇼케이스", "반찬가게 쇼케이스", "밀키트 쇼케이스", "업소용 반찬냉장고"]),
        (r"카페|케이크|제과|베이커리|마카롱", ["카페 쇼케이스", "제과 쇼케이스", "케이크 쇼케이스", "카페 창업 장비"]),
        (r"숙성고|드라이에이징|웻에이징", ["고기숙성고", "드라이에이징 숙성고", "웻에이징", "정육 숙성고 추천"]),
        (r"정육\s*쇼케이스|정육점", ["정육쇼케이스", "정육쇼케이스 추천", "정육쇼케이스 구매", "정육쇼케이스 가격", "정육점 창업", "정육평대"]),
        (r"다단|오픈\s*쇼케이스", ["다단 쇼케이스", "다단 오픈쇼케이스"]),
        (r"대면형|오픈형|오픈\s*평대|세미다단", ["대면형 쇼케이스", "오픈형 쇼케이스"] + (["유럽형 쇼케이스"] if is_meat_topic else [])),
        (r"직냉식|간냉식|자동\s*제상", ["직냉식 간냉식 차이", "직냉식 쇼케이스", "간냉식 쇼케이스", "쇼케이스 자동제상"]),
        (r"동파이프|구리|알루미늄", ["구리 동파이프", "쇼케이스 배관", "업소용 냉장고 수명"]),
        (r"스텐\s*304|STS304|430", ["스텐 304", "업소용 쇼케이스 자재"]),
        (r"900|1100|깊이|기성\s*규격|4자|5자|6자|7자|8자", ["쇼케이스 규격", "쇼케이스 6자", "쇼케이스 깊이 900 1100"] + (["정육쇼케이스 사이즈"] if is_meat_topic else [])),
        (r"콤프레셔|마력|인버터|외치|실외기|내장형", ["쇼케이스 콤프레셔", "외치형 쇼케이스", "실외기 분리형", "인버터 쇼케이스"]),
        (r"열선|페어\s*유리|결로|김서림", ["쇼케이스 결로 방지", "열선 페어유리"]),
        (r"정육\s*전용|선홍빛|갈변", ["정육점 조명", "정육 전용 LED", "고기 갈변 방지"]),
        (r"LED|조명", ["쇼케이스 LED 조명"] + (["정육점 조명", "정육 전용 LED"] if is_meat_topic else [])),
        (r"중고|폐업", ["중고 쇼케이스", "중고 정육쇼케이스 주의사항"] if is_meat_topic else ["중고 쇼케이스"]),
        (r"청소|절전|전기세|방열핀", ["쇼케이스 전기세 절약", "업소용 쇼케이스 관리법"]),
        (r"견적|총액|반입|A/S|보증", ["쇼케이스 견적 비교", "업소용 냉장고 AS", "업소용 쇼케이스 고르는법"]),
    ]
    for pat, kws in domain_patterns:
        if re.search(pat, corpus, re.I):
            for k in kws:
                _add(k)

    for base in ("업소용 쇼케이스", "업소용 냉장고", "쇼케이스 구매 가이드", "자영업 창업"):
        _add(base)

    # YouTube API snippet.tags 총합 500자 제한 안전 준수 (460자 이내)
    out: list[str] = []
    tot_len = 0
    for t in tags:
        add_len = len(t) + (1 if out else 0)
        if tot_len + add_len > 460 or len(out) >= 22:
            break
        out.append(t)
        tot_len += add_len
    return out


DEFAULT_PINNED_COMMENT = (
    "👉 카카오톡 문의\n"
    "https://pf.kakao.com/_wxlvAn/friend\n\n"
    "👉 홈페이지 바로가기\n"
    "https://hansungshowcase.kr/"
)


def _wrap_ko_sentence(sent: str, target_len: int = 38, max_len: int = 46) -> list[str]:
    """단일 한글 문장을 의미 단위(절·쉼표) 기준으로 1~3줄로 자연스럽게 줄바꿈한다."""
    sent = sent.strip()
    if not sent:
        return []
    if len(sent) <= max_len:
        return [sent]
    parts = [p.strip() for p in re.split(r"(?<=,)\s+|(?<=고)\s+|(?<=며)\s+|(?<=면)\s+|(?<=지만)\s+", sent) if p.strip()]
    lines: list[str] = []
    buf = ""
    for p in parts:
        cand = (buf + " " + p).strip() if buf else p
        if len(cand) <= max_len:
            buf = cand
        else:
            if buf:
                lines.append(buf)
            if len(p) <= max_len:
                buf = p
            else:
                words = p.split()
                wbuf = ""
                for wd in words:
                    wc = (wbuf + " " + wd).strip() if wbuf else wd
                    if len(wc) <= target_len or not wbuf:
                        wbuf = wc
                    else:
                        lines.append(wbuf)
                        wbuf = wd
                buf = wbuf
    if buf:
        lines.append(buf)
    return [ln for ln in lines if ln]


def format_youtube_description_readable(desc: str) -> str:
    """타임라인 챕터를 제외한 모든 유튜브 설명란 문단을 문장 완결성을 지키는 2~3줄 단위 끊어쓰기로 정돈한다."""
    txt = str(desc or "").replace("\r\n", "\n").strip()
    if not txt:
        return ""

    raw_lines = [ln.rstrip() for ln in txt.split("\n")]
    out_blocks: list[str] = []
    i = 0
    n = len(raw_lines)

    while i < n:
        ln = raw_lines[i].strip()
        if not ln:
            i += 1
            continue

        # 1) [타임라인 챕터] / [타임스탬프 챕터] 블록은 유튜브 챕터 인식을 위해 줄붙임 그대로 보존
        if re.match(r"^\[(?:타임라인|타임스탬프)[^\]]*\]$", ln):
            chap_lines = [ln]
            i += 1
            while i < n:
                cl = raw_lines[i].strip()
                if not cl:
                    i += 1
                    if len(chap_lines) > 1:
                        break
                    continue
                if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", cl):
                    chap_lines.append(cl)
                    i += 1
                else:
                    break
            out_blocks.append("\n".join(chap_lines))
            continue

        # 2) 단독 타임스탬프 목록
        if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", ln):
            chap_lines = []
            while i < n and re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", raw_lines[i].strip()):
                chap_lines.append(raw_lines[i].strip())
                i += 1
            out_blocks.append("\n".join(chap_lines))
            continue

        # 3) 하단 해시태그 블록 (3개씩 2줄 이내로 보기 좋게 줄바꿈)
        if ln.startswith("#") and all(tok.startswith("#") for tok in ln.split()):
            tags: list[str] = []
            while i < n and raw_lines[i].strip().startswith("#"):
                tags.extend(t for t in raw_lines[i].strip().split() if t.startswith("#"))
                i += 1
            uniq_tags = list(dict.fromkeys(tags))
            tag_rows = [" ".join(uniq_tags[k:k + 3]) for k in range(0, len(uniq_tags), 3)]
            out_blocks.append("\n".join(tag_rows))
            continue

        # 4) 섹션 헤더 ([영상 핵심 정리] 등)
        if re.match(r"^\[[^\]]+\]$", ln):
            out_blocks.append(ln)
            i += 1
            continue

        # 5) 체크 포인트(✔ / •) 블록: 긴 항목은 2~3줄 소단락으로, 짧은 항목은 2~3줄씩 묶어 배치
        if ln.startswith(("✔", "✓", "•")):
            short_group: list[str] = []
            while i < n and raw_lines[i].strip().startswith(("✔", "✓", "•")):
                bl = raw_lines[i].strip()
                i += 1
                # 이미 바로 아래에 이어지는 설명 줄(비어 있지 않고 새 기호/헤더가 아닌 줄)이 있으면 함께 수집
                cont_lines: list[str] = []
                while i < n:
                    nxt = raw_lines[i].strip()
                    if not nxt or nxt.startswith(("✔", "✓", "•", "#", "[")) or re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", nxt):
                        break
                    cont_lines.append(nxt)
                    i += 1
                if cont_lines:
                    if short_group:
                        out_blocks.append("\n".join(short_group))
                        short_group = []
                    wrapped_cont: list[str] = []
                    for cl_item in cont_lines:
                        wrapped_cont.extend(_wrap_ko_sentence(cl_item, target_len=38, max_len=46))
                    out_blocks.append("\n".join([bl] + wrapped_cont[:2] if len(wrapped_cont) <= 2 else [bl, wrapped_cont[0], " ".join(wrapped_cont[1:])]))
                elif ":" in bl and len(bl) > 44:
                    head_p, body_p = bl.split(":", 1)
                    if short_group:
                        out_blocks.append("\n".join(short_group))
                        short_group = []
                    wrapped_body = _wrap_ko_sentence(body_p.strip(), target_len=36, max_len=45)
                    if len(wrapped_body) <= 2:
                        stanza = [head_p.strip()] + wrapped_body
                    else:
                        # 본문이 3줄 이상이면 2줄로 균등 분할해 총 3줄(제목 1줄 + 설명 2줄) 유지
                        full_b = body_p.strip()
                        mid = len(full_b) // 2
                        sp_pos = full_b.find(" ", mid)
                        if sp_pos == -1:
                            sp_pos = mid
                        stanza = [head_p.strip(), full_b[:sp_pos].strip(), full_b[sp_pos:].strip()]
                    out_blocks.append("\n".join(stanza))
                elif len(bl) > 48:
                    if short_group:
                        out_blocks.append("\n".join(short_group))
                        short_group = []
                    wrapped = _wrap_ko_sentence(bl, target_len=38, max_len=46)
                    out_blocks.append("\n".join(wrapped[:3]))
                else:
                    short_group.append(bl)
                    if len(short_group) == 3:
                        out_blocks.append("\n".join(short_group))
                        short_group = []
            if short_group:
                out_blocks.append("\n".join(short_group))
            continue

        # 6) 일반 설명 문단: 문장 중간이 끊기지 않게 문장 단위로 묶어 2~3줄 단락 구성
        joined_para = []
        while i < n:
            cur = raw_lines[i].strip()
            if not cur or re.match(r"^\[[^\]]+\]$", cur) or cur.startswith(("✔", "✓", "•", "#")) or re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", cur):
                break
            joined_para.append(cur)
            i += 1
        full_para = " ".join(joined_para)
        sents = [s.strip() for s in re.split(r"(?<=[.?!])\s+", full_para) if s.strip()]
        stanza_acc: list[str] = []
        for s in sents:
            s_lines = _wrap_ko_sentence(s, target_len=38, max_len=46)
            if stanza_acc and len(stanza_acc) + len(s_lines) > 3:
                out_blocks.append("\n".join(stanza_acc))
                stanza_acc = list(s_lines[:3])
            else:
                stanza_acc.extend(s_lines[:3])
            if len(stanza_acc) >= 2:
                out_blocks.append("\n".join(stanza_acc))
                stanza_acc = []
        if stanza_acc:
            out_blocks.append("\n".join(stanza_acc))

    return "\n\n".join(b for b in out_blocks if b.strip()).strip()


def build_youtube_metadata_from_skills(
    ep: str,
    title: str,
    keyword: str,
    sections: list[dict[str, Any]],
    section_timings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """`youtube-publishing-and-metadata` (INDEX) + `social-seo` + `hashtag-strategy` 스킬을 적용해
    대본 내용을 분석한 유튜브 설명란(SEO 요약 + 핵심 정리 + 챕터 타임라인 + 해시태그), 검색 메타태그(최대 22개), 고정 첫 댓글을 생성한다."""
    kw = (keyword or "쇼케이스 선택 기준").strip()
    clean_t = strip_title_clutter(title) or kw
    chapters, timing_source = build_chapter_timeline(sections, section_timings=section_timings)

    body_bullets: list[str] = []
    full_dialogue_parts: list[str] = []
    for sec in sections or []:
        raw_t = str(sec.get("title") or sec.get("heading") or "").strip()
        sec_title = re.sub(r"^#+\s*", "", raw_t)
        sec_title = re.sub(r"^\d+\.\s*", "", sec_title).strip()
        dlg = str(sec.get("speech") or sec.get("dialogue") or "").strip()
        if dlg:
            full_dialogue_parts.append(dlg)
        if sec_title and not any(x in sec_title for x in ("문제 공감", "얻는 것", "구독", "내용 정리", "마무리", "근거", "확인이 필요한 사실")):
            clean_b = re.sub(r"^[①-⑩]\s*", "", sec_title).strip()
            body_bullets.append(f"✔ {clean_b}")

    full_script_txt = "\n".join(full_dialogue_parts)
    tags = _extract_script_seo_tags(clean_t, kw, full_script_txt)

    above_fold = (
        f"{clean_t}\n"
        f"'{kw}'를 준비하시는 대표님들이 겉모습과 가격표만 보고 손해 보지 않도록,\n"
        f"현장에서 꼭 따져야 할 핵심 기준만 깔끔하게 정리했습니다."
    )
    takeaway_block = "\n".join(body_bullets[:5]) if body_bullets else f"✔ {kw} 핵심 사양과 매장별 선택 기준 총정리"
    chapter_block = "\n".join(chapters)
    hashtags = [f"#{re.sub(r'[^가-힣A-Za-z0-9]', '', t)}" for t in tags[:6] if re.sub(r'[^가-힣A-Za-z0-9]', '', t)]
    hash_line = " ".join(dict.fromkeys(hashtags))

    raw_description = (
        f"{above_fold}\n\n"
        f"[영상 핵심 정리]\n{takeaway_block}\n\n"
        f"[타임라인 챕터]\n{chapter_block}\n\n"
        f"{hash_line}"
    )
    description = format_youtube_description_readable(raw_description)
    comment = DEFAULT_PINNED_COMMENT
    return {
        "skill": "youtube-publishing-and-metadata (INDEX) · social-seo · hashtag-strategy",
        "primary_keyword": kw,
        "title": clean_t[:100],
        "description": description,
        "comment": comment,
        "chapters": chapters,
        "timing_source": timing_source,
        "tags": tags,
        "hashtags": list(dict.fromkeys(hashtags)),
        "category_id": "27",  # Education / Howto
        "made_for_kids": False,
        "updated_at": C.now_ko(),
    }


_SUMMARY_UI_CACHE: dict[str, Any] = {"at": 0.0, "data": None}


def summary_for_ui() -> dict[str, Any]:
    """웹앱 화면에서 각 기능별 탑재된 클로드 코드 플러그인 및 마케팅 스킬 현황을 보여주기 위한 요약."""
    import time as _time
    now = _time.time()
    if _SUMMARY_UI_CACHE["data"] is not None and (now - _SUMMARY_UI_CACHE["at"]) < 60.0:
        return _SUMMARY_UI_CACHE["data"]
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
    res = {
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
    _SUMMARY_UI_CACHE["at"] = now
    _SUMMARY_UI_CACHE["data"] = res
    return res
