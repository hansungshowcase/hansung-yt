# -*- coding: utf-8 -*-
"""영상 + 키워드를 입력받아 새 회차(제목 후보 5개 + 지식인사이드 규격 썸네일 시안 3종 + 6단 구조 대본)를 생성하고,
단계별 순차 컨펌 및 부분 수정(feedback-partial-fix), 생성 직후 규칙 자동 검사·재작성(최대 2회)을 수행한다.
PIPELINE.md 및 인수인계서 3-1, 3-3, 3-5 기준:
- 3-1 ①: 소비자 질문 조사 (네이버 월간 검색량 + 유튜브 인기 영상/댓글/자막 + 웹서치 심층 사실 조사)
- 3-1 ②: 확인된 사실표(research/facts_showcase.md) 주입 + 대본 끝 '## 근거' & '## 확인이 필요한 사실' 필수 생성
- 3-1 ③: EP01 v4 대본 전체 예시 + 인기 영상 구조 + 사용 요령 금지 + 꾸민 묘사/대조문/줄표/교훈 문장 금지
- 3-1 ④: 예비 대본(_build_fallback_episode_package) 제거 — Claude 호출 불가 시 지어낸 대본 대신 '생성 실패, 로컬에서 다시 시도'로 중단
- 3-1 ⑤: 생성 직후 3-2 규칙 검사를 돌리고 위반 섹션만 자동 부분 재작성(최대 2회)
- 3-3: 썸네일 컨펌을 받은 회차(및 EP01 확정본)는 thumbnail.jpg 덮어쓰기 잠금
- 3-5: 회차 번호 충돌 방지 잠금 파일 + 바탕화면 최종본 HTML/MD 내보내기 및 브라우저로 열기
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from PIL import Image

from . import common as C
from . import episodes as E
from . import researcher as RS
from . import rules as R
from . import skills as SK
from . import stages as S

if str(C.TOOLS) not in sys.path:
    sys.path.insert(0, str(C.TOOLS))

_EP_LOCK = threading.Lock()


def reserve_next_ep_dir():
    """3-5: 웹앱과 09:00 예약 작업 간 회차 번호 충돌을 막기 위해 잠금 파일을 잡고 새 epNN 폴더를 즉시 선점한다."""
    lock_file = C.STATE / "ep_create.lock"
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with _EP_LOCK:
        for _ in range(30):
            try:
                fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode("ascii"))
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - lock_file.stat().st_mtime > 30:
                        lock_file.unlink(missing_ok=True)
                        continue
                except Exception:
                    pass
                time.sleep(0.1)
        try:
            eps = E.list_eps()
            nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
            nxt = max(nums + [0]) + 1
            ep = f"ep{nxt:02d}"
            ed = C.ep_dir(ep)
            ed.mkdir(parents=True, exist_ok=True)
            return ep
        finally:
            try:
                lock_file.unlink(missing_ok=True)
            except Exception:
                pass


def next_ep_name():
    eps = E.list_eps()
    nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
    nxt = max(nums + [0]) + 1
    return f"ep{nxt:02d}"


def meta_path(ep):
    return C.ep_dir(ep) / "meta.json"


def is_thumb_locked(ep, meta=None):
    """3-3: EP01 확정 썸네일(11/27 12:25) 또는 썸네일 컨펌이 완료된 회차는 thumbnail.jpg 덮어쓰기를 잠근다."""
    if str(ep or "").lower() == "ep01":
        return True
    if meta is None:
        p = meta_path(ep)
        meta = C.read_json(p, {}) if p.exists() else {}
    cfm = (meta or {}).get("confirm") or {}
    return bool(cfm.get("thumb"))


def get_meta(ep):
    """회차의 단계별 컨펌 상태(title/thumb/script), 제목 후보, 썸네일 시안 A/B/C, 입력 키워드·소재 영상 목록을 관리."""
    p = meta_path(ep)
    d = C.read_json(p, None)
    md = E.read_script(ep)
    cur_title = E.title_of(md)
    cur_status, _ = E.status_of(md)
    all_done = (cur_status in S.ALLOWED_RUN_STATUSES)

    if not d:
        is_ep01 = (str(ep).lower() == "ep01")
        d = {
            "ep": ep,
            "keyword": cur_title.split("ㅣ")[0].strip() if cur_title else "",
            "source_videos": [],
            "gen_state": "done" if md else "waiting",
            "gen_msg": "",
            "auto_edit_on_confirm": False,
            "confirm": {
                "title": True if is_ep01 else all_done,
                "thumb": True if is_ep01 else all_done,
                "script": False if is_ep01 else all_done,
            },
            "title_candidates": [cur_title] if cur_title else [],
            "chosen_title": cur_title,
            "chosen_thumb": "A",
            "thumb_locked": True if is_ep01 else all_done,
            "thumb_variants": [
                {
                    "id": "A",
                    "label": "제조사",
                    "quote_white": "가격만 보면 ",
                    "quote_green": "후회합니다",
                    "line1": "정육 쇼케이스 사기 전",
                    "line2": "꼭 봐야 할 '7가지'",
                    "line2_color": "MINT",
                },
                {
                    "id": "B",
                    "label": "제조사",
                    "quote_white": "가게에 들이기 ",
                    "quote_green": "전에",
                    "line1": "정육점 쇼케이스",
                    "line2": "이것만은 확인하세요",
                    "line2_color": "GOLD",
                },
                {
                    "id": "C",
                    "label": "제조사",
                    "quote_white": "20년 넘게 ",
                    "quote_green": "만들면서",
                    "line1": "정육 쇼케이스 고를 때",
                    "line2": "제일 많이 묻는 '7가지'",
                    "line2_color": "MINT",
                },
            ],
        }
        if C.valid_ep(ep):
            C.write_json(p, d)
    else:
        if cur_title and not d.get("chosen_title"):
            d["chosen_title"] = cur_title
        if str(ep).lower() == "ep01":
            d.setdefault("confirm", {})
            d["confirm"]["title"] = True
            d["confirm"]["thumb"] = True
            d["thumb_locked"] = True
    return d


def save_meta(ep, d):
    C.write_json(meta_path(ep), d)


def extract_sdr_stills_from_videos(ep, video_paths):
    """소재 영상들에서 대표 프레임 3~8장을 뽑아 HDR->SDR 색보정 후 episodes/epNN/work/stills_sdr/ 에 저장."""
    st_dir = C.work_dir(ep) / "stills_sdr"
    st_dir.mkdir(parents=True, exist_ok=True)
    out_files = []
    flags = 0x08000000 if os.name == "nt" else 0
    for idx, vp in enumerate(video_paths[:8]):
        vp = Path(vp)
        dst = st_dir / f"still_{idx+1:02d}_{vp.stem}.jpg"
        th_candidate = C.SOURCE / "thumbs" / f"{vp.parent.name}__{vp.stem}.jpg"
        if not vp.exists() or os.environ.get("VERCEL"):
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
                out_files.append(dst)
            continue
        vf = S.HDR_TO_SDR_FILTER
        r = subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.5", "-i", str(vp),
             "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)],
            capture_output=True, env=C.env(), creationflags=flags
        )
        if r.returncode != 0 or not dst.exists():
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
            else:
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.0", "-i", str(vp),
                     "-frames:v", "1", "-q:v", "3", str(dst)],
                    capture_output=True, env=C.env(), creationflags=flags
                )
        if dst.exists():
            out_files.append(dst)

    fallback_stills = (
        sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
        if (C.SOURCE / "stills_sdr").exists()
        else []
    )
    if not fallback_stills and (C.SOURCE / "thumbs").exists():
        fallback_stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
    for fb in fallback_stills:
        if len(out_files) >= 4:
            break
        dst = st_dir / f"ref_{fb.name}"
        if not dst.exists():
            shutil.copy2(str(fb), str(dst))
        out_files.append(dst)
    return out_files


def list_available_stills(ep):
    st_dir = C.work_dir(ep) / "stills_sdr"
    local = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
    shared = sorted((C.SOURCE / "stills_sdr").glob("*.jpg")) if (C.SOURCE / "stills_sdr").exists() else []
    thumbs = sorted((C.SOURCE / "thumbs").glob("*.jpg")) if (C.SOURCE / "thumbs").exists() else []
    return local if len(local) >= 3 else (local + shared + thumbs)[:12]


def render_jisik_thumbnail_variant(ep, variant, out_path, stills=None):
    """tools/thumb_jisik.py 함수를 사용해 1280x720 지식인사이드 규격 썸네일을 렌더링한다."""
    import thumb_jisik as tj
    stills = list(stills or list_available_stills(ep))
    vid = str(variant.get("id") or "A").upper()
    offset = 0 if vid == "A" else (2 if vid == "B" else 4)
    if len(stills) > 1:
        stills = [stills[(i + offset) % len(stills)] for i in range(len(stills))]
    cv = tj.dark_bg()

    if len(stills) >= 1:
        p_left = Image.open(stills[0])
        iw, ih = p_left.size
        p_left_crop = p_left.crop((int(iw * 0.08), int(ih * 0.18), int(iw * 0.92), int(ih * 0.92)))
        tj.side_subject(cv, p_left_crop, (0, 0, 450, 720), fade_side="right")

    if len(stills) >= 2:
        p_right = Image.open(stills[min(1, len(stills) - 1)])
        iw, ih = p_right.size
        p_right_crop = p_right.crop((int(iw * 0.08), int(ih * 0.15), int(iw * 0.92), int(ih * 0.90)))
        tj.side_subject(cv, p_right_crop, (830, 0, 1280, 720), fade_side="left")

    if len(stills) >= 1:
        p_center = Image.open(stills[min(2, len(stills) - 1)])
        iw, ih = p_center.size
        p_center_crop = p_center.crop((0, int(ih * 0.35), iw, int(ih * 0.92)))
        tj.magnifier(cv, p_center_crop, (640, 272), 168)
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(205, 245))
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(-35, 5))

    tj.bottom_shade(cv)

    qw = str(variant.get("quote_white") or "가격만 보면 ")
    qg = str(variant.get("quote_green") or "후회합니다")
    lbl = str(variant.get("label") or "제조사")[:4]
    l1 = str(variant.get("line1") or "정육 쇼케이스 사기 전")
    l2 = str(variant.get("line2") or "꼭 봐야 할 '7가지'")
    c2_name = str(variant.get("line2_color") or "MINT").upper()
    c2 = tj.GOLD if c2_name == "GOLD" else (tj.RED if c2_name == "RED" else tj.MINT)

    tj.quote(cv, [(qw, tj.WHITE), (qg, tj.GREEN)], center_x=697)
    tj.label(cv, lbl)
    tj.bangs(cv)
    tj.bottom_two_lines(cv, [(l1, tj.GREEN)], [(l2, c2)])

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_path), quality=92)
    return out_path


def render_all_thumb_variants(ep, force_unlock=False):
    """3-3: 시안 A/B/C 를 렌더링하되, 확정된 썸네일(EP01 및 confirm.thumb==True)은 thumbnail.jpg 를 절대 덮어쓰지 않는다."""
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    stills = list_available_stills(ep)
    variants = meta.get("thumb_variants") or []
    chosen_id = str(meta.get("chosen_thumb") or "A").upper()
    locked = (not force_unlock) and is_thumb_locked(ep, meta)

    for v in variants[:3]:
        vid = str(v.get("id") or "A").upper()
        out_f = ed / f"thumbnail_{vid}.jpg"
        # EP01 의 A안은 확정본 thumbnail.jpg 와 동일하게 유지
        if str(ep).lower() == "ep01" and vid == "A" and (ed / "thumbnail.jpg").exists():
            if not out_f.exists():
                shutil.copy2(str(ed / "thumbnail.jpg"), str(out_f))
            continue
        render_jisik_thumbnail_variant(ep, v, out_f, stills=stills)
        if not locked and (vid == chosen_id or not (ed / "thumbnail.jpg").exists()):
            shutil.copy2(str(out_f), str(ed / "thumbnail.jpg"))


GEN_SCHEMA = {
    "type": "object",
    "properties": {
        "title_candidates": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 5,
            "maxItems": 5
        },
        "chosen_title_index": {"type": "integer"},
        "thumb_variants": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "quote_white": {"type": "string"},
                    "quote_green": {"type": "string"},
                    "line1": {"type": "string"},
                    "line2": {"type": "string"},
                    "line2_color": {"type": "string", "enum": ["MINT", "GOLD", "RED"]}
                },
                "required": ["id", "label", "quote_white", "quote_green", "line1", "line2", "line2_color"]
            },
            "minItems": 3,
            "maxItems": 3
        },
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "heading": {"type": "string"},
                    "dialogue": {"type": "string"},
                    "visuals": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["heading", "dialogue", "visuals"]
            },
            "minItems": 8
        },
        "grounds": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 3
        },
        "verify_questions": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 1
        }
    },
    "required": ["title_candidates", "chosen_title_index", "thumb_variants", "sections", "grounds", "verify_questions"]
}


DEFAULT_SCRIPT_MODEL = "claude-fable-5-2"
FALLBACK_SCRIPT_MODEL = "claude-opus-5-5"


def _call_claude_structured(prompt, schema, model=DEFAULT_SCRIPT_MODEL, timeout=420):
    exe = R.find_claude_exe()
    if not exe:
        raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (Claude CLI 실행 파일을 찾을 수 없습니다).")
    sys_msg = (
        "이 대화는 한성쇼케이스 정보 유튜브 자동화 웹앱의 최상위 원고 기획 생성 단계다. "
        "초등학생이 읽어도 한 번에 머릿속에 그림이 그려지고 이해될 만큼 쉽고 구체적인 비유와 현장 상황으로 풀어서 원고를 작성하라. "
        "'실패를 막는다', '실전 기준', '비규격', '선도' 같은 추상적이고 뜬구름 잡는 말 대신, "
        "'고기가 바람에 말라서 까맣게 변해 못 팔게 되는 일', '똑같은 크기 냉장고를 백만 원 더 비싸게 주고 사는 일', "
        "'한여름에 고장 나서 몇백만 원어치 고기를 다 버리는 일'처럼 누구나 바로 알아듣는 쉬운 말로 풀어서 설명하라. "
        "요청된 JSON 스키마에 맞는 구조화 출력만 즉시 반환하라."
    )
    models_to_try = [model]
    if model != FALLBACK_SCRIPT_MODEL:
        models_to_try.append(FALLBACK_SCRIPT_MODEL)

    flags = 0x08000000 if os.name == "nt" else 0
    last_err = ""
    for cur_model in models_to_try:
        cmd = [
            exe, "-p",
            "--output-format", "json",
            "--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":")),
            "--strict-mcp-config",
            "--model", cur_model,
            "--max-turns", "4",
            "--tools", "",
            "--append-system-prompt", sys_msg,
            "--settings", json.dumps({"env": {"CLAUDE_CODE_EFFORT_LEVEL": "high"}})
        ]
        r = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            cwd=str(C.ROOT), env=C.env(), creationflags=flags
        )
        if r.returncode == 0 and (r.stdout or "").strip():
            out = json.loads(r.stdout)
            if isinstance(out, dict) and isinstance(out.get("structured_output"), dict):
                return out["structured_output"]
            if isinstance(out, dict) and "result" in out:
                res = out["result"]
                return res if isinstance(res, dict) else json.loads(res)
            return out
        last_err = (r.stderr or r.stdout or "")[:200]
    raise RuntimeError(f"생성 실패, 로컬에서 다시 시도해 주세요 (Claude 호출 오류: {last_err})")


def _sanitize_dialogue_text(txt):
    """3-1 ⑤ & 3-2: 호칭 '대표님' 치환 및 줄표(—)·말줄임(…)·물결(~)·금지어 1차 정제."""
    s = str(txt or "").replace("사장님", "대표님").replace("여러분", "대표님")
    s = s.replace("—", ", ").replace("…", ".").replace("~", "에서 ")
    # 대표적 금지 연결어 정제
    for bw, rep in (("또한 ", "그리고 "), ("또한,", "그리고"), ("통해 ", "써서 "), ("다양한 ", "여러 "), ("함께 ", "같이 ")):
        s = s.replace(bw, rep)
    s = re.sub(r"([가-힣]+)(?:가|이) 아니라 ", r"\1 대신 ", s)
    s = re.sub(r"([가-힣]+)이 아닌 ", r"\1 대신 ", s)
    return re.sub(r"  +", " ", s).strip()


def _sanitize_heading_or_visual(txt):
    s = str(txt or "").replace("사장님", "대표님").replace("여러분", "대표님")
    return s.strip()


def _build_script_md(ep, chosen_title, thumb_v, sections, video_names, grounds=None, verify_questions=None):
    ep_up = ep.upper()
    for s in sections:
        s["heading"] = _sanitize_heading_or_visual(s.get("heading") or "")
        s["dialogue"] = _sanitize_dialogue_text(s.get("dialogue") or "")
        s["visuals"] = [_sanitize_heading_or_visual(v) for v in (s.get("visuals") or [])]

    total_chars = sum(len(str(s.get("dialogue") or "")) for s in sections)
    mins = round(total_chars / 6.9 / 60, 1)
    lines = [
        f"# {ep_up} 대본 — {chosen_title.split('ㅣ')[0].strip()}",
        "",
        f"- 상태: **컨펌 대기** ({C.now_ko()} 작성) — 제목·썸네일·대본을 순서대로 하나씩 컨펌받으면 제작",
        f"- 제목: {chosen_title}",
        f"- 썸네일: `thumbnail.jpg` (위 \"{thumb_v.get('quote_white','')}{thumb_v.get('quote_green','')}\" / 아래 \"{thumb_v.get('line1','')} · {thumb_v.get('line2','')}\")",
        f"- 길이: 대사 약 {total_chars:,}자 → 예상 약 {mins}분 (로직남 음성 실측 속도 초당 약 6.9자 + 장면 사이 쉼)",
        "- 흐름: 문제 공감 → 이 영상을 보면 얻는 것 → 해결 방법 → 구독 유도 → 내용 정리 → 마무리",
        "- 근거: 네이버 검색량, 유튜브 댓글 질문, 한성 블로그 및 웹서치 사실 조사(`research/소비자질문_인기영상분석.md`, `research/facts_showcase.md`)",
        "- 목소리: HeyGen '이준형 4 세로' 복제 음성(로직남)",
        f"- 소재: {', '.join(video_names) if video_names else '드라이브 정육쇼케이스 영상 소재'}",
        "- 화면 방식: 레퍼런스(종이 질감 배경 + 실사 사진 스티커 + 찢은 종이 + 손글씨 동그라미 + 가운데 자막)",
        "",
        "---",
        ""
    ]
    for s in sections:
        h = str(s.get("heading") or "").lstrip("# ").strip()
        lines.append(f"## {h}")
        lines.append("**대사**")
        lines.append(str(s.get("dialogue") or "").strip())
        lines.append("")
        lines.append("**화면**")
        for v in (s.get("visuals") or []):
            lines.append(f"- {str(v).strip()}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 근거 (한성쇼케이스 자체 글 및 사실 조사)")
    for g in (grounds or ["한성쇼케이스 블로그 및 확인된 사실표(`research/facts_showcase.md`) 기준"]):
        lines.append(f"- {_sanitize_heading_or_visual(g)}")
    lines.append("")
    lines.append("## 확인이 필요한 사실 (영상 제작 전에 답 주시면 반영)")
    for idx, q in enumerate(verify_questions or ["영상 속 모델의 정확한 제품명 및 세부 사양 확인 부탁드립니다."], 1):
        clean_q = re.sub(r"^\d+\.\s*", "", _sanitize_heading_or_visual(q))
        lines.append(f"{idx}. {clean_q}")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def _build_generation_prompt(ep, keyword, notes, vnames, research_brief):
    ep_num = re.sub(r"\D", "", ep) or "02"
    skill_instructions = SK.build_skill_prompt_block(
        ["title_hook", "thumbnail", "script", "audit"],
        include_raw_excerpts=True,
    )
    return f"""너는 한성쇼케이스(김포 공장, 정육·반찬·카페·꽃집 쇼케이스 제조사)의 정보 유튜브 채널 '쇼케이스 클래스' 총괄 기획자다.
아래에 탑재된 **클로드 코드(Claude Code) 마케팅 스킬 47종 핵심 프레임워크(CHAIN · CLICK · TEACH · SCENE · STYLE · FACTS · INDEX)**와 사전 조사 보고서(소비자 질문, 네이버 검색량, 인기 영상 역설계, 웹서치 심층 사실, 확인된 사실표, EP01 v4 기준 대본), 그리고 촬영 영상 소재를 바탕으로 **{ep.upper()} 회차 묶음(제목 후보 5개 + 지식인사이드 규격 썸네일 시안 3종 + 6분 이상 분량의 100% 정보성 6단 대본 + 근거 및 확인 필요 사실)**을 작성하라.

{skill_instructions}

[입력 정보]
- 회차: {ep.upper()} (쇼케이스 클래스 EP.{ep_num})
- 핵심 키워드 / 주제: {keyword}
- 대표님이 전달하고자 하는 핵심 메모(방향성): {notes or '(소비자 질문 조사 및 사실표 기준)'}
- 선택한 실사 촬영 영상 소재: {', '.join(vnames) if vnames else '드라이브 정육쇼케이스 실물 촬영본'}

[가장 중요한 원고 작성 원칙 1 — 초등학생이 읽어도 한 번에 머릿속에 그림이 그려지는 쉬운 말로 쓸 것!]
- **'실패를 막는다', '실전 기준', '비규격 주문제작', '대면 판매', '선도 유지', '고정비', '결로', '색온도' 같은 추상적이거나 어려운 전문용어를 설명 없이 던지지 마라!**
- "실패를 막는다"가 대체 무슨 실패를 막는다는 건지 초등학생도 바로 알 수 있게 구체적인 상황으로 말해라:
  · 예: "아침에 썰어 놓은 고기가 오후에 바짝 말라 까맣게 변해서 못 팔게 되는 일", "똑같은 크기 냉장고인데 백만 원씩 더 비싸게 주고 사는 일", "한여름에 냉장고가 멈췄는데 고쳐 주는 사람이 안 와서 안에 든 몇백만 원어치 고기를 다 버리는 일"
- 모든 기술 용어는 일상 비유로 쉽게 풀어라:
  · 직냉식 vs 간냉식: "직냉식은 냉장고 벽과 바닥이 얼음장처럼 직접 차가워지는 방식이라 안에서 바람이 안 붑니다. 그래서 랩 안 씌운 생고기를 그냥 접시에 담아 놔도 안 마르고 촉촉해요. 대신 벽에 하얀 살얼음이 끼니까 살얼음을 혼자 녹여 주는 기능(자동 제상)만 확인하시면 됩니다. 반대로 간냉식은 안에서 찬 바람이 솔솔 부는 방식이라 살얼음은 안 끼지만, 바람을 계속 맞으니까 랩 안 씌운 생고기는 두세 시간만 지나도 겉이 바짝 말라 버립니다."
  · 기성 사이즈: "옷도 내 몸에 맞춰 양복점에서 따로 지어 입으면 비싸고, 이미 만들어져 나온 기성복을 사면 훨씬 싸잖아요. 정육점 냉장고도 공장에서 철판이랑 유리를 미리 맞춰 놓는 기본 크기(4자 1200, 5자 1500, 6자 1800, 8자 2400)가 있습니다."

[가장 중요한 원고 작성 원칙 2 — 절대 메모를 그대로 복붙하지 말 것!]
- 위에 적힌 '핵심 메모'는 대표님이 영상에 담고 싶은 핵심 골자를 거칠게 적어 둔 메모다.
- **절대로** 대사 안에 `"오늘 요청하신 '...' 내용을 중심으로"` 라거나 `"첫 번째 기준은 '...'입니다"` 처럼 메모 원문을 따옴표에 넣어 그대로 읽는 엉터리 템플릿 문장을 쓰지 마라!
- 반드시 방송 작가가 원고를 쓰듯, 대표님이 적어 주신 메모의 각 항목을 완전히 소화해서 **실제 카메라 앞에서 매장 대표님과 눈을 맞추고 이야기하듯 쉽고 자연스러운 구어체 방송 원고(대본)**로 풀어서 써라.

[필수 규칙 — PIPELINE.md 및 인수인계서 2-4 / 3-1 기준 (절대 준수)]
1. **깊이 있는 사실 기반 정보 전달 (`content-research-and-sourcing` FACTS + 홈페이지·블로그 + 웹서치 심층 사실 결합)**:
   - 한성쇼케이스 홈페이지·블로그에서 확인된 수치(`research/facts_showcase.md`)를 기본 축으로 삼되, 거기에만 갇히지 않고 사전 조사된 웹서치 기술 사실·소비자 댓글 질문·인기 영상 분석을 결합하여 대표님께 실제로 도움이 되는 **깊이 있는 원리와 비교 기준**을 전달한다.
   - 단, 확인되지 않은 수치("절반 이상", "수명 2배" 등 근거 없는 숫자)나 지어낸 경험담은 절대 쓰지 마라. 확인이 필요한 모델명·사양·가격 표현은 `verify_questions` 배열("확인이 필요한 사실")에 적어 대표님께 여쭤본다.
   - 사용한 사실의 출처와 기준은 `grounds` 배열("근거")에 3개 이상 명확히 적는다.

2. **시청자 호칭은 무조건 '대표님' (`brand-profile` / `voice-builder`)**:
   - 대사·자막·화면 설명·썸네일 어디에서도 '사장님'이나 '여러분'을 절대 쓰지 말고 **'대표님'**으로만 부른다.

3. **100% 정보성 원칙 & 구매 정보 편에 사용 요령 혼입 절대 금지**:
   - 상담 전화번호(`031-986-2458`), 고객센터 안내, "맞춤 제작", "견적 문의", "방문 상담", "연락 주세요" 같은 판매·영업 문구를 대사나 **화면** 어디에도 넣지 않는다.
   - **구매 정보 편에 사용·관리·설치 요령(온도 유지 요령, 냉기 순환 길, 라지에이터 청소, 설치 바닥 수평·배수 호스·전원 콘센트 요령)을 절대 넣지 마라.** 오직 소비자가 쇼케이스를 고르고 견적서를 볼 때 실제로 궁금해하는 선택 기준만 다룬다.

4. **제목 후보 5개 (`title_candidates` — `youtube-long-form` CHAIN + `hook-writer` + `youtube-publishing-and-metadata` INDEX)**:
   - 유튜브 '지식인사이드' 제목 형식을 그대로 따른다:
     `핵심 문장('숫자'를 작은따옴표 ' '로 강조)ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)`
   - 확정 예시: `정육 쇼케이스 사기 전에 꼭 확인해야 할 '7가지'ㅣ쇼케이스 클래스 EP.01 (한성쇼케이스 김포 공장)`
   - 앞 40자 안에 핵심 키워드를 배치하고, 서로 다른 5가지 훅 메커니즘(① 손실 회피/비용 절감, ② 호기심 격차, ③ 구체적 숫자·기준, ④ 통념 반박/실수 방지, ⑤ 현장 자가진단)을 적용해 5개를 제시한 뒤 가장 클릭률이 높은 번호(0~4)를 `chosen_title_index`로 지정하라.

5. **지식인사이드 규격 1280x720 썸네일 시안 3종 (`thumb_variants` — `thumbnail-design` CLICK 프레임워크)**:
   - 제목과 썸네일은 하나의 세트(썸네일은 보여주고 Show, 제목은 설명 Tell — 제목 문구 단순 복붙 금지).
   - `label`: 왼쪽 위 짧은 꼬리표 2~3글자 (예: `제조사`) — 위 따옴표 문구와 절대 겹치지 않게 짧게 쓴다.
   - `quote_white` + `quote_green`: 맨 위 따옴표 문구 앞부분(흰색, 6자 이내) + 핵심 강조 뒷부분(초록색, 5자 이내). 합쳐서 11자 이내. (예: `"가격만 보면 "` + `"후회합니다"`)
   - `line1`: 아래 첫째 줄 초록색 큰 글씨 (10자 이내, 예: `정육 쇼케이스 사기 전`)
   - `line2`: 아래 둘째 줄 가장 큰 결론/숫자 글씨 (10자 이내, 작은따옴표 강조 포함, 예: `꼭 봐야 할 '7가지'`)
   - `line2_color`: `"MINT"`, `"GOLD"`, `"RED"` 중 선택. A안(손실 회피·경고형), B안(실전 비교·체크리스트형), C안(현장 기준·직설형) 3가지 서로 다른 각도로 구성. ("전기세 폭탄", "절대 놓치면 안 될" 같은 과장 문구 금지)

6. **대본 6단 흐름 및 2단 AV 스토리보드 (`sections` — `educational-content-and-how-to` TEACH + `scripting-and-storyboarding` SCENE, 전체 대사 합계 반드시 2,800~3,200자 — 6분 45초~8분 분량)**:
   - ① 첫 섹션 (`heading`: `1. 문제 공감`):
     · 아래 사전 조사 보고서의 `episodes/ep01/script.md` 1번 구간 문체를 기준으로 삼는다.
     · '꾸덕하게', '슬금슬금' 같은 꾸민 묘사는 절대 쓰지 말고, 현장에서 실제로 겪는 문제(예: 정육점 한우·삼겹살 오후 갈변, 비규격 제작비 낭비 등)를 담백하고 구체적으로 짚는다.
   - ② 두 번째 섹션 (`heading`: `2. 이 영상을 보면 얻는 것`):
     · 첫 20초 안에 구체적인 후회나 가격 차이 궁금증 하나를 던져 끝까지 보게 만든다 (`youtube-long-form` 30초 Hook 약속 이행).
     · 약속은 한두 문장으로 짧게 하고 반드시 **"바로 시작하겠습니다."** 로 끝낸다.
   - ③ 본론 해결 방법 섹션들 (`heading`: `3. ① ...`, `4. ② ...`, ... 5~7개 섹션):
     · 소비자가 실제로 궁금해하는 선택 기준만 다룬다.
     · 각 항목은 반드시 **'두 종류로 나뉜다 → 왜 그런 차이가 생기나(원리·사실) → 어떤 가게면 어느 쪽을 골라야 하나'**로 명확히 결론짓고, 선택한 실물 영상(`{', '.join(vnames[:6])}`) 장면과 연결해 손으로 짚어 주듯 설명한다.
   - ④ 끝에서 3번째 섹션 (`heading`: `구독 유도` 포함, 예: `10. 구독 유도`):
     · 해결 방법 바로 다음, 내용 정리 앞에 배치. 구독 요청 + 댓글로 대표님 가게 상황(파는 품목·매장 크기 등)을 적어 달라고 요청 → **"그럼 오늘 내용, 한 번에 정리해 볼게요."** 로 연결.
   - ⑤ 끝에서 2번째 섹션 (`heading`: `내용 정리` 포함, 예: `11. 내용 정리`):
     · "하나, ... 둘, ... 셋, ..." 체크리스트 한 문단으로 핵심 요약 (`educational-content-and-how-to` 저장/공유 유도 플래시카드 요약).
   - ⑥ 마지막 섹션 (`heading`: `마무리` 포함, 예: `12. 마무리`):
     · 짧은 인사 두세 문장 ("끝까지 봐 주셔서 감사합니다. 다음 영상에서 뵙겠습니다.").

7. **문체 및 AI티 빼기 (`writing-style-and-tone` STYLE 프레임워크 & `style_check.py` 기준 엄격 적용)**:
   - 옆 사람에게 말하듯 자연스러운 대화체("~거든요", "~잖아요", "보셔야 돼요")를 쓰고, 문장 끝맺음과 길이를 다양하게 섞는다 (Burstiness & Read-aloud 테스트).
   - 금지어 절대 사용 금지: `또한, 통해, 다양한, 여러분, 함께, 놓치지 마세요, 하는 것이 중요, 효율적으로, 효율적인, 활용하여, 활용해, 혁신, 게임체인저, 손쉽게, 간편하게, 놀라운, 강력한, 최적화, 극대화, 시너지, 솔루션, 지금 바로, 꿀팁, 단숨에, 완벽, 마법, 결론적으로, 더불어, 뿐만 아니라, 기반으로, 에 대해, 제공합니다, 도와줍니다, 경험을, 여정, 시대, 살펴볼게요, 알아볼게요, 소개할게요, 주목, 체크해 보세요, 대박, 핵심만 쏙, 생산성, 활용법, 혁명, 필수템, 최고의, 똑똑하게, 스마트하게, 한 단계, 레벨업, 이것만 지켜도`
   - "A가 아니라 B" / "A이 아닌 B" 대조 구문(정규식 `(가|이) 아니라 |이 아닌 `) 절대 사용 금지.
   - 대사 안에 줄표(`—`), 말줄임(`…`), 물결(`~`) 절대 사용 금지.

---
[사전 조사 보고서 및 기준 대본]
{research_brief}
"""


def _auto_verify_and_repair_script(ep, max_retries=2):
    """3-1 ⑤: 생성 직후 3-2 규칙 검사를 돌리고, 위반된 섹션이나 길이 미달/초과가 있으면 해당 섹션만 최대 2회 다시 쓴다."""
    for attempt in range(max_retries):
        violating = R.find_violating_sections(ep)
        for sec_idx, issues in violating:
            fix_inst = (
                f"다음 규칙 위반을 모두 제거하여 이 섹션만 다시 작성하라 ({'; '.join(issues)}). "
                f"호칭은 '대표님'만 쓰고, 금지어(또한·통해·다양한·여러분·함께 등), 대조문('~가 아니라'), 줄표(—)·말줄임(…)·물결(~), "
                f"판매/전화 안내, 사용/청소/설치 요령을 절대 넣지 마라."
            )
            try:
                partial_rewrite_section(ep, sec_idx, fix_inst)
            except Exception:
                pass

        # 대사 전체 글자 수(2,800~3,200자) 점검 및 보정
        md = E.read_script(ep)
        chars = E.dialogue_chars(md)
        if 2800 <= chars <= 3200 and not R.find_violating_sections(ep):
            break

        main_body = R._script_main_body(md)
        blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
        if len(blocks) >= 5:
            if chars < 2800:
                need = 2950 - chars
                # 본론 해결 방법 섹션(인덱스 2~4)에 사실 기반 비교 설명을 보강
                target_idx = 2 + (attempt % min(3, len(blocks) - 4))
                inst = (
                    f"전체 대본 분량이 2,800자 기준에 약 {need}자 부족합니다. "
                    f"이 본론 섹션의 대사에 확인된 사실표 기준의 구체적인 매장 비교 사례와 견적서 확인 포인트를 약 {need}자 더 깊이 있게 보강하세요. "
                    f"(금지어·줄표·물결·대조문·사용요령 절대 금지)"
                )
                try:
                    partial_rewrite_section(ep, target_idx, inst)
                except Exception:
                    pass
            elif chars > 3200:
                excess = chars - 3080
                # 가장 긴 본론 섹션을 간결하게 축약
                lens = [(len(R._extract_dialogue_only(b)), i) for i, b in enumerate(blocks[2:-3], 2)]
                if lens:
                    _, longest_idx = max(lens)
                    inst = (
                        f"전체 대본 분량이 3,200자 상한을 약 {excess}자 초과했습니다. "
                        f"핵심 비교 기준('두 종류 → 어떤 가게면 어느 쪽')은 그대로 유지하면서 군더더기 문장을 줄여 이 섹션의 대사를 약 {excess}자 줄이세요."
                    )
                    try:
                        partial_rewrite_section(ep, longest_idx, inst)
                    except Exception:
                        pass

    return R.check_episode_rules(ep)


def _generate_episode_worker(ep, keyword, notes, video_paths):
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)
    try:
        # 3-1 ④: Claude CLI를 호출할 수 없는 환경(Vercel 등)에서는 예비 대본을 만들지 않고 즉시 실패로 멈춘다.
        if os.environ.get("VERCEL") or not R.find_claude_exe():
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (서버리스 환경에서는 예비 대본을 생성하지 않습니다).")

        meta["gen_state"] = "running"
        meta["gen_msg"] = "1/4단계: 소비자 질문 조사(네이버 검색량 · 유튜브 인기 영상/댓글 · 웹서치 심층 사실 · 사실표) 진행 중..."
        save_meta(ep, meta)

        research_brief = RS.build_research_context(ep, keyword, notes)

        meta["gen_msg"] = "2/4단계: 선택한 현장 촬영 영상에서 HDR→SDR 대표 스틸 추출 중..."
        save_meta(ep, meta)
        extract_sdr_stills_from_videos(ep, video_paths)
        vnames = [Path(p).name for p in video_paths]

        meta["gen_msg"] = f"3/4단계: 사전 조사 결과와 사실표를 바탕으로 제목 후보 5개 · 썸네일 3종 · 6단 심층 대본(2,800~3,200자) 작성 중..."
        save_meta(ep, meta)

        prompt = _build_generation_prompt(ep, keyword, notes, vnames, research_brief)
        pkg = _call_claude_structured(prompt, GEN_SCHEMA, model=DEFAULT_SCRIPT_MODEL, timeout=420)

        ep_num = re.sub(r"\D", "", ep) or "02"
        cands = [_sanitize_heading_or_visual(c) for c in (pkg.get("title_candidates") or []) if str(c).strip()]
        if not cands:
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (제목 후보가 생성되지 않았습니다).")
        cidx = int(pkg.get("chosen_title_index") or 0)
        if not (0 <= cidx < len(cands)):
            cidx = 0
        chosen_title = cands[cidx]

        t_vars = pkg.get("thumb_variants") or []
        if len(t_vars) < 3:
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (썸네일 시안 3종이 생성되지 않았습니다).")
        for i, tv in enumerate(t_vars[:3]):
            tv["id"] = ("A", "B", "C")[i]
            for k in ("label", "quote_white", "quote_green", "line1", "line2"):
                tv[k] = _sanitize_heading_or_visual(tv.get(k) or "")

        secs = pkg.get("sections") or []
        grounds = pkg.get("grounds") or []
        verify_qs = pkg.get("verify_questions") or []

        script_txt = _build_script_md(ep, chosen_title, t_vars[0], secs, vnames, grounds=grounds, verify_questions=verify_qs)
        C.atomic_write_text(E.script_path(ep), script_txt)

        meta.update({
            "keyword": keyword,
            "notes": notes,
            "source_videos": [str(Path(p)) for p in video_paths],
            "title_candidates": cands,
            "chosen_title": chosen_title,
            "thumb_variants": t_vars[:3],
            "chosen_thumb": "A",
            "confirm": {"title": False, "thumb": False, "script": False},
            "applied_marketing_skills": {
                fk: SK.FEATURE_SKILL_MAP[fk]["skills"] for fk in ("research", "title_hook", "thumbnail", "script", "audit")
            },
            "youtube_metadata": SK.build_youtube_metadata_from_skills(
                ep, chosen_title, keyword,
                [{"title": s.get("heading", ""), "speech": s.get("dialogue", "")} for s in secs]
            ),
            "gen_state": "running",
            "gen_msg": "4/4단계: 클로드 코드 마케팅 스킬(content-audit · brand-review · thumbnail-design CLICK) 기반 품질 규칙 자동 검사 및 썸네일 3종 렌더링 중...",
        })
        save_meta(ep, meta)

        render_all_thumb_variants(ep)
        rule_results = _auto_verify_and_repair_script(ep, max_retries=2)
        warnings = [f"[{r['id']}] {r['title']}: {r['detail']}" for r in rule_results if not r["ok"]]

        if not os.environ.get("VERCEL"):
            try:
                subprocess.run(
                    [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                    cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=25
                )
            except Exception:
                pass

        meta["rule_warnings"] = warnings
        meta["gen_state"] = "done"
        if warnings:
            meta["gen_msg"] = "생성 완료 (확인 필요한 규칙 항목: " + " / ".join(warnings) + ")"
        else:
            meta["gen_msg"] = "사전 조사 · 제목 5안 · 썸네일 3종 · 대본(2,800~3,200자) 생성 및 품질 규칙 5개 전체 통과 완료!"
        save_meta(ep, meta)
    except Exception as e:
        meta["gen_state"] = "error"
        meta["gen_msg"] = str(e)[:260] if "생성 실패" in str(e) else f"생성 실패, 로컬에서 다시 시도: {str(e)[:220]}"
        save_meta(ep, meta)


def create_episode_from_video_and_keyword(keyword, notes="", uploaded_files=None, selected_drive_files=None):
    """3-1 ④ & 3-5: 잠금으로 새 회차 번호를 선점하고 Claude 기반 정식 조사+생성 파이프라인을 실행한다.
    Claude CLI를 쓸 수 없는 환경(Vercel 등)에서는 예비 대본을 만들지 않고 즉시 오류를 반환한다."""
    keyword = str(keyword or "").strip()
    if not keyword:
        raise ValueError("키워드 또는 영상 주제를 입력해 주세요.")
    if os.environ.get("VERCEL") or not R.find_claude_exe():
        raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (Vercel 서버리스에서는 예비 대본을 만들지 않습니다. 로컬 프로그램 http://127.0.0.1:47870/hansung 에서 생성해 주세요).")

    ep = reserve_next_ep_dir()
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)

    video_paths = []
    for p in (uploaded_files or []):
        if Path(p).exists():
            video_paths.append(str(p))
    for rel in (selected_drive_files or []):
        rel_clean = str(rel).strip().lstrip("/\\")
        if not rel_clean:
            continue
        fp = (C.SOURCE / rel_clean).resolve()
        if fp.is_file():
            video_paths.append(str(fp))
    if not video_paths:
        drv_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")))
        video_paths = [str(p) for p in drv_movs[:6]]

    init_md = (
        f"# {ep.upper()} 대본 — {keyword}\n\n"
        f"- 상태: **기획 생성 중** ({C.now_ko()}) — 소비자 질문 조사 및 사실 기반 대본 작성 중\n"
        f"- 제목: {keyword}ㅣ쇼케이스 클래스 EP.{re.sub(r'\\D', '', ep) or '02'} (한성쇼케이스 김포 공장)\n\n---\n\n"
        f"## 1. 문제 공감\n**대사**\n사전 조사(네이버 검색량·유튜브 댓글·웹서치 심층 사실·확인된 사실표)를 바탕으로 대본을 작성하고 있습니다.\n\n**화면**\n- 실물 촬영 장면\n\n---\n\n## 근거\n- 조사 중\n\n## 확인이 필요한 사실\n1. 조사 중\n"
    )
    C.atomic_write_text(E.script_path(ep), init_md)

    meta = {
        "ep": ep,
        "keyword": keyword,
        "notes": notes,
        "source_videos": video_paths,
        "gen_state": "running",
        "gen_msg": f"소비자 질문 조사(검색량·인기 영상·웹서치 사실) 및 제목·썸네일·대본 생성을 시작합니다...",
        "auto_edit_on_confirm": False,
        "confirm": {"title": False, "thumb": False, "script": False},
        "title_candidates": [],
        "chosen_title": f"{keyword}ㅣ쇼케이스 클래스 EP.{re.sub(r'\\D', '', ep) or '02'} (한성쇼케이스 김포 공장)",
        "chosen_thumb": "A",
        "thumb_variants": [],
        "rule_warnings": [],
    }
    save_meta(ep, meta)
    threading.Thread(target=_generate_episode_worker, args=(ep, keyword, notes, video_paths), daemon=True).start()
    return ep


def ensure_episode_exists(ep, keyword="", notes="", selected_drive_files=None):
    """존재하는 회차인지 확인한다 (지어낸 예비 회차를 임의로 생성하지 않음)."""
    return C.valid_ep(ep) and E.script_path(ep).exists()


def update_episode_title(ep, new_title):
    """script.md 의 '- 제목:' 한 줄과 meta.json 의 chosen_title 을 함께 갱신한다."""
    new_title = _sanitize_heading_or_visual(str(new_title or "").strip())
    if not new_title:
        raise ValueError("제목을 입력해 주세요.")
    p = E.script_path(ep)
    raw = p.read_bytes().decode("utf-8")
    m = E.TITLE_RE.search(raw)
    if m:
        txt = raw[:m.start()] + f"- 제목: {new_title}" + raw[m.end():]
        C.atomic_write_text(p, txt)
    meta = get_meta(ep)
    meta["chosen_title"] = new_title
    if new_title not in (meta.get("title_candidates") or []):
        meta.setdefault("title_candidates", []).insert(0, new_title)
    save_meta(ep, meta)


def partial_rewrite_section(ep, section_idx, instruction, direct_text=""):
    """feedback-partial-fix 규칙: 대본 전체를 다시 쓰지 않고 지정한 섹션(## 소제목 블록) 하나만 수정한다."""
    p = E.script_path(ep)
    raw = p.read_text(encoding="utf-8")
    if "\n---" not in raw:
        raise ValueError("script.md 에서 본문 구분선(---)을 찾지 못했습니다.")
    head, rest = raw.split("\n---", 1)
    tail = ""
    if "\n---\n" in rest:
        body, tail_part = rest.split("\n---\n", 1)
        tail = "\n---\n" + tail_part
    else:
        m = re.search(r"(?m)^##\s*근거", rest)
        if m:
            body = rest[:m.start()]
            tail = "\n---\n\n" + rest[m.start():]
        else:
            body = rest

    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    blocks = [b for b in blocks if b.strip()]
    idx = int(section_idx)
    if not (0 <= idx < len(blocks)):
        raise ValueError("올바른 섹션 번호가 아닙니다.")

    target_blk = blocks[idx]
    first_line = target_blk.splitlines()[0] if target_blk.splitlines() else f"## {idx+1}. 대본"
    scr_part = ""
    if "**화면**" in target_blk:
        scr_part = "\n\n**화면**\n" + target_blk.split("**화면**", 1)[1].strip()

    if direct_text and direct_text.strip():
        clean_say = _sanitize_dialogue_text(direct_text.strip())
        new_blk = f"{first_line}\n**대사**\n{clean_say}{scr_part}"
    else:
        schema = {
            "type": "object",
            "properties": {"section_markdown": {"type": "string"}},
            "required": ["section_markdown"]
        }
        partial_skill_block = SK.build_skill_prompt_block(["partial_rewrite", "script"], include_raw_excerpts=False)
        prompt = (
            f"아래는 한성쇼케이스 유튜브 대본({ep.upper()}) 중 {idx+1}번째 섹션 하나다.\n"
            f"탑재된 클로드 코드 마케팅 스킬(writing-style-and-tone STYLE · educational-content-and-how-to TEACH · scripting-and-storyboarding SCENE · brand-review)과 대표님의 부분 수정 지시에 맞게 **이 섹션만** 수정하여 동일한 마크다운 형식(`## 소제목` -> `**대사**` -> `**화면**`)으로 반환하라.\n"
            f"- **초등학생이 읽어도 한 번에 머릿속에 그림이 그려지고 이해될 만큼 쉬운 말과 일상 비유로 써라.** ('실패를 막는다', '실전 기준', '비규격', '선도' 같은 추상어 대신 '고기가 말라서 못 팔게 되는 일', '냉장고 값을 백만 원 더 내는 일'처럼 구체적으로 설명할 것)\n"
            f"- 호칭은 무조건 '대표님'('사장님'·'여러분' 금지).\n"
            f"- 100% 정보성 유지(전화번호·판매 유도 금지, 구매 정보 편에 청소·설치·온도유지 사용 요령 금지).\n"
            f"- 금지어(또한·통해·다양한·함께·놓치지 마세요 등), 대조문('~가 아니라'), 줄표(—)·말줄임(…)·물결(~) 절대 금지.\n"
            f"- 확인된 사실만 쓰고 임의의 수치를 지어내지 마라.\n\n"
            f"{partial_skill_block}\n\n"
            f"[부분 수정 지시]\n{instruction}\n\n"
            f"[현재 섹션 원문]\n{target_blk}\n"
        )
        res = _call_claude_structured(prompt, schema, model=DEFAULT_SCRIPT_MODEL, timeout=240)
        new_blk = str(res.get("section_markdown") or "").strip()
        if not new_blk.startswith("## "):
            new_blk = first_line + "\n" + new_blk
        # 대사 부분 정제
        if "**대사**" in new_blk:
            h_part, after_say = new_blk.split("**대사**", 1)
            if "**화면**" in after_say:
                say_body, scr_body = after_say.split("**화면**", 1)
                new_blk = f"{h_part.strip()}\n**대사**\n{_sanitize_dialogue_text(say_body)}\n\n**화면**\n{_sanitize_heading_or_visual(scr_body)}"
            else:
                new_blk = f"{h_part.strip()}\n**대사**\n{_sanitize_dialogue_text(after_say)}{scr_part}"

    blocks[idx] = new_blk.strip() + "\n\n"
    new_full = head.rstrip() + "\n\n---\n\n" + "\n\n".join(b.strip() for b in blocks) + "\n\n" + tail.lstrip()
    C.atomic_write_text(p, new_full.rstrip() + "\n")
    E.add_feedback(ep, f"대본 {idx+1}번 파트 부분 수정 완료", instruction or "직접 수정")

    # 해당 파트만 재작업되었으므로 다른 파트의 컨펌 상태는 그대로 유지하고 이 파트의 피드백 기록만 갱신
    meta = get_meta(ep)
    sec_fb = meta.setdefault("section_feedbacks", {})
    if instruction and not direct_text:
        sec_fb[str(idx)] = {"instruction": instruction, "updated_at": C.now_ko()}
    elif direct_text:
        sec_fb[str(idx)] = {"instruction": "글자 직접 수정 반영됨", "updated_at": C.now_ko()}
    sec_cfm = meta.setdefault("section_confirms", {})
    sec_cfm[str(idx)] = False
    save_meta(ep, meta)

    if not os.environ.get("VERCEL"):
        try:
            subprocess.run(
                [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=20
            )
        except Exception:
            pass
    return new_blk


def export_final_bundle_to_desktop(ep, open_browser=True):
    """3-5: 컨펌요청_epNN.html 과 script.md 를 바탕화면\\EPNN_최종본_제목썸네일대본.html 및 EPNN_최종본_대본.md 로 복사하고 브라우저로 연다."""
    if not C.valid_ep(ep):
        raise ValueError(f"존재하지 않는 회차입니다: {ep}")
    ed = C.ep_dir(ep)
    if not os.environ.get("VERCEL"):
        subprocess.run(
            [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
            cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=25
        )
    report_p = ed / f"컨펌요청_{ep}.html"
    script_p = E.script_path(ep)

    desk = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    target_dir = desk if desk.exists() else ed
    ep_up = ep.upper()
    dst_html = target_dir / f"{ep_up}_최종본_제목썸네일대본.html"
    dst_md = target_dir / f"{ep_up}_최종본_대본.md"

    if report_p.exists():
        shutil.copy2(str(report_p), str(dst_html))
    if script_p.exists():
        shutil.copy2(str(script_p), str(dst_md))

    if open_browser and dst_html.exists() and not os.environ.get("VERCEL"):
        try:
            chrome_p = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
            if chrome_p.exists():
                subprocess.Popen([str(chrome_p), "--new-window", str(dst_html)])
            else:
                webbrowser.open(dst_html.as_uri(), new=1)
        except Exception:
            pass
    return dst_html, dst_md
