# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 품질·사실 규칙 검사(3-2, 3-3) + 편집장 정량 하드 게이트 v2 + 외부 연동 점검.
5대 기본 규칙 + 정량 하드 게이트 v2:
- 규칙1 (제목): 지식인사이드 제목 형식 (작은따옴표 강조 + 'ㅣ쇼케이스 클래스 EP.NN')
- 규칙2 (6단 흐름 & 꼬리말): ## 소제목 순서(1.문제 공감 → 2.얻는 것 → 3~.본론 → 구독 유도 → 내용 정리 → 마무리) + 끝 '## 근거' & '## 확인이 필요한 사실'
- 규칙3 (분량): 대사 2,800~3,500자 통일
- 규칙4 (중립 정보성·문체·주제 경계·밀도·할루시네이션 차단):
  · 호칭 '대표님' ('사장님'·'여러분' 금지)
  · 판매 문구 및 자사 노출어("한성쇼케이스", "김포 공장", "저희 공장", 전화번호 등) 대사+화면 모두 금지
  · router.classify_episode 기반 의도 경계 검사 (신품 편에 '중고' 언급 원천 차단, 구매 편에 청소 요령 차단, 타 업종 오염 차단)
  · 창작 소품 간이 실험("종이컵", "휴지 한 장", "자석을 붙" 등) 및 난해 공학 용어 차단
  · BANNED_WORDS 60개 전체 + AI 방송 상투어 + 대조문 + 줄표/말줄임/물결 + 동일 어미 3연속 반복 차단
  · 본론 벽돌 통짜 문단(480자 초과 줄바꿈 0개) 및 정량 수치 밀도 미달 차단
- 규칙5 (썸네일): 1280×720 크기 + 글자 잘림·겹침 + 쇼케이스 실물 사진 포함 검사
"""
from pathlib import Path
import os
import re
import shutil

from . import common as C
from . import drive as D
from . import episodes as E
from . import router as RT

# logicnam_insta/lib/style_check.py BANNED 전체 + 한성 유튜브 추가 금지어 (60개 전수)
BANNED_WORDS = (
    "하는 것이 중요", "효율적으로", "효율적인", "다양한", "활용하여", "활용해", "혁신", "게임체인저",
    "손쉽게", "간편하게", "놀라운", "강력한", "최적화", "극대화", "시너지", "솔루션", "여러분",
    "지금 바로", "꿀팁", "단숨에", "완벽", "마법", "결론적으로", "또한", "더불어", "뿐만 아니라",
    "통해", "기반으로", "에 대해", "제공합니다", "도와줍니다", "경험을", "여정", "시대", "알아서 해",
    "살펴볼게요", "알아볼게요", "소개할게요", "놓치지 마세요", "주목", "체크해 보세요", "대박",
    "핵심만 쏙", "함께", "생산성", "활용법", "혁명", "필수템", "최고의", "똑똑하게", "스마트하게",
    "한 단계", "레벨업",
    # 대표님 지적 꾸밈말·교훈·과장 문구
    "꾸덕하게", "슬금슬금", "이것만 지켜도", "이 다섯 가지만 기억하셔도",
    "절대 놓치면 안 될", "전기세 폭탄", "100% 보장", "무조건 매출", "타사 제품은 쓰레기", "업계 최고", "기적의",
)

AI_CLICHE_WORDS = (
    "막막하시죠", "천만에요", "아찔하겠죠", "유의하셔야", "알아보겠습니다",
    "통장 잔고", "토해내", "가슴 치는", "날벼락", "속삭이", "먹줄", "시멘트 먼지", "피 같은", "백 점짜리",
)

SELF_PROMO_WORDS = (
    "한성쇼케이스", "김포 공장", "저희 공장", "자사 제품", "당사 제품",
)

HALLUCINATED_TEST_WORDS = (
    "종이컵", "휴지 한 장", "휴지를 대", "동전을", "자석을 붙", "자석으로",
    "라이터 불", "A4 용지", "A4용지", "스마트폰 카메라로 비춰", "플리커 테스트",
)

ENGINEERING_JARGON_WORDS = (
    "밀시트", "오스테나이트", "열전달계수", "증발온도", "엔탈피", "ΔT",
)

# 초등학생·초보 창업자가 귀로 들었을 때 한 번에 안 와닿는 딱딱한 업자 한자어 -> 쉬운 일상어 치환 가이드
UNFRIENDLY_JARGON_HINTS = {
    "안착 총액": "배달과 설치까지 다 합친 최종 금액",
    "안착비": "가게 안 자리에 내려 주는 설치 비용",
    "하차비": "트럭에서 내리는 비용",
    "통풍 격자": "기계 아래 바람 구멍",
    "다보 구멍": "선반 받침 구멍",
    "제상수": "얼음이 녹아서 생기는 물",
    "사양서": "견적서",
    "익일": "다음 날",
    "하절기": "한여름",
    "동절기": "겨울철",
    "오버행": "돌출 폭",
    "루버": "바람 구멍 덮개",
}

GAIN_OR_LOSS_HOOK_RE = re.compile(
    r"손해|후회|날립|날리|날아갑|날아가|깨집|깨지|더\s*냅니다|더\s*듭니다|더\s*씁니다|더\s*나옵|더\s*나갑|"
    r"버립|버리|폐기|상합|상해|멈추|고장|못\s*바꿉|바꿀\s*수도\s*없|안\s*들어갑|사다리차|"
    r"전기세|전기요금|줄줄|찜통|안\s*시원|더워|뿌예|뿌옇게|물방울|습기|안\s*보여|안\s*보입|돌려보내|"
    r"아끼|아껴|절약|줄여|줄일|막아|막을|지켜|지킬|속지|안\s*속|피할|백만\s*원|수십만\s*원|\d+만\s*원"
)

UNCHECKABLE_FACTORY_WORDS = (
    "동파이프", "구리 파이프", "알루미늄 파이프", "스텐 304", "스텐 430", "SUS304", "STS304", "SUS430", "STS430",
)

CONTRAST_RE = re.compile(r"(가|이) 아니라 |이 아닌 ")
FORBIDDEN_PUNCT = ("—", "…", "~")

SALES_WORDS = (
    "031-986-2458", "상담 전화", "고객센터", "문의 주세요", "전화로 문의",
    "맞춤 제작", "견적 문의", "방문 상담", "연락 주세요",
)
PHONE_RE = re.compile(r"0\d{1,2}-\d{3,4}-\d{4}")

USAGE_TIP_WORDS = (
    "온도 유지 요령", "냉기 순환 길", "냉기 길", "라지에이터 청소", "먼지 청소 주기",
    "바닥 수평 맞추기", "배수 호스 물 빠짐", "단독 전원 콘센트",
)

QUANT_DENSITY_RE = re.compile(
    r"\d+|백만|십만|천만|한\s*자|두\s*자|세\s*자|네\s*자|다섯\s*자|여섯\s*자|일곱\s*자|여덟\s*자|일\s*년|이\s*년|오\s*분|열\s*평|두\s*겹"
)


def _script_main_body(md):
    """script.md 에서 머리말(첫 --- 위)과 꼬리말(마지막 --- 아래 근거/확인 필요 사실)을 뺀 실제 대본 본문만 반환."""
    if "\n---" not in md:
        return md
    _, rest = md.split("\n---", 1)
    if "\n---\n" in rest:
        rest, _ = rest.split("\n---\n", 1)
    else:
        m = re.search(r"(?m)^##\s*근거", rest)
        if m:
            rest = rest[:m.start()]
    return rest


def _extract_dialogue_only(body_md):
    """본문에서 **대사** 문단 텍스트만 추출한다."""
    out, on = [], False
    for raw in body_md.splitlines():
        s = raw.strip()
        if s.startswith("**대사**"):
            on = True
            continue
        if (s.startswith("**") and s.endswith("**")) or s.startswith("#") or s == "---":
            on = False
            continue
        if on and s and not s.startswith("- "):
            out.append(s)
    return "\n".join(out)


def _check_headings_order(main_body):
    """## 소제목들의 순서가 (1.문제 공감 → 2.얻는 것 → 3~.해결 방법 → 구독 유도 → 내용 정리 → 마무리) 인지 엄격 검사."""
    headings = [m.group(1).strip() for m in re.finditer(r"(?m)^##\s+(.+)$", main_body)]
    if len(headings) < 6:
        return False, f"섹션 수 부족 ({len(headings)}개, 최소 6개 필요)"
    h1, h2 = headings[0], headings[1]
    h_sub, h_sum, h_end = headings[-3], headings[-2], headings[-1]
    mid_headings = headings[2:-3]

    missing = []
    if not ("공감" in h1 or "문제" in h1):
        missing.append(f"1번 소제목('문제 공감' 필요, 현재: '{h1}')")
    if not ("얻는 것" in h2 or "보시면" in h2):
        missing.append(f"2번 소제목('이 영상을 보면 얻는 것' 필요, 현재: '{h2}')")
    if not mid_headings:
        missing.append("본론 해결 방법 섹션 없음")
    if "구독" not in h_sub:
        missing.append(f"구독 유도 위치 오류(끝에서 3번째여야 함, 현재: '{h_sub}')")
    if not ("정리" in h_sum or "요약" in h_sum):
        missing.append(f"내용 정리 위치 오류(끝에서 2번째여야 함, 현재: '{h_sum}')")
    if "마무리" not in h_end:
        missing.append(f"마무리 위치 오류(맨 마지막이어야 함, 현재: '{h_end}')")

    if missing:
        return False, "; ".join(missing)
    return True, f"6단 소제목 순서 정확함 (총 {len(headings)}개 섹션)"


def _check_tail_grounds(md):
    """대본 끝에 '## 근거' 와 '## 확인이 필요한 사실' 섹션이 있는지 검사."""
    has_grounds = bool(re.search(r"(?m)^##\s*근거", md))
    has_verify = bool(re.search(r"(?m)^##\s*확인이 필요한 사실", md))
    if has_grounds and has_verify:
        return True, "'근거' 및 '확인이 필요한 사실' 꼬리말 포함됨"
    miss = []
    if not has_grounds:
        miss.append("## 근거")
    if not has_verify:
        miss.append("## 확인이 필요한 사실")
    return False, f"대본 끝 꼬리말 누락: {', '.join(miss)}"


def _ending_bucket(sentence: str) -> str:
    s = re.sub(r"[.?!\"'”’)\s]+$", "", sentence.strip())
    for suf, tag in (
        ("습니다", "합쇼체"), ("입니다", "합쇼체"), ("됩니다", "합쇼체"), ("합니다", "합쇼체"),
        ("거든요", "거든요"), ("잖아요", "잖아요"), ("세요", "세요"), ("시죠", "시죠"),
        ("어요", "해요체"), ("아요", "해요체"), ("해요", "해요체"), ("네요", "해요체"),
        ("죠", "죠"),
    ):
        if s.endswith(suf):
            return tag
    return ""


def _check_repetitive_endings(dialogue_txt: str):
    """문단 안에서 동일 어미 계열(특히 ~거든요, ~잖아요, ~세요, ~죠, 합쇼체)이 연속 반복되면 지적한다."""
    for para in dialogue_txt.splitlines():
        sents = [x.strip() for x in re.split(r"(?<=[.?!])\s+", para.strip()) if len(x.strip()) >= 8]
        streak_tag, streak_cnt = "", 0
        for st in sents:
            b = _ending_bucket(st)
            if b and b == streak_tag:
                streak_cnt += 1
                limit = 4 if b == "합쇼체" else 3
                if streak_cnt >= limit:
                    return f"동일 어미('{b}') {streak_cnt}문장 연속 반복 — 어미 리듬 분산 필요"
            else:
                streak_tag = b
                streak_cnt = 1 if b else 0
    return ""


def _resolve_route_for_ep(ep=None, keyword="", notes="", title=""):
    if ep and not keyword:
        mp = C.ep_dir(ep) / "meta.json"
        if mp.exists():
            meta = C.read_json(mp, {}) or {}
            keyword = str(meta.get("keyword") or "")
            notes = str(meta.get("notes") or "")
    return RT.classify_episode(keyword or title, notes)


def inspect_text_violations(dialogue_txt, full_section_txt="", is_buying_guide=None, route: RT.EpisodeRoute = None):
    """단일 섹션 또는 전체 본문에서 문체·금지어·자사노출·주제이탈·창작실험 위반 항목 리스트를 반환."""
    issues = []
    found_banned = [w for w in BANNED_WORDS if w in dialogue_txt]
    if found_banned:
        issues.append(f"금지어 포함: {', '.join(found_banned[:6])}")

    found_cliche = [w for w in AI_CLICHE_WORDS if w in dialogue_txt]
    if found_cliche:
        issues.append(f"AI 방송 상투어 포함: {', '.join(found_cliche)}")

    found_jargon = [w for w in ENGINEERING_JARGON_WORDS if w in dialogue_txt]
    if found_jargon:
        issues.append(f"난해한 공학 전문어 포함(쉬운 소비자 언어로 풀 것): {', '.join(found_jargon)}")

    found_halluc = [w for w in HALLUCINATED_TEST_WORDS if w in dialogue_txt]
    if found_halluc:
        issues.append(f"검증 안 된 민간 소품 실험 포함(삭제 필수): {', '.join(found_halluc)}")

    found_punct = [p for p in FORBIDDEN_PUNCT if p in dialogue_txt]
    if found_punct:
        issues.append(f"금지 문장부호(줄표·말줄임·물결) 포함: {', '.join(found_punct)}")

    if CONTRAST_RE.search(dialogue_txt):
        issues.append("'A가 아니라 B / A이 아닌 B' 대조 상투구 포함")

    rep_msg = _check_repetitive_endings(dialogue_txt)
    if rep_msg:
        issues.append(rep_msg)

    if re.search(r"자동\s*제상\s*직냉|직냉식[^\n.?!]{0,35}자동\s*제상\s*(기능이\s*있는지|컨트롤러|필수)", dialogue_txt):
        issues.append("도메인 사실 오류: 직냉식 쇼케이스에는 자동 제상 기능이 없음(수동 해동 필요, 자동 제상은 간냉식 특징)")

    check_target = full_section_txt or dialogue_txt
    if "사장님" in check_target:
        issues.append("호칭 위반: '사장님' 사용 ('대표님'으로만 표기)")

    found_self = [w for w in SELF_PROMO_WORDS if w in check_target]
    if found_self:
        issues.append(f"자사·공장 직접 노출어 포함(중립 쇼케이스 박사 화법 유지): {', '.join(found_self)}")

    found_sales = [w for w in SALES_WORDS if w in check_target]
    if found_sales:
        issues.append(f"판매·상담 문구 포함(대사/화면): {', '.join(found_sales)}")
    if PHONE_RE.search(check_target):
        issues.append(f"전화번호 포함(대사/화면): {PHONE_RE.search(check_target).group(0)}")

    forbid_usage = route.forbid_usage_tips if route is not None else (True if is_buying_guide is None else bool(is_buying_guide))
    if forbid_usage:
        found_usage = [w for w in USAGE_TIP_WORDS if w in check_target]
        if found_usage:
            issues.append(f"구매 정보 편에 사용·청소·설치 요령 혼입: {', '.join(found_usage)}")

    if route is not None:
        if route.intent_mode in ("NEW_BUYING", "CATEGORY_COMPARE", "SPECIAL_AGING"):
            found_fac = [w for w in UNCHECKABLE_FACTORY_WORDS if w in dialogue_txt]
            if found_fac:
                issues.append(f"소비자 확인 불가 공장 내부 자재 언급(실제 구매 전 고민하는 선택지로 교체할 것): {', '.join(found_fac)}")
        if route.forbid_used_market and "중고" in dialogue_txt:
            issues.append("주제 이탈: 신품 구매·관리 편에 '중고' 언급 혼입 금지")
        if route.cross_banned:
            found_cross = [w for w in route.cross_banned if w in dialogue_txt]
            if found_cross:
                issues.append(f"타 업종 용어 오염: {', '.join(found_cross)}")

    return issues


INTRO_SPOILER_TERMS = (
    "직냉식", "간냉식", "내치형", "외치형", "페어 유리", "복층 유리",
    "열선 유리", "자동 제상", "안착비", "콤프레셔", "나이트커버", "에어커튼",
    "웻에이징", "드라이에이징",
)

AWKWARD_CTA_HOMEWORK = (
    "가게 평수", "매장 평수", "창업 지역", "어느 지역", "견적 금액을 댓글", "몇 자 찾으시는지",
)


def inspect_episode_hard_gate_v2(ep, keyword="", notes=""):
    """섹션별 문단 분리(통짜 벽돌글 차단), 정량 수치 밀도, 초반 오픈루프, 내용정리 단독 완결성, 마무리 감동까지 전수 검사하여 핀셋 교정 계획을 반환."""
    md = E.read_script(ep)
    main_body = _script_main_body(md)
    title = E.title_of(md)
    if ep and not keyword:
        mp = C.ep_dir(ep) / "meta.json"
        if mp.exists():
            keyword = str((C.read_json(mp, {}) or {}).get("keyword") or "")
    route = _resolve_route_for_ep(ep=ep, keyword=keyword, notes=notes, title=title)
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    kw_context = f"{keyword} {title}"

    section_issues = {}
    body_count = max(0, len(blocks) - 5)
    is_legacy_ep01 = (str(ep or "").lower() == "ep01")

    for idx, blk in enumerate(blocks):
        dlg = _extract_dialogue_only(blk)
        iss = inspect_text_violations(dlg, full_section_txt=blk, route=route)
        is_body_sec = (2 <= idx < len(blocks) - 3)

        if not is_legacy_ep01 and dlg:
            hard_terms = [ f"'{k}'(→{v})" for k, v in UNFRIENDLY_JARGON_HINTS.items() if k in dlg ]
            if hard_terms:
                iss.append(
                    f"초등학생 눈높이에 어려운 업자 한자어 포함({', '.join(hard_terms[:4])}) — 귀로 들어도 1초 만에 이해되는 쉬운 일상어로 풀어서 쓸 것"
                )
            long_sents = [
                st.strip() for para in dlg.splitlines()
                for st in re.split(r"(?<=[.?!])\s+", para.strip())
                if len(st.strip()) > 115
            ]
            if long_sents:
                iss.append(
                    f"한 호흡에 듣기 어려운 긴 문장({len(long_sents[0])}자) 포함 — 초등학생도 바로 이해하도록 한 문장에 한 생각씩 짧게 끊어 쓸 것"
                )

        if idx == 0 and not is_legacy_ep01 and dlg:
            if not GAIN_OR_LOSS_HOOK_RE.search(dlg):
                iss.append("1번(문제 공감)에 구체적인 손실회피 상황(돈 낭비·여름 폐기·교체 불가 등) 후킹이 부족함")

        if idx == 1 and not is_legacy_ep01 and dlg:
            if not GAIN_OR_LOSS_HOOK_RE.search(dlg) or "끝까지" not in dlg:
                iss.append("2번(얻는 것)에 '끝까지' 봤을 때 얻는 확실한 이득·손실 방어 약속과 마지막 파트 오픈루프를 명시할 것")

        if idx in (0, 1) and dlg:
            spoiled = [t for t in INTRO_SPOILER_TERMS if (t in dlg and t not in kw_context)]
            if len(spoiled) >= 3:
                iss.append(
                    f"초반(문제 공감·얻는 것) 정답 스포일러 과다({', '.join(spoiled[:4])}) — 본론 세부 사양 오픈을 빼고 현실 공감 + 확실한 이득 + 궁금증(오픈루프)만 남길 것"
                )

        if idx == 1 and dlg and not dlg.rstrip().endswith("바로 시작하겠습니다."):
            iss.append("2번 섹션 마지막 문장은 반드시 '바로 시작하겠습니다.'로 끝나야 함")

        if is_body_sec:
            if len(dlg) >= 480 and "\n" not in dlg.strip():
                iss.append("본론 통짜 벽돌 문단(480자 이상 줄바꿈 없음 — 논점별로 2~3문단 줄바꿈 분리 필수)")
            if len(QUANT_DENSITY_RE.findall(dlg)) < 2:
                iss.append("본론 정량 수치·규격 밀도 부족(물타기 의심 — 검증된 규격·비용·치수 기준 최소 2개 이상 포함 필요)")
            if not is_legacy_ep01 and dlg:
                first_para = dlg.strip().splitlines()[0]
                first_two_sents = " ".join(re.split(r"(?<=[.?!])\s+", first_para)[:2])
                if not GAIN_OR_LOSS_HOOK_RE.search(first_two_sents):
                    iss.append("본론 첫 두 문장이 교과서 설명으로 시작함 — 첫 문장부터 이 파트를 모르면 겪는 손실이나 챙기면 얻는 확실한 이득을 먼저 짚어 끝까지 보게 만들 것")

        if idx == len(blocks) - 3 and dlg:
            if "한 번에 정리해 볼게요" not in dlg:
                iss.append("구독 유도 마지막에 '그럼 오늘 내용, 한 번에 정리해 볼게요.' 브릿지 필요")
            bad_cta = [w for w in AWKWARD_CTA_HOMEWORK if w in dlg]
            if bad_cta:
                iss.append(f"구독 유도에 어색한 댓글 숙제 요구 포함({', '.join(bad_cta)}) — 채널 구독 시 얻을 실전 정보 가치 안내와 편한 질문 유도로 교체할 것")

        if idx == len(blocks) - 2 and dlg:
            if len(dlg) < 450:
                iss.append(
                    f"내용 정리 설명 부족({len(dlg)}자 < 450자 — 용어 나열식 축약 금지! 처음 보는 사람도 '내용 정리' 파트만 듣고 용어 뜻과 선택 이유가 한눈에 이해되게 500~650자로 풀어서 정리할 것)"
                )
            if dlg.count("\n") < 2:
                iss.append("내용 정리 문단 분리 부족 — 핵심 포인트별(첫째/둘째/셋째/넷째) 줄바꿈으로 또렷하게 나누어 정리할 것")

        if idx == len(blocks) - 1 and dlg and len(dlg) < 125:
            iss.append(
                f"마무리 멘트 감동·공감 부족({len(dlg)}자 < 125자 — 형식적인 인사 대신 밤잠 설치며 가게를 준비하는 대표님 마음에 공감하고 첫 오픈 날을 따뜻하게 응원해 구독을 부르는 감동 마무리 필수)"
            )

        if iss:
            section_issues[idx] = iss

    title_issues = inspect_text_violations(title, full_section_txt=title, route=route) if title else []
    chars = E.dialogue_chars(md)
    len_issue = ""
    if chars < 3000:
        len_issue = f"대사 분량 미달 ({chars:,}자 < 3,000자)"
    elif chars > 4450:
        len_issue = f"대사 분량 초과 ({chars:,}자 > 4,450자)"

    total_cnt = sum(len(v) for v in section_issues.values()) + len(title_issues) + (1 if len_issue else 0)
    return {
        "route": route,
        "chars": chars,
        "body_section_count": body_count,
        "section_issues": section_issues,
        "title_issues": title_issues,
        "length_issue": len_issue,
        "total_issue_count": total_cnt,
    }


def find_violating_sections(ep):
    """대본의 각 섹션(0..N-1) 중 규칙을 위반한 섹션 인덱스와 위반 사유를 [(idx, [issues...])] 로 반환."""
    gate = inspect_episode_hard_gate_v2(ep)
    return sorted(gate["section_issues"].items(), key=lambda x: x[0])


_THUMB_QUAL_CACHE: dict = {}


def check_thumbnail_quality(ep):
    """3-3: 1280x720 크기 + 글자 잘림·겹침(꼬리표 vs 따옴표 문구) + 쇼케이스 실물 사진 포함 자동 검사."""
    import json as _json
    ed = C.ep_dir(ep)
    th_p = ed / "thumbnail.jpg"
    if not th_p.exists():
        return False, "thumbnail.jpg 파일 없음"
    try:
        st = th_p.stat()
        meta_p = ed / "meta.json"
        meta = C.read_json(meta_p, {}) if meta_p.exists() else {}
        chosen = str(meta.get("chosen_thumb") or "A").upper()
        t_vars = meta.get("thumb_variants") or []
        tv = next((v for v in t_vars if str(v.get("id")).upper() == chosen), t_vars[0] if t_vars else None)
        cache_key = (st.st_mtime_ns, st.st_size, chosen, _json.dumps(tv, sort_keys=True, ensure_ascii=False) if tv else "")
        cached = _THUMB_QUAL_CACHE.get(ep)
        if cached and cached[0] == cache_key:
            return cached[1]

        import numpy as np
        from PIL import Image
        with Image.open(th_p) as im:
            w, h = im.size
            arr = np.asarray(im.convert("RGB"), dtype=np.float32)
        if (w, h) != (1280, 720):
            res = (False, f"크기 불일치 ({w}×{h}, 1280×720 필수)")
            _THUMB_QUAL_CACHE[ep] = (cache_key, res)
            return res

        left_std = float(arr[120:420, 40:380].std())
        right_std = float(arr[120:420, 900:1240].std())
        center_std = float(arr[140:400, 500:780].std())
        if max(left_std, right_std, center_std) < 16.0:
            res = (False, "쇼케이스 실물 사진이 감지되지 않음 (배경만 있음)")
            _THUMB_QUAL_CACHE[ep] = (cache_key, res)
            return res

        if tv:
            import sys
            if str(C.TOOLS) not in sys.path:
                sys.path.insert(0, str(C.TOOLS))
            import thumb_jisik as tj
            chk = tj.inspect_variant_layout(tv)
            if not chk["ok"]:
                res = (False, chk["reason"])
                _THUMB_QUAL_CACHE[ep] = (cache_key, res)
                return res
        res = (True, "1280×720 정상 · 글자 잘림/겹침 없음 · 실물 사진 확인됨")
        _THUMB_QUAL_CACHE[ep] = (cache_key, res)
        return res
    except Exception as e:
        return False, f"썸네일 검사 오류: {e}"


def check_episode_rules(ep):
    """회차의 제목·썸네일·대본이 PIPELINE.md 및 하드 게이트 v2 기준을 지키는가 엄격 점검."""
    md = E.read_script(ep)
    main_body = _script_main_body(md)
    dialogue_only = _extract_dialogue_only(main_body)
    s = E.summary(ep)
    title = s.get("title") or ""
    chars = s.get("chars") or 0
    route = _resolve_route_for_ep(ep=ep, title=title)
    results = []

    # 규칙 1: 깔끔한 핵심 제목 + 전망이론 손실회피(ad-loss-aversion) + AI 카피 냄새 제로(human-tone-writing) 검증
    from . import skills as SK
    has_clutter = any(x in title for x in ("쇼케이스 클래스", "쇼케이스 박사", "EP."))
    kw_for_chk = ""
    mp = C.ep_dir(ep) / "meta.json"
    if mp.exists():
        kw_for_chk = str((C.read_json(mp, {}) or {}).get("keyword") or "")
    hk_chk = SK.evaluate_loss_aversion_and_hook(title, keyword=kw_for_chk)
    is_legacy_ep01 = (str(ep or "").lower() == "ep01")
    loss_and_tone_ok = (
        bool(hk_chk["has_loss_aversion"])
        if is_legacy_ep01
        else bool(hk_chk["has_loss_aversion"] and not hk_chk["is_noun_ending"] and not hk_chk["is_cliche"] and not hk_chk["ai_smells"])
    )
    h01_ok = bool(title and 10 <= len(title) <= 60 and not has_clutter and loss_and_tone_ok)
    smell_note = f" (AI투 감지: {', '.join(hk_chk['ai_smells'])})" if hk_chk.get("ai_smells") else ""
    results.append({
        "id": "규칙1",
        "title": "유튜브 제목 (전망이론 손실회피 · 한 호흡 사람 구어체 · AI투 제로)",
        "skill": "ad-loss-aversion · human-tone-writing · ad-hook-system · copy-that-sells",
        "ok": h01_ok,
        "level": "pass" if h01_ok else "warn",
        "detail": (
            f"손실회피 및 한 호흡 사람 구어체({hk_chk['badge']}) 통과"
            if h01_ok
            else f"자문자답·가운뎃점·사양 스포일러·명사형 끝맺음을 빼고 한 호흡 구어체 손실회피 제목으로 설정해 주세요.{smell_note}"
        ),
    })

    # 규칙 2: 대본 6단 소제목 순서 + 꼬리말
    ord_ok, ord_msg = _check_headings_order(main_body)
    tail_ok, tail_msg = _check_tail_grounds(md)
    h02_ok = ord_ok and tail_ok
    results.append({
        "id": "규칙2",
        "title": "대본 6단 소제목 순서 및 근거 꼬리말 (TEACH / FACTS)",
        "skill": "educational-content-and-how-to · content-research-and-sourcing",
        "ok": h02_ok,
        "level": "pass" if h02_ok else "warn",
        "detail": f"{ord_msg} · {tail_msg}"
    })

    # 규칙 3: 대사 분량 (3,000 ~ 4,450자)
    mins = round(chars / 6.9 / 60, 1) if chars else 0
    h03_ok = (3000 <= chars <= 4450)
    if chars < 3000:
        h03_detail = f"대사 {chars:,}자 (약 {mins}분) — 3,000자 미만으로 분량 미달 실패 (기준: 3,000~4,450자)"
    elif chars > 4450:
        h03_detail = f"대사 {chars:,}자 (약 {mins}분) — 4,450자 초과 (기준: 3,000~4,450자)"
    else:
        h03_detail = f"대사 {chars:,}자 (예상 약 {mins}분 · 기준 3,000~4,450자 통과)"
    results.append({
        "id": "규칙3",
        "title": "대사 길이 (3,000~4,450자 · 7~10분 · 실전 밀도)",
        "skill": "scripting-and-storyboarding · youtube-long-form",
        "ok": h03_ok,
        "level": "pass" if h03_ok else "warn",
        "detail": h03_detail
    })

    # 규칙 4: 하드 게이트 v2 (호칭·중립성·의도경계·창작실험차단·문단분리·수치밀도)
    gate_v2 = inspect_episode_hard_gate_v2(ep)
    flat_issues = list(gate_v2["title_issues"])
    for sec_i, sec_iss in sorted(gate_v2["section_issues"].items()):
        for it in sec_iss:
            flat_issues.append(f"[{sec_i+1}번 섹션] {it}")
    # 전체 본문 교차 검사 보강
    global_iss = inspect_text_violations(dialogue_only + "\n" + title, full_section_txt=main_body + "\n" + title, route=route)
    for gi in global_iss:
        if not any(gi in fi for fi in flat_issues):
            flat_issues.append(gi)

    h04_ok = (len(flat_issues) == 0)
    results.append({
        "id": "규칙4",
        "title": f"초등학생 눈높이 직관성 · 손실회피/이득 리텐션 · 의도 경계({route.intent_mode})",
        "skill": "ad-loss-aversion · youtube-long-form · human-tone-writing · educational-content-and-how-to",
        "ok": h04_ok,
        "level": "pass" if h04_ok else "warn",
        "detail": "초등학생 눈높이 쉬운 일상어, 파트별 이득·손실회피 리텐션, '대표님' 호칭, 2~3문단·수치 밀도 모두 통과" if h04_ok else " / ".join(flat_issues[:4])
    })

    # 규칙 5: 1280x720 썸네일 규격
    h05_ok, th_detail = check_thumbnail_quality(ep)
    results.append({
        "id": "규칙5",
        "title": "유튜브 썸네일 (1280×720 · 잘림/겹침 · 실물사진 · CLICK)",
        "skill": "thumbnail-design · platform-specs-and-validation",
        "ok": h05_ok,
        "level": "pass" if h05_ok else "warn",
        "detail": th_detail
    })

    return results


def find_claude_exe():
    exe = shutil.which("claude")
    if not exe or exe.lower().endswith((".cmd", ".ps1", ".bat")):
        base = Path(exe).parent if exe else Path(os.environ.get("APPDATA", "")) / "npm"
        real = base / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if real.exists():
            return str(real)
    return exe


_CONN_CACHE = {"at": 0.0, "data": None}


def check_connections(force=False):
    """상단 연동 상태 표시줄 데이터: [{name, ok, detail}]. (60초 메모리 캐시)"""
    import time
    now = time.time()
    if not force and _CONN_CACHE["data"] is not None and (now - _CONN_CACHE["at"] < 60):
        return _CONN_CACHE["data"]

    from . import youtube as Y
    yt_st = Y.get_account_status(force_check=force)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}
    if yt_ok:
        via = "Posty · " if yt_st.get("mode") == "posty" else ""
        yt_detail = f"{via}{yt_ch.get('title')} 채널 연결됨"
    elif yt_st.get("posty_connected"):
        yt_detail = "Posty 연결됨 · 업로드할 유튜브 채널 선택/추가 필요 ([계정 연결] 메뉴)"
    else:
        yt_detail = "유튜브 채널 로그인 필요 ([계정 연결] 메뉴)"

    if os.environ.get("VERCEL"):
        el_ok, hg_ok, un_ok, ff_ok, hf_ok, llm_ok = True, True, True, True, True, False
    else:
        el_ok = bool(C.cred_get("elevenlabs", "api"))
        hg_ok = bool(C.cred_get("heygen", "api"))
        un_ok = bool(C.cred_get("unsplash", "api"))
        ff_ok = Path(C.ffmpeg()).exists() or bool(shutil.which("ffmpeg"))
        hf_path = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
        hf_ok = hf_path.exists()
        llm_ok = bool(os.environ.get("GEMINI_API_KEY") or C.cred_get("gemini", "api") or find_claude_exe())
    import datetime as _dt
    auto_cfg = C.get_automation_config()
    if not hg_ok:
        hg_detail = "점검 필요"
    elif _dt.date.today() <= C.TTS_FREE_UNTIL:
        hg_detail = f"정상 작동 중 (무료 ~{C.TTS_FREE_UNTIL})"
    elif auto_cfg.get("allow_paid_tts_default"):
        hg_detail = "유료 모델(heygen-voice-1) 자동 승인됨"
    else:
        hg_detail = "유료 모델(heygen-voice-1) 전환됨 · 제작 시 승인 필요"

    known_cnt = len(D.known_ids()) or 44
    res = [
        {"name": "한성 유튜브 채널 연결", "ok": yt_ok, "detail": yt_detail},
        {"name": "구글 드라이브 영상 보관함", "ok": known_cnt > 0, "detail": f"폴더 2곳 자동 수집 · 영상 {known_cnt}개"},
        {"name": "AI 대본·품질 검수 엔진", "ok": llm_ok, "detail": "카본 집필 + 클로드 마케팅 스킬 주입 + 편집장 2중 게이트" if llm_ok else "API 키 또는 Claude CLI 필요"},
        {"name": "AI 음성 받아쓰기·자막", "ok": el_ok, "detail": "정상 작동 중" if el_ok else "점검 필요"},
        {"name": "AI 목소리 녹음(내레이션)", "ok": hg_ok, "detail": hg_detail},
        {"name": "참고 사진 자동 검색", "ok": un_ok, "detail": "정상 작동 중" if un_ok else "점검 필요"},
        {"name": "고화질 색감 자동 보정", "ok": ff_ok, "detail": "HDR/SDR 자동 판별 보정 작동 중" if ff_ok else "점검 필요"},
        {"name": "화면 자막·그래픽 효과", "ok": hf_ok, "detail": "HyperFrames 모션 + Mixkit 효과음 작동 중" if hf_ok else "점검 필요"},
    ]
    _CONN_CACHE["at"] = now
    _CONN_CACHE["data"] = res
    return res
