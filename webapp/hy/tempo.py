# -*- coding: utf-8 -*-
"""나레이션 말속도(설계 #6660 2절): 긴 무음 압축 + atempo 배속, 낱말·자막·섹션 시각 사상.

언제나 work/tempo/base(원본 사본)와 work/tts/sec_*.wav 에서 다시 만들기 때문에 두 번 돌려도 결과가 같다.
새 파일은 work/tempo/stage 에서 만들어 검증을 통과한 뒤에만 work/ 로 옮기고, tempo_map.json 은 마지막에 쓴다.
재전사(유료)는 하지 않는다.
"""
import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

from . import common as C

BASE_FILES = ("narration.wav", "section_timing.json", "words.json", "narration.srt", "narration.stt.json")
REQUIRED = ("narration.wav", "section_timing.json", "narration.srt")
OUTPUTS = ("narration.wav", "section_timing.json", "words.json", "narration.srt")
RATE = 44100
NOISE = "-35dB"
CUT_D = 0.18          # 자를 무음을 찾을 때의 최소 길이
CHECK_D = 0.06        # 검증용: 압축 뒤 남은 무음(0.10~0.14초)은 0.18초 기준으로는 잡히지 않는다
MIN_CUT_SILENCE = 0.24
SENTENCE_SILENCE = 0.45
HEAD_KEEP, TAIL_KEEP = 0.06, 0.10
FADE = 0.003
MIN_LINE = 0.25
CHECK_MEDIAN, CHECK_MAX = 0.02, 0.05
WAVE_CORR = 0.80   # 파형 검사 창별 상관 하한
WAVE_COVER = 0.90  # 검사한 창 수 / 전체 초
CHECK_PAIR, CHECK_UNPAIRED = 0.3, 0.05
CHECK_HEAD = 0.1      # 섹션 시작 0.1초 안의 지점은 비교하지 않는다
CHECK_WORD = 0.02
BLIP = 0.03           # 원본 기준 이보다 짧은 소리 토막은 무음에 합친다(새 음성은 /tempo)
PIECE_D = 0.02        # 토막 앞뒤 무음으로 인정하는 최소 길이(새 음성은 /tempo)
CHECK_TAIL = 0.02     # 원본 섹션 파일 끝까지 이어지는 꼬리 무음은 말 시작점이 아니라 비교하지 않는다
_SRT_TIME = re.compile(r"(\d{2}:\d{2}:\d{2},\d{3})( --> )(\d{2}:\d{2}:\d{2},\d{3})")


def _tdir(ep):
    return C.work_dir(ep) / "tempo"


def _map_file(ep):
    return _tdir(ep) / "tempo_map.json"


def load_map(ep):
    """적용돼 있으면 tempo_map dict, 아니면 None."""
    p = _map_file(ep)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def options(ep):
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {})
    ov = meta.get("produce_style_overrides") or {}

    def num(key, default):
        v = ov.get(key)
        return default if v is None or v == "" else float(v)

    return {"tempo": num("narration_tempo", 1.0), "max_gap": num("narration_max_gap", 0.20),
            "section_pause": num("narration_section_pause", 0.38)}


def map_time(t, tmap):
    """기준 시각(초) -> 새 시각(초). 단조 증가(같거나 큼)."""
    secs = tmap["sections"]
    t = float(t)
    if t <= secs[0]["base_start"]:
        return round(secs[0]["new_start"], 3)
    for i, s in enumerate(secs):
        if t <= s["base_end"]:
            if t < s["base_start"]:  # 섹션 사이 쉼: 직선 연결
                p = secs[i - 1]
                r = (t - p["base_end"]) / (s["base_start"] - p["base_end"])
                return round(p["new_end"] + r * (s["new_start"] - p["new_end"]), 3)
            u = t - s["base_start"]
            gone = 0.0
            for a, b in s["removed"]:
                if u >= b:
                    gone += b - a
                    continue
                if u > a:
                    u = a
                break
            c = u - gone
            return round(min(s["new_start"] + max(0.0, c) * s["scale"], s["new_end"]), 3)
    return round(secs[-1]["new_end"], 3)


# ---------------- 소리 ----------------
def _run(args):
    flags = 0x08000000 if sys.platform == "win32" else 0
    r = subprocess.run([C.ffmpeg(), "-hide_banner", "-nostdin", *args], capture_output=True, env=C.env(),
                       creationflags=flags)
    err = r.stderr.decode("utf-8", "replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 실패: {err[-400:]}")
    return err


def _silences(path, d):
    err = _run(["-i", str(path), "-af", f"silencedetect=noise={NOISE}:d={d}", "-f", "null", "-"])
    out, start = [], None
    for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", err):
        if m.group(1) == "start":
            start = max(0.0, float(m.group(2)))
        elif start is not None:
            out.append((start, float(m.group(2))))
            start = None
    if start is not None:
        out.append((start, _wav_dur(path)))
    return out


def _read_wav(path):
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (RATE, 1, 2):
            raise RuntimeError(f"{Path(path).name}: 44100Hz 모노 16비트 wav 가 아닙니다.")
        return np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")


def _write_wav(path, data):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(np.asarray(data, dtype="<i2").tobytes())


def _wav_dur(path):
    with wave.open(str(path), "rb") as f:
        return f.getnframes() / f.getframerate()


def plan_cuts(silences, dur, tempo, max_gap):
    """섹션 안 무음 목록 -> 잘라낼 구간 [[a,b],...] (원본 초)."""
    cuts = []
    for s, e in silences:
        e = min(e, dur)
        length = e - s
        head, tail = s <= 0.001, e >= dur - 0.001
        if head:
            a, b = 0.0, e - HEAD_KEEP
        elif tail:
            a, b = s + TAIL_KEEP, dur
        elif length > MIN_CUT_SILENCE:
            keep = max_gap * tempo * (1.0 if length >= SENTENCE_SILENCE else 0.72)
            a, b = s + keep / 2, e - keep / 2
        else:
            continue
        if b - a > 0.001:
            cuts.append([round(a, 5), round(b, 5)])
    return cuts


def cut_samples(data, cuts):
    """cuts 를 빼고 이어 붙인다. 이음매 앞뒤 3ms 는 선형으로 줄였다 키운다."""
    keep, pos = [], 0
    for a, b in cuts:
        ia, ib = int(round(a * RATE)), min(len(data), int(round(b * RATE)))
        if ia > pos:
            keep.append((pos, ia))
        pos = max(pos, ib)
    if pos < len(data):
        keep.append((pos, len(data)))
    parts = []
    n_fade = int(FADE * RATE)
    for i, j in keep:
        seg = data[i:j].astype(np.float32)
        n = min(n_fade, len(seg))
        if n and i > 0:
            seg[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)
        if n and j < len(data):
            seg[-n:] *= np.linspace(1.0, 0.0, n, dtype=np.float32)
        parts.append(np.round(seg).astype("<i2"))
    return np.concatenate(parts) if parts else np.zeros(0, dtype="<i2")


# ---------------- 자막 ----------------
def _srt_sec(s):
    h, m, rest = s.split(":")
    sec, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000


def _srt_ts(sec):
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def map_srt(text, tmap):
    """시각만 사상한다. 줄 나눔과 글은 그대로."""
    times = [[map_time(_srt_sec(m.group(1)), tmap), map_time(_srt_sec(m.group(3)), tmap)]
             for m in _SRT_TIME.finditer(text)]
    for i, cur in enumerate(times):
        if cur[1] - cur[0] < MIN_LINE - 1e-6:
            cur[1] = round(cur[0] + MIN_LINE, 3)
            if i + 1 < len(times):
                times[i + 1][0] = max(times[i + 1][0], cur[1])
    it = iter(times)

    def sub(m):
        a, b = next(it)
        return _srt_ts(a) + m.group(2) + _srt_ts(b)

    return _SRT_TIME.sub(sub, text)


# ---------------- 검증 ----------------
def merge_blips(silences, max_blip, min_len):
    """앞뒤가 무음인 max_blip 미만 소리 토막을 무음에 합친 뒤 min_len 이상만 남긴다. (목록, 남은 무음에 합친 토막 수)"""
    merged = []
    for s, e in silences:
        if merged and s - merged[-1][1] < max_blip:
            merged[-1][1] = e
            merged[-1][2] += 1
        else:
            merged.append([s, e, 0])
    kept = [m for m in merged if m[1] - m[0] >= min_len]
    return [(m[0], m[1]) for m in kept], sum(m[2] for m in kept)


def check_sync(tmap, base_silences, new_silences, base_words):
    """주 검사: 원본 섹션 wav 의 무음 끝을 사상한 시각과 새 wav 의 가장 가까운 무음 끝(±0.3초)의 차이.
    보조 검사: '낱말 시작 - 직전 무음 끝' 중앙값이 배속 뒤에도 배속 전/tempo 인지(기록만)."""
    ends = [e for _, e in new_silences]
    tempo = tmap["params"]["tempo"]
    diffs, before, after, unpaired = [], [], [], []
    for s, silences in zip(tmap["sections"], base_silences):
        for a, e in silences:
            if e >= s["base_end"] - s["base_start"] - CHECK_TAIL:
                continue
            t = map_time(s["base_start"] + e, tmap)
            if t - s["new_start"] <= CHECK_HEAD:
                continue
            near = min(ends, key=lambda x: abs(x - t), default=None)
            if near is None or abs(near - t) > CHECK_PAIR:
                unpaired.append([t, round(e, 3)])  # [사상값, 섹션 안 원본 초]
                continue
            diffs.append([round(abs(near - t), 4), t, round(near, 3), round(s["base_start"] + e, 3)])
            word = next((w for w in base_words
                         if s["base_start"] + a <= float(w["start"]) < s["base_end"]), None)
            if word is not None:
                before.append(float(word["start"]) - (s["base_start"] + e))
                after.append(map_time(word["start"], tmap) - near)
    vals = [d[0] for d in diffs]
    total = len(diffs) + len(unpaired)
    chk = {"n": len(vals), "median": round(statistics.median(vals), 4) if vals else None,
           "max": max(vals) if vals else None, "unpaired": len(unpaired),
           "unpaired_ratio": round(len(unpaired) / total, 4) if total else 1.0,
           "unpaired_points": unpaired[:10],
           "over_max": [{"diff": d[0], "base": d[3], "mapped": d[1], "found": d[2]}
                        for d in sorted(diffs, reverse=True) if d[0] > CHECK_MAX],
           "word": None}
    if before:
        mb, ma = statistics.median(before), statistics.median(after)
        gap = abs(ma - mb / tempo)
        chk["word"] = {"n": len(before), "median_before": round(mb, 4), "median_after": round(ma, 4),
                       "gap": round(gap, 4), "ok": gap <= CHECK_WORD}
    return chk


def _envelope(path, hop=0.005):
    data = _read_wav(path).astype(np.float32)
    n = int(RATE * hop)
    m = len(data) // n
    e = np.sqrt((data[:m * n].reshape(m, n) ** 2).mean(1))
    return (np.arange(m) + 0.5) * (n / RATE), np.sqrt(e)


def check_wave(tmap, wavs, new_wav):
    """무음 검출기와 독립인 검사: 원본 음량 곡선을 map_time 으로 옮겨 새 wav 와 1초 창마다 맞춘 어긋남(초)과 상관."""
    nt, ne = _envelope(new_wav)
    cand = np.arange(-0.15, 0.1501, 0.005)
    lags, corrs = [], []
    for s, src in zip(tmap["sections"], wavs):
        ot, oe = _envelope(src)
        keep = np.ones(len(ot), bool)
        for a, b in s["removed"]:
            keep &= ~((ot >= a) & (ot < b))
        mt = np.array([map_time(float(t) + s["base_start"], tmap) for t in ot[keep]])
        t0 = s["new_start"]
        while t0 + 1.0 <= s["new_end"]:
            g = np.arange(t0, t0 + 1.0, 0.005)
            ref = np.interp(g, mt, oe[keep])
            if ref.std() > 1.0:
                cc = [np.corrcoef(ref, np.interp(g + d, nt, ne))[0, 1] for d in cand]
                k = int(np.nanargmax(cc))
                lags.append(abs(float(cand[k])))
                corrs.append(float(cc[k]))
            t0 += 1.0
    total = tmap["sections"][-1]["new_end"]
    if not lags:
        return {"windows": 0, "ok": False}
    out = {"windows": len(lags), "coverage": round(len(lags) / total, 4), "median": round(float(np.median(lags)), 4),
           "max": round(max(lags), 4), "min_corr": round(min(corrs), 3)}
    out["ok"] = (out["median"] <= CHECK_MEDIAN and out["max"] <= CHECK_MAX
                 and out["min_corr"] >= WAVE_CORR and out["coverage"] >= WAVE_COVER)
    return out


# ---------------- 적용·복원 ----------------
def _base_sig(wavs):
    rows = [f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}" for p in wavs]
    return hashlib.sha1("|".join(rows).encode("utf-8")).hexdigest()


def _sha(path):
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def restore_base(ep, log=None):
    """원본 5개 파일을 되돌리고 tempo_map.json 과 base 사본을 지운다(옛 사본이 새 음성의 기준이 되지 않게)."""
    base, mf = _tdir(ep) / "base", _map_file(ep)
    if not base.is_dir():
        if mf.exists():
            raise RuntimeError("work/tempo/base 가 없는데 tempo_map.json 이 있습니다. 원본을 확인해 주세요.")
        return False
    for name in BASE_FILES:
        if (base / name).exists():
            shutil.copy2(base / name, C.work_dir(ep) / name)
    mf.unlink(missing_ok=True)
    shutil.rmtree(base)
    if log:
        log("말속도 적용 전 원본 나레이션·시각 파일을 되돌렸습니다.")
    return True


def apply(ep, log=print):
    """meta 옵션대로 배속·무음 압축을 적용한다. 꺼져 있으면 원본으로 되돌린다."""
    opt = options(ep)
    tempo = opt["tempo"]
    if abs(tempo - 1.0) < 1e-6:
        restore_base(ep, log)
        return None
    w, td = C.work_dir(ep), _tdir(ep)
    base, mf = td / "base", _map_file(ep)
    old = load_map(ep)
    if old is not None and not base.is_dir():
        raise RuntimeError("work/tempo/base 가 없는데 tempo_map.json 이 있습니다. 이미 빠른 파일을 기준으로 삼지 않도록 멈춥니다.")

    created = False
    if not base.is_dir():
        missing = [n for n in REQUIRED if not (w / n).exists()]
        if missing:
            raise RuntimeError(f"말속도 적용에 필요한 파일이 없습니다: {', '.join(missing)}")
        tmp = td / "base.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for name in BASE_FILES:
            if (w / name).exists():
                shutil.copy2(w / name, tmp / name)
        tmp.rename(base)
        created = True
    try:
        return _build(ep, opt, base, old, log)
    except Exception:
        if created and not mf.exists():  # live 파일을 건드리기 전 실패: 방금 만든 사본은 남기지 않는다
            shutil.rmtree(base, ignore_errors=True)
        raise


def _length_range(ep):
    """편별 목표 길이(meta produce_style_overrides.narration_length_range=[최소, 최대]). 없으면 검사하지 않는다."""
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    return (meta.get("produce_style_overrides") or {}).get("narration_length_range")


def _build(ep, opt, base, old, log):
    tempo = opt["tempo"]
    w, td, mf = C.work_dir(ep), _tdir(ep), _map_file(ep)
    timings = json.loads((base / "section_timing.json").read_text(encoding="utf-8"))
    wavs = [w / "tts" / t["wav"] for t in timings]
    sig = _base_sig(wavs)
    if (old and old.get("params") == opt and old.get("base_sig") == sig
            and all((w / n).exists() and _sha(w / n) == h for n, h in (old.get("outputs") or {}).items())):
        log("말속도: 같은 설정이 이미 적용돼 있습니다.")
        return old

    stage = td / "stage"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    pause = np.zeros(int(round(opt["section_pause"] * RATE)), dtype="<i2")
    sections, chunks, pos, base_silences, base_merged = [], [], 0, [], 0
    for i, (item, src) in enumerate(zip(timings, wavs)):
        data = _read_wav(src)
        dur = len(data) / RATE
        if abs(dur - float(item["duration_sec"])) > 0.05:
            raise RuntimeError(f"{src.name} 길이({dur:.3f}초)가 원본 시간표({item['duration_sec']}초)와 다릅니다.")
        silences = _silences(src, CUT_D)
        pts, n = merge_blips(_silences(src, PIECE_D), BLIP, CUT_D)  # 검증용(자르기는 silences 그대로)
        base_silences.append(pts)
        base_merged += n
        cuts = plan_cuts(silences, dur, tempo, opt["max_gap"])
        cut_p = td / f"{src.stem}_cut.wav"
        fast_p = td / f"{src.stem}_fast.wav"
        cut = cut_samples(data, cuts)
        _write_wav(cut_p, cut)
        _run(["-loglevel", "error", "-y", "-i", str(cut_p), "-af", f"atempo={tempo}", "-ar", str(RATE),
              "-ac", "1", "-c:a", "pcm_s16le", str(fast_p)])
        fast = _read_wav(fast_p)
        if i:
            chunks.append(pause)
            pos += len(pause)
        sections.append({
            "base_start": float(item["start_sec"]), "base_end": float(item["end_sec"]),
            "new_start": pos / RATE, "new_end": (pos + len(fast)) / RATE,
            "scale": len(fast) / len(cut), "removed": cuts,
        })
        chunks.append(fast)
        pos += len(fast)
    _write_wav(stage / "narration.wav", np.concatenate(chunks))
    tmap = {"params": opt, "base_sig": sig, "sections": sections}

    new_timings = []
    for item, s in zip(timings, sections):
        a, b = round(s["new_start"], 3), round(s["new_end"], 3)
        new_timings.append({**item, "start_sec": a, "duration_sec": round(b - a, 3), "end_sec": b, "tempo": tempo})
    C.write_json(stage / "section_timing.json", new_timings)

    base_words = []
    if (base / "words.json").exists():
        base_words = json.loads((base / "words.json").read_text(encoding="utf-8"))
        C.write_json(stage / "words.json", [
            {**x, "start": map_time(x["start"], tmap), "end": map_time(x["end"], tmap)} for x in base_words])
    srt = (base / "narration.srt").read_bytes().decode("utf-8")
    C.atomic_write_text(stage / "narration.srt", map_srt(srt, tmap))

    total = _wav_dur(stage / "narration.wav")
    new_pts, new_merged = merge_blips(_silences(stage / "narration.wav", PIECE_D / tempo), BLIP / tempo, CHECK_D)
    chk = check_sync(tmap, base_silences, new_pts, base_words)
    chk["merged_blips"] = {"base": base_merged, "new": new_merged}
    chk.update({"length_sec": round(total, 3), "silence_d": CHECK_D})
    chk["wave"] = check_wave(tmap, wavs, stage / "narration.wav")
    tmap["check"] = chk
    log(f"말속도 파형 검증: {chk['wave']}")
    log(f"말속도 {tempo}배: 새 길이 {total:.2f}초, 싱크 검증 {chk['n']}곳 중앙값 {chk['median']}초 / 최대 {chk['max']}초 / 짝 없음 {chk['unpaired']}곳, 낱말 보조 {chk['word']}")
    errors = []
    if abs(total - sections[-1]["new_end"]) > 0.05:
        errors.append("wav 길이와 시간표 끝이 0.05초 넘게 다름")
    want = _length_range(ep)
    if want and not want[0] <= total <= want[1]:
        errors.append(f"전체 길이 {total:.2f}초가 {want[0]:.0f}~{want[1]:.0f}초 밖")
    if not chk["wave"]["ok"]:
        errors.append(f"파형 검증 실패 {chk['wave']}")
    # 무음 검사의 최대값은 검출기 편차가 커서 기록만 한다(설계 2-7, Fable 확정)
    if not chk["n"] or chk["median"] > CHECK_MEDIAN or chk["unpaired_ratio"] > CHECK_UNPAIRED:
        errors.append(f"싱크 검증 초과(중앙값 {chk['median']}초, 최대 {chk['max']}초, "
                      f"짝 없음 {chk['unpaired_ratio']:.1%})")
    if errors:
        C.write_json(td / "tempo_check_failed.json", tmap)
        raise RuntimeError("말속도 검증 실패: " + "; ".join(errors))

    tmap["outputs"] = {n: _sha(stage / n) for n in OUTPUTS if (stage / n).exists()}
    mf.unlink(missing_ok=True)
    for name in tmap["outputs"]:
        (stage / name).replace(w / name)
    C.write_json(mf, tmap)
    shutil.rmtree(stage, ignore_errors=True)
    (td / "tempo_check_failed.json").unlink(missing_ok=True)
    return tmap
