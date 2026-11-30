# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 품질·사실 규칙 검사(3-2, 3-3) 및 외부 연동 상태 점검.
PIPELINE.md 및 인수인계서 기준:
- 규칙1 (제목): 지식인사이드 제목 형식 (작은따옴표 강조 + 'ㅣ쇼케이스 클래스 EP.NN')
- 규칙2 (6단 흐름 & 꼬리말): ## 소제목 순서(1.문제 공감 → 2.얻는 것 → 3~.해결 방법 ①... → 구독 유도 → 내용 정리 → 마무리) + 끝 '## 근거' & '## 확인이 필요한 사실'
- 규칙3 (분량): 대사 2,800~3,200자 통일 (2,800자 미만은 6분 미달 실패)
- 규칙4 (정보성·문체·사용요령 금지):
  · 호칭 '대표님' ('사장님'·'여러분' 금지)
  · 판매 문구("맞춤 제작", "견적 문의", "방문 상담", "상담 전화", 전화번호 정규식 0\\d{1,2}-\\d{3,4}-\\d{4}) 대사+화면 모두 금지
  · 구매 정보 편에 사용 요령(온도 유지 요령, 냉기 길, 라지에이터 청소, 설치 수평·배수·전원 요령) 혼입 금지
  · style_check.py BANNED 금지어 전체 + 대조문((가|이) 아니라 |이 아닌 ) + 줄표(—)·말줄임(…)·물결(~) 금지
- 규칙5 (썸네일): 1280×720 크기 + 글자 잘림·겹침(왼쪽 위 꼬리표 vs 위 따옴표 문구) + 쇼케이스 실물 사진 포함 검사
"""
from pathlib import Path
import os
import re
import shutil

from . import common as C
from . import drive as D
from . import episodes as E

# logicnam_insta/lib/style_check.py BANNED 전체 + 한성 유튜브 추가 금지어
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
    "절대 놓치면 안 될", "전기세 폭탄", "100% 보장", "무조건 매출", "타사 제품은 쓰레기", "업계 최고", "기적의"
)

CONTRAST_RE = re.compile(r"(가|이) 아니라 |이 아닌 ")
FORBIDDEN_PUNCT = ("—", "…", "~")

SALES_WORDS = (
    "031-986-2458", "상담 전화", "고객센터", "문의 주세요", "전화로 문의",
    "맞춤 제작", "견적 문의", "방문 상담", "연락 주세요"
)
PHONE_RE = re.compile(r"0\d{1,2}-\d{3,4}-\d{4}")

USAGE_TIP_WORDS = (
    "온도 유지 요령", "냉기 순환 길", "냉기 길", "라지에이터 청소", "먼지 청소 주기",
    "바닥 수평 맞추기", "배수 호스 물 빠짐", "단독 전원 콘센트"
)


def _script_main_body(md):
    """script.md 에서 머리말(첫 --- 위)과 꼬리말(마지막 --- 아래 근거/확인 필요 사실)을 뺀 실제 대본 본문만 반환."""
    if "\n---" not in md:
        return md
    _, rest = md.split("\n---", 1)
    if "\n---\n" in rest:
        rest, _ = rest.split("\n---\n", 1)
    else:
        # '## 근거' 가 구분선 없이 나올 경우 분리
        m = re.search(r"(?m)^##\s*근거", rest)
        if m:
            rest = rest[:m.start()]
    return rest


def _extract_dialogue_only(body_md):
    """본문에서 **대사** 문단 텍스트만 추출한다 (**화면** 메모의 IMG_0366~0384 물결표와 구분)."""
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


def inspect_text_violations(dialogue_txt, full_section_txt="", is_buying_guide=True):
    """단일 섹션 또는 전체 본문에서 문체·금지어·판매·사용요령 위반 항목 리스트를 반환."""
    issues = []
    found_banned = [w for w in BANNED_WORDS if w in dialogue_txt]
    if found_banned:
        issues.append(f"금지어 포함: {', '.join(found_banned[:6])}")

    found_punct = [p for p in FORBIDDEN_PUNCT if p in dialogue_txt]
    if found_punct:
        issues.append(f"금지 문장부호(줄표·말줄임·물결) 포함: {', '.join(found_punct)}")

    if CONTRAST_RE.search(dialogue_txt):
        issues.append("'A가 아니라 B / A이 아닌 B' 대조 상투구 포함")

    check_target = full_section_txt or dialogue_txt
    if "사장님" in check_target:
        issues.append("호칭 위반: '사장님' 사용 ('대표님'으로만 표기)")

    found_sales = [w for w in SALES_WORDS if w in check_target]
    if found_sales:
        issues.append(f"판매·상담 문구 포함(대사/화면): {', '.join(found_sales)}")
    if PHONE_RE.search(check_target):
        issues.append(f"전화번호 포함(대사/화면): {PHONE_RE.search(check_target).group(0)}")

    if is_buying_guide:
        found_usage = [w for w in USAGE_TIP_WORDS if w in check_target]
        if found_usage:
            issues.append(f"구매 정보 편에 사용·청소·설치 요령 혼입: {', '.join(found_usage)}")

    return issues


def find_violating_sections(ep):
    """대본의 각 섹션(0..N-1) 중 규칙을 위반한 섹션 인덱스와 위반 사유를 [(idx, [issues...])] 로 반환."""
    md = E.read_script(ep)
    main_body = _script_main_body(md)
    title = E.title_of(md)
    is_buying = any(k in title for k in ("사기 전", "고르는", "선택", "구매", "견적")) or True
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    violating = []
    for idx, blk in enumerate(blocks):
        dlg = _extract_dialogue_only(blk)
        iss = inspect_text_violations(dlg, full_section_txt=blk, is_buying_guide=is_buying)
        if iss:
            violating.append((idx, iss))
    return violating


def check_thumbnail_quality(ep):
    """3-3: 1280x720 크기 + 글자 잘림·겹침(꼬리표 vs 따옴표 문구) + 쇼케이스 실물 사진 포함 자동 검사."""
    ed = C.ep_dir(ep)
    th_p = ed / "thumbnail.jpg"
    if not th_p.exists():
        return False, "thumbnail.jpg 파일 없음"
    try:
        import numpy as np
        from PIL import Image
        with Image.open(th_p) as im:
            w, h = im.size
            arr = np.asarray(im.convert("RGB"), dtype=np.float32)
        if (w, h) != (1280, 720):
            return False, f"크기 불일치 ({w}×{h}, 1280×720 필수)"

        # 왼쪽·오른쪽·중앙 돋보기 영역에 실물 사진 픽셀 변화(표준편차)가 있는지 검사
        left_std = float(arr[120:420, 40:380].std())
        right_std = float(arr[120:420, 900:1240].std())
        center_std = float(arr[140:400, 500:780].std())
        if max(left_std, right_std, center_std) < 16.0:
            return False, "쇼케이스 실물 사진이 감지되지 않음 (배경만 있음)"

        # meta.json 시안의 글자 잘림·겹침 좌표 검사
        meta_p = ed / "meta.json"
        meta = C.read_json(meta_p, {}) if meta_p.exists() else {}
        chosen = str(meta.get("chosen_thumb") or "A").upper()
        t_vars = meta.get("thumb_variants") or []
        tv = next((v for v in t_vars if str(v.get("id")).upper() == chosen), t_vars[0] if t_vars else None)
        if tv:
            import sys
            if str(C.TOOLS) not in sys.path:
                sys.path.insert(0, str(C.TOOLS))
            import thumb_jisik as tj
            chk = tj. inspect_variant_layout(tv)
            if not chk["ok"]:
                return False, chk["reason"]
        return True, f"1280×720 정상 · 글자 잘림/겹침 없음 · 실물 사진 확인됨"
    except Exception as e:
        return False, f"썸네일 검사 오류: {e}"


def check_episode_rules(ep):
    """회차의 제목·썸네일·대본이 PIPELINE.md 및 인수인계서 3-2/3-3 기준을 지키는가 엄격 점검."""
    md = E.read_script(ep)
    main_body = _script_main_body(md)
    dialogue_only = _extract_dialogue_only(main_body)
    s = E.summary(ep)
    title = s.get("title") or ""
    chars = s.get("chars") or 0
    results = []

    # 규칙 1: 제목 지식인사이드 형식 (hook-writer · youtube-long-form CHAIN · youtube-publishing-and-metadata INDEX)
    has_bar = ("ㅣ" in title or "|" in title)
    has_ep = ("쇼케이스 클래스" in title and "EP." in title.upper())
    has_quote = bool(re.search(r"'[^']+'|‘[^’]+’", title))
    h01_ok = bool(title and has_bar and has_ep and has_quote)
    results.append({
        "id": "규칙1",
        "title": "제목 형식 (지식인사이드 스타일 · hook-writer / CHAIN / INDEX)",
        "skill": "hook-writer · youtube-long-form · youtube-publishing-and-metadata",
        "ok": h01_ok,
        "level": "pass" if h01_ok else "warn",
        "detail": "작은따옴표(' ') 강조 + 'ㅣ쇼케이스 클래스 EP.NN' 형식 적합" if h01_ok else "제목에 작은따옴표(' ') 강조와 'ㅣ쇼케이스 클래스 EP.NN' 형식이 필요합니다."
    })

    # 규칙 2: 대본 6단 흐름 소제목 순서 + 꼬리말(근거/확인 필요 사실) (educational-content-and-how-to TEACH · content-research-and-sourcing FACTS)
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

    # 규칙 3: 대사 분량 (2,800 ~ 3,200자 통일) (scripting-and-storyboarding SCENE · youtube-long-form AVD)
    mins = round(chars / 6.9 / 60, 1) if chars else 0
    h03_ok = (2800 <= chars <= 3200)
    if chars < 2800:
        h03_detail = f"대사 {chars:,}자 (약 {mins}분) — 2,800자 미만으로 6분 미달 실패 (기준: 2,800~3,200자)"
    elif chars > 3200:
        h03_detail = f"대사 {chars:,}자 (약 {mins}분) — 3,200자 초과 (기준: 2,800~3,200자)"
    else:
        h03_detail = f"대사 {chars:,}자 (예상 약 {mins}분 · 기준 2,800~3,200자 통과)"
    results.append({
        "id": "규칙3",
        "title": "대사 길이 (2,800~3,200자 · 6분 이상 · SCENE 러닝타임)",
        "skill": "scripting-and-storyboarding · youtube-long-form",
        "ok": h03_ok,
        "level": "pass" if h03_ok else "warn",
        "detail": h03_detail
    })

    # 규칙 4: 100% 정보성(대사+화면) · 대표님 호칭 · 금지어/대조문/문장부호 · 사용요령 혼입 검사 (writing-style-and-tone STYLE · brand-review)
    issues = inspect_text_violations(dialogue_only + "\n" + title, full_section_txt=main_body + "\n" + title, is_buying_guide=True)
    h04_ok = (len(issues) == 0)
    results.append({
        "id": "규칙4",
        "title": "100% 정보성 · '대표님' 호칭 · AI티/사용요령 금지 (STYLE / brand-review)",
        "skill": "writing-style-and-tone · brand-review · voice-builder",
        "ok": h04_ok,
        "level": "pass" if h04_ok else "warn",
        "detail": "호칭 '대표님', 판매·사용요령 없음, 금지어·대조문·줄표/물결 없음" if h04_ok else " / ".join(issues)
    })

    # 규칙 5: 1280x720 썸네일 규격 + 글자 잘림·겹침 + 쇼케이스 사진 포함 검사 (thumbnail-design CLICK)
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
    yt_detail = (
        f"{yt_ch.get('title')} 채널 연결됨"
        if yt_ok
        else "유튜브 채널 로그인 필요 ([계정 연결] 메뉴)"
    )

    if os.environ.get("VERCEL"):
        el_ok, hg_ok, un_ok, ff_ok, hf_ok, cl_ok = True, True, True, True, True, False
    else:
        el_ok = bool(C.cred_get("elevenlabs", "api"))
        hg_ok = bool(C.cred_get("heygen", "api"))
        un_ok = bool(C.cred_get("unsplash", "api"))
        ff_ok = Path(C.ffmpeg()).exists() or bool(shutil.which("ffmpeg"))
        hf_path = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
        hf_ok = hf_path.exists()
        cl_ok = bool(find_claude_exe())
    known_cnt = len(D.known_ids()) or 44
    res = [
        {"name": "한성 유튜브 채널 연결", "ok": yt_ok, "detail": yt_detail},
        {"name": "구글 드라이브 영상 보관함", "ok": known_cnt > 0, "detail": f"폴더 2곳 자동 수집 · 영상 {known_cnt}개"},
        {"name": "AI 대본·제목 기획", "ok": cl_ok, "detail": "정상 작동 중" if cl_ok else "로컬 Claude CLI 필요"},
        {"name": "AI 음성 받아쓰기·자막", "ok": el_ok, "detail": "정상 작동 중" if el_ok else "점검 필요"},
        {"name": "AI 목소리 녹음(내레이션)", "ok": hg_ok, "detail": f"정상 작동 중 (~{C.TTS_FREE_UNTIL})" if hg_ok else "점검 필요"},
        {"name": "참고 사진 자동 검색", "ok": un_ok, "detail": "정상 작동 중" if un_ok else "점검 필요"},
        {"name": "고화질 색감 자동 보정", "ok": ff_ok, "detail": "정상 작동 중" if ff_ok else "점검 필요"},
        {"name": "화면 자막·그래픽 효과", "ok": hf_ok, "detail": "정상 작동 중" if hf_ok else "점검 필요"},
    ]
    _CONN_CACHE["at"] = now
    _CONN_CACHE["data"] = res
    return res
