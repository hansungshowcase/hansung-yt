# -*- coding: utf-8 -*-
"""드라이브 소재 폴더 → source/drive_<폴더앞5자>/ 로 원본 그대로 받기 (PIPELINE.md 하루 흐름 1).
- 폴더 목록: PIPELINE.md 의 drive.google.com/drive/folders/<ID> 링크 전부.
- 이미 받은 파일: source/ids.txt ('<파일ID> <이름>' 한 줄씩) 에 있으면 건너뛴다.
- 드라이브 파일은 지우거나 옮기지 않는다(읽기·내려받기만)."""
import re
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
        k = h.find('data-id="%s"' % fid)
        seg = h[k:k + 4000]
        m = re.search(r">([^<>\n]{1,200}\.%s)<" % VIDEO_EXT, seg)
        if m:
            items.append((fid, m.group(1).strip()))
    return items


def check():
    """새 파일 목록만 본다(내려받지 않음)."""
    known = known_ids()
    res = []
    for f in folders():
        try:
            items = list_folder(f["id"])
            new = [(i, n) for i, n in items if i not in known]
            res.append({"folder": f["id"], "note": f["note"], "total": len(items), "new": new, "error": ""})
        except Exception as e:  # noqa: BLE001
            res.append({"folder": f["id"], "note": f["note"], "total": 0, "new": [], "error": str(e)[:200]})
    return res


def _safe_name(n):
    return re.sub(r'[\\/:*?"<>|]', "_", n).strip() or "file"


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
            if dst.exists():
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
            with open(IDS, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (fid, name))
    log("새로 받은 파일 %d개" % got)
    return got
