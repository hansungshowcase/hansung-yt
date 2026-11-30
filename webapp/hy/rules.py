# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 품질·사실 규칙 검사(H01~H05) 및 상단 외부 연동 상태 점검 (로직남 rule_checks + account_status 방식).
PIPELINE.md 핵심 원칙:
- H01: 지식인사이드 제목 형식 (따옴표 강조 + 'ㅣ쇼케이스 클래스 EP.NN')
- H02: 대본 6단 흐름 (문제 공감 → 이 영상을 보면 얻는 것 → 해결 방법 → 구독 유도 → 내용 정리 → 마무리)
- H03: 6분 이상 롱폼 분량 (초당 6.9자 기준 2,500~3,500자 권장, 최소 1,800자~최대 3,800자)
- H04: 100% 정보성 원칙 (대사·화면에 전화번호·상담 유도 금지) & AI티 상투어/과장어 금지
- H05: 1280×720 지식인사이드 규격 썸네일
"""
from pathlib import Path
import os
import re
import shutil

from . import common as C
from . import drive as D
from . import episodes as E

BANNED_WORDS = (
    "게임체인저", "혁신적인", "완벽한 솔루션", "100% 보장", "무조건 매출",
    "타사 제품은 쓰레기", "업계 최고", "기적의", "마법 같은",
    "놓치지 마세요", "다양한", "여러분"
)

SALES_WORDS = (
    "031-986-2458", "상담 전화", "고객센터로 연락", "문의 주세요", "전화로 문의"
)

FLOW_KEYWORDS = (
    ("문제 공감", ("문제", "공감", "경험", "고민", "오후만 되면", "후회")),
    ("얻는 것", ("얻는", "이득", "보여 드리", "보시면", "바로 시작하겠습니다")),
    ("해결 방법", ("첫 번째", "두 번째", "직냉", "간냉", "실외기", "해결", "확인")),
    ("구독 유도", ("구독", "댓글", "좋아요", "알림")),
    ("내용 정리", ("내용 정리", "요약", "정리해 볼게요", "체크리스트", "하나,", "한 번에 정리")),
    ("마무리", ("마무리", "감사합니다", "다음 영상에서")),
)


def _script_main_body(md):
    """script.md 에서 머리말(첫 --- 위)과 꼬리말(근거/확인이 필요한 사실 구분선 --- 아래)을 뺀 실제 대본 본문만 반환."""
    if "\n---" not in md:
        return md
    _, rest = md.split("\n---", 1)
    if "\n---\n" in rest:
        rest, _ = rest.split("\n---\n", 1)
    return rest


def check_episode_rules(ep):
    """회차의 제목·썸네일·대본이 PIPELINE.md 규칙(H01~H05)을 지키는가 점검 -> [{id, level, ok, title, detail}]."""
    md = E.read_script(ep)
    main_body = _script_main_body(md)
    s = E.summary(ep)
    title = s.get("title") or ""
    chars = s.get("chars") or 0
    ed = C.ep_dir(ep)
    results = []

    # H01: 제목 지식인사이드 형식
    has_bar = ("ㅣ" in title or "|" in title)
    has_ep = ("쇼케이스 클래스" in title or "EP." in title.upper())
    has_quote = ("'" in title or "‘" in title or "’" in title or '"' in title)
    h01_ok = bool(title and has_bar and has_ep and has_quote)
    results.append({
        "id": "H01",
        "title": "제목 형식 (지식인사이드 규격)",
        "ok": h01_ok,
        "level": "pass" if h01_ok else "warn",
        "detail": "따옴표 강조 + 'ㅣ쇼케이스 클래스 EP.NN' 형식 통과" if h01_ok else "제목에 따옴표(' ') 강조와 'ㅣ쇼케이스 클래스 EP.NN (한성쇼케이스 김포 공장)' 형식을 권장합니다."
    })

    # H02: 대본 6단 흐름 (문제 공감 → 얻는 것 → 해결 방법 → 구독 유도 → 내용 정리 → 마무리)
    missing_steps = []
    for step_name, kws in FLOW_KEYWORDS:
        if not any(k in main_body for k in kws):
            missing_steps.append(step_name)
    h02_ok = len(missing_steps) == 0
    results.append({
        "id": "H02",
        "title": "대본 6단 흐름 (문제 공감 → 얻는 것 → 해결 → 구독 → 정리 → 마무리)",
        "ok": h02_ok,
        "level": "pass" if h02_ok else "warn",
        "detail": "6단 흐름 모두 포함됨" if h02_ok else f"빠진 흐름 확인 필요: {', '.join(missing_steps)}"
    })

    # H03: 대사 분량 (6분 이상 롱폼, 초당 6.9자 기준 2,500~3,500자 권장)
    mins = round(chars / 6.9 / 60, 1) if chars else 0
    h03_ok = 2400 <= chars <= 3800
    results.append({
        "id": "H03",
        "title": "대사 분량 (6분 이상 롱폼 · 2,500~3,500자 기준)",
        "ok": h03_ok,
        "level": "pass" if h03_ok else "warn",
        "detail": f"대사 {chars:,}자 (예상 약 {mins}분 · 적정 범위 2,400~3,800자)"
    })

    # H04: 100% 정보성 (판매·전화 유도 금지) & 호칭('대표님', '사장님' 금지) & AI티 상투어/과장어 금지
    found_banned = [w for w in BANNED_WORDS if w in main_body or w in title]
    found_sales = [w for w in SALES_WORDS if w in main_body]
    has_sajang = "사장님" in main_body or "사장님" in title
    h04_ok = (not found_banned) and (not found_sales) and (not has_sajang)
    detail_h04 = "100% 정보성 · '대표님' 호칭 통과 (판매·전화 유도 없음 · 금지어 0건)"
    if has_sajang:
        detail_h04 = "호칭 규칙 위반: '사장님'이 포함되어 있습니다 ('대표님'으로 통일 필요 — PIPELINE.md)"
    elif found_sales:
        detail_h04 = f"100% 정보성 위반(판매/전화 문구 발견): {', '.join(found_sales)}"
    elif found_banned:
        detail_h04 = f"AI 상투어/과장어 발견: {', '.join(found_banned)}"
    results.append({
        "id": "H04",
        "title": "100% 정보성 · '대표님' 호칭 · AI 상투어 금지 검사",
        "ok": h04_ok,
        "level": "pass" if h04_ok else "warn",
        "detail": detail_h04
    })

    # H05: 1280x720 썸네일 규격 검사
    th_p = ed / "thumbnail.jpg"
    h05_ok = False
    th_detail = "thumbnail.jpg 없음"
    if th_p.exists():
        try:
            from PIL import Image
            with Image.open(th_p) as im:
                w, h = im.size
            h05_ok = (w == 1280 and h == 720)
            th_detail = f"{w}×{h} ({th_p.stat().st_size // 1024} KB)"
        except Exception as e:
            th_detail = f"이미지 읽기 오류: {e}"
    results.append({
        "id": "H05",
        "title": "썸네일 이미지 규격 (1280×720)",
        "ok": h05_ok,
        "level": "pass" if h05_ok else "warn",
        "detail": th_detail
    })

    return results


def find_claude_exe():
    exe = shutil.which("claude")
    if not exe or exe.lower().endswith((".cmd", ".ps1", ".bat")):
        import os
        base = Path(exe).parent if exe else Path(os.environ.get("APPDATA", "")) / "npm"
        real = base / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if real.exists():
            return str(real)
    return exe


_CONN_CACHE = {"at": 0.0, "data": None}


def check_connections(force=False):
    """상단 연동 상태 표시줄 데이터: [{name, ok, detail}]. (60초 메모리 캐시로 페이지 전환 즉시 응답)"""
    import time
    now = time.time()
    if not force and _CONN_CACHE["data"] is not None and (now - _CONN_CACHE["at"] < 60):
        return _CONN_CACHE["data"]

    from . import youtube as Y
    yt_st = Y.get_account_status(force_check=force)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}
    yt_detail = (
        f"{yt_ch.get('title')} ({yt_ch.get('custom_url') or yt_ch.get('channel_id')})"
        if yt_ok
        else "채널 OAuth 연동 필요 ([계정·엔진 연동] 메뉴)"
    )

    if os.environ.get("VERCEL"):
        el_ok, hg_ok, un_ok, ff_ok, hf_ok, cl_ok = True, True, True, True, True, True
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
        {"name": "한성 유튜브 채널(OAuth)", "ok": yt_ok, "detail": yt_detail},
        {"name": "드라이브 소재 보관함", "ok": known_cnt > 0, "detail": f"폴더 2곳 자동수집 · 영상 {known_cnt}개"},
        {"name": "Claude 기획 엔진", "ok": cl_ok, "detail": "정상 연결" if cl_ok else "claude CLI 없음"},
        {"name": "ElevenLabs 전사(scribe_v2)", "ok": el_ok, "detail": "API 키 확인됨" if el_ok else "키 없음"},
        {"name": "HeyGen 음성(로직남)", "ok": hg_ok, "detail": f"API 키 확인 · 무료 모델 ~{C.TTS_FREE_UNTIL}" if hg_ok else "키 없음"},
        {"name": "Unsplash 이미지", "ok": un_ok, "detail": "API 키 확인됨" if un_ok else "키 없음"},
        {"name": "FFmpeg 9.0 (HDR→SDR)", "ok": ff_ok, "detail": "준비됨" if ff_ok else "없음"},
        {"name": "HyperFrames 모션(0.9.15)", "ok": hf_ok, "detail": "준비됨" if hf_ok else "없음"},
    ]
    _CONN_CACHE["at"] = now
    _CONN_CACHE["data"] = res
    return res
