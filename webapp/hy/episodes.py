# -*- coding: utf-8 -*-
"""회차(episodes/epNN) 읽기 + 상태 줄 바꾸기.
script.md 에서 웹앱이 고치는 곳은 '- 상태:' 한 줄뿐이다(대본 내용은 건드리지 않는다).
수정 요청 내용은 episodes/epNN/feedback.md 에 덧붙인다."""
import html
import re
from pathlib import Path

from . import common as C

STATUS_RE = re.compile(r"^- 상태:[^\r\n]*", re.M)
TITLE_RE = re.compile(r"^- 제목:\s*(.+?)\s*$", re.M)
LABEL_RE = re.compile(r"\*\*(.+?)\*\*")

# 화면에 보이는 상태 이름 → 배지 색
STATUS_KIND = {
    "컨펌 대기": "wait", "수정 요청": "fix", "컨펌 완료": "ok",
    "제작 중": "mk", "제작 완료": "done", "업로드 완료": "done",
}
HIST = C.STATE / "status_history.json"


def list_eps():
    if not C.EPISODES.is_dir():
        return []
    return sorted([p.name for p in C.EPISODES.iterdir() if p.is_dir() and re.fullmatch(r"ep\d{2,3}", p.name)])


def script_path(ep):
    return C.ep_dir(ep) / "script.md"


def read_script(ep):
    p = script_path(ep)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def status_of(md):
    m = STATUS_RE.search(md)
    if not m:
        return "상태 없음", ""
    line = m.group(0)
    lab = LABEL_RE.search(line)
    label = lab.group(1).strip() if lab else line.split(":", 1)[1].strip()[:20]
    return label, line


def title_of(md):
    m = TITLE_RE.search(md)
    return m.group(1) if m else ""


def dialogue_chars(md):
    """'**대사**' 아래 문단 글자 수(공백 포함, 로직남 실측 속도 초당 6.9자 기준 길이 추정에 씀)."""
    body = md.split("\n---", 1)[1] if "\n---" in md else md
    if "\n---\n" in body:
        body = body.split("\n---\n", 1)[0]
    n, on = 0, False
    for raw in body.splitlines():
        s = raw.strip()
        if s.startswith("**대사**"):
            on = True
            continue
        if (s.startswith("**") and s.endswith("**")) or s.startswith("#") or s == "---":
            on = False
            continue
        if on and s and not s.startswith("- "):
            n += len(s)
    return n


def summary(ep):
    md = read_script(ep)
    label, line = status_of(md)
    d = C.ep_dir(ep)
    final_p = d / "final.mp4"
    has_final = final_p.exists() and final_p.stat().st_size > 10_000
    final_mtime = final_p.stat().st_mtime if has_final else 0
    final_mb = round(final_p.stat().st_size / 1e6, 1) if has_final else 0.0
    dur_sec = 0.0
    st_json = d / "work" / "section_timing.json"
    if st_json.exists():
        timings = C.read_json(st_json, []) or []
        if timings and isinstance(timings, list):
            dur_sec = float(timings[-1].get("end_sec") or 0.0)
    return {
        "ep": ep,
        "title": title_of(md),
        "status": "제작 완료" if (has_final and label in ("컨펌 대기", "컨펌 완료", "제작 중")) else label,
        "status_line": line,
        "kind": "done" if has_final else STATUS_KIND.get(label, "unk"),
        "has_thumb": (d / "thumbnail.jpg").exists(),
        "has_final": has_final,
        "final_mtime": final_mtime,
        "final_mb": final_mb,
        "final_dur_sec": round(dur_sec, 1),
        "chars": dialogue_chars(md),
        "mtime": max(
            script_path(ep).stat().st_mtime if script_path(ep).exists() else 0,
            final_mtime,
        ),
    }


def _inline(s):
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def _split_for_easy_reading(paragraph_text):
    """70~80대 직원분들이 읽기 편하도록 긴 문단을 2문장 단위로 호흡을 나누어 반환한다."""
    sents = [s.strip() for s in re.split(r"(?<=[.?!。])\s+", paragraph_text.strip()) if s.strip()]
    if len(sents) <= 2:
        return [paragraph_text.strip()]
    chunks = []
    for i in range(0, len(sents), 2):
        chunks.append(" ".join(sents[i:i + 2]))
    return chunks


def render_script_html(md):
    """script.md 를 화면용 HTML 로. 70~80대도 돋보기 없이 술술 읽히도록 소제목을 큼직하게, 대사를 2문장 호흡 단위로 나누어 표시한다."""
    head, body = (md.split("\n---", 1) + [""])[:2] if "\n---" in md else ("", md)
    out_head = []
    for raw in head.splitlines():
        s = raw.rstrip()
        if s.startswith("# "):
            out_head.append("<div class='mdh1'>%s</div>" % _inline(s[2:]))
        elif s.startswith("- "):
            if s.startswith("- 상태:") or s.startswith("- 제목:"):
                continue
            out_head.append("<div class='li'>%s</div>" % _inline(s[2:]))
        elif s.strip():
            out_head.append("<p>%s</p>" % _inline(s))
    out = []
    skip_screen = False
    for raw in body.splitlines():
        s = raw.rstrip()
        st = s.strip()
        if not st or st == "---":
            continue
        if st.startswith("### "):
            skip_screen = False
            out.append("<h4 class='sec-h'>%s</h4>" % _inline(st[4:]))
        elif st.startswith("## "):
            skip_screen = False
            out.append("<h3 class='sec-h'>%s</h3>" % _inline(st[3:]))
        elif st.startswith("# "):
            skip_screen = False
            out.append("<h3 class='sec-h'>%s</h3>" % _inline(st[2:]))
        elif st.startswith("**대사**"):
            skip_screen = False
        elif st.startswith("**화면**"):
            skip_screen = True
        elif skip_screen:
            continue
        elif re.fullmatch(r"\*\*[^*]+\*\*", st):
            continue
        elif st.startswith("- ") or re.match(r"^\d+\. ", st):
            out.append("<div class='li'>%s</div>" % _inline(st[2:] if st.startswith("- ") else st))
        else:
            out.append("<p class='sayp'>%s</p>" % _inline(st))
    return "".join(out_head), "".join(out)


def _write_if_unchanged(p, raw, txt):
    """다른 세션이 대본을 고치는 중일 수 있다: 읽은 뒤 파일이 바뀌었으면 쓰지 않는다(남의 수정을 덮어쓰지 않게)."""
    if p.read_bytes().decode("utf-8") != raw:
        raise RuntimeError("그사이 script.md 가 다른 곳에서 바뀌었어요. 화면을 새로고침한 뒤 다시 눌러 주세요.")
    C.atomic_write_text(p, txt)


def _history():
    return C.read_json(HIST, {})


def set_status(ep, label, note):
    """script.md 의 '- 상태:' 한 줄만 바꾼다. 바꾸기 전 줄은 status_history.json 에 남겨 되돌릴 수 있게 한다."""
    p = script_path(ep)
    raw = p.read_bytes().decode("utf-8")
    m = STATUS_RE.search(raw)
    new_line = "- 상태: **%s** (%s 웹앱) — %s" % (label, C.now_ko(), note)
    if m:
        old = m.group(0)
        txt = raw[:m.start()] + new_line + raw[m.end():]
    else:   # 상태 줄이 없으면 제목 줄 바로 위(없으면 첫 줄 다음)에 넣는다
        old = ""
        t = TITLE_RE.search(raw)
        pos = t.start() if t else (raw.find("\n") + 1 if "\n" in raw else len(raw))
        nl = "\r\n" if "\r\n" in raw else "\n"
        txt = raw[:pos] + new_line + nl + raw[pos:]
    _write_if_unchanged(p, raw, txt)
    h = _history()
    h.setdefault(ep, []).append({"at": C.now_iso(), "from": old, "to": new_line})
    C.write_json(HIST, h)
    return new_line


def undo_status(ep):
    """마지막으로 웹앱이 바꾼 상태 줄을 바로 전 줄로 되돌린다(그사이 다른 곳에서 상태 줄을 바꿨으면 거절)."""
    h = _history()
    items = h.get(ep) or []
    if not items:
        return False, "되돌릴 기록이 없어요."
    last = items[-1]
    p = script_path(ep)
    raw = p.read_bytes().decode("utf-8")
    m = STATUS_RE.search(raw)
    if not m or m.group(0) != last["to"]:
        return False, "상태 줄이 웹앱 밖에서 바뀌어 되돌리지 않았어요."
    if not last["from"]:
        return False, "원래 상태 줄이 없던 회차라 되돌리지 않았어요."
    _write_if_unchanged(p, raw, raw[:m.start()] + last["from"] + raw[m.end():])
    items.pop()
    C.write_json(HIST, h)
    return True, "되돌렸어요."


def add_feedback(ep, target, text):
    p = C.ep_dir(ep) / "feedback.md"
    old = p.read_text(encoding="utf-8") if p.exists() else "# %s 수정 요청 기록 (웹앱)\n\n수정은 지적한 부분만 고친다(전체 재작성 금지 — PIPELINE.md).\n" % ep.upper()
    entry = "\n## %s · %s\n%s\n- 처리: 대기\n" % (C.now_ko(), target, text.strip())
    C.atomic_write_text(p, old + entry)


def feedback_list(ep):
    p = C.ep_dir(ep) / "feedback.md"
    if not p.exists():
        return []
    items = []
    for blk in re.split(r"\n## ", p.read_text(encoding="utf-8"))[1:]:
        head, _, rest = blk.partition("\n")
        items.append({"head": head.strip(), "body": rest.strip()})
    return items


def thumb_alts(ep):
    d = C.ep_dir(ep)
    return sorted(p.name for p in d.glob("thumbnail_*.jpg"))
