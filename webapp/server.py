# -*- coding: utf-8 -*-
"""한성쇼케이스 정보 유튜브 자동화 웹앱 서버 (127.0.0.1:47870, 경로 앞머리 /hansung).
파이썬 표준 라이브러리만 사용 (http.server.ThreadingHTTPServer + BaseHTTPRequestHandler).
"""
import html
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WEBAPP = Path(__file__).resolve().parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from hy import common as C  # noqa: E402
from hy import drive as D   # noqa: E402
from hy import episodes as E  # noqa: E402
from hy import stages as S  # noqa: E402

HOST = "127.0.0.1"
PORT = 47870
PREFIX = "/hansung"
DRIVE_STATE_FILE = C.STATE / "drive_status.json"


def esc(v, quote=False):
    return html.escape(str(v if v is not None else ""), quote=quote)


CSS = """
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#0E0F12;color:#F2F3F5;font:16px/1.65 -apple-system,'Pretendard','Malgun Gothic',sans-serif;padding-top:66px;padding-bottom:84px}
a{color:#D4F25A;text-decoration:none}
.wrap{max-width:980px;margin:0 auto;padding:0 16px}
header.top{position:fixed;top:0;left:0;right:0;z-index:20;display:flex;align-items:center;gap:12px;background:#0E0F12f2;border-bottom:1px solid #2a2c33;padding:0 20px;height:56px}
header.top .lg{font-size:19px;font-weight:900;color:#D4F25A;white-space:nowrap}
header.top .mdb{font-size:13px;font-weight:900;border-radius:999px;padding:3px 10px;background:#D4F25A;color:#0E0F12;white-space:nowrap}
header.top .pg{font-size:17px;font-weight:800;color:#F2F3F5;margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
nav.bot{position:fixed;left:0;right:0;bottom:0;z-index:20;background:#14151a;border-top:1px solid #2a2c33;display:flex;justify-content:center;gap:8px;padding:6px 12px}
nav.bot a{flex:1;max-width:240px;min-height:48px;display:flex;align-items:center;justify-content:center;gap:6px;border-radius:12px;color:#c9cbd1;font-weight:800;font-size:15px;background:#1b1d24}
nav.bot a.on{background:#D4F25A;color:#0E0F12}
h1{font-size:23px;margin:18px 0 8px;font-weight:900;word-break:keep-all}
h2{font-size:18px;margin:22px 0 10px;color:#D4F25A;font-weight:800}
h3{font-size:18px;margin:20px 0 6px;color:#D4F25A;padding-top:12px;border-top:1px solid #262932}
h4{font-size:16px;margin:14px 0 4px;color:#e4e7ee}
.card{background:#17181d;border-radius:16px;padding:16px;margin:12px 0;border:1px solid #23252c}
.srcbox{border:2px solid #D4F25A}
.muted{color:#bcc0c8;font-size:14px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.r2{display:flex;gap:10px}.r2>*{flex:1}
@media(max-width:680px){.r2{flex-direction:column}}
button,.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;font-size:16px;font-weight:800;border:0;border-radius:12px;padding:0 18px;background:#2a2c33;color:#fff;cursor:pointer;text-decoration:none}
button.pri,.btn.pri{background:#D4F25A;color:#0E0F12}
button.ok,.btn.ok{background:#1f7a4a;color:#fff}
button.dan,.btn.dan{background:#7a2a2a;color:#fff}
button.sm,.btn.sm{min-height:38px;font-size:14px;padding:0 14px;border-radius:10px}
button:disabled{opacity:.4;cursor:not-allowed}
input,textarea,select{width:100%;min-height:46px;font-size:16px;background:#0E0F12;color:#fff;border:1px solid #3a3d46;border-radius:12px;padding:10px 12px;margin:6px 0;font-family:inherit}
textarea{min-height:92px;resize:vertical}
.bd{display:inline-block;padding:4px 12px;border-radius:99px;font-size:14px;font-weight:800;background:#2a2c33;color:#d0d2d8}
.bd.wait{background:#D4F25A;color:#0E0F12}
.bd.fix{background:#a32d2d;color:#fff}
.bd.ok{background:#1f7a4a;color:#fff}
.bd.mk{background:#4a3d12;color:#ffe08a}
.bd.done{background:#2f5fa8;color:#fff}
.bd.unk{background:#2a2c33;color:#bcc0c8}
.steps{display:flex;gap:5px;margin:10px 0}.steps i{flex:1;height:8px;border-radius:4px;background:#2a2c33}.steps i.on{background:#1f7a4a}.steps i.cur{background:#D4F25A;animation:bl 1s infinite alternate}.steps i.err{background:#a32d2d}
@keyframes bl{from{opacity:.35}to{opacity:1}}
.ep-row{display:grid;grid-template-columns:220px 1fr;gap:16px;align-items:center}
@media(max-width:680px){.ep-row{grid-template-columns:1fr}}
.ep-row img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:12px;background:#000;border:1px solid #2a2c33}
.thumb-big{width:100%;max-width:760px;aspect-ratio:16/9;object-fit:cover;border-radius:14px;display:block;background:#000;border:1px solid #2e323d;margin:10px 0}
.alt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px;margin-top:10px}
.alt-grid img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;background:#000}
details{background:#14161b;border:1px solid #262932;border-radius:12px;margin:10px 0}
summary{min-height:46px;display:flex;align-items:center;padding:0 14px;font-weight:800;font-size:15px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:'펼치기 ▾';margin-left:auto;color:#bcc0c8;font-size:13px}
details[open]>summary::after{content:'접기 ▴'}
details .in{padding:0 14px 14px}
.lab{display:inline-block;font-size:12px;font-weight:900;background:#2a2c33;color:#fff;border-radius:6px;padding:2px 9px;margin-top:8px}
.lab.say{background:#D4F25A;color:#0E0F12}
.lab.scr{background:#3a4252;color:#dbe4f3}
.sayp{font-size:16.5px;line-height:1.75;margin:6px 0 12px;color:#f3f4f6}
.li{font-size:14.5px;color:#c2c7d2;padding-left:12px;border-left:3px solid #353945;margin:4px 0}
.mdh1{font-size:18px;font-weight:900;color:#D4F25A;margin-bottom:6px}
pre.log{white-space:pre-wrap;word-break:break-word;background:#0b0c0e;border:1px solid #252830;border-radius:10px;padding:10px 12px;font:13px/1.55 Consolas,'Malgun Gothic',monospace;color:#cfd4df;max-height:220px;overflow:auto;margin:8px 0 0}
.vplayer{width:100%;max-width:860px;aspect-ratio:16/9;background:#000;border-radius:14px;display:block;margin:10px auto}
.toast{position:fixed;top:68px;left:50%;transform:translateX(-50%);background:#D4F25A;color:#0E0F12;padding:13px 22px;border-radius:12px;font-weight:900;font-size:16px;display:none;z-index:50;box-shadow:0 8px 26px rgba(0,0,0,.6)}
.toast.err{background:#ff8a8a;color:#111}
"""

JS = """
function toast(msg, err){
  var el=document.getElementById('toast');
  if(!el)return;
  el.textContent=msg;
  el.className='toast'+(err?' err':'');
  el.style.display='block';
  clearTimeout(window._tt);
  window._tt=setTimeout(function(){el.style.display='none'}, 3400);
}
async function api(path, body, after){
  try{
    var r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
    var j=await r.json();
    if(!j.ok){toast(j.error||'요청 실패',true);return j;}
    if(j.message)toast(j.message,false);
    if(after==='reload')setTimeout(function(){location.reload()}, 500);
    else if(typeof after==='string' && after.startsWith('/'))setTimeout(function(){location.href=after}, 450);
    return j;
  }catch(e){
    toast('연결 오류: '+e, true);
    return null;
  }
}
"""


def page_wrap(title, body_html, nav="home", cur_ep="ep01", auto_poll_sec=0):
    poll_js = ""
    if auto_poll_sec > 0:
        poll_js = f"setTimeout(function(){{if(!document.activeElement||['INPUT','TEXTAREA','SELECT'].indexOf(document.activeElement.tagName)<0)location.reload();}}, {int(auto_poll_sec * 1000)});"
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · 한성쇼케이스 유튜브</title>
<style>{CSS}</style>
</head><body>
<header class="top">
  <a href="{PREFIX}" class="lg">한성쇼케이스 유튜브</a>
  <span class="mdb">16:9 롱폼</span>
  <div class="pg">{esc(title)}</div>
</header>
<div id="toast" class="toast"></div>
<div class="wrap">{body_html}</div>
<nav class="bot">
  <a href="{PREFIX}" class="{'on' if nav=='home' else ''}">🏠 홈 · 회차 목록</a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}" class="{'on' if nav=='ep' else ''}">📋 {esc(cur_ep.upper())} 묶음 · 컨펌</a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}/produce" class="{'on' if nav=='produce' else ''}">🎬 {esc(cur_ep.upper())} 제작 8단계</a>
</nav>
<script>var P='{PREFIX}';{JS}{poll_js}</script>
</body></html>"""


# ---------------- 1) 홈 화면 ----------------

def render_home():
    eps = E.list_eps()
    known = D.known_ids()
    drv = C.read_json(DRIVE_STATE_FILE, {}) or {}
    drv_running = drv.get("state") == "running"

    drv_info = ""
    if drv.get("msg"):
        drv_info += f"<div style='margin-top:10px;font-weight:800;color:#D4F25A'>{esc(drv.get('msg'))}</div>"
    if drv.get("folders"):
        rows = []
        for f in drv["folders"]:
            if f.get("error"):
                rows.append(f"<div class='li' style='color:#ff8a8a'>폴더 {esc(f['folder'][:8])}: 오류 — {esc(f['error'])}</div>")
            else:
                new_names = ", ".join(n for _, n in (f.get("new") or [])[:8])
                extra = f" ({new_names})" if new_names else ""
                rows.append(f"<div class='li'>폴더 <b>{esc(f.get('note') or f['folder'][:8])}</b>: 전체 {int(f.get('total') or 0)}개 · <b>새 파일 {len(f.get('new') or [])}개</b>{esc(extra)}</div>")
        drv_info += "".join(rows)
    if drv.get("log"):
        drv_info += f"<pre class='log'>{esc(drv['log'])}</pre>"

    drive_card = f"""
    <div class="card srcbox">
      <div class="row" style="justify-content:space-between">
        <div>
          <div style="font-size:19px;font-weight:900;color:#D4F25A">☁ 구글 드라이브 소재 영상 확인 · 받기</div>
          <div class="muted">PIPELINE.md 에 등록된 드라이브 폴더에서 <code>source/ids.txt</code>(현재 {len(known)}개 보관 중)에 없는 새 영상만 <code>source/drive_*</code> 로 원본 그대로 받습니다.</div>
        </div>
        <div class="row">
          <button type="button" class="sm" onclick="toast('드라이브 폴더를 확인하는 중...');api(P+'/api/drive/check',{{}},'reload')" {"disabled" if drv_running else ""}>🔍 드라이브 새 영상 확인</button>
          <button type="button" class="pri sm" onclick="if(confirm('ids.txt 에 없는 새 영상을 드라이브에서 내려받을까요?'))api(P+'/api/drive/download',{{}},'reload')" {"disabled" if drv_running else ""}>⬇ 새 영상 받기</button>
        </div>
      </div>
      {drv_info}
    </div>
    """

    ep_cards = []
    for ep in eps:
        s = E.summary(ep)
        mins = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
        th_html = (
            f'<a href="{PREFIX}/ep/{esc(ep)}"><img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={int(s["mtime"])}" alt="{esc(ep)}"></a>'
            if s["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일 없음</div>'
        )
        ep_cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="margin-bottom:6px">
                <b style="font-size:18px;color:#D4F25A">{esc(ep.upper())}</b>
                <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
                {"<span class='bd done'>final.mp4 완료</span>" if s["has_final"] else ""}
              </div>
              <div style="font-size:19px;font-weight:900;margin-bottom:6px;line-height:1.38">
                <a href="{PREFIX}/ep/{esc(ep)}" style="color:#fff">{esc(s['title'] or '(제목 없음)')}</a>
              </div>
              <div class="muted">대사 {s['chars']:,}자 · 예상 약 {mins}분 (초당 6.9자 기준)</div>
              <div class="muted" style="font-size:13px;margin-top:2px">{esc(s['status_line'])}</div>
              <div class="row" style="margin-top:12px">
                <a class="btn pri sm" href="{PREFIX}/ep/{esc(ep)}">📋 제목 · 썸네일 · 대본 컨펌</a>
                <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">🎬 제작 8단계 ({esc(s['status'])})</a>
              </div>
            </div>
          </div>
        </div>
        """)

    body = drive_card + f"<h2>회차별 묶음 목록 ({len(eps)}편)</h2>" + ("".join(ep_cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>")
    cur_ep = eps[0] if eps else "ep01"
    return page_wrap("한성쇼케이스 유튜브 자동화 홈", body, nav="home", cur_ep=cur_ep, auto_poll_sec=3 if drv_running else 0)


# ---------------- 2) 회차 상세 화면 (제목 + 썸네일 + 대본 + 컨펌/수정요청) ----------------

def render_ep_detail(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    md = E.read_script(ep)
    s = E.summary(ep)
    head_html, body_html = E.render_script_html(md)
    mins = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
    sec_total = int(round(s["chars"] / 6.9)) if s["chars"] else 0
    m_part, s_part = divmod(sec_total, 60)

    alts = E.thumb_alts(ep)
    alts_html = ""
    if alts:
        imgs = "".join(
            f'<div><img src="{PREFIX}/media/{esc(ep)}/{esc(fn)}" alt="{esc(fn)}"><div class="muted" style="font-size:12px;margin-top:4px">{esc(fn)}</div></div>'
            for fn in alts
        )
        alts_html = f'<details><summary>보관용 이전 썸네일 안 ({len(alts)}장)</summary><div class="in"><div class="alt-grid">{imgs}</div></div></details>'

    report_exists = (C.ep_dir(ep) / f"컨펌요청_{ep}.html").exists()
    report_link = f'<a class="btn sm" href="{PREFIX}/media/{esc(ep)}/컨펌요청_{esc(ep)}.html" target="_blank">📄 컨펌요청_{esc(ep)}.html 열기</a>' if report_exists else ""

    fb_items = E.feedback_list(ep)
    fb_html = ""
    if fb_items:
        rows = "".join(
            f"<div class='card' style='background:#13151a;margin:8px 0'><div style='font-weight:800;color:#D4F25A'>{esc(it['head'])}</div><div style='white-space:pre-wrap;margin-top:4px'>{esc(it['body'])}</div></div>"
            for it in reversed(fb_items)
        )
        fb_html = f"<h2>수정 요청 기록 ({len(fb_items)}건)</h2>{rows}"

    body = f"""
    <div class="card srcbox">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <b style="font-size:21px;color:#D4F25A">{esc(ep.upper())} 묶음 검토</b>
          <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
        </div>
        <div class="row">
          <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">🎬 제작 8단계 화면으로 →</a>
        </div>
      </div>
      <div class="muted" style="margin-top:6px">{esc(s['status_line'])}</div>
      <div class="row" style="margin-top:14px">
        <button type="button" class="pri" onclick="api(P+'/api/ep/confirm',{{ep:'{esc(ep)}'}},'reload')">✓ 제목 · 썸네일 · 대본 세 가지 모두 컨펌 완료</button>
        <button type="button" class="sm" onclick="api(P+'/api/ep/undo',{{ep:'{esc(ep)}'}},'reload')">↩ 직전 상태로 되돌리기</button>
        <button type="button" class="sm" onclick="api(P+'/api/ep/make_report',{{ep:'{esc(ep)}'}},'reload')">🔄 묶음 HTML 다시 만들기</button>
        {report_link}
      </div>
    </div>

    <div class="card">
      <div class="muted">① 유튜브 제목 (지식인사이드 형식)</div>
      <div style="font-size:22px;font-weight:900;margin-top:4px;line-height:1.4;color:#fff">{esc(s['title'] or '(제목 없음)')}</div>
    </div>

    <div class="card">
      <div class="muted">② 확정 썸네일 (1280×720 · <code>thumbnail.jpg</code>)</div>
      {f'<img class="thumb-big" src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={int(s["mtime"])}" alt="썸네일">' if s["has_thumb"] else '<div class="muted">thumbnail.jpg 파일이 없습니다.</div>'}
      {alts_html}
    </div>

    <div class="card">
      <div style="font-size:18px;font-weight:900;color:#D4F25A;margin-bottom:6px">✏ 부분 수정 요청 남기기 (전체 재작성 금지 · 지적한 부분만 수정)</div>
      <div class="muted" style="margin-bottom:8px">수정이 필요한 대상을 고르고 내용을 적으면 <code>episodes/{esc(ep)}/feedback.md</code> 에 기록되고 상태가 <b>수정 요청</b>으로 바뀝니다.</div>
      <div class="row">
        <select id="fb_target" style="width:160px;flex:0 0 160px">
          <option value="제목">제목</option>
          <option value="썸네일">썸네일</option>
          <option value="대본" selected>대본</option>
          <option value="기타">기타</option>
        </select>
        <input type="text" id="fb_text" placeholder="수정할 부분과 방향을 구체적으로 적어 주세요" style="flex:1">
        <button type="button" class="dan sm" onclick="var t=document.getElementById('fb_text').value.trim();if(!t){{toast('수정 요청 내용을 입력해 주세요',true);return;}}api(P+'/api/ep/feedback',{{ep:'{esc(ep)}',target:document.getElementById('fb_target').value,text:t}},'reload')">수정 요청 등록</button>
      </div>
    </div>

    {fb_html}

    <div class="card">
      <div class="row" style="justify-content:space-between;margin-bottom:8px">
        <div class="muted">③ 대본 (<code>episodes/{esc(ep)}/script.md</code> · 웹앱은 대본 본문을 수정하지 않고 상태 줄만 갱신합니다)</div>
        <div style="font-weight:800;color:#D4F25A">대사 {s['chars']:,}자 · 예상 약 {m_part}분 {s_part}초 ({mins}분)</div>
      </div>
      <details><summary>대본 머리말 / 구성 메모 보기</summary><div class="in">{head_html}</div></details>
      <div style="margin-top:12px">{body_html}</div>
    </div>
    """
    return page_wrap(f"{ep.upper()} 묶음 검토 · 컨펌", body, nav="ep", cur_ep=ep)


# ---------------- 3) 제작 8단계 화면 ----------------

def render_produce(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    s = E.summary(ep)
    st_list = S.get_stages_state(ep)
    can_run = s["status"] in S.ALLOWED_RUN_STATUSES
    any_running = any(x["state"] == "running" for x in st_list)

    bars = "".join(
        "<i class='%s'></i>" % ("on" if x["state"] == "done" else "cur" if x["state"] == "running" else "err" if x["state"] == "error" else "")
        for x in st_list
    )

    gate_banner = (
        f"<div class='card' style='background:#152419;border-color:#1f7a4a'><b>✓ 컨펌 완료 상태입니다.</b> 아래 제작 8단계를 순서대로 실행할 수 있습니다. (현재 상태: <b>{esc(s['status'])}</b>)</div>"
        if can_run
        else f"<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 아직 컨펌 전입니다 (현재 상태: {esc(s['status'])}).</b> <a href='{PREFIX}/ep/{esc(ep)}'>[{esc(ep.upper())} 묶음 · 컨펌 화면]</a>에서 제목·썸네일·대본을 먼저 <b>컨펌 완료</b>로 바꾼 뒤에 실행 버튼이 열립니다.</div>"
    )

    final_card = ""
    if s["has_final"]:
        final_p = C.ep_dir(ep) / "final.mp4"
        sz_mb = final_p.stat().st_size / 1e6
        mt = int(final_p.stat().st_mtime)
        final_card = f"""
        <div class="card srcbox">
          <div style="font-size:19px;font-weight:900;color:#D4F25A">🎬 최종 완성 영상 미리보기 (<code>episodes/{esc(ep)}/final.mp4</code> · {sz_mb:.1f} MB)</div>
          <video class="vplayer" controls preload="metadata" src="{PREFIX}/media/{esc(ep)}/final.mp4?t={mt}"></video>
        </div>
        """
    else:
        final_card = f"""
        <div class="card">
          <div style="font-weight:800;color:#bcc0c8">🎬 최종 영상 (<code>episodes/{esc(ep)}/final.mp4</code>)</div>
          <div class="muted" style="margin-top:4px">아직 생성된 <code>final.mp4</code> 파일이 없습니다. 8단계까지 완료되면 여기에 미리보기 플레이어가 표시됩니다.</div>
        </div>
        """

    st_Labels = {
        "waiting": ("대기 (준비됨)", "unk"),
        "not_ready": ("준비 안 됨", "unk"),
        "running": ("실행 중 ⏳", "mk"),
        "done": ("완료 ✓", "ok"),
        "error": ("실패", "fix"),
    }

    cards = []
    for x in st_list:
        num = x["num"]
        lab_txt, lab_cls = st_Labels.get(x["state"], (x["state"], "unk"))
        btn_disabled = "disabled" if (not can_run or x["state"] == "running" or not x["ready"]) else ""
        time_info = ""
        if x["started_at"]:
            time_info = f"시작: {esc(x['started_at'])}"
            if x["ended_at"]:
                time_info += f" · 종료: {esc(x['ended_at'])}"
        log_box = f"<details {'open' if x['state'] in ('running','error') else ''}><summary>단계 실행 로그 (s{num}.log)</summary><div class='in'><pre class='log'>{esc(x['log_tail'])}</pre></div></details>" if x["log_tail"] else ""

        cards.append(f"""
        <div class="card">
          <div class="row" style="justify-content:space-between">
            <div class="row">
              <b style="font-size:17px;color:#fff">{esc(x['title'])}</b>
              <span class="bd {lab_cls}">{esc(lab_txt)}</span>
            </div>
            <button type="button" class="pri sm" {btn_disabled} onclick="api(P+'/api/stage/run',{{ep:'{esc(ep)}',num:{num}}},'reload')">
              {"⏳ 실행 중..." if x["state"] == "running" else f"▶ {num}단계 실행"}
            </button>
          </div>
          <div class="muted" style="margin-top:4px">{esc(x['desc'])}</div>
          <div style="font-size:14px;margin-top:6px;color:{'#ff9d9d' if x['state']=='error' or not x['ready'] else '#9be6b2'}">상태 메모: {esc(x['msg'])}</div>
          {f"<div class='muted' style='font-size:12.5px;margin-top:2px'>{time_info}</div>" if time_info else ""}
          {log_box}
        </div>
        """)

    upload_card = f"""
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <div style="font-size:18px;font-weight:900">📺 유튜브 채널 업로드 (수동 승인 전용)</div>
          <div class="muted">자동 업로드 금지 규칙에 따라 사장님이 직접 버튼을 누르실 때만 동작합니다.</div>
        </div>
        <button type="button" class="sm" onclick="api(P+'/api/ep/upload_youtube',{{ep:'{esc(ep)}'}}) ">유튜브 업로드</button>
      </div>
    </div>
    """

    head = f"""
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <div style="font-size:20px;font-weight:900">{esc(ep.upper())} 제작 8단계 · {esc(s['title'])}</div>
          <div class="muted">회차 상태: <b>{esc(s['status'])}</b></div>
        </div>
        <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}">← 묶음 · 컨펌 화면</a>
      </div>
      <div class="steps">{bars}</div>
    </div>
    """
    body = head + gate_banner + final_card + "".join(cards) + upload_card
    return page_wrap(f"{ep.upper()} 제작 8단계", body, nav="produce", cur_ep=ep, auto_poll_sec=3 if any_running else 0)


# ---------------- 드라이브 백그라운드 작업 ----------------

def _drive_download_worker():
    logs = []

    def _log(m):
        logs.append(str(m))
        C.write_json(DRIVE_STATE_FILE, {"state": "running", "msg": str(m), "log": "\n".join(logs), "updated_at": C.now_iso()})

    try:
        _log("드라이브 새 영상 내려받기를 시작합니다...")
        got = D.download_new(log=_log)
        C.write_json(DRIVE_STATE_FILE, {
            "state": "done",
            "msg": f"드라이브 내려받기 완료 (새로 받은 파일 {got}개)",
            "log": "\n".join(logs),
            "updated_at": C.now_iso()
        })
    except Exception as e:
        logs.append("오류: " + str(e))
        C.write_json(DRIVE_STATE_FILE, {
            "state": "error",
            "msg": f"드라이브 내려받기 실패: {str(e)[:180]}",
            "log": "\n".join(logs),
            "updated_at": C.now_iso()
        })


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _same_origin_ok(self):
        for hdr in ("Origin", "Referer"):
            v = (self.headers.get(hdr) or "").strip()
            if v:
                p = urlparse(v)
                host = (p.hostname or "").lower()
                if host not in ("127.0.0.1", "localhost") and not host.endswith(".ts.net"):
                    return False
        return True

    def _send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, html_str, code=200):
        raw = html_str.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        pu = urlparse(self.path)
        path = pu.path.rstrip("/") or "/"
        qs = parse_qs(pu.query)

        if path == "/":
            self.send_response(302)
            self.send_header("Location", PREFIX)
            self.end_headers()
            return
        if path == PREFIX:
            return self._send_html(render_home())
        if path == PREFIX + "/health":
            return self._send_json({"ok": True, "service": "hansung_yt_webapp", "port": PORT, "episodes": E.list_eps()})
        if path == PREFIX + "/api/stages":
            ep = (qs.get("ep") or ["ep01"])[0]
            if not C.valid_ep(ep):
                return self._send_json({"ok": False, "error": "회차 없음"}, 404)
            return self._send_json({"ok": True, "ep": ep, "summary": E.summary(ep), "stages": S.get_stages_state(ep)})

        if path.startswith(PREFIX + "/ep/"):
            rest = path[len(PREFIX + "/ep/"):].split("/")
            ep = rest[0]
            if len(rest) == 1:
                return self._send_html(render_ep_detail(ep))
            if len(rest) == 2 and rest[1] == "produce":
                return self._send_html(render_produce(ep))

        if path.startswith(PREFIX + "/media/"):
            rel = path[len(PREFIX + "/media/"):]
            parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            if len(parts) >= 2 and C.valid_ep(parts[0]):
                base = C.ep_dir(parts[0]).resolve()
                fpath = (base / "/".join(parts[1:])).resolve()
                if fpath.is_file() and (base in fpath.parents or fpath == base):
                    ctype = mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
                    data = fpath.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
            self.send_error(404)
            return

        self.send_response(302)
        self.send_header("Location", PREFIX)
        self.end_headers()

    def do_POST(self):
        if not self._same_origin_ok():
            return self._send_json({"ok": False, "error": "로컬(127.0.0.1) 요청만 허용됩니다."}, 403)
        pu = urlparse(self.path)
        path = pu.path.rstrip("/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw or "{}")

            if path == PREFIX + "/api/drive/check":
                res = D.check()
                new_cnt = sum(len(r.get("new") or []) for r in res)
                msg = f"드라이브 확인 완료: 새 파일 {new_cnt}개" if new_cnt else "드라이브 확인 완료: 새로 올라온 파일이 없습니다 (모두 ids.txt 에 있음)."
                C.write_json(DRIVE_STATE_FILE, {"state": "done", "msg": msg, "folders": res, "updated_at": C.now_iso()})
                return self._send_json({"ok": True, "folders": res, "new_count": new_cnt, "message": msg})

            if path == PREFIX + "/api/drive/download":
                cur = C.read_json(DRIVE_STATE_FILE, {}) or {}
                if cur.get("state") == "running":
                    return self._send_json({"ok": True, "message": "이미 내려받는 중입니다."})
                threading.Thread(target=_drive_download_worker, daemon=True).start()
                return self._send_json({"ok": True, "message": "드라이브 새 영상 내려받기를 시작했습니다."})

            if path == PREFIX + "/api/ep/confirm":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                new_line = E.set_status(ep, "컨펌 완료", "제목·썸네일·대본 컨펌, 제작 8단계 진행 가능")
                return self._send_json({"ok": True, "status_line": new_line, "message": f"{ep.upper()} 컨펌 완료로 상태 줄을 변경했습니다."})

            if path == PREFIX + "/api/ep/undo":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                ok, msg = E.undo_status(ep)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/ep/feedback":
                ep = data.get("ep") or ""
                target = str(data.get("target") or "대본").strip()
                text = str(data.get("text") or "").strip()
                if not C.valid_ep(ep) or not text:
                    return self._send_json({"ok": False, "error": "회차와 수정 요청 내용을 확인해 주세요."})
                E.add_feedback(ep, target, text)
                new_line = E.set_status(ep, "수정 요청", f"{target}: {text[:45]}")
                return self._send_json({"ok": True, "status_line": new_line, "message": f"{ep.upper()} 수정 요청을 기록했습니다."})

            if path == PREFIX + "/api/ep/make_report":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                r = subprocess.run(
                    [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    cwd=str(C.ROOT), env=C.env(), timeout=30
                )
                if r.returncode != 0:
                    return self._send_json({"ok": False, "error": (r.stderr or r.stdout or "실패")[:200]})
                return self._send_json({"ok": True, "message": f"컨펌요청_{ep}.html 묶음 파일을 다시 만들었습니다."})

            if path == PREFIX + "/api/stage/run":
                ep = data.get("ep") or ""
                num = int(data.get("num") or 0)
                ok, msg = S.start_stage(ep, num)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/ep/upload_youtube":
                return self._send_json({
                    "ok": True,
                    "message": "유튜브 자동 업로드는 아직 연결되지 않았습니다 (사장님 별도 지시 시에만 수동 업로드 진행)."
                })

            return self._send_json({"ok": False, "error": f"알 수 없는 요청: {path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            return self._send_json({"ok": False, "error": str(e)[:240]}, 200)


def main():
    C.STATE.mkdir(parents=True, exist_ok=True)
    C.LOGS.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Hansung YouTube WebApp listening on http://{HOST}:{PORT}{PREFIX}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
