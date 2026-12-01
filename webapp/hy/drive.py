# -*- coding: utf-8 -*-
"""드라이브 소재 폴더 → source/drive_<폴더앞5자>/ 로 원본 그대로 받기 (PIPELINE.md 하루 흐름 1).
- 폴더 목록: PIPELINE.md 의 drive.google.com/drive/folders/<ID> 링크 전부.
- 이미 받은 파일: source/ids.txt ('<파일ID> <이름>' 한 줄씩) 에 있으면 건너뛴다.
- 드라이브 파일은 지우거나 옮기지 않는다(읽기·내려받기만).
- 확장자가 없는 영상 항목(예: '설치현장 Video')도 data-tooltip / aria-label 에서 감지해 .mp4 로 받는다.
"""
import html as _html
import os
import re
import subprocess
import urllib.request
from pathlib import Path

from . import common as C

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
IDS = C.SOURCE / "ids.txt"
VIDEO_EXT = r"(?:MOV|mov|MP4|mp4|M4V|m4v|JPG|jpg|JPEG|jpeg|PNG|png|HEIC|heic)"


def folders():
    txt = (C.ROOT / "PIPELINE.md").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"https://drive\.google\.com/drive/folders/([\w-]+)[^\n]*", txt):
        note = re.search(r"\(([^)]+)\)", m.group(0))
        out.append({"id": m.group(1), "note": note.group(1) if note else ""})
    seen, uniq = set(), []
    for f in out:
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    return uniq


def known_ids():
    if not IDS.exists():
        return {}
    d = {}
    for line in IDS.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split(None, 1)
        if parts:
            d[parts[0]] = parts[1] if len(parts) > 1 else ""
    return d


def list_folder(folder_id):
    """공개 폴더 페이지를 읽어 [(파일ID, 이름)]. 폴더 안 하위 폴더는 뺀다."""
    u = "https://drive.google.com/drive/folders/%s" % folder_id
    h = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode("utf-8", "replace")
    items = []
    for fid in dict.fromkeys(re.findall(r'data-id="([\w-]{20,})"', h)):
        if fid == folder_id:
            continue
        k = h.find('data-id="%s"' % fid)
        seg = h[k:k + 4500]
        m = re.search(r">([^<>\n]{1,200}\.%s)<" % VIDEO_EXT, seg)
        if m:
            items.append((fid, _html.unescape(m.group(1)).strip()))
            continue
        # 확장자가 파일명에 안 붙은 동영상(예: data-tooltip="설치현장 Video" 또는 "설치현장 동영상") 감지
        tt = re.search(r'data-tooltip="([^"]+)"', seg)
        if tt:
            val = _html.unescape(tt.group(1)).strip()
            vm = re.match(r"^(.+?)\s+(?:Video|동영상|오디오|Audio)$", val, re.I)
            if vm:
                raw_name = vm.group(1).strip()
                if not re.search(r"\." + VIDEO_EXT + r"$", raw_name):
                    raw_name += ".mp4"
                items.append((fid, raw_name))
    return items


def check():
    """새 파일 또는 로컬에 실제 파일이 없는 누락 파일 목록을 확인한다(내려받지 않음)."""
    known = known_ids()
    res = []
    for f in folders():
        try:
            items = list_folder(f["id"])
            dst_dir = C.SOURCE / ("drive_" + f["id"][:5])
            new = []
            for i, n in items:
                local_p = dst_dir / _safe_name(n)
                if (i not in known) or (not local_p.exists()) or local_p.stat().st_size == 0:
                    new.append((i, n))
            res.append({"folder": f["id"], "note": f["note"], "total": len(items), "new": new, "error": ""})
        except Exception as e:  # noqa: BLE001
            res.append({"folder": f["id"], "note": f["note"], "total": 0, "new": [], "error": str(e)[:200]})
    return res


def _safe_name(n):
    s = re.sub(r'[\\/:*?"<>|]', "_", n).strip()
    s = re.sub(r"\s+\.", ".", s)
    return s or "file.mp4"


def ensure_video_thumb(video_path):
    """소재 선택 화면에서 미리볼 수 있게 320x180 SDR 썸네일(source/thumbs/<폴더>_<파일명>.jpg)을 생성한다."""
    vp = Path(video_path)
    if not vp.exists():
        return None
    th_dir = C.SOURCE / "thumbs"
    th_dir.mkdir(parents=True, exist_ok=True)
    th_name = f"{vp.parent.name}__{vp.stem}.jpg"
    th_path = th_dir / th_name
    if th_path.exists() and th_path.stat().st_size > 500:
        return th_name
    flags = 0x08000000 if os.name == "nt" else 0
    hdr_vf = (
        "zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020:t=linear:npl=100,"
        "format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
        "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,scale=320:-2"
    )
    r = subprocess.run(
        [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.0", "-i", str(vp),
         "-frames:v", "1", "-vf", hdr_vf, "-q:v", "4", str(th_path)],
        capture_output=True, env=C.env(), creationflags=flags
    )
    if r.returncode != 0 or not th_path.exists():
        subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.5", "-i", str(vp),
             "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "4", str(th_path)],
            capture_output=True, env=C.env(), creationflags=flags
        )
    return th_name if th_path.exists() else None


def download_new(log=print):
    """새 파일만 받는다. 받는 중 끊겨도 .part 만 남고 ids.txt 에는 다 받은 것만 적는다."""
    got = 0
    for r in check():
        if r["error"]:
            log("폴더 %s 읽기 실패: %s" % (r["folder"], r["error"]))
            continue
        dst_dir = C.SOURCE / ("drive_" + r["folder"][:5])
        dst_dir.mkdir(parents=True, exist_ok=True)
        log("폴더 %s (%s): 전체 %d개, 새 파일 %d개" % (r["folder"], r["note"], r["total"], len(r["new"])))
        for fid, name in r["new"]:
            dst = dst_dir / _safe_name(name)
            if dst.exists() and dst.stat().st_size > 0:
                log("  이미 있음(ids.txt 에만 추가): %s" % dst.name)
            else:
                url = "https://drive.usercontent.google.com/download?id=%s&export=download&confirm=t" % fid
                part = dst.with_name(dst.name + ".part")
                log("  받는 중: %s" % name)
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as resp, open(part, "wb") as f:
                    ctype = resp.headers.get("Content-Type", "")
                    if "text/html" in ctype:
                        raise RuntimeError("드라이브가 파일 대신 안내 페이지를 돌려줬어요(공유 권한·용량 제한 확인): %s" % name)
                    while True:
                        b = resp.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                part.replace(dst)
                log("  완료: %s (%.1f MB)" % (dst.name, dst.stat().st_size / 1e6))
                got += 1
            try:
                ensure_video_thumb(dst)
            except Exception:
                pass
            known = known_ids()
            if fid not in known:
                with open(IDS, "a", encoding="utf-8") as f:
                    f.write("%s %s\n" % (fid, name))
    log("새로 받은 파일 %d개" % got)
    return got
