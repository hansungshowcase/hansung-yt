# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 품질·사실 규칙 검사(H01~H05) 및 상단 외부 연동 상태 점검 (로직남 rule_checks + account_status 방식)."""
from pathlib import Path
import re
import shutil

from . import common as C
from . import drive as D
from . import episodes as E

BANNED_WORDS = (
    "게임체인저", "혁신적인", "완벽한 솔루션", "100% 보장", "무조건 매출",
    "타사 제품은 쓰레기", "업계 최고", "기적의", "마법 같은"
)

FLOW_KEYWORDS = (
    ("문제 공감", ("문제", "공감", "경험", "고민", "오후만 되면", "후회")),
    ("얻는 이득", ("얻는", "이득", "정리해 드리", "보시면", "약속")),
    ("해결 방법", ("해결", "첫 번째", "첫째", "직냉", "간냉", "온도", "확인")),
    ("간단 요약", ("요약", "정리해 볼게요", "체크리스트", "한 번에 정리")),
    ("구독 유도", ("구독", "좋아요", "알림")),
    ("마무리", ("031-986-2458", "김포", "한성쇼케이스", "감사합니다")),
)


def check_episode_rules(ep):
    """회차의 제목·썸네일·대본이 PIPELINE.md 규칙(H01~H05)을 지키는가 점검 -> [{id, level, ok, title, detail}]."""
    md = E.read_script(ep)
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

    # H02: 대본 6단 흐름
    missing_steps = []
    for step_name, kws in FLOW_KEYWORDS:
        if not any(k in md for k in kws):
            missing_steps.append(step_name)
    h02_ok = len(missing_steps) == 0
    results.append({
        "id": "H02",
        "title": "대본 6단 흐름 (문제 공감 → 이득 → 해결 → 요약 → 구독 → 마무리)",
        "ok": h02_ok,
        "level": "pass" if h02_ok else "warn",
        "detail": "6단 흐름 모두 포함됨" if h02_ok else f"빠진 흐름 확인 필요: {', '.join(missing_steps)}"
    })

    # H03: 대사 분량 (5~6분 롱폼, 초당 6.9자 기준 1,800~2,600자)
    mins = round(chars / 6.9 / 60, 1) if chars else 0
    h03_ok = 1700 <= chars <= 2800
    results.append({
        "id": "H03",
        "title": "대사 분량 (5~6분 롱폼 기준)",
        "ok": h03_ok,
        "level": "pass" if h03_ok else "warn",
        "detail": f"대사 {chars:,}자 (예상 약 {mins}분 · 적정 범위 1,800~2,600자)"
    })

    # H04: 한성쇼케이스 필수 사실 & 과장/금지어 검사
    found_banned = [w for w in BANNED_WORDS if w in md or w in title]
    has_phone = "031-986-2458" in md
    h04_ok = (not found_banned) and has_phone
    detail_h04 = "고객센터(031-986-2458) 포함 · 금지어 0건"
    if found_banned:
        detail_h04 = f"과장/금지어 발견: {', '.join(found_banned)}"
    elif not has_phone:
        detail_h04 = "마무리 대사에 고객센터 번호(031-986-2458)가 없습니다."
    results.append({
        "id": "H04",
        "title": "사실 기반 · 고객센터 안내 · 금지어 검사",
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


def check_connections():
    """상단 연동 상태 표시줄 데이터: [{name, ok, detail}]."""
    el_ok = bool(C.cred_get("elevenlabs", "api"))
    hg_ok = bool(C.cred_get("heygen", "api"))
    un_ok = bool(C.cred_get("unsplash", "api"))
    ff_ok = Path(C.ffmpeg()).exists() or bool(shutil.which("ffmpeg"))
    hf_path = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
    hf_ok = hf_path.exists()
    cl_ok = bool(find_claude_exe())
    known_cnt = len(D.known_ids())
    return [
        {"name": "Claude 기획 엔진", "ok": cl_ok, "detail": "정상 연결" if cl_ok else "claude CLI 없음"},
        {"name": "ElevenLabs 전사(scribe_v2)", "ok": el_ok, "detail": "API 키 확인됨" if el_ok else "키 없음"},
        {"name": "HeyGen 음성(로직남)", "ok": hg_ok, "detail": f"API 키 확인 · 무료 모델 ~{C.TTS_FREE_UNTIL}" if hg_ok else "키 없음"},
        {"name": "Unsplash 이미지", "ok": un_ok, "detail": "API 키 확인됨" if un_ok else "키 없음"},
        {"name": "FFmpeg 9.0 (HDR→SDR)", "ok": ff_ok, "detail": "준비됨" if ff_ok else "없음"},
        {"name": "HyperFrames 모션(0.9.15)", "ok": hf_ok, "detail": "준비됨" if hf_ok else "없음"},
        {"name": "드라이브 소재 보관함", "ok": known_cnt > 0, "detail": f"원본 영상 {known_cnt}개"},
    ]
