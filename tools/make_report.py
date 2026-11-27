# -*- coding: utf-8 -*-
"""Build the daily confirmation bundle: episodes/epNN/컨펌요청_epNN.html (title + thumbnail + script in one page).
usage: python tools/make_report.py ep01"""
import base64
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ep = sys.argv[1]
d = ROOT / "episodes" / ep
md = (d / "script.md").read_text(encoding="utf-8")
title = re.search(r"^- 제목: (.+)$", md, re.M).group(1).strip()
thumb = base64.b64encode((d / "thumbnail.jpg").read_bytes()).decode()

body = md.split("---", 1)[1] if "---" in md else md
out = []
for line in body.splitlines():
    s = line.rstrip()
    if s.startswith("## "):
        out.append(f"<h2>{html.escape(s[3:])}</h2>")
    elif s.startswith("**대사**"):
        out.append('<div class="lab">대사</div>')
    elif s.startswith("**화면**"):
        out.append('<div class="lab scr">화면</div>')
    elif s.startswith("- "):
        out.append(f'<div class="li">{html.escape(s[2:])}</div>')
    elif re.match(r"^\d+\. ", s):
        out.append(f'<div class="li">{html.escape(s)}</div>')
    elif s == "---" or not s:
        continue
    else:
        out.append(f'<p class="say">{html.escape(s)}</p>')

chars = sum(len(p) for p in re.findall(r"\*\*대사\*\*\n(.+?)\n\n\*\*화면", md, re.S))
page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{ep.upper()} 컨펌 요청</title>
<style>
body{{font-family:'Pretendard','Malgun Gothic',sans-serif;max-width:860px;margin:0 auto;padding:20px;color:#1b1b1b;background:#f6f6f3;line-height:1.7}}
.card{{background:#fff;border-radius:14px;padding:18px 20px;margin:14px 0;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
.k{{font-size:13px;color:#777;font-weight:700;letter-spacing:.02em}}
.title{{font-size:21px;font-weight:800;margin-top:4px}}
img{{width:100%;border-radius:10px;display:block}}
h2{{font-size:17px;margin:26px 0 6px;padding-top:12px;border-top:1px solid #e3e3df}}
.lab{{display:inline-block;font-size:12px;font-weight:800;background:#1b1b1b;color:#fff;border-radius:6px;padding:1px 8px;margin-top:6px}}
.lab.scr{{background:#8a8a86}}
.say{{font-size:16.5px;margin:6px 0 10px}}
.li{{font-size:14px;color:#555;padding-left:12px;border-left:3px solid #ddd;margin:3px 0}}
.meta{{font-size:14px;color:#555}}
</style></head><body>
<div class="card"><div class="k">① 제목</div><div class="title">{html.escape(title)}</div></div>
<div class="card"><div class="k">② 썸네일</div><img src="data:image/jpeg;base64,{thumb}" alt="썸네일"></div>
<div class="card"><div class="k">③ 대본</div><div class="meta">대사 {chars:,}자 · 예상 길이 약 {chars/6.9/60:.1f}분(+장면 사이 쉼) · 목소리 로직남</div>
{''.join(out)}</div>
</body></html>"""
dst = d / f"컨펌요청_{ep}.html"
dst.write_text(page, encoding="utf-8")
print(dst, chars)
