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
body{margin:0;background:#0E0F12;color:#F2F3F5;font:18px/1.7 -apple-system,'Pretendard','Malgun Gothic',sans-serif;padding-top:68px;padding-bottom:92px}
a{color:#D4F25A;text-decoration:none}
.wrap{max-width:1200px;margin:0 auto;padding:0 20px}
header.top{position:fixed;top:0;left:0;right:0;z-index:25;display:flex;align-items:center;gap:12px;background:#0E0F12f5;border-bottom:1px solid #252830;padding:0 18px;height:62px}
header.top .lg{font-size:20px;font-weight:900;color:#D4F25A;white-space:nowrap}
header.top .mdb{font-size:15.5px;font-weight:900;border-radius:999px;padding:4px 12px;background:#D4F25A;color:#0E0F12;white-space:nowrap}
header.top .pg{font-size:17.5px;font-weight:800;color:#F2F3F5;margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* 사이드바 (데스크톱 좌측 276px 고정, 모바일 하단 탭바) */
nav.side{position:fixed;left:0;right:0;bottom:0;z-index:30;background:#121318;border-top:1px solid #262932;display:flex;overflow-x:auto;padding:8px 10px;gap:8px}
nav.side::-webkit-scrollbar{display:none}
nav.side .brand,nav.side .sec-lbl,nav.side .side-ep,nav.side .side-acct{display:none}
nav.side a.nav-it{flex:1 0 auto;min-width:86px;min-height:56px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;border-radius:12px;color:#d5d8e0;font-weight:800;font-size:15.5px;background:#181a22;padding:6px 10px;white-space:nowrap}
nav.side a.nav-it .ic{font-size:20px;line-height:1.1}
nav.side a.nav-it .sub{display:none}
nav.side a.nav-it.on{background:#D4F25A;color:#0E0F12}

@media(min-width:1024px){
  body{padding-left:276px;padding-top:24px;padding-bottom:44px}
  header.top{display:none}
  nav.side{top:0;bottom:0;right:auto;width:276px;flex-direction:column;justify-content:flex-start;padding:22px 16px;border-top:0;border-right:1px solid #282c36;overflow-y:auto;overflow-x:hidden;background:#0b0c0f;gap:7px}
  nav.side .brand{display:block;padding:2px 8px 16px;border-bottom:1px solid #242731;margin-bottom:6px}
  nav.side .brand .b-title{font-size:22px;font-weight:900;color:#D4F25A;letter-spacing:-.4px;display:block}
  nav.side .brand .b-sub{display:inline-block;margin-top:6px;font-size:15.5px;font-weight:900;background:#D4F25A;color:#0E0F12;padding:3px 12px;border-radius:99px}
  nav.side .sec-lbl{display:block;font-size:15.5px;font-weight:900;color:#9aa1b2;padding:12px 8px 4px}
  nav.side a.nav-it{flex:none;width:100%;min-height:54px;flex-direction:row;justify-content:flex-start;gap:10px;padding:0 14px;font-size:17px;background:#15171e;border:1px solid #242834;transition:all .12s}
  nav.side a.nav-it:hover{background:#1d2029;border-color:#3a3f4e}
  nav.side a.nav-it .ic{font-size:21px;width:26px;text-align:center}
  nav.side a.nav-it .sub{display:inline-block;margin-left:auto;font-size:15.5px;font-weight:800;padding:2px 9px;border-radius:99px;background:#252834;color:#e0e3ec}
  nav.side a.nav-it.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
  nav.side a.nav-it.on .sub{background:#0E0F12;color:#D4F25A}
  nav.side .side-ep{display:block;margin-top:10px;padding-top:12px;border-top:1px solid #242731}
  nav.side .side-ep-list{display:flex;flex-wrap:wrap;gap:8px;padding:6px}
  nav.side .side-ep-list a{min-height:48px;display:inline-flex;align-items:center;justify-content:center;font-size:16.5px;font-weight:800;padding:6px 14px;border-radius:10px;background:#171920;color:#e0e3ec;border:1px solid #2d313e}
  nav.side .side-ep-list a.on{background:#232914;color:#D4F25A;border-color:#D4F25A}
  nav.side .side-acct{display:block;margin-top:auto;padding-top:14px}
  .toast{left:calc(50% + 138px)!important}
}

.page-hd{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px;padding:6px 0 16px;border-bottom:1px solid #262934;margin-bottom:16px}
.page-hd h1{font-size:26px;margin:0;font-weight:900;color:#fff;letter-spacing:-.4px}
.page-hd .ph-sub{color:#c5cad5;font-size:17px;margin-top:4px}

.kpi-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:14px 0}
@media(max-width:780px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi-card{background:#15171d;border:1px solid #282b36;border-radius:16px;padding:16px 18px}
.kpi-card .k-lbl{font-size:16px;color:#c5cad5;font-weight:800}
.kpi-card .k-val{font-size:28px;font-weight:900;color:#D4F25A;margin:6px 0 4px}
.kpi-card .k-sub{font-size:15.5px;color:#aeb4c2}

.guide-hero{background:#1c2112;border:3px solid #D4F25A;border-radius:18px;padding:18px 20px;margin:14px 0;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px}
.guide-hero .gh-step{font-size:16px;font-weight:900;color:#D4F25A}
.guide-hero .gh-title{font-size:22px;font-weight:900;color:#fff;margin-top:2px}
.guide-hero .gh-desc{font-size:16.5px;color:#d6dbe6;margin-top:4px}

h1{font-size:25px;margin:18px 0 10px;font-weight:900;word-break:keep-all}
h2{font-size:21px;margin:24px 0 12px;color:#D4F25A;font-weight:900}
h3{font-size:19px;margin:16px 0 8px;color:#D4F25A;padding-top:10px;border-top:1px solid #262932}
h4{font-size:18px;margin:14px 0 6px;color:#e4e7ee}
.card{background:#17181d;border-radius:18px;padding:18px 20px;margin:14px 0;border:1px solid #282b34}
.srcbox{border:2px solid #D4F25A}
.muted{color:#c7ccd6;font-size:16px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.r2{display:flex;gap:12px}.r2>*{flex:1}
@media(max-width:680px){.r2{flex-direction:column}}
button,.btn{display:inline-flex;align-items:center;justify-content:center;min-height:54px;font-size:17.5px;font-weight:900;border:0;border-radius:14px;padding:0 20px;background:#2a2d36;color:#fff;cursor:pointer;text-decoration:none;gap:8px}
button.pri,.btn.pri{background:#D4F25A;color:#0E0F12}
button.ok,.btn.ok{background:#1f7a4a;color:#fff}
button.dan,.btn.dan{background:#8a2e2e;color:#fff}
button.sm,.btn.sm{min-height:50px;font-size:16.5px;padding:0 18px;border-radius:12px}
button:disabled{opacity:.4;cursor:not-allowed}
input,textarea,select{width:100%;min-height:52px;font-size:17.5px;background:#0E0F12;color:#fff;border:1px solid #414552;border-radius:12px;padding:10px 14px;margin:6px 0;font-family:inherit}
input[type=checkbox],input[type=radio]{width:24px;height:24px;min-height:24px;margin:0;accent-color:#D4F25A;cursor:pointer}
textarea{min-height:110px;resize:vertical}
.bd{display:inline-block;padding:5px 13px;border-radius:99px;font-size:15.5px;font-weight:800;background:#2a2c33;color:#e0e2e8;white-space:nowrap}
.bd.wait{background:#D4F25A;color:#0E0F12}
.bd.fix{background:#a32d2d;color:#fff}
.bd.ok{background:#1f7a4a;color:#fff}
.bd.mk{background:#4a3d12;color:#ffe08a}
.bd.done{background:#2f5fa8;color:#fff}
.bd.unk{background:#2a2c33;color:#c7ccd6}
.steps{display:flex;gap:6px;margin:12px 0}.steps i{flex:1;height:10px;border-radius:5px;background:#2a2c33}.steps i.on{background:#1f7a4a}.steps i.cur{background:#D4F25A;animation:bl 1s infinite alternate}.steps i.err{background:#a32d2d}
@keyframes bl{from{opacity:.35}to{opacity:1}}
.ep-row{display:grid;grid-template-columns:280px 1fr;gap:18px;align-items:center}
@media(max-width:680px){.ep-row{grid-template-columns:1fr}}
.ep-row img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:14px;background:#000;border:1px solid #2a2c33}
.thumb-big{width:100%;max-width:780px;aspect-ratio:16/9;object-fit:cover;border-radius:14px;display:block;background:#000;border:2px solid #353946;margin:12px 0}
.alt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));gap:14px;margin-top:12px}
.alt-grid img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;background:#000;border:3px solid transparent}
.alt-grid .v-on img{border-color:#D4F25A}
details{background:#14161b;border:1px solid #282c36;border-radius:16px;margin:12px 0}
details.stage-box{background:#17181d;border:2px solid #2a2d38}
details.stage-box[open]{border-color:#D4F25A}
details.acct{background:#12141a;border:1px solid #282c36;margin:0 0 16px}
summary{min-height:54px;display:flex;align-items:center;gap:10px;padding:8px 16px;font-weight:900;font-size:17.5px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:'열기 ▾';margin-left:auto;color:#D4F25A;font-size:16px;white-space:nowrap}
details[open]>summary::after{content:'접기 ▴'}
details .in{padding:4px 16px 16px}
.acct-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;margin-top:8px}
.acct-item{background:#181a21;border:1px solid #282c36;border-radius:12px;padding:10px 14px;font-size:16px}
.rule-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;margin-top:10px}
.rule-item{background:#121419;border:1px solid #282c36;border-radius:12px;padding:12px 14px;font-size:16px}
.rule-item.pass{border-left:5px solid #1f7a4a}
.rule-item.warn{border-left:5px solid #d49b2a}
.cand-list{display:flex;flex-direction:column;gap:9px;margin:10px 0}
.cand-item{display:flex;align-items:center;gap:12px;background:#12141a;border:2px solid #282b36;border-radius:13px;padding:12px 14px;cursor:pointer;font-size:17.5px}
.cand-item.on{border-color:#D4F25A;background:#1c2015}
.drv-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;max-height:500px;overflow:auto;padding:12px;background:#101217;border:1px solid #282c36;border-radius:14px;margin:8px 0}
.drv-grid.full{max-height:none}
.drv-card{display:flex;flex-direction:column;gap:8px;font-size:16px;background:#171a22;padding:10px;border-radius:12px;border:2px solid #282c38;cursor:pointer;position:relative}
.drv-card:has(input:checked){border-color:#D4F25A;background:#1d2215}
.drv-card img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:#0a0b0e}
.sec-card{background:#12141a;border:1px solid #282c36;border-radius:14px;padding:14px 16px;margin:12px 0}
.step-flow{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:14px 0}
@media(max-width:680px){.step-flow{grid-template-columns:repeat(2,1fr)}}
.sf-box{background:#13151b;border:2px solid #282b36;border-radius:14px;padding:12px 14px}
.sf-box.cur{border-color:#D4F25A;background:#1b1f14}
.sf-box.done{border-color:#1f7a4a;background:#122118}
.ep-tabs{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.ep-tabs a{min-height:50px;display:inline-flex;align-items:center;padding:8px 18px;border-radius:12px;background:#171920;border:2px solid #282c37;color:#e0e3ec;font-weight:800;font-size:17px}
.ep-tabs a.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
.topic-chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 12px}
.lab{display:inline-block;font-size:15.5px;font-weight:900;background:#2a2c33;color:#fff;border-radius:8px;padding:3px 11px;margin-top:8px}
.lab.say{background:#D4F25A;color:#0E0F12}
.lab.scr{background:#3a4252;color:#dbe4f3}
.sayp{font-size:18px;line-height:1.8;margin:8px 0 12px;color:#f3f4f6;white-space:pre-wrap}
.li{font-size:16.5px;color:#d0d5e0;padding-left:12px;border-left:3px solid #353945;margin:6px 0}
.mdh1{font-size:20px;font-weight:900;color:#D4F25A;margin-bottom:6px}
pre.log{white-space:pre-wrap;word-break:break-word;background:#0b0c0e;border:1px solid #252830;border-radius:10px;padding:12px 14px;font:16px/1.6 Consolas,'Malgun Gothic',monospace;color:#cfd4df;max-height:240px;overflow:auto;margin:8px 0 0}
.vplayer{width:100%;max-width:860px;aspect-ratio:16/9;background:#000;border-radius:14px;display:block;margin:12px auto}
.toast{position:fixed;top:24px;left:50%;transform:translateX(-50%);background:#D4F25A;color:#0E0F12;padding:15px 26px;border-radius:14px;font-weight:900;font-size:18px;display:none;z-index:80;box-shadow:0 8px 26px rgba(0,0,0,.6)}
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
  window._tt=setTimeout(function(){el.style.display='none'}, 4000);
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
    toast((label||'내용')+'을 복사했습니다.');
  });
}
function fillPresetTopic(kw, notes){
  var kEl=document.getElementById('new_kw');
  var nEl=document.getElementById('new_notes');
  if(kEl)kEl.value=kw;
  if(nEl)nEl.value=notes||'';
  toast('추천 주제가 자동 입력되었습니다. 아래 노란 버튼을 눌러 생성하세요!');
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
  if(!kw){toast('영상 주제를 입력하시거나 위 추천 주제 버튼을 눌러 주세요.', true);return;}
  var files=document.getElementById('new_files').files;
  var chks=document.querySelectorAll('input[name="drv_vid"]:checked');
  if(files.length===0 && chks.length===0){
    toast('사용할 영상을 1개 이상 체크해 주세요.', true);
    return;
  }
  var btn=document.getElementById('btn_create_ep');
  btn.disabled=true;
  btn.textContent='⏳ 제목 · 썸네일 · 대본을 자동으로 만드는 중입니다...';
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
      btn.textContent='✨ 선택한 영상으로 제목 · 썸네일 · 대본 한 번에 만들기';
      return;
    }
    toast(j.message||'새 회차 생성을 시작했습니다.');
    setTimeout(function(){location.href=P+'/ep/'+j.ep;}, 500);
  }catch(e){
    toast('업로드 오류: '+e, true);
    btn.disabled=false;
    btn.textContent='✨ 선택한 영상으로 제목 · 썸네일 · 대본 한 번에 만들기';
  }
}
function openGoogleOAuthPopup(ev){
  if(ev)ev.preventDefault();
  var w=540,h=720;
  var l=Math.max(0,(screen.width-w)/2),t=Math.max(0,(screen.height-h)/2);
  var pop=window.open(P+'/oauth/start?popup=1','hansung_google_oauth','width='+w+',height='+h+',left='+l+',top='+t+',resizable=yes,scrollbars=yes');
  if(!pop){location.href=P+'/oauth/start';return false;}
  toast('구글 로그인 창이 열렸습니다. 연결할 유튜브 계정을 선택해 주세요.');
  return false;
}
async function publishToYoutube(ep){
  var privEl=document.getElementById('yt_priv_'+ep);
  var priv=privEl?privEl.value:'unlisted';
  var privKo={'unlisted':'검수용 일부공개','private':'나만 보기(비공개)','public':'전체 공개'}[priv]||priv;
  var tEl=document.getElementById('yt_title_'+ep);
  var dEl=document.getElementById('yt_desc_'+ep);
  var cEl=document.getElementById('yt_comm_'+ep);
  if(!confirm(ep.toUpperCase()+' 완성 영상을 유튜브에 ['+privKo+'] 상태로 지금 올릴까요?'))return;
  toast('유튜브로 영상·썸네일·댓글을 올리는 중입니다. 잠시만 기다려 주세요...');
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
        f"<div class='muted' style='margin-top:3px'>{esc(c['detail'])}</div></div>"
        for c in conns
    )
    yt_badge = (
        f"<span class='bd ok'>📺 유튜브 채널 연결됨</span>"
        if yt_c["ok"]
        else f"<a href='{PREFIX}/accounts' class='bd fix' onclick='event.stopPropagation()'>🔴 유튜브 채널 연결하기 →</a>"
    )
    return f"""
    <details class="acct">
      <summary>
        <span>{dot} <b>유튜브 채널 · 영상 제작 도구 연결 상태</b> ({ok_cnt}/{len(conns)}개 정상)</span>
        {yt_badge}
      </summary>
      <div class="in">
        <div class="acct-grid">{items}</div>
        <div class="row" style="justify-content:flex-end;margin-top:10px">
          <a href="{PREFIX}/accounts" class="btn sm">🔗 유튜브 계정 연결 관리 화면으로 이동 →</a>
        </div>
      </div>
    </details>
    """


def render_ep_switcher(cur_ep, suffix=""):
    """회차 빠른 전환 탭바 (1회차, 2회차...)."""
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
        f"<a href='{PREFIX}/accounts' style='display:block;background:#132218;border:2px solid #1f7a4a;border-radius:14px;padding:12px 14px;color:#fff'>"
        f"<div style='font-size:16px;color:#8de3a8;font-weight:900'>🟢 유튜브 채널 연결됨</div>"
        f"<div style='font-weight:900;font-size:17px;margin-top:3px'>{esc(yt_ch.get('title') or '한성쇼케이스')}</div></a>"
        if yt_ok
        else f"<a href='{PREFIX}/accounts' style='display:block;background:#261515;border:2px solid #a32d2d;border-radius:14px;padding:12px 14px;color:#fff'>"
             f"<div style='font-size:16px;color:#ff9d9d;font-weight:900'>🔴 유튜브 채널 미연결</div>"
             f"<div style='font-weight:900;font-size:16.5px;margin-top:3px;color:#D4F25A'>여기를 눌러 채널 연결 →</div></a>"
    )

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · 한성쇼케이스 유튜브</title>
<style>{CSS}</style>
</head><body>
<header class="top">
  <a href="{PREFIX}" class="lg">한성쇼케이스 유튜브</a>
  <span class="mdb">유튜브 자동제작</span>
  <div class="pg">{esc(title)}</div>
</header>
<nav class="side">
  <div class="brand">
    <a href="{PREFIX}" class="b-title">한성쇼케이스 유튜브</a>
    <span class="b-sub">유튜브 영상 자동제작</span>
  </div>

  <div class="sec-lbl">1. 영상 기획 · 보관함</div>
  <a href="{PREFIX}" class="nav-it {'on' if nav=='home' else ''}">
    <span class="ic">🏠</span><span>전체 현황 (홈)</span><span class="sub">{len(eps)}편</span>
  </a>
  <a href="{PREFIX}/plan" class="nav-it {'on' if nav=='plan' else ''}">
    <span class="ic">✨</span><span>새 영상 만들기</span>
  </a>
  <a href="{PREFIX}/sources" class="nav-it {'on' if nav=='sources' else ''}">
    <span class="ic">📁</span><span>현장 영상 보관함</span><span class="sub">{src_cnt}개</span>
  </a>

  <div class="sec-lbl">2. 대본 승인 · 영상 제작</div>
  <a href="{PREFIX}/ep/{esc(cur_ep)}" class="nav-it {'on' if nav=='ep' else ''}">
    <span class="ic">📋</span><span>제목·썸네일·대본 승인</span><span class="sub">{esc(cur_ep.upper())}</span>
  </a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}/produce" class="nav-it {'on' if nav=='produce' else ''}">
    <span class="ic">🎬</span><span>영상 자동 제작</span><span class="sub">8단계</span>
  </a>

  <div class="sec-lbl">3. 유튜브 올리기 · 설정</div>
  <a href="{PREFIX}/history" class="nav-it {'on' if nav=='history' else ''}">
    <span class="ic">📜</span><span>발행 내역 · 업로드</span><span class="sub">{pub_cnt}/{len(eps)}</span>
  </a>
  <a href="{PREFIX}/accounts" class="nav-it {'on' if nav=='accounts' else ''}">
    <span class="ic">🔗</span><span>유튜브 계정 연결</span><span class="sub">{'완료' if yt_ok else '필요'}</span>
  </a>

  <div class="side-ep">
    <div class="sec-lbl" style="padding-top:0">회차 바로 선택</div>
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
    """source/drive_*/ 에 내려받은 영상들을 최신 폴더 순으로 정렬해 반환."""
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
        folder_label = "정육쇼케이스 신규 폴더" if "1qP9F" in f.parent.name else (
            "정육평대 영상 폴더" if "10uD6" in f.parent.name else "현장 촬영 폴더"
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
        raw_cat = C.read_json(C.SOURCE / "drive_catalog.json", []) or []
        for item in raw_cat:
            fl = str(item.get("folder_label") or "")
            item["folder_label"] = re.sub(r"\([^)]*\)", "", fl).strip() or "현장 촬영 폴더"
        return raw_cat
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
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일 준비 중...</div>'
        )
        next_action_txt = (
            "지금 할 일: 1단계 제목 승인하기" if not c_title else
            "지금 할 일: 2단계 썸네일 승인하기" if not c_thumb else
            "지금 할 일: 3단계 대본 승인하기" if not c_script else
            ("지금 할 일: 유튜브에 영상 올리기" if s["has_final"] else "지금 할 일: 영상 자동 제작 시작하기")
        )
        next_action_href = (
            f"{PREFIX}/ep/{esc(ep)}" if c_cnt < 3 else
            (f"{PREFIX}/history" if s["has_final"] else f"{PREFIX}/ep/{esc(ep)}/produce")
        )
        rec = Y.get_publish_record(ep)
        yt_badge = (
            f"<a href='{esc(rec.get('url'))}' target='_blank' class='bd done'>📺 유튜브 게시 완료 ↗</a>"
            if rec.get("url")
            else ("<span class='bd ok'>🎬 완성 영상 준비됨 (업로드 가능)</span>" if s["has_final"] else "<span class='bd unk'>유튜브 올리기 전</span>")
        )
        ep_cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="margin-bottom:8px">
                <b style="font-size:21px;color:#D4F25A">{esc(ep.upper())}</b>
                <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
                <span class="bd {'ok' if c_cnt==3 else 'wait'}">승인 단계 {c_cnt}/3 완료</span>
                {yt_badge}
              </div>
              <div style="font-size:21px;font-weight:900;margin-bottom:8px;line-height:1.4">
                <a href="{PREFIX}/ep/{esc(ep)}" style="color:#fff">{esc(s['title'] or '(제목 생성 중)')}</a>
              </div>
              <div class="muted">주제: <b>{esc(meta.get('keyword') or '-')}</b> · 대본 길이 {s['chars']:,}자 (약 {mins}분 분량)</div>
              <div class="steps" title="영상 제작 8단계 진행률">{bars}</div>
              <div class="row" style="margin-top:12px">
                <a class="btn pri" href="{next_action_href}">👉 {esc(next_action_txt)} →</a>
                <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}">📋 제목·썸네일·대본 보기</a>
                <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">🎬 영상 제작 화면</a>
              </div>
            </div>
          </div>
        </div>
        """)

    acct_alert = (
        f"""<div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#8de3a8;font-size:19px">🟢 한성쇼케이스 유튜브 채널 연결됨: {esc(yt_ch.get('title'))}</b>
              <div class="muted" style="margin-top:4px">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 총 영상 {esc(yt_ch.get('video_count','0'))}개 · 완성된 영상을 [발행 내역] 메뉴에서 바로 유튜브에 올릴 수 있습니다.</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn sm">계정 연결 설정 보기</a>
          </div>
        </div>"""
        if yt_ok
        else f"""<div class="card" style="background:#261717;border-color:#a32d2d">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#ff9d9d;font-size:19px">🔴 한성쇼케이스 유튜브 채널 로그인이 아직 안 되어 있습니다</b>
              <div class="muted" style="margin-top:4px">대본·썸네일·목소리·영상 제작 도구는 모두 정상입니다. 완성된 영상을 유튜브에 바로 올리시려면 오른쪽 버튼을 눌러 한성쇼케이스 유튜브 계정으로 로그인해 주세요.</div>
            </div>
            <div class="row">
              <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn pri">🔑 구글 로그인으로 유튜브 채널 연결하기 →</a>
              <a href="{PREFIX}/accounts" class="btn sm">연결 상태 보기</a>
            </div>
          </div>
        </div>"""
    )

    body = f"""
    <div class="page-hd">
      <div>
        <h1>🏠 한성쇼케이스 유튜브 전체 현황</h1>
        <div class="ph-sub">왼쪽 메뉴에서 원하는 작업을 고르시거나, 아래 회차 카드에서 <b>[👉 지금 할 일]</b> 노란 버튼을 누르시면 다음 순서로 바로 이동합니다.</div>
      </div>
      <div class="row">
        <a href="{PREFIX}/plan" class="btn pri">✨ 새 영상 만들기</a>
        <a href="{PREFIX}/history" class="btn">📜 발행 내역 · 유튜브 올리기</a>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="k-lbl">📁 현장 촬영 영상</div>
        <div class="k-val">{len(src_vids)}개</div>
        <div class="k-sub">구글 드라이브 자동 수집</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📋 전체 기획 회차</div>
        <div class="k-val">{len(eps)}편</div>
        <div class="k-sub">대본 승인 완료 {confirmed_cnt}편</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">🎬 완성된 영상</div>
        <div class="k-val">{final_cnt}편</div>
        <div class="k-sub">고화질 가로형 영상</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📺 유튜브 게시 완료</div>
        <div class="k-val">{pub_cnt}편</div>
        <div class="k-sub">{'채널 정상 연결됨' if yt_ok else '유튜브 계정 연결 대기'}</div>
      </div>
    </div>

    {acct_alert}

    <div class="row" style="justify-content:space-between;margin-top:20px">
      <h2 style="margin:0">회차별 진행 현황 ({len(eps)}편)</h2>
      <a href="{PREFIX}/plan" class="btn pri">+ 새 회차 영상 만들기</a>
    </div>
    {"".join(ep_cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"}
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("전체 현황 (홈)", body, nav="home", cur_ep=cur_ep, auto_poll_sec=4 if (drv_running or any_gen_running) else 0)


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
            else "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 현장 영상</div>"
        )
        drv_cards.append(f"""
        <label class="drv-card" data-folder="{esc(v['folder'], True)}">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:6px">
            <input type="checkbox" name="drv_vid" value="{esc(v['rel'], True)}" data-folder="{esc(v['folder'], True)}" {"checked" if is_chk else ""} onchange="updateSelectedCount()">
            <b style="font-size:16.5px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <span class="muted">{v['mb']:.0f}MB</span>
          </div>
          <div class="row" style="justify-content:space-between">
            <span class="muted">{esc(v['folder_label'])}</span>
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" onclick="event.stopPropagation()">▶ 영상 보기</a>
          </div>
        </label>
        """)

    drv_grid_html = "".join(drv_cards) or "<div class='muted' style='padding:14px'>보관된 현장 영상이 없습니다.</div>"
    body = f"""
    <div class="page-hd">
      <div>
        <h1>✨ 새 영상 만들기 (제목 · 썸네일 · 대본 자동 작성)</h1>
        <div class="ph-sub">① 사용할 현장 영상을 고르고 → ② 주제를 누르거나 입력한 뒤 → ③ 맨 아래 노란 버튼을 누르시면 제목 5개, 썸네일 3종, 대본이 자동으로 만들어집니다.</div>
      </div>
      <a href="{PREFIX}/sources" class="btn sm">📁 현장 영상 보관함 전체보기</a>
    </div>

    <div class="card srcbox">
      <form onsubmit="createEpisodeForm(event)">
        <div class="row" style="justify-content:space-between">
          <label style="font-weight:900;font-size:20px;color:#D4F25A">
            ① 이번 영상에 쓸 현장 촬영 영상 고르기 (현재 <span id="sel_vid_cnt">{init_checked_cnt}</span>개 선택됨 / 전체 {len(src_vids)}개)
          </label>
          <div class="row">
            <button type="button" class="sm flt-btn pri" data-f="" onclick="filterDriveCards('')">전체 폴더 보기</button>
            <button type="button" class="sm flt-btn" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">정육쇼케이스 신규 폴더</button>
            <button type="button" class="sm flt-btn" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">정육평대 영상 폴더</button>
            <button type="button" class="sm" onclick="document.querySelectorAll('input[name=drv_vid]').forEach(function(c,i){{c.checked=(i<6)}});updateSelectedCount()">최신 6개 자동 선택</button>
            <button type="button" class="sm" onclick="selectFolderVids('', false)">선택 모두 해제</button>
          </div>
        </div>
        <div class="drv-grid" style="margin-top:10px">{drv_grid_html}</div>

        <div style="margin-top:18px;padding-top:14px;border-top:1px solid #282c36">
          <label style="font-weight:900;font-size:20px;color:#D4F25A">② 어떤 주제로 영상을 만들까요? (아래 추천 주제 버튼을 누르면 자동 입력됩니다)</label>
          <div class="topic-chips">
            <button type="button" class="sm" onclick="fillPresetTopic('정육 쇼케이스 라지에이터 청소와 여름철 온도 관리법','한 달 1회 라지에이터 먼지 청소, 기계실 통풍 간격 확보')">👆 라지에이터 청소 · 온도 관리법</button>
            <button type="button" class="sm" onclick="fillPresetTopic('설치 현장에서 꼭 확인해야 할 쇼케이스 체크리스트 5가지','바닥 수평 맞추기, 배수 호스 물 빠짐, 단독 전원 콘센트 확인')">👆 설치 현장 필수 체크리스트 5가지</button>
            <button type="button" class="sm" onclick="fillPresetTopic('정육점 직냉식 vs 간냉식 쇼케이스 우리 매장 선택 기준','고기 수분·색감 유지 비교, 대면형과 오픈형 매장별 추천')">👆 직냉식 vs 간냉식 선택 기준</button>
            <button type="button" class="sm" onclick="fillPresetTopic('여름철 쇼케이스 유리창 습기·결로 생기는 진짜 이유와 해결법','복층 페어 유리 단열 확인, 매장 습도와 문 밀착 점검')">👆 유리창 습기 · 결로 해결법</button>
            <button type="button" class="sm" onclick="fillPresetTopic('중고 쇼케이스 살 때 속지 않고 상태 확인하는 방법','콤프레서 소리, 제조 연식 명판, 가스 배관 누설 확인법')">👆 중고 쇼케이스 고를 때 확인법</button>
          </div>
          <div class="r2">
            <div>
              <label style="font-weight:800;font-size:17px;color:#fff">영상 주제 (직접 수정하셔도 됩니다)</label>
              <input type="text" id="new_kw" placeholder="예: 정육 쇼케이스 라지에이터 청소와 설치 현장 체크리스트" required>
            </div>
            <div>
              <label style="font-weight:800;font-size:17px;color:#e4e7ee">추가로 강조할 내용 (비워두셔도 됩니다)</label>
              <input type="text" id="new_notes" placeholder="예: 먼지 청소 주기, 설치 현장 수평·배선 확인">
            </div>
          </div>
        </div>

        <details style="margin-top:12px">
          <summary>📁 내 컴퓨터나 휴대폰에 있는 영상 파일 추가로 올리기 (선택사항)</summary>
          <div class="in">
            <input type="file" id="new_files" accept="video/*" multiple>
          </div>
        </details>

        <div class="row" style="margin-top:18px;justify-content:flex-end">
          <button type="submit" id="btn_create_ep" class="pri" style="min-height:60px;font-size:20px;padding:0 28px">✨ 선택한 영상으로 제목 · 썸네일 · 대본 한 번에 만들기 →</button>
        </div>
      </form>
    </div>
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("새 영상 만들기", body, nav="plan", cur_ep=cur_ep)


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
        clean_msg = re.sub(r"\([^)]*\)", "", str(drv.get("msg") or "")).strip()
        drv_info += f"<div style='margin-top:8px;font-weight:800;color:#D4F25A'>{esc(clean_msg)} <span class='muted'>({esc(drv.get('updated_at',''))})</span></div>"

    cards = []
    for v in src_vids:
        th_box = (
            f"<img src='{v['thumb']}' alt='{esc(v['name'])}' loading='lazy'>"
            if v["thumb"]
            else "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 현장 영상</div>"
        )
        cards.append(f"""
        <div class="drv-card" data-folder="{esc(v['folder'], True)}" style="cursor:default">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:6px">
            <b style="font-size:17px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <span class="bd unk">{v['mb']:.0f}MB</span>
          </div>
          <div class="muted">{esc(v['folder_label'])}</div>
          <div class="row" style="justify-content:space-between;margin-top:6px">
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" class="btn sm">▶ 원본 보기</a>
            <a href="{PREFIX}/plan?vid={esc(v['rel'])}" class="btn pri sm">✨ 이 영상으로 제작</a>
          </div>
        </div>
        """)

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📁 현장 촬영 영상 보관함 (총 {len(src_vids)}개)</h1>
        <div class="ph-sub">구글 드라이브 폴더 2곳에 새 현장 영상을 올리시면 3분마다 자동으로 이곳에 가져옵니다.</div>
      </div>
      <div class="row">
        <button type="button" class="pri" onclick="toast('구글 드라이브에서 새 영상을 확인하고 가져옵니다...');api(P+'/api/drive/sync_now',{{}},'reload')" {"disabled" if drv_running else ""}>
          {"⏳ 새 영상 가져오는 중..." if drv_running else "🔄 지금 새 영상 확인 · 가져오기"}
        </button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <b style="font-size:19px;color:#D4F25A">☁ 자동 연결된 구글 드라이브 폴더 (2곳)</b>
          <div class="muted" style="margin-top:6px;line-height:1.8">
            1) <a href="https://drive.google.com/drive/folders/1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj" target="_blank"><b>① 정육쇼케이스 신규 촬영 폴더 열기 ↗</b></a> (현재 {cnt_1qp}개 보관 중)<br>
            2) <a href="https://drive.google.com/drive/folders/10uD6Im91oR7OjuZQjof0nHWGveVBzReQ" target="_blank"><b>② 정육평대 촬영 영상 폴더 열기 ↗</b></a> (현재 {cnt_10u}개 보관 중)
          </div>
        </div>
        <span class="bd {'mk' if drv_running else 'ok'}">{'⏳ 새 영상 확인 중' if drv_running else '🟢 3분마다 자동 수집 켜짐'}</span>
      </div>
      {drv_info}
    </div>

    <div class="row" style="justify-content:space-between;margin:16px 0 10px">
      <div class="row">
        <button type="button" class="sm flt-btn pri" data-f="" onclick="filterDriveCards('')">전체 영상 보기 ({len(src_vids)}개)</button>
        <button type="button" class="sm flt-btn" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">① 정육쇼케이스 신규 폴더 ({cnt_1qp}개)</button>
        <button type="button" class="sm flt-btn" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">② 정육평대 영상 폴더 ({cnt_10u}개)</button>
      </div>
      <a href="{PREFIX}/plan" class="btn pri">✨ 여러 영상 골라서 새 회차 만들기 →</a>
    </div>

    <div class="drv-grid full">{"".join(cards)}</div>
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("현장 영상 보관함", body, nav="sources", cur_ep=cur_ep, auto_poll_sec=4 if drv_running else 0)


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

    # 품질·사실 규칙 게이트
    rules = R.check_episode_rules(ep)
    pass_cnt = sum(1 for r in rules if r["ok"])
    rule_items = "".join(
        f"<div class='rule-item {'pass' if r['ok'] else 'warn'}'>"
        f"<div><b>{'✓' if r['ok'] else '⚠'} [{esc(r['id'])}] {esc(r['title'])}</b></div>"
        f"<div class='muted' style='margin-top:4px'>{esc(r['detail'])}</div></div>"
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
        <div style="font-size:16px;color:#c7ccd6;font-weight:800">순서 1</div>
        <div style="font-weight:900;font-size:18px;color:{'#9be6b2' if c_title else '#D4F25A'}">① 제목 승인</div>
        <div class="muted">{'✓ 승인 완료' if c_title else '👉 지금 승인해 주세요'}</div>
      </div>
      <div class="sf-box {'done' if c_thumb else ('cur' if cur_step==2 else '')}">
        <div style="font-size:16px;color:#c7ccd6;font-weight:800">순서 2</div>
        <div style="font-weight:900;font-size:18px;color:{'#9be6b2' if c_thumb else ('#D4F25A' if cur_step==2 else '#999')}">② 썸네일 승인</div>
        <div class="muted">{'✓ 승인 완료' if c_thumb else ('👉 지금 승인해 주세요' if cur_step==2 else '🔒 1단계 제목 승인 후 열림')}</div>
      </div>
      <div class="sf-box {'done' if c_script else ('cur' if cur_step==3 else '')}">
        <div style="font-size:16px;color:#c7ccd6;font-weight:800">순서 3</div>
        <div style="font-weight:900;font-size:18px;color:{'#9be6b2' if c_script else ('#D4F25A' if cur_step==3 else '#999')}">③ 대본 승인</div>
        <div class="muted">{'✓ 승인 완료' if c_script else ('👉 지금 승인해 주세요' if cur_step==3 else '🔒 2단계 썸네일 승인 후 열림')}</div>
      </div>
      <div class="sf-box {'cur' if cur_step==4 else ''}">
        <div style="font-size:16px;color:#c7ccd6;font-weight:800">순서 4</div>
        <div style="font-weight:900;font-size:18px;color:{'#D4F25A' if c_all else '#999'}">④ 영상 자동 제작</div>
        <div class="muted">{'🔓 제작 시작 가능' if c_all else '🔒 1~3단계 모두 승인 후 열림'}</div>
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
          {"<span class='bd wait'>현재 선택됨</span>" if c == s["title"] else "<span class='muted'>누르면 이 제목으로 변경</span>"}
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
        <div class="{'v-on' if is_on else ''}" style="background:#12141a;padding:12px;border-radius:14px;border:2px solid {'#D4F25A' if is_on else '#282c36'}">
          <img src="{img_url}" alt="시안 {esc(vid)}">
          <div class="row" style="justify-content:space-between;margin-top:8px">
            <b style="font-size:18px">시안 {esc(vid)} ({esc(v.get('label',''))})</b>
            <button type="button" class="sm {'pri' if is_on else ''}" onclick="api(P+'/api/ep/select_thumb',{{ep:'{esc(ep)}',variant_id:'{esc(vid)}'}},'reload')">
              {"✓ 현재 선택된 표지" if is_on else f"시안 {esc(vid)}로 선택하기"}
            </button>
          </div>
          <div class="muted" style="margin-top:6px">
            "{esc(v.get('quote_white',''))}{esc(v.get('quote_green',''))}" / {esc(v.get('line1',''))} · {esc(v.get('line2',''))}
          </div>
        </div>
        """)

    alts_html = ""

    # --- 3단계: 대본 섹션별 보기 & 섹션별 부분 수정 & 바탕화면 저장 & 컨펌 ---
    head_html, _ = E.render_script_html(md)
    _, sec_blocks = _split_script_sections(md)
    mins = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
    sec_total = int(round(s["chars"] / 6.9)) if s["chars"] else 0
    m_part, s_part = divmod(sec_total, 60)

    sec_html_list = []
    for idx, blk in enumerate(sec_blocks):
        first_ln = blk.splitlines()[0].lstrip("# ").strip() if blk.splitlines() else f"문단 {idx+1}"
        _, rendered_blk = E.render_script_html("---\n" + blk)
        sec_html_list.append(f"""
        <div class="sec-card">
          <div class="row" style="justify-content:space-between">
            <span class="bd unk">대본 {idx+1}/{len(sec_blocks)}번째 문단</span>
            <button type="button" class="sm" onclick="var bx=document.getElementById('pfix_{idx}');bx.style.display=(bx.style.display==='none'?'block':'none')">✏ 이 문단만 내용 고치기</button>
          </div>
          <div>{rendered_blk}</div>
          <div id="pfix_{idx}" style="display:none;margin-top:12px;padding-top:12px;border-top:1px dashed #323644">
            <div class="muted" style="margin-bottom:6px"><b>[{esc(first_ln)}]</b> 문단만 고칩니다 (다른 문단은 그대로 유지됩니다).</div>
            <div class="row">
              <input type="text" id="pfix_inp_{idx}" placeholder="예: 말투를 더 친근하게 바꾸고, 여름철 습기 사례를 한 줄 추가해 줘" style="flex:1">
              <button type="button" class="pri sm" onclick="var v=document.getElementById('pfix_inp_{idx}').value.trim();if(!v){{toast('고칠 내용을 입력해 주세요',true);return;}}toast('해당 문단만 고치는 중...');api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},instruction:v}},'reload')">이 문단 수정 적용</button>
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
        f"<div class='row' style='justify-content:space-between;padding:9px 12px;background:#12141a;border-radius:10px;margin:6px 0'>"
        f"<span><b>{esc(x['title'])}</b> <span class='muted'>— {esc(x['msg'])}</span></span>"
        f"<span class='bd {'ok' if x['state']=='done' else 'mk' if x['state']=='running' else 'fix' if x['state']=='error' else 'unk'}'>{esc('완료' if x['state']=='done' else '진행중' if x['state']=='running' else '대기')}</span></div>"
        for x in st_list
    )

    gen_banner = ""
    if gen_running:
        gen_banner = f"""
        <div class="card srcbox" style="background:#232110">
          <div style="font-size:20px;font-weight:900;color:#D4F25A">⏳ 선택한 영상과 주제로 제목 · 썸네일 · 대본을 만들고 있습니다...</div>
          <div class="muted" style="margin-top:6px">{esc(meta.get('gen_msg') or '잠시만 기다려 주세요 (자동으로 새로고침됩니다)...')}</div>
        </div>
        """
    elif gen_state == "error":
        gen_banner = f"""
        <div class="card" style="border-color:#a32d2d;background:#261313">
          <div style="font-size:19px;font-weight:900;color:#ff9d9d">⚠ 생성 중 오류 발생: {esc(meta.get('gen_msg'))}</div>
        </div>
        """

    fb_items = E.feedback_list(ep)
    fb_html = ""
    if fb_items:
        rows = "".join(
            f"<div class='card' style='background:#13151a;margin:8px 0'><div style='font-weight:800;color:#D4F25A'>{esc(it['head'])}</div><div style='white-space:pre-wrap;margin-top:4px'>{esc(it['body'])}</div></div>"
            for it in reversed(fb_items)
        )
        fb_html = f"<details><summary>과거 수정 요청 메모 기록 ({len(fb_items)}건)</summary><div class='in'>{rows}</div></details>"

    thumb_confirm_btn = (
        f"""<button type="button" class="{'ok' if c_thumb else 'pri'}" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'thumb',val:{'false' if c_thumb else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
          {"✓ 2단계 썸네일 승인됨 (다시 고르려면 클릭)" if c_thumb else "✓ 2단계: 이 썸네일로 승인 완료 (3단계 대본으로 →)"}
        </button>"""
        if c_title
        else """<button type="button" disabled>🔒 1단계 제목을 먼저 승인해 주세요</button>"""
    )

    script_confirm_btn = (
        f"""<button type="button" class="{'ok' if c_script else 'pri'}" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'script',val:{'false' if c_script else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
          {"✓ 3단계 대본 승인됨 (해제)" if c_script else "✓ 3단계: 대본 최종 승인 완료 (영상 제작 열기 →)"}
        </button>"""
        if (c_title and c_thumb)
        else """<button type="button" disabled>🔒 1단계 제목과 2단계 썸네일을 먼저 승인해 주세요</button>"""
    )

    # 60대 맞춤형: 맨 위 "지금 하실 일" 왕버튼 배너
    if cur_step == 1:
        hero_box = f"""
        <div class="guide-hero">
          <div>
            <div class="gh-step">👉 지금 하실 일 (순서 1 / 3)</div>
            <div class="gh-title">① 유튜브 제목을 확인하고 오른쪽 노란 승인 버튼을 눌러 주세요</div>
            <div class="gh-desc">현재 선택된 제목: <b>{esc(s['title'])}</b> (아래에서 다른 후보로 바꾸실 수도 있습니다)</div>
          </div>
          <button type="button" class="pri" style="min-height:60px;font-size:19px;padding:0 26px" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'title',val:true,auto_edit:true}},'reload')">
            ✓ 1단계: 현재 제목으로 승인하기 →
          </button>
        </div>
        """
    elif cur_step == 2:
        hero_box = f"""
        <div class="guide-hero">
          <div>
            <div class="gh-step">👉 지금 하실 일 (순서 2 / 3)</div>
            <div class="gh-title">② 썸네일 표지 그림(시안 A·B·C)을 확인하고 승인 버튼을 눌러 주세요</div>
            <div class="gh-desc">현재 선택된 표지: <b>시안 {esc(chosen_tid)}</b> (아래에서 시안 A·B·C를 비교하거나 글자를 고칠 수 있습니다)</div>
          </div>
          <button type="button" class="pri" style="min-height:60px;font-size:19px;padding:0 26px" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'thumb',val:true,auto_edit:true}},'reload')">
            ✓ 2단계: 현재 썸네일로 승인하기 →
          </button>
        </div>
        """
    elif cur_step == 3:
        hero_box = f"""
        <div class="guide-hero">
          <div>
            <div class="gh-step">👉 지금 하실 일 (순서 3 / 3)</div>
            <div class="gh-title">③ 아래 대본 내용을 읽어보시고 최종 승인 버튼을 눌러 주세요</div>
            <div class="gh-desc">대본 길이: {s['chars']:,}자 (약 {m_part}분 {s_part}초 분량) · 고치고 싶은 문단이 있으면 [✏ 이 문단만 내용 고치기]를 누르세요.</div>
          </div>
          <button type="button" class="pri" style="min-height:60px;font-size:19px;padding:0 26px" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'script',val:true,auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
            ✓ 3단계: 대본 최종 승인 완료하기 →
          </button>
        </div>
        """
    else:
        hero_box = f"""
        <div class="guide-hero" style="background:#132519;border-color:#1f7a4a">
          <div>
            <div class="gh-step" style="color:#8de3a8">✓ 1단계 제목 · 2단계 썸네일 · 3단계 대본 승인이 모두 끝났습니다!</div>
            <div class="gh-title">이제 오른쪽 버튼을 누르시면 영상 자동 제작(1~8단계)이 시작됩니다</div>
            <div class="gh-desc">목소리 녹음, 자막 생성, 색감 보정, 영상 합치기까지 자동으로 진행됩니다.</div>
          </div>
          <button type="button" class="pri" style="min-height:60px;font-size:19px;padding:0 26px" {"disabled" if any_stage_running else ""} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:1}},'{PREFIX}/ep/{esc(ep)}/produce')">
            {"⏳ 영상 자동 제작 진행 중..." if any_stage_running else "🚀 영상 자동 제작 시작하기 →"}
          </button>
        </div>
        """

    body = f"""
    <div class="page-hd">
      <div>
        <h1>📋 {esc(ep.upper())} 제목 · 썸네일 · 대본 승인하기</h1>
        <div class="ph-sub">① 제목 → ② 썸네일 표지 → ③ 대본 순서대로 확인하고 승인 버튼을 누르시면 ④ 영상 제작이 시작됩니다.</div>
      </div>
      <div class="row">
        <a href="{PREFIX}/ep/{esc(ep)}/produce" class="btn sm">🎬 영상 제작 화면 →</a>
        <a href="{PREFIX}/history" class="btn sm">📜 발행 내역 · 업로드</a>
      </div>
    </div>
    {render_ep_switcher(ep, "")}
    {gen_banner}
    {hero_box}

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <b style="font-size:21px;color:#D4F25A">{esc(ep.upper())} 진행 단계 한눈에 보기</b>
          <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
        </div>
        <div class="row">
          <label class="row" style="color:#e0e3ec;cursor:pointer">
            <input type="checkbox" id="chk_auto_edit" {"checked" if meta.get("auto_edit_on_confirm", True) else ""}>
            <span>3단계 대본 승인 시 바로 영상 제작 시작하기</span>
          </label>
        </div>
      </div>
      {stepper_html}
      <div class="row" style="margin-top:10px">
        <button type="button" class="sm" onclick="api(P+'/api/ep/undo',{{ep:'{esc(ep)}'}},'reload')">↩ 직전 승인 상태로 되돌리기</button>
        <button type="button" class="sm" onclick="api(P+'/api/ep/copy_txt',{{ep:'{esc(ep)}'}})">📋 대본 글자 파일로 바탕화면에 저장</button>
      </div>
    </div>

    <!-- ① 1단계: 제목 -->
    <details class="stage-box" {open_s1}>
      <summary>
        <span class="bd {'ok' if c_title else 'wait'}">순서 1</span>
        <span>① 유튜브 제목 고르기 · 승인</span>
        <span class="bd {'ok' if c_title else 'wait'}">{'✓ 1단계 승인 완료' if c_title else '👉 1단계 승인 대기'}</span>
      </summary>
      <div class="in">
        <div class="muted" style="margin-bottom:8px">아래 추천 제목 5개 중 마음에 드는 것을 누르시거나 글자를 직접 고친 뒤 <b>[✓ 1단계 제목 승인 완료]</b>를 눌러 주세요:</div>
        <div class="row">
          <input type="text" id="title_inp" value="{esc(s['title'], True)}" style="flex:1;font-weight:800;font-size:18px">
          <button type="button" class="sm" onclick="api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:document.getElementById('title_inp').value.trim()}},'reload')">직접 고친 제목 저장</button>
          <button type="button" class="{'ok' if c_title else 'pri'}" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'title',val:{'false' if c_title else 'true'},auto_edit:document.getElementById('chk_auto_edit').checked}},'reload')">
            {"✓ 1단계 제목 승인됨 (해제)" if c_title else "✓ 1단계: 이 제목으로 승인 완료 (2단계로 →)"}
          </button>
        </div>
        <div class="muted" style="margin-top:12px"><b>추천 제목 후보 ({len(cands)}개) — 누르면 바로 적용됩니다:</b></div>
        <div class="cand-list">{cand_rows}</div>
      </div>
    </details>

    <!-- ② 2단계: 썸네일 -->
    <details class="stage-box" {open_s2}>
      <summary>
        <span class="bd {'ok' if c_thumb else ('wait' if c_title else 'unk')}">순서 2</span>
        <span>② 유튜브 표지 그림(썸네일) 고르기 · 승인</span>
        <span class="bd {'ok' if c_thumb else ('wait' if c_title else 'unk')}">{'✓ 2단계 승인 완료' if c_thumb else ('👉 2단계 승인 대기' if c_title else '🔒 1단계 제목 승인 필요')}</span>
      </summary>
      <div class="in">
        {"" if c_title else "<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 위의 1단계(제목)를 먼저 승인해 주세요.</b> 제목이 확정되면 2단계 썸네일 승인 버튼이 열립니다.</div>"}
        <div class="row" style="justify-content:space-between">
          <div class="muted">현재 크게 보이는 대표 표지 그림 (선택된 시안: <b>시안 {esc(chosen_tid)}</b>)</div>
          {thumb_confirm_btn}
        </div>
        {f'<img class="thumb-big" src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={ts_now}" alt="썸네일">' if s["has_thumb"] else '<div class="muted">표지 그림을 준비 중입니다.</div>'}

        <div style="margin-top:14px;font-weight:900;font-size:19px;color:#D4F25A">🎨 표지 그림 시안 3가지 (A / B / C) — 마음에 드는 시안의 [선택하기]를 누르세요</div>
        <div class="alt-grid">{"".join(var_cards)}</div>

        <details style="margin-top:14px">
          <summary>🖌 표지 그림 속 글자나 색상 직접 고쳐서 다시 그리기</summary>
          <div class="in">
            <div class="r2">
              <div>
                <label class="muted">왼쪽 위 짧은 꼬리표 (2~4글자)</label>
                <input type="text" id="th_lbl" value="{esc(cur_tv.get('label','제조사'), True)}">
              </div>
              <div>
                <label class="muted">맨 아래 큰 글씨 색상</label>
                <select id="th_col">
                  <option value="MINT" {"selected" if cur_tv.get("line2_color")=="MINT" else ""}>민트빛 흰색</option>
                  <option value="GOLD" {"selected" if cur_tv.get("line2_color")=="GOLD" else ""}>노란 황금색</option>
                  <option value="RED" {"selected" if cur_tv.get("line2_color")=="RED" else ""}>빨간색 강조</option>
                </select>
              </div>
            </div>
            <div class="r2">
              <div>
                <label class="muted">맨 위 따옴표 앞부분 (흰색 글씨)</label>
                <input type="text" id="th_qw" value="{esc(cur_tv.get('quote_white',''), True)}">
              </div>
              <div>
                <label class="muted">맨 위 따옴표 뒷부분 (초록색 글씨)</label>
                <input type="text" id="th_qg" value="{esc(cur_tv.get('quote_green',''), True)}">
              </div>
            </div>
            <div class="r2">
              <div>
                <label class="muted">아래 첫째 줄 (초록색 큰 글씨)</label>
                <input type="text" id="th_l1" value="{esc(cur_tv.get('line1',''), True)}">
              </div>
              <div>
                <label class="muted">아래 둘째 줄 (가장 큰 핵심 문구)</label>
                <input type="text" id="th_l2" value="{esc(cur_tv.get('line2',''), True)}">
              </div>
            </div>
            <div class="row" style="margin-top:10px;justify-content:flex-end">
              <button type="button" class="pri" onclick="toast('표지 그림을 새로 그리는 중입니다...');api(P+'/api/ep/rerender_thumb',{{ep:'{esc(ep)}',variant_id:'{esc(chosen_tid)}',label:document.getElementById('th_lbl').value,quote_white:document.getElementById('th_qw').value,quote_green:document.getElementById('th_qg').value,line1:document.getElementById('th_l1').value,line2:document.getElementById('th_l2').value,line2_color:document.getElementById('th_col').value}},'reload')">🖌 고친 글자로 표지 그림 다시 그리기</button>
            </div>
          </div>
        </details>
      </div>
    </details>

    <!-- ③ 3단계: 대본 -->
    <details class="stage-box" {open_s3}>
      <summary>
        <span class="bd {'ok' if c_script else ('wait' if (c_title and c_thumb) else 'unk')}">순서 3</span>
        <span>③ 대본 읽어보기 · 문단별 수정 · 승인 (총 {s['chars']:,}자 · 약 {m_part}분 {s_part}초)</span>
        <span class="bd {'ok' if c_script else ('wait' if (c_title and c_thumb) else 'unk')}">{'✓ 3단계 승인 완료' if c_script else ('👉 3단계 승인 대기' if (c_title and c_thumb) else '🔒 1·2단계 승인 필요')}</span>
      </summary>
      <div class="in">
        {"" if (c_title and c_thumb) else "<div class='card' style='background:#332312;border-color:#8a6220'><b>🔒 1단계(제목)와 2단계(썸네일)를 먼저 순서대로 승인해 주세요.</b> 그다음 3단계 대본 최종 승인 버튼이 열립니다.</div>"}
        <div class="row" style="justify-content:space-between;margin-bottom:10px">
          <div class="muted">고치고 싶은 문단이 있으면 오른쪽의 <b>[✏ 이 문단만 내용 고치기]</b>를 눌러 원하는 방향을 적어 주세요.</div>
          <div class="row">
            <button type="button" class="sm" onclick="api(P+'/api/ep/copy_txt',{{ep:'{esc(ep)}'}})">📋 대본 바탕화면에 저장</button>
            {script_confirm_btn}
          </div>
        </div>
        <div style="margin-top:10px">{"".join(sec_html_list)}</div>
      </div>
    </details>

    <!-- ④ 4단계: 컨펌 완료 후 순차 영상 편집 (1~8단계) -->
    <details class="stage-box" {open_s4}>
      <summary>
        <span class="bd {'ok' if c_all else 'unk'}">순서 4</span>
        <span>④ 승인 완료 후 영상 자동 제작 시작하기</span>
        <span class="bd {'ok' if c_all else 'unk'}">{'🔓 제작 준비 완료 ✓' if c_all else '🔒 1~3단계 승인 대기'}</span>
      </summary>
      <div class="in">
        {f'''
        <div class="card" style="background:#152419;border-color:#1f7a4a;margin-top:4px">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="font-size:19px">✓ 1.제목 → 2.썸네일 → 3.대본 승인이 모두 끝났습니다!</b>
              <div class="muted">오른쪽 버튼을 누르시면 목소리 녹음부터 자막·색감 보정·최종 영상 완성까지 자동으로 진행됩니다.</div>
            </div>
            <div class="row">
              <button type="button" class="pri" {"disabled" if any_stage_running else ""} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:1}},'{PREFIX}/ep/{esc(ep)}/produce')">
                {"⏳ 영상 제작 진행 중..." if any_stage_running else "🚀 영상 자동 제작 시작하기"}
              </button>
              <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">영상 제작 상세 화면 →</a>
            </div>
          </div>
          <div class="steps">{bars}</div>
          {stage_mini_rows}
        </div>
        ''' if c_all else '''
        <div class="card" style="background:#332312;border-color:#8a6220;margin-top:4px">
          <b>🔒 아직 1~3단계 승인이 끝나지 않았습니다.</b>
          <div class="muted">위의 <b>① 제목 승인 → ② 썸네일 승인 → ③ 대본 승인</b>을 순서대로 누르시면 이 단계가 열립니다.</div>
        </div>
        '''}
      </div>
    </details>

    <details>
      <summary>
        <span>🛡 <b>유튜브 방송 품질 규칙 자동 점검</b></span>
        <span class="bd {'ok' if pass_cnt==len(rules) else 'wait'}">{pass_cnt}/{len(rules)}개 통과</span>
      </summary>
      <div class="in">
        <div class="rule-grid">{rule_items}</div>
      </div>
    </details>

    <div class="card">
      <div style="font-size:19px;font-weight:900;color:#D4F25A;margin-bottom:6px">💬 수정 요청 메모 남겨두기</div>
      <div class="row">
        <select id="fb_target" style="width:160px;flex:0 0 160px">
          <option value="제목">제목</option>
          <option value="썸네일">썸네일</option>
          <option value="대본" selected>대본</option>
          <option value="기타">기타</option>
        </select>
        <input type="text" id="fb_text" placeholder="고치고 싶은 부분이나 메모를 편하게 적어 주세요" style="flex:1">
        <button type="button" class="dan sm" onclick="var t=document.getElementById('fb_text').value.trim();if(!t){{toast('메모 내용을 입력해 주세요',true);return;}}api(P+'/api/ep/feedback',{{ep:'{esc(ep)}',target:document.getElementById('fb_target').value,text:t}},'reload')">메모 저장</button>
      </div>
    </div>
    {fb_html}
    """
    return page_wrap(f"{ep.upper()} 제목·썸네일·대본 승인", body, nav="ep", cur_ep=ep, auto_poll_sec=3 if (gen_running or any_stage_running) else 0)


# ---------------- 3) 제작 8단계 상세 화면 ----------------

def render_produce(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    s = E.summary(ep)
    st_list = S.get_stages_state(ep)
    can_run = s["status"] in S.ALLOWED_RUN_STATUSES
    any_running = any(x["state"] == "running" for x in st_list)
    done_cnt = sum(1 for x in st_list if x["state"] == "done")

    bars = "".join(
        "<i class='%s'></i>" % ("on" if x["state"] == "done" else "cur" if x["state"] == "running" else "err" if x["state"] == "error" else "")
        for x in st_list
    )

    gate_banner = (
        f"""<div class='guide-hero' style='background:#132519;border-color:#1f7a4a'>
          <div>
            <div class="gh-step" style="color:#8de3a8">👉 지금 하실 일 · 영상 자동 제작 ({done_cnt}/8단계 완료)</div>
            <div class="gh-title">오른쪽 노란 버튼을 누르시면 1단계부터 8단계까지 한 번에 영상을 완성합니다</div>
            <div class="gh-desc">현재 상태: <b>{esc(s['status'])}</b> · 중간에 다른 버튼을 누르실 필요 없이 자동으로 이어집니다.</div>
          </div>
          <button type="button" class="pri" style="min-height:60px;font-size:19px;padding:0 28px" {"disabled" if any_running else ""} onclick="api(P+'/api/stage/run_all',{{ep:'{esc(ep)}',start_num:1}},'reload')">
            {"⏳ 자동 영상 제작 진행 중..." if any_running else "🚀 1~8단계 한 번에 자동 제작 시작 →"}
          </button>
        </div>"""
        if can_run
        else f"""<div class='guide-hero' style='background:#332312;border-color:#d49b2a'>
          <div>
            <div class="gh-step">🔒 아직 제목 · 썸네일 · 대본 승인 전입니다</div>
            <div class="gh-title">먼저 [제목·썸네일·대본 승인] 화면에서 1~3단계를 승인해 주세요</div>
            <div class="gh-desc">승인이 끝나면 이곳에서 영상 자동 제작 버튼이 바로 열립니다.</div>
          </div>
          <a class="btn pri" style="min-height:58px;font-size:19px" href="{PREFIX}/ep/{esc(ep)}">📋 제목·썸네일·대본 승인하러 가기 →</a>
        </div>"""
    )

    if s["has_final"]:
        final_p = C.ep_dir(ep) / "final.mp4"
        sz_mb = final_p.stat().st_size / 1e6
        mt = int(final_p.stat().st_mtime)
        final_card = f"""
        <div class="card srcbox">
          <div class="row" style="justify-content:space-between">
            <div style="font-size:21px;font-weight:900;color:#D4F25A">🎬 완성된 최종 영상 미리보기 ({sz_mb:.1f} MB)</div>
            <a class="btn pri" href="{PREFIX}/history">📺 이 영상 유튜브에 올리러 가기 →</a>
          </div>
          <video class="vplayer" controls preload="metadata" src="{PREFIX}/media/{esc(ep)}/final.mp4?t={mt}"></video>
        </div>
        """
    else:
        final_card = """
        <div class="card">
          <div style="font-size:19px;font-weight:800;color:#e0e3ec">🎬 완성 영상 미리보기</div>
          <div class="muted" style="margin-top:6px">위의 <b>[🚀 1~8단계 한 번에 자동 제작 시작]</b> 버튼을 눌러 8단계까지 완료되면 이곳에서 완성된 영상을 바로 재생해 보실 수 있습니다.</div>
        </div>
        """

    st_labels = {
        "waiting": ("준비 완료", "unk"),
        "not_ready": ("앞 단계 대기", "unk"),
        "running": ("제작 중 ⏳", "mk"),
        "done": ("완료 ✓", "ok"),
        "error": ("다시 시도 필요", "fix"),
    }

    cards = []
    for x in st_list:
        num = x["num"]
        lab_txt, lab_cls = st_labels.get(x["state"], (x["state"], "unk"))
        btn_disabled = "disabled" if (not can_run or x["state"] == "running" or not x["ready"]) else ""
        log_box = f"<details {'open' if x['state'] in ('running','error') else ''}><summary>상세 진행 기록 보기</summary><div class='in'><pre class='log'>{esc(x['log_tail'])}</pre></div></details>" if x["log_tail"] else ""

        cards.append(f"""
        <div class="card">
          <div class="row" style="justify-content:space-between">
            <div class="row">
              <b style="font-size:19px;color:#fff">{esc(x['title'])}</b>
              <span class="bd {lab_cls}">{esc(lab_txt)}</span>
            </div>
            <div class="row">
              <button type="button" class="sm" {btn_disabled} onclick="api(P+'/api/stage/run',{{ep:'{esc(ep)}',num:{num}}},'reload')">
                {"⏳ 실행 중..." if x["state"] == "running" else f"▶ {num}단계만 실행"}
              </button>
            </div>
          </div>
          <div class="muted" style="margin-top:6px">{esc(x['desc'])}</div>
          <div style="font-size:16.5px;margin-top:6px;color:{'#ff9d9d' if x['state']=='error' or not x['ready'] else '#9be6b2'}">진행 상태: {esc(x['msg'])}</div>
          {log_box}
        </div>
        """)

    upload_card = f"""
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <div style="font-size:20px;font-weight:900">📺 유튜브 채널에 완성 영상 올리기</div>
          <div class="muted">완성된 영상과 표지 그림, 설명글, 첫 댓글을 확인하고 유튜브 채널에 올립니다.</div>
        </div>
        <a class="btn pri" href="{PREFIX}/history">📜 발행 내역 · 유튜브 업로드 화면 열기 →</a>
      </div>
    </div>
    """

    head = f"""
    <div class="page-hd">
      <div>
        <h1>🎬 {esc(ep.upper())} 영상 자동 제작 (8단계)</h1>
        <div class="ph-sub">{esc(s['title'])} · 현재 상태: <b>{esc(s['status'])}</b></div>
      </div>
      <div class="row">
        <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}">← 제목·썸네일·대본 화면</a>
        <a class="btn sm" href="{PREFIX}/history">📜 발행 내역 · 업로드</a>
      </div>
    </div>
    {render_ep_switcher(ep, "/produce")}
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <b>전체 제작 진행률 ({done_cnt} / 8단계 완료)</b>
        <span class="bd {esc(s['kind'])}">{esc(s['status'])}</span>
      </div>
      <div class="steps">{bars}</div>
    </div>
    """
    body = head + gate_banner + final_card + "".join(cards) + upload_card
    return page_wrap(f"{ep.upper()} 영상 자동 제작", body, nav="produce", cur_ep=ep, auto_poll_sec=3 if any_running else 0)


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

    priv_ko = {"public": "전체 공개", "unlisted": "검수용 일부공개", "private": "나만 보기(비공개)"}
    yt_badge_map = {
        "published": ("✓ 유튜브 게시됨", "done"),
        "uploading": ("⏳ 업로드 중...", "mk"),
        "ready": ("🎬 완성 영상 준비됨 (업로드 가능)", "ok"),
        "failed": ("✗ 업로드 실패", "fix"),
        "pending": ("제작 · 승인 진행 중", "unk"),
    }

    acct_banner = (
        f"""<div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#8de3a8;font-size:19px">🟢 연결된 유튜브 채널: {esc(yt_ch.get('title'))}</b>
              <div class="muted" style="margin-top:4px">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 아래 카드에서 [📺 유튜브에 지금 올리기]를 누르면 영상·표지 그림·첫 댓글이 함께 올라갑니다.</div>
            </div>
            <a href="{PREFIX}/accounts" class="btn sm">채널 연결 설정</a>
          </div>
        </div>"""
        if yt_ok
        else f"""<div class="card" style="background:#261717;border-color:#a32d2d">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="color:#ff9d9d;font-size:19px">🔴 아직 한성쇼케이스 유튜브 채널이 연결되지 않았습니다</b>
              <div class="muted" style="margin-top:4px">버튼 한 번으로 유튜브에 자동 업로드하시려면 먼저 오른쪽 버튼을 눌러 한성쇼케이스 유튜브 채널을 연결해 주세요.</div>
            </div>
            <div class="row">
              <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn pri">🔑 구글 로그인으로 유튜브 채널 연결하기 →</a>
              <a href="{PREFIX}/accounts" class="btn sm">연결 상태 보기</a>
            </div>
          </div>
        </div>"""
    )

    cards = []
    for it in items:
        ep = it["ep"]
        yt_txt, yt_cls = yt_badge_map.get(it["yt_state"], ("올리기 전", "unk"))
        th_html = (
            f'<img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={it["mtime"]}" alt="{esc(ep)}">'
            if it["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">표지 그림 없음</div>'
        )
        mins = round(it["chars"] / 6.9 / 60, 1) if it["chars"] else 0

        pub_links = ""
        if it["url"]:
            pub_links = f"""
            <div class="card" style="background:#101c16;border-color:#1f7a4a;margin-top:10px;padding:14px">
              <div class="row" style="justify-content:space-between">
                <div>
                  <b style="color:#8de3a8;font-size:18px">✓ 유튜브 게시 완료 ({esc(priv_ko.get(it['privacy'], it['privacy']))})</b>
                  <div class="muted">게시 일시: {esc(it['published_at'] or '-')} · 표지 그림: {'적용 완료 ✓' if it['thumb_set'] else '기본'} · 첫 댓글: {'등록 완료 ✓' if it['comment_id'] else '-'}</div>
                </div>
                <div class="row">
                  <a href="{esc(it['url'])}" target="_blank" class="btn pri">▶ 유튜브에서 영상 보기 ↗</a>
                  {f'<a href="{esc(it["studio_url"])}" target="_blank" class="btn sm">⚙ 유튜브 스튜디오 열기 ↗</a>' if it['studio_url'] else ''}
                </div>
              </div>
            </div>
            """
        elif it["error"]:
            pub_links = f"<div class='card' style='background:#291414;border-color:#a32d2d;margin-top:8px;padding:12px;color:#ff9d9d'><b>최근 업로드 안내:</b> {esc(it['error'])}</div>"

        cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="justify-content:space-between;margin-bottom:8px">
                <div class="row">
                  <b style="font-size:21px;color:#D4F25A">{esc(ep.upper())}</b>
                  <span class="bd {esc(it['ep_kind'])}">제작 상태: {esc(it['ep_status'])}</span>
                  <span class="bd {'ok' if it['confirm_cnt']==3 else 'wait'}">승인 {it['confirm_cnt']}/3</span>
                </div>
                <div class="row">
                  <span class="bd {yt_cls}">{esc(yt_txt)}</span>
                </div>
              </div>
              <div style="font-size:20px;font-weight:900;line-height:1.4;margin-bottom:6px">{esc(it['title'])}</div>
              <div class="muted">대본 {it['chars']:,}자 (약 {mins}분) · 완성 영상: <b>{'준비 완료 ✓' if it['has_final'] else '아직 제작 전'}</b></div>
              {pub_links}

              <div class="row" style="margin-top:12px;justify-content:space-between">
                <div class="row">
                  <a href="{PREFIX}/ep/{esc(ep)}" class="btn sm">📋 대본 · 표지 보기</a>
                  <a href="{PREFIX}/ep/{esc(ep)}/produce" class="btn sm">🎬 영상 제작 화면</a>
                </div>
                <div class="row">
                  <select id="yt_priv_{esc(ep)}" style="width:210px;margin:0">
                    <option value="unlisted" {"selected" if it["privacy"]=="unlisted" else ""}>검수용 일부공개 (권장)</option>
                    <option value="private" {"selected" if it["privacy"]=="private" else ""}>나만 보기 (비공개)</option>
                    <option value="public" {"selected" if it["privacy"]=="public" else ""}>전체 공개</option>
                  </select>
                  <button type="button" class="pri" onclick="publishToYoutube('{esc(ep)}')" {"disabled" if not it["has_final"] else ""}>
                    {"📺 유튜브에 다시 올리기" if it["url"] else ("📺 유튜브에 지금 올리기" if it["has_final"] else "🔒 영상 제작 완료 후 업로드 가능")}
                  </button>
                </div>
              </div>
            </div>
          </div>

          <details style="margin-top:12px">
            <summary>📝 유튜브 제목 · 설명글 · 첫 댓글 확인/복사 및 유튜브 주소 직접 등록</summary>
            <div class="in">
              <div style="margin-top:8px">
                <div class="row" style="justify-content:space-between">
                  <label class="muted"><b>유튜브 영상 제목</b></label>
                  <button type="button" class="sm" onclick="copyTextById('yt_title_{esc(ep)}','유튜브 제목')">📋 제목 복사하기</button>
                </div>
                <input type="text" id="yt_title_{esc(ep)}" value="{esc(it['title'], True)}">
              </div>
              <div class="r2" style="margin-top:8px">
                <div>
                  <div class="row" style="justify-content:space-between">
                    <label class="muted"><b>유튜브 영상 설명글 (요약 · 안내 · 태그 포함)</b></label>
                    <button type="button" class="sm" onclick="copyTextById('yt_desc_{esc(ep)}','유튜브 설명글')">📋 설명글 복사하기</button>
                  </div>
                  <textarea id="yt_desc_{esc(ep)}" style="min-height:160px">{esc(it['description'])}</textarea>
                </div>
                <div>
                  <div class="row" style="justify-content:space-between">
                    <label class="muted"><b>첫 댓글 (구독·댓글 참여 안내)</b></label>
                    <button type="button" class="sm" onclick="copyTextById('yt_comm_{esc(ep)}','첫 댓글')">📋 댓글 복사하기</button>
                  </div>
                  <textarea id="yt_comm_{esc(ep)}" style="min-height:160px">{esc(it['comment'])}</textarea>
                </div>
              </div>
              <div style="margin-top:12px;padding-top:12px;border-top:1px solid #262933">
                <label class="muted"><b>직접 올리신 유튜브 영상 주소 기록해 두기</b></label>
                <div class="row">
                  <input type="text" id="yt_manual_url_{esc(ep)}" value="{esc(it['url'], True)}" placeholder="예: https://youtu.be/xxxxxxxxxxx" style="flex:1">
                  <button type="button" class="ok" onclick="api(P+'/api/youtube/save_link',{{ep:'{esc(ep)}',url:document.getElementById('yt_manual_url_{esc(ep)}').value.trim(),privacy:document.getElementById('yt_priv_{esc(ep)}').value}},'reload')">✓ 게시 완료 주소 저장</button>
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
        <div class="ph-sub">회차별 유튜브 게시 상태, 영상 바로가기, 설명글/댓글 복사 및 유튜브 업로드를 한곳에서 관리합니다.</div>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="k-lbl">📋 전체 회차</div>
        <div class="k-val">{len(items)}편</div>
        <div class="k-sub">기획된 전체 영상</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">📺 유튜브 게시 완료</div>
        <div class="k-val">{pub_cnt}편</div>
        <div class="k-sub">유튜브에 올라간 영상</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">🎬 업로드 대기</div>
        <div class="k-val">{rdy_cnt}편</div>
        <div class="k-sub">완성 영상 제작 완료</div>
      </div>
      <div class="kpi-card">
        <div class="k-lbl">⏳ 승인 · 제작 중</div>
        <div class="k-val">{pend_cnt}편</div>
        <div class="k-sub">대본 승인 또는 제작 진행 중</div>
      </div>
    </div>

    {acct_banner}
    {"".join(cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"}
    """
    return page_wrap("발행 내역 · 업로드", body, nav="history", cur_ep=cur_ep)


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
            <div class="row" style="gap:16px">
              {f'<img src="{esc(yt_ch.get("thumbnail"))}" style="width:64px;height:64px;border-radius:50%;border:2px solid #D4F25A">' if yt_ch.get("thumbnail") else ''}
              <div>
                <div class="row">
                  <span class="bd ok">🟢 한성쇼케이스 유튜브 채널 연결됨</span>
                  <span class="muted">마지막 확인: {esc(yt_st.get('checked_at',''))}</span>
                </div>
                <div style="font-size:22px;font-weight:900;margin-top:6px">{esc(yt_ch.get('title'))}</div>
                <div class="muted">구독자 {esc(yt_ch.get('subscriber_count','0'))}명 · 올라간 영상 {esc(yt_ch.get('video_count','0'))}개 · 누적 조회수 {esc(yt_ch.get('view_count','0'))}회</div>
              </div>
            </div>
            <div class="row">
              <button type="button" class="sm" onclick="toast('채널 연결 상태를 다시 확인합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔍 연결 다시 확인</button>
              <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn sm">🔄 다른 유튜브 계정으로 바꾸기</a>
              <button type="button" class="dan sm" onclick="if(confirm('한성쇼케이스 유튜브 채널 연결을 해제할까요?'))api(P+'/api/youtube/disconnect',{{}},'reload')">연결 해제</button>
            </div>
          </div>
        </div>
        """
    else:
        yt_status_box = f"""
        <div class="guide-hero" style="background:#261616;border-color:#D4F25A">
          <div>
            <div class="gh-step">👉 지금 하실 일 · 유튜브 채널 1회 로그인 연결</div>
            <div class="gh-title">오른쪽 노란 버튼을 눌러 한성쇼케이스 유튜브 계정으로 로그인해 주세요</div>
            <div class="gh-desc">
              · 기존에 쓰시던 <b>로직남</b> 유튜브 채널과 절대 섞이지 않도록 한성쇼케이스 전용 연결 칸이 따로 분리되어 있습니다.<br>
              · 버튼을 누르고 구글 로그인 화면에서 <b>한성쇼케이스 유튜브 채널</b>을 선택한 뒤 [허용]을 누르시면 연결이 끝납니다.
            </div>
          </div>
          <div class="row">
            <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn pri" style="min-height:60px;font-size:19px;padding:0 26px">🔑 구글 로그인으로 유튜브 채널 연결하기 →</a>
            <button type="button" class="sm" onclick="toast('연결 상태를 다시 확인합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔍 상태 새로고침</button>
          </div>
        </div>
        """

    engine_cards = "".join(
        f"""
        <div class="card" style="margin:0;background:#14161c;border-left:5px solid {'#1f7a4a' if c['ok'] else '#a32d2d'}">
          <div class="row" style="justify-content:space-between">
            <b style="font-size:18px">{'🟢' if c['ok'] else '🔴'} {esc(c['name'])}</b>
            <span class="bd {'ok' if c['ok'] else 'fix'}">{'정상' if c['ok'] else '확인 필요'}</span>
          </div>
          <div class="muted" style="margin-top:6px">{esc(c['detail'])}</div>
        </div>
        """
        for c in conns
    )

    body = f"""
    <div class="page-hd">
      <div>
        <h1>🔗 유튜브 계정 및 자동 제작 도구 연결 관리</h1>
        <div class="ph-sub">한성쇼케이스 유튜브 채널 연결 상태와 구글 드라이브 폴더, AI 목소리·자막·편집 도구가 정상인지 한눈에 확인합니다.</div>
      </div>
      <button type="button" class="pri" onclick="toast('전체 연결 상태를 다시 확인합니다...');api(P+'/api/youtube/check',{{}},'reload')">🔄 전체 연결 상태 다시 확인</button>
    </div>

    <h2>1. 한성쇼케이스 유튜브 채널 연결</h2>
    {yt_status_box}

    <h2>2. 구글 드라이브 현장 촬영 폴더 연결 (3분마다 자동 수집)</h2>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <div class="row">
            <span class="bd ok">🟢 폴더 2곳 정상 연결됨</span>
            <span class="muted">현재 총 <b>{len(src_vids)}개</b> 현장 영상 보관 중</span>
          </div>
          <div style="margin-top:10px;line-height:1.9">
            · <a href="https://drive.google.com/drive/folders/1qP9Fmfj3nLa8V8wiqAc2u7I_pcm_cmuj" target="_blank"><b>① 정육쇼케이스 신규 촬영 폴더 열기 ↗</b></a><br>
            · <a href="https://drive.google.com/drive/folders/10uD6Im91oR7OjuZQjof0nHWGveVBzReQ" target="_blank"><b>② 정육평대 촬영 영상 폴더 열기 ↗</b></a>
          </div>
        </div>
        <div class="row">
          <button type="button" class="sm" onclick="toast('구글 드라이브 새 영상을 확인합니다...');api(P+'/api/drive/sync_now',{{}},'reload')">🔄 지금 새 영상 확인</button>
          <a href="{PREFIX}/sources" class="btn sm">📁 영상 보관함 보기</a>
        </div>
      </div>
    </div>

    <h2>3. 자동 영상 제작 도구 연결 현황 ({sum(1 for c in conns if c['ok'])}/{len(conns)}개 정상)</h2>
    <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px">
      {engine_cards}
    </div>

    <details style="margin-top:18px">
      <summary>⚙ 관리자 전용: 유튜브 연결 키 직접 입력하기 (평소에는 열지 않으셔도 됩니다)</summary>
      <div class="in">
        <div class="r2">
          <div>
            <label class="muted">연결 앱 번호 (비워두면 기존 값 유지)</label>
            <input type="text" id="yt_cid" placeholder="자동 설정되어 있습니다">
          </div>
          <div>
            <label class="muted">연결 앱 보안키 (비워두면 기존 값 유지)</label>
            <input type="password" id="yt_sec" placeholder="자동 설정되어 있습니다">
          </div>
        </div>
        <div>
          <label class="muted">유튜브 채널 인증 키</label>
          <input type="password" id="yt_rt" placeholder="직접 입력할 때만 붙여넣기">
        </div>
        <div class="row" style="justify-content:flex-end;margin-top:8px">
          <button type="button" class="pri sm" onclick="api(P+'/api/youtube/save_creds',{{client_id:document.getElementById('yt_cid').value,client_secret:document.getElementById('yt_sec').value,refresh_token:document.getElementById('yt_rt').value}},'reload')">💾 저장 및 연결 확인</button>
        </div>
      </div>
    </details>
    """
    return page_wrap("유튜브 계정 연결", body, nav="accounts", cur_ep=cur_ep)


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
            origin = f"{proto}://{host_hdr}"
            auth_url, err = Y.build_oauth_url(state=origin)
            if not auth_url:
                return self._send_html(page_wrap("유튜브 연결 오류", f"<div class='card' style='border-color:#a32d2d'><b>{esc(err)}</b><div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연결 화면으로 돌아가기</a></div></div>", nav="accounts"))
            self.send_response(302)
            self.send_header("Location", auth_url)
            self.end_headers()
            return
        if path == PREFIX + "/oauth/callback":
            code = (qs.get("code") or [""])[0]
            err = (qs.get("error") or [""])[0]
            state_origin = (qs.get("state") or [""])[0].strip()
            if err or not code:
                return self._send_html(page_wrap("유튜브 연결 취소됨", f"<div class='card'>구글 로그인이 취소되었거나 인증 코드가 없습니다 ({esc(err)}).<div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연결 화면으로</a></div></div>", nav="accounts"))
            ok, msg = Y.exchange_code_and_save(code)
            if ok:
                st_data = Y.get_account_status(force_check=False)
                if state_origin and state_origin.startswith("https://") and "vercel.app" in state_origin:
                    import urllib.parse
                    payload = urllib.parse.quote(json.dumps(st_data, ensure_ascii=False))
                    self.send_response(302)
                    self.send_header("Location", f"{state_origin}{PREFIX}/oauth/sync?data={payload}")
                    self.end_headers()
                    return
                done_html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>연결 완료</title></head>
                <body style="background:#0E0F12;color:#fff;font-family:sans-serif;text-align:center;padding:60px 20px">
                <h2 style="color:#D4F25A">{esc(msg)}</h2>
                <p>잠시 후 화면이 자동으로 닫히고 새로고침됩니다...</p>
                <script>
                  if(window.opener){{try{{window.opener.location.reload();}}catch(e){{}} setTimeout(function(){{window.close();}}, 600);}}
                  else{{setTimeout(function(){{location.href='{PREFIX}/accounts';}}, 800);}}
                </script></body></html>"""
                return self._send_html(done_html)
            return self._send_html(page_wrap("유튜브 연결 실패", f"<div class='card' style='border-color:#a32d2d'><b>{esc(msg)}</b><div style='margin-top:10px'><a class='btn sm' href='{PREFIX}/accounts'>← 계정 연결 화면으로</a></div></div>", nav="accounts"))
        if path == PREFIX + "/oauth/sync":
            raw_d = (qs.get("data") or [""])[0]
            if raw_d:
                try:
                    st_obj = json.loads(raw_d)
                    C.write_json(Y.ACCOUNT_STATE_FILE, st_obj)
                    Y._YT_MEM_CACHE["at"] = time.time()
                    Y._YT_MEM_CACHE["data"] = st_obj
                    R._CONN_CACHE["at"] = 0.0
                except Exception:
                    pass
            done_html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>연결 완료</title></head>
            <body style="background:#0E0F12;color:#fff;font-family:sans-serif;text-align:center;padding:60px 20px">
            <h2 style="color:#D4F25A">✓ 유튜브 채널 연결이 완료되었습니다!</h2>
            <script>
              if(window.opener){{try{{window.opener.location.reload();}}catch(e){{}} setTimeout(function(){{window.close();}}, 500);}}
              else{{location.href='{PREFIX}/accounts';}}
            </script></body></html>"""
            return self._send_html(done_html)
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
