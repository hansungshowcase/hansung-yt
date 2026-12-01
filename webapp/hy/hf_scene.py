"""HyperFrames 설명 그래픽 엔진(hf): 편별 명세(hf_spec.json) → 장면 HTML → 렌더 → 실물 창 합성 → 섹션 세그먼트."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import collage_scene as CS
from . import common as C

TEMPLATE_VERSION = "1"
TPL = C.WEBAPP / "hf_templates"
NOWIN = 0x08000000 if sys.platform == "win32" else 0
FPS = 30
QUALITY = "draft"
WORKERS = 5
MAX_GAP = 4.0


def load_spec(ep):
    p = C.ep_dir(ep) / "hf_spec.json"
    return C.read_json(p, None) if p.exists() else None


# ───────────────────────── 새 편 자동 명세 ─────────────────────────

def _fill_beats(beats, start, end, el):
    """비트 사이가 MAX_GAP 을 넘으면 강조 비트를 채운다."""
    out = sorted(beats, key=lambda b: b["at"])
    if not out or out[0]["at"] > start + 0.1:
        out.insert(0, {"at": start, "el": el})
    full = []
    for i, b in enumerate(out):
        full.append(b)
        nxt = out[i + 1]["at"] if i + 1 < len(out) else end
        t, last = b["at"], b["el"]
        while nxt - t > MAX_GAP - 0.2:
            t = round(t + 2.5, 3)
            if t >= nxt - 0.4:
                break
            full.append({"at": t, "el": last, "act": "hl"})
    return full


def auto_spec(ep, sections, timings, captions, clips=()):
    """손 명세가 없는 편: 자막 묶음마다 장면 하나. 낱말로 템플릿을 고르고 화면 글은 자막에서만 가져온다."""
    scenes = []
    for i, st in enumerate(timings):
        s0 = float(st["start_sec"])
        s1 = float(timings[i + 1]["start_sec"]) if i + 1 < len(timings) else float(st["end_sec"])
        sidx = int(st.get("section_idx", i))
        heading = CS._clean_heading(sections[min(sidx, len(sections) - 1)].get("heading") or "") if sections else ""
        caps = [c for c in captions if s0 - 0.05 <= c["start"] < s1 - 0.05]
        groups, cur = [], []
        for c in caps:
            cur.append(c)
            if c["end"] - cur[0]["start"] >= 8.0:
                groups.append(cur)
                cur = []
        if cur:
            if groups and s1 - cur[0]["start"] < 4.0:
                groups[-1].extend(cur)
            else:
                groups.append(cur)
        if not groups:
            groups = [[{"start": s0, "end": s1, "text": heading or " "}]]
        for k, g in enumerate(groups):
            a = s0 if k == 0 else g[0]["start"]
            b = groups[k + 1][0]["start"] if k + 1 < len(groups) else s1
            picks = g[:: max(1, (len(g) + 3) // 4)][:4]
            sid = f"a{len(scenes)+1:03d}"
            real = None
            if k == 0:
                tpl = "chapter_title"
                props = {"num": str(i + 1), "title": heading or picks[0]["text"],
                         "parts": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(picks[:2])]}
                beats = [{"at": a, "el": "title"}] + [
                    {"at": max(a + 0.6, c["start"]), "el": f"p{n}"} for n, c in enumerate(picks[:2])]
            else:
                tpl = "checklist" if re.search(r"첫째|둘째|셋째", " ".join(c["text"] for c in g)) else "kinetic"
                if tpl == "checklist":
                    props = {"title": heading, "items": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(picks)]}
                else:
                    props = {"title": heading, "left": [{"el": f"p{n}", "type": "big", "text": c["text"], "size": 76}
                                                        for n, c in enumerate(picks)]}
                beats = [{"at": a if n == 0 else c["start"], "el": f"p{n}", "sfx": n == 0} for n, c in enumerate(picks)]
                joined = " ".join(c["text"] for c in g)
                clip = clips[len(scenes) % len(clips)] if clips else None
                if "정리" in heading:
                    tpl = "summary_grid"
                    props = {"focus": 1, "cards": [heading], "rows": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(picks)]}
                elif clip and "마무리" in heading:
                    tpl = "real_full"
                    props = {"band": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(picks[:2])]}
                    beats = beats[:2]
                    real = {"clip": clip, "win": [74, 54, 1772, 610]}
                elif tpl == "kinetic" and len(picks) > 1 and re.search(r"vs|반대로|A형|B형", joined):
                    tpl = "compare_2col"
                    half = (len(picks) + 1) // 2
                    props = {"title": heading}
                    for side, part, off in (("left", picks[:half], 0), ("right", picks[half:], half)):
                        props[side] = {"head": "A" if side == "left" else "B",
                                       "items": [{"el": f"p{off + n}", "text": c["text"]} for n, c in enumerate(part)]}
                elif tpl == "kinetic" and clip and k % 3 == 0:
                    tpl = "real_split"
                    props = {"title": heading, "right": [{"el": f"p{n}", "text": c["text"]} for n, c in enumerate(picks)]}
                    real = {"clip": clip, "win": [90, 210, 1000, 640]}
            scenes.append({"id": sid, "start": round(a, 3), "end": round(b, 3), "template": tpl,
                           "bg": "cream" if len(scenes) % 2 == 0 else "olive",
                           "intro": "brush" if k == 0 else ("snap" if k % 2 else "slide"),
                           "grow": tpl == "kinetic", "props": props,
                           "beats": _fill_beats(beats, round(a, 3), round(b, 3), beats[0]["el"]),
                           "real": real if k else None})
    return {"version": 1, "fps": FPS, "scenes": scenes}


# ───────────────────────── 시각·검증 ─────────────────────────

def _norm(s):
    return re.sub(r"[\s,.?!~'\"]", "", s or "")


def resolve_times(spec, words, timings=None):
    """anchor 낱말을 words.json 시각으로 바꾸고 프레임 경계에 맞춘다. 장면 경계(start/end)는 바꾸지 않는다."""
    out = json.loads(json.dumps(spec))
    fps = int(out.get("fps") or FPS)
    for sc in out["scenes"]:
        for b in sc["beats"]:
            a = _norm(b.get("anchor"))
            if a:
                cand = [w for w in words if a in _norm(w["w"]) and abs(w["start"] - b["at"]) <= 3.0]
                if cand:
                    hit = min(cand, key=lambda w: abs(w["start"] - b["at"]))["start"]
                    b["at"] = min(max(hit, sc["start"]), sc["end"] - 0.3)
            b["at"] = round(round(b["at"] * fps) / fps, 4)
        sc["beats"].sort(key=lambda b: b["at"])
    return out


def scene_frames(scene, fps=FPS):
    return int(round(scene["end"] * fps) - round(scene["start"] * fps))


def validate_spec(spec, total_dur, timings):
    bad = []
    sc = spec.get("scenes") or []
    if not sc:
        return ["장면이 없습니다"]
    if abs(sc[0]["start"]) > 0.001:
        bad.append("첫 장면이 0초가 아닙니다")
    for a, b in zip(sc, sc[1:]):
        if abs(a["end"] - b["start"]) > 0.001:
            bad.append(f"{a['id']}→{b['id']} 빈틈/겹침")
    if abs(sc[-1]["end"] - total_dur) > 0.05:
        bad.append(f"끝 시각 {sc[-1]['end']} != {total_dur}")
    starts = [s["start"] for s in sc]
    for t in timings:
        if not any(abs(float(t["start_sec"]) - x) <= 0.001 for x in starts):
            bad.append(f"섹션 경계 {t['start_sec']} 에서 시작하는 장면 없음")
    for s in sc:
        if not (TPL / f"t_{s['template']}.js").exists():
            bad.append(f"{s['id']} 템플릿 없음 {s['template']}")
        ats = sorted(b["at"] for b in s["beats"])
        if not ats or ats[0] - s["start"] > 0.1:
            bad.append(f"{s['id']} 첫 비트 늦음")
        for x, y in zip(ats, ats[1:] + [s["end"]]):
            if y - x > MAX_GAP + 0.05:
                bad.append(f"{s['id']} 비트 간격 {y - x:.2f}초 ({x:.2f})")
        if ats and (ats[0] < s["start"] - 0.05 or ats[-1] > s["end"] - 0.1):
            bad.append(f"{s['id']} 비트가 장면 밖")
    return bad


# ───────────────────────── HTML·렌더 ─────────────────────────

def _read(name):
    return (TPL / name).read_text(encoding="utf-8")


def build_scene_html(scene, prev_bg, asset_names=None):
    dur = scene_frames(scene) / FPS
    rel = [dict(b, at=round(max(0.0, b["at"] - scene["start"]), 4)) for b in scene["beats"]]
    data = {"id": scene["id"], "dur": round(dur, 4), "props": scene["props"], "beats": rel,
            "intro": scene.get("intro") or "snap", "grow": bool(scene.get("grow")), "real": _reals(scene) or None,
            "cutout": (asset_names or {}).get("cutout", "cutout.png")}
    html = _read("scene.html")
    for k, v in (("/*__BASE_CSS__*/", _read("base.css")), ("__ID__", scene["id"]), ("__DUR__", f"{dur:.4f}"),
                 ("__BG__", scene.get("bg") or "cream"), ("__PREV__", prev_bg or "olive"),
                 ("/*__BASE_JS__*/", _read("base.js")),
                 ("/*__TEMPLATE_JS__*/", _read(f"t_{scene['template']}.js")),
                 ("/*__SCENE_JSON__*/", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))):
        html = html.replace(k, v)
    return html


def _reals(scene):
    r = scene.get("real")
    if not r:
        return []
    return r if isinstance(r, list) else [r]


def scene_cache_key(scene, fps=FPS, quality=QUALITY, prev_bg=""):
    h = hashlib.sha1()
    h.update(json.dumps(scene, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    for n in ("scene.html", "base.css", "base.js", f"t_{scene['template']}.js"):
        h.update(_read(n).encode("utf-8"))
    h.update(f"{TEMPLATE_VERSION}|{fps}|{quality}|{prev_bg}".encode())
    return h.hexdigest()


def _cli():
    return C.HYPERFRAMES / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")


def _cutout_file(ep):
    d = C.work_dir(ep) / "cutouts"
    cand = sorted(d.glob("clip_*_v0.png"))
    return cand[0] if cand else None


def _prepare_backgrounds(ep):
    root = C.work_dir(ep) / "hf"
    root.mkdir(parents=True, exist_ok=True)
    for kind in ("cream", "olive"):
        p = root / f"_bg_{kind}.png"
        if not p.exists():
            CS.make_bg(kind, shapes=False)[0].convert("RGB").save(p)
    if not (root / "_brush.png").exists():
        CS.make_brush().save(root / "_brush.png")
    return root


def _prev_bg(spec, i):
    return spec["scenes"][i - 1].get("bg", "cream") if i else "olive"


def _run_tree(cmd, timeout, env):
    """렌더 실행. 시간 초과면 프로세스 가지(크롬 포함)를 통째로 끝낸다."""
    p = subprocess.Popen(cmd, cwd=str(C.HYPERFRAMES), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace", creationflags=NOWIN, env=env)
    try:
        o, e = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)
        else:
            p.kill()
        o, e = p.communicate()
        return subprocess.CompletedProcess(cmd, 1, o, (e or "") + " (시간 초과)")
    return subprocess.CompletedProcess(cmd, p.returncode, o, e)


def render_scene(ep, scene, prev_bg, fps=FPS, quality=QUALITY, log=print):
    root = _prepare_backgrounds(ep)
    d = root / scene["id"]
    assets = d / "assets"
    out = d / "out.mp4"
    key_f = d / "out.key"
    key = scene_cache_key(scene, fps, quality, prev_bg)
    if out.exists() and key_f.exists() and key_f.read_text().strip() == key:
        return out
    assets.mkdir(parents=True, exist_ok=True)
    key_f.unlink(missing_ok=True)
    for fn in ("Pretendard-Bold.otf", "Pretendard-ExtraBold.otf"):
        src = C.WEBAPP / "fonts" / fn
        shutil.copy2(src if src.exists() else C.FONT_DIR / fn, assets / fn)
    shutil.copy2(TPL / "gsap.min.js", assets / "gsap.min.js")
    for kind in ("cream", "olive"):
        shutil.copy2(root / f"_bg_{kind}.png", assets / f"bg_{kind}.png")
    shutil.copy2(root / "_brush.png", assets / "brush.png")
    cut = _cutout_file(ep)
    if cut:
        shutil.copy2(cut, assets / "cutout.png")
    C.atomic_write_text(d / "index.html", build_scene_html(scene, prev_bg, {"cutout": "cutout.png"}))
    env = C.env()
    env["HYPERFRAMES_RENDER_LOCK"] = "off"
    limit = scene_frames(scene, fps) / 2 + 120
    err = ""
    for attempt in range(2):
        r = _run_tree(
            [str(_cli()), "render", str(d), "--format", "mp4", "-o", str(out), "--fps", str(fps),
             "--quality", quality, "--workers", "1", "--quiet", "--no-best-effort"],
            limit * (attempt + 1), env)
        if r.returncode == 0 and out.exists() and out.stat().st_size > 10_000:
            key_f.write_text(key)
            return out
        err = (r.stderr or r.stdout or "")[-1500:]
        log(f"hf 장면 {scene['id']} 렌더 재시도({attempt + 1}): {err[-300:]}")
    raise RuntimeError(f"HyperFrames 장면 {scene['id']} 렌더 실패: {err}")


def _find_clip(ep, clip):
    d = C.work_dir(ep) / "sdr"
    hit = sorted(p for p in d.glob(f"*{clip}_sdr.mp4") if "_override_" not in p.name)
    if not hit:
        raise RuntimeError(f"실물 영상 {clip} 이 work/sdr 에 없습니다")
    return hit[0]


def overlay_real(ep, scene, hf_mp4, out_mp4, log=print):
    """실물 창 자리에 촬영 영상을 올린다. 클립이 짧으면 반복한다."""
    reals = _reals(scene)
    n = scene_frames(scene)
    cmd = [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(hf_mp4)]
    for r in reals:
        cmd += ["-stream_loop", "-1", "-ss", f"{float(r.get('ss') or 0):.2f}", "-i", str(_find_clip(ep, r["clip"]))]
    chain, last = [], "[0:v]"
    for i, r in enumerate(reals, 1):
        x, y, w, h = r["win"]
        a = float(r.get("from") or 0)
        b = float(r.get("to") or n / FPS + 1)
        chain.append(f"[{i}:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                     f"setpts=PTS-STARTPTS+{a}/TB[v{i}]")
        chain.append(f"{last}[v{i}]overlay={x}:{y}:eof_action=pass:enable='gte(t,{a})*lt(t,{b})'[o{i}]")
        last = f"[o{i}]"
    cmd += ["-filter_complex", ";".join(chain), "-map", last, "-frames:v", str(n), "-an", "-c:v", "libx264",
            "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), str(out_mp4)]
    subprocess.run(cmd, check=True, env=C.env(), creationflags=NOWIN)
    return Path(out_mp4)


def _load_resolved(ep):
    spec = load_spec(ep)
    w = C.work_dir(ep)
    timings = C.read_json(w / "section_timing.json", []) or []
    if isinstance(timings, dict):
        timings = timings.get("sections") or []
    if not spec:
        from . import stages as S
        sections = S._parse_script_sections_full(C_read_script(ep))
        timings = S._load_or_estimate_section_timings(ep, sections)
        clips = sorted({m.group(1) for p in (w / "sdr").glob("*_sdr.mp4") for m in [re.search(r"(IMG_\d+)_sdr", p.name)] if m})
        spec = auto_spec(ep, sections, timings, CS.parse_srt(w / "narration.srt"), clips)
        C.write_json(w / "hf_spec_auto.json", spec)
    words = C.read_json(w / "words.json", []) or []
    spec = resolve_times(spec, words, timings)
    bad = validate_spec(spec, float(timings[-1]["end_sec"]), timings)
    if bad:
        raise RuntimeError("hf 장면 명세 위반: " + " / ".join(bad[:12]))
    return spec, timings


def C_read_script(ep):
    from . import episodes as E
    return E.read_script(ep)


def _produce(ep, spec, i, fps, quality, log):
    sc = spec["scenes"][i]
    mp4 = render_scene(ep, sc, _prev_bg(spec, i), fps, quality, log)
    if _reals(sc):
        comp = mp4.parent / "real.mp4"
        return overlay_real(ep, sc, mp4, comp, log)
    return mp4


def render_all(ep, log=print, workers=WORKERS, fps=None, quality=None, only=None):
    fps, quality = fps or FPS, quality or QUALITY
    t0 = time.time()
    spec, _timings = _load_resolved(ep)
    _prepare_backgrounds(ep)
    idx = [i for i, s in enumerate(spec["scenes"]) if only is None or s["id"] in only]
    cached = 0
    for i in idx:
        d = C.work_dir(ep) / "hf" / spec["scenes"][i]["id"]
        k = d / "out.key"
        if k.exists() and k.read_text().strip() == scene_cache_key(spec["scenes"][i], fps, quality, _prev_bg(spec, i)):
            cached += 1
    idx.sort(key=lambda i: -scene_frames(spec["scenes"][i]))
    failed = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(render_scene, ep, spec["scenes"][i], _prev_bg(spec, i), fps, quality, log): i for i in idx}
        for n, f in enumerate(as_completed(futs), 1):
            sid = spec["scenes"][futs[f]]["id"]
            try:
                f.result()
                log(f"hf 장면 {sid} 렌더 완료 ({n}/{len(idx)}, {time.time() - t0:.0f}초)")
            except Exception as e:  # 남은 장면은 계속 렌더하고 마지막에 한꺼번에 알린다
                failed.append(f"{sid}: {e}")
                log(f"hf 장면 {sid} 실패: {str(e)[:400]}")
    if failed:
        raise RuntimeError("hf 렌더 실패 장면: " + " | ".join(x[:200] for x in failed))
    return {"scenes": len(idx), "cached": cached, "sec": round(time.time() - t0, 1)}


def _section_range(idx, timings):
    s0 = float(timings[idx]["start_sec"])
    s1 = float(timings[idx + 1]["start_sec"]) if idx + 1 < len(timings) else float(timings[idx]["end_sec"])
    return s0, s1


def section_scene_indexes(spec, idx, timings):
    s0, s1 = _section_range(idx, timings)
    return [i for i, s in enumerate(spec["scenes"]) if s0 - 0.001 <= s["start"] < s1 - 0.001]


def render_section_scenes(ep, idx, section_timings, log=print):
    spec, _t = _load_resolved(ep)
    ids = {spec["scenes"][i]["id"] for i in section_scene_indexes(spec, idx, section_timings)}
    return render_all(ep, log, only=ids)


def sfx_times(spec, indexes, section_start, min_gap=1.2):
    raw = []
    for i in indexes:
        s = spec["scenes"][i]
        raw.append(s["start"])
        raw += [b["at"] for b in s["beats"] if b.get("sfx")]
    out = []
    for t in sorted(raw):
        r = t - section_start
        if not out or r - out[-1] >= min_gap:
            out.append(round(r, 3))
    return out


def build_section_segment(ep, idx, section_timings, log=print):
    spec, _t = _load_resolved(ep)
    w = C.work_dir(ep)
    tdir = w / "timeline"
    tdir.mkdir(parents=True, exist_ok=True)
    indexes = section_scene_indexes(spec, idx, section_timings)
    parts = [_produce(ep, spec, i, FPS, QUALITY, log) for i in indexes]
    lst = tdir / f"hf_concat_{idx+1:02d}.txt"
    lst.write_text("\n".join(f"file '{str(p.resolve()).replace(chr(92), '/')}'" for p in parts), encoding="utf-8")
    seg = tdir / f"seg_{idx+1:02d}_b1_hf.mp4"
    frames = sum(scene_frames(spec["scenes"][i]) for i in indexes)
    subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-vf", f"fps={FPS},format=yuv420p", "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "fast",
         "-crf", "18", str(seg)], check=True, env=C.env(), creationflags=NOWIN)
    s0, _s1 = _section_range(idx, section_timings)
    log(f"hf 섹션 {idx+1} 세그먼트 {len(parts)}장면 · {frames}프레임")
    return seg, sfx_times(spec, indexes, s0), round(frames / FPS, 3)
