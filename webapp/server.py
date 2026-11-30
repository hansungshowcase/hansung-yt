# -*- coding: utf-8 -*-
"""한성쇼케이스 정보 유튜브 자동화 웹앱 서버 (127.0.0.1:47870, 경로 앞머리 /hansung).
파이썬 표준 라이브러리만 사용 (http.server.ThreadingHTTPServer + BaseHTTPRequestHandler).
핵심 흐름:
1. 구글 드라이브 폴더(1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj 등)에 새 영상이 들어오면 자동으로 감지해 source/drive_*/ 로 내려받고 SDR 미리보기 스틸을 생성한다.
2. 홈 화면에서 드라이브/보관함 영상을 미리보기로 보며 원하는 영상들을 체크해 선택하고 키워드(주제)를 입력하면,
   선택한 영상 스틸 + 키워드를 기반으로 ① 제목 후보 5개 ② 1280x720 지식인사이드 썸네일 시안 3종(A/B/C) ③ 6단 구조 대본을 자동 생성한다.
3. 회차 화면에서 반드시 순서대로 하나씩 컨펌(① 제목 컨펌 → ② 썸네일 컨펌 → ③ 대본 컨펌)해야 다음 단계가 열리고,
   3단계 대본 컨펌까지 끝나야 ④ 1~8단계 순차 영상 편집(final.mp4 제작)으로 넘어간다.
"""
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

WEBAPP = Path(__file__).resolve().parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from hy import common as C     # noqa: E402
from hy import drive as D      # noqa: E402
from hy import episodes as E   # noqa: E402
from hy import generator as G  # noqa: E402
from hy import rules as R      # noqa: E402
from hy import stages as S     # noqa: E402
from hy import youtube as Y    # noqa: E402

HOST = "127.0.0.1"
PORT = 47870
PREFIX = "/hansung"
DRIVE_STATE_FILE = C.STATE / "drive_status.json"
DRIVE_SYNC_INTERVAL_SEC = 180  # 3분마다 드라이브 폴더 자동 감시 & 새 영상 자동 수집


def esc(v, quote=False):
    return html.escape(str(v if v is not None else ""), quote=quote)


CSS = """
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#0E0F12;color:#F2F3F5;font:15.5px/1.65 -apple-system,'Pretendard','Malgun Gothic',sans-serif;padding-top:62px;padding-bottom:84px}
a{color:#D4F25A;text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:0 18px}
header.top{position:fixed;top:0;left:0;right:0;z-index:25;display:flex;align-items:center;gap:12px;background:#0E0F12f5;border-bottom:1px solid #252830;padding:0 18px;height:56px}
header.top .lg{font-size:18px;font-weight:900;color:#D4F25A;white-space:nowrap}
header.top .mdb{font-size:12.5px;font-weight:900;border-radius:999px;padding:3px 10px;background:#D4F25A;color:#0E0F12;white-space:nowrap}
header.top .pg{font-size:15.5px;font-weight:800;color:#F2F3F5;margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* 사이드바 (데스크톱 좌측 250px 고정, 모바일 하단 탭바) */
nav.side{position:fixed;left:0;right:0;bottom:0;z-index:30;background:#121318;border-top:1px solid #262932;display:flex;overflow-x:auto;padding:6px 8px;gap:6px}
nav.side::-webkit-scrollbar{display:none}
nav.side .brand,nav.side .sec-lbl,nav.side .side-ep,nav.side .side-acct{display:none}
nav.side a.nav-it{flex:1 0 auto;min-width:68px;min-height:50px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;border-radius:11px;color:#c5c8d1;font-weight:800;font-size:12.5px;background:#181a22;padding:4px 8px;white-space:nowrap}
nav.side a.nav-it .ic{font-size:18px;line-height:1.1}
nav.side a.nav-it .sub{display:none}
nav.side a.nav-it.on{background:#D4F25A;color:#0E0F12}

@media(min-width:1024px){
  body{padding-left:256px;padding-top:22px;padding-bottom:36px}
  header.top{display:none}
  nav.side{top:0;bottom:0;right:auto;width:256px;flex-direction:column;justify-content:flex-start;padding:20px 14px;border-top:0;border-right:1px solid #252830;overflow-y:auto;overflow-x:hidden;background:#0b0c0f;gap:5px}
  nav.side .brand{display:block;padding:2px 8px 14px;border-bottom:1px solid #22252e;margin-bottom:6px}
  nav.side .brand .b-title{font-size:20px;font-weight:900;color:#D4F25A;letter-spacing:-.4px;display:block}
  nav.side .brand .b-sub{display:inline-block;margin-top:5px;font-size:12px;font-weight:900;background:#D4F25A;color:#0E0F12;padding:2px 9px;border-radius:99px}
  nav.side .sec-lbl{display:block;font-size:11.5px;font-weight:900;color:#7f8594;letter-spacing:.5px;padding:10px 8px 3px;text-transform:uppercase}
  nav.side a.nav-it{flex:none;width:100%;min-height:44px;flex-direction:row;justify-content:flex-start;gap:10px;padding:0 12px;font-size:14.5px;background:#14161c;border:1px solid transparent;transition:all .12s}
  nav.side a.nav-it:hover{background:#1b1e26;border-color:#2e323f}
  nav.side a.nav-it .ic{font-size:18px;width:22px;text-align:center}
  nav.side a.nav-it .sub{display:inline-block;margin-left:auto;font-size:11.5px;font-weight:800;padding:1px 7px;border-radius:99px;background:#232630;color:#cfd3dc}
  nav.side a.nav-it.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
  nav.side a.nav-it.on .sub{background:#0E0F12;color:#D4F25A}
  nav.side .side-ep{display:block;margin-top:8px;padding-top:10px;border-top:1px solid #22252e}
  nav.side .side-ep-list{display:flex;flex-wrap:wrap;gap:6px;padding:4px 6px}
  nav.side .side-ep-list a{font-size:12.5px;font-weight:800;padding:4px 10px;border-radius:8px;background:#171920;color:#cfd3dc;border:1px solid #282b36}
  nav.side .side-ep-list a.on{background:#232914;color:#D4F25A;border-color:#D4F25A}
  nav.side .side-acct{display:block;margin-top:auto;padding-top:12px}
  .toast{left:calc(50% + 128px)!important}
}

.page-hd{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;padding:6px 0 14px;border-bottom:1px solid #232630;margin-bottom:14px}
.page-hd h1{font-size:24px;margin:0;font-weight:900;color:#fff;letter-spacing:-.4px}
.page-hd .ph-sub{color:#aeb3be;font-size:14px;margin-top:2px}

.kpi-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:12px 0}
@media(max-width:780px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi-card{background:#15171d;border:1px solid #252832;border-radius:14px;padding:14px 16px}
.kpi-card .k-lbl{font-size:13px;color:#aeb3be;font-weight:700}
.kpi-card .k-val{font-size:25px;font-weight:900;color:#D4F25A;margin:4px 0 2px}
.kpi-card .k-sub{font-size:12.5px;color:#8e94a2}

h1{font-size:23px;margin:18px 0 8px;font-weight:900;word-break:keep-all}
h2{font-size:18px;margin:22px 0 10px;color:#D4F25A;font-weight:800}
h3{font-size:18px;margin:16px 0 6px;color:#D4F25A;padding-top:10px;border-top:1px solid #262932}
h4{font-size:16px;margin:14px 0 4px;color:#e4e7ee}
.card{background:#17181d;border-radius:16px;padding:16px;margin:12px 0;border:1px solid #23252c}
.srcbox{border:2px solid #D4F25A}
.muted{color:#bcc0c8;font-size:14px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.r2{display:flex;gap:10px}.r2>*{flex:1}
@media(max-width:680px){.r2{flex-direction:column}}
button,.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;font-size:15px;font-weight:800;border:0;border-radius:12px;padding:0 16px;background:#2a2c33;color:#fff;cursor:pointer;text-decoration:none;gap:6px}
button.pri,.btn.pri{background:#D4F25A;color:#0E0F12}
button.ok,.btn.ok{background:#1f7a4a;color:#fff}
button.dan,.btn.dan{background:#7a2a2a;color:#fff}
button.sm,.btn.sm{min-height:36px;font-size:13.5px;padding:0 13px;border-radius:10px}
button:disabled{opacity:.4;cursor:not-allowed}
input,textarea,select{width:100%;min-height:44px;font-size:15px;background:#0E0F12;color:#fff;border:1px solid #3a3d46;border-radius:12px;padding:9px 12px;margin:5px 0;font-family:inherit}
input[type=checkbox],input[type=radio]{width:18px;height:18px;min-height:18px;margin:0;accent-color:#D4F25A}
textarea{min-height:84px;resize:vertical}
.bd{display:inline-block;padding:4px 11px;border-radius:99px;font-size:13px;font-weight:800;background:#2a2c33;color:#d0d2d8;white-space:nowrap}
.bd.wait{background:#D4F25A;color:#0E0F12}
.bd.fix{background:#a32d2d;color:#fff}
.bd.ok{background:#1f7a4a;color:#fff}
.bd.mk{background:#4a3d12;color:#ffe08a}
.bd.done{background:#2f5fa8;color:#fff}
.bd.unk{background:#2a2c33;color:#bcc0c8}
.steps{display:flex;gap:5px;margin:10px 0}.steps i{flex:1;height:8px;border-radius:4px;background:#2a2c33}.steps i.on{background:#1f7a4a}.steps i.cur{background:#D4F25A;animation:bl 1s infinite alternate}.steps i.err{background:#a32d2d}
@keyframes bl{from{opacity:.35}to{opacity:1}}
.ep-row{display:grid;grid-template-columns:250px 1fr;gap:16px;align-items:center}
@media(max-width:680px){.ep-row{grid-template-columns:1fr}}
.ep-row img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:12px;background:#000;border:1px solid #2a2c33}
.thumb-big{width:100%;max-width:760px;aspect-ratio:16/9;object-fit:cover;border-radius:14px;display:block;background:#000;border:1px solid #2e323d;margin:10px 0}
.alt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;margin-top:10px}
.alt-grid img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;background:#000;border:2px solid transparent}
.alt-grid .v-on img{border-color:#D4F25A}
details{background:#14161b;border:1px solid #262932;border-radius:14px;margin:10px 0}
details.stage-box{background:#17181d;border:1px solid #2a2d38}
details.stage-box[open]{border-color:#D4F25A}
details.acct{background:#12141a;border:1px solid #252832;margin:0 0 14px}
summary{min-height:46px;display:flex;align-items:center;gap:8px;padding:0 14px;font-weight:800;font-size:15px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:'펼치기 ▾';margin-left:auto;color:#bcc0c8;font-size:13px;white-space:nowrap}
details[open]>summary::after{content:'접기 ▴'}
details .in{padding:0 14px 14px}
.acct-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px;margin-top:6px}
.acct-item{background:#181a21;border:1px solid #262933;border-radius:10px;padding:8px 11px;font-size:13px}
.rule-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:8px;margin-top:8px}
.rule-item{background:#121419;border:1px solid #252833;border-radius:10px;padding:9px 12px;font-size:13.5px}
.rule-item.pass{border-left:4px solid #1f7a4a}
.rule-item.warn{border-left:4px solid #d49b2a}
.cand-list{display:flex;flex-direction:column;gap:7px;margin:8px 0}
.cand-item{display:flex;align-items:center;gap:10px;background:#12141a;border:1px solid #282b36;border-radius:11px;padding:10px 12px;cursor:pointer}
.cand-item.on{border-color:#D4F25A;background:#1c2015}
.drv-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(195px,1fr));gap:10px;max-height:460px;overflow:auto;padding:10px;background:#101217;border:1px solid #262933;border-radius:12px;margin:6px 0}
.drv-grid.full{max-height:none}
.drv-card{display:flex;flex-direction:column;gap:6px;font-size:13px;background:#171a22;padding:8px;border-radius:10px;border:2px solid #252936;cursor:pointer;position:relative}
.drv-card:has(input:checked){border-color:#D4F25A;background:#1c2016}
.drv-card img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:7px;background:#0a0b0e}
.sec-card{background:#12141a;border:1px solid #252833;border-radius:12px;padding:12px 14px;margin:10px 0}
.step-flow{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}
@media(max-width:680px){.step-flow{grid-template-columns:repeat(2,1fr)}}
.sf-box{background:#13151b;border:1px solid #282b36;border-radius:12px;padding:10px 12px}
.sf-box.cur{border:2px solid #D4F25A;background:#1b1f14}
.sf-box.done{border-color:#1f7a4a;background:#122118}
.ep-tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}
.ep-tabs a{padding:7px 15px;border-radius:10px;background:#171920;border:1px solid #282c37;color:#cfd3dc;font-weight:800;font-size:14px}
.ep-tabs a.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
.lab{display:inline-block;font-size:12px;font-weight:900;background:#2a2c33;color:#fff;border-radius:6px;padding:2px 9px;margin-top:8px}
.lab.say{background:#D4F25A;color:#0E0F12}
.lab.scr{background:#3a4252;color:#dbe4f3}
.sayp{font-size:16px;line-height:1.75;margin:6px 0 10px;color:#f3f4f6;white-space:pre-wrap}
.li{font-size:14.5px;color:#c2c7d2;padding-left:12px;border-left:3px solid #353945;margin:4px 0}
.mdh1{font-size:18px;font-weight:900;color:#D4F25A;margin-bottom:6px}
pre.log{white-space:pre-wrap;word-break:break-word;background:#0b0c0e;border:1px solid #252830;border-radius:10px;padding:10px 12px;font:13px/1.55 Consolas,'Malgun Gothic',monospace;color:#cfd4df;max-height:220px;overflow:auto;margin:8px 0 0}
.vplayer{width:100%;max-width:860px;aspect-ratio:16/9;background:#000;border-radius:14px;display:block;margin:10px auto}
.toast{position:fixed;top:24px;left:50%;transform:translateX(-50%);background:#D4F25A;color:#0E0F12;padding:13px 22px;border-radius:12px;font-weight:900;font-size:15.5px;display:none;z-index:80;box-shadow:0 8px 26px rgba(0,0,0,.6)}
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
  window._tt=setTimeout(function(){el.style.display='none'}, 3800);
}
async function api(path, body, after){
  try{
    var r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
    var j=await r.json();
    if(!j.ok){toast(j.error||'요청 실패',true);return j;}
    if(j.message)toast(j.message,false);
    if(after==='reload')setTimeout(function(){location.reload()}, 550);
    else if(typeof after==='string' && after.startsWith('/'))setTimeout(function(){location.href=after}, 500);
    return j;
  }catch(e){
    toast('연결 오류: '+e, true);
    return null;
  }
}
function copyTextById(id, label){
  var el=document.getElementById(id);
  if(!el)return;
  var txt=el.value||el.textContent||'';
  navigator.clipboard.writeText(txt).then(function(){
    toast((label||'텍스트')+'를 클립보드에 복사했습니다.');
  });
}
function updateSelectedCount(){
  var n=document.querySelectorAll('input[name="drv_vid"]:checked').length;
  var el=document.getElementById('sel_vid_cnt');
  if(el)el.textContent=n;
}
function selectFolderVids(folder, checked){
  document.querySelectorAll('input[name="drv_vid"]').forEach(function(c){
    if(!folder || c.getAttribute('data-folder')===folder) c.checked=checked;
  });
  updateSelectedCount();
}
function filterDriveCards(folder){
  document.querySelectorAll('.drv-card').forEach(function(card){
    var f=card.getAttribute('data-folder')||'';
    card.style.display=(!folder || f===folder)?'flex':'none';
  });
  document.querySelectorAll('.flt-btn').forEach(function(b){
    b.classList.toggle('pri', (b.getAttribute('data-f')||'')===folder);
  });
}
async function createEpisodeForm(ev){
  ev.preventDefault();
  var kw=document.getElementById('new_kw').value.trim();
  if(!kw){toast('키워드 또는 영상 주제를 입력해 주세요.', true);return;}
  var files=document.getElementById('new_files').files;
  var chks=document.querySelectorAll('input[name="drv_vid"]:checked');
  if(files.length===0 && chks.length===0){
    toast('사용할 드라이브 영상을 1개 이상 체크하거나 영상 파일을 올려 주세요.', true);
    return;
  }
  var btn=document.getElementById('btn_create_ep');
  btn.disabled=true;
  btn.textContent='⏳ 선택한 영상 분석 및 제목·썸네일·대본 생성 시작 중...';
  var fd=new FormData();
  fd.append('keyword', kw);
  fd.append('notes', document.getElementById('new_notes').value.trim());
  for(var i=0;i<files.length;i++){fd.append('videos', files[i]);}
  for(var k=0;k<chks.length;k++){fd.append('drive_files', chks[k].value);}
  try{
    var r=await fetch(P+'/api/ep/create_multipart', {method:'POST', body:fd});
    var j=await r.json();
    if(!j.ok){
      toast(j.error||'생성 실패', true);
      btn.disabled=false;
      btn.textContent='✨ 선택한 영상 + 키워드로 제목·썸네일·대본 생성';
      return;
    }
    toast(j.message||'새 회차 생성을 시작했습니다.');
    setTimeout(function(){location.href=P+'/ep/'+j.ep;}, 500);
  }catch(e){
    toast('업로드 오류: '+e, true);
    btn.disabled=false;
    btn.textContent='✨ 선택한 영상 + 키워드로 제목·썸네일·대본 생성';
  }
}
async function publishToYoutube(ep){
  var privEl=document.getElementById('yt_priv_'+ep);
  var priv=privEl?privEl.value:'unlisted';
  var tEl=document.getElementById('yt_title_'+ep);
  var dEl=document.getElementById('yt_desc_'+ep);
  var cEl=document.getElementById('yt_comm_'+ep);
  if(!confirm(ep.toUpperCase()+' 완성 영상을 유튜브에 ['+priv+'] 상태로 지금 업로드할까요?'))return;
  toast('유튜브로 영상·썸네일·댓글을 업로드하는 중입니다. 잠시만 기다려 주세요...');
  await api(P+'/api/ep/upload_youtube', {
    ep: ep,
    privacy: priv,
    title: tEl?tEl.value:'',
    description: dEl?dEl.value:'',
    comment: cEl?cEl.value:''
  }, 'reload');
}
"""


def render_connection_bar():
    """상단 외부 연동 · 채널 상태 표시줄."""
    conns = R.check_connections()
    ok_cnt = sum(1 for c in conns if c["ok"])
    yt_c = conns[0] if conns else {"ok": False, "detail": ""}
    dot = "🟢" if ok_cnt == len(conns) else "🟡"
    items = "".join(
        f"<div class='acct-item'><b>{'🟢' if c['ok'] else '🔴'} {esc(c['name'])}</b>"
        f"<div class='muted' style='font-size:12px;margin-top:2px'>{esc(c['detail'])}</div></div>"
        for c in conns
    )
    yt_badge = (
        f"<span class='bd ok'>📺 유튜브 채널 연결됨</span>"
        if yt_c["ok"]
        else f"<a href='{PREFIX}/accounts' class='bd fix' onclick='event.stopPropagation()'>🔴 유튜브 채널 미연동 · 연동하기 →</a>"
    )
    return f"""
    <details class="acct">
      <summary>
        <span>{dot} <b>계정 · 제작 엔진 연동 상태</b> ({ok_cnt}/{len(conns)} 정상)</span>
        {yt_badge}
      </summary>
      <div class="in">
        <div class="acct-grid">{items}</div>
        <div class="row" style="justify-content:flex-end;margin-top:8px">
          <a href="{PREFIX}/accounts" class="btn sm">🔗 계정 · 채널 연동 관리 화면 열기 →</a>
        </div>
      </div>
    </details>
    """


def render_ep_switcher(cur_ep, suffix=""):
    """회차 빠른 전환 탭바 (EP.01, EP.02...)."""
    eps = E.list_eps()
    if not eps:
        return ""
    tabs = []
    for e in eps:
        s = E.summary(e)
        on = "on" if e == cur_ep else ""
        tabs.append(
            f"<a href='{PREFIX}/ep/{esc(e)}{suffix}' class='{on}'>"
            f"{esc(e.upper())} · {esc((s['title'] or '기획중')[:20])} ({esc(s['status'])})</a>"
        )
    return f"<div class='ep-tabs'>{''.join(tabs)}</div>"


def page_wrap(title, body_html, nav="home", cur_ep="ep01", auto_poll_sec=0):
    poll_js = ""
    if auto_poll_sec > 0:
        poll_js = f"setTimeout(function(){{if(!document.activeElement||['INPUT','TEXTAREA','SELECT'].indexOf(document.activeElement.tagName)<0)location.reload();}}, {int(auto_poll_sec * 1000)});"
    conn_bar = render_connection_bar()
    eps = E.list_eps()
    if not cur_ep or cur_ep not in eps:
        cur_ep = eps[-1] if eps else "ep01"
    src_cnt = len(_list_drive_source_videos())
    hist = Y.list_publish_history()
    pub_cnt = sum(1 for h in hist if h["yt_state"] == "published")
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}

    ep_links = "".join(
        f"<a href='{PREFIX}/ep/{esc(e)}' class='{'on' if e == cur_ep else ''}'>{esc(e.upper())}</a>"
        for e in eps
    )
    side_acct_box = (
        f"<a href='{PREFIX}/accounts' style='display:block;background:#132218;border:1px solid #1f7a4a;border-radius:12px;padding:10px 12px;color:#fff'>"
        f"<div style='font-size:12px;color:#8de3a8;font-weight:800'>🟢 유튜브 채널 연결됨</div>"
        f"<div style='font-weight:900;font-size:14px;margin-top:2px'>{esc(yt_ch.get('title') or '한성쇼케이스')}</div></a>"
        if yt_ok
        else f"<a href='{PREFIX}/accounts' style='display:block;background:#261515;border:1px solid #a32d2d;border-radius:12px;padding:10px 12px;color:#fff'>"
             f"<div style='font-size:12px;color:#ff9d9d;font-weight:800'>🔴 유튜브 채널 미연동</div>"
             f"<div style='font-weight:800;font-size:13px;margin-top:2px;color:#D4F25A'>클릭해 채널 연동하기 →</div></a>"
    )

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
<nav class="side">
  <div class="brand">
    <a href="{PREFIX}" class="b-title">한성쇼케이스 유튜브</a>
    <span class="b-sub">16:9 롱폼 자동화 스튜디오</span>
  </div>

  <div class="sec-lbl">기획 · 소재</div>
  <a href="{PREFIX}" class="nav-it {'on' if nav=='home' else ''}">
    <span class="ic">📊</span><span>대시보드 · 현황</span><span class="sub">{len(eps)}편</span>
  </a>
  <a href="{PREFIX}/plan" class="nav-it {'on' if nav=='plan' else ''}">
    <span class="ic">✨</span><span>새 영상 기획 · 생성</span>
  </a>
  <a href="{PREFIX}/sources" class="nav-it {'on' if nav=='sources' else ''}">
    <span class="ic">📁</span><span>드라이브 소재 보관함</span><span class="sub">{src_cnt}</span>
  </a>

  <div class="sec-lbl">컨펌 · 영상 제작</div>
  <a href="{PREFIX}/ep/{esc(cur_ep)}" class="nav-it {'on' if nav=='ep' else ''}">
    <span class="ic">📋</span><span>단계별 컨펌 · 대본</span><span class="sub">{esc(cur_ep.upper())}</span>
  </a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}/produce" class="nav-it {'on' if nav=='produce' else ''}">
    <span class="ic">🎬</span><span>제작 8단계 · 편집</span><span class="sub">MP4</span>
  </a>

  <div class="sec-lbl">발행 · 계정 연동</div>
  <a href="{PREFIX}/history" class="nav-it {'on' if nav=='history' else ''}">
    <span class="ic">📜</span><span>발행 내역 · 업로드</span><span class="sub">{pub_cnt}/{len(eps)}</span>
  </a>
  <a href="{PREFIX}/accounts" class="nav-it {'on' if nav=='accounts' else ''}">
    <span class="ic">🔗</span><span>계정 · 엔진 연동</span><span class="sub">{'🟢' if yt_ok else '연동필요'}</span>
  </a>

  <div class="side-ep">
    <div class="sec-lbl" style="padding-top:0">회차 빠른 이동</div>
    <div class="side-ep-list">{ep_links}</div>
  </div>

  <div class="side-acct">{side_acct_box}</div>
</nav>
<div id="toast" class="toast"></div>
<div class="wrap">{conn_bar}{body_html}</div>
<script>var P='{PREFIX}';{JS}{poll_js}</script>
</body></html>"""


# ---------------- 공통: 드라이브 수집 영상 목록 ----------------

def _list_drive_source_videos():
    """source/drive_*/ 에 내려받은 영상들을 최신 폴더(1qP9F 우선) 순으로 정렬해 반환."""
    files = sorted(
        list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov")),
        key=lambda p: (0 if "1qP9F" in p.parent.name else 1, -p.stat().st_mtime, p.name)
    )
    seen = set()
    out = []
    for f in files:
        key = str(f.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        rel = str(f.relative_to(C.SOURCE)).replace("\\", "/")
        sz_mb = f.stat().st_size / 1e6
        th_name = f"{f.parent.name}__{f.stem}.jpg"
        has_th = (C.SOURCE / "thumbs" / th_name).exists()
        folder_label = "정육쇼케이스 신규폴더(1qP9F)" if "1qP9F" in f.parent.name else (
            "정육평대 폴더(10uD6)" if "10uD6" in f.parent.name else f.parent.name
        )
        out.append({
            "rel": rel,
            "name": f.name,
            "folder": f.parent.name,
            "folder_label": folder_label,
            "mb": sz_mb,
            "thumb": f"{PREFIX}/source_thumb/{esc(th_name)}" if has_th else "",
        })
    if not out:
        return C.read_json(C.SOURCE / "drive_catalog.json", []) or []
    return out


# ---------------- 1) 대시보드 (전체 현황 + 회차별 진행 카드) ----------------

def render_home():
    eps = E.list_eps()
    drv = C.read_json(DRIVE_STATE_FILE, {}) or {}
    drv_running = drv.get("state") == "running"
    src_vids = _list_drive_source_videos()
    hist = Y.list_publish_history()
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}

    ep_cards = []
    any_gen_running = False
    confirmed_cnt = 0
    final_cnt = 0
    pub_cnt = sum(1 for h in hist if h["yt_state"] == "published")

    for ep in reversed(eps):
        s = E.summary(ep)
        meta = G.get_meta(ep)
        cfm = meta.get("confirm") or {}
        c_title = bool(cfm.get("title"))
        c_thumb = bool(cfm.get("thumb"))
        c_script = bool(cfm.get("script"))
        c_cnt = sum([c_title, c_thumb, c_script])
        if c_cnt == 3:
            confirmed_cnt += 1
        if s["has_final"]:
            final_cnt += 1
        if meta.get("gen_state") == "running":
            any_gen_running = True
        st_list = S.get_stages_state(ep)
        bars = "".join(
            "<i class='%s'></i>" % ("on" if x["state"] == "done" else "cur" if x["state"] == "running" else "err" if x["state"] == "error" else "")
            for x in st_list
        )
        mins = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
        th_html = (
            f'<a href="{PREFIX}/ep/{esc(ep)}"><img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={int(s["mtime"])}" alt="{esc(ep)}"></a>'
            if s["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일 생성 중...</div>'
        )
        next_action_txt = (
            "1단계: 제목 컨펌 대기" if not c_title else
            "2단계: 썸네일 컨펌 대기" if not c_thumb else
            "3단계: 대본 컨펌 대기" if not c_script else
            "4단계: 컨펌 완료 (영상 편집 가능)"
        )
        rec = Y.get_publish_record(ep)
        yt_badge = (
            f"<a href='{esc(rec.get('url'))}' target='_blank' class='bd done'>📺 유튜브 게시 완료 ↗</a>"
            if rec.get("url")
            else ("<span class='bd ok'>🎬 final.mp4 제작완료 (업로드 가능)</span>" if s["has_final"] else "<span class='bd unk'>유튜브 미발행</span>")
        )
        ep_cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="margin-bottom:6px">
                <b style="font-size:18px;color:#D4F25A">{esc(ep.upper())}</b>
                <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
                <span class="bd {'ok' if c_cnt==3 else 'wait'}">순차 컨펌 {c_cnt}/3 · {esc(next_action_txt)}</span>
                {yt_badge}
              </div>
              <div style="font-size:19px;font-weight:900;margin-bottom:6px;line-height:1.38">
                <a href="{PREFIX}/ep/{esc(ep)}" style="color:#fff">{esc(s['title'] or '(제목 생성 중)')}</a>
              </div>
              <div class="muted">키워드: <b>{esc(meta.get('keyword') or '-')}</b> · 대사 {s['chars']:,}자 (약 {mins}분)</div>
              <div class="steps" title="제작 8단계 진행률">{bars}</div>
              <div class="row" style="margin-top:10px">
                <a class="btn pri sm" href="{PREFIX}/ep/{esc(ep)}">📋 {esc(next_action_txt)} →</a>
                <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">🎬 제작 8단계</a>
                <a class="btn sm" href="{PREFIX}/history">📜 발행 내역 · 업로드</a>
              </div>
            </div>
          </div>
        </div>
        """)

    acct_alert = (
        f"""<div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#8de3a8">🟢 한성쇼케이스 유튜브 채널 연동 완료: {esc(yt_ch.get('title'))} ({esc(yt_ch.get('custom_url') or yt_ch.get('channel_id'))})</b>
              <div class="muted">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 총 영상 {esc(yt_ch.get('video_count','0'))}개 · [발행 내역] 메뉴에서 완성된 영상을 바로 업로드할 수 있습니다.</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn sm">계정 설정 보기</a>
          </div>
        </div>"""
        if yt_ok
        else f"""<div class="card" style="background:#261717;border-color:#a32d2d">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#ff9d9d;font-size:16.5px">🔴 한성쇼케이스 유튜브 채널이 아직 연동되지 않았습니다</b>
              <div class="muted" style="margin-top:2px">기획·썸네일·음성·영상 편집 엔진(7종)은 모두 연결되어 있으나, 유튜브 자동 업로드를 위한 <b>한성쇼케이스 유튜브 계정 OAuth 연동</b>이 필요합니다.</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn pri sm">🔗 지금 유튜브 계정 연동하기 →</a>
          </div>
        </div>"""
    )

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📊 한성쇼케이스 유튜브 대시보드</h1>
        <div class="ph-sub">좌측 사이드바에서 [새 영상 기획] · [드라이브 소재 보관함] · [단계별 컨펌] · [제작 8단계] · [발행 내역] · [계정 연동]을 카테고리별로 관리하세요.</div>
      </div>
      <div class="row">
        <a href="{PREFIX}/plan" class="btn pri">✨ 새 영상 기획 · 만들기</a>
        <a href="{PREFIX}/history" class="btn">📜 발행 내역 보기</a>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="k-lbl">📁 드라이브 보관 영상</div>
        <div class="k-val">{len(src_vids)}개</div>
        <div class="k-sub">폴더 2곳 3분 주기 자동 수집</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📋 전체 기획 회차</div>
        <div class="k-val">{len(eps)}편</div>
        <div class="k-sub">3단계 컨펌 완료 {confirmed_cnt}편</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">🎬 영상 제작 완료 (MP4)</div>
        <div class="k-val">{final_cnt}편</div>
        <div class="k-sub">1920×1080 30fps SDR</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📺 유튜브 발행 완료</div>
        <div class="k-val">{pub_cnt}편</div>
        <div class="k-sub">{'채널 정상 연동됨' if yt_ok else '채널 OAuth 연동 대기'}</div>
      </div>
    </div>

    {acct_alert}

    <div class="row" style="justify-content:space-between;margin-top:18px">
      <h2 style="margin:0">회차별 진행 현황 ({len(eps)}편)</h2>
      <a href="{PREFIX}/plan" class="btn sm pri">+ 새 회차 추가 기획</a>
    </div>
    {"".join(ep_cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"}
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("대시보드 · 전체 현황", body, nav="home", cur_ep=cur_ep, auto_poll_sec=4 if (drv_running or any_gen_running) else 0)


# ---------------- 1-B) 새 영상 기획 · 생성 화면 (/hansung/plan) ----------------

def render_plan(preselect_rel=""):
    eps = E.list_eps()
    src_vids = _list_drive_source_videos()
    init_checked_cnt = 0
    drv_cards = []
    for i, v in enumerate(src_vids):
        is_chk = (v["rel"] == preselect_rel) if preselect_rel else (i < 6)
        if is_chk:
            init_checked_cnt += 1
        th_box = (
            f"<img src='{v['thumb']}' alt='{esc(v['name'])}' loading='lazy'>"
            if v["thumb"]
            else "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 영상 소재</div>"
        )
        drv_cards.append(f"""
        <label class="drv-card" data-folder="{esc(v['folder'], True)}">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:4px">
            <input type="checkbox" name="drv_vid" value="{esc(v['rel'], True)}" data-folder="{esc(v['folder'], True)}" {"checked" if is_chk else ""} onchange="updateSelectedCount()">
            <b style="font-size:13px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <span class="muted" style="font-size:11.5px">{v['mb']:.0f}MB</span>
          </div>
          <div class="row" style="justify-content:space-between;font-size:11.5px">
            <span class="muted">{esc(v['folder_label'])}</span>
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" onclick="event.stopPropagation()" style="font-size:11.5px">▶ 원본보기</a>
          </div>
        </label>
        """)

    drv_grid_html = "".join(drv_cards) or "<div class='muted' style='padding:14px'>수집된 드라이브 영상이 없습니다.</div>"
    body = f"""
    <div class="page-hd">
      <div>
        <h1>✨ 새 영상 기획 · 자동 생성</h1>
        <div class="ph-sub">드라이브 보관함에서 사용할 현장 영상을 고르고 키워드(주제)를 입력하면 ① 제목 5안 ② 1280×720 지식인사이드 썸네일 3종 ③ 6단 구조 대본을 자동 생성합니다.</div>
      </div>
      <a href="{PREFIX}/sources" class="btn sm">📁 드라이브 보관함 전체보기</a>
    </div>

    <div class="card srcbox">
      <form onsubmit="createEpisodeForm(event)">
        <div class="row" style="justify-content:space-between">
          <label style="font-weight:900;font-size:16px;color:#D4F25A">
            ① 사용할 드라이브 영상 선택 (현재 <span id="sel_vid_cnt">{init_checked_cnt}</span>개 선택됨 / 전체 {len(src_vids)}개)
          </label>
          <div class="row">
            <button type="button" class="sm flt-btn pri" data-f="" onclick="filterDriveCards('')">전체 폴더</button>
            <button type="button" class="sm flt-btn" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">정육쇼케이스(1qP9F)</button>
            <button type="button" class="sm flt-btn" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">정육평대(10uD6)</button>
            <button type="button" class="sm" onclick="document.querySelectorAll('input[name=drv_vid]').forEach(function(c,i){{c.checked=(i<6)}});updateSelectedCount()">최신 6개 선택</button>
            <button type="button" class="sm" onclick="selectFolderVids('', true)">전체 선택</button>
            <button type="button" class="sm" onclick="selectFolderVids('', false)">선택 해제</button>
          </div>
        </div>
        <div class="drv-grid" style="margin-top:8px">{drv_grid_html}</div>

        <div style="margin-top:12px">
          <label style="font-weight:800;font-size:14.5px;color:#cfd4df">또는 내 PC/휴대폰에서 추가 영상 파일 직접 업로드 (선택)</label>
          <input type="file" id="new_files" accept="video/*,.mov,.mp4,.m4v" multiple>
        </div>

        <div class="r2" style="margin-top:10px">
          <div>
            <label style="font-weight:900;font-size:15.5px;color:#D4F25A">② 핵심 키워드 / 영상 주제 입력 (필수)</label>
            <input type="text" id="new_kw" placeholder="예: 정육 쇼케이스 라지에이터 청소와 설치 현장에서 꼭 볼 체크리스트" required>
          </div>
          <div>
            <label style="font-weight:800;font-size:14.5px;color:#e4e7ee">③ 강조할 포인트 / 메모 (선택)</label>
            <input type="text" id="new_notes" placeholder="예: 라지에이터 먼지 청소 주기, 설치 현장 수평·배선 확인">
          </div>
        </div>

        <div class="row" style="margin-top:14px;justify-content:flex-end">
          <button type="submit" id="btn_create_ep" class="pri">✨ 선택한 영상 + 키워드로 제목·썸네일·대본 생성하기</button>
        </div>
      </form>
    </div>
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("새 영상 기획 · 생성", body, nav="plan", cur_ep=cur_ep)


# ---------------- 1-C) 드라이브 소재 보관함 화면 (/hansung/sources) ----------------

def render_sources():
    eps = E.list_eps()
    drv = C.read_json(DRIVE_STATE_FILE, {}) or {}
    drv_running = drv.get("state") == "running"
    src_vids = _list_drive_source_videos()
    cnt_1qp = sum(1 for v in src_vids if "1qP9F" in v["folder"])
    cnt_10u = sum(1 for v in src_vids if "10uD6" in v["folder"])

    drv_info = ""
    if drv.get("msg"):
        drv_info += f"<div style='margin-top:8px;font-weight:800;color:#D4F25A'>{esc(drv.get('msg'))} <span class='muted' style='font-size:12px;font-weight:400'>({esc(drv.get('updated_at',''))})</span></div>"
    if drv.get("folders"):
        rows = []
        for f in drv["folders"]:
            if f.get("error"):
                rows.append(f"<div class='li' style='color:#ff8a8a'>폴더 {esc(f['folder'][:8])}: 오류 — {esc(f['error'])}</div>")
            else:
                rows.append(
                    f"<div class='li'>폴더 <b>{esc(f.get('note') or f['folder'][:8])}</b> "
                    f"(<code>{esc(f['folder'][:10])}…</code>): 드라이브 전체 {int(f.get('total') or 0)}개 · "
                    f"<b>미수집 새 영상 {len(f.get('new') or [])}개</b></div>"
                )
        drv_info += "".join(rows)

    cards = []
    for v in src_vids:
        th_box = (
            f"<img src='{v['thumb']}' alt='{esc(v['name'])}' loading='lazy'>"
            if v["thumb"]
            else "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 영상 소재</div>"
        )
        cards.append(f"""
        <div class="drv-card" data-folder="{esc(v['folder'], True)}" style="cursor:default">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:4px">
            <b style="font-size:13.5px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <span class="bd unk" style="font-size:11px;padding:2px 7px">{v['mb']:.0f}MB</span>
          </div>
          <div class="muted" style="font-size:12px">{esc(v['folder_label'])}</div>
          <div class="row" style="justify-content:space-between;margin-top:4px">
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" class="btn sm" style="min-height:30px;font-size:12px;padding:0 10px">▶ 원본 재생</a>
            <a href="{PREFIX}/plan?vid={esc(v['rel'])}" class="btn pri sm" style="min-height:30px;font-size:12px;padding:0 10px">✨ 이 영상으로 기획</a>
          </div>
        </div>
        """)

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📁 구글 드라이브 소재 보관함 ({len(src_vids)}개)</h1>
        <div class="ph-sub">연결된 구글 드라이브 폴더 2곳을 3분마다 자동 감시하여 새 현장 영상을 내려받고 SDR 미리보기 스틸을 생성합니다.</div>
      </div>
      <div class="row">
        <button type="button" class="pri sm" onclick="toast('드라이브 새 영상을 확인하고 자동으로 가져옵니다...');api(P+'/api/drive/sync_now',{{}},'reload')" {"disabled" if drv_running else ""}>
          {"⏳ 동기화 실행 중..." if drv_running else "🔄 지금 드라이브 새 영상 확인 · 가져오기"}
        </button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <b style="font-size:17px;color:#D4F25A">☁ 연결된 구글 드라이브 폴더 (2곳)</b>
          <div class="muted" style="margin-top:4px">
            1) <a href="https://drive.google.com/drive/folders/1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj" target="_blank"><b>정육쇼케이스 신규 소재 폴더 (1qP9F…) ↗</b></a> ({cnt_1qp}개 수집됨)<br>
            2) <a href="https://drive.google.com/drive/folders/10uD6Im91oR7OjuZQjof0nHWGveVBzReQ" target="_blank"><b>정육평대 세로영상 폴더 (10uD6…) ↗</b></a> ({cnt_10u}개 수집됨)
          </div>
        </div>
        <span class="bd {'mk' if drv_running else 'ok'}">{'⏳ 동기화 중' if drv_running else '🟢 3분 주기 자동 감시 정상'}</span>
      </div>
      {drv_info}
    </div>

    <div class="row" style="justify-content:space-between;margin:14px 0 8px">
      <div class="row">
        <button type="button" class="sm flt-btn pri" data-f="" onclick="filterDriveCards('')">전체 보기 ({len(src_vids)})</button>
        <button type="button" class="sm flt-btn" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">정육쇼케이스 폴더 ({cnt_1qp})</button>
        <button type="button" class="sm flt-btn" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">정육평대 폴더 ({cnt_10u})</button>
      </div>
      <a href="{PREFIX}/plan" class="btn pri sm">✨ 여러 영상 선택해 새 회차 기획하기 →</a>
    </div>

    <div class="drv-grid full">{"".join(cards)}</div>
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("드라이브 소재 보관함", body, nav="sources", cur_ep=cur_ep, auto_poll_sec=4 if drv_running else 0)


# ---------------- 2) 회차 순차 컨펌 화면 (반드시 1.제목 → 2.썸네일 → 3.대본 → 4.편집 순서대로 잠금 해제) ----------------

def _split_script_sections(md):
    """script.md 본문을 섹션별(## 소제목 단위)로 쪼개 개별 부분 수정 UI를 붙일 수 있게 한다."""
    head, rest = (md.split("\n---", 1) + [""])[:2] if "\n---" in md else ("", md)
    body = rest.split("\n---\n", 1)[0] if "\n---\n" in rest else rest
    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    blocks = [b for b in blocks if b.strip()]
    return head, blocks


def render_ep_detail(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    md = E.read_script(ep)
    s = E.summary(ep)
    meta = G.get_meta(ep)
    cfm = meta.get("confirm") or {"title": False, "thumb": False, "script": False}
    c_title = bool(cfm.get("title"))
    c_thumb = bool(cfm.get("thumb")) and c_title
    c_script = bool(cfm.get("script")) and c_title and c_thumb
    c_all = (c_title and c_thumb and c_script)

    gen_state = meta.get("gen_state") or "done"
    gen_running = (gen_state == "running")

    # 품질·사실 규칙 게이트 (H01~H05)
    rules = R.check_episode_rules(ep)
    pass_cnt = sum(1 for r in rules if r["ok"])
    rule_items = "".join(
        f"<div class='rule-item {'pass' if r['ok'] else 'warn'}'>"
        f"<div><b>{'✓' if r['ok'] else '⚠'} [{esc(r['id'])}] {esc(r['title'])}</b></div>"
        f"<div class='muted' style='font-size:12.5px;margin-top:2px'>{esc(r['detail'])}</div></div>"
        for r in rules
    )

    # 현재 진행해야 할 순차 단계 계산
    cur_step = 1 if not c_title else (2 if not c_thumb else (3 if not c_script else 4))
    open_s1 = "open" if cur_step == 1 else ""
    open_s2 = "open" if cur_step == 2 else ""
    open_s3 = "open" if cur_step == 3 else ""
    open_s4 = "open" if cur_step == 4 else ""

    # 상단 4단계 순차 스텝퍼 표시
    stepper_html = f"""
    <div class="step-flow">
      <div class="sf-box {'done' if c_title else ('cur' if cur_step==1 else '')}">
        <div style="font-size:12.5px;color:#bcc0c8">STEP 1</div>
        <div style="font-weight:900;font-size:15.5px;color:{'#9be6b2' if c_title else '#D4F25A'}">① 제목 선택 · 컨펌</div>
        <div class="muted" style="font-size:12.5px">{'✓ 컨펌 완료' if c_title else '👉 지금 컨펌해 주세요'}</div>
      </div>
      <div class="sf-box {'done' if c_thumb else ('cur' if cur_step==2 else '')}">
        <div style="font-size:12.5px;color:#bcc0c8">STEP 2</div>
        <div style="font-weight:900;font-size:15.5px;color:{'#9be6b2' if c_thumb else ('#D4F25A' if cur_step==2 else '#888')}">② 썸네일 선택 · 컨펌</div>
        <div class="muted" style="font-size:12.5px">{'✓ 컨펌 완료' if c_thumb else ('👉 지금 컨펌해 주세요' if cur_step==2 else '🔒 1단계 제목 컨펌 후 열림')}</div>
      </div>
      <div class="sf-box {'done' if c_script else ('cur' if cur_step==3 else '')}">
        <div style="font-size:12.5px;color:#bcc0c8">STEP 3</div>
        <div style="font-weight:900;font-size:15.5px;color:{'#9be6b2' if c_script else ('#D4F25A' if cur_step==3 else '#888')}">③ 대본 검토 · 컨펌</div>
        <div class="muted" style="font-size:12.5px">{'✓ 컨펌 완료' if c_script else ('👉 지금 컨펌해 주세요' if cur_step==3 else '🔒 2단계 썸네일 컨펌 후 열림')}</div>
      </div>
      <div class="sf-box {'cur' if cur_step==4 else ''}">
        <div style="font-size:12.5px;color:#bcc0c8">STEP 4</div>
        <div style="font-weight:900;font-size:15.5px;color:{'#D4F25A' if c_all else '#888'}">④ 1~8단계 영상 편집</div>
        <div class="muted" style="font-size:12.5px">{'🔓 잠금 해제됨 (편집 시작)' if c_all else '🔒 1~3단계 모두 컨펌 후 열림'}</div>
      </div>
    </div>
    """

    # --- 1단계: 제목 후보 선택 & 직접 편집 & 컨펌 ---
    cands = meta.get("title_candidates") or ([s["title"]] if s["title"] else [])
    if s["title"] and s["title"] not in cands:
        cands = [s["title"]] + cands
    cand_rows = "".join(
        f"""<div class="cand-item {'on' if c == s['title'] else ''}" onclick="document.getElementById('title_inp').value={json.dumps(c, ensure_ascii=False)};api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:{json.dumps(c, ensure_ascii=False)}}},'reload')">
          <span class="bd {'ok' if c == s['title'] else 'unk'}">후보 {idx+1}</span>
          <span style="font-weight:800;flex:1">{esc(c)}</span>
          {"<span class='bd wait'>현재 선택</span>" if c == s["title"] else "<span class='muted' style='font-size:13px'>클릭해 적용</span>"}
        </div>"""
        for idx, c in enumerate(cands)
    )

    # --- 2단계: 썸네일 시안 선택 & 실시간 문구 수정 재렌더링 & 컨펌 ---
    t_vars = meta.get("thumb_variants") or []
    chosen_tid = str(meta.get("chosen_thumb") or "A").upper()
    cur_tv = next((v for v in t_vars if str(v.get("id")).upper() == chosen_tid), t_vars[0] if t_vars else {
        "id": "A", "label": "제조사", "quote_white": "가격만 보면 ", "quote_green": "후회합니다",
        "line1": "정육 쇼케이스 사기 전", "line2": "꼭 봐야 할 '7가지'", "line2_color": "MINT"
    })
    ts_now = int(time.time())

    var_cards = []
    for v in t_vars[:3]:
        vid = str(v.get("id") or "A").upper()
        vf_name = f"thumbnail_{vid}.jpg"
        vf_exists = (C.ep_dir(ep) / vf_name).exists()
        img_url = f"{PREFIX}/media/{esc(ep)}/{esc(vf_name)}?t={ts_now}" if vf_exists else f"{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={ts_now}"
        is_on = (vid == chosen_tid)
        var_cards.append(f"""
        <div class="{'v-on' if is_on else ''}" style="background:#12141a;padding:10px;border-radius:12px;border:1px solid {'#D4F25A' if is_on else '#262933'}">
          <img src="{img_url}" alt="시안 {esc(vid)}">
          <div class="row" style="justify-content:space-between;margin-top:6px">
            <b>시안 {esc(vid)} ({esc(v.get('label',''))})</b>
            <button type="button" class="sm {'pri' if is_on else ''}" onclick="api(P+'/api/ep/select_thumb',{{ep:'{esc(ep)}',variant_id:'{esc(vid)}'}},'reload')">
              {"✓ 대표 썸네일 사용 중" if is_on else f"시안 {esc(vid)} 선택"}
            </button>
          </div>
          <div class="muted" style="font-size:12.5px;margin-top:4px">
            "{esc(v.get('quote_white',''))}{esc(v.get('quote_green',''))}" / {esc(v.get('line1',''))} · {esc(v.get('line2',''))}
          </div>
        </div>
        """)

    alts = [fn for fn in E.thumb_alts(ep) if fn not in ("thumbnail_A.jpg", "thumbnail_B.jpg", "thumbnail_C.jpg")]
    alts_html = ""
    if alts:
        imgs = "".join(
            f'<div><img src="{PREFIX}/media/{esc(ep)}/{esc(fn)}" alt="{esc(fn)}"><div class="muted" style="font-size:12px;margin-top:4px">{esc(fn)}</div></div>'
            for fn in alts
        )
        alts_html = f'<details><summary>보관용 이전 썸네일 안 ({len(alts)}장)</summary><div class="in"><div class="alt-grid">{imgs}</div></div></details>'

    # --- 3단계: 대본 섹션별 보기 & 섹션별 부분 수정(feedback-partial-fix) & 바탕화면 .txt 복사 & 컨펌 ---
    head_html, _ = E.render_script_html(md)
    _, sec_blocks = _split_script_sections(md)
    mins = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
    sec_total = int(round(s["chars"] / 6.9)) if s["chars"] else 0
    m_part, s_part = divmod(sec_total, 60)

    sec_html_list = []
    for idx, blk in enumerate(sec_blocks):
        first_ln = blk.splitlines()[0].lstrip("# ").strip() if blk.splitlines() else f"섹션 {idx+1}"
        _, rendered_blk = E.render_script_html("---\n" + blk)
        sec_html_list.append(f"""
        <div class="sec-card">
          <div class="row" style="justify-content:space-between">
            <span class="bd unk">섹션 {idx+1}/{len(sec_blocks)}</span>
            <button type="button" class="sm" style="min-height:32px;font-size:13px" onclick="var bx=document.getElementById('pfix_{idx}');bx.style.display=(bx.style.display==='none'?'block':'none')">✏ 이 섹션만 부분 수정</button>
          </div>
          <div>{rendered_blk}</div>
          <div id="pfix_{idx}" style="display:none;margin-top:10px;padding-top:10px;border-top:1px dashed #323644">
            <div class="muted" style="font-size:13px;margin-bottom:4px"><b>[{esc(first_ln)}]</b> 섹션만 AI로 부분 수정합니다 (나머지 섹션은 건드리지 않음 · <code>feedback-partial-fix</code> 규칙).</div>
            <div class="row">
              <input type="text" id="pfix_inp_{idx}" placeholder="예: 이 섹션의 톤을 더 친근하게 바꾸고, 여름철 결로 사례를 한 줄 추가해 줘" style="flex:1">
              <button type="button" class="pri sm" onclick="var v=document.getElementById('pfix_inp_{idx}').value.trim();if(!v){{toast('수정 지시를 입력해 주세요',true);return;}}toast('섹션 부분 수정 중...');api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},instruction:v}},'reload')">AI 부분 수정 적용</button>
            </div>
          </div>
        </div>
        """)

    # --- 4단계: 컨펌 완료 후 1~8단계 순차 영상 편집 ---
    st_list = S.get_stages_state(ep)
    any_stage_running = any(x["state"] == "running" for x in st_list)
    bars = "".join(
        "<i class='%s'></i>" % ("on" if x["state"] == "done" else "cur" if x["state"] == "running" else "err" if x["state"] == "error" else "")
        for x in st_list
    )
    stage_mini_rows = "".join(
        f"<div class='row' style='justify-content:space-between;padding:7px 10px;background:#12141a;border-radius:9px;margin:5px 0'>"
        f"<span><b>{esc(x['title'])}</b> <span class='muted' style='font-size:13px'>— {esc(x['msg'])}</span></span>"
        f"<span class='bd {'ok' if x['state']=='done' else 'mk' if x['state']=='running' else 'fix' if x['state']=='error' else 'unk'}'>{esc(x['state'])}</span></div>"
        for x in st_list
    )

    report_exists = (C.ep_dir(ep) / f"컨펌요청_{ep}.html").exists()
    report_link = f'<a class="btn sm" href="{PREFIX}/media/{esc(ep)}/컨펌요청_{esc(ep)}.html" target="_blank">📄 컨펌요청_{esc(ep)}.html 열기</a>' if report_exists else ""

    gen_banner = ""
    if gen_running:
        gen_banner = f"""
        <div class="card srcbox" style="background:#232110">
          <div style="font-size:18px;font-weight:900;color:#D4F25A">⏳ AI가 선택한 영상 스틸과 키워드로 기획 묶음을 생성하고 있습니다...</div>
          <div class="muted" style="margin-top:4px">{esc(meta.get('gen_msg') or '잠시만 기다려 주세요 (자동으로 새로고침됩니다)...')}</div>
        </div>
        """
    elif gen_state == "error":
        gen_banner = f"""
        <div class="card" style="border-color:#a32d2d;background:#261313">
          <div style="font-size:17px;font-weight:900;color:#ff9d9d">⚠ 생성 중 오류 발생: {esc(meta.get('gen_msg'))}</div>
        </div>
        """

    fb_items = E.feedback_list(ep)
    fb_html = ""
    if fb_items:
        rows = "".join(
            f"<div class='card' style='background:#13151a;margin:8px 0'><div style='font-weight:800;color:#D4F25A'>{esc(it['head'])}</div><div style='white-space:pre-wrap;margin-top:4px'>{esc(it['body'])}</div></div>"
            for it in reversed(fb_items)
        )
        fb_html = f"<details><summary>수정 요청 · 피드백 기록 ({len(fb_items)}건)</summary><div class='in'>{rows}</div></details>"

    thumb_confirm_btn = (
        f"""<button type="button" class="{'ok' if c_thumb else 'pri'} sm" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'thumb',val:{'false' if c_thumb else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
          {"✓ 2. 썸네일 컨펌됨 (해제)" if c_thumb else "✓ 2. 썸네일 컨펌 완료 (3단계 대본으로 →)"}
        </button>"""
        if c_title
        else """<button type="button" class="sm" disabled title="1단계 제목을 먼저 컨펌해 주세요">🔒 1단계 제목을 먼저 컨펌해 주세요</button>"""
    )

    script_confirm_btn = (
        f"""<button type="button" class="{'ok' if c_script else 'pri'} sm" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'script',val:{'false' if c_script else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
          {"✓ 3. 대본 컨펌됨 (해제)" if c_script else "✓ 3. 대본 최종 컨펌 완료 (4단계 영상 편집 시작 →)"}
        </button>"""
        if (c_title and c_thumb)
        else """<button type="button" class="sm" disabled title="1단계 제목과 2단계 썸네일을 먼저 순서대로 컨펌해 주세요">🔒 1·2단계를 먼저 컨펌해 주세요</button>"""
    )

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📋 {esc(ep.upper())} 단계별 컨펌 · 대본 편집</h1>
        <div class="ph-sub">① 제목 → ② 썸네일 → ③ 대본 순서대로 확인하고 컨펌하면 ④ 제작 8단계 편집이 열립니다.</div>
      </div>
      <div class="row">
        <a href="{PREFIX}/ep/{esc(ep)}/produce" class="btn sm">🎬 제작 8단계 화면 →</a>
        <a href="{PREFIX}/history" class="btn sm">📜 발행 내역 · 업로드</a>
      </div>
    </div>
    {render_ep_switcher(ep, "")}
    {gen_banner}
    <div class="card srcbox">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <b style="font-size:21px;color:#D4F25A">{esc(ep.upper())} 단계별 순차 컨펌 카드</b>
          <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
        </div>
        <div class="row">
          <label class="row" style="font-size:13.5px;color:#cfd4df;cursor:pointer">
            <input type="checkbox" id="chk_auto_edit" {"checked" if meta.get("auto_edit_on_confirm", True) else ""}>
            <span>3단계(대본)까지 컨펌 완료 시 바로 순차 영상 편집 시작</span>
          </label>
        </div>
      </div>
      <div class="muted" style="margin-top:4px">
        반드시 <b>① 제목 컨펌 → ② 썸네일 컨펌 → ③ 대본 컨펌</b>을 하나씩 순서대로 눌러야 다음 단계로 넘어가며, 3가지가 모두 컨펌되면 <b>④ 영상 편집(1~8단계)</b>이 시작됩니다.
      </div>
      {stepper_html}
      <div class="row" style="margin-top:8px">
        <button type="button" class="sm" onclick="api(P+'/api/ep/undo',{{ep:'{esc(ep)}'}},'reload')">↩ 직전 상태로 되돌리기</button>
        <button type="button" class="sm" onclick="api(P+'/api/ep/copy_txt',{{ep:'{esc(ep)}'}})">📋 대본 .txt 바탕화면 저장</button>
        <button type="button" class="sm" onclick="api(P+'/api/ep/make_report',{{ep:'{esc(ep)}'}},'reload')">🔄 묶음 HTML 다시 만들기</button>
        {report_link}
      </div>
    </div>

    <details open>
      <summary>
        <span>🛡 <b>품질 · 사실 규칙 자동 검수 (H01~H05)</b></span>
        <span class="bd {'ok' if pass_cnt==len(rules) else 'wait'}">{pass_cnt}/{len(rules)} 통과</span>
      </summary>
      <div class="in">
        <div class="rule-grid">{rule_items}</div>
      </div>
    </details>

    <!-- ① 1단계: 제목 -->
    <details class="stage-box" {open_s1}>
      <summary>
        <span class="bd {'ok' if c_title else 'wait'}">1단계</span>
        <span style="font-size:17px">① 유튜브 제목 선택 · 컨펌 (지식인사이드 형식)</span>
        <span class="bd {'ok' if c_title else 'wait'}">{'✓ 1단계 컨펌 완료' if c_title else '👉 1단계 컨펌 대기'}</span>
      </summary>
      <div class="in">
        <div class="muted" style="margin-bottom:6px">아래 AI 추천 제목 후보 5개 중 하나를 클릭해 고르거나 입력창에서 직접 수정한 뒤 <b>[✓ 1. 제목 컨펌 완료]</b>를 눌러 주세요:</div>
        <div class="row">
          <input type="text" id="title_inp" value="{esc(s['title'], True)}" style="flex:1;font-weight:800;font-size:17px">
          <button type="button" class="sm" onclick="api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:document.getElementById('title_inp').value.trim()}},'reload')">제목 수정 반영</button>
          <button type="button" class="{'ok' if c_title else 'pri'} sm" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'title',val:{'false' if c_title else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
            {"✓ 1. 제목 컨펌됨 (해제)" if c_title else "✓ 1. 제목 컨펌 완료 (2단계 썸네일로 →)"}
          </button>
        </div>
        <div class="muted" style="margin-top:8px">AI 추천 제목 후보 ({len(cands)}개):</div>
        <div class="cand-list">{cand_rows}</div>
      </div>
    </details>

    <!-- ② 2단계: 썸네일 -->
    <details class="stage-box" {open_s2}>
      <summary>
        <span class="bd {'ok' if c_thumb else ('wait' if c_title else 'unk')}">2단계</span>
        <span style="font-size:17px">② 썸네일 시안 선택 · 문구 수정 · 컨펌 (1280×720)</span>
        <span class="bd {'ok' if c_thumb else ('wait' if c_title else 'unk')}">{'✓ 2단계 컨펌 완료' if c_thumb else ('👉 2단계 컨펌 대기' if c_title else '🔒 1단계 제목 컨펌 필요')}</span>
      </summary>
      <div class="in">
        {"" if c_title else "<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 1단계(제목)를 먼저 컨펌해 주세요.</b> 제목이 확정되면 2단계 썸네일 컨펌 버튼이 활성화됩니다.</div>"}
        <div class="row" style="justify-content:space-between">
          <div class="muted">현재 대표 썸네일 (<code>episodes/{esc(ep)}/thumbnail.jpg</code> · 선택 시안: <b>{esc(chosen_tid)}</b>)</div>
          {thumb_confirm_btn}
        </div>
        {f'<img class="thumb-big" src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={ts_now}" alt="썸네일">' if s["has_thumb"] else '<div class="muted">thumbnail.jpg 파일이 없습니다. 아래 버튼으로 시안을 렌더링해 주세요.</div>'}

        <div style="margin-top:12px;font-weight:800;color:#D4F25A">🎨 지식인사이드 썸네일 시안 3종 (A / B / C)</div>
        <div class="alt-grid">{"".join(var_cards)}</div>

        <details style="margin-top:12px">
          <summary>🖌 현재 시안({esc(chosen_tid)}) 문구 직접 수정 후 1280×720 즉시 다시 그리기</summary>
          <div class="in">
            <div class="r2">
              <div>
                <label class="muted">왼쪽 위 꼬리표 (2~4자)</label>
                <input type="text" id="th_lbl" value="{esc(cur_tv.get('label','제조사'), True)}">
              </div>
              <div>
                <label class="muted">아래 둘째 줄 강조 색상</label>
                <select id="th_col">
                  <option value="MINT" {"selected" if cur_tv.get("line2_color")=="MINT" else ""}>민트 (MINT)</option>
                  <option value="GOLD" {"selected" if cur_tv.get("line2_color")=="GOLD" else ""}>골드 (GOLD)</option>
                  <option value="RED" {"selected" if cur_tv.get("line2_color")=="RED" else ""}>레드 (RED)</option>
                </select>
              </div>
            </div>
            <div class="r2">
              <div>
                <label class="muted">맨 위 따옴표 앞부분 (흰색)</label>
                <input type="text" id="th_qw" value="{esc(cur_tv.get('quote_white',''), True)}">
              </div>
              <div>
                <label class="muted">맨 위 따옴표 뒷부분 (초록색 강조)</label>
                <input type="text" id="th_qg" value="{esc(cur_tv.get('quote_green',''), True)}">
              </div>
            </div>
            <div class="r2">
              <div>
                <label class="muted">아래 첫째 줄 (초록색 큰 글씨)</label>
                <input type="text" id="th_l1" value="{esc(cur_tv.get('line1',''), True)}">
              </div>
              <div>
                <label class="muted">아래 둘째 줄 (가장 큰 결론/숫자)</label>
                <input type="text" id="th_l2" value="{esc(cur_tv.get('line2',''), True)}">
              </div>
            </div>
            <div class="row" style="margin-top:8px;justify-content:flex-end">
              <button type="button" class="pri sm" onclick="toast('썸네일을 다시 렌더링하는 중...');api(P+'/api/ep/rerender_thumb',{{ep:'{esc(ep)}',variant_id:'{esc(chosen_tid)}',label:document.getElementById('th_lbl').value,quote_white:document.getElementById('th_qw').value,quote_green:document.getElementById('th_qg').value,line1:document.getElementById('th_l1').value,line2:document.getElementById('th_l2').value,line2_color:document.getElementById('th_col').value}},'reload')">🖌 문구 반영해 썸네일 다시 그리기</button>
            </div>
          </div>
        </details>
        {alts_html}
      </div>
    </details>

    <!-- ③ 3단계: 대본 -->
    <details class="stage-box" {open_s3}>
      <summary>
        <span class="bd {'ok' if c_script else ('wait' if (c_title and c_thumb) else 'unk')}">3단계</span>
        <span style="font-size:17px">③ 대본 검토 · 섹션별 부분 수정 · 컨펌 (대사 {s['chars']:,}자 · 약 {m_part}분 {s_part}초)</span>
        <span class="bd {'ok' if c_script else ('wait' if (c_title and c_thumb) else 'unk')}">{'✓ 3단계 컨펌 완료' if c_script else ('👉 3단계 컨펌 대기' if (c_title and c_thumb) else '🔒 1·2단계 컨펌 필요')}</span>
      </summary>
      <div class="in">
        {"" if (c_title and c_thumb) else "<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 1단계(제목)와 2단계(썸네일)를 먼저 순서대로 컨펌해 주세요.</b> 그다음 3단계 대본 최종 컨펌 버튼이 열립니다.</div>"}
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <div class="muted">각 섹션 오른쪽의 <b>[✏ 이 섹션만 부분 수정]</b>을 누르면 전체 재작성 없이 해당 문단만 고칠 수 있습니다.</div>
          <div class="row">
            <button type="button" class="sm" onclick="api(P+'/api/ep/copy_txt',{{ep:'{esc(ep)}'}})">📋 대본 .txt 바탕화면 저장</button>
            {script_confirm_btn}
          </div>
        </div>
        <details><summary>대본 머리말 / 구성 메모 보기</summary><div class="in">{head_html}</div></details>
        <div style="margin-top:10px">{"".join(sec_html_list)}</div>
      </div>
    </details>

    <!-- ④ 4단계: 컨펌 완료 후 순차 영상 편집 (1~8단계) -->
    <details class="stage-box" {open_s4}>
      <summary>
        <span class="bd {'ok' if c_all else 'unk'}">4단계</span>
        <span style="font-size:17px">④ 컨펌 완료 후 순차 영상 편집 · 제작 8단계</span>
        <span class="bd {'ok' if c_all else 'unk'}">{'🔓 편집 잠금 해제됨 ✓' if c_all else '🔒 1~3단계 순차 컨펌 대기'}</span>
      </summary>
      <div class="in">
        {f'''
        <div class="card" style="background:#152419;border-color:#1f7a4a;margin-top:4px">
          <div class="row" style="justify-content:space-between">
            <div>
              <b>✓ 1.제목 → 2.썸네일 → 3.대본 순차 컨펌이 모두 완료되었습니다!</b>
              <div class="muted">아래 버튼을 누르면 1단계(전사·컷 구간)부터 8단계(final.mp4 출력)까지 순차적으로 편집이 진행됩니다.</div>
            </div>
            <div class="row">
              <button type="button" class="pri" {"disabled" if any_stage_running else ""} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:1}},'{PREFIX}/ep/{esc(ep)}/produce')">
                {"⏳ 순차 편집 실행 중..." if any_stage_running else "▶ 1~8단계 순차 영상 편집 시작"}
              </button>
              <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">상세 제작 8단계 화면 →</a>
            </div>
          </div>
          <div class="steps">{bars}</div>
          {stage_mini_rows}
        </div>
        ''' if c_all else '''
        <div class="card" style="background:#332312;border-color:#8a6220;margin-top:4px">
          <b>🔒 아직 1~3단계 순차 컨펌이 끝나지 않았습니다.</b>
          <div class="muted">위의 <b>① 제목 컨펌 → ② 썸네일 컨펌 → ③ 대본 컨펌</b>을 하나씩 순서대로 완료하시면 이 단계가 열리고 영상 편집이 시작됩니다.</div>
        </div>
        '''}
      </div>
    </details>

    <div class="card">
      <div style="font-size:17px;font-weight:900;color:#D4F25A;margin-bottom:4px">💬 수정 요청 메모 남기기 (<code>episodes/{esc(ep)}/feedback.md</code> 기록)</div>
      <div class="row">
        <select id="fb_target" style="width:150px;flex:0 0 150px">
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
    """
    return page_wrap(f"{ep.upper()} 단계별 컨펌 · 편집", body, nav="ep", cur_ep=ep, auto_poll_sec=3 if (gen_running or any_stage_running) else 0)


# ---------------- 3) 제작 8단계 상세 화면 ----------------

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
        f"""<div class='card' style='background:#152419;border-color:#1f7a4a'>
          <div class="row" style="justify-content:space-between">
            <div>
              <b>✓ 1.제목 · 2.썸네일 · 3.대본 순차 컨펌 완료 상태입니다.</b> 1~8단계를 한 번에 순차 실행하거나 단계별로 실행할 수 있습니다. (현재 상태: <b>{esc(s['status'])}</b>)
            </div>
            <button type="button" class="pri sm" {"disabled" if any_running else ""} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:1}},'reload')">
              {"⏳ 순차 편집 실행 중..." if any_running else "▶ 1~8단계 순차 편집 시작"}
            </button>
          </div>
        </div>"""
        if can_run
        else f"<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 아직 1~3단계 순차 컨펌 전입니다 (현재 상태: {esc(s['status'])}).</b> <a href='{PREFIX}/ep/{esc(ep)}'>[{esc(ep.upper())} 단계별 컨펌 화면]</a>에서 ① 제목 → ② 썸네일 → ③ 대본을 순서대로 컨펌한 뒤에 실행 버튼이 열립니다.</div>"
    )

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
        final_card = """
        <div class="card">
          <div style="font-weight:800;color:#bcc0c8">🎬 최종 영상 (<code>final.mp4</code>)</div>
          <div class="muted" style="margin-top:4px">아직 생성된 <code>final.mp4</code> 파일이 없습니다. 8단계까지 완료되면 여기에 미리보기 플레이어가 표시됩니다.</div>
        </div>
        """

    st_labels = {
        "waiting": ("대기 (준비됨)", "unk"),
        "not_ready": ("준비 안 됨", "unk"),
        "running": ("실행 중 ⏳", "mk"),
        "done": ("완료 ✓", "ok"),
        "error": ("실패", "fix"),
    }

    cards = []
    for x in st_list:
        num = x["num"]
        lab_txt, lab_cls = st_labels.get(x["state"], (x["state"], "unk"))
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
            <div class="row">
              <button type="button" class="pri sm" {btn_disabled} onclick="api(P+'/api/stage/run',{{ep:'{esc(ep)}',num:{num}}},'reload')">
                {"⏳ 실행 중..." if x["state"] == "running" else f"▶ {num}단계만 실행"}
              </button>
              <button type="button" class="sm" {btn_disabled} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:{num}}},'reload')">
                {f"⏩ {num}~8단계 순차 실행"}
              </button>
            </div>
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
          <div style="font-size:18px;font-weight:900">📺 유튜브 채널 업로드 · 발행 관리</div>
          <div class="muted">완성된 영상(final.mp4)과 썸네일·설명글·첫 댓글을 유튜브 채널에 업로드하고 발행 내역을 관리합니다.</div>
        </div>
        <a class="btn pri sm" href="{PREFIX}/history">📜 발행 내역 · 유튜브 업로드 화면 열기 →</a>
      </div>
    </div>
    """

    head = f"""
    <div class="page-hd">
      <div>
        <h1>🎬 {esc(ep.upper())} 제작 8단계 · 영상 편집</h1>
        <div class="ph-sub">{esc(s['title'])} · 현재 상태: <b>{esc(s['status'])}</b></div>
      </div>
      <div class="row">
        <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}">← 단계별 컨펌 화면</a>
        <a class="btn sm" href="{PREFIX}/history">📜 발행 내역 · 업로드</a>
      </div>
    </div>
    {render_ep_switcher(ep, "/produce")}
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <b>8단계 파이프라인 진행률</b>
        <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
      </div>
      <div class="steps">{bars}</div>
    </div>
    """
    body = head + gate_banner + final_card + "".join(cards) + upload_card
    return page_wrap(f"{ep.upper()} 제작 8단계", body, nav="produce", cur_ep=ep, auto_poll_sec=3 if any_running else 0)


# ---------------- 4) 발행 내역 · 유튜브 업로드 화면 (/hansung/history) ----------------

def render_history():
    eps = E.list_eps()
    cur_ep = eps[-1] if eps else "ep01"
    items = Y.list_publish_history()
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}

    pub_cnt = sum(1 for x in items if x["yt_state"] == "published")
    rdy_cnt = sum(1 for x in items if x["has_final"] and x["yt_state"] != "published")
    pend_cnt = len(items) - pub_cnt - rdy_cnt

    priv_ko = {"public": "공개 (Public)", "unlisted": "일부공개 (Unlisted)", "private": "비공개 (Private)"}
    yt_badge_map = {
        "published": ("✓ 유튜브 게시됨", "done"),
        "uploading": ("⏳ 업로드 중...", "mk"),
        "ready": ("🎬 업로드 준비 완료 (final.mp4)", "ok"),
        "failed": ("✗ 업로드 실패", "fix"),
        "pending": ("제작 · 컨펌 진행 중", "unk"),
    }

    acct_banner = (
        f"""<div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#8de3a8">🟢 업로드 대상 유튜브 채널: {esc(yt_ch.get('title'))} ({esc(yt_ch.get('custom_url') or yt_ch.get('channel_id'))})</b>
              <div class="muted">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 아래 회차 카드에서 [📺 유튜브에 지금 올리기]를 누르면 영상·1280×720 썸네일·첫 댓글이 함께 올라갑니다.</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn sm">채널 연동 설정</a>
          </div>
        </div>"""
        if yt_ok
        else f"""<div class="card" style="background:#261717;border-color:#a32d2d">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#ff9d9d">🔴 한성쇼케이스 유튜브 채널 OAuth 연동이 아직 되어 있지 않습니다</b>
              <div class="muted">원클릭 자동 업로드를 쓰시려면 먼저 [계정 · 엔진 연동]에서 유튜브 채널을 연결해 주세요. (수동으로 올리신 경우 아래 카드에서 유튜브 링크를 직접 등록해 발행 내역으로 관리할 수도 있습니다.)</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn pri sm">🔗 유튜브 채널 연동하기 →</a>
          </div>
        </div>"""
    )

    cards = []
    for it in items:
        ep = it["ep"]
        yt_txt, yt_cls = yt_badge_map.get(it["yt_state"], ("미발행", "unk"))
        th_html = (
            f'<img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={it["mtime"]}" alt="{esc(ep)}">'
            if it["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일 없음</div>'
        )
        mins = round(it["chars"] / 6.9 / 60, 1) if it["chars"] else 0

        pub_links = ""
        if it["url"]:
            pub_links = f"""
            <div class="card" style="background:#101c16;border-color:#1f7a4a;margin-top:10px;padding:12px">
              <div class="row" style="justify-content:space-between">
                <div>
                  <b style="color:#8de3a8">✓ 유튜브 게시 완료 ({esc(priv_ko.get(it['privacy'], it['privacy']))})</b>
                  <div class="muted" style="font-size:13px">게시 시각: {esc(it['published_at'] or '-')} · 맞춤 썸네일: {'적용됨 ✓' if it['thumb_set'] else '기본'} · 고정댓글: {'등록됨 ✓' if it['comment_id'] else '-'}</div>
                </div>
                <div class="row">
                  <a href="{esc(it['url'])}" target="_blank" class="btn pri sm">▶ 유튜브 영상 열기 ↗</a>
                  {f'<a href="{esc(it["studio_url"])}" target="_blank" class="btn sm">⚙ YouTube Studio ↗</a>' if it['studio_url'] else ''}
                </div>
              </div>
            </div>
            """
        elif it["error"]:
            pub_links = f"<div class='card' style='background:#291414;border-color:#a32d2d;margin-top:8px;padding:10px;color:#ff9d9d'><b>최근 업로드 오류:</b> {esc(it['error'])}</div>"

        cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="justify-content:space-between;margin-bottom:6px">
                <div class="row">
                  <b style="font-size:18px;color:#D4F25A">{esc(ep.upper())}</b>
                  <span class="bd {esc(it['ep_kind'])}">제작: {esc(it['ep_status'])}</span>
                  <span class="bd {'ok' if it['confirm_cnt']==3 else 'wait'}">컨펌 {it['confirm_cnt']}/3</span>
                </div>
                <div class="row">
                  <span class="bd {yt_cls}">{esc(yt_txt)}</span>
                </div>
              </div>
              <div style="font-size:18.5px;font-weight:900;line-height:1.38;margin-bottom:4px">{esc(it['title'])}</div>
              <div class="muted">대사 {it['chars']:,}자 (약 {mins}분) · 최종 영상(final.mp4): <b>{'준비 완료 ✓' if it['has_final'] else '아직 제작 전'}</b></div>
              {pub_links}

              <div class="row" style="margin-top:10px;justify-content:space-between">
                <div class="row">
                  <a href="{PREFIX}/ep/{esc(ep)}" class="btn sm">📋 컨펌 · 대본 보기</a>
                  <a href="{PREFIX}/ep/{esc(ep)}/produce" class="btn sm">🎬 제작 8단계</a>
                </div>
                <div class="row">
                  <select id="yt_priv_{esc(ep)}" style="width:170px;min-height:36px;margin:0;padding:4px 10px;font-size:13.5px">
                    <option value="unlisted" {"selected" if it["privacy"]=="unlisted" else ""}>일부공개 (검수 권장)</option>
                    <option value="private" {"selected" if it["privacy"]=="private" else ""}>비공개 (Private)</option>
                    <option value="public" {"selected" if it["privacy"]=="public" else ""}>즉시 공개 (Public)</option>
                  </select>
                  <button type="button" class="pri sm" onclick="publishToYoutube('{esc(ep)}')" {"disabled" if not it["has_final"] else ""}>
                    {"📺 유튜브 다시 업로드" if it["url"] else ("📺 유튜브에 지금 올리기" if it["has_final"] else "🔒 final.mp4 제작 후 업로드 가능")}
                  </button>
                </div>
              </div>
            </div>
          </div>

          <details style="margin-top:10px">
            <summary>📝 유튜브 업로드 제목 · 설명글 · 해시태그 · 첫 댓글 확인/복사 및 수동 링크 등록</summary>
            <div class="in">
              <div style="margin-top:6px">
                <div class="row" style="justify-content:space-between">
                  <label class="muted"><b>유튜브 영상 제목</b></label>
                  <button type="button" class="sm" style="min-height:28px;font-size:12px" onclick="copyTextById('yt_title_{esc(ep)}','유튜브 제목')">📋 제목 복사</button>
                </div>
                <input type="text" id="yt_title_{esc(ep)}" value="{esc(it['title'], True)}">
              </div>
              <div class="r2" style="margin-top:6px">
                <div>
                  <div class="row" style="justify-content:space-between">
                    <label class="muted"><b>유튜브 영상 설명 (챕터 · 안내 · 해시태그 포함)</b></label>
                    <button type="button" class="sm" style="min-height:28px;font-size:12px" onclick="copyTextById('yt_desc_{esc(ep)}','유튜브 설명글')">📋 설명글 복사</button>
                  </div>
                  <textarea id="yt_desc_{esc(ep)}" style="min-height:150px;font-size:13.5px">{esc(it['description'])}</textarea>
                </div>
                <div>
                  <div class="row" style="justify-content:space-between">
                    <label class="muted"><b>첫 댓글 (구독·댓글 참여 유도)</b></label>
                    <button type="button" class="sm" style="min-height:28px;font-size:12px" onclick="copyTextById('yt_comm_{esc(ep)}','첫 댓글')">📋 댓글 복사</button>
                  </div>
                  <textarea id="yt_comm_{esc(ep)}" style="min-height:150px;font-size:13.5px">{esc(it['comment'])}</textarea>
                </div>
              </div>
              <div style="margin-top:10px;padding-top:10px;border-top:1px solid #262933">
                <label class="muted"><b>수동 업로드한 유튜브 링크 직접 기록하기</b> (YouTube Studio에서 직접 올리신 경우 주소를 입력해 발행 내역으로 등록하세요)</label>
                <div class="row">
                  <input type="text" id="yt_manual_url_{esc(ep)}" value="{esc(it['url'], True)}" placeholder="예: https://youtu.be/xxxxxxxxxxx 또는 https://www.youtube.com/watch?v=..." style="flex:1">
                  <button type="button" class="sm ok" onclick="api(P+'/api/youtube/save_link',{{ep:'{esc(ep)}',url:document.getElementById('yt_manual_url_{esc(ep)}').value.trim(),privacy:document.getElementById('yt_priv_{esc(ep)}').value}},'reload')">✓ 발행 완료로 링크 저장</button>
                </div>
              </div>
            </div>
          </details>
        </div>
        """)

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📜 발행 내역 · 유튜브 업로드 관리</h1>
        <div class="ph-sub">회차별 유튜브 게시 여부, 영상 링크, 업로드용 설명글/댓글 패키지 및 원클릭 유튜브 업로드를 한곳에서 관리합니다.</div>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="k-lbl">📋 전체 회차</div>
        <div class="k-val">{len(items)}편</div>
        <div class="k-sub">기획 등록된 전체 에피소드</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📺 유튜브 게시 완료</div>
        <div class="k-val">{pub_cnt}편</div>
        <div class="k-sub">링크 · 썸네일 · 댓글 반영</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">🎬 업로드 대기 (MP4 완료)</div>
        <div class="k-val">{rdy_cnt}편</div>
        <div class="k-sub">final.mp4 렌더링 완료</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">⏳ 컨펌 · 편집 진행 중</div>
        <div class="k-val">{pend_cnt}편</div>
        <div class="k-sub">1~3단계 컨펌 또는 편집 중</div>
      </div>
    </div>

    {acct_banner}
    {"".join(cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"}
    """
    return page_wrap("발행 내역 · 유튜브 업로드", body, nav="history", cur_ep=cur_ep)


# ---------------- 5) 계정 · 엔진 연동 관리 화면 (/hansung/accounts) ----------------

def render_accounts():
    eps = E.list_eps()
    cur_ep = eps[-1] if eps else "ep01"
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}
    has_app = bool(yt_st.get("has_oauth_app"))
    conns = R.check_connections()
    src_vids = _list_drive_source_videos()

    if yt_ok:
        yt_status_box = f"""
        <div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div class="row" style="gap:14px">
              {f'<img src="{esc(yt_ch.get("thumbnail"))}" style="width:56px;height:56px;border-radius:50%;border:2px solid #D4F25A">' if yt_ch.get("thumbnail") else ''}
              <div>
                <div class="row">
                  <span class="bd ok">🟢 한성쇼케이스 유튜브 채널 연결됨</span>
                  <span class="muted" style="font-size:12.5px">마지막 확인: {esc(yt_st.get('checked_at',''))}</span>
                </div>
                <div style="font-size:20px;font-weight:900;margin-top:4px">{esc(yt_ch.get('title'))} <span class="muted" style="font-size:14px">({esc(yt_ch.get('custom_url') or yt_ch.get('channel_id'))})</span></div>
                <div class="muted" style="font-size:13.5px">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 게시된 영상 {esc(yt_ch.get('video_count','0'))}개 · 누적 조회수 {esc(yt_ch.get('view_count','0'))}회</div>
              </div>
            </div>
            <div class="row">
              <button type="button" class="sm" onclick="toast('채널 연결 상태를 다시 확인합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔍 연결 다시 테스트</button>
              <a href="{PREFIX}/oauth/start" class="btn sm">🔄 다른 유튜브 채널로 변경</a>
              <button type="button" class="dan sm" onclick="if(confirm('한성쇼케이스 유튜브 채널 연동을 해제할까요?'))api(P+'/api/youtube/disconnect',{{}},'reload')">연동 해제</button>
            </div>
          </div>
        </div>
        """
    else:
        yt_status_box = f"""
        <div class="card" style="background:#261616;border-color:#a32d2d">
          <div class="row" style="justify-content:space-between">
            <div>
              <div class="row">
                <span class="bd fix">🔴 한성쇼케이스 유튜브 채널 미연동</span>
                <span class="bd {'ok' if has_app else 'wait'}">{'✓ Google OAuth 앱(Client ID/Secret) 준비됨' if has_app else 'OAuth Client ID 필요'}</span>
              </div>
              <div style="font-size:18px;font-weight:900;margin-top:6px;color:#fff">아직 한성쇼케이스 유튜브 채널 OAuth 토큰이 연결되지 않았습니다</div>
              <div class="muted" style="margin-top:4px">
                · 기존 PC에 등록된 <b>로직남(@logicnam_ai)</b> 유튜브 계정과 섞이지 않도록 <code>hansung-youtube-oauth</code> 전용 슬롯으로 분리되어 있습니다.<br>
                · 아래 <b>[🔑 Google 로그인으로 한성쇼케이스 유튜브 채널 연동하기]</b> 버튼을 눌러 한성쇼케이스 유튜브 계정을 선택·동의하시면 즉시 연동됩니다.
              </div>
            </div>
            <div class="row">
              <a href="{PREFIX}/oauth/start" class="btn pri">🔑 Google 로그인으로 유튜브 채널 연동하기</a>
              <button type="button" class="sm" onclick="toast('연동 상태를 다시 확인합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔍 상태 새로고침</button>
            </div>
          </div>
        </div>
        """

    engine_cards = "".join(
        f"""
        <div class="card" style="margin:0;background:#14161c;border-left:4px solid {'#1f7a4a' if c['ok'] else '#a32d2d'}">
          <div class="row" style="justify-content:space-between">
            <b>{'🟢' if c['ok'] else '🔴'} {esc(c['name'])}</b>
            <span class="bd {'ok' if c['ok'] else 'fix'}">{'정상 연결' if c['ok'] else '점검 필요'}</span>
          </div>
          <div class="muted" style="margin-top:6px;font-size:13.5px">{esc(c['detail'])}</div>
        </div>
        """
        for c in conns
    )

    body = f"""
    <div class="page-hd">
      <div>
        <h1>🔗 계정 · 제작 엔진 연동 관리</h1>
        <div class="ph-sub">유튜브 채널 OAuth 업로드 연동, 구글 드라이브 현장 영상 자동 수집 폴더, AI 음성·전사·편집 엔진 7종의 연결 상태를 점검하고 설정합니다.</div>
      </div>
      <button type="button" class="sm pri" onclick="toast('전체 연동 상태를 다시 점검합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔄 전체 연동 상태 새로고침</button>
    </div>

    <h2>1. 유튜브 채널 OAuth 연동 (영상 · 썸네일 · 댓글 자동 업로드)</h2>
    {yt_status_box}

    <details>
      <summary>⚙ Google OAuth Client ID / Client Secret / Refresh Token 직접 입력 또는 변경</summary>
      <div class="in">
        <div class="muted" style="margin-bottom:8px">
          기본적으로 PC 자격 증명 관리자(<code>cred.ps1</code>)의 Google Cloud OAuth 앱 정보를 재사용합니다. 별도 OAuth 클라이언트나 발급받은 Refresh Token을 직접 넣으시려면 아래에 입력 후 저장해 주세요.
        </div>
        <div class="r2">
          <div>
            <label class="muted">Google OAuth Client ID (비워두면 기존 앱 유지)</label>
            <input type="text" id="yt_cid" placeholder="xxxx.apps.googleusercontent.com">
          </div>
          <div>
            <label class="muted">Google OAuth Client Secret (비워두면 기존 앱 유지)</label>
            <input type="password" id="yt_sec" placeholder="GOCSPX-...">
          </div>
        </div>
        <div>
          <label class="muted">YouTube OAuth Refresh Token (직접 입력 시 즉시 채널 연결 검증)</label>
          <input type="password" id="yt_rt" placeholder="1//0g...">
        </div>
        <div class="row" style="justify-content:flex-end;margin-top:8px">
          <button type="button" class="pri sm" onclick="api(P+'/api/youtube/save_creds',{{client_id:document.getElementById('yt_cid').value,client_secret:document.getElementById('yt_sec').value,refresh_token:document.getElementById('yt_rt').value}},'reload')">💾 저장 및 채널 연결 검증</button>
        </div>
      </div>
    </details>

    <h2>2. 구글 드라이브 현장 영상 폴더 연동 (3분 주기 자동 수집)</h2>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <div class="row">
            <span class="bd ok">🟢 폴더 2곳 정상 연동됨</span>
            <span class="muted">현재 총 <b>{len(src_vids)}개</b> 원본 영상 보관 중</span>
          </div>
          <div style="margin-top:8px;line-height:1.8">
            · <b>폴더 1 (신규 정육쇼케이스 소재):</b> <a href="https://drive.google.com/drive/folders/1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj" target="_blank"><code>1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj</code> ↗</a><br>
            · <b>폴더 2 (정육평대 세로/가로 소재):</b> <a href="https://drive.google.com/drive/folders/10uD6Im91oR7OjuZQjof0nHWGveVBzReQ" target="_blank"><code>10uD6Im91oR7OjuZQjof0nHWGveVBzReQ</code> ↗</a>
          </div>
        </div>
        <div class="row">
          <button type="button" class="sm" onclick="toast('드라이브 동기화를 시작합니다...');api(P+'/api/drive/sync_now',{{}},'reload')">🔄 지금 동기화 테스트</button>
          <a href="{PREFIX}/sources" class="btn sm">📁 보관함 열기</a>
        </div>
      </div>
    </div>

    <h2>3. AI 기획 · 음성(로직남) · 영상 편집 엔진 연동 현황 ({sum(1 for c in conns if c['ok'])}/{len(conns)} 정상)</h2>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(265px,1fr));gap:12px">
      {engine_cards}
    </div>
    """
    return page_wrap("계정 · 엔진 연동 관리", body, nav="accounts", cur_ep=cur_ep)


# ---------------- 드라이브 자동 감시 & 백그라운드 다운로드 워커 ----------------

_DRIVE_LOCK = threading.Lock()


def _ensure_all_source_thumbs():
    """보관된 모든 드라이브 영상에 대해 미리보기 썸네일(source/thumbs/*.jpg)이 없으면 생성한다."""
    files = sorted(
        list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov"))
    )
    for f in files:
        try:
            D.ensure_video_thumb(f)
        except Exception:
            pass


def _drive_sync_once(trigger="자동 감시"):
    """드라이브 폴더들을 확인하고 새 파일이 있으면 즉시 내려받고 썸네일까지 만든다."""
    if not _DRIVE_LOCK.acquire(blocking=False):
        return 0
    logs = []
    try:
        res = D.check()
        new_cnt = sum(len(r.get("new") or []) for r in res)
        if new_cnt == 0:
            _ensure_all_source_thumbs()
            C.write_json(DRIVE_STATE_FILE, {
                "state": "done",
                "msg": f"[{trigger}] 드라이브 최신 상태입니다 (미수집 새 파일 0개)",
                "folders": res,
                "log": "",
                "updated_at": C.now_ko()
            })
            return 0

        def _log(m):
            logs.append(str(m))
            C.write_json(DRIVE_STATE_FILE, {
                "state": "running",
                "msg": f"[{trigger}] 새 영상 {new_cnt}개 발견 → 자동 수집 중: {m}",
                "folders": res,
                "log": "\n".join(logs),
                "updated_at": C.now_ko()
            })

        _log(f"드라이브 새 영상 {new_cnt}개 자동 내려받기를 시작합니다...")
        got = D.download_new(log=_log)
        _ensure_all_source_thumbs()
        res_after = D.check()
        C.write_json(DRIVE_STATE_FILE, {
            "state": "done",
            "msg": f"[{trigger}] 드라이브 새 영상 {got}개 자동 가져오기 완료!",
            "folders": res_after,
            "log": "\n".join(logs),
            "updated_at": C.now_ko()
        })
        return got
    except Exception as e:
        logs.append("오류: " + str(e))
        C.write_json(DRIVE_STATE_FILE, {
            "state": "error",
            "msg": f"[{trigger}] 드라이브 동기화 오류: {str(e)[:180]}",
            "log": "\n".join(logs),
            "updated_at": C.now_ko()
        })
        return 0
    finally:
        _DRIVE_LOCK.release()


def _drive_auto_watcher_loop():
    """서버 기동 직후 및 3분마다 드라이브 폴더(1qP9F... 등)를 확인해 새 영상을 자동으로 가져온다."""
    time.sleep(1.5)
    while True:
        try:
            _drive_sync_once(trigger="자동 감시")
        except Exception:
            pass
        time.sleep(DRIVE_SYNC_INTERVAL_SEC)


def _parse_multipart(content_type, raw_bytes):
    """Python 3.13 표준 환경용 multipart/form-data 파서 (fields dict, files list 반환)."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type or "", re.I)
    if not m:
        return {}, []
    boundary = (m.group(1) or m.group(2)).encode("utf-8")
    delim = b"--" + boundary
    parts = raw_bytes.split(delim)
    fields = {}
    files = []
    for part in parts[1:]:
        if part.startswith(b"--") or not part.strip():
            continue
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        hdr_end = part.find(b"\r\n\r\n")
        if hdr_end < 0:
            continue
        hdr_text = part[:hdr_end].decode("utf-8", errors="replace")
        content = part[hdr_end + 4:]
        fn_m = re.search(r'name="([^"]+)"(?:;\s*filename="([^"]*)")?', hdr_text, re.I)
        if not fn_m:
            continue
        name, filename = fn_m.group(1), fn_m.group(2)
        if filename is not None:
            if filename.strip():
                files.append({"field": name, "filename": Path(filename).name, "data": content})
        else:
            val = content.decode("utf-8", errors="replace")
            fields.setdefault(name, []).append(val)
    return fields, files


def _save_script_txt_to_desktop(ep):
    """현재 회차의 제목 + 대본을 바탕화면에 .txt 파일로 복사한다."""
    md = E.read_script(ep)
    s = E.summary(ep)
    desk = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    target_dir = desk if desk.exists() else C.ep_dir(ep)
    safe_t = re.sub(r'[\\/:*?"<>|]', "_", (s["title"] or ep)[:40]).strip()
    out_p = target_dir / f"한성쇼케이스_{ep.upper()}_{safe_t}.txt"
    C.atomic_write_text(out_p, md)
    return out_p


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _same_origin_ok(self):
        req_host = (self.headers.get("Host") or "").split(":")[0].lower()
        for hdr in ("Origin", "Referer"):
            v = (self.headers.get(hdr) or "").strip()
            if v:
                p = urlparse(v)
                host = (p.hostname or "").lower()
                if (
                    host not in ("127.0.0.1", "localhost", req_host)
                    and not host.endswith(".ts.net")
                    and not host.endswith(".vercel.app")
                ):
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
        path = unquote(pu.path.rstrip("/") or "/")
        qs = parse_qs(pu.query)

        if path == "/":
            self.send_response(302)
            self.send_header("Location", PREFIX)
            self.end_headers()
            return
        if path == PREFIX:
            return self._send_html(render_home())
        if path == PREFIX + "/plan":
            pre_v = (qs.get("vid") or [""])[0]
            return self._send_html(render_plan(preselect_rel=pre_v))
        if path == PREFIX + "/sources":
            return self._send_html(render_sources())
        if path == PREFIX + "/history":
            return self._send_html(render_history())
        if path == PREFIX + "/accounts":
            return self._send_html(render_accounts())
        if path == PREFIX + "/oauth/start":
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            host_hdr = self.headers.get("Host") or f"{HOST}:{PORT}"
            redirect_uri = f"{proto}://{host_hdr}{PREFIX}/oauth/callback"
            auth_url, err = Y.build_oauth_url(redirect_uri)
            if not auth_url:
                return self._send_html(page_wrap("유튜브 OAuth 오류", f"<div class='card' style='border-color:#a32d2d'><b>{esc(err)}</b><div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연동 화면으로 돌아가기</a></div></div>", nav="accounts"))
            self.send_response(302)
            self.send_header("Location", auth_url)
            self.end_headers()
            return
        if path == PREFIX + "/oauth/callback":
            code = (qs.get("code") or [""])[0]
            err = (qs.get("error") or [""])[0]
            if err or not code:
                return self._send_html(page_wrap("유튜브 OAuth 취소됨", f"<div class='card'>OAuth 인증이 취소되었거나 코드가 없습니다 ({esc(err)}).<div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연동 화면으로</a></div></div>", nav="accounts"))
            proto = self.headers.get("X-Forwarded-Proto") or "http"
            host_hdr = self.headers.get("Host") or f"{HOST}:{PORT}"
            redirect_uri = f"{proto}://{host_hdr}{PREFIX}/oauth/callback"
            ok, msg = Y.exchange_code_and_save(code, redirect_uri)
            if ok:
                self.send_response(302)
                self.send_header("Location", PREFIX + "/accounts")
                self.end_headers()
                return
            return self._send_html(page_wrap("유튜브 OAuth 연동 실패", f"<div class='card' style='border-color:#a32d2d'><b>{esc(msg)}</b><div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연동 화면으로</a></div></div>", nav="accounts"))
        if path == PREFIX + "/health":
            return self._send_json({
                "ok": True,
                "service": "hansung_yt_webapp",
                "port": PORT,
                "episodes": E.list_eps(),
                "drive": C.read_json(DRIVE_STATE_FILE, {}),
                "connections": R.check_connections(),
            })
        if path == PREFIX + "/api/stages":
            ep = (qs.get("ep") or ["ep01"])[0]
            if not C.valid_ep(ep):
                return self._send_json({"ok": False, "error": "회차 없음"}, 404)
            return self._send_json({
                "ok": True,
                "ep": ep,
                "summary": E.summary(ep),
                "meta": G.get_meta(ep),
                "rules": R.check_episode_rules(ep),
                "stages": S.get_stages_state(ep)
            })

        if path.startswith(PREFIX + "/ep/"):
            rest = path[len(PREFIX + "/ep/"):].split("/")
            ep = rest[0]
            if len(rest) == 1:
                return self._send_html(render_ep_detail(ep))
            if len(rest) == 2 and rest[1] == "produce":
                return self._send_html(render_produce(ep))

        if path.startswith(PREFIX + "/source_thumb/"):
            fn = Path(path[len(PREFIX + "/source_thumb/"):]).name
            fpath = (C.SOURCE / "thumbs" / fn).resolve()
            if fpath.is_file() and (C.SOURCE / "thumbs").resolve() in fpath.parents:
                data = fpath.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return

        if path.startswith(PREFIX + "/source_media/"):
            rel = path[len(PREFIX + "/source_media/"):]
            parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            base = C.SOURCE.resolve()
            fpath = (base / "/".join(parts)).resolve()
            if fpath.is_file() and base in fpath.parents:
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
            return self._send_json({"ok": False, "error": "허용되지 않은 Origin 요청입니다."}, 403)
        pu = urlparse(self.path)
        path = pu.path.rstrip("/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            ctype = self.headers.get("Content-Type") or ""

            # 멀티파트 영상 업로드 + 드라이브 영상 선택 + 키워드 생성
            if path == PREFIX + "/api/ep/create_multipart":
                raw_bytes = self.rfile.read(length) if length > 0 else b""
                fields, files = _parse_multipart(ctype, raw_bytes)
                kw = (fields.get("keyword") or [""])[0].strip()
                notes = (fields.get("notes") or [""])[0].strip()
                drv_files = fields.get("drive_files") or []
                up_dir = C.SOURCE / "drive_uploads"
                up_dir.mkdir(parents=True, exist_ok=True)
                saved_paths = []
                for fobj in files:
                    safe_fn = re.sub(r"[^A-Za-z0-9가-힣_.-]", "_", fobj["filename"])
                    dst = up_dir / f"{int(time.time())}_{safe_fn}"
                    dst.write_bytes(fobj["data"])
                    saved_paths.append(str(dst))
                ep = G.create_episode_from_video_and_keyword(
                    keyword=kw,
                    notes=notes,
                    uploaded_files=saved_paths,
                    selected_drive_files=drv_files
                )
                return self._send_json({
                    "ok": True,
                    "ep": ep,
                    "message": f"{ep.upper()} 회차 생성을 시작했습니다 (선택 영상 {len(saved_paths)+len(drv_files)}개 + 키워드 '{kw}')."
                })

            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw or "{}")

            if path in (PREFIX + "/api/drive/check", PREFIX + "/api/drive/download", PREFIX + "/api/drive/sync_now"):
                cur = C.read_json(DRIVE_STATE_FILE, {}) or {}
                if cur.get("state") == "running":
                    return self._send_json({"ok": True, "message": "이미 드라이브에서 새 영상을 가져오는 중입니다."})
                threading.Thread(target=_drive_sync_once, kwargs={"trigger": "수동 동기화"}, daemon=True).start()
                return self._send_json({"ok": True, "message": "구글 드라이브 새 영상 확인 및 자동 가져오기를 시작했습니다."})

            if path == PREFIX + "/api/ep/confirm_part":
                ep = data.get("ep") or ""
                part = str(data.get("part") or "")
                val = bool(data.get("val", True))
                auto_edit = bool(data.get("auto_edit", False))
                if not C.valid_ep(ep) or part not in ("title", "thumb", "script"):
                    return self._send_json({"ok": False, "error": "회차 또는 단계 항목이 올바르지 않습니다."})
                meta = G.get_meta(ep)
                cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})

                # 엄격한 순차 컨펌 게이트: 1.제목 -> 2.썸네일 -> 3.대본 순서 강제
                if val:
                    if part == "thumb" and not cfm.get("title"):
                        return self._send_json({"ok": False, "error": "1단계(유튜브 제목)를 먼저 컨펌하셔야 2단계(썸네일)를 컨펌할 수 있습니다."})
                    if part == "script" and (not cfm.get("title") or not cfm.get("thumb")):
                        return self._send_json({"ok": False, "error": "1단계(제목)와 2단계(썸네일)를 먼저 순서대로 컨펌하셔야 3단계(대본)를 컨펌할 수 있습니다."})
                else:
                    # 이전 단계를 컨펌 해제하면 이후 단계도 자동으로 컨펌 해제
                    if part == "title":
                        cfm["thumb"] = False
                        cfm["script"] = False
                    elif part == "thumb":
                        cfm["script"] = False

                cfm[part] = val
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)

                part_ko = {"title": "1단계(제목)", "thumb": "2단계(썸네일)", "script": "3단계(대본)"}[part]
                if cfm.get("title") and cfm.get("thumb") and cfm.get("script"):
                    E.set_status(ep, "컨펌 완료", "1.제목 → 2.썸네일 → 3.대본 순차 컨펌 완료")
                    msg = f"{part_ko} 컨펌 완료! 3가지 모두 순차 컨펌되어 4단계 영상 편집이 열렸습니다."
                    if auto_edit:
                        ok_p, p_msg = S.start_pipeline(ep, 1)
                        if ok_p:
                            msg += f" ({p_msg})"
                    return self._send_json({"ok": True, "message": msg})
                else:
                    # 만약 이전에 컨펌 완료였다가 해제한 경우 컨펌 대기로 복귀
                    cur_st, _ = E.status_of(E.read_script(ep))
                    if cur_st == "컨펌 완료":
                        E.set_status(ep, "컨펌 대기", f"{part_ko} 컨펌 해제됨")
                next_hint = (
                    "이제 2단계(썸네일)를 확인하고 컨펌해 주세요." if (part == "title" and val) else
                    "이제 3단계(대본)를 확인하고 컨펌해 주세요." if (part == "thumb" and val) else ""
                )
                return self._send_json({
                    "ok": True,
                    "message": f"{part_ko} {'컨펌 완료!' if val else '컨펌 해제됨.'} {next_hint}".strip()
                })

            if path == PREFIX + "/api/ep/confirm":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                auto_edit = bool(data.get("auto_edit", False))
                new_line = E.set_status(ep, "컨펌 완료", "제목·썸네일·대본 컨펌, 제작 8단계 진행 가능")
                meta = G.get_meta(ep)
                meta["confirm"] = {"title": True, "thumb": True, "script": True}
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)
                msg = f"{ep.upper()} 제목·썸네일·대본 컨펌 완료로 상태 줄을 변경했습니다."
                if auto_edit:
                    ok_p, p_msg = S.start_pipeline(ep, 1)
                    if ok_p:
                        msg += f" → {p_msg}"
                return self._send_json({"ok": True, "status_line": new_line, "message": msg})

            if path == PREFIX + "/api/ep/select_title":
                ep = data.get("ep") or ""
                new_t = str(data.get("title") or "").strip()
                if not C.valid_ep(ep) or not new_t:
                    return self._send_json({"ok": False, "error": "회차와 제목을 확인해 주세요."})
                G.update_episode_title(ep, new_t)
                return self._send_json({"ok": True, "message": "제목을 변경했습니다."})

            if path == PREFIX + "/api/ep/select_thumb":
                ep = data.get("ep") or ""
                vid = str(data.get("variant_id") or "A").upper()
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                meta = G.get_meta(ep)
                meta["chosen_thumb"] = vid
                G.save_meta(ep, meta)
                ed = C.ep_dir(ep)
                src_v = ed / f"thumbnail_{vid}.jpg"
                if not src_v.exists():
                    G.render_all_thumb_variants(ep)
                if src_v.exists():
                    shutil.copy2(str(src_v), str(ed / "thumbnail.jpg"))
                return self._send_json({"ok": True, "message": f"시안 {vid}를 대표 썸네일(thumbnail.jpg)로 적용했습니다."})

            if path == PREFIX + "/api/ep/rerender_thumb":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                vid = str(data.get("variant_id") or "A").upper()
                meta = G.get_meta(ep)
                t_vars = meta.get("thumb_variants") or []
                target_v = next((v for v in t_vars if str(v.get("id")).upper() == vid), None)
                if not target_v:
                    target_v = {"id": vid}
                    t_vars.append(target_v)
                for k in ("label", "quote_white", "quote_green", "line1", "line2", "line2_color"):
                    if k in data:
                        target_v[k] = str(data.get(k) or "")
                meta["thumb_variants"] = t_vars
                meta["chosen_thumb"] = vid
                G.save_meta(ep, meta)
                ed = C.ep_dir(ep)
                out_v = ed / f"thumbnail_{vid}.jpg"
                G.render_jisik_thumbnail_variant(ep, target_v, out_v)
                shutil.copy2(str(out_v), str(ed / "thumbnail.jpg"))
                return self._send_json({"ok": True, "message": f"시안 {vid} 문구를 반영해 1280×720 썸네일을 다시 렌더링했습니다."})

            if path == PREFIX + "/api/ep/partial_fix":
                ep = data.get("ep") or ""
                sec_idx = int(data.get("section_idx") or 0)
                inst = str(data.get("instruction") or "").strip()
                if not C.valid_ep(ep) or not inst:
                    return self._send_json({"ok": False, "error": "섹션 번호와 부분 수정 지시를 확인해 주세요."})
                G.partial_rewrite_section(ep, sec_idx, inst)
                return self._send_json({"ok": True, "message": f"대본 {sec_idx+1}번 섹션만 부분 수정했습니다."})

            if path == PREFIX + "/api/ep/copy_txt":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                out_p = _save_script_txt_to_desktop(ep)
                return self._send_json({"ok": True, "message": f"바탕화면에 저장 완료: {out_p.name}"})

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

            if path == PREFIX + "/api/stage/run_all":
                ep = data.get("ep") or ""
                start_num = int(data.get("start_num") or 1)
                ok, msg = S.start_pipeline(ep, start_num)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/ep/upload_youtube":
                ep = data.get("ep") or ""
                privacy = str(data.get("privacy") or "unlisted")
                title = str(data.get("title") or "")
                desc = str(data.get("description") or "")
                comm = str(data.get("comment") or "")
                ok, msg = Y.upload_episode_to_youtube(ep, privacy=privacy, title=title, description=desc, comment=comm)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/youtube/check":
                st = Y.get_account_status(force_check=True)
                ok = bool(st.get("connected"))
                return self._send_json({"ok": True, "connected": ok, "message": st.get("note") or "점검 완료"})

            if path == PREFIX + "/api/youtube/save_creds":
                cid = str(data.get("client_id") or "")
                sec = str(data.get("client_secret") or "")
                rt = str(data.get("refresh_token") or "")
                ok, msg = Y.save_manual_credentials(client_id=cid, client_secret=sec, refresh_token=rt)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/youtube/disconnect":
                ok, msg = Y.disconnect_account()
                return self._send_json({"ok": ok, "message": msg})

            if path == PREFIX + "/api/youtube/save_link":
                ep = str(data.get("ep") or "")
                url = str(data.get("url") or "").strip()
                priv = str(data.get("privacy") or "public")
                if not C.valid_ep(ep) or not url:
                    return self._send_json({"ok": False, "error": "회차와 유튜브 영상 URL을 입력해 주세요."})
                m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/))([\w-]{6,20})", url)
                vid = m.group(1) if m else ""
                Y.save_publish_record(ep, {
                    "state": "published",
                    "video_id": vid,
                    "url": url,
                    "privacy": priv,
                    "published_at": C.now_ko(),
                    "error": "",
                })
                E.set_status(ep, "업로드 완료", f"유튜브 링크 등록 완료 ({url})")
                return self._send_json({"ok": True, "message": f"{ep.upper()} 발행 내역에 유튜브 링크를 저장했습니다."})

            return self._send_json({"ok": False, "error": f"알 수 없는 요청: {path}"}, 404)
        except Exception as e:
            traceback.print_exc()
            return self._send_json({"ok": False, "error": str(e)[:240]}, 200)


def main():
    C.STATE.mkdir(parents=True, exist_ok=True)
    C.LOGS.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=_drive_auto_watcher_loop, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Hansung YouTube WebApp listening on http://{HOST}:{PORT}{PREFIX}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
