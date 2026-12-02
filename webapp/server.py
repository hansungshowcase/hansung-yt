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
from hy import skills as SK    # noqa: E402
from hy import stages as S     # noqa: E402
from hy import youtube as Y    # noqa: E402

HOST = os.environ.get("HANSUNG_HOST", "127.0.0.1")
PORT = int(os.environ.get("HANSUNG_PORT", "47870"))
PREFIX = "/hansung"
DRIVE_STATE_FILE = C.STATE / "drive_status.json"
DRIVE_SYNC_INTERVAL_SEC = 180  # 3분마다 드라이브 폴더 자동 감시 & 새 영상 자동 수집


def esc(v, quote=False):
    return html.escape(str(v if v is not None else ""), quote=quote)


CSS = """
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:#0E0F12;color:#F2F3F5;font:16.5px/1.6 -apple-system,'Pretendard','Malgun Gothic',sans-serif;padding-top:64px;padding-bottom:84px}
a{color:#D4F25A;text-decoration:none}
.wrap{max-width:1860px;width:100%;margin:0 auto;padding:0 24px}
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
  body{padding-left:228px;padding-top:16px;padding-bottom:32px}
  header.top{display:none}
  nav.side{top:0;bottom:0;right:auto;width:228px;flex-direction:column;justify-content:flex-start;padding:18px 12px;border-top:0;border-right:1px solid #282c36;overflow-y:auto;overflow-x:hidden;background:#0b0c0f;gap:6px}
  nav.side .brand{display:block;padding:2px 6px 12px;border-bottom:1px solid #242731;margin-bottom:4px}
  nav.side .brand .b-title{font-size:20px;font-weight:900;color:#D4F25A;letter-spacing:-.4px;display:block}
  nav.side .brand .b-sub{display:inline-block;margin-top:6px;font-size:14px;font-weight:900;background:#D4F25A;color:#0E0F12;padding:3px 10px;border-radius:99px}
  nav.side .sec-lbl{display:block;font-size:14px;font-weight:900;color:#9aa1b2;padding:10px 6px 3px}
  nav.side a.nav-it{flex:none;width:100%;min-height:46px;flex-direction:row;justify-content:flex-start;gap:9px;padding:0 12px;font-size:15.5px;background:#15171e;border:1px solid #242834;transition:all .12s}
  nav.side a.nav-it:hover{background:#1d2029;border-color:#3a3f4e}
  nav.side a.nav-it .ic{font-size:19px;width:24px;text-align:center}
  nav.side a.nav-it .sub{display:inline-block;margin-left:auto;font-size:13.5px;font-weight:800;padding:2px 8px;border-radius:99px;background:#252834;color:#e0e3ec}
  nav.side a.nav-it.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
  nav.side a.nav-it.on .sub{background:#0E0F12;color:#D4F25A}
  nav.side .side-ep{display:block;margin-top:8px;padding-top:10px;border-top:1px solid #242731}
  nav.side .side-ep-list{display:flex;flex-wrap:wrap;gap:6px;padding:4px}
  nav.side .side-ep-list a{min-height:40px;display:inline-flex;align-items:center;justify-content:center;font-size:15px;font-weight:800;padding:4px 12px;border-radius:9px;background:#171920;color:#e0e3ec;border:1px solid #2d313e}
  nav.side .side-ep-list a.on{background:#232914;color:#D4F25A;border-color:#D4F25A}
  nav.side .side-acct{display:block;margin-top:auto;padding-top:12px}
  .toast{left:calc(50% + 114px)!important}
}
.grid-top2{display:grid;grid-template-columns:0.94fr 1.06fr;gap:14px;align-items:stretch}
.grid-vid2{display:grid;grid-template-columns:1.25fr 0.95fr;gap:16px;align-items:stretch}
.grid-seo3{display:grid;grid-template-columns:1.25fr 0.92fr 0.88fr;gap:12px;align-items:stretch}
@media(max-width:1280px){.grid-top2,.grid-vid2,.grid-seo3{grid-template-columns:1fr}}
.tag-pills{display:flex;flex-wrap:wrap;gap:6px;max-height:112px;overflow-y:auto;padding:8px;background:#0d0f14;border:1px solid #2b3140;border-radius:10px}
.tag-pill{display:inline-flex;align-items:center;gap:5px;background:#1b2232;border:1px solid #35425e;color:#dce6fa;border-radius:99px;padding:3px 10px;font-size:13px;font-weight:700}
.tag-pill i{font-style:normal;cursor:pointer;color:#ff9d9d;font-weight:900;padding-left:2px}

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
.card{background:#17181d;border-radius:15px;padding:14px 18px;margin:10px 0;border:1px solid #282b34}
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
.alt-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:8px}
@media(max-width:780px){.alt-grid{grid-template-columns:1fr}}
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
.cand-list{display:flex;flex-direction:column;gap:6px;margin:6px 0}
.cand-item{display:flex;align-items:center;gap:10px;background:#12141a;border:1.5px solid #282b36;border-radius:10px;padding:8px 12px;cursor:pointer;font-size:15.5px}
.cand-item.on{border-color:#D4F25A;background:#1c2015}
.drv-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;max-height:500px;overflow:auto;padding:12px;background:#101217;border:1px solid #282c36;border-radius:14px;margin:8px 0}
.drv-grid.full{max-height:none}
.drv-card{display:flex;flex-direction:column;gap:8px;font-size:16px;background:#171a22;padding:10px;border-radius:12px;border:2px solid #282c38;cursor:pointer;position:relative}
.drv-card:has(input:checked){border-color:#D4F25A;background:#1d2215}
.drv-card img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:#0a0b0e}
.sec-card{background:#141720;border:1px solid #2d3242;border-left:4px solid #D4F25A;border-radius:10px;padding:11px 14px;margin:8px 0;transition:all .15s}
.sec-card.done{background:#111d16;border-color:#1f7a4a;border-left:4px solid #28a762}
.sec-top{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-bottom:7px;margin-bottom:7px;border-bottom:1px solid #252936;flex-wrap:wrap}
.sec-title{font-size:15.5px;font-weight:800;color:#D4F25A;margin:0;padding-top:0;border-top:0;letter-spacing:-.2px}
.sec-top button{position:relative;z-index:2;user-select:none}
.sec-card.done .sec-title{color:#8de3a8}
.sec-h{display:none}
.script-wrap{max-height:360px;overflow-y:auto;padding-right:6px;border:1px solid #252936;border-radius:12px;background:#101218;padding:8px 12px}
.sk-bar{display:flex;flex-wrap:wrap;gap:5px;align-items:center;margin:4px 0 8px}
.sk-chip{display:inline-flex;align-items:center;gap:4px;font-size:12px;font-weight:700;padding:2px 9px;border-radius:99px;background:#1d2214;color:#cbe86b;border:1px solid #3d4a22}
.step-flow{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:14px 0}
@media(max-width:680px){.step-flow{grid-template-columns:repeat(2,1fr)}}
.sf-box{background:#13151b;border:2px solid #282b36;border-radius:14px;padding:12px 14px}
.sf-box.cur{border-color:#D4F25A;background:#1b1f14}
.sf-box.done{border-color:#1f7a4a;background:#122118}
.ep-tabs{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.ep-tabs a{min-height:50px;display:inline-flex;align-items:center;padding:8px 18px;border-radius:12px;background:#171920;border:2px solid #282c37;color:#e0e3ec;font-weight:800;font-size:17px}
.ep-tabs a.on{background:#D4F25A;color:#0E0F12;border-color:#D4F25A}
.topic-chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 12px}
.lab{display:inline-block;font-size:13px;font-weight:900;background:#2a2c33;color:#fff;border-radius:8px;padding:2px 9px;margin-top:6px}
.lab.say{background:#D4F25A;color:#0E0F12}
.lab.scr{background:#3a4252;color:#dbe4f3}
.sayp{font-size:15px;line-height:1.68;font-weight:400;margin:4px 0;color:#eef0f5;white-space:pre-wrap;word-break:keep-all}
.script-wrap.xl{max-height:720px}
.script-wrap.xl .sayp{font-size:18px;line-height:1.8}
.script-wrap.xl .sec-title{font-size:18.5px}
.li{font-size:14.5px;line-height:1.65;color:#e8ecf5;padding-left:10px;border-left:3px solid #D4F25A;margin:5px 0}
.mdh1{font-size:22px;font-weight:900;color:#D4F25A;margin-bottom:6px}
pre.log{white-space:pre-wrap;word-break:break-word;background:#0b0c0e;border:1px solid #252830;border-radius:10px;padding:12px 14px;font:16px/1.6 Consolas,'Malgun Gothic',monospace;color:#cfd4df;max-height:240px;overflow:auto;margin:8px 0 0}
.vplayer{width:100%;aspect-ratio:16/9;background:#000;border-radius:12px;display:block;margin:0}
.toast{position:fixed;top:24px;left:50%;transform:translateX(-50%);background:#D4F25A;color:#0E0F12;padding:15px 26px;border-radius:14px;font-weight:900;font-size:18px;display:none;z-index:80;box-shadow:0 8px 26px rgba(0,0,0,.6)}
.toast.err{background:#ff8a8a;color:#111}
"""

JS = """
(function(){
  if(location.hostname.indexOf('vercel.app')>=0){
    fetch('http://127.0.0.1:47870/hansung/health',{mode:'cors'}).then(function(r){
      if(r && r.ok) location.replace('http://127.0.0.1:47870'+location.pathname+location.search);
    }).catch(function(){});
  }
})();
function toggleScriptFontSize(){
  var w=document.getElementById('script_reader_box');
  if(!w)return;
  w.classList.toggle('xl');
  var btn=document.getElementById('btn_font_xl');
  if(btn) btn.textContent=w.classList.contains('xl')?'🔍 기본 큰 글씨로 보기':'🔍 글자 왕크게 보기 (+)';
}
function toast(msg, err){
  var el=document.getElementById('toast');
  if(!el)return;
  el.textContent=msg;
  el.className='toast'+(err?' err':'');
  el.style.display='block';
  clearTimeout(window._tt);
  window._tt=setTimeout(function(){el.style.display='none'}, 4000);
}
function _saveScrollState(){
  try{
    sessionStorage.setItem('hy_win_y', String(window.scrollY||0));
    var box=document.getElementById('script_reader_box');
    if(box) sessionStorage.setItem('hy_box_y', String(box.scrollTop||0));
    sessionStorage.setItem('hy_scroll_path', location.pathname);
  }catch(e){}
}
document.addEventListener('DOMContentLoaded', function(){
  try{
    if(sessionStorage.getItem('hy_scroll_path')===location.pathname){
      var wy=parseInt(sessionStorage.getItem('hy_win_y')||'0',10);
      var by=parseInt(sessionStorage.getItem('hy_box_y')||'0',10);
      if(wy>0) window.scrollTo(0, wy);
      var box=document.getElementById('script_reader_box');
      if(box && by>0) box.scrollTop=by;
      sessionStorage.removeItem('hy_scroll_path');
    }
  }catch(e){}
});
async function safeReload(targetUrl){
  if(!targetUrl) _saveScrollState();
  for(var i=0;i<25;i++){
    try{
      var r=await fetch(P+'/ping?_='+Date.now(),{cache:'no-store'});
      if(r && r.ok){
        if(targetUrl) location.href=targetUrl;
        else location.reload();
        return;
      }
    }catch(e){}
    await new Promise(function(res){setTimeout(res, 350);});
  }
}
async function api(path, body, after){
  try{
    var r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
    var j=await r.json();
    if(!j.ok){toast(j.error||'요청 실패',true);return j;}
    if(j.message)toast(j.message,false);
    if(after==='reload')setTimeout(function(){safeReload();}, 220);
    else if(typeof after==='string' && after.startsWith('/'))setTimeout(function(){safeReload(after);}, 220);
    return j;
  }catch(e){
    toast('일시적 통신 지연입니다. 다시 한 번 눌러 주세요.', true);
    return null;
  }
}
function _syncScriptConfirmDom(doneCnt, totalSecs, allSecsOk){
  var cntBd=document.getElementById('sec_cnt_bd');
  if(cntBd){
    cntBd.textContent='파트 컨펌 '+doneCnt+'/'+totalSecs;
    cntBd.className='bd '+(allSecsOk?'ok':'wait');
  }
  var allBtn=document.getElementById('btn_confirm_all_script');
  if(allBtn){
    allBtn.setAttribute('data-confirmed', allSecsOk?'1':'0');
    allBtn.className=(allSecsOk?'ok':'pri')+' sm';
    allBtn.textContent=allSecsOk?'✓ 대본 전체 컨펌됨':'✓ 전체 파트 한 번에 컨펌';
  }
  window._cScript = !!allSecsOk;
  var prodBtn=document.getElementById('btn_produce_start');
  if(prodBtn && !window._anyStageRunning){
    var ready = !!window._cScript;
    prodBtn.disabled = !ready;
    prodBtn.textContent = ready ? '🎬 영상 제작 시작 →' : '🔒 대본 컨펌 후 제작';
  }
}
async function toggleSectionConfirm(btn, ep, idx, totalSecs){
  var curOk = btn.getAttribute('data-confirmed') === '1';
  var nextVal = !curOk;
  var card = document.getElementById('sec_card_'+idx);
  var bd = document.getElementById('sec_bd_'+idx);
  // 즉시 화면 반영 (0ms 반응, 스크롤 점프 없음)
  btn.setAttribute('data-confirmed', nextVal ? '1' : '0');
  btn.className = (nextVal ? 'ok' : 'pri') + ' sm';
  btn.textContent = nextVal ? '✓ 컨펌됨' : '✓ 이 파트 컨펌';
  if(card) card.classList.toggle('done', nextVal);
  if(bd){
    bd.className = 'bd ' + (nextVal ? 'ok' : 'wait');
    bd.textContent = nextVal ? '✓ 컨펌 완료' : ('파트 '+(idx+1)+'/'+totalSecs);
  }
  var allBtns = document.querySelectorAll('[id^="btn_sec_cfm_"]');
  var domDone = 0;
  allBtns.forEach(function(b){ if(b.getAttribute('data-confirmed')==='1') domDone++; });
  _syncScriptConfirmDom(domDone, totalSecs, totalSecs>0 && domDone===totalSecs);

  var j = await api(P+'/api/ep/confirm_section', {ep:ep, section_idx:idx, val:nextVal}, null);
  if(!j || !j.ok){
    // 실패 시 원복
    btn.setAttribute('data-confirmed', curOk ? '1' : '0');
    btn.className = (curOk ? 'ok' : 'pri') + ' sm';
    btn.textContent = curOk ? '✓ 컨펌됨' : '✓ 이 파트 컨펌';
    if(card) card.classList.toggle('done', curOk);
    if(bd){
      bd.className = 'bd ' + (curOk ? 'ok' : 'wait');
      bd.textContent = curOk ? '✓ 컨펌 완료' : ('파트 '+(idx+1)+'/'+totalSecs);
    }
    return;
  }
  if(typeof j.done_cnt === 'number'){
    _syncScriptConfirmDom(j.done_cnt, j.total_secs||totalSecs, !!j.all_secs_ok);
  }
}
async function toggleAllScriptConfirm(btn, ep, autoEdit){
  var curOk = btn.getAttribute('data-confirmed') === '1';
  var nextVal = !curOk;
  var allBtns = document.querySelectorAll('[id^="btn_sec_cfm_"]');
  var totalSecs = allBtns.length;
  allBtns.forEach(function(b, i){
    b.setAttribute('data-confirmed', nextVal ? '1' : '0');
    b.className = (nextVal ? 'ok' : 'pri') + ' sm';
    b.textContent = nextVal ? '✓ 컨펌됨' : '✓ 이 파트 컨펌';
    var card = document.getElementById('sec_card_'+i);
    var bd = document.getElementById('sec_bd_'+i);
    if(card) card.classList.toggle('done', nextVal);
    if(bd){
      bd.className = 'bd ' + (nextVal ? 'ok' : 'wait');
      bd.textContent = nextVal ? '✓ 컨펌 완료' : ('파트 '+(i+1)+'/'+totalSecs);
    }
  });
  _syncScriptConfirmDom(nextVal ? totalSecs : 0, totalSecs, nextVal);
  var j = await api(P+'/api/ep/confirm_part', {ep:ep, part:'script', val:nextVal, auto_edit:autoEdit}, null);
  if(!j || !j.ok){ safeReload(); }
}
function selectThumbVariant(ep, vid){
  var doUnlock = false;
  if(window._thumbLocked){
    if(!confirm('현재 확정(잠금)된 썸네일이 있습니다. 잠금을 해제하고 '+vid+'안으로 변경할까요?')) return;
    doUnlock = true;
  }
  api(P+'/api/ep/select_thumb', {ep:ep, variant_id:vid, unlock:doUnlock}, 'reload');
}
function rerenderThumbVariant(ep, vid){
  var doUnlock = false;
  if(window._thumbLocked){
    if(!confirm('현재 확정(잠금)된 썸네일입니다. 잠금을 해제하고 수정한 문구를 반영할까요?')) return;
    doUnlock = true;
  }
  toast('썸네일 다시 생성 중...');
  api(P+'/api/ep/rerender_thumb', {
    ep:ep, variant_id:vid, unlock:doUnlock,
    label:document.getElementById('th_lbl').value,
    quote_white:document.getElementById('th_qw').value,
    quote_green:document.getElementById('th_qg').value,
    line1:document.getElementById('th_l1').value,
    line2:document.getElementById('th_l2').value,
    line2_color:document.getElementById('th_col').value
  }, 'reload');
}
function regenThumbsWithSkills(btn, ep){
  var doUnlock = false;
  if(window._thumbLocked){
    if(!confirm('현재 확정(잠금)된 썸네일이 있습니다. 잠금을 해제하고 카피라이팅 스킬로 3안을 새로 뽑을까요?')) return;
    doUnlock = true;
  }
  var h = document.getElementById('thumb_regen_hint').value.trim();
  btn.disabled = true;
  btn.textContent = '⏳ 후킹 3안 렌더링 중...';
  toast('CLICK + 손실회피 카피라이팅 스킬로 썸네일 3종을 새로 설계·렌더링 중입니다...');
  api(P+'/api/ep/regenerate_thumbs', {ep:ep, hint:h, unlock:doUnlock}, 'reload').then(function(j){
    if(!j || !j.ok){ btn.disabled=false; btn.textContent='⚡ 카피라이팅 스킬로 썸네일 3안 다시 뽑기'; }
  });
}
function copyTextById(id, label){
  var el=document.getElementById(id);
  if(!el)return;
  var txt=el.value||el.textContent||'';
  navigator.clipboard.writeText(txt).then(function(){
    toast((label||'내용')+'을 복사했습니다.');
  });
}
function updateSeoTagStats(){
  var el=document.getElementById('ep_seo_tags');
  var st=document.getElementById('seo_tag_stat');
  if(!el)return;
  var raw=el.value||'';
  var arr=raw.split(/[,\\r\\n]+/).map(function(x){return x.trim();}).filter(Boolean);
  var chars=arr.join(',').length;
  if(st){
    st.textContent=arr.length+'개 · '+chars+'/500자';
    st.style.color=(chars>480)?'#ff9d9d':'#9cc2ff';
  }
  var pbox=document.getElementById('seo_tag_pills');
  if(pbox){
    pbox.innerHTML='';
    arr.forEach(function(tg, idx){
      var sp=document.createElement('span');
      sp.className='tag-pill';
      sp.textContent=tg+' ';
      var x=document.createElement('i');
      x.textContent='×';
      x.title='태그 삭제';
      x.onclick=function(){ removeSeoTagAt(idx); };
      sp.appendChild(x);
      pbox.appendChild(sp);
    });
  }
}
function removeSeoTagAt(idx){
  var el=document.getElementById('ep_seo_tags');
  if(!el)return;
  var arr=(el.value||'').split(/[,\\r\\n]+/).map(function(x){return x.trim();}).filter(Boolean);
  arr.splice(idx, 1);
  el.value=arr.join(', ');
  updateSeoTagStats();
  if(window._prodEp) scheduleSeoAutoSave(window._prodEp, 'tags');
}
function addSeoTagFromInput(ep){
  var inp=document.getElementById('seo_tag_add_inp');
  var el=document.getElementById('ep_seo_tags');
  if(!inp||!el)return;
  var nv=inp.value.replace(/^#+/,'').trim();
  if(!nv)return;
  var arr=(el.value||'').split(/[,\\r\\n]+/).map(function(x){return x.trim();}).filter(Boolean);
  nv.split(/[,\\r\\n]+/).forEach(function(part){
    var c=part.replace(/^#+/,'').trim();
    if(c && arr.indexOf(c)<0) arr.push(c);
  });
  el.value=arr.join(', ');
  inp.value='';
  updateSeoTagStats();
  scheduleSeoAutoSave(ep, 'tags');
}
document.addEventListener('DOMContentLoaded', function(){ updateSeoTagStats(); });
async function liveSaveSeo(ep, silent){
  var dEl=document.getElementById('ep_seo_desc');
  var tEl=document.getElementById('ep_seo_tags');
  var cEl=document.getElementById('ep_seo_comm');
  if(!dEl||!tEl||!cEl)return null;
  var ind=document.getElementById('seo_autosave_state');
  if(ind){ind.textContent='⏳ 실시간 저장 중...';ind.style.color='#D4F25A';}
  try{
    var r=await fetch(P+'/api/ep/save_seo',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({ep:ep, description:dEl.value, tags:tEl.value, comment:cEl.value})
    });
    var j=await r.json();
    if(j && j.ok){
      var now=new Date();
      var ts=String(now.getHours()).padStart(2,'0')+':'+String(now.getMinutes()).padStart(2,'0')+':'+String(now.getSeconds()).padStart(2,'0');
      if(ind){ind.textContent='✓ 실시간 자동 반영됨 ('+ts+')';ind.style.color='#8de3a8';}
      updateSeoTagStats();
      if(!silent) toast(j.message||'SEO 변경사항을 저장했습니다.');
      return j;
    }
  }catch(e){}
  if(ind){ind.textContent='⚠ 저장 대기 중';ind.style.color='#ff9d9d';}
  return null;
}
function scheduleSeoAutoSave(ep, itemKey){
  if(itemKey==='tags') updateSeoTagStats();
  var ind=document.getElementById('seo_autosave_state');
  if(ind){ind.textContent='✏ 입력 중... (자동 저장 대기)';ind.style.color='#ffe08a';}
  clearTimeout(window._seoSaveTimer);
  window._seoSaveTimer=setTimeout(function(){ liveSaveSeo(ep, true); }, 550);
}
function _syncSeoConfirmDom(cfmMap){
  var keys=['description','tags','comment'];
  var labels={'description':'설명란·챕터','tags':'메타태그','comment':'고정 첫 댓글'};
  var doneCnt=0;
  keys.forEach(function(k){
    var ok=!!(cfmMap && cfmMap[k]);
    if(ok) doneCnt++;
    var btn=document.getElementById('btn_seo_cfm_'+k);
    var box=document.getElementById('seo_box_'+k);
    var bd=document.getElementById('seo_bd_'+k);
    if(btn){
      btn.setAttribute('data-confirmed', ok?'1':'0');
      btn.className=(ok?'ok':'pri')+' sm';
      btn.textContent=ok?('✓ '+labels[k]+' 컨펌됨'):('✓ '+labels[k]+' 컨펌');
    }
    if(box){
      box.style.borderColor=ok?'#28a762':'#2c3242';
      box.style.background=ok?'#111c16':'#12151e';
    }
    if(bd){
      bd.className='bd '+(ok?'ok':'wait');
      bd.textContent=ok?'✓ 컨펌 완료':'컨펌 대기';
    }
  });
  var allOk=(doneCnt===3);
  var topBd=document.getElementById('seo_cnt_bd');
  if(topBd){
    topBd.className='bd '+(allOk?'ok':'wait');
    topBd.textContent=allOk?'✓ SEO 3/3 전체 컨펌 완료':('SEO 개별 컨펌 '+doneCnt+'/3');
  }
  var allBtn=document.getElementById('btn_seo_cfm_all');
  if(allBtn){
    allBtn.setAttribute('data-confirmed', allOk?'1':'0');
    allBtn.className=(allOk?'ok':'pri')+' sm';
    allBtn.textContent=allOk?'✓ SEO 3개 전체 컨펌됨':'✓ SEO 3개 한 번에 컨펌';
  }
}
async function toggleSeoItemConfirm(btn, ep, itemKey){
  var curOk=btn.getAttribute('data-confirmed')==='1';
  var nextVal=!curOk;
  // 입력한 최신 내용을 먼저 즉시 저장한 뒤 컨펌 반영
  clearTimeout(window._seoSaveTimer);
  var dEl=document.getElementById('ep_seo_desc');
  var tEl=document.getElementById('ep_seo_tags');
  var cEl=document.getElementById('ep_seo_comm');
  var j=await api(P+'/api/ep/confirm_seo_item', {
    ep:ep, item:itemKey, val:nextVal,
    description:dEl?dEl.value:null,
    tags:tEl?tEl.value:null,
    comment:cEl?cEl.value:null
  }, null);
  if(j && j.ok && j.seo_confirms){
    _syncSeoConfirmDom(j.seo_confirms);
    var ind=document.getElementById('seo_autosave_state');
    if(ind){ind.textContent='✓ 수정본 저장 및 컨펌 반영 완료';ind.style.color='#8de3a8';}
  }
}
async function startOrScrollProduce(ep){
  var sec5=document.getElementById('sec_produce_5');
  if(window._anyStageRunning){
    if(sec5){ sec5.scrollIntoView({behavior:'smooth', block:'start'}); }
    else { location.href=P+'/ep/'+ep+'/produce'; }
    return;
  }
  var j=await api(P+'/api/stage/run_all', {ep:ep, start_num:1}, null);
  if(j && j.ok){
    window._anyStageRunning=true;
    window._prodWasRunning=true;
    if(typeof pollProduceStatusOnce==='function') pollProduceStatusOnce();
    if(sec5){ sec5.scrollIntoView({behavior:'smooth', block:'start'}); }
    else { location.href=P+'/ep/'+ep+'/produce'; }
  } else if(sec5){
    sec5.scrollIntoView({behavior:'smooth', block:'start'});
  }
}
function fillPresetTopic(kw, notes){
  var kEl=document.getElementById('new_kw');
  var nEl=document.getElementById('new_notes');
  if(kEl)kEl.value=kw;
  if(nEl)nEl.value=notes||'';
  toast('추천 주제가 자동 입력되었습니다. 아래 노란 버튼을 눌러 생성하세요!');
}
window._curFolder='';
function updateSelectedCount(){
  var n=document.querySelectorAll('input[name="drv_vid"]:checked').length;
  var el=document.getElementById('sel_vid_cnt');
  if(el)el.textContent=n;
}
function selectFolderVids(folder, checked){
  var target = (folder===null || folder===undefined) ? (window._curFolder||'') : folder;
  document.querySelectorAll('input[name="drv_vid"]').forEach(function(c){
    var f=c.getAttribute('data-folder')||'';
    if(!target || f.indexOf(target)>=0) c.checked=checked;
  });
  updateSelectedCount();
}
function filterDriveCards(folder){
  window._curFolder=folder||'';
  document.querySelectorAll('.drv-card').forEach(function(card){
    var f=card.getAttribute('data-folder')||'';
    card.style.display=(!folder || f.indexOf(folder)>=0)?'flex':'none';
  });
  document.querySelectorAll('.flt-btn').forEach(function(b){
    b.classList.toggle('pri', (b.getAttribute('data-f')||'')===folder);
  });
}
async function createEpisodeForm(ev){
  ev.preventDefault();
  var kw=document.getElementById('new_kw').value.trim();
  var notes=(document.getElementById('new_notes')?document.getElementById('new_notes').value.trim():'');
  if(!kw){toast('키워드를 입력해 주세요.', true);return;}
  var files=document.getElementById('new_files').files;
  var chks=document.querySelectorAll('input[name="drv_vid"]:checked');
  if(files.length===0 && chks.length===0){
    toast('사용할 영상을 1개 이상 체크해 주세요.', true);
    return;
  }
  var btn=document.getElementById('btn_create_ep');
  btn.disabled=true;
  btn.textContent='⏳ 제목 · 썸네일 문구 3개 · 대본 만드는 중...';
  var fd=new FormData();
  fd.append('keyword', kw);
  fd.append('notes', notes);
  var fa=document.getElementById('new_full_auto');
  if(fa && fa.checked){fd.append('full_auto', '1');}
  for(var i=0;i<files.length;i++){fd.append('videos', files[i]);}
  for(var k=0;k<chks.length;k++){fd.append('drive_files', chks[k].value);}
  try{
    var r=await fetch(P+'/api/ep/create_multipart', {method:'POST', body:fd});
    var j=await r.json();
    if(!j.ok){
      toast(j.error||'생성 실패', true);
      btn.disabled=false;
      btn.textContent='✨ 제목 · 썸네일 문구 3개 · 대본 만들기 →';
      return;
    }
    toast(j.message||'생성 완료!');
    var q='?kw='+encodeURIComponent(kw)+'&notes='+encodeURIComponent(notes);
    setTimeout(function(){location.href=P+'/ep/'+j.ep+q;}, 300);
  }catch(e){
    toast('오류: '+e, true);
    btn.disabled=false;
    btn.textContent='✨ 제목 · 썸네일 문구 3개 · 대본 만들기 →';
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
  var gEl=document.getElementById('yt_tags_'+ep);
  var cEl=document.getElementById('yt_comm_'+ep);
  if(!confirm(ep.toUpperCase()+' 완성 영상을 유튜브에 ['+privKo+'] 상태로 지금 올릴까요?'))return;
  toast('유튜브로 영상·썸네일·SEO 설명(챕터)·메타태그·첫 댓글을 올리는 중입니다...');
  await api(P+'/api/ep/upload_youtube', {
    ep: ep,
    privacy: priv,
    title: tEl?tEl.value:'',
    description: dEl?dEl.value:'',
    tags: gEl?gEl.value:'',
    comment: cEl?cEl.value:''
  }, 'reload');
}
"""


def render_connection_bar():
    """유튜브 계정이 이미 연결되어 있으면 화면에 아무것도 표시하지 않는다."""
    yt_st = Y.get_account_status(force_check=False)
    if yt_st.get("connected"):
        return ""
    return f"""
    <div class="card" style="background:#261515;border-color:#a32d2d;padding:12px 16px;margin-bottom:14px">
      <div class="row" style="justify-content:space-between">
        <b style="color:#ff9d9d">🔴 유튜브 채널 미연결</b>
        <a href="{PREFIX}/accounts" class="btn pri sm">유튜브 계정 연결하기 (OAuth · Posty) →</a>
      </div>
    </div>
    """


def render_ep_switcher(cur_ep, suffix=""):
    """회차 빠른 전환 탭바 (EP01, EP02...)."""
    eps = E.list_eps()
    if not eps:
        return ""
    tabs = []
    for e in eps:
        s = E.summary(e)
        on = "on" if e == cur_ep else ""
        tabs.append(
            f"<a href='{PREFIX}/ep/{esc(e)}{suffix}' class='{on}'>"
            f"{esc(e.upper())} · {esc((s['title'] or '기획중')[:22])}</a>"
        )
    return f"<div class='ep-tabs'>{''.join(tabs)}</div>"


def page_wrap(title, body_html, nav="home", cur_ep="ep01", auto_poll_sec=0):
    poll_js = ""
    if auto_poll_sec > 0:
        poll_js = f"setTimeout(function(){{if(!document.activeElement||['INPUT','TEXTAREA','SELECT'].indexOf(document.activeElement.tagName)<0)safeReload();}}, {int(auto_poll_sec * 1000)});"
    conn_bar = render_connection_bar()
    eps = E.list_eps()
    if not cur_ep or cur_ep not in eps:
        cur_ep = eps[-1] if eps else "ep01"
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))

    ep_links = "".join(
        f"<a href='{PREFIX}/ep/{esc(e)}' class='{'on' if e == cur_ep else ''}'>{esc(e.upper())}</a>"
        for e in eps
    )
    # 유튜브 계정이 연결된 상태면 계정 박스/메뉴를 아예 숨김
    side_acct_box = (
        ""
        if yt_ok
        else f"<div class='side-acct'><a href='{PREFIX}/accounts' style='display:block;background:#261515;border:2px solid #a32d2d;border-radius:14px;padding:12px 14px;color:#fff'>"
             f"<div style='font-size:15px;color:#ff9d9d;font-weight:900'>🔴 유튜브 계정 미연결</div>"
             f"<div style='font-weight:900;font-size:16px;margin-top:3px;color:#D4F25A'>채널 연결하기 →</div></a></div>"
    )

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · 한성쇼케이스 유튜브</title>
<style>{CSS}</style>
</head><body>
<header class="top">
  <a href="{PREFIX}" class="lg">한성쇼케이스 유튜브</a>
  <div class="pg">{esc(title)}</div>
</header>
<nav class="side">
  <div class="brand">
    <a href="{PREFIX}" class="b-title">한성쇼케이스 유튜브</a>
  </div>

  <a href="{PREFIX}/plan" class="nav-it {'on' if nav in ('home','plan') else ''}">
    <span class="ic">✨</span><span>새 영상 만들기</span>
  </a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}" class="nav-it {'on' if nav=='ep' else ''}">
    <span class="ic">📋</span><span>제목 · 썸네일 · 대본</span><span class="sub">{esc(cur_ep.upper())}</span>
  </a>
  <a href="{PREFIX}/ep/{esc(cur_ep)}/produce" class="nav-it {'on' if nav=='produce' else ''}">
    <span class="ic">🎬</span><span>영상 제작 · 완성본</span>
  </a>
  <a href="{PREFIX}/history" class="nav-it {'on' if nav=='history' else ''}">
    <span class="ic">📺</span><span>유튜브 업로드 · 내역</span>
  </a>

  <div class="side-ep">
    <div class="sec-lbl" style="padding-top:0">작업 회차 선택</div>
    <div class="side-ep-list">{ep_links}</div>
  </div>
  {side_acct_box}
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
        folder_label = "정육쇼케이스" if "1qP9F" in f.parent.name else (
            "정육평대" if "10uD6" in f.parent.name else "현장 영상"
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
            item["folder_label"] = re.sub(r"\([^)]*\)", "", fl).strip() or "현장 영상"
        return raw_cat
    return out


def _render_create_form_card(preselect_rel=""):
    """영상 선택 + 키워드 + 간략한 내용 → 제목·썸네일 문구 3개·대본 생성 폼."""
    src_vids = _list_drive_source_videos()
    cnt_1qp = sum(1 for v in src_vids if "1qP9F" in str(v.get("folder") or ""))
    cnt_10u = sum(1 for v in src_vids if "10uD6" in str(v.get("folder") or ""))
    init_checked_cnt = 0
    drv_cards = []
    for i, v in enumerate(src_vids):
        is_chk = (v["rel"] == preselect_rel) if preselect_rel else (i < 6)
        if is_chk:
            init_checked_cnt += 1
        th_box = (
            f"<img src='{v['thumb']}' alt='{esc(v['name'])}' loading='lazy'>"
            if v["thumb"]
            else "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 영상</div>"
        )
        drv_cards.append(f"""
        <label class="drv-card" data-folder="{esc(v['folder'], True)}">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:6px">
            <input type="checkbox" name="drv_vid" value="{esc(v['rel'], True)}" data-folder="{esc(v['folder'], True)}" {"checked" if is_chk else ""} onchange="updateSelectedCount()">
            <b style="font-size:15.5px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" onclick="event.stopPropagation()" style="font-size:14px">▶보기</a>
          </div>
        </label>
        """)

    drv_grid_html = "".join(drv_cards) or "<div class='muted' style='padding:12px'>보관된 현장 영상이 없습니다.</div>"
    return f"""
    <div class="card srcbox">
      <div class="row" style="justify-content:space-between;margin-bottom:12px">
        <b style="font-size:20px;color:#D4F25A">✨ 새 회차 만들기 (현장 영상 선택 → 제목 · 썸네일 · 대본 자동 생성)</b>
        <button type="button" class="sm" style="background:#1e2612;border:1px solid #D4F25A;color:#D4F25A;min-height:40px;font-size:14.5px;padding:0 16px" onclick="toast('추천 주제로 새 회차 기획을 시작합니다...');api(P+'/api/ep/auto_plan',{{full_auto:false}},null).then(function(j){{if(j&&j.ok&&j.ep)location.href=P+'/ep/'+j.ep;}})">🤖 추천 주제로 바로 만들기</button>
      </div>
      <form onsubmit="createEpisodeForm(event)">
        <div class="row" style="justify-content:space-between">
          <label style="font-weight:900;font-size:19px;color:#D4F25A">
            ① 영상 고르기 (<span id="sel_vid_cnt">{init_checked_cnt}</span>개 선택됨)
          </label>
          <div class="row">
            <button type="button" class="sm flt-btn pri" data-f="" onclick="filterDriveCards('')">전체 ({len(src_vids)})</button>
            <button type="button" class="sm flt-btn" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">정육쇼케이스 ({cnt_1qp})</button>
            <button type="button" class="sm flt-btn" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">정육평대 ({cnt_10u})</button>
            <button type="button" class="sm" onclick="selectFolderVids(null, true)">현재 폴더 전체 선택</button>
            <button type="button" class="sm" onclick="selectFolderVids('', false)">전체 해제</button>
          </div>
        </div>
        <div class="drv-grid" style="margin-top:10px">{drv_grid_html}</div>

        <div style="margin-top:14px;padding-top:12px;border-top:1px solid #282c36">
          <div class="row" style="gap:6px;margin-bottom:8px;flex-wrap:wrap">
            <span class="muted" style="font-size:13.5px;font-weight:800;margin-right:4px">💡 추천 키워드 클릭 선택:</span>
            {"".join(
                f"<button type='button' class='sm' style='min-height:30px;font-size:13px;padding:0 10px' onclick='document.getElementById(\"new_kw\").value={esc(json.dumps(kw, ensure_ascii=False), True)}'>{esc(kw)}</button>"
                for kw, _ in G.AUTO_TOPIC_POOL
            )}
          </div>
          <div class="r2">
            <div>
              <label style="font-weight:900;font-size:18px;color:#D4F25A">② 키워드 (주제만 적으셔도 EP01 컨펌 원고 퀄리티로 자동 완성됩니다)</label>
              <input type="text" id="new_kw" placeholder="예: 정육쇼케이스 직냉식 vs 간냉식 어떤 매장에 맞을까" required>
            </div>
            <div>
              <label style="font-weight:900;font-size:18px;color:#D4F25A">③ 추가 메모 <span class="muted" style="font-weight:600;font-size:14px">(선택 — 비워두셔도 자동 설계)</span></label>
              <input type="text" id="new_notes" placeholder="비워두셔도 되며, 특별히 강조하고 싶은 내용만 간단히 적어 주세요">
            </div>
          </div>
        </div>

        <div class="row" style="margin-top:14px;justify-content:space-between">
          <div class="row" style="gap:12px">
            <input type="file" id="new_files" accept="video/*" multiple style="display:none">
            <button type="button" class="sm" onclick="document.getElementById('new_files').click()">+ 내 컴퓨터 영상 추가</button>
            <label class="row" style="gap:7px;cursor:pointer;font-size:15px;color:#D4F25A;font-weight:800">
              <input type="checkbox" id="new_full_auto">
              <span>🚀 생성 완료 시 자동 컨펌 → 최종 영상 편집 → 업로드까지 풀 자동 실행</span>
            </label>
          </div>
          <button type="submit" id="btn_create_ep" class="pri" style="min-height:56px;font-size:19px;padding:0 28px">✨ 컨펌 기준 원고 · 제목 · 썸네일 자동 생성 →</button>
        </div>
      </form>
    </div>
    """


# ---------------- 1) 홈 & 새 영상 만들기 ----------------

def render_home():
    eps = E.list_eps()
    drv = C.read_json(DRIVE_STATE_FILE, {}) or {}
    drv_running = drv.get("state") == "running"
    any_gen_running = False

    ep_cards = []
    for ep in reversed(eps):
        s = E.summary(ep)
        meta = G.get_meta(ep)
        if meta.get("gen_state") == "running":
            any_gen_running = True
        rec = Y.get_publish_record(ep)
        th_html = (
            f'<a href="{PREFIX}/ep/{esc(ep)}"><img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={int(s["mtime"])}" alt="{esc(ep)}"></a>'
            if s["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일</div>'
        )
        yt_badge = (
            f"<a href='{esc(rec.get('url'))}' target='_blank' class='bd done'>📺 유튜브 업로드 완료 ↗</a>"
            if rec.get("url")
            else ("<span class='bd ok'>🎬 완성본 있음</span>" if s["has_final"] else "")
        )
        ep_cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="margin-bottom:6px">
                <b style="font-size:20px;color:#D4F25A">{esc(ep.upper())}</b>
                {yt_badge}
              </div>
              <div style="font-size:20px;font-weight:900;margin-bottom:10px">
                <a href="{PREFIX}/ep/{esc(ep)}" style="color:#fff">{esc(s['title'] or '(제목 생성 중)')}</a>
              </div>
              <div class="row">
                <a class="btn pri sm" href="{PREFIX}/ep/{esc(ep)}">📋 제목 · 썸네일 문구 3개 · 대본 열기</a>
                <a class="btn sm" href="{PREFIX}/ep/{esc(ep)}/produce">🎬 영상 제작</a>
                <a class="btn sm" href="{PREFIX}/history">📺 유튜브 올리기</a>
              </div>
            </div>
          </div>
        </div>
        """)

    body = f"""
    {_render_create_form_card()}
    <h2 style="margin:20px 0 10px">작업 중인 회차 ({len(eps)}편)</h2>
    {"".join(ep_cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"}
    """
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("새 영상 만들기", body, nav="home", cur_ep=cur_ep, auto_poll_sec=4 if (drv_running or any_gen_running) else 0)


def render_plan(preselect_rel=""):
    eps = E.list_eps()
    cur_ep = eps[-1] if eps else "ep01"
    return page_wrap("새 영상 만들기", _render_create_form_card(preselect_rel), nav="plan", cur_ep=cur_ep)


def render_sources():
    return render_plan()


# ---------------- 2) 제목 · 썸네일 문구 3개 · 대본 작업 화면 (/hansung/ep/<ep>) ----------------

def _split_script_sections(md):
    """script.md 본문을 섹션별(## 소제목 단위)로 쪼개고 내부 확인용 근거 섹션은 제외한다."""
    head, rest = (md.split("\n---", 1) + [""])[:2] if "\n---" in md else ("", md)
    body = rest.split("\n---\n", 1)[0] if "\n---\n" in rest else rest
    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    clean_blocks = []
    for b in blocks:
        b_str = b.strip()
        if not b_str:
            continue
        first_line = b_str.splitlines()[0]
        if "근거" in first_line or "확인이 필요한 사실" in first_line:
            continue
        clean_blocks.append(b_str)
    return head, clean_blocks


def _img_src_or_data_uri(ep, filename, ts_now):
    """Vercel 서버리스에서만 data URI로 인라인하고, 로컬 서버에서는 고속 정적 URL로 반환해 페이지 크기를 30배 줄인다."""
    if os.environ.get("VERCEL"):
        import base64
        p = C.ep_dir(ep) / filename
        if not p.exists():
            p = C.ep_dir(ep) / "thumbnail.jpg"
        if p.exists() and p.stat().st_size < 600_000:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    return f"{PREFIX}/media/{esc(ep)}/{esc(filename)}?t={ts_now}"


def _extract_section_dialogue_text(blk):
    """섹션 마크다운에서 **대사** 부분의 텍스트만 추출한다."""
    lines = []
    on = False
    for raw in blk.splitlines():
        st = raw.strip()
        if st.startswith("**대사**"):
            on = True
            continue
        if st.startswith("**화면**") or (st.startswith("**") and st.endswith("**")) or st.startswith("#"):
            if on:
                break
            continue
        if on and st:
            lines.append(st)
    return "\n".join(lines).strip()


def render_ep_detail(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    md = E.read_script(ep)
    s = E.summary(ep)
    meta = G.get_meta(ep)
    cfm = meta.get("confirm") or {"title": False, "thumb": False, "script": False}
    c_title = bool(cfm.get("title"))
    c_thumb = bool(cfm.get("thumb"))
    c_script = bool(cfm.get("script"))

    gen_state = meta.get("gen_state") or "done"
    gen_running = (gen_state == "running")

    # --- ① 유튜브 제목 ---
    cands = [SK.strip_title_clutter(x) for x in (meta.get("title_candidates") or ([s["title"]] if s["title"] else [])) if str(x).strip()]
    cur_clean_title = SK.strip_title_clutter(s["title"])
    if cur_clean_title and cur_clean_title not in cands:
        cands = [cur_clean_title] + cands
    detail_map = {
        SK.strip_title_clutter(d.get("title", "")): d
        for d in (meta.get("title_details") or [])
        if isinstance(d, dict) and d.get("title")
    }
    cand_rows_list = []
    for idx, c in enumerate(cands):
        is_sel = (c == cur_clean_title or c == s["title"])
        d_info = detail_map.get(c) or {}
        mech_lbl = d_info.get("mechanism") or SK.classify_title_hook_mechanism(c, fallback_idx=idx)
        copy_bdg = d_info.get("copy_badge") or SK.evaluate_loss_aversion_and_hook(c)["badge"]
        js_c = json.dumps(c, ensure_ascii=False)
        cand_rows_list.append(
            f"""<div class="cand-item {'on' if is_sel else ''}" style="cursor:pointer" onclick="document.getElementById('title_inp').value={esc(js_c, True)};api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:{esc(js_c, True)}}},'reload')">
              <span class="bd {'ok' if is_sel else 'unk'}">{idx+1}</span>
              <span class="sk-chip" style="margin:0;font-size:12px;padding:2px 8px;background:#241c12;border-color:#d4943a;color:#ffd285">{esc(copy_bdg)}</span>
              <span class="sk-chip" style="margin:0;font-size:12px;padding:2px 8px">{esc(mech_lbl)}</span>
              <span style="font-weight:800;flex:1;font-size:16.5px">{esc(c)}</span>
              <button type="button" class="sm {'ok' if is_sel else 'pri'}" style="min-height:32px;font-size:13px;padding:0 12px" onclick="event.stopPropagation();document.getElementById('title_inp').value={esc(js_c, True)};api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:{esc(js_c, True)}}},'reload')">
                {"✓ 선택됨" if is_sel else "이 제목 선택"}
              </button>
            </div>"""
        )
    cand_rows = "".join(cand_rows_list)

    # --- ② 썸네일 문구 3개 (A / B / C) ---
    t_vars = meta.get("thumb_variants") or []
    chosen_tid = str(meta.get("chosen_thumb") or "A").upper()
    cur_tv = next((v for v in t_vars if str(v.get("id")).upper() == chosen_tid), t_vars[0] if t_vars else {
        "id": "A", "label": "박사", "quote_white": "모르고 사면 ", "quote_green": "돈 날립니다",
        "line1": "정육 쇼케이스 사기 전", "line2": "놓치면 후회 '4가지'", "line2_color": "MINT"
    })
    ts_now = int(time.time())
    if not (C.ep_dir(ep) / "thumbnail_A.jpg").exists():
        try:
            G.render_all_thumb_variants(ep)
        except Exception:
            pass

    click_angles_default = ("손실회피·돈낭비 경고 카피", "착각반박·함정폭로 카피", "계약제동·강력후킹 카피")
    var_cards = []
    for idx, v in enumerate(t_vars[:3]):
        vid = str(v.get("id") or ("A", "B", "C")[idx]).upper()
        vf_name = f"thumbnail_{vid}.jpg"
        img_url = _img_src_or_data_uri(ep, vf_name, ts_now)
        is_on = (vid == chosen_tid)
        q_txt = f"{v.get('quote_white','')}{v.get('quote_green','')}".strip()
        l1_txt = str(v.get("line1") or "").strip()
        l2_txt = str(v.get("line2") or "").strip()
        ang_lbl = str(v.get("click_angle") or click_angles_default[idx % 3])
        th_bdg = str(v.get("copy_badge") or SK.evaluate_loss_aversion_and_hook(f"{q_txt} {l1_txt} {l2_txt}")["badge"])
        var_cards.append(f"""
        <div class="{'v-on' if is_on else ''}" style="background:#12141a;padding:14px;border-radius:14px;border:2px solid {'#D4F25A' if is_on else '#282c36'}">
          <div class="row" style="justify-content:space-between;margin-bottom:6px">
            <div>
              <b style="font-size:18px;color:#D4F25A">썸네일 문구 {idx+1} ({esc(vid)}안)</b>
              <div style="font-size:12px;color:#ffd285;margin-top:2px">{esc(th_bdg)} · {esc(ang_lbl)}</div>
            </div>
            <button type="button" class="sm {'pri' if is_on else ''}" onclick="selectThumbVariant('{esc(ep)}','{esc(vid)}')">
              {"✓ 선택됨" if is_on else "이 문구 선택"}
            </button>
          </div>
          <div style="background:#181b22;border:1px solid #2b303c;border-radius:10px;padding:10px 12px;margin-bottom:10px;line-height:1.55">
            {f'<div style="font-size:15.5px;color:#cfd4df">"{esc(q_txt)}"</div>' if q_txt else ''}
            <div style="font-size:18px;font-weight:900;color:#7be382">{esc(l1_txt)}</div>
            <div style="font-size:20px;font-weight:900;color:#fff">{esc(l2_txt)}</div>
          </div>
          <img src="{img_url}" alt="썸네일 {esc(vid)}" style="border-radius:10px;width:100%">
        </div>
        """)

    # --- ③ 대본 (파트별 컨펌 + 파트별 피드백 재작업 + 70~80대 왕글씨 원고지 레이아웃) ---
    _, sec_blocks = _split_script_sections(md)
    sec_confirms = meta.get("section_confirms") or {}
    sec_feedbacks = meta.get("section_feedbacks") or {}
    if c_script and not sec_confirms:
        sec_confirms = {str(i): True for i in range(len(sec_blocks))}
    confirmed_sec_cnt = sum(1 for i in range(len(sec_blocks)) if sec_confirms.get(str(i)))

    sec_html_list = []
    for idx, blk in enumerate(sec_blocks):
        first_ln = blk.splitlines()[0].lstrip("# ").strip() if blk.splitlines() else f"{idx+1}번째 단락"
        _, rendered_blk = E.render_script_html("---\n" + blk)
        cur_say_txt = _extract_section_dialogue_text(blk)
        is_sec_ok = bool(sec_confirms.get(str(idx)))
        last_fb = sec_feedbacks.get(str(idx)) or {}
        last_fb_html = (
            f"<div style='background:#1d2215;border:1px solid #48592a;border-radius:8px;padding:6px 10px;margin-bottom:8px;font-size:13.5px;color:#d8eb98'>"
            f"<b>💬 최근 반영 피드백 ({esc(last_fb.get('updated_at',''))}):</b> {esc(last_fb.get('instruction',''))}</div>"
            if last_fb.get("instruction")
            else ""
        )
        sec_html_list.append(f"""
        <div class="sec-card {'done' if is_sec_ok else ''}" id="sec_card_{idx}">
          <div class="sec-top">
            <div class="row" style="gap:7px">
              <span id="sec_bd_{idx}" class="bd {'ok' if is_sec_ok else 'wait'}" style="font-size:12.5px;padding:2px 9px">{'✓ 컨펌 완료' if is_sec_ok else f'파트 {idx+1}/{len(sec_blocks)}'}</span>
              <h3 class="sec-title">{esc(first_ln)}</h3>
            </div>
            <div class="row" style="gap:6px">
              <button type="button" class="sm" style="font-size:13px;min-height:36px;padding:0 12px;border-radius:8px;background:#262b38;border:1px solid #55607a" onclick="var fb=document.getElementById('fbbox_{idx}');var ed=document.getElementById('pfix_{idx}');ed.style.display='none';var show=(fb.style.display==='none');fb.style.display=show?'block':'none';if(show)setTimeout(function(){{document.getElementById('fbinp_{idx}').focus();}},50)">💬 부분 피드백 재작업</button>
              <button type="button" class="sm" style="font-size:13px;min-height:36px;padding:0 12px;border-radius:8px;background:#20232d;border:1px solid #3c4254" onclick="var ed=document.getElementById('pfix_{idx}');var fb=document.getElementById('fbbox_{idx}');fb.style.display='none';var show=(ed.style.display==='none');ed.style.display=show?'block':'none';if(show)setTimeout(function(){{document.getElementById('pfix_inp_{idx}').focus();}},50)">✏ 직접 수정</button>
              <button type="button" id="btn_sec_cfm_{idx}" data-confirmed="{'1' if is_sec_ok else '0'}" class="{'ok' if is_sec_ok else 'pri'} sm" style="font-size:13.5px;min-height:36px;padding:0 14px;border-radius:8px" onclick="toggleSectionConfirm(this,'{esc(ep)}',{idx},{len(sec_blocks)})">
                {"✓ 컨펌됨" if is_sec_ok else "✓ 이 파트 컨펌"}
              </button>
            </div>
          </div>

          {last_fb_html}

          <!-- 파트별 피드백 입력 & AI 부분 재작업 박스 -->
          <div id="fbbox_{idx}" style="display:none;margin-bottom:10px;padding:10px 12px;background:#1c2014;border:1px solid #D4F25A;border-radius:10px">
            <div style="font-size:13.5px;font-weight:800;color:#D4F25A;margin-bottom:4px">💬 [{esc(first_ln)}] 파트만 피드백으로 다시 쓰기 (STYLE · TEACH · SCENE 스킬 적용)</div>
            <div class="row" style="gap:6px">
              <input type="text" id="fbinp_{idx}" placeholder="예: 가격 차이 예시를 넣어 더 자연스럽게 수정해줘" style="flex:1;font-size:14px;min-height:36px;padding:6px 10px;margin:0;border:1px solid #D4F25A">
              <button type="button" class="pri sm" style="font-size:13px;min-height:36px;padding:0 14px" onclick="var v=document.getElementById('fbinp_{idx}').value.trim();if(!v){{toast('피드백 내용을 입력해 주세요',true);return;}}this.disabled=true;this.textContent='⏳ 재작업 중...';toast('마케팅 스킬(STYLE·TEACH)로 이 파트만 다시 작성 중...');api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},instruction:v}},'reload')">🔄 이 파트만 재작업</button>
            </div>
          </div>

          <div>{rendered_blk}</div>

          <!-- 글자 직접 고치기 박스 -->
          <div id="pfix_{idx}" style="display:none;margin-top:8px;padding-top:8px;border-top:1px dashed #3a4052">
            <textarea id="pfix_inp_{idx}" style="min-height:110px;font-size:14.5px;line-height:1.65;padding:10px;border:1px solid #D4F25A">{esc(cur_say_txt)}</textarea>
            <div class="row" style="justify-content:flex-end;margin-top:6px;gap:6px">
              <button type="button" class="sm" style="font-size:12.5px;min-height:30px;padding:0 10px" onclick="document.getElementById('pfix_{idx}').style.display='none'">닫기</button>
              <button type="button" class="pri sm" style="font-size:13px;min-height:32px;padding:0 14px" onclick="var v=document.getElementById('pfix_inp_{idx}').value.trim();if(!v){{toast('내용을 입력해 주세요',true);return;}}api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},direct_text:v,instruction:v}},'reload')">✓ 저장</button>
            </div>
          </div>
        </div>
        """)

    st_list = S.get_stages_state(ep)
    any_stage_running = any(x["state"] == "running" for x in st_list)

    gen_banner = ""
    if gen_running:
        gen_banner = f"""
        <div class="card srcbox" style="background:#232110">
          <div style="font-size:19px;font-weight:900;color:#D4F25A">⏳ 클로드코드 마케팅 스킬로 제목 · 썸네일 문구 3개 · 대본 생성 중...</div>
          <div class="muted" style="margin-top:4px">{esc(meta.get('gen_msg') or '')}</div>
        </div>
        """
    elif gen_state == "error":
        gen_banner = f"""
        <div class="card" style="background:#261313;border-color:#a32d2d">
          <div style="font-size:18px;font-weight:900;color:#ff9d9d">⚠ {esc(meta.get('gen_msg') or '생성 실패, 로컬에서 다시 시도해 주세요.')}</div>
        </div>
        """

    thumb_locked = G.is_thumb_locked(ep, meta)
    mins_est = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
    acfg = C.get_automation_config()
    auto_edit_js = "true" if acfg.get("auto_edit_on_confirm", True) else "false"
    sk_ui = SK.summary_for_ui()
    yt_meta = meta.get("youtube_metadata") or SK.build_youtube_metadata_from_skills(
        ep, s["title"], meta.get("keyword") or "정육 쇼케이스",
        [{"title": b.splitlines()[0] if b.splitlines() else "", "speech": _extract_section_dialogue_text(b)} for b in sec_blocks]
    )
    plug_rows = "".join(
        f"<span class='sk-chip' style='background:#143020;border-color:#28a762;color:#8de3a8'>🔌 {esc(p['name'])} v{esc(p.get('version',''))} ({esc(p.get('stage',''))})</span>"
        for p in (sk_ui.get("installed_plugins") or [])
    ) or "<span class='sk-chip'>공식 플러그인 미설치</span>"
    sk_feature_rows = "".join(
        f"<div style='background:#151821;border:1px solid #282d3b;border-radius:10px;padding:10px 12px;margin-bottom:8px'>"
        f"<div style='font-size:14.5px;font-weight:800;color:#D4F25A'>{esc(f['title'])} "
        f"<span class='bd {'ok' if f.get('prompt_injected') else 'unk'}' style='font-size:11.5px;padding:1px 7px;margin-left:4px'>{'프롬프트 실제 주입 ON' if f.get('prompt_injected') else '파이프라인 참조'}</span> "
        f"<span class='muted' style='font-size:12.5px'>({esc(' / '.join(f['frameworks']))})</span></div>"
        f"<div class='sk-bar' style='margin:6px 0 4px'>" + "".join(f"<span class='sk-chip'>{esc(sn)}</span>" for sn in f["skills"]) + "</div>"
        f"<div style='font-size:13px;color:#cfd4df;line-height:1.55'>" + "<br>".join(esc(r) for r in f["action_rules"]) + "</div>"
        f"</div>"
        for f in sk_ui["features"]
    )
    top_edit_banner = f"""
    <div class="card" style="background:{'#1b2413' if any_stage_running else ('#122018' if s['has_final'] else '#161922')};border:2px solid {'#D4F25A' if any_stage_running else ('#28a762' if s['has_final'] else '#363d4f')};padding:11px 16px;margin-bottom:10px">
      <div class="row" style="justify-content:space-between;gap:10px">
        <div class="row" style="gap:8px">
          <span class="bd {'mk' if any_stage_running else ('ok' if s['has_final'] else 'wait')}">{'⏳ 영상 제작 중' if any_stage_running else ('✓ 최종 영상 완성' if s['has_final'] else '영상 제작 대기')}</span>
          <b style="font-size:16.5px;color:#D4F25A">{esc("최종 영상을 만들고 있습니다. 잠시만 기다려 주세요..." if any_stage_running else ("최종 영상이 준비되었습니다! 영상을 보며 피드백을 남기고 그 아래에서 SEO 패키지를 컨펌하세요." if s["has_final"] else "제목 · 썸네일 · 대본 확인 후 영상을 제작하면 최종본 확인 → SEO 패키지 순서로 이어집니다."))}</b>
        </div>
        <div class="row" style="gap:8px">
          <button type="button" class="pri sm" style="min-height:40px;font-size:14.5px;padding:0 16px" onclick="document.getElementById('sec_produce_5').scrollIntoView({{behavior:'smooth',block:'start'}})">
            {"🎬 제작 영역 보기 ↓" if any_stage_running else ("🎬 ④ 최종 영상 보러 가기 ↓" if s["has_final"] else "🎬 ④ 영상 제작으로 이동 ↓")}
          </button>
          {"" if (any_stage_running or s["has_final"]) else f"<button type='button' class='ok sm' style='min-height:40px;font-size:14.5px;padding:0 16px' onclick=\"startOrScrollProduce('{esc(ep)}')\">🚀 영상 제작 시작하기 →</button>"}
        </div>
      </div>
    </div>
    """

    body = f"""
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      {render_ep_switcher(ep, "")}
      <div class="row">
        <button type="button" class="sm" style="background:#1d2412;border:1px solid #D4F25A;color:#D4F25A;font-size:14px;min-height:38px;padding:0 14px" onclick="if(!confirm('{esc(ep.upper())} 회차의 제목·썸네일·대본을 새로 다시 생성할까요?'))return;toast('새로 생성 중입니다...');api(P+'/api/ep/regenerate_with_skills',{{ep:'{esc(ep)}'}},'reload')">🔄 회차 다시 생성</button>
        <button type="button" class="sm" style="font-size:14px;min-height:38px;padding:0 14px" onclick="toast('바탕화면에 최종본 파일을 저장합니다...');api(P+'/api/ep/export_desktop',{{ep:'{esc(ep)}'}})">📂 바탕화면에 대본 저장</button>
      </div>
    </div>
    {gen_banner}
    {top_edit_banner}

    <!-- 상단 좌우 2단 배치: [왼쪽 ① 유튜브 제목] + [오른쪽 ② 유튜브 썸네일] -->
    <div class="grid-top2">
      <!-- ① 유튜브 제목 -->
      <div class="card" style="margin:0;display:flex;flex-direction:column;justify-content:space-between">
        <div>
          <div class="row" style="justify-content:space-between;margin-bottom:6px">
            <b style="font-size:18.5px;color:#D4F25A">① 유튜브 제목</b>
            <button type="button" class="{'ok' if c_title else 'pri'} sm" style="min-height:36px;font-size:14px;padding:0 14px" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'title',val:{'false' if c_title else 'true'},auto_edit:{auto_edit_js}}},'reload')">
              {"✓ 제목 컨펌됨" if c_title else "✓ 이 제목 컨펌"}
            </button>
          </div>
          <div class="row" style="margin-bottom:6px;gap:6px">
            <input type="text" id="title_inp" value="{esc(cur_clean_title or s['title'], True)}" style="flex:1;font-weight:800;font-size:16px;min-height:42px;margin:0">
            <button type="button" class="sm" style="min-height:42px;font-size:13.5px;padding:0 12px" onclick="api(P+'/api/ep/select_title',{{ep:'{esc(ep)}',title:document.getElementById('title_inp').value.trim()}},'reload')">수정 반영</button>
          </div>
          <div class="row" style="margin-bottom:8px;padding:7px 10px;background:#161b12;border:1px solid #394a24;border-radius:9px;gap:6px">
            <input type="text" id="title_regen_hint" placeholder="원하는 후킹 방향 (예: 손실회피 더 강하게)" style="flex:1;min-height:34px;font-size:13.5px;margin:0;padding:4px 10px">
            <button type="button" class="sm" style="background:#222c14;border:1px solid #D4F25A;color:#D4F25A;font-weight:800;min-height:34px;font-size:13px;padding:0 12px" onclick="var btn=this;var h=document.getElementById('title_regen_hint').value.trim();btn.disabled=true;btn.textContent='⏳ 생성 중...';toast('새 제목 후보 5개를 생성 중입니다...');api(P+'/api/ep/regenerate_titles',{{ep:'{esc(ep)}',hint:h}},'reload').catch(function(){{btn.disabled=false;btn.textContent='⚡ 5개 다시 뽑기';}})">⚡ 5개 다시 뽑기</button>
          </div>
          <div class="cand-list">{cand_rows}</div>
        </div>
      </div>

      <!-- ② 썸네일 문구 3개 -->
      <div class="card" style="margin:0;display:flex;flex-direction:column;justify-content:space-between">
        <div>
          <div class="row" style="justify-content:space-between;margin-bottom:6px">
            <b style="font-size:18.5px;color:#D4F25A">② 유튜브 썸네일 (A / B / C 선택)</b>
            <button type="button" class="{'ok' if c_thumb else 'pri'} sm" style="min-height:36px;font-size:14px;padding:0 14px" onclick="api(P+'/api/ep/confirm_part',{{ep:'{esc(ep)}',part:'thumb',val:{'false' if c_thumb else 'true'},auto_edit:{auto_edit_js}}},'reload')">
              {"🔒 썸네일 컨펌됨" if thumb_locked else ("✓ 썸네일 컨펌됨" if c_thumb else "✓ 썸네일 컨펌")}
            </button>
          </div>
          <div class="row" style="margin-bottom:8px;padding:7px 10px;background:#161b12;border:1px solid #394a24;border-radius:9px;gap:6px">
            <input type="text" id="thumb_regen_hint" placeholder="원하는 썸네일 느낌 (예: 위기감 강조)" style="flex:1;min-height:34px;font-size:13.5px;margin:0;padding:4px 10px">
            <button type="button" class="sm" style="background:#222c14;border:1px solid #D4F25A;color:#D4F25A;font-weight:800;min-height:34px;font-size:13px;padding:0 12px" onclick="regenThumbsWithSkills(this,'{esc(ep)}')">⚡ 3안 다시 뽑기</button>
          </div>
          <div class="alt-grid">{"".join(var_cards)}</div>
        </div>

        <details style="margin-top:8px;margin-bottom:0">
          <summary style="font-size:14px;min-height:38px;padding:4px 12px">✏ 선택한 썸네일({esc(chosen_tid)}안) 문구 직접 수정</summary>
          <div class="in" style="padding:6px 12px 12px">
            <div class="r2" style="gap:8px">
              <div><label class="muted" style="font-size:12.5px">따옴표 앞(흰색)</label><input type="text" id="th_qw" value="{esc(cur_tv.get('quote_white',''), True)}" style="min-height:38px;font-size:14px;margin:2px 0"></div>
              <div><label class="muted" style="font-size:12.5px">따옴표 뒤(초록)</label><input type="text" id="th_qg" value="{esc(cur_tv.get('quote_green',''), True)}" style="min-height:38px;font-size:14px;margin:2px 0"></div>
            </div>
            <div class="r2" style="gap:8px;margin-top:4px">
              <div><label class="muted" style="font-size:12.5px">첫째 줄</label><input type="text" id="th_l1" value="{esc(cur_tv.get('line1',''), True)}" style="min-height:38px;font-size:14px;margin:2px 0"></div>
              <div><label class="muted" style="font-size:12.5px">둘째 줄</label><input type="text" id="th_l2" value="{esc(cur_tv.get('line2',''), True)}" style="min-height:38px;font-size:14px;margin:2px 0"></div>
            </div>
            <input type="hidden" id="th_lbl" value="{esc(cur_tv.get('label','박사'), True)}">
            <input type="hidden" id="th_col" value="{esc(cur_tv.get('line2_color','MINT'), True)}">
            <div class="row" style="margin-top:6px;justify-content:flex-end">
              <button type="button" class="pri sm" style="min-height:34px;font-size:13.5px" onclick="rerenderThumbVariant('{esc(ep)}','{esc(chosen_tid)}')">문구 반영하기</button>
            </div>
          </div>
        </details>
      </div>
    </div>

    <!-- ③ 대본 -->
    <div class="card">
      <div class="row" style="justify-content:space-between;margin-bottom:8px">
        <div class="row" style="gap:8px">
          <b style="font-size:19px;color:#D4F25A">③ 유튜브 대본</b>
          <span id="sec_cnt_bd" class="bd {'ok' if confirmed_sec_cnt==len(sec_blocks) and len(sec_blocks)>0 else 'wait'}" style="font-size:13px;padding:3px 10px">파트 컨펌 {confirmed_sec_cnt}/{len(sec_blocks)}</span>
          <span class="bd unk" style="font-size:13px;padding:3px 10px">{s['chars']:,}자 · 약 {mins_est}분</span>
          <button type="button" id="btn_font_xl" class="sm" style="font-size:12.5px;min-height:30px;padding:0 10px" onclick="toggleScriptFontSize()">🔍 글자 크게 (+)</button>
        </div>
        <div class="row" style="gap:8px">
          <button type="button" id="btn_confirm_all_script" data-confirmed="{'1' if c_script else '0'}" class="{'ok' if c_script else 'pri'} sm" style="font-size:14px;min-height:38px" onclick="toggleAllScriptConfirm(this,'{esc(ep)}',{auto_edit_js})">
            {"✓ 대본 전체 컨펌됨" if c_script else "✓ 전체 파트 한 번에 컨펌"}
          </button>
          <button type="button" id="btn_produce_start" class="pri sm" style="font-size:14px;min-height:38px" {"disabled" if (not any_stage_running and not c_script) else ""} onclick="startOrScrollProduce('{esc(ep)}')">
            {"⏳ 영상 제작 중 ↓" if any_stage_running else ("🎬 ④ 최종 영상 보러 가기 ↓" if s["has_final"] else ("🎬 영상 제작 시작 →" if c_script else "🔒 대본 컨펌 후 제작"))}
          </button>
        </div>
      </div>
      <div id="script_reader_box" class="script-wrap">{"".join(sec_html_list)}</div>
      <script>window._cTitle={'true' if c_title else 'false'};window._cThumb={'true' if c_thumb else 'false'};window._cScript={'true' if c_script else 'false'};window._thumbLocked={'true' if thumb_locked else 'false'};window._anyStageRunning={'true' if any_stage_running else 'false'};</script>
    </div>

    <!-- ④ 최종 영상 확인 & 피드백 부분 수정 (좌: 최종 영상 / 우: 실시간 피드백 패널 — SEO보다 먼저 배치!) -->
    <div id="sec_produce_5" style="scroll-margin-top:16px">
      {render_produce_inner(ep, show_switcher=False, section_prefix="④ ")}
    </div>

    <!-- ⑤ 영상 편집 다음 순서: 가로 3단 편리한 유튜브 SEO 패키지 & 바로 업로드 -->
    {render_seo_package_card(ep, heading="⑤ 유튜브 SEO 패키지 & 업로드 (영상 확인 후 마지막 컨펌)")}
    """
    return page_wrap(f"{ep.upper()} 기획 · 영상검수 · SEO", body, nav="ep", cur_ep=ep, auto_poll_sec=3 if gen_running else 0)


def render_seo_package_card(ep, heading="⑤ 유튜브 SEO 패키지 & 업로드"):
    """양쪽 여백을 활용한 가로 3단 컴팩트 SEO 패키지 (클릭형 태그 칩 + 챕터 원클릭 복사 + 실시간 자동 저장 + 개별 컨펌 + 바로 업로드)."""
    s = E.summary(ep)
    meta = G.get_meta(ep)
    md = E.read_script(ep)
    _, sec_blocks = _split_script_sections(md)
    yt_meta = meta.get("youtube_metadata") or SK.build_youtube_metadata_from_skills(
        ep, s["title"], meta.get("keyword") or "정육 쇼케이스",
        [{"title": b.splitlines()[0] if b.splitlines() else "", "speech": _extract_section_dialogue_text(b)} for b in sec_blocks]
    )
    seo_cfm = meta.get("seo_confirms") or {}
    seo_desc_ok = bool(seo_cfm.get("description"))
    seo_tags_ok = bool(seo_cfm.get("tags"))
    seo_comm_ok = bool(seo_cfm.get("comment"))
    seo_done_cnt = int(seo_desc_ok) + int(seo_tags_ok) + int(seo_comm_ok)
    seo_all_ok = (seo_done_cnt == 3)
    tag_list = yt_meta.get("tags") or []
    raw_tags_str = ", ".join(tag_list)
    raw_tags_chars = len(",".join(tag_list))

    init_pills = "".join(
        f"<span class='tag-pill'>{esc(tg)} <i onclick='removeSeoTagAt({i})' title='삭제'>×</i></span>"
        for i, tg in enumerate(tag_list)
    )

    return f"""
    <div class="card {'srcbox' if seo_all_ok else ''}" id="yt_seo_card">
      <div class="row" style="justify-content:space-between;margin-bottom:10px;gap:10px">
        <div class="row" style="gap:8px">
          <b style="font-size:19px;color:#D4F25A">{esc(heading)}</b>
          <span id="seo_cnt_bd" class="bd {'ok' if seo_all_ok else 'wait'}" style="font-size:13px;padding:3px 10px">{'✓ SEO 3/3 컨펌 완료' if seo_all_ok else f'SEO 컨펌 {seo_done_cnt}/3'}</span>
          <span id="seo_autosave_state" style="font-size:13px;font-weight:700;color:#8de3a8">✓ 수정 즉시 자동 저장</span>
        </div>
        <div class="row" style="gap:6px">
          <button type="button" class="sm" style="background:#222c14;border:1px solid #D4F25A;color:#D4F25A;min-height:38px;font-size:13.5px;padding:0 12px" onclick="var b=this;b.disabled=true;b.textContent='⏳ 작성 중...';toast('대본·영상 시각 기준으로 SEO를 자동 작성 중입니다...');api(P+'/api/ep/generate_seo',{{ep:'{esc(ep)}',use_llm:true}},'reload').catch(function(){{b.disabled=false;b.textContent='⚡ 대본 기반 SEO 자동 작성';}})">⚡ 대본 기반 SEO 자동 작성</button>
          <button type="button" id="btn_seo_cfm_all" data-confirmed="{'1' if seo_all_ok else '0'}" class="{'ok' if seo_all_ok else 'pri'} sm" style="min-height:38px;font-size:13.5px;padding:0 14px" onclick="toggleSeoItemConfirm(this,'{esc(ep)}','all')">
            {"✓ SEO 전체 컨펌됨" if seo_all_ok else "✓ SEO 전체 컨펌"}
          </button>
          <input type="hidden" id="yt_title_{esc(ep)}" value="{esc(s['title'], True)}">
          <select id="yt_priv_{esc(ep)}" style="width:128px;min-height:38px;font-size:13.5px;margin:0;padding:4px 8px">
            <option value="unlisted" selected>일부공개</option>
            <option value="private">비공개</option>
            <option value="public">전체 공개</option>
          </select>
          <button type="button" class="pri sm" style="min-height:38px;font-size:14px;padding:0 16px" {"disabled" if not s["has_final"] else ""} onclick="liveSaveSeo('{esc(ep)}', true).then(function(){{publishToYoutubeFromProduce('{esc(ep)}');}})">
            {"📺 유튜브에 올리기 →" if s["has_final"] else "영상 완성 후 업로드"}
          </button>
        </div>
      </div>

      <!-- 가로 3단 배치로 세로 길이 최소화 & 한눈에 편집 -->
      <div class="grid-seo3">
        <!-- 칼럼 1: 설명란 + 챕터 타임라인 -->
        <div id="seo_box_description" style="background:{'#111c16' if seo_desc_ok else '#12151e'};border:1.5px solid {'#28a762' if seo_desc_ok else '#2c3242'};border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;justify-content:space-between">
          <div class="row" style="justify-content:space-between;margin-bottom:6px;gap:6px">
            <div class="row" style="gap:6px">
              <span id="seo_bd_description" class="bd {'ok' if seo_desc_ok else 'wait'}" style="font-size:11.5px;padding:2px 7px">{'✓ 컨펌됨' if seo_desc_ok else '대기'}</span>
              <b style="font-size:14.5px;color:#e5e9f2">📄 설명란 · 챕터 타임라인</b>
            </div>
            <div class="row" style="gap:4px">
              <button type="button" class="sm" style="min-height:30px;font-size:12px;padding:0 9px" onclick="copyTextById('ep_seo_desc','설명란')">📋 복사</button>
              <button type="button" id="btn_seo_cfm_description" data-confirmed="{'1' if seo_desc_ok else '0'}" class="{'ok' if seo_desc_ok else 'pri'} sm" style="min-height:30px;font-size:12.5px;padding:0 10px" onclick="toggleSeoItemConfirm(this,'{esc(ep)}','description')">
                {"✓ 설명란·챕터 컨펌됨" if seo_desc_ok else "✓ 설명란·챕터 컨펌"}
              </button>
            </div>
          </div>
          <textarea id="ep_seo_desc" oninput="scheduleSeoAutoSave('{esc(ep)}','description')" style="height:178px;min-height:178px;font-size:13.5px;line-height:1.55;margin:0">{esc(yt_meta.get('description',''))}</textarea>
        </div>

        <!-- 칼럼 2: 검색 메타태그 (클릭형 칩 삭제 + 엔터로 간편 추가 + 직접 수정) -->
        <div id="seo_box_tags" style="background:{'#111c16' if seo_tags_ok else '#12151e'};border:1.5px solid {'#28a762' if seo_tags_ok else '#2c3242'};border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;justify-content:space-between;gap:6px">
          <div class="row" style="justify-content:space-between;gap:6px">
            <div class="row" style="gap:6px">
              <span id="seo_bd_tags" class="bd {'ok' if seo_tags_ok else 'wait'}" style="font-size:11.5px;padding:2px 7px">{'✓ 컨펌됨' if seo_tags_ok else '대기'}</span>
              <b style="font-size:14.5px;color:#e5e9f2">🏷️ 검색 태그</b>
              <span id="seo_tag_stat" style="font-size:12px;font-weight:800;color:#9cc2ff">{len(tag_list)}개 · {raw_tags_chars}/500자</span>
            </div>
            <div class="row" style="gap:4px">
              <button type="button" class="sm" style="min-height:30px;font-size:12px;padding:0 9px" onclick="copyTextById('ep_seo_tags','검색 태그')">📋 복사</button>
              <button type="button" id="btn_seo_cfm_tags" data-confirmed="{'1' if seo_tags_ok else '0'}" class="{'ok' if seo_tags_ok else 'pri'} sm" style="min-height:30px;font-size:12.5px;padding:0 10px" onclick="toggleSeoItemConfirm(this,'{esc(ep)}','tags')">
                {"✓ 메타태그 컨펌됨" if seo_tags_ok else "✓ 메타태그 컨펌"}
              </button>
            </div>
          </div>
          <div id="seo_tag_pills" class="tag-pills">{init_pills}</div>
          <div class="row" style="gap:5px">
            <input type="text" id="seo_tag_add_inp" placeholder="추가할 태그 입력 후 Enter" onkeydown="if(event.key==='Enter'){{event.preventDefault();addSeoTagFromInput('{esc(ep)}');}}" style="flex:1;min-height:34px;font-size:13px;margin:0;padding:4px 10px">
            <button type="button" class="sm" style="min-height:34px;font-size:12.5px;padding:0 10px" onclick="addSeoTagFromInput('{esc(ep)}')">+ 추가</button>
            <button type="button" class="sm" style="min-height:34px;font-size:12px;padding:0 8px" onclick="var t=document.getElementById('ep_seo_tags');t.style.display=(t.style.display==='none'?'block':'none')">문장편집</button>
          </div>
          <textarea id="ep_seo_tags" oninput="scheduleSeoAutoSave('{esc(ep)}','tags')" style="display:none;min-height:64px;font-size:12.5px;line-height:1.45;margin:0">{esc(raw_tags_str)}</textarea>
        </div>

        <!-- 칼럼 3: 고정 첫 댓글 -->
        <div id="seo_box_comment" style="background:{'#111c16' if seo_comm_ok else '#12151e'};border:1.5px solid {'#28a762' if seo_comm_ok else '#2c3242'};border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;justify-content:space-between">
          <div class="row" style="justify-content:space-between;margin-bottom:6px;gap:6px">
            <div class="row" style="gap:6px">
              <span id="seo_bd_comment" class="bd {'ok' if seo_comm_ok else 'wait'}" style="font-size:11.5px;padding:2px 7px">{'✓ 컨펌됨' if seo_comm_ok else '대기'}</span>
              <b style="font-size:14.5px;color:#e5e9f2">💬 고정 첫 댓글</b>
            </div>
            <div class="row" style="gap:4px">
              <button type="button" class="sm" style="min-height:30px;font-size:12px;padding:0 9px" onclick="copyTextById('ep_seo_comm','고정 첫 댓글')">📋 복사</button>
              <button type="button" id="btn_seo_cfm_comment" data-confirmed="{'1' if seo_comm_ok else '0'}" class="{'ok' if seo_comm_ok else 'pri'} sm" style="min-height:30px;font-size:12.5px;padding:0 10px" onclick="toggleSeoItemConfirm(this,'{esc(ep)}','comment')">
                {"✓ 고정 첫 댓글 컨펌됨" if seo_comm_ok else "✓ 고정 첫 댓글 컨펌"}
              </button>
            </div>
          </div>
          <textarea id="ep_seo_comm" oninput="scheduleSeoAutoSave('{esc(ep)}','comment')" style="height:178px;min-height:178px;font-size:13.5px;line-height:1.55;margin:0">{esc(yt_meta.get('comment',''))}</textarea>
        </div>
      </div>
    </div>
    """


# ---------------- 3) 영상 제작 · 최종본 시청 · 피드백 화면 (/hansung/ep/<ep>/produce) ----------------

def render_produce(ep):
    if not C.valid_ep(ep):
        return page_wrap("회차 없음", f"<div class='card'>존재하지 않는 회차입니다: {esc(ep)}</div>")
    body = (
        render_produce_inner(ep, show_switcher=True, section_prefix="① ")
        + render_seo_package_card(ep, heading="② 유튜브 SEO 패키지 & 업로드 (영상 확인 후 마지막 컨펌)")
    )
    return page_wrap(f"{ep.upper()} 최종 영상 검수 · SEO · 업로드", body, nav="produce", cur_ep=ep, auto_poll_sec=0)


def render_produce_inner(ep, show_switcher=True, section_prefix=""):
    """단계 번호 노출 없이 [왼쪽: 완성된 최종본 플레이어] + [오른쪽: 보면서 바로 남기는 부분 수정 피드백 패널] 좌우 2단 배치."""
    s = E.summary(ep)
    st_list = S.get_stages_state(ep)
    any_running = any(x["state"] == "running" for x in st_list)
    err_stage = next((x for x in st_list if x["state"] == "error"), None)

    sec_cards = S.get_section_produce_cards(ep)
    meta = G.get_meta(ep)
    fb_hist = list(reversed(meta.get("video_feedback_history") or []))[:6]

    switcher_html = render_ep_switcher(ep, "/produce") if show_switcher else ""
    title_heading = f"{esc(section_prefix)}최종 영상 검수 및 피드백 수정"

    # 제작/수정 중이거나 아직 영상이 없을 때만 나오는 심플한 1줄 배너 (단계 표시 절대 없음!)
    prog_display = "block" if (any_running or err_stage or not s["has_final"]) else "none"
    prog_msg = (
        "⏳ 최종 영상을 만들고 있습니다... 완료되면 바로 아래에 영상이 열립니다."
        if any_running
        else (f"⚠ 영상 제작 확인 필요: {err_stage['msg']}" if err_stage else "아직 최종 영상이 없습니다. 오른쪽 버튼을 누르면 최종 영상이 자동으로 만들어집니다.")
    )

    progress_card = f"""
    <div class="card {'srcbox' if any_running else ''}" id="prod_progress_box" style="display:{prog_display};padding:12px 18px">
      <div class="row" style="justify-content:space-between;gap:12px">
        <div class="row" style="gap:10px">
          <span id="prod_top_status" class="bd {'mk' if any_running else ('fix' if err_stage else 'wait')}">{'⏳ 영상 제작 중' if any_running else ('⚠ 오류' if err_stage else '제작 대기')}</span>
          <b id="prod_live_banner" style="font-size:16px;color:#D4F25A">{esc(prog_msg)}</b>
        </div>
        <button type="button" id="btn_run_all_main" class="pri sm" style="min-height:42px;font-size:15px;padding:0 20px" {"disabled" if any_running else ""} onclick="startFullOrderedProduce('{esc(ep)}')">
          {"⏳ 영상 제작 중..." if any_running else "🎬 최종 영상 만들기"}
        </button>
      </div>
    </div>
    """

    ts_btns = "".join(
        f"<button type='button' class='sm' style='font-size:12px;min-height:28px;padding:0 9px;border-radius:8px' onclick=\"jumpVideoToSec({sc['start_sec']},{sc['idx']})\">{esc(sc['ts_label'])} {sc['num']}파트</button>"
        for sc in sec_cards
    )

    if fb_hist:
        rows_h = "".join(
            f"<div style='font-size:13px;color:#b8e6c9;padding:5px 8px;background:#0e1712;border-radius:7px;margin-top:5px'>✓ <b>{esc(it.get('target',''))}</b>: {esc(it.get('text',''))}</div>"
            for it in fb_hist
        )
        hist_html = f"<div style='margin-top:10px'><div style='font-size:12.5px;font-weight:800;color:#8de3a8'>최근 반영 내역</div>{rows_h}</div>"
    else:
        hist_html = "<div class='muted' style='font-size:13px;margin-top:10px'>아직 남긴 수정 피드백이 없습니다. 영상을 보시다가 어색한 부분에서 멈추고 편하게 적어 주세요.</div>"

    sec_json_js = json.dumps(
        [{"idx": sc["idx"], "num": sc["num"], "start": sc["start_sec"], "ts": sc["ts_label"], "heading": sc["heading"]} for sc in sec_cards],
        ensure_ascii=False,
    )

    if s["has_final"]:
        final_p = C.ep_dir(ep) / "final.mp4"
        sz_mb = final_p.stat().st_size / 1e6
        mt = int(final_p.stat().st_mtime)
        video_and_feedback_card = f"""
        <div class="card srcbox" id="final_video_card">
          <div class="row" style="justify-content:space-between;margin-bottom:10px">
            <div class="row" style="gap:8px">
              <b style="font-size:19px;color:#D4F25A">{title_heading}</b>
              <span class="bd ok" style="font-size:12.5px;padding:2px 9px">최종본 ({sz_mb:.1f} MB)</span>
            </div>
            <button type="button" class="sm" style="font-size:13px;min-height:34px;padding:0 12px" {"disabled" if any_running else ""} onclick="if(confirm('처음부터 전체 영상을 새로 다시 만들까요?'))startFullOrderedProduce('{esc(ep)}')">🔄 전체 영상 새로 만들기</button>
          </div>

          <!-- 좌우 2단 배치: 왼쪽 최종 영상 플레이어 | 오른쪽 실시간 부분 피드백 창 -->
          <div class="grid-vid2">
            <div>
              <video id="prod_vplayer" class="vplayer" controls preload="metadata" src="{PREFIX}/media/{esc(ep)}/final.mp4?t={mt}"></video>
              <div class="row" style="gap:5px;margin-top:8px">{ts_btns}</div>
            </div>

            <div style="background:#121620;border:1.5px solid #354056;border-radius:14px;padding:14px 16px;display:flex;flex-direction:column;justify-content:space-between">
              <div>
                <div class="row" style="justify-content:space-between;margin-bottom:8px">
                  <b style="font-size:16.5px;color:#D4F25A">💬 최종본 보면서 피드백 남기기</b>
                  <span id="cur_watching_sec" class="bd wait" style="font-size:12.5px;padding:3px 10px">📍 00:00 · 1파트</span>
                </div>
                <div class="muted" style="font-size:13.5px;margin-bottom:8px;line-height:1.5">
                  수정할 장면에서 일시정지하고 내용을 적어 주시면, <b>처음부터 다시 만들지 않고 해당 구간만 빠르게 고쳐서</b> 새 최종본을 띄워 드립니다.
                </div>
                <textarea id="re_fb_txt" style="min-height:105px;font-size:14.5px;line-height:1.55;margin:0" placeholder="예: 지금 나오는 표 글씨를 더 키워줘&#10;예: 이 구간 쇼케이스 영상을 다른 각도 영상으로 바꿔줘&#10;예: 전체 자막 크기를 조금 키워줘 / 배경음악 줄여줘"></textarea>
                <div class="row" style="justify-content:flex-end;margin-top:8px">
                  <button type="button" id="btn_reedit_submit" class="pri" style="width:100%;min-height:46px;font-size:16px" {"disabled" if any_running else ""} onclick="submitSimpleVideoFeedback('{esc(ep)}')">
                    {"⏳ 피드백 반영해 부분 수정 중..." if any_running else "🔧 피드백 반영해 이 부분만 수정하기"}
                  </button>
                </div>
                {hist_html}
              </div>
            </div>
          </div>
        </div>
        """
    else:
        video_and_feedback_card = ""

    body = f"""
    {switcher_html}
    {progress_card}
    {video_and_feedback_card}

    <script>
    window._prodEp = '{esc(ep)}';
    window._prodSecs = {sec_json_js};
    window._curSecIdx = 0;
    window._prodWasRunning = {'true' if any_running else 'false'};

    function _fmtMmSs(sec){{
      sec = Math.max(0, Math.floor(sec || 0));
      var m = String(Math.floor(sec / 60)).padStart(2, '0');
      var s = String(sec % 60).padStart(2, '0');
      return m + ':' + s;
    }}

    function _updateWatchingBadge(curTime){{
      var secs = window._prodSecs || [];
      var found = secs[0] || null;
      for(var i = 0; i < secs.length; i++){{
        var st = secs[i].start || 0;
        var nx = (i + 1 < secs.length) ? secs[i+1].start : 999999;
        if(curTime >= st && curTime < nx){{ found = secs[i]; break; }}
      }}
      if(found){{
        window._curSecIdx = found.idx;
        var el = document.getElementById('cur_watching_sec');
        if(el) el.textContent = '📍 ' + _fmtMmSs(curTime) + ' · ' + found.num + '파트 (' + found.heading.slice(0, 14) + ')';
      }}
    }}

    document.addEventListener('DOMContentLoaded', function(){{
      var vp = document.getElementById('prod_vplayer');
      if(vp){{
        vp.addEventListener('timeupdate', function(){{ _updateWatchingBadge(vp.currentTime || 0); }});
        vp.addEventListener('seeked', function(){{ _updateWatchingBadge(vp.currentTime || 0); }});
      }}
    }});

    function jumpVideoToSec(secTime, secIdx){{
      window._curSecIdx = secIdx;
      var vp = document.getElementById('prod_vplayer');
      if(vp){{
        vp.currentTime = Math.max(0, secTime);
        _updateWatchingBadge(secTime);
        vp.play().catch(function(){{}});
      }}
    }}

    function startFullOrderedProduce(ep){{
      var pbox = document.getElementById('prod_progress_box');
      if(pbox) pbox.style.display = 'block';
      api(P+'/api/stage/run_all', {{ep:ep, start_num:1}}, null).then(function(j){{
        if(j && j.ok){{ window._prodWasRunning = true; pollProduceStatusOnce(); }}
      }});
    }}

    function submitSimpleVideoFeedback(ep){{
      var inp = document.getElementById('re_fb_txt');
      var fb = inp ? inp.value.trim() : '';
      if(!fb){{ toast('고치고 싶은 내용을 적어 주세요.', true); if(inp) inp.focus(); return; }}
      var vp = document.getElementById('prod_vplayer');
      if(vp && !vp.paused) vp.pause();
      var curT = vp ? (vp.currentTime || 0) : 0;
      var btn = document.getElementById('btn_reedit_submit');
      if(btn){{ btn.disabled = true; btn.textContent = '⏳ 피드백 반영해 부분 수정 중...'; }}
      var pbox = document.getElementById('prod_progress_box');
      if(pbox) pbox.style.display = 'block';
      api(P+'/api/produce/partial_reedit', {{
        ep: ep,
        scope: 'auto',
        section_idx: window._curSecIdx || 0,
        current_time: curT,
        feedback: fb
      }}, null).then(function(j){{
        if(j && j.ok){{
          if(inp) inp.value = '';
          window._prodWasRunning = true;
          pollProduceStatusOnce();
        }} else if(btn){{
          btn.disabled = false;
          btn.textContent = '🔧 피드백 반영해 이 부분만 수정하기';
        }}
      }});
    }}

    function publishToYoutubeFromProduce(ep){{
      var privEl = document.getElementById('yt_priv_'+ep);
      var dEl = document.getElementById('ep_seo_desc');
      var tEl = document.getElementById('ep_seo_tags');
      var cEl = document.getElementById('ep_seo_comm');
      var ttlEl = document.getElementById('yt_title_'+ep) || document.getElementById('title_inp');
      toast('유튜브 채널(@한성쇼케이스)에 영상·썸네일·SEO 패키지를 업로드 중입니다...');
      api(P+'/api/ep/upload_youtube', {{
        ep: ep,
        privacy: privEl ? privEl.value : 'unlisted',
        title: ttlEl ? ttlEl.value : '',
        description: dEl ? dEl.value : '',
        tags: tEl ? tEl.value : '',
        comment: cEl ? cEl.value : ''
      }}, '{PREFIX}/history');
    }}

    async function pollProduceStatusOnce(){{
      try {{
        var r = await fetch(P+'/api/stages?ep='+encodeURIComponent(window._prodEp)+'&_='+Date.now(), {{cache:'no-store'}});
        if(!r.ok) return;
        var d = await r.json();
        if(!d || !d.ok) return;
        var stList = d.stages || [];
        var runStage = null, errStage = null;
        stList.forEach(function(x){{
          if(x.state === 'running') runStage = x;
          if(x.state === 'error') errStage = x;
        }});
        var pbox = document.getElementById('prod_progress_box');
        if(pbox && (runStage || errStage)) pbox.style.display = 'block';
        var topSt = document.getElementById('prod_top_status');
        if(topSt){{
          topSt.textContent = runStage ? '⏳ 수정·제작 중' : (errStage ? '⚠ 확인 필요' : '✓ 완료');
          topSt.className = 'bd ' + (runStage ? 'mk' : (errStage ? 'fix' : 'ok'));
        }}
        var ban = document.getElementById('prod_live_banner');
        if(ban){{
          ban.textContent = runStage
            ? '⏳ 피드백을 반영해 영상을 업데이트하고 있습니다... 잠시만 기다려 주세요.'
            : (errStage ? ('⚠ 확인 필요: ' + errStage.msg) : '✅ 최신 영상이 완성되었습니다!');
        }}
        var nowHasFinal = !!(d.summary && d.summary.has_final);
        if(window._prodWasRunning && !runStage && nowHasFinal){{
          window._prodWasRunning = false;
          if(!document.activeElement || ['INPUT','TEXTAREA','SELECT'].indexOf(document.activeElement.tagName)<0){{
            safeReload();
          }} else {{
            toast('🎬 영상 업데이트 완료! 새로고침(F5)하면 최신 영상이 반영됩니다.');
          }}
        }}
      }} catch(e) {{}}
    }}
    setInterval(pollProduceStatusOnce, 2200);
    </script>
    """
    return body


# ---------------- 4) 유튜브 업로드 · 내역 화면 (/hansung/history) ----------------

def render_history():
    eps = E.list_eps()
    cur_ep = eps[-1] if eps else "ep01"
    items = Y.list_publish_history()

    priv_ko = {"public": "전체 공개", "unlisted": "일부공개", "private": "비공개"}
    yt_badge_map = {
        "published": ("✓ 유튜브 업로드 완료", "done"),
        "uploading": ("⏳ 업로드 중...", "mk"),
        "ready": ("🎬 업로드 가능", "ok"),
        "failed": ("✗ 업로드 실패", "fix"),
        "pending": ("영상 제작 전", "unk"),
    }

    cards = []
    for it in items:
        ep = it["ep"]
        yt_txt, yt_cls = yt_badge_map.get(it["yt_state"], ("올리기 전", "unk"))
        th_html = (
            f'<img src="{PREFIX}/media/{esc(ep)}/thumbnail.jpg?t={it["mtime"]}" alt="{esc(ep)}">'
            if it["has_thumb"]
            else '<div style="aspect-ratio:16/9;background:#22252e;border-radius:12px;display:flex;align-items:center;justify-content:center" class="muted">썸네일</div>'
        )

        pub_links = ""
        if it["url"]:
            pub_links = f"""
            <div class="row" style="margin-top:8px">
              <a href="{esc(it['url'])}" target="_blank" class="btn ok sm">▶ 유튜브에서 보기 ({esc(priv_ko.get(it['privacy'], it['privacy']))}) ↗</a>
            </div>
            """
        elif it["error"]:
            pub_links = f"<div style='color:#ff9d9d;margin-top:6px;font-size:15px'>{esc(it['error'])}</div>"

        cards.append(f"""
        <div class="card">
          <div class="ep-row">
            <div>{th_html}</div>
            <div>
              <div class="row" style="justify-content:space-between;margin-bottom:6px">
                <b style="font-size:20px;color:#D4F25A">{esc(ep.upper())}</b>
                <span class="bd {yt_cls}">{esc(yt_txt)}</span>
              </div>
              <div style="font-size:20px;font-weight:900;margin-bottom:10px">{esc(it['title'])}</div>
              {pub_links}
              <div class="row" style="margin-top:10px;justify-content:space-between">
                <div class="row">
                  <a href="{PREFIX}/ep/{esc(ep)}" class="btn sm">📋 제목·썸네일·대본</a>
                  <a href="{PREFIX}/ep/{esc(ep)}/produce" class="btn sm">🎬 영상 제작</a>
                </div>
                <div class="row">
                  <select id="yt_priv_{esc(ep)}" style="width:170px;margin:0">
                    <option value="unlisted" {"selected" if it["privacy"]=="unlisted" else ""}>일부공개</option>
                    <option value="private" {"selected" if it["privacy"]=="private" else ""}>비공개</option>
                    <option value="public" {"selected" if it["privacy"]=="public" else ""}>전체 공개</option>
                  </select>
                  <button type="button" class="pri" onclick="publishToYoutube('{esc(ep)}')" {"disabled" if not it["has_final"] else ""}>
                    {"📺 유튜브 다시 올리기" if it["url"] else ("📺 유튜브에 올리기" if it["has_final"] else "영상 제작 후 업로드 가능")}
                  </button>
                </div>
              </div>
            </div>
          </div>
          <details style="margin-top:10px" {"open" if it["has_final"] else ""}>
            <summary>📺 유튜브 SEO 패키지 (제목 · 챕터 타임라인 설명란 · 메타태그 {len(it.get('tags') or [])}개 · 첫 댓글)</summary>
            <div class="in">
              <div class="row" style="justify-content:space-between;margin-bottom:8px">
                <span class="bd unk" style="font-size:13px">{esc(it.get('timing_source') or '대본 기반 타임라인')}</span>
                <button type="button" class="sm" style="background:#222c14;border:1px solid #D4F25A;color:#D4F25A;min-height:34px;font-size:13.5px" onclick="var b=this;b.disabled=true;b.textContent='⏳ SEO 분석 중...';toast('대본을 분석해 SEO 설명·챕터 타임라인·메타태그를 새로 생성 중...');api(P+'/api/ep/generate_seo',{{ep:'{esc(ep)}',use_llm:true}},'reload')">⚡ 대본 분석해 SEO·챕터·태그 다시 작성</button>
              </div>
              <label class="muted" style="font-size:13.5px">제목</label>
              <input type="text" id="yt_title_{esc(ep)}" value="{esc(it['title'], True)}" style="margin-bottom:8px">
              <label class="muted" style="font-size:13.5px">검색 메타태그 (쉼표 구분 · YouTube 업로드 시 자동 입력)</label>
              <input type="text" id="yt_tags_{esc(ep)}" value="{esc(', '.join(it.get('tags') or []), True)}" style="margin-bottom:8px;font-size:14.5px">
              <div class="r2">
                <div>
                  <label class="muted" style="font-size:13.5px">설명란 (상단 SEO + 챕터 타임라인 + 해시태그)</label>
                  <textarea id="yt_desc_{esc(ep)}" style="min-height:170px;font-size:14.5px">{esc(it['description'])}</textarea>
                </div>
                <div>
                  <label class="muted" style="font-size:13.5px">고정 첫 댓글</label>
                  <textarea id="yt_comm_{esc(ep)}" style="min-height:170px;font-size:14.5px">{esc(it['comment'])}</textarea>
                </div>
              </div>
            </div>
          </details>
        </div>
        """)

    body = "".join(cards) or "<div class='card muted'>등록된 회차가 없습니다.</div>"
    return page_wrap("유튜브 업로드 · 내역", body, nav="history", cur_ep=cur_ep)


# ---------------- 5) 계정 연결 화면 (/hansung/accounts - 직접 접속 시에만 표시) ----------------

def render_accounts():
    eps = E.list_eps()
    cur_ep = eps[-1] if eps else "ep01"
    yt_st = Y.get_account_status(force_check=True)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}
    posty_ok = bool(yt_st.get("posty_connected"))
    p_channels = yt_st.get("posty_channels") or []
    sel_id = str(yt_st.get("selected_posty_channel_id") or "")

    ch_rows = []
    for c in p_channels:
        cid = c.get("id") or ""
        is_sel = (cid == sel_id and yt_ok)
        warn_badge = (
            '<span style="background:#5a3c11;color:#ffd591;padding:2px 8px;border-radius:6px;font-size:12px;margin-left:8px">⚠️ 로직남 본채널 (혼동 주의)</span>'
            if c.get("is_logicnam")
            else '<span style="background:#143d29;color:#8de3a8;padding:2px 8px;border-radius:6px;font-size:12px;margin-left:8px">유튜브 채널</span>'
        )
        reconn_badge = (
            '<span style="background:#631c1c;color:#ff9c9c;padding:2px 8px;border-radius:6px;font-size:12px;margin-left:6px">재연결 필요</span>'
            if c.get("needs_reconnect")
            else ""
        )
        btn_html = (
            '<span style="color:#8de3a8;font-weight:700;font-size:13px">✓ 현재 업로드 채널로 선택됨</span>'
            if is_sel
            else f"""<button type="button" class="btn sm" onclick="api(P+'/api/posty/select_channel',{{channel_id:'{esc(cid)}'}},'reload')">이 채널 선택</button>"""
        )
        pic = f'<img src="{esc(c.get("thumbnail"))}" style="width:36px;height:36px;border-radius:50%;object-fit:cover">' if c.get("thumbnail") else ""
        ch_rows.append(f"""
        <div class="row" style="justify-content:space-between;padding:12px 14px;background:#161920;border:1px solid {'#1f7a4a' if is_sel else '#272b35'};border-radius:10px;margin-top:8px">
          <div class="row" style="gap:10px">
            {pic}
            <div>
              <b>{esc(c.get('title'))}</b> <span style="color:#9ca3af;font-size:13px">{esc(c.get('custom_url'))}</span>
              {warn_badge}{reconn_badge}
            </div>
          </div>
          <div>{btn_html}</div>
        </div>
        """)

    ch_list_html = "".join(ch_rows) if ch_rows else '<div style="color:#9ca3af;padding:10px 0">아직 Posty에 연결된 유튜브 채널이 없습니다.</div>'

    via_lbl = "Posty MCP" if yt_st.get("mode") == "posty" else "Google OAuth 공식 API"
    status_banner = (
        f"""
        <div class="card" style="background:#132218;border-color:#1f7a4a">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="font-size:19px;color:#8de3a8">🟢 유튜브 업로드 채널 연결 완료 ({esc(via_lbl)}): {esc(yt_ch.get('title'))} {esc(yt_ch.get('custom_url') or '')}</b>
              <div style="color:#b7ebc6;font-size:13px;margin-top:4px">영상 제작 완료 후 업로드 버튼(또는 자동 업로드 ON)으로 영상 + 1280×720 썸네일 + SEO 설명란·챕터·첫 댓글이 자동 업로드됩니다.</div>
            </div>
            <button type="button" class="dan sm" onclick="if(confirm('채널 연결을 해제할까요?'))api(P+'/api/youtube/disconnect',{{}},'reload')">연결 해제</button>
          </div>
        </div>
        """
        if yt_ok
        else f"""
        <div class="card" style="background:#1c1d15;border-color:#8a6d1f">
          <div class="row" style="justify-content:space-between">
            <div>
              <b style="font-size:18px;color:#ffe58f">{'🟢 Posty 계정 연동됨 — 한성쇼케이스 채널 선택 또는 Google OAuth 직접 로그인으로 바로 연결하세요!' if posty_ok else '⚠️ 유튜브 채널 연결 필요'}</b>
              <div style="color:#d1d5db;font-size:13.5px;margin-top:6px;line-height:1.6">
                방법 1) 오른쪽 <b>[Google 계정으로 직접 유튜브 연결]</b> 버튼 클릭 (가장 빠름, 첫 댓글 등록까지 지원)<br>
                방법 2) 아래 <b>[➕ Posty에서 새 유튜브 채널 추가하기]</b> 후 <b>[🔄 채널 목록 새로고침]</b>
              </div>
            </div>
            <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn pri sm">🔑 Google 계정으로 직접 유튜브 연결 →</a>
          </div>
        </div>
        """
    )

    body = f"""
    {status_banner}
    <div class="card">
      <div class="row" style="justify-content:space-between;margin-bottom:8px">
        <div>
          <b style="font-size:16px">📡 Posty (`posty.hu` · Claude Code 플러그인) 연결된 유튜브 채널 목록</b>
          <div style="color:#9ca3af;font-size:12.5px;margin-top:2px">Posty 또는 Google OAuth 중 편한 방식으로 한성쇼케이스 채널을 연결해 사용할 수 있습니다.</div>
        </div>
        <div class="row" style="gap:8px">
          <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn sm">🔑 Google OAuth 직접 연결</a>
          <a href="{Y.POSTY_CHANNELS_URL}" target="_blank" rel="noopener" class="btn pri sm">➕ Posty에서 새 유튜브 채널 추가하기</a>
          <button type="button" class="btn sm" onclick="api(P+'/api/youtube/check',{{}},'reload')">🔄 채널 목록 새로고침</button>
        </div>
      </div>
      {ch_list_html}
    </div>
    """
    return page_wrap("유튜브 계정 연결 (OAuth · Posty)", body, nav="accounts", cur_ep=cur_ep)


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
        auto_msg = ""
        if got > 0 and C.get_automation_config().get("auto_plan_on_new_drive"):
            try:
                new_ep = G.create_auto_planned_episode(full_auto=False)
                auto_msg = f" → 새 회차 {new_ep.upper()} 자동 기획·대본 생성 시작"
                _log(auto_msg.strip(" → "))
            except Exception as ae:
                _log(f"자동 기획 참고: {ae}")
        res_after = D.check()
        C.write_json(DRIVE_STATE_FILE, {
            "state": "done",
            "msg": f"[{trigger}] 드라이브 새 영상 {got}개 자동 가져오기 완료!{auto_msg}",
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
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _send_html(self, html_str, code=200):
        raw = html_str.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_GET(self):
        pu = urlparse(self.path)
        path = unquote(pu.path.rstrip("/") or "/")
        qs = parse_qs(pu.query)

        if path in ("/ping", PREFIX + "/ping"):
            return self._send_json({"ok": True, "ts": time.time()})

        if path == "/":
            self.send_response(302)
            self.send_header("Location", PREFIX)
            self.end_headers()
            return
        if path == PREFIX:
            return self._send_html(render_home())
        if path == PREFIX + "/compare":
            for cmp_p in (
                C.ROOT / "episodes" / "ep01" / "compare_carbon_upgraded.html",
                C.ROOT / "episodes" / "_archive_ep02" / "compare_opus_vs_neon.html",
            ):
                if cmp_p.exists():
                    return self._send_html(cmp_p.read_text(encoding="utf-8"))
            return self._send_html("<h2>비교 파일이 없습니다.</h2>", 404)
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
        if path == PREFIX + "/api/skills":
            return self._send_json({"ok": True, **SK.summary_for_ui()})
        if path == PREFIX + "/api/automation/config":
            return self._send_json({"ok": True, "config": C.get_automation_config()})
        if path == PREFIX + "/api/stages":
            ep = (qs.get("ep") or ["ep01"])[0]
            G.ensure_episode_exists(ep)
            if not C.valid_ep(ep):
                return self._send_json({"ok": False, "error": "회차 없음"}, 404)
            return self._send_json({
                "ok": True,
                "ep": ep,
                "summary": E.summary(ep),
                "meta": G.get_meta(ep),
                "rules": R.check_episode_rules(ep),
                "stages": S.get_stages_state(ep),
                "skills": SK.summary_for_ui(),
            })

        if path.startswith(PREFIX + "/ep/"):
            rest = path[len(PREFIX + "/ep/"):].split("/")
            ep = rest[0]
            q_kw = (qs.get("kw") or [""])[0]
            q_notes = (qs.get("notes") or [""])[0]
            G.ensure_episode_exists(ep, keyword=q_kw, notes=q_notes)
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
            if len(parts) >= 2:
                G.ensure_episode_exists(parts[0])
            if len(parts) >= 2 and C.valid_ep(parts[0]):
                base = C.ep_dir(parts[0]).resolve()
                fpath = (base / "/".join(parts[1:])).resolve()
                if fpath.is_file() and (base in fpath.parents or fpath == base):
                    ctype = mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
                    fsize = fpath.stat().st_size
                    rng = self.headers.get("Range")
                    if rng and rng.startswith("bytes="):
                        try:
                            s_str, e_str = rng[6:].split("-", 1)
                            start_b = int(s_str) if s_str else 0
                            end_b = int(e_str) if e_str else (fsize - 1)
                            start_b = max(0, min(start_b, fsize - 1))
                            end_b = max(start_b, min(end_b, fsize - 1))
                            chunk_len = end_b - start_b + 1
                            with open(fpath, "rb") as fp:
                                fp.seek(start_b)
                                chunk = fp.read(chunk_len)
                            self.send_response(206)
                            self.send_header("Content-Type", ctype)
                            self.send_header("Accept-Ranges", "bytes")
                            self.send_header("Content-Range", f"bytes {start_b}-{end_b}/{fsize}")
                            self.send_header("Content-Length", str(len(chunk)))
                            self.end_headers()
                            self.wfile.write(chunk)
                            return
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, ValueError):
                            return
                    data = fpath.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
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
                full_auto = str((fields.get("full_auto") or [""])[0]).strip() in ("1", "true", "True", "yes")
                drv_files = fields.get("drive_files") or []
                saved_paths = []
                if files:
                    up_dir = C.UPLOADS
                    up_dir.mkdir(parents=True, exist_ok=True)
                    for fobj in files:
                        safe_fn = re.sub(r"[^A-Za-z0-9가-힣_.-]", "_", fobj["filename"])
                        dst = up_dir / f"{int(time.time())}_{safe_fn}"
                        dst.write_bytes(fobj["data"])
                        saved_paths.append(str(dst))
                ep = G.create_episode_from_video_and_keyword(
                    keyword=kw,
                    notes=notes,
                    uploaded_files=saved_paths,
                    selected_drive_files=drv_files,
                    full_auto=full_auto,
                )
                return self._send_json({
                    "ok": True,
                    "ep": ep,
                    "message": f"{ep.upper()} {'풀 자동화 파이프라인' if full_auto else '제목 · 썸네일 문구 3개 · 대본 생성'}을 시작했습니다."
                })

            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            data = json.loads(raw or "{}")
            if isinstance(data, dict) and data.get("ep"):
                G.ensure_episode_exists(str(data.get("ep")))

            if path == PREFIX + "/api/automation/config":
                cfg = C.save_automation_config(data if isinstance(data, dict) else {})
                R._CONN_CACHE["at"] = 0.0
                return self._send_json({"ok": True, "config": cfg, "message": "전 단계 자동화 설정을 저장했습니다."})

            if path == PREFIX + "/api/ep/auto_plan":
                full_auto = bool(data.get("full_auto", False))
                up_priv = str(data.get("auto_upload_privacy") or "")
                ep = G.create_auto_planned_episode(full_auto=full_auto, auto_upload_privacy=up_priv)
                return self._send_json({
                    "ok": True,
                    "ep": ep,
                    "message": f"AI가 새 주제를 추천해 {ep.upper()} {'풀 자동화' if full_auto else '기획·대본'} 생성을 시작했습니다."
                })

            if path in (PREFIX + "/api/drive/check", PREFIX + "/api/drive/download", PREFIX + "/api/drive/sync_now"):
                cur = C.read_json(DRIVE_STATE_FILE, {}) or {}
                if cur.get("state") == "running":
                    return self._send_json({"ok": True, "message": "이미 드라이브에서 새 영상을 가져오는 중입니다."})
                threading.Thread(target=_drive_sync_once, kwargs={"trigger": "수동 동기화"}, daemon=True).start()
                return self._send_json({"ok": True, "message": "구글 드라이브 새 영상 확인 및 자동 가져오기를 시작했습니다."})

            if path == PREFIX + "/api/ep/regenerate_with_skills":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                meta = G.get_meta(ep)
                kw = str(data.get("keyword") or meta.get("keyword") or "정육 쇼케이스").strip()
                notes = str(data.get("notes") or meta.get("notes") or "").strip()
                vids = meta.get("source_videos") or []
                if not vids:
                    drv_movs = sorted(list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")))
                    vids = [str(p) for p in drv_movs[:6]]
                meta["gen_state"] = "running"
                meta["gen_msg"] = "클로드코드 마케팅 스킬 47종(CHAIN·CLICK·TEACH·SCENE·STYLE·FACTS·INDEX) 파이프라인으로 다시 생성 중..."
                G.save_meta(ep, meta)
                threading.Thread(target=G._generate_episode_worker, args=(ep, kw, notes, vids), daemon=True).start()
                return self._send_json({
                    "ok": True,
                    "message": f"{ep.upper()} 회차를 클로드코드 마케팅 스킬 파이프라인으로 다시 생성하기 시작했습니다."
                })

            if path == PREFIX + "/api/ep/regenerate_titles":
                ep = data.get("ep") or ""
                hint = str(data.get("hint") or "").strip()
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                scored = G.regenerate_titles_with_skills(ep, angle_hint=hint)
                return self._send_json({
                    "ok": True,
                    "titles": scored,
                    "message": f"마케팅 스킬(hook-writer·CHAIN·INDEX)로 새 핵심 제목 {len(scored)}개를 생성했습니다. 원하는 제목을 골라 확정해 주세요!"
                })

            if path == PREFIX + "/api/ep/regenerate_thumbs":
                ep = data.get("ep") or ""
                hint = str(data.get("hint") or "").strip()
                unlock = bool(data.get("unlock", False))
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                variants = G.regenerate_thumbs_with_skills(ep, angle_hint=hint, force=unlock)
                return self._send_json({
                    "ok": True,
                    "thumb_variants": variants,
                    "message": "마케팅 스킬(CLICK 프레임워크)로 새 썸네일 3안(A/B/C)을 생성·렌더링했습니다."
                })

            if path == PREFIX + "/api/ep/confirm_section":
                ep = data.get("ep") or ""
                sec_idx = int(data.get("section_idx") or 0)
                val = bool(data.get("val", True))
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                md = E.read_script(ep)
                _, sec_blocks = _split_script_sections(md)
                total_secs = len(sec_blocks)
                meta = G.get_meta(ep)
                sec_cfm = meta.setdefault("section_confirms", {})
                sec_cfm[str(sec_idx)] = val
                all_secs_ok = (total_secs > 0) and all(bool(sec_cfm.get(str(i))) for i in range(total_secs))
                cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                cfm["script"] = all_secs_ok
                G.save_meta(ep, meta)
                auto_msg = ""
                all_ready = bool(cfm.get("title") and cfm.get("thumb") and cfm.get("script"))
                if all_ready:
                    E.set_status(ep, "컨펌 완료", "제목 · 썸네일 · 대본 전체 파트 컨펌 완료")
                    try:
                        G.trigger_youtube_seo_on_confirm(ep)
                        auto_msg += " · 유튜브 SEO 설명·챕터 타임라인·메타태그 자동 생성 완료"
                    except Exception:
                        pass
                    if C.get_automation_config().get("auto_edit_on_confirm", True):
                        ok_p, p_msg = S.start_pipeline(ep, 1)
                        if ok_p:
                            auto_msg += f" → {p_msg}"
                elif not all_secs_ok and E.summary(ep)["status"] == "컨펌 완료":
                    E.set_status(ep, "컨펌 대기", f"대본 파트 {sec_idx+1} 컨펌 해제됨")
                done_cnt = sum(1 for i in range(total_secs) if sec_cfm.get(str(i)))
                return self._send_json({
                    "ok": True,
                    "val": val,
                    "done_cnt": done_cnt,
                    "total_secs": total_secs,
                    "all_secs_ok": all_secs_ok,
                    "all_ready": all_ready,
                    "message": f"파트 {sec_idx+1} {'컨펌 완료!' if val else '컨펌 해제됨.'} (전체 {done_cnt}/{total_secs}개 파트 컨펌됨){auto_msg}"
                })

            if path == PREFIX + "/api/ep/confirm_part":
                ep = data.get("ep") or ""
                part = str(data.get("part") or "")
                val = bool(data.get("val", True))
                auto_edit = bool(data.get("auto_edit", False))
                if not C.valid_ep(ep) or part not in ("title", "thumb", "script"):
                    return self._send_json({"ok": False, "error": "회차 또는 단계 항목이 올바르지 않습니다."})
                meta = G.get_meta(ep)
                cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                cfm[part] = val
                if part == "script":
                    md = E.read_script(ep)
                    _, sec_blocks = _split_script_sections(md)
                    meta["section_confirms"] = {str(i): val for i in range(len(sec_blocks))}
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)

                part_ko = {"title": "제목", "thumb": "썸네일", "script": "대본 전체 파트"}[part]
                all_ready = bool(cfm.get("title") and cfm.get("thumb") and cfm.get("script"))
                if all_ready:
                    E.set_status(ep, "컨펌 완료", "제목 · 썸네일 · 대본 확정 완료")
                    msg = f"{part_ko} 확정 완료!"
                    try:
                        G.trigger_youtube_seo_on_confirm(ep)
                        msg += " 유튜브 SEO 설명·챕터 타임라인·메타태그 자동 생성 완료!"
                    except Exception:
                        pass
                    if auto_edit:
                        ok_p, p_msg = S.start_pipeline(ep, 1)
                        if ok_p:
                            msg += f" ({p_msg})"
                    return self._send_json({"ok": True, "val": val, "all_ready": True, "message": msg})
                if not val and E.summary(ep)["status"] == "컨펌 완료":
                    E.set_status(ep, "컨펌 대기", f"{part_ko} 확정 해제됨")
                return self._send_json({
                    "ok": True,
                    "val": val,
                    "all_ready": False,
                    "message": f"{part_ko} {'확정 완료!' if val else '확정 해제됨.'}"
                })

            if path == PREFIX + "/api/ep/confirm":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                auto_edit = bool(data.get("auto_edit", False))
                new_line = E.set_status(ep, "컨펌 완료", "제목·썸네일·대본 확정")
                meta = G.get_meta(ep)
                meta["confirm"] = {"title": True, "thumb": True, "script": True}
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)
                msg = f"{ep.upper()} 확정 완료"
                try:
                    G.trigger_youtube_seo_on_confirm(ep)
                    msg += " · 유튜브 SEO 설명·챕터 타임라인·메타태그 자동 생성 완료"
                except Exception:
                    pass
                if auto_edit:
                    ok_p, p_msg = S.start_pipeline(ep, 1)
                    if ok_p:
                        msg += f" → {p_msg}"
                return self._send_json({"ok": True, "status_line": new_line, "message": msg})

            if path == PREFIX + "/api/ep/generate_seo":
                ep = data.get("ep") or ""
                use_llm = bool(data.get("use_llm", True))
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                pkg = G.generate_youtube_seo_package(ep, use_llm=use_llm)
                return self._send_json({
                    "ok": True,
                    "youtube_metadata": pkg,
                    "message": f"{ep.upper()} 대본 분석 완료! SEO 설명 · 챕터 {len(pkg.get('chapters') or [])}개 · 메타태그 {len(pkg.get('tags') or [])}개가 자동 작성되었습니다."
                })

            if path == PREFIX + "/api/ep/save_seo":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                pkg = G.save_custom_youtube_seo(
                    ep,
                    description=data.get("description"),
                    tags=data.get("tags"),
                    comment=data.get("comment"),
                )
                return self._send_json({
                    "ok": True,
                    "youtube_metadata": pkg,
                    "message": f"{ep.upper()} 유튜브 SEO 설명 · 챕터 · 메타태그({len(pkg.get('tags') or [])}개)를 실시간 저장했습니다."
                })

            if path == PREFIX + "/api/ep/confirm_seo_item":
                ep = data.get("ep") or ""
                item = str(data.get("item") or "all")
                val = bool(data.get("val", True))
                if not C.valid_ep(ep) or item not in ("description", "tags", "comment", "all"):
                    return self._send_json({"ok": False, "error": "회차 또는 SEO 항목이 올바르지 않습니다."})
                if any(data.get(k) is not None for k in ("description", "tags", "comment")):
                    G.save_custom_youtube_seo(
                        ep,
                        description=data.get("description"),
                        tags=data.get("tags"),
                        comment=data.get("comment"),
                    )
                meta = G.get_meta(ep)
                scfm = meta.setdefault("seo_confirms", {"description": False, "tags": False, "comment": False})
                if item == "all":
                    for k in ("description", "tags", "comment"):
                        scfm[k] = val
                else:
                    scfm[item] = val
                G.save_meta(ep, meta)
                lbl_map = {"description": "설명란·챕터", "tags": "검색 메타태그", "comment": "고정 첫 댓글", "all": "SEO 3개 전체"}
                done_cnt = sum(1 for k in ("description", "tags", "comment") if scfm.get(k))
                return self._send_json({
                    "ok": True,
                    "seo_confirms": scfm,
                    "done_cnt": done_cnt,
                    "message": f"{lbl_map[item]} {'컨펌 완료!' if val else '컨펌 해제됨.'} (SEO {done_cnt}/3 컨펌됨)"
                })

            if path == PREFIX + "/api/ep/select_title":
                ep = data.get("ep") or ""
                new_t = str(data.get("title") or "").strip()
                if not C.valid_ep(ep) or not new_t:
                    return self._send_json({"ok": False, "error": "회차와 제목을 확인해 주세요."})
                G.update_episode_title(ep, new_t, unlock_confirm=True)
                return self._send_json({"ok": True, "message": "제목을 선택했습니다. 확인 후 [✓ 이 제목으로 확정]을 눌러 주세요."})

            if path == PREFIX + "/api/ep/select_thumb":
                ep = data.get("ep") or ""
                vid = str(data.get("variant_id") or "A").upper()
                unlock = bool(data.get("unlock", False))
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                meta = G.get_meta(ep)
                if unlock:
                    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                    cfm["thumb"] = False
                if G.is_thumb_locked(ep, meta):
                    return self._send_json({"ok": False, "error": "이미 확정된 썸네일입니다. 먼저 [🔒 썸네일 확정됨] 버튼을 눌러 잠금을 해제해 주세요."})
                meta["chosen_thumb"] = vid
                G.save_meta(ep, meta)
                ed = C.ep_dir(ep)
                src_v = ed / f"thumbnail_{vid}.jpg"
                if not src_v.exists():
                    G.render_all_thumb_variants(ep, force_unlock=True)
                if src_v.exists():
                    shutil.copy2(str(src_v), str(ed / "thumbnail.jpg"))
                return self._send_json({"ok": True, "message": f"{vid}안으로 선택했습니다."})

            if path == PREFIX + "/api/ep/rerender_thumb":
                ep = data.get("ep") or ""
                unlock = bool(data.get("unlock", False))
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                meta = G.get_meta(ep)
                if unlock:
                    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                    cfm["thumb"] = False
                if G.is_thumb_locked(ep, meta):
                    return self._send_json({"ok": False, "error": "확정된 썸네일(thumbnail.jpg)은 잠겨 있어 다시 그리기로 덮어쓸 수 없습니다."})
                vid = str(data.get("variant_id") or "A").upper()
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
                return self._send_json({"ok": True, "message": f"{vid}안 썸네일 문구를 반영했습니다."})

            if path == PREFIX + "/api/ep/partial_fix":
                ep = data.get("ep") or ""
                sec_idx = int(data.get("section_idx") or 0)
                inst = str(data.get("instruction") or "").strip()
                direct_txt = str(data.get("direct_text") or "").strip()
                if not C.valid_ep(ep) or (not inst and not direct_txt):
                    return self._send_json({"ok": False, "error": "수정할 내용을 입력해 주세요."})
                G.partial_rewrite_section(ep, sec_idx, inst, direct_text=direct_txt)
                return self._send_json({"ok": True, "message": "문단을 수정했습니다."})

            if path == PREFIX + "/api/ep/export_desktop":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                dst_html, dst_md = G.export_final_bundle_to_desktop(ep, open_browser=True)
                return self._send_json({
                    "ok": True,
                    "message": f"바탕화면 내보내기 완료: {dst_html.name}, {dst_md.name}"
                })

            if path == PREFIX + "/api/ep/approve_paid_tts":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                meta = G.get_meta(ep)
                meta["allow_paid_tts"] = bool(data.get("allow", True))
                G.save_meta(ep, meta)
                return self._send_json({"ok": True, "message": "HeyGen 유료 음성 모델 사용이 승인되었습니다."})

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
                auto_up = data.get("auto_upload", None)
                up_priv = str(data.get("upload_privacy") or "")
                if C.valid_ep(ep):
                    meta = G.get_meta(ep)
                    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                    if cfm.get("script") and E.summary(ep)["status"] not in S.ALLOWED_RUN_STATUSES:
                        cfm["title"] = True
                        cfm["thumb"] = True
                        G.save_meta(ep, meta)
                        E.set_status(ep, "컨펌 완료", "대본 컨펌 완료 → 순차 영상 제작 시작")
                ok, msg = S.start_pipeline(ep, start_num, auto_upload=auto_up, upload_privacy=up_priv)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/produce/partial_reedit":
                ep = data.get("ep") or ""
                ok, msg = S.start_partial_reedit(ep, data)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/ep/upload_youtube":
                ep = data.get("ep") or ""
                privacy = str(data.get("privacy") or "unlisted")
                title = str(data.get("title") or "")
                desc = str(data.get("description") or "")
                comm = str(data.get("comment") or "")
                tags = data.get("tags", None)
                ok, msg = Y.upload_episode_to_youtube(ep, privacy=privacy, title=title, description=desc, comment=comm, tags=tags)
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

            if path == PREFIX + "/api/youtube/check":
                R._CONN_CACHE["at"] = 0.0
                st = Y.get_account_status(force_check=True)
                ok = bool(st.get("connected"))
                return self._send_json({"ok": True, "connected": ok, "message": st.get("note") or "점검 완료"})

            if path == PREFIX + "/api/posty/select_channel":
                cid = str(data.get("channel_id") or "")
                ok, msg = Y.select_posty_channel(cid)
                R._CONN_CACHE["at"] = 0.0
                return self._send_json({"ok": ok, "message": msg if ok else "", "error": "" if ok else msg})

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


class ImmortalThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)


def main():
    C.STATE.mkdir(parents=True, exist_ok=True)
    C.LOGS.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=_drive_auto_watcher_loop, daemon=True).start()
    while True:
        try:
            srv = ImmortalThreadingHTTPServer((HOST, PORT), Handler)
            print(f"Hansung YouTube WebApp listening on http://{HOST}:{PORT}{PREFIX}", flush=True)
            srv.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            break
        except Exception:
            traceback.print_exc()
            time.sleep(0.5)


if __name__ == "__main__":
    main()
