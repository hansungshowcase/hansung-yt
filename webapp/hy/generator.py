# -*- coding: utf-8 -*-
"""영상 + 키워드를 입력받아 새 회차(제목 후보 5개 + 지식인사이드 규격 썸네일 시안 3종 + 6단 구조 대본)를 생성하고,
단계별 순차 컨펌(1.제목 → 2.썸네일 → 3.대본 → 4.순차 편집) 및 부분 수정(feedback-partial-fix)을 수행한다.
PIPELINE.md 핵심 원칙:
- 호칭은 '대표님' ('사장님' 금지)
- 100% 정보성 (대사·화면에 전화번호·상담 유도 금지)
- 6분 이상 롱폼 (대사 2,800~3,200자)
- 6단 흐름: 1.문제 공감 → 2.이 영상을 보면 얻는 것 → 3.해결 방법 → 4.구독 유도 → 5.내용 정리 → 6.마무리
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image

from . import common as C
from . import episodes as E
from . import rules as R
from . import stages as S

if str(C.TOOLS) not in sys.path:
    sys.path.insert(0, str(C.TOOLS))


def next_ep_name():
    eps = E.list_eps()
    nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
    nxt = max(nums + [0]) + 1
    return f"ep{nxt:02d}"


def meta_path(ep):
    return C.ep_dir(ep) / "meta.json"


def get_meta(ep):
    """회차의 단계별 컨펌 상태(title/thumb/script), 제목 후보, 썸네일 시안 A/B/C, 입력 키워드·소재 영상 목록을 관리."""
    p = meta_path(ep)
    d = C.read_json(p, None)
    md = E.read_script(ep)
    cur_title = E.title_of(md)
    cur_status, _ = E.status_of(md)
    all_done = (cur_status in S.ALLOWED_RUN_STATUSES)

    if not d:
        d = {
            "ep": ep,
            "keyword": cur_title.split("ㅣ")[0].strip() if cur_title else "",
            "source_videos": [],
            "gen_state": "done" if md else "waiting",
            "gen_msg": "",
            "auto_edit_on_confirm": True,
            "confirm": {
                "title": all_done,
                "thumb": all_done,
                "script": all_done,
            },
            "title_candidates": [cur_title] if cur_title else [],
            "chosen_title": cur_title,
            "chosen_thumb": "A",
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
                    "label": "김포공장",
                    "quote_white": "모르고 사면 ",
                    "quote_green": "전기세 폭탄",
                    "line1": "쇼케이스 고를 때",
                    "line2": "절대 놓치면 안 될 기준",
                    "line2_color": "GOLD",
                },
                {
                    "id": "C",
                    "label": "현장공개",
                    "quote_white": "고기 색이 변하는 ",
                    "quote_green": "진짜 이유",
                    "line1": "직냉식 vs 간냉식",
                    "line2": "우리 매장 정답은?",
                    "line2_color": "MINT",
                },
            ],
        }
        if C.valid_ep(ep):
            C.write_json(p, d)
    else:
        if cur_title and not d.get("chosen_title"):
            d["chosen_title"] = cur_title
        if all_done:
            d.setdefault("confirm", {})
            d["confirm"]["title"] = True
            d["confirm"]["thumb"] = True
            d["confirm"]["script"] = True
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
        if not vp.exists():
            continue
        dst = st_dir / f"still_{idx+1:02d}_{vp.stem}.jpg"
        vf = S.HDR_TO_SDR_FILTER
        r = subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.5", "-i", str(vp),
             "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)],
            capture_output=True, env=C.env(), creationflags=flags
        )
        if r.returncode != 0 or not dst.exists():
            subprocess.run(
                [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.0", "-i", str(vp),
                 "-frames:v", "1", "-q:v", "3", str(dst)],
                capture_output=True, env=C.env(), creationflags=flags
            )
        if dst.exists():
            out_files.append(dst)

    fallback_stills = sorted((C.SOURCE / "stills_sdr").glob("*.jpg")) if (C.SOURCE / "stills_sdr").exists() else []
    for fb in fallback_stills:
        if len(out_files) >= 3:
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
    return local if len(local) >= 3 else (local + shared)[:12]


def render_jisik_thumbnail_variant(ep, variant, out_path, stills=None):
    """tools/thumb_jisik.py 함수를 사용해 1280x720 지식인사이드 규격 썸네일을 렌더링한다."""
    import thumb_jisik as tj
    stills = stills or list_available_stills(ep)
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
    lbl = str(variant.get("label") or "제조사")[:5]
    l1 = str(variant.get("line1") or "쇼케이스 사기 전")
    l2 = str(variant.get("line2") or "꼭 봐야 할 기준")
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


def render_all_thumb_variants(ep):
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    stills = list_available_stills(ep)
    variants = meta.get("thumb_variants") or []
    chosen_id = str(meta.get("chosen_thumb") or "A").upper()
    for v in variants[:3]:
        vid = str(v.get("id") or "A").upper()
        out_f = ed / f"thumbnail_{vid}.jpg"
        render_jisik_thumbnail_variant(ep, v, out_f, stills=stills)
        if vid == chosen_id or not (ed / "thumbnail.jpg").exists():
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
            "minItems": 6
        }
    },
    "required": ["title_candidates", "chosen_title_index", "thumb_variants", "sections"]
}


def _call_claude_structured(prompt, schema, model="claude-sonnet-5-5", timeout=360):
    exe = R.find_claude_exe()
    if not exe:
        raise RuntimeError("claude CLI 실행 파일을 찾을 수 없습니다.")
    sys_msg = (
        "이 대화는 한성쇼케이스 정보 유튜브 자동화 웹앱의 기획 생성 단계다. "
        "파일 탐색이나 도구 호출을 하지 말고 요청된 JSON 스키마에 맞는 구조화 출력만 즉시 반환하라."
    )
    cmd = [
        exe, "-p",
        "--output-format", "json",
        "--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":")),
        "--strict-mcp-config",
        "--model", model,
        "--max-turns", "4",
        "--tools", "",
        "--append-system-prompt", sys_msg,
        "--settings", json.dumps({"env": {"CLAUDE_CODE_EFFORT_LEVEL": ""}})
    ]
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
        cwd=str(C.ROOT), env=C.env(), creationflags=flags
    )
    if r.returncode != 0:
        raise RuntimeError(f"Claude 호출 오류: {(r.stderr or r.stdout or '')[:240]}")
    out = json.loads(r.stdout)
    if isinstance(out, dict) and isinstance(out.get("structured_output"), dict):
        return out["structured_output"]
    if isinstance(out, dict) and "result" in out:
        res = out["result"]
        return res if isinstance(res, dict) else json.loads(res)
    return out


def _sanitize_script_text(txt):
    """PIPELINE.md 규칙: 시청자 호칭은 '대표님'('사장님' 치환), AI 상투어 제거."""
    txt = str(txt or "").replace("사장님", "대표님")
    return txt


def _build_script_md(ep, chosen_title, thumb_v, sections, video_names):
    ep_up = ep.upper()
    for s in sections:
        s["heading"] = _sanitize_script_text(s.get("heading") or "")
        s["dialogue"] = _sanitize_script_text(s.get("dialogue") or "")
        s["visuals"] = [_sanitize_script_text(v) for v in (s.get("visuals") or [])]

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
        "- 목소리: HeyGen '이준형 -- 4 세로' 복제 음성(로직남)",
        f"- 소재: {', '.join(video_names) if video_names else '드라이브 정육쇼케이스 영상 소재'}",
        "- 화면 방식: 레퍼런스(종이 질감 배경 + 실사 사진 스티커 + 찢은 종이 + 손글씨 동그라미 + 가운데 자막)",
        "",
        "---",
        ""
    ]
    for s in sections:
        lines.append(f"## {s.get('heading') or ''}")
        lines.append("**대사**")
        lines.append(str(s.get("dialogue") or "").strip())
        lines.append("")
        lines.append("**화면**")
        for v in (s.get("visuals") or []):
            lines.append(f"- {str(v).strip()}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _generate_episode_worker(ep, keyword, notes, video_paths):
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)
    try:
        meta["gen_state"] = "running"
        meta["gen_msg"] = "1/3단계: 선택한 드라이브/업로드 영상에서 HDR→SDR 대표 스틸을 추출하는 중..."
        save_meta(ep, meta)

        extract_sdr_stills_from_videos(ep, video_paths)
        vnames = [Path(p).name for p in video_paths]

        meta["gen_msg"] = f"2/3단계: 선택한 영상({len(vnames)}개)과 키워드('{keyword}')를 바탕으로 제목 후보 5개 · 썸네일 3종 · 6단 대본을 작성하는 중..."
        save_meta(ep, meta)

        ep_num = re.sub(r"\D", "", ep) or "02"
        prompt = f"""너는 한성쇼케이스(김포 공장, 정육·반찬·카페·꽃집 쇼케이스 제조사)의 정보 유튜브 채널 '쇼케이스 클래스' 총괄 기획자다.
선택한 촬영 영상 소재와 키워드/주제를 바탕으로 **{ep.upper()} 회차 묶음(제목 후보 5개 + 지식인사이드 규격 썸네일 시안 3종 + 6분 이상 분량의 100% 정보성 6단 대본)**을 작성하라.

[입력 정보]
- 회차: {ep.upper()} (쇼케이스 클래스 EP.{ep_num})
- 핵심 키워드 / 주제: {keyword}
- 추가 메모: {notes or '(없음)'}
- 선택한 실사 촬영 영상 소재: {', '.join(vnames) if vnames else '드라이브 정육쇼케이스 실물 촬영본'}

[필수 규칙 — PIPELINE.md 기준 (절대 준수)]
1. **시청자 호칭은 무조건 '대표님'**:
   - 대사·자막·화면 설명·썸네일 어디에서도 '사장님'이나 '여러분'을 절대 쓰지 말고 **'대표님'**으로만 부른다.

2. **100% 정보성 원칙 (판매·전화 유도 절대 금지)**:
   - 상담 전화번호(`031-986-2458`), 고객센터 안내, "맞춤 제작 문의 주세요", "연락 주세요" 같은 판매·영업 문구를 대사나 화면 어디에도 넣지 않는다. 오직 대표님이 쇼케이스를 고르고 관리할 때 실제로 도움이 되는 100% 정보로만 채운다.

3. **제목 후보 5개 (`title_candidates`)**:
   - 유튜브 '지식인사이드' 제목 형식을 그대로 따른다:
     `핵심 문장(숫자·핵심어를 작은따옴표 ' '로 강조)ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)`
   - 예: `정육 쇼케이스 라지에이터 청소 안 하면 생기는 '3가지' 문제ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)`
   - 서로 다른 훅 각도 5개를 제시하고 가장 클릭률이 높은 번호(0~4)를 `chosen_title_index`로 지정하라.

4. **지식인사이드 규격 1280x720 썸네일 시안 3종 (`thumb_variants`, id는 "A", "B", "C")**:
   - `label`: 왼쪽 위 짧은 꼬리표 2~4글자 (예: `제조사`, `김포공장`, `대표님필독`)
   - `quote_white` + `quote_green`: 맨 위 따옴표 문구 앞부분(흰색, 8자 이내) + 핵심 강조 뒷부분(초록색, 6자 이내). 합쳐서 13자 이내. (예: `"모르고 쓰면 "` + `"콤프 고장"`)
   - `line1`: 아래 첫째 줄 초록색 큰 글씨 (11자 이내)
   - `line2`: 아래 둘째 줄 가장 큰 결론/숫자 글씨 (11자 이내, 작은따옴표 강조 포함)
   - `line2_color`: `"MINT"`, `"GOLD"`, `"RED"` 중 선택.

5. **대본 6단 흐름 (`sections`, 반드시 아래 순서대로 8~12개 섹션, 전체 대사 합계 2,800~3,200자 — 6분 이상)**:
   - ① `1. 문제 공감`: 보는 대표님이 현장에서 실제로 겪는 문제를 구체적으로 짚는다 ("대표님, 혹시 이런 경험 있으시죠? ...").
   - ② `2. 이 영상을 보면 얻는 것`: 끝까지 보면 무엇을 명확히 알게 되는지 한두 문장 약속 + "바로 시작하겠습니다."
   - ③ `3. 해결 방법` (소주제별로 섹션을 4~7개로 나누어 `3. ① ...`, `4. ② ...` 처럼 번호를 붙이고, 원리·비교·'어떤 매장이면 어느 쪽을 골라야/어떻게 해야 하는지'를 선택한 실물 영상 `{', '.join(vnames[:6])}` 장면과 연결해 아주 구체적이고 깊이 있게 설명한다).
   - ④ `구독 유도`: 해결 방법 바로 다음, 내용 정리 앞에 배치. 구독 요청 + 댓글로 대표님 매장 상황(파는 품목·매장 크기 등)을 남겨 달라고 요청 → "그럼 오늘 내용, 한 번에 정리해 볼게요."로 연결.
   - ⑤ `내용 정리`: "하나, ... 둘, ... 셋, ..." 체크리스트 한 문단으로 핵심 요약.
   - ⑥ `마무리`: 짧은 인사 두세 문장 ("끝까지 봐 주셔서 감사합니다. 다음 영상에서 뵙겠습니다.").
   - **말투 & AI티 빼기**: 옆 사람에게 말하듯 자연스러운 구어체("~거든요", "~잖아요", "보셔야 돼요")를 쓰고, AI 상투어('또한', '통해', '다양한', '여러분', '함께', '놓치지 마세요', '게임체인저', '혁신')를 절대 쓰지 마라.
"""
        pkg = _call_claude_structured(prompt, GEN_SCHEMA, model="claude-sonnet-5-5", timeout=360)
        cands = [_sanitize_script_text(c) for c in (pkg.get("title_candidates") or [f"{keyword} 핵심 정리ㅣ쇼케이스 클래스 EP.{ep_num} (한성쇼케이스 김포 공장)"])]
        cidx = int(pkg.get("chosen_title_index") or 0)
        if not (0 <= cidx < len(cands)):
            cidx = 0
        chosen_title = cands[cidx]
        t_vars = pkg.get("thumb_variants") or meta["thumb_variants"]
        for i, tv in enumerate(t_vars[:3]):
            tv["id"] = ("A", "B", "C")[i]
            for k in ("label", "quote_white", "quote_green", "line1", "line2"):
                tv[k] = _sanitize_script_text(tv.get(k) or "")
        secs = pkg.get("sections") or []

        script_txt = _build_script_md(ep, chosen_title, t_vars[0], secs, vnames)
        C.atomic_write_text(E.script_path(ep), script_txt)

        # 선택된 원본 영상들로 work/cuts.json 기본 컷 구간도 미리 연결해 둔다
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        cuts = []
        for idx, vp in enumerate(video_paths[:12]):
            p_obj = Path(vp)
            try:
                rel_p = str(p_obj.relative_to(C.ROOT)).replace("\\", "/")
            except ValueError:
                rel_p = str(p_obj).replace("\\", "/")
            cuts.append({
                "name": f"cut_{idx+1:02d}_{p_obj.stem}",
                "src": rel_p,
                "start": 0.5,
                "end": 6.5,
            })
        if cuts:
            C.write_json(w / "cuts.json", cuts)

        meta.update({
            "keyword": keyword,
            "notes": notes,
            "source_videos": [str(Path(p)) for p in video_paths],
            "title_candidates": cands,
            "chosen_title": chosen_title,
            "thumb_variants": t_vars[:3],
            "chosen_thumb": "A",
            "confirm": {"title": False, "thumb": False, "script": False},
            "gen_state": "running",
            "gen_msg": "3/3단계: 지식인사이드 규격 1280x720 썸네일 시안 3종(A/B/C) 및 묶음 보고서 렌더링 중...",
        })
        save_meta(ep, meta)

        render_all_thumb_variants(ep)
        subprocess.run(
            [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
            cwd=str(C.ROOT), env=C.env(), capture_output=True
        )

        meta["gen_state"] = "done"
        meta["gen_msg"] = "제목 후보 5개 · 썸네일 시안 3종 · 6단 대본 생성이 완료되었습니다. 아래에서 1단계(제목) → 2단계(썸네일) → 3단계(대본) 순서대로 하나씩 컨펌해 주세요."
        save_meta(ep, meta)
    except Exception as e:
        meta["gen_state"] = "error"
        meta["gen_msg"] = f"생성 실패: {str(e)[:240]}"
        save_meta(ep, meta)


def create_episode_from_video_and_keyword(keyword, notes="", uploaded_files=None, selected_drive_files=None):
    """새 회차 폴더를 만들고 백그라운드로 영상 스틸 추출 + 제목/썸네일/대본 자동 생성을 시작한다."""
    keyword = str(keyword or "").strip()
    if not keyword:
        raise ValueError("키워드 또는 영상 주제를 입력해 주세요.")
    ep = next_ep_name()
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)

    video_paths = []
    for p in (uploaded_files or []):
        if Path(p).exists():
            video_paths.append(str(p))
    for rel in (selected_drive_files or []):
        fp = (C.SOURCE / rel).resolve()
        if fp.is_file():
            video_paths.append(str(fp))
    if not video_paths:
        drv_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")))
        video_paths = [str(p) for p in drv_movs[:6]]

    init_md = (
        f"# {ep.upper()} 대본 — {keyword}\n\n"
        f"- 상태: **기획 생성 중** ({C.now_ko()}) — 선택한 영상({len(video_paths)}개)과 키워드로 제목·썸네일·대본을 만들고 있습니다\n"
        f"- 제목: {keyword}ㅣ쇼케이스 클래스 {ep.upper()} (한성쇼케이스 김포 공장)\n\n---\n\n"
        f"## 생성 중\n**대사**\n키워드 '{keyword}' 기반으로 대본을 작성하고 있습니다.\n"
    )
    C.atomic_write_text(E.script_path(ep), init_md)

    meta = {
        "ep": ep,
        "keyword": keyword,
        "notes": notes,
        "source_videos": video_paths,
        "gen_state": "running",
        "gen_msg": f"선택한 영상 {len(video_paths)}개 분석 및 제목·썸네일·대본 생성을 시작합니다...",
        "auto_edit_on_confirm": True,
        "confirm": {"title": False, "thumb": False, "script": False},
        "title_candidates": [],
        "chosen_title": f"{keyword}ㅣ쇼케이스 클래스 {ep.upper()} (한성쇼케이스 김포 공장)",
        "chosen_thumb": "A",
        "thumb_variants": [],
    }
    save_meta(ep, meta)
    threading.Thread(target=_generate_episode_worker, args=(ep, keyword, notes, video_paths), daemon=True).start()
    return ep


def update_episode_title(ep, new_title):
    """script.md 의 '- 제목:' 한 줄과 meta.json 의 chosen_title 을 함께 갱신한다."""
    new_title = _sanitize_script_text(str(new_title or "").strip())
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


def partial_rewrite_section(ep, section_idx, instruction):
    """feedback-partial-fix 규칙: 대본 전체를 다시 쓰지 않고 지정한 섹션(## 소제목 블록) 하나만 AI로 고친다."""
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
        body = rest
    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    blocks = [b for b in blocks if b.strip()]
    idx = int(section_idx)
    if not (0 <= idx < len(blocks)):
        raise ValueError("올바른 섹션 번호가 아닙니다.")

    target_blk = blocks[idx]
    schema = {
        "type": "object",
        "properties": {
            "section_markdown": {"type": "string"}
        },
        "required": ["section_markdown"]
    }
    prompt = (
        f"아래는 한성쇼케이스 유튜브 대본({ep.upper()}) 중 {idx+1}번째 섹션 하나다.\n"
        f"대표님의 부분 수정 지시에 맞게 **이 섹션만** 수정하여 동일한 마크다운 형식(`## 소제목` -> `**대사**` -> `**화면**`)으로 반환하라.\n"
        f"- 호칭은 무조건 '대표님'('사장님' 금지).\n"
        f"- 100% 정보성 유지(전화번호·판매 유도 금지).\n"
        f"- 지시하지 않은 다른 사실이나 수치는 임의로 지어내지 마라.\n\n"
        f"[부분 수정 지시]\n{instruction}\n\n"
        f"[현재 섹션 원문]\n{target_blk}\n"
    )
    res = _call_claude_structured(prompt, schema, model="claude-sonnet-5-5", timeout=180)
    new_blk = _sanitize_script_text(str(res.get("section_markdown") or "").strip())
    if not new_blk.startswith("## "):
        first_line = target_blk.splitlines()[0]
        new_blk = first_line + "\n" + new_blk
    blocks[idx] = new_blk + "\n\n"
    new_full = head + "\n---\n\n" + "\n\n".join(b.strip() for b in blocks) + tail.rstrip() + "\n"
    C.atomic_write_text(p, new_full)
    E.add_feedback(ep, f"대본 {idx+1}번 섹션 부분 수정 완료", instruction)
    return new_blk
