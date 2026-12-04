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
    Path.home() / ".claude" / "plugins" / "cache",
    Path.home() / ".claude" / "plugins" / "synced",
    Path.home() / ".agents" / "skills",
]

# 핵심 손실회피·카피라이팅·말투 스킬은 260자 조각이 아니라 핵심 규칙 표 전체가 프롬프트에 실리도록 상한을 넉넉히 부여
SKILL_EXCERPT_CAPS: dict[str, int] = {
    "ad-loss-aversion": 3400,
    "ad-hook-system": 2400,
    "copy-that-sells": 2200,
    "human-tone-writing": 1800,
    "ad-creative": 1600,
    "hook-writer": 1100,
}

HOOK_MECHANISMS: list[tuple[str, str, str]] = [
    ("견적착시·추가금역전", "Drip-Fee / Price Anchor Loss", "최저가 본체값만 믿고 계약했다가 부가세·운반·하차·옵션비가 붙어 총액이 더 나가는 손실 직격"),
    ("폐기·한여름영업중단", "Daily Spoilage / Downtime Loss", "고기 갈변·반찬 폐기·한여름 고장으로 애써 채운 진열장을 통째로 버리고 장사 접는 손실 직격"),
    ("철거불가·중복지출", "Sunk Cost / Double-Pay Loss", "목공·문폭·기성규격을 놓쳐 문 앞에서 멈추거나 사다리차·주문제작비 백만 원을 두 번 쓰는 손실 직격"),
    ("전기세누수·찜통매장", "Ongoing Cost Bleed Loss", "내치형 열기·냉기 누수로 에어컨을 틀어도 매장이 덥고 매달 전기요금이 줄줄 새는 지속 손실 직격"),
    ("진열실패·손님이탈", "Visibility / Walk-Out Loss", "결로·김서림·그늘진 조명·뻑뻑한 문 때문에 멀쩡한 상품이 안 보여 손님이 그냥 나가는 매출 손실 직격"),
]

LOSS_AVERSION_RE = re.compile(
    r"손해|후회|실패|낭비|날립|날리|날아갑|날아가|두\s*번|중복|더\s*냅니다|더\s*듭니다|더\s*씁니다|더\s*나옵|더\s*나갑|더\s*비싸|깨집|깨지|불어납|뜯깁|뜯기|"
    r"백만\s*원|수백만\s*원|\d+만\s*원|차이\s*날까|차이\s*납니다|못\s*바꿉|바꿀\s*수도\s*없|못\s*빼|안\s*들어갑|안\s*들어가|문\s*앞에서\s*멈|되돌리|뜯어|다시\s*사|사다리차|철거|"
    r"버립|버리|폐기|상합|상해|변색|갈변|마릅|마를|시들|멈추면|멈춰|고장|장사\s*접|장사\s*못|망칩|고생|"
    r"전기요금|전기세|새어|샙니다|줄줄|찜통|안\s*시원|더워집|더워지|"
    r"뿌예져|뿌옇게|하얘져|습기\s*차|안\s*보여|안\s*보입|물방울|결로|김\s*서림|"
    r"그냥\s*갑니다|그냥\s*나갑|놓칩니다|발길\s*끊|"
    r"속지|속습|속는|당합|당한다|아끼려다|추가금|헛돈|수업료"
)
STRONG_HOOK_RE = re.compile(
    r"모르면|모르고|안\s*보고|안\s*따지고|안\s*물어보고|안\s*정하면|안\s*재고|끝내고|끝난\s*뒤|만\s*보면|만\s*믿고|보고\s*고르면|보고\s*사면|"
    r"골랐다가|시켰다가|들였다가|샀다가|계약했다가|제일\s*싼|똑같은|"
    r"사셨나요|보셨나요|멈추|사기\s*전|들이기\s*전|착각|절대|왜\s|왜$|다릅니다|아닙니다|바뀝니다|"
    r"놓치면|아무도|업자|거꾸로|반대로|오히려|\?"
)
DRY_TEXTBOOK_RE = re.compile(
    r"(?:온도부터[^,]*까지|출입문\s*치수부터[^,]*까지|구매\s*가이드$|완벽\s*정리$|총정리$|종류와\s*특징$)"
)
CLICHE_TITLE_RE = re.compile(
    r"확인할\s*\d+\s*가지|주의사항\s*\d+\s*가지|필수\s*체크|체크리스트|구매\s*가이드|완벽\s*가이드|완벽\s*정리|총정리|알아보겠|"
    r"모르고\s*사면\s*후회합니다|잘못\s*고르면\s*후회합니다|모르고\s*사면\s*돈\s*날립니다|"
    r"벌어지는\s*일$|뒤집히는\s*순간$|먼저\s*볼\s*기능$|넣을\s*[^,]{0,14}조건$|뿌예지는\s*이유$|아무도\s*안\s*말해\s*준\s*것$|몰랐던\s*진실$|숨은\s*비밀$"
)
# AI 카피라이터·번역투·문학소녀 냄새 패턴 (있으면 즉시 감점·후순위 강등)
AI_TITLE_SMELL_RE = re.compile(
    r"려고요\?|충분할까요\?|빠졌으면|빠진\s*[가-힣]*쇼케이스|돌아섭니다|도로\s*냅니다|고스란히|떠안습|"
    r"문틈으로|앞에서\s*손님은|도장\s*찍으려|붙으면\s*왜\s*[^?]*비싸질까|빠졌으면\s*설치\s*날|"
    r"손끝에서|발끝에서|눈끝에서|갈림길|운명이\s*갈리|승부가\s*갈리|성패가\s*갈리|에서\s*갈리는"
)
# 본론에서 풀어야 할 세부 사양·회계 용어 스포일러 (주제 키워드에 없을 때 제목에 박으면 설명충 AI 제목이 됨)
TITLE_TECH_SPOILER_RE = re.compile(
    r"부가세|하차비|안착비|배관비|자동\s*닫힘|고무\s*패킹|다보\s*구멍|콤프레셔|컴프레서|방열핀|응축기|열선|페어\s*유리|복층\s*유리|나이트\s*커버"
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
        "title": "② 유튜브 제목 카피라이팅 5안 (전망이론 손실회피 · 5대 손실 지렛대 · 명사형 끝맺음 금지)",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py",
        "frameworks": [
            "Prospect Theory Loss-Aversion (잃는 고통 = 이득의 2배)",
            "Ad-Hook-System Matrix (5대 손실 장면 분산)",
            "Copy-That-Sells 4 U's (Useful · Urgent · Unique · Ultra-specific)",
            "Human-Tone-Writing (명사형 끝맺음 금지 · 서술어 완결)",
            "CHAIN & INDEX Front-Loaded SEO",
        ],
        "skills": [
            "ad-loss-aversion",
            "ad-hook-system",
            "copy-that-sells",
            "human-tone-writing",
            "hook-writer",
            "contrarian-and-opinion",
            "before-after-and-transformation",
            "youtube-long-form",
            "youtube-publishing-and-metadata",
            "social-seo",
        ],
        "action_rules": [
            "[ad-loss-aversion (전망이론 손실회피)] '좋아진다'보다 '모르고 사면 무엇을 잃는가(생돈 더 깨짐·백만 원 날림·한 번 들이면 무거워 못 바꿈·첫 여름에 반찬/고기 다 버림·에어컨 틀어도 전기세만 샘)'를 짚되, **왜 그런지 세부 부품 정답(부가세·열선·자동닫힘·콤프레셔·배관비)은 제목에서 숨겨 클릭할 궁금증을 남긴다.**",
            "[human-tone-writing (진짜 사람 구어체 · AI 카피 냄새 제로)] ① 한 호흡 한 문장(20~35자)으로 툭 던진다. ② 자문자답 2문장('~하려고요? ~합니다'), 가짜 상황극 따옴표('''1년 보증 있죠?'''), 가운뎃점('·'), 쉼표 2절 짜깁기, 번역투('~빠졌으면'), 문학체('손님은 그냥 돌아섭니다') 전면 금지. ③ 명사형 끝맺음('~순간', '~일', '~조건', '~기능', '~이유') 금지, 자연스러운 입말 서술어('~깨집니다', '~날아갑니다', '~바꿀 수도 없습니다', '~다 버립니다', '~차이 날까요?')로 끝맺는다.",
            "[youtube-long-form (CHAIN) + INDEX] 호칭은 '대표님'('사장님' 금지), 자사명('한성쇼케이스')·채널 꼬리표·허위 창작 숫자 금지, 장비 키워드 필수 포함.",
        ],
    },
    "thumbnail": {
        "title": "③ 썸네일 카피라이팅 3안(A/B/C) & CLICK 손실회피·후킹 검증",
        "module": "webapp/hy/generator.py · webapp/hy/skills.py · tools/thumb_jisik.py",
        "frameworks": [
            "Prospect Theory Loss-Aversion Micro-Copy (0.8초 손실 직격)",
            "CLICK (Clarify → Lead → Invoke → Contrast → Keep testing)",
            "Show-vs-Tell Complementarity",
        ],
        "skills": [
            "ad-loss-aversion",
            "ad-hook-system",
            "copy-that-sells",
            "thumbnail-design",
            "hook-writer",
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
            "ad-loss-aversion",
            "youtube-long-form",
            "hook-writer",
            "copy-that-sells",
            "human-tone-writing",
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
            "[EP01 골든 기준 직관성 (Effortless Clarity)] 유치한 어린아이 말투('초등학교 자' 등)나 기계적인 홈쇼핑 예고 멘트는 절대 쓰지 않는다. 20년 현장 전문가의 신뢰감 있고 편안한 구어체를 유지하면서, 처음 듣는 초보자(초등학생도 이해할 눈높이)가 귀로만 들어도 1초 만에 원리·인과관계가 그려지도록 자연스러운 생활 비유(김치냉장고, 아파트 이중창, 자동차 뒷유리 열선, 방 안에 둔 에어컨 실외기, 찬 물컵 물방울 등)로 풀어 준다.",
            "[ad-loss-aversion + youtube-long-form (실익·손실회피 기반 자연스러운 리텐션)] ① 1번(문제 공감)에서 똑같아 보이는 장비의 가격·성능 격차 의문과 잘못 샀을 때 겪는 현실 손실(무거워 교체 불가·수리비·여름 폐기)을 짚고, ② 2번(얻는 것)에서 끝까지 보면 아끼는 구체적 이득(100만 원+ 절감·스스로 판단할 기준)과 4가지 핵심 기준 오픈루프를 건 뒤 '바로 시작하겠습니다.'로 넘어간다. ③ 본론 3~6번은 억지 낚시 멘트가 아니라 각 파트마다 모르면 돈 새는 지점·장단점·매장 실물 확인 포인트를 빽빽하게 채워 내용의 깊이로 끝까지 보게 만든다.",
            "[educational-content-and-how-to (TEACH) + SCENE + STYLE] 소비자가 뜯어볼 수 없는 공장 내부 원부자재(동파이프, 철판 번호 등)와 오글거리는 가짜 상황극·기계적 대조문('~가 아니라 ~')을 배제하고, 모든 섹션마다 **대사**와 **화면** 2단 구성을 1:1 매칭하며 순수 대사 3,300~4,350자 호흡을 지킨다.",
        ],
    },
    "partial_rewrite": {
        "title": "⑤ 파트별 컨펌 & 부분 피드백 핀셋 재작업",
        "module": "webapp/hy/generator.py (partial_rewrite_section)",
        "frameworks": ["STYLE 4-Pass Edit", "TEACH Accuracy Gate", "SCENE Paper-Cut"],
        "skills": [
            "ad-loss-aversion",
            "human-tone-writing",
            "youtube-long-form",
            "writing-style-and-tone",
            "educational-content-and-how-to",
            "scripting-and-storyboarding",
            "brand-review",
            "content-research-and-sourcing",
        ],
        "action_rules": [
            "[초등학생 눈높이 + 손실회피·이득 리텐션 핀셋 재작성] 컨펌된 다른 파트는 1글자도 건드리지 않고, 지정된 파트의 **대사**와 **화면**만 초등학생도 1초 만에 그림이 그려지는 쉬운 일상어·짧은 호흡으로 다듬고, 본론 파트라면 첫 문장에 얻을 이득이나 피할 손실을 선명하게 짚어 시청 지속력을 높인다.",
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


def _extract_skill_framework_digest(body: str, max_chars: int = 700, skill_name: str = "") -> str:
    """SKILL.md 본문에서 핵심 프레임워크·심리 지렛대·금지 규칙을 손실 없이 고밀도로 발췌한다."""
    if not body:
        return ""
    sections = re.split(r"(?m)^(?=##\s+)", body)
    sname = (skill_name or "").strip().lower()

    if sname == "ad-loss-aversion":
        kept = [
            sec.strip()
            for sec in sections
            if sec.strip() and not any(skip in sec.splitlines()[0] for skip in ("5. 터지는 릴스", "6. 프로그램 탑재"))
        ]
        txt = "\n".join(kept).replace("사장님", "대표님")
        return txt[:max_chars]

    if sname == "human-tone-writing":
        kept = [
            sec.strip()
            for sec in sections
            if sec.strip() and any(k in sec.splitlines()[0] for k in ("규칙", "명사형 끝맺음", "유튜브 제목 AI"))
        ]
        txt = "\n".join(kept).replace("사장님", "대표님")
        return txt[:max_chars]

    picked: list[str] = []
    priority_keywords = (
        "손실회피", "심리 지렛대", "손실 장면", "멘트 쓰는 규칙", "명사형 끝맺음",
        "generation pipeline", "hook opening moves", "common failure",
        "idea pass", "headline pass", "self-edit",
        "framework", "step 2", "step 3", "step 4", "quality bar", "the pov", "definition of done",
    )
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


def _resolve_skill_md_path(skill_name: str) -> Path | None:
    """사용자 로컬 최신 스킬(~/.claude/skills) → 프로젝트 번들(skills/claude_marketing) → 플러그인 캐시 순으로 탐색."""
    user_direct = Path.home() / ".claude" / "skills" / skill_name / "SKILL.md"
    if user_direct.is_file():
        return user_direct
    bundled = SKILLS_ROOT / skill_name / "SKILL.md"
    if bundled.is_file():
        return bundled
    for ext_base in EXTERNAL_SKILL_DIRS:
        if not ext_base.exists():
            continue
        direct = ext_base / skill_name / "SKILL.md"
        if direct.is_file():
            return direct
        matches = [m for m in ext_base.rglob(f"{skill_name}/SKILL.md") if m.is_file()]
        if matches:
            return max(matches, key=lambda p: p.stat().st_mtime)
    return None


def load_skill_doc(skill_name: str, max_chars: int = 1800) -> dict[str, Any]:
    """클로드 코드 마케팅 스킬(`~/.claude/skills` · `skills/claude_marketing` · 플러그인 캐시)을 읽는다."""
    p = _resolve_skill_md_path(skill_name)
    if p is None or not p.exists():
        return {"name": skill_name, "exists": False, "description": "", "excerpt": "", "framework_digest": ""}
    eff_cap = max(int(max_chars), SKILL_EXCERPT_CAPS.get(skill_name, 0))
    txt = p.read_text(encoding="utf-8", errors="ignore")
    fm = _parse_skill_frontmatter(txt)
    body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", txt, flags=re.S).strip()
    try:
        rel_p = str(p.relative_to(C.ROOT)).replace("\\", "/")
    except ValueError:
        rel_p = str(p).replace("\\", "/")
    digest_cap = SKILL_EXCERPT_CAPS.get(skill_name, 700)
    return {
        "name": fm.get("name") or skill_name,
        "exists": True,
        "path": rel_p,
        "description": fm.get("description", "")[:260],
        "excerpt": body[:eff_cap],
        "framework_digest": _extract_skill_framework_digest(body, max_chars=digest_cap, skill_name=skill_name),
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
    """생성/수정 프롬프트에 직접 주입할 클로드 코드 마케팅 스킬 지침 블록(실제 SKILL.md 핵심 전문 포함)을 생성한다.
    `claude -p --tools ""` 호출에서도 스킬이 누락 없이 100% 작동하도록 핵심 스킬(`ad-loss-aversion` 등)은 잘리지 않게 통째로 싣는다."""
    lines: list[str] = [
        "## [클로드 코드(Claude Code) 마케팅 스킬 필수 실행 지침 — 아래 심리 지렛대·프레임워크·말투 규칙을 결과물에 직접 구현하라]",
        "※ 우선순위 가드레일: 스킬 예시와 채널 규칙이 충돌할 때는 항상 **호칭 '대표님' 고정('사장님' 금지) · 자사명('한성쇼케이스') 및 홈페이지/전화번호 노출 금지 · 대본 본문에 검증된 사실/수치만 사용 · 명사형 끝맺음 금지**가 우선한다.",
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
            limit_cnt = max(1, int(max_skills_per_feature))
            for sname in cfg.get("skills", [])[:limit_cnt]:
                if sname in seen_skills:
                    continue
                seen_skills.add(sname)
                skill_cap = max(int(excerpt_chars), SKILL_EXCERPT_CAPS.get(sname, 0))
                doc = load_skill_doc(sname, max_chars=max(500, skill_cap + 250))
                digest = doc.get("framework_digest") or doc.get("excerpt") or ""
                if doc.get("exists") and digest:
                    lines.append(f"  * `<skill name=\"{sname}\">`\n{digest[:max(220, skill_cap)]}\n    `</skill>`")
    return "\n".join(lines)


def strip_title_clutter(raw_title: str) -> str:
    """채널명·회차 꼬리표(ㅣ쇼케이스 클래스, 쇼케이스 박사, EP.01, [손실회피] 등) 및 금지 문장부호(~, —, …)를 정제하고 순수 핵심 제목만 남긴다."""
    s = str(raw_title or "").replace("사장님", "대표님").replace("여러분", "대표님").strip()
    s = re.sub(r"^\[[^\]]{1,16}\]\s*", "", s)
    s = re.sub(r"^\d+[\.\)]\s*", "", s)
    s = re.sub(r"\s*[ㅣ|]\s*.*$", "", s)
    s = re.sub(r"\s*\((?:쇼케이스\s*박사|쇼케이스\s*클래스|한성쇼케이스[^)]*)\)\s*$", "", s)
    s = re.sub(r"\s*쇼케이스\s*(?:클래스|박사)\s*(?:EP\.?\s*\d+)?\s*$", "", s, flags=re.I)
    s = re.sub(r"\s*EP\.?\s*\d+\s*$", "", s, flags=re.I)
    s = re.sub(r"(\d+(?:만|천|백)?)\s*~\s*(\d+)", r"\1에서 \2", s)
    s = s.replace("—", ", ").replace("…", ".").replace("~", " ")
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'") or (s[0] == "“" and s[-1] == "”")):
        s = s[1:-1].strip()
    return re.sub(r"\s{2,}", " ", s).strip()


def is_noun_ending_title(text: str) -> bool:
    """`human-tone-writing` 명사형 끝맺음 금지 규칙을 코드로 판별한다.
    구어 서술어(`~ㅂ니다/습니다`, `~어요/아요/해요`, 서술형 의문문 `~까요?/나요?/할까?`)로 끝나면 False,
    `~순간`, `~일`, `~조건`, `~기능`, `~이유`, `~것`, `~함정`, `~기준` 같은 명사로 끊기면 True."""
    core = re.sub(r"[\"'”’)\]\s.]+$", "", str(text or "").strip())
    if not core:
        return True
    if core.endswith("?"):
        q_stem = core[:-1].strip()
        if re.search(r"(까요|나요|가요|지요|죠|래요|데요|어요|아요|해요|돼요|네요|[가-힣]까|보셨나요|사셨나요|아시나요)$", q_stem):
            return False
        return True
    if len(core) >= 3 and core.endswith("니다"):
        prev_ch = core[-3]
        if "가" <= prev_ch <= "힣" and ((ord(prev_ch) - 0xAC00) % 28) == 17:
            return False
    if re.search(r"(어요|아요|해요|돼요|네요|군요|거든요|잖아요|세요|시죠|이죠|하죠|되죠|나죠|보죠|쓰죠|랍니다|입니다만|다)$", core):
        return False
    return True


def detect_ai_title_smells(text: str, keyword: str = "", allow_hint: str = "") -> list[str]:
    """유튜브 제목에서 사람이 아닌 AI 카피라이터 냄새가 나는 요소들을 코드로 정밀 탐지한다."""
    t = str(text or "").strip()
    if not t:
        return ["빈 제목"]
    smells: list[str] = []
    # 1) 자문자답 2문장 ('~찍으려고요? ~냅니다', '~충분할까요? ~돌아섭니다')
    if re.search(r"\?\s*[가-힣A-Za-z0-9'\"“”]", t):
        smells.append("자문자답 2문장 구조")
    # 2) 가운뎃점(·) 또는 슬래시(/) 사양 나열 ('하차비·배관비')
    if "·" in t or "/" in t:
        smells.append("가운뎃점·슬래시 사양 나열")
    # 3) 가짜 대사 상황극 따옴표 (6자 이상 문장형 인용구: "'1년 보증 있죠?'", "'부가세는 별도입니다'")
    if re.search(r"['“”\"][^'“”\"]{6,}['“”\"]", t):
        smells.append("작위적 대사 따옴표")
    # 4) AI 번역투·문학소녀·홈쇼핑 어투
    if AI_TITLE_SMELL_RE.search(t):
        smells.append("AI 번역투·과장 문어체")
    # 5) 세부 부품·회계 정답 스포일러 (주제 키워드나 사용자 요청 힌트에 없는 세부 용어를 제목에 노출)
    ctx_allow = f"{keyword or ''} {allow_hint or ''}"
    for m in TITLE_TECH_SPOILER_RE.finditer(t):
        tok = m.group(0)
        if re.sub(r"\s+", "", tok) not in re.sub(r"\s+", "", ctx_allow):
            smells.append(f"본론 세부사양 스포일러({tok})")
            break
    # 6) 쉼표로 쪼갠 장황한 2절 설명문 (37자 초과 + 쉼표 포함, 또는 전체 40자 초과)
    if ("," in t and len(t) > 36) or len(t) > 40:
        smells.append("한 호흡 초과 설명충 장문")
    return smells


def evaluate_loss_aversion_and_hook(text: str, keyword: str = "") -> dict[str, Any]:
    """제목·썸네일 문구에 전망이론 손실회피(Loss Aversion)와 사람 구어체가 자연스럽게 살아있는지 판별한다."""
    t = str(text or "").strip()
    has_loss = bool(LOSS_AVERSION_RE.search(t))
    has_hook = bool(STRONG_HOOK_RE.search(t))
    is_dry = bool(DRY_TEXTBOOK_RE.search(t)) and not has_loss
    is_cliche = bool(CLICHE_TITLE_RE.search(t))
    is_noun_end = is_noun_ending_title(t)
    ai_smells = detect_ai_title_smells(t, keyword=keyword)
    passed = (has_loss or has_hook) and not is_dry
    if has_loss and has_hook and not is_noun_end and not is_cliche and not ai_smells:
        badge = "🔥 손실회피+사람구어"
    elif has_loss and not ai_smells:
        badge = "💸 손실회피 타격"
    elif has_loss:
        badge = "⚠ 손실회피(AI투 주의)"
    elif has_hook:
        badge = "⚡ 호기심·반전 후킹"
    else:
        badge = "⚠ 후킹 약함"
    return {
        "has_loss_aversion": has_loss,
        "has_hook": has_hook,
        "is_dry_textbook": is_dry,
        "is_cliche": is_cliche,
        "is_noun_ending": is_noun_end,
        "ai_smells": ai_smells,
        "passed": passed,
        "badge": badge,
    }


def classify_title_hook_mechanism(title: str, fallback_idx: int = 0) -> str:
    """제목 문구가 전망이론 5대 손실회피 지렛대 중 어디에 해당하는지 코드로 판별한다."""
    t = title or ""
    if re.search(r"부가세|별도|추가금|최저가|견적|본체값|기계만|운반|하차|총액|아끼려다|더\s*냅니다|더\s*나옵|더\s*비싸", t):
        return "견적착시·추가금역전"
    if re.search(r"버립|버리|폐기|갈변|변색|마릅|마를|멈추|고장|7월|8월|폭염|한여름|A/S|장사", t):
        return "폐기·한여름영업중단"
    if re.search(r"목공|문\s*폭|출입문|사다리차|안\s*들어|멈춘|못\s*바꿉|못\s*빼|철거|주문제작|백만\s*원|두\s*번|중복", t):
        return "철거불가·중복지출"
    if re.search(r"전기세|전기요금|샙니다|새어|찜통|더워|안\s*시원|열기|에어컨|내치형|열\s*평", t):
        return "전기세누수·찜통매장"
    if re.search(r"뿌예|뿌옇|하얘|결로|김\s*서림|물방울|열선|안\s*보여|안\s*보입|그냥\s*갑|그냥\s*나갑|놓칩|미닫이|조명", t):
        return "진열실패·손님이탈"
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
    angle_hint: str = "",
) -> list[dict[str, Any]]:
    """전망이론 손실회피 + `human-tone-writing`(한 호흡 구어·명사형 끝맺음 금지·AI 냄새 차단) 기준을
    Python 코드로 실행해 AI 설명충 문장·자문자답·사양 스포일러·상투구를 걸러내고 진짜 사람 말투 제목만 선별한다."""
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

        hk = evaluate_loss_aversion_and_hook(clean, keyword=keyword)
        ai_smells = detect_ai_title_smells(clean, keyword=keyword, allow_hint=angle_hint)
        has_ai_smell = bool(ai_smells)
        score = 60
        notes: list[str] = []
        if hk["has_loss_aversion"]:
            score += 22
            notes.append("손실회피 타격")
        else:
            score -= 22
            notes.append("손실회피 부재 감점")
        if hk["has_hook"]:
            score += 8
            notes.append("호기심 오픈루프")
        if hk["is_dry_textbook"] or not hk["passed"]:
            score -= 22
            notes.append("평이한 나열형 감점")

        is_cliche = bool(hk["is_cliche"])
        if is_cliche:
            score -= 26
            notes.append("상투적 양산형 감점")

        is_noun_end = bool(hk["is_noun_ending"])
        if is_noun_end:
            score -= 22
            notes.append("AI 명사형 끝맺음 감점")
        else:
            score += 8
            notes.append("구어 서술어 완결")

        if has_ai_smell:
            score -= 18 * len(ai_smells)
            notes.append("AI투 감점(" + ",".join(ai_smells[:2]) + ")")
        else:
            score += 10
            notes.append("자연스러운 한 호흡 구어")

        if re.search(r"(가|이)\s*아니라\s|이\s*아닌\s", clean) or any(p in clean for p in ("—", "…", "~")):
            score -= 20
            notes.append("AI 대조어·금지부호 감점")

        compact_all = clean.replace(" ", "")
        compact_front = clean[:28].replace(" ", "")
        has_kw = (primary_stem[:4] in compact_all) or ("쇼케이스" in compact_all)
        seo_front = (primary_stem[:4] in compact_front) or ("쇼케이스" in compact_front)
        starts_with_kw = compact_all.startswith(primary_stem)
        if has_kw:
            score += 10
            notes.append("핵심 검색어 포함")
        else:
            score -= 18
            notes.append("장비 검색어 누락 감점")
        if not starts_with_kw and has_kw:
            score += 4
            notes.append("자연스러운 어순")

        ln = len(clean)
        if 20 <= ln <= 36 and "," not in clean:
            score += 8
            notes.append("한 호흡 단문(20~36자)")
        elif 18 <= ln <= 39:
            score += 3
        elif ln > 40:
            score -= 14

        nov_tokens = _title_novelty_tokens(clean, keyword)
        max_prev_ov = max((_jaccard_overlap(nov_tokens, ps) for ps in prev_token_sets), default=0.0)
        if max_prev_ov >= 0.55:
            score -= 24
            notes.append("이전 후보 유사 감점")
        elif max_prev_ov >= 0.40:
            score -= 10

        mech = classify_title_hook_mechanism(clean, fallback_idx=idx)
        is_cond_comma = bool(re.search(r",\s*", clean))
        pool.append({
            "title": clean,
            "mechanism": mech,
            "copy_badge": hk["badge"],
            "has_loss_aversion": hk["has_loss_aversion"],
            "is_noun_ending": is_noun_end,
            "ai_smells": ai_smells,
            "hook_passed": hk["passed"],
            "seo_front": seo_front,
            "score": max(15, min(100, score)),
            "skill_notes": notes,
            "_nov_tokens": nov_tokens,
            "_starts_kw": starts_with_kw,
            "_has_kw": has_kw,
            "_cond_comma": is_cond_comma,
            "_has_ai_smell": has_ai_smell,
            "_arch": mech,
            "_is_cliche": is_cliche,
            "_is_noun_end": is_noun_end,
        })

    # 정렬: ① 상투구 아님 → ② AI 냄새 0건 → ③ 손실회피 탑재 → ④ 서술어 완결 → ⑤ 장비 키워드 포함 → ⑥ 총점 순
    pool.sort(
        key=lambda x: (
            0 if x.get("_is_cliche") else 1,
            0 if x.get("_has_ai_smell") else 1,
            1 if x.get("has_loss_aversion") else 0,
            0 if x.get("_is_noun_end") else 1,
            1 if x.get("_has_kw") else 0,
            x.get("score", 0),
        ),
        reverse=True,
    )
    selected: list[dict[str, Any]] = []
    used_archs: set[str] = set()
    kw_start_cnt = 0
    comma_cnt = 0

    # 1차(최우선): AI 냄새 0건 + 손실회피 + 서술어 완결 + 장비키워드 포함 + 비상투구 후보를 5대 손실 지렛대별로 선발
    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand["_is_cliche"] or cand["_has_ai_smell"] or cand["_is_noun_end"] or not cand["has_loss_aversion"] or not cand["_has_kw"]:
            continue
        if cand["_arch"] in used_archs:
            continue
        if cand["_starts_kw"] and kw_start_cnt >= 2 and len(pool) > target_count:
            continue
        if cand["_cond_comma"] and comma_cnt >= 1 and len(pool) > target_count:
            continue
        if any(_jaccard_overlap(cand["_nov_tokens"], s["_nov_tokens"]) >= 0.48 for s in selected):
            continue
        selected.append(cand)
        used_archs.add(cand["_arch"])
        if cand["_starts_kw"]:
            kw_start_cnt += 1
        if cand["_cond_comma"]:
            comma_cnt += 1

    # 2차: 아키타입 제한만 풀고 AI 냄새 0건 + 손실회피 + 서술어 완결 + 장비키워드 포함 후보 우선 선발
    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand in selected or cand["_is_cliche"] or cand["_has_ai_smell"] or cand["_is_noun_end"] or not cand["has_loss_aversion"] or not cand["_has_kw"]:
            continue
        if cand["_starts_kw"] and kw_start_cnt >= 3 and len(pool) > target_count:
            continue
        if cand["_cond_comma"] and comma_cnt >= 1 and len(pool) > target_count:
            continue
        if any(_jaccard_overlap(cand["_nov_tokens"], s["_nov_tokens"]) >= 0.48 for s in selected):
            continue
        selected.append(cand)
        if cand["_starts_kw"]:
            kw_start_cnt += 1
        if cand["_cond_comma"]:
            comma_cnt += 1

    # 2차-B: 어순 제한까지 풀고 AI 냄새 0건 + 손실회피 + 서술어 완결 후보를 AI투 후보보다 무조건 먼저 선발
    for cand in pool:
        if len(selected) >= target_count:
            break
        if cand in selected or cand["_is_cliche"] or cand["_has_ai_smell"] or cand["_is_noun_end"] or not cand["has_loss_aversion"]:
            continue
        if any(_jaccard_overlap(cand["_nov_tokens"], s["_nov_tokens"]) >= 0.55 for s in selected):
            continue
        selected.append(cand)

    # 3차(안전 폴백): 비상투구 후보 중 점수 순으로 채우기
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
        it.pop("_has_kw", None)
        it.pop("_cond_comma", None)
        it.pop("_has_ai_smell", None)
        it.pop("_arch", None)
        it.pop("_is_cliche", None)
        it.pop("_is_noun_end", None)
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
    default_labels = ("필독", "필독", "필독")
    fixed_list: list[dict[str, Any]] = []

    for i, raw_v in enumerate((variants or [])[:3]):
        vid = ("A", "B", "C")[i]
        v = dict(raw_v or {})
        v["id"] = vid
        lbl = "필독"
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


def _trim_chapter_label(txt: str, max_len: int = 46) -> str:
    """챕터 제목이 글자 중간에서 어색하게 잘리지 않도록 어절 경계에서 깔끔하게 정리한다."""
    s = re.sub(r"\s+", " ", str(txt or "")).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rstrip()
    sp = cut.rfind(" ")
    if sp >= 14:
        cut = cut[:sp].rstrip(" ,·/|-")
    return cut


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
            label = _trim_chapter_label(str(custom_labels[clean_idx]).strip(), 46)
        else:
            label = _trim_chapter_label(sec_title, 46)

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


def _yt_tag_cost(t: str) -> int:
    return len(t) + (2 if " " in t else 0)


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

    head = (kw.split() or [""])[0]
    if len(head) >= 2 and head not in _weak_single_tokens:  # 2자 업종어(꽃집 등)도 파생
        for suffix in ("가격", "견적", "추천", "사이즈", "설치", "제작"):
            _add(f"{head} {suffix}")

    for base in (
        "업소용 쇼케이스", "업소용 냉장고", "쇼케이스 구매 가이드", "자영업 창업",
        "업소용 쇼케이스 추천", "쇼케이스 가격", "쇼케이스 견적", "쇼케이스 제작", "쇼케이스 설치",
        "쇼케이스 사이즈", "냉장 쇼케이스", "쇼케이스 냉장고", "업소용 냉장고 추천", "쇼케이스 고르는 법",
        "쇼케이스 비교", "매장 창업 준비", "창업 장비", "가게 인테리어", "진열 냉장고", "매장 냉장고",
        "쇼케이스 주문제작", "쇼케이스 전기세", "쇼케이스 조명", "쇼케이스 관리", "소상공인 창업", "쇼케이스 종류",
    ):
        _add(base)

    # YouTube API snippet.tags 총합 500자 제한 안전 준수 (460자 이내)
    out: list[str] = []
    tot_len = 0
    for t in tags:
        add_len = _yt_tag_cost(t) + (1 if out else 0)
        if tot_len + add_len > 460 or len(out) >= 38:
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


# 유튜브 설명란 줄 폭(휴대폰 앱 기준, #6954) — 설명란 줄바꿈 수치의 단일 출처
KO_LINE_TARGET = 22   # 한 줄 목표 길이(18~24자 내외의 중심값)
KO_LINE_MAX = 26      # 줄바꿈 상한(이보다 길면 줄을 나눈다)
KO_LINE_HARD = 28     # 허용 한계(고아 줄 병합 허용치·보존 판정 상한)


def _wrap_ko_sentence(sent: str, target_len: int = KO_LINE_TARGET, max_len: int = KO_LINE_MAX) -> list[str]:
    """단일 한글 문장을 의미 단위(절·쉼표·어절) 기준으로 휴대폰 폭에 맞는 균형 잡힌 줄로 자연스럽게 줄바꿈한다."""
    sent = re.sub(r"\s+", " ", str(sent or "")).strip()
    if not sent:
        return []
    if len(sent) <= max_len:
        return [sent]

    # 숫자+단위('550만 원', '100만 원')가 줄 끝에서 쪼개지지 않도록 임시 결합 토큰 처리
    protected = re.sub(r"(\d+(?:만|천|백|십)?)\s+(원|자|평|년|개월|단계|가지)", "\\1\u00A0\\2", sent)
    # '고를 수 있게', '볼 수 있습니다' 같은 의존명사+보조용언이 줄 끝/줄 앞에서 쪼개지지 않게 결합
    protected = re.sub(r"(\S+)\s+(수|것|줄|때|뿐|듯)\s+(있|없|같)(\S*)", "\\1\u00A0\\2\u00A0\\3\\4", protected)
    protected = re.sub(r"(\S+)\s+(수|것|때|뿐)(?=[\s,.!?]|$)", "\\1\u00A0\\2", protected)
    raw_parts = [p.strip() for p in re.split(r"(?<=,)\s+|(?<=고)\s+|(?<=며)\s+|(?<=면)\s+|(?<=지만)\s+|(?<=는데)\s+", protected) if p.strip()]

    # 너무 짧은 앞 절('사진으로 보면' 등 10자 이하)은 다음 절과 먼저 합쳐 첫 줄 고아 현상 방지
    parts: list[str] = []
    for rp in raw_parts:
        if parts and len(parts[-1]) <= 10:
            parts[-1] = f"{parts[-1]} {rp}".strip()
        else:
            parts.append(rp)

    lines: list[str] = []
    buf = ""
    for p in parts:
        cand = (buf + " " + p).strip() if buf else p
        if len(cand) <= max_len:
            buf = cand
        else:
            if buf and len(buf) >= 10:
                lines.append(buf)
                remainder = p
            else:
                remainder = cand
            if len(remainder) <= max_len:
                buf = remainder
            else:
                words = remainder.split(" ")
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
    if len(lines) >= 2 and len(lines[-1]) <= 8 and len(lines[-2]) + 1 + len(lines[-1]) <= KO_LINE_HARD:
        lines[-2] = f"{lines[-2]} {lines[-1]}".strip()
        lines.pop()
    return [ln.replace("\u00A0", " ") for ln in lines if ln]


def _chunk_lines_into_stanzas(lines: list[str], max_lines: int = 3) -> list[str]:
    """줄 리스트를 최대 2~3줄짜리 읽기 편한 소단락들로 나눈다 (4줄이면 2줄+2줄로 균등 분할)."""
    clean = [ln.strip() for ln in lines if ln and ln.strip()]
    if not clean:
        return []
    out: list[str] = []
    idx = 0
    total = len(clean)
    while idx < total:
        rem = total - idx
        if rem <= max_lines:
            out.append("\n".join(clean[idx:]))
            break
        if rem == 4:
            out.append("\n".join(clean[idx:idx + 2]))
            out.append("\n".join(clean[idx + 2:idx + 4]))
            break
        out.append("\n".join(clean[idx:idx + max_lines]))
        idx += max_lines
    return out


def _is_mobile_ready_block(lines: list[str]) -> bool:
    """이미 휴대폰 기준(1~3줄·전 줄 KO_LINE_HARD 이하)을 만족하는 블록인지 판정한다."""
    return 1 <= len(lines) <= 3 and all(len(ln) <= KO_LINE_HARD for ln in lines)


def _title_body_stanzas(title: str, wrapped: list[str]) -> list[str]:
    """제목 1줄 + 설명 2줄 스탠자를 만들고, 넘치는 설명 줄은 2줄 스탠자로 잇는다."""
    return ["\n".join([title] + wrapped[:2])] + _chunk_lines_into_stanzas(wrapped[2:], max_lines=2)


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

        # 5) 체크 포인트(✔ / •) 블록: 각 항목을 2~3줄 소단락(제목 1줄 + 설명 1~2줄)으로 깔끔하게 끊어 배치
        if ln.startswith(("✔", "✓", "•")):
            short_group: list[str] = []
            while i < n and raw_lines[i].strip().startswith(("✔", "✓", "•")):
                bl = raw_lines[i].strip()
                i += 1
                cont_lines: list[str] = []
                while i < n:
                    nxt = raw_lines[i].strip()
                    if not nxt or nxt.startswith(("✔", "✓", "•", "#", "[")) or re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", nxt):
                        break
                    cont_lines.append(nxt)
                    i += 1
                if cont_lines:
                    if short_group:
                        out_blocks.extend(_chunk_lines_into_stanzas(short_group, max_lines=2))
                        short_group = []
                    if _is_mobile_ready_block([bl] + cont_lines):
                        out_blocks.append("\n".join([bl] + cont_lines))
                    else:
                        full_cont = " ".join(cont_lines).strip()
                        out_blocks.extend(_title_body_stanzas(bl, _wrap_ko_sentence(full_cont, target_len=KO_LINE_MAX, max_len=KO_LINE_HARD)))
                elif ":" in bl and len(bl) > KO_LINE_MAX:
                    head_p, body_p = bl.split(":", 1)
                    if short_group:
                        out_blocks.extend(_chunk_lines_into_stanzas(short_group, max_lines=2))
                        short_group = []
                    out_blocks.extend(_title_body_stanzas(head_p.strip(), _wrap_ko_sentence(body_p.strip(), target_len=KO_LINE_MAX, max_len=KO_LINE_HARD)))
                elif len(bl) > KO_LINE_MAX:
                    if short_group:
                        out_blocks.extend(_chunk_lines_into_stanzas(short_group, max_lines=2))
                        short_group = []
                    wrapped = _wrap_ko_sentence(bl)
                    out_blocks.extend(_chunk_lines_into_stanzas(wrapped, max_lines=3))
                else:
                    short_group.append(bl)
            if short_group:
                out_blocks.extend(_chunk_lines_into_stanzas(short_group, max_lines=2))
            continue

        # 6) 일반 설명 문단: 문장 중간이 끊기지 않게 문장 단위로 묶어 2~3줄씩 끊어 배치
        joined_para = []
        while i < n:
            cur = raw_lines[i].strip()
            if not cur or re.match(r"^\[[^\]]+\]$", cur) or cur.startswith(("✔", "✓", "•", "#")) or re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", cur):
                break
            joined_para.append(cur)
            i += 1
        if _is_mobile_ready_block(joined_para):
            out_blocks.append("\n".join(joined_para))
            continue
        para_start = len(out_blocks)
        full_para = " ".join(joined_para)
        sents = [s.strip() for s in re.split(r"(?<=[.?!])\s+", full_para) if s.strip()]
        stanza_acc: list[str] = []
        for s in sents:
            s_lines = _wrap_ko_sentence(s)
            if len(s_lines) > 3:
                if stanza_acc:
                    out_blocks.append("\n".join(stanza_acc))
                    stanza_acc = []
                out_blocks.extend(_chunk_lines_into_stanzas(s_lines, max_lines=3))
                continue
            if stanza_acc and len(stanza_acc) + len(s_lines) > 3:
                out_blocks.append("\n".join(stanza_acc))
                stanza_acc = list(s_lines)
            else:
                stanza_acc.extend(s_lines)
            if len(stanza_acc) >= 2:
                out_blocks.append("\n".join(stanza_acc))
                stanza_acc = []
        if stanza_acc:
            # 문단 끝 1줄 고아는 같은 문단의 직전 2줄 스탠자에 합친다
            if len(stanza_acc) == 1 and len(out_blocks) > para_start and len(out_blocks[-1].split("\n")) == 2:
                out_blocks[-1] = "\n".join([out_blocks[-1]] + stanza_acc)
            else:
                out_blocks.append("\n".join(stanza_acc))

    return "\n\n".join(b for b in out_blocks if b.strip()).strip()


_SPOKEN_INTRO_SENT_RE = re.compile(
    r"^(?:대표님,\s*)?(?:첫\s*번째는|두\s*번째는|세\s*번째는|네\s*번째는|다섯\s*번째는|첫째,|둘째,|셋째,|넷째,|먼저\s*보실\s*건|그다음\s*고민이)"
    r"|(?:자리를\s*잡는\s*법입니다|배수\s*방식입니다|고장\s*대비입니다|선택하는\s*법입니다|보는\s*부분이에요|신선도가\s*확\s*달라집니다)[.?!]?$"
)


def _pick_complete_sentence(cands: list[str], max_len: int = 50) -> str:
    """후보 문장(이미 완결) 중 모바일 2줄에 들어오는 첫 문장을 고른다. 절대 자르지 않는다."""
    cands = [c.strip() for c in cands if c and c.strip()]
    if not cands:
        return ""
    fits = [c for c in cands if 16 <= len(c) <= max_len]
    if fits:
        return fits[0]
    shorter = [c for c in cands if len(c) <= max_len]
    if shorter:
        return shorter[0]
    return min(cands, key=len)  # 전부 길면 가장 짧은 완결 문장을 통째로 쓴다(절단 금지)


_KO_TITLE_TAILWORDS = {"및", "vs", "또는", "그리고", "전", "후", "중", "때"}
# '이·가'는 '미닫이'처럼 명사 끝 글자와 겹쳐 떼지 않는다
_KO_TITLE_JOSA_RE = re.compile(r"(?<=[가-힣]{2})(과|와|의|로|은|는|을|를|에|까지|부터)$")


def _shorten_ko_title(title: str, max_len: int = KO_LINE_HARD - 2) -> str:
    """✔ 소제목(명사구)을 접속 경계·어절 단위로 덜어내 한 줄에 들어오게 줄인다."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if len(t) <= max_len:
        return t
    # 1순위: max_len 안의 마지막 접속 경계에서 끊고 끝 조사 제거
    best = ""
    for m in re.finditer(r"[가-힣]{2,}[과와](?=\s)|,|\s및\s|\s·\s", t):
        if m.end() <= max_len:
            best = t[:m.end()].rstrip(", ").strip()
    if best:
        words = best.split(" ")
    else:
        # 2순위: 어절 누적 후 꼬리 정리
        words = []
        for w in t.split(" "):
            if len(" ".join(words + [w])) > max_len:
                break
            words.append(w)
    while words and words[-1] in _KO_TITLE_TAILWORDS:
        words.pop()
    if words:
        words[-1] = _KO_TITLE_JOSA_RE.sub("", words[-1])
    short = " ".join(w for w in words if w).strip()
    if short.count("(") > short.count(")"):
        short = short[:short.rfind("(")].strip()  # 닫히지 않은 괄호는 통째로 덜어낸다
    return short or t[:max_len].strip()


def _extract_summary_section_items(sections: list[dict[str, Any]]) -> list[str]:
    """`## 내용 정리` 섹션의 첫째~넷째 문단에서 서두 항목명('셋째, ~입니다.')을 뺀 핵심 실천 문장을 추출한다."""
    for sec in sections or []:
        raw_t = str(sec.get("title") or sec.get("heading") or "").strip()
        if "내용 정리" not in raw_t and "요약" not in raw_t:
            continue
        dlg = str(sec.get("speech") or sec.get("dialogue") or "").strip()
        if not dlg:
            continue
        items: list[str] = []
        for para in [p.strip() for p in dlg.splitlines() if p.strip()]:
            sents = [s.strip() for s in re.split(r"(?<=[.?!])\s+", para) if s.strip()]
            if len(sents) >= 2 and re.match(r"^(?:첫째|둘째|셋째|넷째|다섯째)[,\s]", sents[0]) and len(sents[0]) <= 36:
                cands = sents[1:]
            else:
                cands = [re.sub(r"^(?:첫째|둘째|셋째|넷째|다섯째)[,·\s]*", "", sents[0]).strip()] + sents[1:]
            body_s = _pick_complete_sentence(cands)
            items.append(body_s)
        if items:
            return items
    return []


def _summarize_section_for_takeaway(dialogue: str) -> str:
    """본론 대사에서 구어 도입 멘트('세 번째는 ~입니다')를 건너뛰고 실제 핵심 기준 문장 1개를 추출한다."""
    clean = re.sub(r"\s+", " ", str(dialogue or "")).strip()
    if not clean:
        return ""
    sents = [s.strip() for s in re.split(r"(?<=[.?!])\s+", clean) if len(s.strip()) >= 16]
    actionable = [s for s in sents if not _SPOKEN_INTRO_SENT_RE.search(s)]
    ordered = actionable + [s for s in sents if s not in actionable]
    cands = [re.sub(r"^(?:대표님,\s*)?(?:첫\s*번째는|두\s*번째는|세\s*번째는|네\s*번째는|첫째로|둘째로|셋째로|첫째|둘째|셋째|넷째|먼저|다음으로|마지막으로)[,·\s]*", "", s).strip() for s in ordered]
    picked = _pick_complete_sentence(cands)
    return picked


def build_youtube_metadata_from_skills(
    ep: str,
    title: str,
    keyword: str,
    sections: list[dict[str, Any]],
    section_timings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """`youtube-publishing-and-metadata` (INDEX) + `social-seo` + `hashtag-strategy` 스킬을 적용해
    대본 내용을 분석한 유튜브 설명란(SEO 요약 + 핵심 정리 + 챕터 타임라인 + 해시태그), 검색 메타태그(최대 38개), 고정 첫 댓글을 생성한다."""
    kw = (keyword or "쇼케이스 선택 기준").strip()
    clean_t = strip_title_clutter(title) or kw
    lead_sent = clean_t if clean_t.endswith((".", "?", "!")) else f"{clean_t}."
    chapters, timing_source = build_chapter_timeline(sections, section_timings=section_timings)
    summary_items = _extract_summary_section_items(sections)

    body_bullets: list[str] = []
    full_dialogue_parts: list[str] = []
    body_idx = 0
    for sec in sections or []:
        raw_t = str(sec.get("title") or sec.get("heading") or "").strip()
        sec_title = re.sub(r"^#+\s*", "", raw_t)
        sec_title = re.sub(r"^\d+\.\s*", "", sec_title).strip()
        dlg = str(sec.get("speech") or sec.get("dialogue") or "").strip()
        if dlg:
            full_dialogue_parts.append(dlg)
        if sec_title and not any(x in sec_title for x in ("문제 공감", "얻는 것", "구독", "내용 정리", "마무리", "근거", "확인이 필요한 사실")):
            clean_b = _shorten_ko_title(re.sub(r"^[①-⑩]\s*", "", sec_title).strip())
            one_sum = summary_items[body_idx] if body_idx < len(summary_items) else _summarize_section_for_takeaway(dlg)
            body_idx += 1
            if one_sum:
                body_bullets.append(f"✔ {clean_b}\n{one_sum}")
            else:
                body_bullets.append(f"✔ {clean_b}")

    full_script_txt = "\n".join(full_dialogue_parts)
    tags = _extract_script_seo_tags(clean_t, kw, full_script_txt)

    above_fold = (
        f"{lead_sent}\n\n"
        f"{kw}를 알아보실 때 겉모습과 기계 값만 보고 계약하면 불필요한 손해를 보기 쉽습니다.\n\n"
        f"도장 찍기 전에 현장에서 꼭 확인해야 할 핵심 기준만 영상 하나로 깔끔하게 정리해 드립니다."
    )
    takeaway_block = "\n\n".join(body_bullets[:5]) if body_bullets else f"✔ {kw} 핵심 사양과 매장별 선택 기준 총정리"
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
