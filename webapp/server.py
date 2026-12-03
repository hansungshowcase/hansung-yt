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
from hy import golden as GD    # noqa: E402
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
:root{
  --bg-canvas:#0B0C0F;--bg-surface:#13151B;--bg-elevated:#1A1D26;--bg-input:#0E1016;
  --bd-subtle:#222633;--bd-default:#2E3446;--bd-strong:#434B63;
  --tx-primary:#F3F4F6;--tx-secondary:#A1A8B8;--tx-muted:#737B8E;
  --accent:#D4F25A;--accent-ink:#0B0C0F;
  --ok-bg:rgba(34,197,94,.12);--ok-bd:rgba(34,197,94,.30);--ok-tx:#4ADE80;
  --warn-bg:rgba(245,158,11,.12);--warn-bd:rgba(245,158,11,.32);--warn-tx:#FCD34D;
  --dan-bg:rgba(239,68,68,.12);--dan-bd:rgba(239,68,68,.30);--dan-tx:#FCA5A5;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg-canvas);color:var(--tx-primary);font:15.5px/1.65 'Pretendard',-apple-system,'Malgun Gothic',sans-serif;padding-top:60px;padding-bottom:80px;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
::-webkit-scrollbar{width:7px;height:7px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:#2B3040;border-radius:99px}
::-webkit-scrollbar-thumb:hover{background:#3F465C}
.wrap{max-width:1280px;margin:0 auto;padding:0 24px}
.sec-anchor{scroll-margin-top:68px}

/* 모바일 상단 슬림 바 (데스크톱에서는 숨김 — 상단 잘림 원천 차단) */
header.top-mob{position:fixed;top:0;left:0;right:0;z-index:40;height:52px;background:rgba(11,12,15,.94);backdrop-filter:blur(12px);border-bottom:1px solid var(--bd-subtle);display:flex;align-items:center;justify-content:space-between;padding:0 16px}
header.top-mob .lg{font-size:16px;font-weight:800;color:var(--tx-primary);white-space:nowrap}
header.top-mob .lg span{color:var(--accent)}

/* 좌측 고정 사이드바 (데스크톱 264px 고정, 모바일 하단 바) */
nav.side{position:fixed;left:0;right:0;bottom:0;z-index:45;background:#0D0F14;border-top:1px solid var(--bd-subtle);display:flex;overflow-x:auto;padding:8px 10px;gap:6px}
nav.side::-webkit-scrollbar{display:none}
nav.side .brand,nav.side .sec-lbl,nav.side .side-ep,nav.side .side-acct,nav.side .side-create-btn{display:none}
nav.side a.nav-it{flex:1 0 auto;min-width:76px;min-height:48px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;border-radius:10px;color:var(--tx-secondary);font-weight:700;font-size:13px;background:var(--bg-surface);border:1px solid var(--bd-subtle);padding:4px 8px;white-space:nowrap}
nav.side a.nav-it .num-tag{font-size:11px;font-weight:800;color:var(--tx-muted)}
nav.side a.nav-it .sub{display:none}
nav.side a.nav-it.done{border-color:var(--ok-bd);color:#B7F4C8}
nav.side a.nav-it.done .num-tag{color:var(--ok-tx)}
nav.side a.nav-it.on{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
nav.side a.nav-it.on .num-tag{color:var(--accent-ink)}

@media(min-width:900px){
  body{padding-left:264px;padding-top:22px;padding-bottom:48px}
  header.top-mob{display:none}
  .sec-anchor{scroll-margin-top:22px}
  nav.side{top:0;bottom:0;right:auto;width:264px;flex-direction:column;justify-content:flex-start;padding:20px 14px;border-top:0;border-right:1px solid var(--bd-subtle);overflow-y:auto;overflow-x:hidden;background:#0D0F14;gap:6px}
  nav.side .brand{display:block;padding:2px 6px 14px;border-bottom:1px solid var(--bd-subtle);margin-bottom:4px}
  nav.side .brand .b-title{font-size:18.5px;font-weight:800;color:var(--tx-primary);letter-spacing:-.025em;display:block}
  nav.side .brand .b-title span{color:var(--accent)}
  nav.side .brand .b-sub{display:inline-block;margin-top:5px;font-size:12px;font-weight:700;background:var(--bg-elevated);color:var(--tx-secondary);border:1px solid var(--bd-subtle);padding:2px 9px;border-radius:99px}
  nav.side .side-create-btn{display:flex;width:100%;min-height:42px;margin:4px 0 6px;font-size:14px}
  nav.side .sec-lbl{display:block;font-size:12px;font-weight:800;color:var(--tx-muted);padding:10px 6px 3px;letter-spacing:.02em}
  nav.side a.nav-it{flex:none;width:100%;min-height:44px;flex-direction:row;justify-content:flex-start;gap:9px;padding:0 12px;font-size:14.5px;background:var(--bg-surface);border:1px solid var(--bd-subtle);transition:all .12s}
  nav.side a.nav-it:hover{background:var(--bg-elevated);border-color:var(--bd-strong);color:var(--tx-primary)}
  nav.side a.nav-it .num-tag{font-size:12px;min-width:22px;height:22px;border-radius:6px;background:var(--bg-elevated);display:inline-flex;align-items:center;justify-content:center}
  nav.side a.nav-it.done .num-tag{background:var(--ok-bg);color:var(--ok-tx)}
  nav.side a.nav-it .sub{display:inline-block;margin-left:auto;font-size:11.5px;font-weight:700;padding:2px 8px;border-radius:99px;background:var(--bg-elevated);color:var(--tx-secondary)}
  nav.side a.nav-it.done .sub{background:var(--ok-bg);color:var(--ok-tx)}
  nav.side a.nav-it.on{background:rgba(212,242,90,.12);color:var(--accent);border-color:rgba(212,242,90,.45)}
  nav.side a.nav-it.on .num-tag{background:var(--accent);color:var(--accent-ink)}
  nav.side .side-ep{display:block;margin-top:6px;padding-top:10px;border-top:1px solid var(--bd-subtle)}
  nav.side .side-ep-list{display:flex;flex-wrap:wrap;gap:6px;padding:4px}
  nav.side .side-ep-list a{min-height:36px;display:inline-flex;align-items:center;justify-content:center;font-size:13.5px;font-weight:800;padding:4px 12px;border-radius:9px;background:var(--bg-surface);color:var(--tx-secondary);border:1px solid var(--bd-subtle)}
  nav.side .side-ep-list a:hover{border-color:var(--bd-strong);color:var(--tx-primary)}
  nav.side .side-ep-list a.on{background:var(--accent);color:var(--accent-ink);border-color:var(--accent)}
  nav.side .side-acct{display:block;margin-top:auto;padding-top:12px;border-top:1px solid var(--bd-subtle)}
  .toast{left:calc(50% + 132px)!important}
}

.conn-dot{width:8px;height:8px;border-radius:99px;display:inline-block;flex-shrink:0}
.conn-dot.ok{background:#4ADE80;box-shadow:0 0 8px rgba(74,222,128,.55)}
.conn-dot.warn{background:#FCD34D}
.conn-dot.err{background:#F87171}

/* Compact Episode Header Bar */
.ep-head-bar{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;padding:6px 2px 16px;margin-bottom:4px}
.ep-head-title{font-size:21px;font-weight:800;color:var(--tx-primary);letter-spacing:-.025em;line-height:1.35;margin:0}
.ep-head-meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px;font-size:13px;color:var(--tx-secondary)}
.status-chip{display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:700;background:var(--bg-elevated);color:var(--tx-secondary);border:1px solid var(--bd-subtle);white-space:nowrap}
.status-chip.ok{background:var(--ok-bg);color:var(--ok-tx);border-color:var(--ok-bd)}
.status-chip.wait{background:var(--warn-bg);color:var(--warn-tx);border-color:var(--warn-bd)}
.status-chip.err{background:var(--dan-bg);color:var(--dan-tx);border-color:var(--dan-bd)}

.page-hd{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;padding:4px 0 14px;border-bottom:1px solid var(--bd-subtle);margin-bottom:14px}
.page-hd h1{font-size:22px;margin:0;font-weight:800;color:#fff;letter-spacing:-.02em}
.page-hd .ph-sub{color:var(--tx-secondary);font-size:14px;margin-top:3px}

/* Cards & Collapsible Step Cards */
.card{background:var(--bg-surface);border-radius:14px;padding:20px 22px;margin:12px 0;border:1px solid var(--bd-subtle)}
.srcbox{border:1px solid var(--bd-default)}
.step-num{display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:24px;padding:0 6px;border-radius:6px;background:var(--bg-elevated);border:1px solid var(--bd-default);color:var(--tx-secondary);font-size:12px;font-weight:800;font-variant-numeric:tabular-nums;flex-shrink:0}
.step-num.ok{background:var(--ok-bg);border-color:var(--ok-bd);color:var(--ok-tx)}
.step-num.cur{background:rgba(212,242,90,.14);border-color:rgba(212,242,90,.4);color:var(--accent)}
.sec-heading{font-size:17px;font-weight:800;color:var(--tx-primary);letter-spacing:-.02em;margin:0}

details.step-card{background:var(--bg-surface);border:1px solid var(--bd-subtle);border-radius:14px;margin:10px 0;overflow:hidden;transition:border-color .15s}
details.step-card:hover{border-color:var(--bd-default)}
details.step-card[open]{border-color:var(--bd-default)}
details.step-card>summary.step-sum{min-height:56px;display:flex;align-items:center;gap:12px;padding:10px 20px;cursor:pointer;list-style:none;user-select:none}
details.step-card>summary.step-sum::-webkit-details-marker{display:none}
details.step-card>summary.step-sum::after{content:'변경';margin-left:auto;font-size:12.5px;font-weight:700;color:var(--tx-secondary);padding:5px 12px;border-radius:8px;background:var(--bg-elevated);border:1px solid var(--bd-subtle);white-space:nowrap;flex-shrink:0;transition:all .12s}
details.step-card>summary.step-sum:hover::after{color:var(--tx-primary);border-color:var(--bd-strong)}
details.step-card[open]>summary.step-sum::after{content:'접기';background:transparent}
details.step-card[open]>summary.step-sum{border-bottom:1px solid var(--bd-subtle)}
details.step-card .step-body{padding:16px 20px 18px}
.sum-preview{flex:1;min-width:0;display:flex;align-items:center;gap:10px;overflow:hidden}
.sum-text{font-size:14.5px;font-weight:600;color:var(--tx-primary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sum-sub{font-size:13px;color:var(--tx-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mini-th{width:56px;height:32px;border-radius:5px;object-fit:cover;border:1px solid var(--bd-default);flex-shrink:0;background:#000}

/* Quiet Nested Details */
details.sub-drawer{background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:10px;margin:10px 0 0}
details.sub-drawer>summary{min-height:40px;display:flex;align-items:center;gap:8px;padding:6px 14px;font-weight:600;font-size:13.5px;color:var(--tx-secondary);cursor:pointer;list-style:none}
details.sub-drawer>summary::-webkit-details-marker{display:none}
details.sub-drawer>summary:hover{color:var(--tx-primary)}
details.sub-drawer>summary::after{content:'펼치기';margin-left:auto;color:var(--tx-muted);font-size:12px;font-weight:600}
details.sub-drawer[open]>summary::after{content:'닫기'}
details.sub-drawer .in{padding:4px 14px 14px}

.muted{color:var(--tx-secondary);font-size:14px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.r2{display:flex;gap:12px}.r2>*{flex:1}
@media(max-width:720px){.r2{flex-direction:column}}

/* Buttons: Calm Hierarchy, Single Primary Lime Rule */
button,.btn{display:inline-flex;align-items:center;justify-content:center;min-height:40px;font-size:14px;font-weight:700;border:1px solid var(--bd-default);border-radius:10px;padding:0 16px;background:var(--bg-elevated);color:var(--tx-primary);cursor:pointer;text-decoration:none;gap:6px;transition:all .12s;font-family:inherit;white-space:nowrap}
button:hover:not(:disabled),.btn:hover{border-color:var(--bd-strong);background:#222633}
button.pri,.btn.pri{background:var(--accent);color:var(--accent-ink);border-color:var(--accent);font-weight:800}
button.pri:hover:not(:disabled),.btn.pri:hover{background:#def774;border-color:#def774}
button.ok,.btn.ok{background:var(--ok-bg);color:var(--ok-tx);border:1px solid var(--ok-bd)}
button.ok:hover:not(:disabled),.btn.ok:hover{background:rgba(34,197,94,.20)}
button.dan,.btn.dan{background:var(--dan-bg);color:var(--dan-tx);border:1px solid var(--dan-bd)}
button.dan:hover:not(:disabled),.btn.dan:hover{background:rgba(239,68,68,.22)}
button.ghost,.btn.ghost{background:transparent;border-color:transparent;color:var(--tx-secondary);font-weight:600;padding:0 10px;min-height:32px;font-size:13px}
button.ghost:hover:not(:disabled),.btn.ghost:hover{background:var(--bg-elevated);color:var(--tx-primary);border-color:var(--bd-subtle)}
button.sm,.btn.sm{min-height:36px;font-size:13.5px;padding:0 13px;border-radius:9px}
button:disabled{opacity:.4;cursor:not-allowed}

/* Inputs & Selects (Fixed Select Clipping!) */
input,textarea,select{width:100%;min-height:42px;font-size:14.5px;background:var(--bg-input);color:var(--tx-primary);border:1px solid var(--bd-default);border-radius:10px;padding:9px 13px;margin:4px 0;font-family:inherit;transition:border-color .12s}
input:focus,textarea:focus,select:focus{outline:none;border-color:var(--accent)}
select{width:auto;min-width:184px;cursor:pointer;font-weight:700;padding:0 14px}
input[type=checkbox],input[type=radio]{width:18px;height:18px;min-height:18px;margin:0;accent-color:var(--accent);cursor:pointer}
textarea{min-height:104px;resize:vertical;line-height:1.65}

.bd{display:inline-flex;align-items:center;padding:3px 10px;border-radius:99px;font-size:12.5px;font-weight:700;background:var(--bg-elevated);color:var(--tx-secondary);border:1px solid var(--bd-subtle);white-space:nowrap}
.bd.wait{background:var(--warn-bg);color:var(--warn-tx);border-color:var(--warn-bd)}
.bd.fix{background:var(--dan-bg);color:var(--dan-tx);border-color:var(--dan-bd)}
.bd.ok{background:var(--ok-bg);color:var(--ok-tx);border-color:var(--ok-bd)}
.bd.unk{background:var(--bg-elevated);color:var(--tx-secondary)}
.steps{display:flex;gap:5px;margin:10px 0 0}.steps i{flex:1;height:6px;border-radius:99px;background:#262A36}.steps i.on{background:#4ADE80}.steps i.cur{background:var(--accent);animation:bl 1s infinite alternate}.steps i.err{background:#F87171}
@keyframes bl{from{opacity:.35}to{opacity:1}}

/* Title Candidates: Row-Click, Zero Inner Buttons */
.cand-list{display:flex;flex-direction:column;gap:6px;margin:10px 0}
.cand-item{display:flex;align-items:center;gap:12px;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:10px;padding:11px 14px;cursor:pointer;font-size:15px;transition:all .12s}
.cand-item:hover{border-color:var(--bd-strong);background:var(--bg-elevated)}
.cand-item.on{border-color:var(--accent);background:rgba(212,242,90,.07)}
.cand-radio{width:18px;height:18px;border-radius:99px;border:2px solid var(--bd-strong);display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;font-size:11px;font-weight:900}
.cand-item.on .cand-radio{border-color:var(--accent);background:var(--accent);color:var(--accent-ink)}

/* Thumbnail 3-Up Grid: Card-Click, Zero Inner Buttons */
.alt-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:10px}
@media(max-width:860px){.alt-grid{grid-template-columns:1fr}}
.thumb-opt{background:var(--bg-input);padding:12px;border-radius:12px;border:1.5px solid var(--bd-subtle);cursor:pointer;transition:all .14s}
.thumb-opt:hover{border-color:var(--bd-strong);transform:translateY(-1px)}
.thumb-opt.v-on{border-color:var(--accent);background:rgba(212,242,90,.05)}
.thumb-opt img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:#000;display:block;margin:8px 0}

/* Script Reader: Clean Cards, Left Accent Only, Minimal Controls */
.script-wrap{max-height:520px;overflow-y:auto;border:1px solid var(--bd-subtle);border-radius:12px;background:var(--bg-input);padding:10px 12px}
.sec-card{background:var(--bg-surface);border:1px solid var(--bd-subtle);border-left:3px solid var(--accent);border-radius:10px;padding:12px 15px;margin:8px 0;transition:border-color .14s;content-visibility:auto;contain-intrinsic-size:auto 200px}
.sec-card.done{border-left-color:#4ADE80}
.sec-top{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:8px;margin-bottom:8px;border-bottom:1px solid var(--bd-subtle);flex-wrap:wrap}
.sec-title{font-size:15px;font-weight:700;color:var(--tx-primary);margin:0;letter-spacing:-.015em}
.sec-cfm-pill{display:inline-flex;align-items:center;gap:4px;min-height:26px;padding:0 10px;border-radius:99px;font-size:12px;font-weight:700;cursor:pointer;border:1px solid var(--warn-bd);background:var(--warn-bg);color:var(--warn-tx);transition:all .12s}
.sec-cfm-pill.ok{background:var(--ok-bg);border-color:var(--ok-bd);color:var(--ok-tx)}
.sec-cfm-pill:hover{filter:brightness(1.12)}
.sec-edit-panel{display:none;margin-top:10px;padding:12px;background:var(--bg-input);border:1px solid var(--bd-default);border-radius:10px}
.sec-edit-tabs{display:flex;gap:6px;margin-bottom:10px}
.sec-tab{min-height:30px;padding:0 12px;font-size:12.5px;border-radius:7px;background:transparent;border:1px solid var(--bd-subtle);color:var(--tx-secondary)}
.sec-tab.on{background:var(--bg-elevated);border-color:var(--accent);color:var(--accent)}
.sec-h{display:none}
.sayp{font-size:15.5px;line-height:1.75;font-weight:400;margin:4px 0;color:#E5E8F0;white-space:pre-wrap;word-break:keep-all}
.script-wrap.xl{max-height:760px}
.script-wrap.xl .sayp{font-size:18.5px;line-height:1.85}
.script-wrap.xl .sec-title{font-size:17.5px}
.lab{display:inline-block;font-size:11.5px;font-weight:700;background:var(--bg-elevated);color:var(--tx-secondary);border-radius:6px;padding:1px 7px;margin-top:4px}
.lab.say{background:rgba(212,242,90,.15);color:var(--accent)}
.lab.scr{background:#232838;color:#9BA6BE}
.li{font-size:14px;line-height:1.65;color:#D8DCE6;padding-left:10px;border-left:2px solid var(--bd-strong);margin:5px 0}
.mdh1{font-size:19px;font-weight:800;color:var(--tx-primary);margin-bottom:6px}

/* ④ Video + Feedback Side-by-Side Studio Workspace */
.video-studio-grid{display:grid;grid-template-columns:minmax(0,1.45fr) minmax(300px,1fr);gap:18px;align-items:stretch}
@media(max-width:960px){.video-studio-grid{grid-template-columns:1fr}}
.vplayer{width:100%;aspect-ratio:16/9;max-height:52vh;object-fit:contain;background:#000;border-radius:10px;display:block;border:1px solid var(--bd-subtle)}
.feedback-pane{display:flex;flex-direction:column;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:12px;padding:15px}
.feedback-pane textarea{flex:1;min-height:115px;margin:8px 0 10px;font-size:14.5px;background:var(--bg-surface)}

/* ⑤ SEO & Upload Clean Grid */
.seo-grid{display:grid;grid-template-columns:1.35fr 1fr;gap:16px;align-items:stretch;margin-top:12px}
@media(max-width:860px){.seo-grid{grid-template-columns:1fr}}
.seo-col{display:flex;flex-direction:column;gap:12px}
.seo-field{display:flex;flex-direction:column;flex:1;background:var(--bg-surface);border:1px solid var(--bd-subtle);border-left:3px solid var(--warn-tx);border-radius:10px;padding:12px 14px;transition:border-color .14s}
.seo-field.done{border-left-color:#4ADE80}
.seo-field textarea{flex:1;margin:8px 0 0;font-size:14px}
.field-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.field-lbl{font-size:13.5px;font-weight:700;color:var(--tx-primary)}
.upload-bar{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-top:16px;padding-top:16px;border-top:1px solid var(--bd-subtle)}
button.btn-unready{background:var(--warn-bg);color:var(--warn-tx);border:1px solid var(--warn-bd);font-weight:700}
button.btn-unready:hover:not(:disabled){background:rgba(245,158,11,.20);border-color:#FCD34D}
.cfm-modal-bg{position:fixed;inset:0;z-index:120;background:rgba(0,0,0,.72);backdrop-filter:blur(4px);display:none;align-items:center;justify-content:center;padding:20px}
.cfm-modal{width:100%;max-width:440px;background:var(--bg-surface);border:1.5px solid var(--warn-bd);border-radius:16px;padding:22px 24px;box-shadow:0 24px 60px rgba(0,0,0,.75)}
.cfm-modal h3{margin:0 0 8px;font-size:18px;font-weight:800;color:var(--warn-tx)}
.cfm-modal ul{margin:12px 0 16px;padding:12px 16px 12px 32px;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:10px;color:var(--tx-primary);font-size:15px;font-weight:700;line-height:1.75}

/* Drive Picker Drawer */
.drv-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;max-height:340px;overflow:auto;padding:10px;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:12px;margin:8px 0}
.drv-card{display:flex;flex-direction:column;gap:6px;font-size:13.5px;background:var(--bg-surface);padding:8px;border-radius:10px;border:1.5px solid var(--bd-subtle);cursor:pointer}
.drv-card.on{border-color:var(--accent);background:rgba(212,242,90,.06)}
.drv-card img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px;background:#0a0b0e}

.toast{position:fixed;top:20px;left:50%;transform:translateX(-50%);background:var(--accent);color:var(--accent-ink);padding:12px 22px;border-radius:12px;font-weight:800;font-size:15px;display:none;z-index:80;box-shadow:0 10px 30px rgba(0,0,0,.6)}
.toast.err{background:#FCA5A5;color:#111}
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
  if(btn) btn.textContent=w.classList.contains('xl')?'글자 기본':'글자 크게';
}
function toggleSecEdit(idx, mode){
  var pan=document.getElementById('sec_edit_'+idx);
  if(!pan)return;
  var curMode=pan.getAttribute('data-mode')||'';
  if(pan.style.display==='block' && (!mode || curMode===mode)){
    pan.style.display='none';
    return;
  }
  var m=mode||'ai';
  pan.style.display='block';
  pan.setAttribute('data-mode', m);
  var aiBox=document.getElementById('fbbox_'+idx);
  var dirBox=document.getElementById('pfix_'+idx);
  var tAi=document.getElementById('tab_ai_'+idx);
  var tDir=document.getElementById('tab_dir_'+idx);
  if(aiBox) aiBox.style.display=(m==='ai'?'block':'none');
  if(dirBox) dirBox.style.display=(m==='dir'?'block':'none');
  if(tAi) tAi.classList.toggle('on', m==='ai');
  if(tDir) tDir.classList.toggle('on', m==='dir');
  setTimeout(function(){
    var target=document.getElementById(m==='ai'?('fbinp_'+idx):('pfix_inp_'+idx));
    if(target) target.focus();
  }, 40);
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
async function safeReload(targetUrl, immediate){
  if(!targetUrl) _saveScrollState();
  if(immediate){
    if(targetUrl) location.href=targetUrl;
    else location.reload();
    return;
  }
  for(var i=0;i<25;i++){
    try{
      var r=await fetch(P+'/ping?_='+Date.now(),{cache:'no-store'});
      if(r && r.ok){
        if(targetUrl) location.href=targetUrl;
        else location.reload();
        return;
      }
    }catch(e){}
    await new Promise(function(res){setTimeout(res, 250);});
  }
}
async function api(path, body, after){
  try{
    var r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
    var j=await r.json();
    if(!j.ok){toast(j.error||'요청 실패',true);return j;}
    if(j.message)toast(j.message,false);
    if(after==='reload')safeReload(null, true);
    else if(typeof after==='string' && after.startsWith('/'))safeReload(after, true);
    return j;
  }catch(e){
    toast('일시적 통신 지연입니다. 다시 한 번 눌러 주세요.', true);
    return null;
  }
}
function _syncProduceBtnsDom(){
  var ready = !!(window._cTitle && window._cThumb && window._cScript);
  ['btn_produce_start', 'btn_produce_top', 'btn_run_all_main'].forEach(function(bid){
    var prodBtn=document.getElementById(bid);
    if(prodBtn && !window._anyStageRunning){
      prodBtn.disabled = !ready;
      if(!ready){
        prodBtn.textContent = window._cScript ? '제목·썸네일 확정 후 제작 가능' : '제목·썸네일·대본 확정 후 제작 가능';
      } else if(window._hasFinal){
        prodBtn.textContent = '전체 다시 렌더링';
      } else {
        prodBtn.textContent = '영상 제작 시작';
      }
    }
  });
  var vStep = document.querySelector('#sec-video .step-num');
  if(vStep && !window._hasFinal && !window._anyStageRunning){
    vStep.className = 'step-num' + (ready ? ' cur' : '');
  }
}
function _syncPartConfirmDom(part, isOk){
  if(part === 'title') window._cTitle = !!isOk;
  else if(part === 'thumb'){ window._cThumb = !!isOk; window._thumbLocked = !!isOk; }
  var secId = part === 'title' ? 'sec-title' : 'sec-thumb';
  var det = document.getElementById(secId);
  if(det){
    var sn = det.querySelector('summary .step-num');
    if(sn) sn.className = 'step-num ' + (isOk ? 'ok' : 'cur');
    var chip = det.querySelector('summary .status-chip');
    if(chip){
      chip.className = 'status-chip ' + (isOk ? 'ok' : 'wait');
      chip.textContent = isOk ? '확정' : '미확정';
    }
  }
  var btn = document.getElementById(part === 'title' ? 'btn_confirm_title' : 'btn_confirm_thumb');
  if(btn){
    btn.setAttribute('data-confirmed', isOk ? '1' : '0');
    btn.className = (isOk ? 'ok' : 'pri') + ' sm';
    btn.textContent = isOk ? '✓ 확정됨 (해제)' : (part === 'title' ? '제목 확정' : '선택 썸네일 확정');
  }
  var navIt = document.getElementById(part === 'title' ? 'nav_title_it' : 'nav_thumb_it');
  var navSub = document.getElementById(part === 'title' ? 'nav_title_sub' : 'nav_thumb_sub');
  if(navIt) navIt.classList.toggle('done', !!isOk);
  if(navSub) navSub.textContent = isOk ? '확정' : '대기';
  _syncProduceBtnsDom();
  if(typeof _syncSeoAndUploadDom === 'function') _syncSeoAndUploadDom();
}
async function togglePartConfirm(btn, ep, part, autoEdit){
  var curOk = (part === 'title') ? !!window._cTitle : !!window._cThumb;
  var nextVal = !curOk;
  _syncPartConfirmDom(part, nextVal);
  var det = document.getElementById(part === 'title' ? 'sec-title' : 'sec-thumb');
  if(det && nextVal) det.open = false;
  var j = await api(P+'/api/ep/confirm_part', {ep: ep, part: part, val: nextVal, auto_edit: autoEdit}, null);
  if(!j || !j.ok){
    _syncPartConfirmDom(part, curOk);
    if(det) det.open = !curOk;
    return;
  }
  if(j.started_pipeline){
    window._prodWasRunning = true;
    safeReload(null, true);
  }
}
function _applySelectedTitleDom(title){
  var inp = document.getElementById('title_inp');
  if(inp) inp.value = title;
  var sumTxt = document.querySelector('#sec-title summary .sum-text');
  if(sumTxt) sumTxt.textContent = title;
  var headTitle = document.querySelector('.ep-head-title');
  if(headTitle) headTitle.textContent = title;
  var sb = document.getElementById('btn_save_title');
  if(sb) sb.className = 'sm';
  document.querySelectorAll('#sec-title .cand-item').forEach(function(row){
    var rt = row.getAttribute('data-title') || '';
    var isSel = (rt === title);
    row.classList.toggle('on', isSel);
    var rad = row.querySelector('.cand-radio');
    if(rad) rad.textContent = isSel ? '✓' : '';
    var lbl = row.querySelector('.cand-lbl');
    if(lbl){
      lbl.style.fontWeight = isSel ? '700' : '500';
      lbl.style.color = isSel ? 'var(--tx-primary)' : 'var(--tx-secondary)';
    }
    var chip = row.querySelector('.status-chip');
    if(isSel && !chip && !row.querySelector('.cand-sel-btn')){
      var sp = document.createElement('span');
      sp.className = 'status-chip ok';
      sp.textContent = '선택됨';
      row.appendChild(sp);
    } else if(!isSel && chip){
      chip.remove();
    }
    var sbtn = row.querySelector('.cand-sel-btn');
    if(sbtn){
      sbtn.className = 'cand-sel-btn sm ' + (isSel ? 'ok' : 'pri');
      sbtn.textContent = isSel ? '✓ 선택됨' : '이 제목 선택';
    }
  });
  if(window._cTitle) _syncPartConfirmDom('title', false);
}
function selectTitleCandidate(el, ep, title){
  _applySelectedTitleDom(title);
  api(P+'/api/ep/select_title', {ep: ep, title: title}, null);
}
function saveTitleInput(ep){
  var inp = document.getElementById('title_inp');
  var title = inp ? inp.value.trim() : '';
  if(!title){ toast('제목을 입력해 주세요.', true); return; }
  _applySelectedTitleDom(title);
  api(P+'/api/ep/select_title', {ep: ep, title: title}, null);
}
function _syncScriptConfirmDom(doneCnt, totalSecs, allSecsOk){
  var cntBd=document.getElementById('sec_cnt_bd');
  if(cntBd){
    cntBd.textContent='확정 '+doneCnt+'/'+totalSecs;
    cntBd.className='status-chip '+(allSecsOk?'ok':'wait');
  }
  var sDet=document.getElementById('sec-script');
  if(sDet){
    var sn=sDet.querySelector('summary .step-num');
    if(sn) sn.className='step-num '+(allSecsOk?'ok':'cur');
  }
  var navSc=document.getElementById('nav_script_it');
  var navScSub=document.getElementById('nav_script_sub');
  if(navSc) navSc.classList.toggle('done', !!allSecsOk);
  if(navScSub) navScSub.textContent = allSecsOk ? '확정' : '대기';
  var allBtn=document.getElementById('btn_confirm_all_script');
  if(allBtn){
    allBtn.setAttribute('data-confirmed', allSecsOk?'1':'0');
    allBtn.className=(allSecsOk?'ok':'sm');
    allBtn.textContent=allSecsOk?'✓ 전체 파트 확정됨 (해제)':'전체 파트 한 번에 확정';
  }
  window._cScript = !!allSecsOk;
  _syncProduceBtnsDom();
  if(typeof _syncSeoAndUploadDom === 'function') _syncSeoAndUploadDom();
}
async function toggleSectionConfirm(btn, ep, idx, totalSecs){
  var curOk = btn.getAttribute('data-confirmed') === '1';
  var nextVal = !curOk;
  var card = document.getElementById('sec_card_'+idx);
  var bd = document.getElementById('sec_bd_'+idx);
  btn.setAttribute('data-confirmed', nextVal ? '1' : '0');
  btn.className = (nextVal ? 'ok' : 'pri') + ' sm';
  btn.textContent = nextVal ? '✓ 컨펌됨 (해제)' : '✓ 이 파트 컨펌';
  if(card) card.classList.toggle('done', nextVal);
  if(bd){
    bd.className = 'status-chip ' + (nextVal ? 'ok' : 'wait');
    bd.textContent = nextVal ? '✓ 컨펌 완료' : ('파트 '+(idx+1)+'/'+totalSecs);
  }
  var allBtns = document.querySelectorAll('[id^="btn_sec_cfm_"]');
  var domDone = 0;
  allBtns.forEach(function(b){ if(b.getAttribute('data-confirmed')==='1') domDone++; });
  _syncScriptConfirmDom(domDone, totalSecs, totalSecs>0 && domDone===totalSecs);

  var j = await api(P+'/api/ep/confirm_section', {ep:ep, section_idx:idx, val:nextVal}, null);
  if(!j || !j.ok){
    btn.setAttribute('data-confirmed', curOk ? '1' : '0');
    btn.className = (curOk ? 'ok' : 'pri') + ' sm';
    btn.textContent = curOk ? '✓ 컨펌됨 (해제)' : '✓ 이 파트 컨펌';
    if(card) card.classList.toggle('done', curOk);
    if(bd){
      bd.className = 'status-chip ' + (curOk ? 'ok' : 'wait');
      bd.textContent = curOk ? '✓ 컨펌 완료' : ('파트 '+(idx+1)+'/'+totalSecs);
    }
    return;
  }
  if(typeof j.done_cnt === 'number'){
    _syncScriptConfirmDom(j.done_cnt, j.total_secs||totalSecs, !!j.all_secs_ok);
  }
  if(j.started_pipeline){
    window._prodWasRunning = true;
    safeReload(null, true);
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
    b.textContent = nextVal ? '✓ 컨펌됨 (해제)' : '✓ 이 파트 컨펌';
    var card = document.getElementById('sec_card_'+i);
    var bd = document.getElementById('sec_bd_'+i);
    if(card) card.classList.toggle('done', nextVal);
    if(bd){
      bd.className = 'status-chip ' + (nextVal ? 'ok' : 'wait');
      bd.textContent = nextVal ? '✓ 컨펌 완료' : ('파트 '+(i+1)+'/'+totalSecs);
    }
  });
  _syncScriptConfirmDom(nextVal ? totalSecs : 0, totalSecs, nextVal);
  var j = await api(P+'/api/ep/confirm_part', {ep:ep, part:'script', val:nextVal, auto_edit:autoEdit}, null);
  if(!j || !j.ok){ safeReload(); return; }
  if(j.started_pipeline){
    window._prodWasRunning = true;
    safeReload(null, true);
  }
}
function selectThumbVariant(ep, vid){
  var doUnlock = false;
  if(window._thumbLocked){
    if(!confirm('현재 확정(잠금)된 썸네일이 있습니다. 잠금을 해제하고 '+vid+'안으로 변경할까요?')) return;
    doUnlock = true;
    _syncPartConfirmDom('thumb', false);
  }
  var vmap = window._thumbVarsMap || {};
  var info = vmap[vid];
  if(info){
    document.querySelectorAll('#sec-thumb .thumb-opt').forEach(function(card){
      var cv = card.getAttribute('data-vid') || '';
      var on = (cv === vid);
      card.classList.toggle('v-on', on);
      var bEl = card.querySelector('.th-vid-lbl');
      if(bEl) bEl.style.color = on ? 'var(--accent)' : 'var(--tx-primary)';
      var stEl = card.querySelector('.th-sel-badge');
      if(stEl){
        stEl.className = on ? 'th-sel-badge status-chip ok' : 'th-sel-badge';
        stEl.style.fontSize = on ? '' : '12px';
        stEl.style.color = on ? '' : 'var(--tx-muted)';
        stEl.textContent = on ? '선택됨' : '클릭해 선택';
      }
      var sbEl = card.querySelector('.th-sel-btn');
      if(sbEl){
        sbEl.className = 'th-sel-btn sm ' + (on ? 'ok' : 'pri');
        sbEl.textContent = on ? '✓ 선택됨' : '이 문구 선택';
      }
    });
    var mini = document.querySelector('#sec-thumb summary .mini-th');
    if(mini && info.url) mini.src = info.url;
    var sumTxt = document.querySelector('#sec-thumb summary .sum-text');
    if(sumTxt) sumTxt.textContent = vid + '안';
    var sumSub = document.querySelector('#sec-thumb summary .sum-sub');
    if(sumSub) sumSub.textContent = ((info.line1||'') + ' ' + (info.line2||'')).trim();
    var vp = document.getElementById('prod_vplayer');
    if(vp && info.url) vp.poster = info.url;
    var edSum = document.getElementById('th_edit_sum');
    if(edSum) edSum.textContent = '선택한 ' + vid + '안 문구 직접 수정';
    var rBtn = document.getElementById('btn_rerender_thumb');
    if(rBtn) rBtn.setAttribute('data-vid', vid);
    var fMap = {th_qw: info.quote_white, th_qg: info.quote_green, th_l1: info.line1, th_l2: info.line2, th_lbl: info.label, th_col: info.line2_color};
    Object.keys(fMap).forEach(function(fid){
      var el = document.getElementById(fid);
      if(el && fMap[fid] !== undefined) el.value = fMap[fid];
    });
  }
  api(P+'/api/ep/select_thumb', {ep:ep, variant_id:vid, unlock:doUnlock}, info ? null : 'reload');
}
function rerenderThumbVariant(ep, vid){
  var rBtn = document.getElementById('btn_rerender_thumb');
  var curVid = (rBtn && rBtn.getAttribute('data-vid')) ? rBtn.getAttribute('data-vid') : vid;
  var doUnlock = false;
  if(window._thumbLocked){
    if(!confirm('현재 확정(잠금)된 썸네일입니다. 잠금을 해제하고 수정한 문구를 반영할까요?')) return;
    doUnlock = true;
  }
  toast('썸네일 다시 생성 중...');
  api(P+'/api/ep/rerender_thumb', {
    ep:ep, variant_id:curVid, unlock:doUnlock,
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
function fillPresetTopic(kw, notes){
  var kEl=document.getElementById('new_kw');
  var nEl=document.getElementById('new_notes');
  if(kEl)kEl.value=kw;
  if(nEl)nEl.value=notes||'';
  toast('추천 주제가 자동 입력되었습니다. 아래 노란 버튼을 눌러 생성하세요!');
}
window._curFolder='';
function updateSelectedCount(){
  var n=0;
  document.querySelectorAll('input[name="drv_vid"]').forEach(function(c){
    if(c.checked) n++;
    var card=c.closest && c.closest('.drv-card');
    if(card) card.classList.toggle('on', c.checked);
  });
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
var _SEO_PART_LABELS = {
  seo_desc: '설명란',
  seo_tags: '내부 태그',
  seo_comm: '고정 댓글'
};
function _getMissingUploadConfirms(){
  var m = [];
  if(!window._cTitle) m.push({label:'제목', targetId:'sec-title'});
  if(!window._cThumb) m.push({label:'썸네일', targetId:'sec-thumb'});
  if(!window._cScript) m.push({label:'대본', targetId:'sec-script'});
  if(!window._hasFinal) m.push({label:'완성 영상 (제작 미완료)', targetId:'sec-video'});
  if(!window._cSeoDesc) m.push({label:'유튜브 설명란', targetId:'seo_card_seo_desc'});
  if(!window._cSeoTags) m.push({label:'보이지 않는 내부 태그', targetId:'seo_card_seo_tags'});
  if(!window._cSeoComm) m.push({label:'고정 첫 댓글', targetId:'seo_card_seo_comm'});
  return m;
}
function _syncSeoAndUploadDom(){
  var seoDone = (window._cSeoDesc?1:0) + (window._cSeoTags?1:0) + (window._cSeoComm?1:0);
  var allSeoOk = (seoDone === 3);
  var cntBd = document.getElementById('seo_cnt_bd');
  if(cntBd){
    cntBd.textContent = '컨펌 ' + seoDone + '/3';
    cntBd.className = 'status-chip ' + (allSeoOk ? 'ok' : 'wait');
  }
  var allBtn = document.getElementById('btn_confirm_all_seo');
  if(allBtn){
    allBtn.setAttribute('data-confirmed', allSeoOk ? '1' : '0');
    allBtn.className = (allSeoOk ? 'ok' : 'pri') + ' sm';
    allBtn.textContent = allSeoOk ? '✓ SEO 전체 컨펌됨' : 'SEO 전체 컨펌';
  }
  var stepNum = document.getElementById('seo_step_num');
  if(stepNum){
    stepNum.className = 'step-num ' + ((window._alreadyPublished || allSeoOk) ? 'ok' : (window._hasFinal ? 'cur' : ''));
  }
  var navSeo = document.getElementById('nav_seo_it');
  var navSub = document.getElementById('nav_seo_sub');
  if(navSeo && !window._alreadyPublished){
    navSeo.classList.toggle('done', allSeoOk);
  }
  if(navSub && !window._alreadyPublished){
    navSub.textContent = allSeoOk ? '컨펌완료' : ('컨펌 ' + seoDone + '/3');
  }
  ['seo_desc', 'seo_tags', 'seo_comm'].forEach(function(k){
    var ok = !!(k==='seo_desc' ? window._cSeoDesc : (k==='seo_tags' ? window._cSeoTags : window._cSeoComm));
    var btn = document.getElementById('btn_seo_cfm_' + k);
    var card = document.getElementById('seo_card_' + k);
    var lbl = _SEO_PART_LABELS[k] || k;
    if(btn){
      btn.setAttribute('data-confirmed', ok ? '1' : '0');
      btn.className = 'sec-cfm-pill' + (ok ? ' ok' : '');
      btn.textContent = ok ? ('✓ ' + lbl + ' 컨펌됨') : (lbl + ' 컨펌');
    }
    if(card) card.classList.toggle('done', ok);
  });
  var missing = _getMissingUploadConfirms();
  var hint = document.getElementById('upload_ready_hint');
  if(hint){
    if(missing.length === 0){
      hint.innerHTML = "<b style='color:var(--ok-tx)'>✓ 전 항목 컨펌 완료</b> · " + (window._finalMetaSummary || '완성 영상') + " · 유튜브 일괄 업로드 준비됨";
    } else {
      var names = missing.map(function(x){ return x.label; }).join(' · ');
      hint.innerHTML = "<b style='color:var(--warn-tx)'>⚠ 미컨펌 항목: " + names + "</b> <span style='color:var(--tx-muted)'>(모두 컨펌해야 업로드 가능)</span>";
    }
  }
  var upBtn = document.getElementById('btn_yt_upload');
  if(upBtn){
    if(missing.length === 0){
      upBtn.className = 'pri';
      upBtn.textContent = window._alreadyPublished ? '유튜브 다시 업로드' : '유튜브에 바로 업로드';
    } else {
      upBtn.className = 'btn-unready';
      upBtn.textContent = '🔒 컨펌 완료 후 업로드';
    }
  }
}
async function toggleSeoConfirm(btn, ep, part){
  var curOk = btn.getAttribute('data-confirmed') === '1';
  var nextVal = !curOk;
  if(part === 'seo_desc') window._cSeoDesc = nextVal;
  else if(part === 'seo_tags') window._cSeoTags = nextVal;
  else if(part === 'seo_comm') window._cSeoComm = nextVal;
  _syncSeoAndUploadDom();
  var dEl = document.getElementById('ep_seo_desc');
  var gEl = document.getElementById('ep_seo_tags');
  var cEl = document.getElementById('ep_seo_comm');
  var j = await api(P+'/api/ep/confirm_seo', {
    ep: ep,
    part: part,
    val: nextVal,
    description: dEl ? dEl.value : null,
    tags: gEl ? gEl.value : null,
    comment: cEl ? cEl.value : null
  }, null);
  if(!j || !j.ok){
    if(part === 'seo_desc') window._cSeoDesc = curOk;
    else if(part === 'seo_tags') window._cSeoTags = curOk;
    else if(part === 'seo_comm') window._cSeoComm = curOk;
    _syncSeoAndUploadDom();
    return;
  }
  if(typeof j.embedded_count === 'number' && j.embedded_count > 0){
    var eb = document.getElementById('mp4_embed_status');
    if(eb) eb.innerHTML = '✓ <b>final.mp4 · thumbnail.jpg</b> 파일 내부 숨김 속성(메타데이터) + 유튜브 스튜디오 숨김 태그 <b>' + j.embedded_count + '개</b> 삽입 완료';
  }
}
async function toggleAllSeoConfirm(btn, ep){
  var curOk = btn.getAttribute('data-confirmed') === '1';
  var nextVal = !curOk;
  window._cSeoDesc = nextVal;
  window._cSeoTags = nextVal;
  window._cSeoComm = nextVal;
  _syncSeoAndUploadDom();
  var dEl = document.getElementById('ep_seo_desc');
  var gEl = document.getElementById('ep_seo_tags');
  var cEl = document.getElementById('ep_seo_comm');
  var j = await api(P+'/api/ep/confirm_seo', {
    ep: ep,
    part: 'all',
    val: nextVal,
    description: dEl ? dEl.value : null,
    tags: gEl ? gEl.value : null,
    comment: cEl ? cEl.value : null
  }, null);
  if(!j || !j.ok){
    window._cSeoDesc = curOk;
    window._cSeoTags = curOk;
    window._cSeoComm = curOk;
    _syncSeoAndUploadDom();
  }
}
function onSeoFieldInput(ep, part){
  var wasOk = (part==='seo_desc' ? window._cSeoDesc : (part==='seo_tags' ? window._cSeoTags : window._cSeoComm));
  if(!wasOk) return;
  if(part === 'seo_desc') window._cSeoDesc = false;
  else if(part === 'seo_tags') window._cSeoTags = false;
  else if(part === 'seo_comm') window._cSeoComm = false;
  _syncSeoAndUploadDom();
  window._seoDirtyTimers = window._seoDirtyTimers || {};
  clearTimeout(window._seoDirtyTimers[part]);
  window._seoDirtyTimers[part] = setTimeout(function(){
    fetch(P+'/api/ep/confirm_seo', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ep: ep, part: part, val: false, silent: true})
    }).catch(function(){});
  }, 400);
}
function showMissingConfirmModal(missingItems){
  window._lastMissingTarget = missingItems.length ? missingItems[0].targetId : '';
  var names = missingItems.map(function(x){ return x.label; });
  toast('컨펌 안 된 항목이 있습니다: ' + names.join(', '), true);
  var modal = document.getElementById('cfm_alert_modal');
  var listEl = document.getElementById('cfm_alert_list');
  if(modal && listEl){
    listEl.innerHTML = '';
    missingItems.forEach(function(it){
      var li = document.createElement('li');
      li.textContent = it.label + ' — 컨펌 안 됨';
      listEl.appendChild(li);
    });
    modal.style.display = 'flex';
  } else {
    alert('다음 항목이 컨펌되어 있지 않습니다:\\n\\n• ' + names.join('\\n• ') + '\\n\\n모두 컨펌한 뒤 업로드해 주세요.');
  }
}
function closeMissingConfirmModal(goToTarget){
  var modal = document.getElementById('cfm_alert_modal');
  if(modal) modal.style.display = 'none';
  if(goToTarget && window._lastMissingTarget){
    var el = document.getElementById(window._lastMissingTarget);
    if(el){
      if(el.tagName === 'DETAILS') el.open = true;
      var parDet = el.closest && el.closest('details.step-card');
      if(parDet) parDet.open = true;
      el.scrollIntoView({behavior:'smooth', block:'center'});
    }
  }
}
async function publishToYoutube(ep){
  var missing = _getMissingUploadConfirms();
  if(missing.length > 0){
    showMissingConfirmModal(missing);
    return;
  }
  var privEl=document.getElementById('yt_priv_'+ep);
  var priv=privEl?privEl.value:'unlisted';
  var privKo={'unlisted':'검수용 일부공개','private':'나만 보기(비공개)','public':'전체 공개'}[priv]||priv;
  var tEl=document.getElementById('yt_title_'+ep)||document.getElementById('title_inp');
  var dEl=document.getElementById('yt_desc_'+ep)||document.getElementById('ep_seo_desc');
  var gEl=document.getElementById('yt_tags_'+ep)||document.getElementById('ep_seo_tags');
  var cEl=document.getElementById('yt_comm_'+ep)||document.getElementById('ep_seo_comm');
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
function toggleCreateDrawer(forceOpen){
  var el=document.getElementById('create_ep_drawer');
  if(!el)return;
  var show = (typeof forceOpen === 'boolean') ? forceOpen : (el.style.display === 'none');
  el.style.display = show ? 'block' : 'none';
  if(show){
    el.querySelectorAll('img[data-src]').forEach(function(im){
      im.src = im.getAttribute('data-src');
      im.removeAttribute('data-src');
    });
    window.scrollTo({top:0, behavior:'smooth'});
    setTimeout(function(){ var kw=document.getElementById('new_kw'); if(kw) kw.focus(); }, 80);
  }
}
"""


def _fmt_dur_ko(sec_val):
    sec_i = int(round(float(sec_val or 0)))
    if sec_i <= 0:
        return ""
    m, s = divmod(sec_i, 60)
    return f"{m}분 {s:02d}초" if m > 0 else f"{s}초"


def _fmt_mtime_ko(ts_val):
    if not ts_val:
        return ""
    from datetime import datetime
    return datetime.fromtimestamp(float(ts_val)).strftime("%m/%d %H:%M")


def _is_ep_uploaded(ep):
    rec = Y.get_publish_record(ep) or {}
    if rec.get("url") or rec.get("state") == "published":
        return True
    meta = G.get_meta(ep) or {}
    yt = meta.get("youtube") or {}
    return bool(yt.get("url") or yt.get("state") == "published")


def page_wrap(title, body_html, nav="home", cur_ep="ep01", auto_poll_sec=0):
    poll_js = ""
    if auto_poll_sec > 0:
        poll_js = f"setTimeout(function(){{if(!document.activeElement||['INPUT','TEXTAREA','SELECT'].indexOf(document.activeElement.tagName)<0)safeReload();}}, {int(auto_poll_sec * 1000)});"
    eps = E.list_eps()
    working_eps = [e for e in eps if not _is_ep_uploaded(e)]
    uploaded_eps = [e for e in eps if _is_ep_uploaded(e)]

    if not cur_ep or cur_ep not in eps:
        cur_ep = working_eps[-1] if working_eps else (eps[-1] if eps else "ep01")
    cur_sum = E.summary(cur_ep) if eps else {"has_final": False}
    meta = G.get_meta(cur_ep) if eps else {}
    cfm = meta.get("confirm") or {}
    rec = Y.get_publish_record(cur_ep) if eps else {}
    st_list = S.get_stages_state(cur_ep) if eps else []
    any_run = any(x.get("state") == "running" for x in st_list)

    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    posty_ok = bool(yt_st.get("posty_connected"))
    yt_ch = yt_st.get("channel") or {}

    if working_eps:
        ep_links = "".join(
            f"<a href='{PREFIX}/ep/{esc(e)}/produce' class='{'on' if (e == cur_ep and nav != 'history') else ''}'>{esc(e.upper())}</a>"
            for e in working_eps
        )
    else:
        ep_links = "<span class='muted' style='font-size:12.5px;padding:4px 6px'>진행 중인 회차 없음</span>"

    uploaded_pills_html = ""
    if uploaded_eps:
        up_pills = "".join(
            f"<a href='{PREFIX}/ep/{esc(e)}/produce' class='{'on' if (e == cur_ep and nav != 'history') else ''}' style='border-color:var(--ok-bd);color:{'var(--accent-ink)' if (e == cur_ep and nav != 'history') else '#B7F4C8'}' title='업로드 완료 회차 보기'>✓ {esc(e.upper())}</a>"
            for e in reversed(uploaded_eps)
        )
        uploaded_pills_html = f"<div class='side-ep-list' style='margin-top:5px'>{up_pills}</div>"

    step_base = f"{PREFIX}/ep/{esc(cur_ep)}" if nav == "history" else ""

    if yt_ok:
        acct_email = yt_ch.get("account_email") or "qhdl30@gmail.com"
        side_acct_box = f"""
        <div class="side-acct">
          <a href="#sec-seo-upload" style="display:block;background:var(--bg-surface);border:1px solid var(--ok-bd);border-radius:12px;padding:11px 13px;color:var(--tx-primary)">
            <div class="row" style="gap:7px">
              <i class="conn-dot ok"></i>
              <b style="font-size:13.5px">{esc(yt_ch.get('title') or '쇼케이스 연구소')}</b>
            </div>
            <div style="font-size:12px;color:var(--tx-secondary);margin-top:3px">Posty · {esc(acct_email)}</div>
          </a>
        </div>
        """
    elif posty_ok:
        side_acct_box = """
        <div class="side-acct">
          <a href="#sec-seo-upload" style="display:block;background:var(--warn-bg);border:1px solid var(--warn-bd);border-radius:12px;padding:11px 13px;color:var(--warn-tx)">
            <div class="row" style="gap:7px"><i class="conn-dot warn"></i><b style="font-size:13.5px">채널 선택 필요</b></div>
            <div style="font-size:12px;margin-top:3px">클릭해 업로드 채널을 지정하세요</div>
          </a>
        </div>
        """
    else:
        side_acct_box = """
        <div class="side-acct">
          <a href="#sec-seo-upload" style="display:block;background:var(--dan-bg);border:1px solid var(--dan-bd);border-radius:12px;padding:11px 13px;color:var(--dan-tx)">
            <div class="row" style="gap:7px"><i class="conn-dot err"></i><b style="font-size:13.5px">유튜브 미연결</b></div>
            <div style="font-size:12px;margin-top:3px">클릭해 Posty/Google 연결</div>
          </a>
        </div>
        """

    vid_sub = "제작중" if any_run else ("완성" if cur_sum.get("has_final") else "대기")
    seo_done_nav = sum([bool(cfm.get("seo_desc")), bool(cfm.get("seo_tags")), bool(cfm.get("seo_comm"))])
    seo_sub_nav = "완료" if rec.get("url") else ("컨펌완료" if seo_done_nav == 3 else f"컨펌 {seo_done_nav}/3")
    seo_cls_nav = "done" if (rec.get("url") or seo_done_nav == 3) else ""

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · 한성쇼케이스 유튜브</title>
<style>{CSS}</style>
</head><body>
<header class="top-mob">
  <a href="{PREFIX}" class="lg">한성<span>스튜디오</span></a>
  <button type="button" class="sm pri" onclick="toggleCreateDrawer()">+ 새 영상</button>
</header>
<nav class="side" aria-label="스튜디오 사이드바">
  <div class="brand">
    <a href="{PREFIX}" class="b-title">한성<span>쇼케이스</span> 유튜브</a>
    <span class="b-sub">통합 제작 스튜디오</span>
  </div>
  <button type="button" class="pri side-create-btn" onclick="toggleCreateDrawer()">+ 새 영상 만들기</button>

  <div class="side-ep">
    <div class="sec-lbl" style="padding-top:0">작업 회차 선택</div>
    <div class="side-ep-list">{ep_links}</div>
  </div>

  <div class="sec-lbl">{esc(cur_ep.upper())} 작업 순서 (한 화면)</div>
  <a href="{step_base}#sec-title" id="nav_title_it" class="nav-it {'done' if cfm.get('title') else ''}">
    <span class="num-tag">01</span><span>제목</span><span id="nav_title_sub" class="sub">{'확정' if cfm.get('title') else '대기'}</span>
  </a>
  <a href="{step_base}#sec-thumb" id="nav_thumb_it" class="nav-it {'done' if cfm.get('thumb') else ''}">
    <span class="num-tag">02</span><span>썸네일</span><span id="nav_thumb_sub" class="sub">{'확정' if cfm.get('thumb') else '대기'}</span>
  </a>
  <a href="{step_base}#sec-script" id="nav_script_it" class="nav-it {'done' if cfm.get('script') else ''}">
    <span class="num-tag">03</span><span>대본</span><span id="nav_script_sub" class="sub">{'확정' if cfm.get('script') else '대기'}</span>
  </a>
  <a href="{step_base}#sec-video" class="nav-it {'on' if any_run else ('done' if cur_sum.get('has_final') else '')}">
    <span class="num-tag">04</span><span>완성 영상 · 수정</span><span class="sub">{vid_sub}</span>
  </a>
  <a href="{step_base}#sec-seo-upload" id="nav_seo_it" class="nav-it {seo_cls_nav}">
    <span class="num-tag">05</span><span>SEO · 업로드</span><span id="nav_seo_sub" class="sub">{seo_sub_nav}</span>
  </a>

  <div class="side-ep" style="margin-top:8px">
    <div class="sec-lbl" style="padding-top:0">업로드 내역</div>
    <a href="{PREFIX}/history" class="nav-it {'on' if nav == 'history' else ('done' if uploaded_eps else '')}">
      <span class="num-tag">✓</span><span>업로드 내역</span><span class="sub">{len(uploaded_eps)}건</span>
    </a>
    {uploaded_pills_html}
  </div>

  {side_acct_box}
</nav>
<div id="toast" class="toast"></div>
<div id="cfm_alert_modal" class="cfm-modal-bg" onclick="if(event.target===this)closeMissingConfirmModal(false)">
  <div class="cfm-modal" role="alertdialog" aria-modal="true">
    <h3>⚠️ 컨펌되지 않은 항목이 있습니다</h3>
    <div class="muted" style="font-size:14px">아래 항목을 모두 컨펌하셔야 유튜브 업로드가 진행됩니다.</div>
    <ul id="cfm_alert_list"></ul>
    <div class="row" style="justify-content:flex-end;gap:8px">
      <button type="button" class="sm" onclick="closeMissingConfirmModal(false)">닫기</button>
      <button type="button" class="pri sm" onclick="closeMissingConfirmModal(true)">미컨펌 항목 확인하러 가기</button>
    </div>
  </div>
</div>
<div class="wrap">{body_html}</div>
<script>var P='{PREFIX}';{JS}{poll_js}</script>
</body></html>"""


# ---------------- 공통: 드라이브 수집 영상 목록 ----------------

_DRV_VIDS_CACHE = {"at": 0.0, "data": None}
_BLANK_GIF = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


def _list_drive_source_videos():
    """source/drive_*/ 에 내려받은 영상들을 최신 폴더 순으로 정렬해 반환 (30초 메모리 캐시)."""
    now = time.time()
    if _DRV_VIDS_CACHE["data"] is not None and (now - _DRV_VIDS_CACHE["at"]) < 30.0:
        return _DRV_VIDS_CACHE["data"]
    files = sorted(
        list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")) + list(C.SOURCE.glob("drive_*/*.mov")),
        key=lambda p: (0 if "1qP9F" in p.parent.name else 1, -p.stat().st_mtime, p.name)
    )
    seen = set()
    out = []
    thumbs_dir = C.SOURCE / "thumbs"
    existing_thumbs = {p.name for p in thumbs_dir.glob("*.jpg")} if thumbs_dir.is_dir() else set()
    for f in files:
        key = str(f).lower()
        if key in seen:
            continue
        seen.add(key)
        rel = str(f.relative_to(C.SOURCE)).replace("\\", "/")
        sz_mb = f.stat().st_size / 1e6
        th_name = f"{f.parent.name}__{f.stem}.jpg"
        has_th = th_name in existing_thumbs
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
        _DRV_VIDS_CACHE["at"] = now
        _DRV_VIDS_CACHE["data"] = raw_cat
        return raw_cat
    _DRV_VIDS_CACHE["at"] = now
    _DRV_VIDS_CACHE["data"] = out
    return out


def _render_create_form_card(preselect_rel="", eager_thumbs=False):
    """영상 선택 + 키워드 + 간략한 내용 → 제목·썸네일 문구 3개·대본 생성 폼."""
    src_vids = _list_drive_source_videos()
    cnt_1qp = sum(1 for v in src_vids if "1qP9F" in str(v.get("folder") or ""))
    cnt_10u = sum(1 for v in src_vids if "10uD6" in str(v.get("folder") or ""))
    init_checked_cnt = 0
    drv_cards = []
    for i, v in enumerate(src_vids):
        is_chk = (v["rel"] == preselect_rel) if preselect_rel else False
        if is_chk:
            init_checked_cnt += 1
        if v["thumb"]:
            th_box = (
                f"<img src='{v['thumb']}' alt='{esc(v['name'])}' loading='lazy' decoding='async'>"
                if eager_thumbs
                else f"<img src='{_BLANK_GIF}' data-src='{v['thumb']}' alt='{esc(v['name'])}' decoding='async'>"
            )
        else:
            th_box = "<div style='aspect-ratio:16/9;background:#101218;border-radius:7px;display:flex;align-items:center;justify-content:center' class='muted'>🎬 영상</div>"
        drv_cards.append(f"""
        <label class="drv-card {'on' if is_chk else ''}" data-folder="{esc(v['folder'], True)}">
          {th_box}
          <div class="row" style="justify-content:space-between;gap:6px">
            <input type="checkbox" name="drv_vid" value="{esc(v['rel'], True)}" data-folder="{esc(v['folder'], True)}" {"checked" if is_chk else ""} onchange="updateSelectedCount()">
            <b style="font-size:15.5px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{esc(v['name'], True)}">{esc(v['name'])}</b>
            <a href="{PREFIX}/source_media/{esc(v['rel'])}" target="_blank" onclick="event.stopPropagation()" style="font-size:14px">▶보기</a>
          </div>
        </label>
        """)

    drv_grid_html = "".join(drv_cards) or "<div class='muted' style='padding:12px'>보관된 현장 영상이 없습니다.</div>"
    acfg = C.get_automation_config()
    return f"""
    <div id="create_ep_drawer" style="display:{{DRAWER_DISPLAY}};margin-bottom:22px;padding-bottom:18px;border-bottom:2px dashed #323846">
      <div class="page-hd" style="margin-bottom:10px">
        <div>
          <h1>✨ 새 영상 만들기</h1>
          <div class="ph-sub">주제와 사용할 현장 영상을 고르면 제목 후보 5개 · 썸네일 3안 · 대본을 한 번에 생성합니다.</div>
        </div>
        <div class="row" style="gap:8px">
          <button type="button" class="pri sm" onclick="toast('AI가 새 주제를 추천해 기획·대본 생성을 시작합니다...');api(P+'/api/ep/auto_plan',{{full_auto:document.getElementById('auto_full_btn_chk').checked}},null).then(function(j){{if(j&&j.ok&&j.ep)location.href=P+'/ep/'+j.ep;}})">🤖 AI 추천 주제로 바로 생성</button>
          <button type="button" class="sm" onclick="toggleCreateDrawer(false)">✕ 닫기</button>
        </div>
      </div>

      <div class="card srcbox">
        <form onsubmit="createEpisodeForm(event)">
          <div class="r2">
            <div>
              <label style="font-weight:900;font-size:18px;color:#D4F25A">① 영상 주제 (키워드)</label>
              <input type="text" id="new_kw" placeholder="예: 정육평대 쇼케이스 구매 체크리스트" required>
            </div>
            <div>
              <label style="font-weight:900;font-size:18px;color:#D4F25A">② 다룰 내용 메모 (선택)</label>
              <input type="text" id="new_notes" placeholder="예: 직냉식·간냉식 차이, 기성 규격, 열선 유리, A/S 확인 기준">
            </div>
          </div>

          <div style="margin-top:14px;padding-top:14px;border-top:1px solid #282c36">
            <div class="row" style="justify-content:space-between">
              <label style="font-weight:900;font-size:18px;color:#D4F25A">
                ③ 현장 원본 영상 선택 (<span id="sel_vid_cnt">{init_checked_cnt}</span>개 선택됨)
              </label>
              <div class="row">
                <button type="button" class="sm flt-btn pri" style="min-height:38px;font-size:14.5px;padding:0 14px" data-f="" onclick="filterDriveCards('')">전체 ({len(src_vids)})</button>
                <button type="button" class="sm flt-btn" style="min-height:38px;font-size:14.5px;padding:0 14px" data-f="drive_1qP9F" onclick="filterDriveCards('drive_1qP9F')">정육쇼케이스 ({cnt_1qp})</button>
                <button type="button" class="sm flt-btn" style="min-height:38px;font-size:14.5px;padding:0 14px" data-f="drive_10uD6" onclick="filterDriveCards('drive_10uD6')">정육평대 ({cnt_10u})</button>
                <button type="button" class="sm" style="min-height:38px;font-size:14.5px;padding:0 14px" onclick="selectFolderVids(null, true)">전체 선택</button>
                <button type="button" class="sm" style="min-height:38px;font-size:14.5px;padding:0 14px" onclick="selectFolderVids('', false)">선택 해제</button>
              </div>
            </div>
            <div class="drv-grid" style="margin-top:10px;max-height:320px">{drv_grid_html}</div>
          </div>

          <div class="row" style="margin-top:16px;justify-content:space-between">
            <div class="row" style="gap:12px">
              <input type="file" id="new_files" accept="video/*" multiple style="display:none">
              <button type="button" class="sm" style="min-height:44px;font-size:15px" onclick="document.getElementById('new_files').click()">+ 내 컴퓨터 영상 추가</button>
              <label class="row" style="gap:7px;cursor:pointer;font-size:15px;color:#cfd4df;font-weight:700">
                <input type="checkbox" id="new_full_auto">
                <span>생성 후 컨펌·편집·업로드까지 자동 실행</span>
              </label>
            </div>
            <button type="submit" id="btn_create_ep" class="pri" style="min-height:56px;font-size:18.5px;padding:0 28px">✨ 제목 · 썸네일 · 대본 만들기 →</button>
          </div>
        </form>
      </div>

      <details>
        <summary style="font-size:15.5px;min-height:48px">⚙ 자동 실행 세부 설정 열기 (선택)</summary>
        <div class="in">
          <div class="row" style="gap:16px;font-size:15px;color:#dce1ec;padding-top:6px">
            <label class="row" style="gap:6px;cursor:pointer">
              <input type="checkbox" {"checked" if acfg.get("auto_plan_on_new_drive") else ""} onchange="api(P+'/api/automation/config',{{auto_plan_on_new_drive:this.checked}},null)">
              <span>구글 드라이브 새 영상 감지 시 자동 기획</span>
            </label>
            <label class="row" style="gap:6px;cursor:pointer">
              <input type="checkbox" {"checked" if acfg.get("auto_edit_on_confirm") else ""} onchange="api(P+'/api/automation/config',{{auto_edit_on_confirm:this.checked}},null)">
              <span>제목·썸네일·대본 확정 시 자동 영상 제작</span>
            </label>
            <label class="row" style="gap:6px;cursor:pointer">
              <input type="checkbox" {"checked" if acfg.get("allow_paid_tts_default") else ""} onchange="api(P+'/api/automation/config',{{allow_paid_tts_default:this.checked}},null)">
              <span>HeyGen 유료 음성 자동 사용 승인</span>
            </label>
            <label class="row" style="gap:6px;cursor:pointer">
              <input type="checkbox" {"checked" if acfg.get("auto_upload_on_produce") else ""} onchange="api(P+'/api/automation/config',{{auto_upload_on_produce:this.checked}},null)">
              <span>영상 완성 시 유튜브 자동 업로드</span>
            </label>
            <select style="width:150px;min-height:38px;font-size:14.5px;margin:0;padding:4px 8px" onchange="api(P+'/api/automation/config',{{auto_upload_privacy:this.value}},null)">
              <option value="unlisted" {"selected" if acfg.get("auto_upload_privacy")=="unlisted" else ""}>일부공개(권장)</option>
              <option value="private" {"selected" if acfg.get("auto_upload_privacy")=="private" else ""}>비공개</option>
              <option value="public" {"selected" if acfg.get("auto_upload_privacy")=="public" else ""}>전체 공개</option>
            </select>
            <label class="row" style="gap:6px;cursor:pointer;color:#D4F25A;font-weight:700">
              <input type="checkbox" id="auto_full_btn_chk">
              <span>AI 추천 주제 생성 시 풀 자동 실행</span>
            </label>
          </div>
        </div>
      </details>
    </div>
    """


# ---------------- 단일 원페이지 통합 워크플로우 (① 제목 → ② 썸네일 → ③ 대본 → ④ 완성 영상 → ⑤ SEO·업로드) ----------------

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


def _img_src_or_data_uri(ep, filename, ts_now=None):
    p = C.ep_dir(ep) / filename
    if os.environ.get("VERCEL"):
        import base64
        if not p.exists():
            p = C.ep_dir(ep) / "thumbnail.jpg"
        if p.exists() and p.stat().st_size < 600_000:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    ver = (p.stat().st_mtime_ns // 1_000_000) if p.exists() else (ts_now or 0)
    return f"{PREFIX}/media/{esc(ep)}/{esc(filename)}?v={ver}"


def _extract_section_dialogue_text(blk):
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


def _render_posty_and_upload_panel(ep, s, yt_meta):
    """하단 ⑤번 카드 안에 통합되는 Posty/OAuth 실시간 연결 상태 + 원클릭 유튜브 업로드 영역."""
    yt_st = Y.get_account_status(force_check=False)
    yt_ok = bool(yt_st.get("connected"))
    yt_ch = yt_st.get("channel") or {}
    posty_ok = bool(yt_st.get("posty_connected"))
    p_channels = yt_st.get("posty_channels") or []
    sel_id = str(yt_st.get("selected_posty_channel_id") or "")
    rec = Y.get_publish_record(ep) or {}
    cur_priv = rec.get("privacy") or C.get_automation_config().get("auto_upload_privacy") or "unlisted"
    priv_ko = {"public": "전체 공개", "unlisted": "일부공개", "private": "비공개"}

    ch_rows = []
    for c in p_channels:
        cid = c.get("id") or ""
        is_sel = (cid == sel_id and yt_ok)
        warn_badge = (
            '<span style="background:#5a3c11;color:#ffd591;padding:2px 8px;border-radius:6px;font-size:12.5px;margin-left:8px">⚠️ 로직남 본채널 (혼동 주의)</span>'
            if c.get("is_logicnam")
            else '<span style="background:#143d29;color:#8de3a8;padding:2px 8px;border-radius:6px;font-size:12.5px;margin-left:8px">유튜브 채널</span>'
        )
        reconn_badge = (
            '<span style="background:#631c1c;color:#ff9c9c;padding:2px 8px;border-radius:6px;font-size:12px;margin-left:6px">재연결 필요</span>'
            if c.get("needs_reconnect")
            else ""
        )
        btn_html = (
            '<span style="color:#8de3a8;font-weight:800;font-size:13.5px">✓ 업로드 채널로 선택됨</span>'
            if is_sel
            else f"""<button type="button" class="sm" style="min-height:36px;font-size:13.5px;padding:0 14px" onclick="api(P+'/api/posty/select_channel',{{channel_id:'{esc(cid)}'}},'reload')">이 채널 선택</button>"""
        )
        pic = f'<img src="{esc(c.get("thumbnail"))}" style="width:34px;height:34px;border-radius:50%;object-fit:cover">' if c.get("thumbnail") else ""
        ch_rows.append(f"""
        <div class="row" style="justify-content:space-between;padding:10px 14px;background:#161920;border:1px solid {'#1f7a4a' if is_sel else '#272b35'};border-radius:10px;margin-top:8px">
          <div class="row" style="gap:10px">
            {pic}
            <div>
              <b style="font-size:15.5px">{esc(c.get('title'))}</b> <span style="color:#9ca3af;font-size:13.5px">{esc(c.get('custom_url'))}</span>
              {warn_badge}{reconn_badge}
            </div>
          </div>
          <div>{btn_html}</div>
        </div>
        """)
    ch_list_html = "".join(ch_rows) if ch_rows else '<div style="color:#9ca3af;font-size:14px;padding:6px 0">현재 Posty에 연결된 유튜브 채널이 없습니다.</div>'

    if yt_ok:
        acct_email = yt_ch.get("account_email") or ""
        via_lbl = (f"Posty · {acct_email}" if acct_email else "Posty") if yt_st.get("mode") == "posty" else "Google OAuth"
        conn_box = f"""
        <details class="sub-drawer" style="margin-top:14px">
          <summary>
            <i class="conn-dot ok"></i>
            <span style="color:var(--tx-primary);font-weight:700">{esc(yt_ch.get('title'))}</span>
            <span style="color:var(--tx-muted);font-size:12.5px">{esc(yt_ch.get('custom_url') or '')} · {esc(via_lbl)}</span>
          </summary>
          <div class="in">
            <div class="row" style="justify-content:space-between;padding-top:6px">
              <span class="muted" style="font-size:13px">업로드 시 영상·확정 썸네일·설명란·태그·고정 댓글이 함께 반영됩니다.</span>
              <div class="row" style="gap:6px">
                <button type="button" class="sm" onclick="api(P+'/api/youtube/check',{{}},'reload')">상태 확인</button>
                <button type="button" class="dan sm" onclick="if(confirm('현재 선택된 채널 연결을 해제할까요?'))api(P+'/api/youtube/disconnect',{{}},'reload')">채널 변경 · 해제</button>
              </div>
            </div>
          </div>
        </details>
        """
    else:
        conn_box = f"""
        <div style="padding:14px 16px;background:var(--warn-bg);border:1px solid var(--warn-bd);border-radius:12px;margin-top:14px">
          <div class="row" style="justify-content:space-between;gap:10px">
            <div>
              <b style="font-size:14.5px;color:var(--warn-tx)">{'Posty 연동됨 — 업로드할 유튜브 채널을 선택해 주세요' if posty_ok else '유튜브 업로드 채널 연결이 필요합니다'}</b>
              <div class="muted" style="font-size:13px;margin-top:2px">다른 채널에 실수로 업로드되지 않도록 대상 채널을 직접 지정해 주세요.</div>
            </div>
            <div class="row" style="gap:6px">
              <a href="{PREFIX}/oauth/start" onclick="return openGoogleOAuthPopup(event)" class="btn pri sm">Google 계정 연결</a>
              <a href="{Y.POSTY_CHANNELS_URL}" target="_blank" rel="noopener" class="btn sm">Posty 채널 추가</a>
              <button type="button" class="sm" onclick="api(P+'/api/youtube/check',{{}},'reload')">새로고침</button>
            </div>
          </div>
          <div style="margin-top:8px">{ch_list_html}</div>
        </div>
        """

    pub_status_html = ""
    if rec.get("url"):
        pub_status_html = f"""
        <div class="row" style="margin-top:12px;padding:10px 14px;background:rgba(47,95,168,.16);border:1px solid rgba(96,165,250,.35);border-radius:10px;justify-content:space-between">
          <span style="color:#93C5FD;font-size:14px;font-weight:700">유튜브 업로드 완료 ({esc(priv_ko.get(cur_priv, cur_priv))})</span>
          <a href="{esc(rec['url'])}" target="_blank" class="btn ok sm">유튜브에서 보기 ↗</a>
        </div>
        """
    elif rec.get("error"):
        pub_status_html = f"<div style='margin-top:10px;color:var(--dan-tx);font-size:13.5px'>최근 업로드 오류: {esc(rec['error'])}</div>"

    missing_up = Y.get_missing_upload_confirms(ep)
    all_up_ready = (len(missing_up) == 0)
    final_meta_lbl = (
        f"{esc(ep.upper())} 완성 영상 ({_fmt_dur_ko(s.get('final_dur_sec'))} · {s['final_mb']:.1f} MB)"
        if s["has_final"]
        else f"{esc(ep.upper())} 영상 미완성"
    )
    if all_up_ready:
        hint_html = f"<b style='color:var(--ok-tx)'>✓ 전 항목 컨펌 완료</b> · {final_meta_lbl} · 유튜브 일괄 업로드 준비됨"
    else:
        hint_html = f"<b style='color:var(--warn-tx)'>⚠ 미컨펌 항목: {esc(' · '.join(missing_up))}</b> <span style='color:var(--tx-muted)'>(모두 컨펌해야 업로드 가능)</span>"

    return f"""
    {conn_box}
    {pub_status_html}
    <div class="upload-bar">
      <div id="upload_ready_hint" class="muted" style="font-size:13.5px">
        {hint_html}
      </div>
      <div class="row" style="gap:10px;flex-shrink:0">
        <select id="yt_priv_{esc(ep)}" style="min-height:44px;margin:0">
          <option value="unlisted" {"selected" if cur_priv=="unlisted" else ""}>일부공개 (권장)</option>
          <option value="private" {"selected" if cur_priv=="private" else ""}>비공개</option>
          <option value="public" {"selected" if cur_priv=="public" else ""}>전체 공개</option>
        </select>
        <button type="button" id="btn_yt_upload" class="{'pri' if all_up_ready else 'btn-unready'}" style="min-height:44px;font-size:15px;padding:0 24px" onclick="publishToYoutube('{esc(ep)}')">
          {"유튜브 다시 업로드" if (all_up_ready and rec.get("url")) else ("유튜브에 바로 업로드" if all_up_ready else "🔒 컨펌 완료 후 업로드")}
        </button>
      </div>
    </div>
    """


def render_unified_episode(ep=None, open_create=False, preselect_rel="", focus_anchor=""):
    eps = E.list_eps()
    working_eps = [e for e in eps if not _is_ep_uploaded(e)]
    show_drawer = bool(open_create or not eps)
    create_html = _render_create_form_card(preselect_rel, eager_thumbs=show_drawer).replace(
        "{DRAWER_DISPLAY}", "block" if show_drawer else "none"
    )
    if not eps:
        return page_wrap("새 영상 만들기", create_html, nav="home", cur_ep="ep01")

    if not ep or not C.valid_ep(ep) or ep not in eps:
        if working_eps:
            ep = working_eps[-1]
        else:
            return render_history(open_create=open_create, preselect_rel=preselect_rel)

    md = E.read_script(ep)
    s = E.summary(ep)
    meta = G.get_meta(ep)
    cfm = meta.get("confirm") or {"title": False, "thumb": False, "script": False}
    c_title = bool(cfm.get("title"))
    c_thumb = bool(cfm.get("thumb"))
    c_script = bool(cfm.get("script"))
    c_seo_desc = bool(cfm.get("seo_desc"))
    c_seo_tags = bool(cfm.get("seo_tags"))
    c_seo_comm = bool(cfm.get("seo_comm"))
    seo_done_cnt = sum([c_seo_desc, c_seo_tags, c_seo_comm])
    all_seo_ok = (seo_done_cnt == 3)

    gen_state = meta.get("gen_state") or "done"
    gen_running = (gen_state == "running")

    # ───────────────── ① 유튜브 제목 ─────────────────
    cands = [SK.strip_title_clutter(x) for x in (meta.get("title_candidates") or ([s["title"]] if s["title"] else [])) if str(x).strip()]
    cur_clean_title = SK.strip_title_clutter(s["title"])
    if cur_clean_title and cur_clean_title not in cands:
        cands = [cur_clean_title] + cands
    detail_map = {
        SK.strip_title_clutter(str(it.get("title") or "")): it
        for it in (meta.get("title_details") or [])
        if isinstance(it, dict) and it.get("title")
    }
    cand_rows_list = []
    for idx, c in enumerate(cands):
        is_sel = (c == cur_clean_title or c == s["title"])
        js_c = json.dumps(c, ensure_ascii=False)
        det = detail_map.get(c) or {}
        mech_lbl = str(det.get("mechanism") or SK.classify_title_hook_mechanism(c, fallback_idx=idx)).strip()
        copy_bdg = str(det.get("copy_badge") or SK.evaluate_loss_aversion_and_hook(c, keyword=meta.get("keyword") or "")["badge"]).strip()
        cand_rows_list.append(
            f"""<div class="cand-item {'on' if is_sel else ''}" data-title="{esc(c, True)}" onclick="selectTitleCandidate(this,'{esc(ep)}',{esc(js_c, True)})">
              <span class="step-num {'ok' if is_sel else ''}" style="min-width:24px;height:22px">{idx+1}</span>
              <span class="mech-chip" style="font-size:11.5px;font-weight:700;color:#ffd285;background:#241c12;border:1px solid #8a5a1e;padding:2px 8px;border-radius:99px;white-space:nowrap">{esc(copy_bdg)}</span>
              {f'<span class="mech-chip" style="font-size:11.5px;font-weight:700;color:var(--tx-muted);background:var(--bg-elevated);border:1px solid var(--bd-subtle);padding:2px 8px;border-radius:99px;white-space:nowrap">{esc(mech_lbl)}</span>' if mech_lbl else ''}
              <span class="cand-lbl" style="font-weight:{'700' if is_sel else '500'};flex:1;color:{'var(--tx-primary)' if is_sel else 'var(--tx-secondary)'}">{esc(c)}</span>
              <button type="button" class="cand-sel-btn sm {'ok' if is_sel else 'pri'}" style="min-height:32px;font-size:12.5px;padding:0 12px" onclick="event.stopPropagation();selectTitleCandidate(this.closest('.cand-item'),'{esc(ep)}',{esc(js_c, True)})">
                {'✓ 선택됨' if is_sel else '이 제목 선택'}
              </button>
            </div>"""
        )
    cand_rows = "".join(cand_rows_list)

    # ───────────────── ② 썸네일 3안 ─────────────────
    t_vars = meta.get("thumb_variants") or []
    chosen_tid = str(meta.get("chosen_thumb") or "A").upper()
    cur_tv = next((v for v in t_vars if str(v.get("id")).upper() == chosen_tid), t_vars[0] if t_vars else {
        "id": "A", "label": "박사", "quote_white": "모르고 사면 ", "quote_green": "돈 날립니다",
        "line1": f"{(meta.get('keyword') or '쇼케이스')[:7]} 구매 전", "line2": "놓치면 후회 '4가지'", "line2_color": "MINT"
    })
    ts_now = int(time.time())
    if not gen_running and t_vars and not (C.ep_dir(ep) / "thumbnail_A.jpg").exists():
        try:
            G.render_all_thumb_variants(ep)
        except Exception:
            pass
    chosen_thumb_url = _img_src_or_data_uri(ep, f"thumbnail_{chosen_tid}.jpg", ts_now)
    chosen_thumb_caption = f"{cur_tv.get('line1','')} {cur_tv.get('line2','')}".strip()

    click_angles_default = ("손실회피·돈낭비 경고 카피", "착각반박·함정폭로 카피", "계약제동·강력후킹 카피")
    var_cards = []
    thumb_vars_js_map = {}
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
        thumb_vars_js_map[vid] = {
            "url": img_url,
            "label": str(v.get("label") or "박사"),
            "quote_white": str(v.get("quote_white") or ""),
            "quote_green": str(v.get("quote_green") or ""),
            "line1": l1_txt,
            "line2": l2_txt,
            "line2_color": str(v.get("line2_color") or "MINT"),
        }
        var_cards.append(f"""
        <div class="thumb-opt {'v-on' if is_on else ''}" data-vid="{esc(vid)}" onclick="selectThumbVariant('{esc(ep)}','{esc(vid)}')">
          <div class="row" style="justify-content:space-between;align-items:flex-start;gap:6px">
            <div>
              <b class="th-vid-lbl" style="font-size:15px;color:{'var(--accent)' if is_on else 'var(--tx-primary)'}">썸네일 {idx+1} ({esc(vid)}안)</b>
              <div style="font-size:11.5px;color:#ffd285;margin-top:2px">{esc(th_bdg)} · {esc(ang_lbl)}</div>
            </div>
            <button type="button" class="th-sel-btn sm {'ok' if is_on else 'pri'}" style="min-height:30px;font-size:12px;padding:0 10px" onclick="event.stopPropagation();selectThumbVariant('{esc(ep)}','{esc(vid)}')">
              {'✓ 선택됨' if is_on else '이 문구 선택'}
            </button>
          </div>
          <img src="{img_url}" alt="썸네일 {esc(vid)}" decoding="async">
          <div style="font-size:13.5px;line-height:1.5;background:var(--bg-surface);border:1px solid var(--bd-subtle);border-radius:8px;padding:8px 10px">
            {f'<div style="color:var(--tx-secondary);font-size:12.5px">"{esc(q_txt)}"</div>' if q_txt else ''}
            <div style="font-weight:800;color:var(--ok-tx)">{esc(l1_txt)}</div>
            <div style="font-weight:800;color:var(--tx-primary)">{esc(l2_txt)}</div>
          </div>
        </div>
        """)

    # ───────────────── ③ 대본 ─────────────────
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
            f"<div style='background:rgba(212,242,90,.07);border:1px solid rgba(212,242,90,.25);border-radius:8px;padding:6px 10px;margin-bottom:8px;font-size:12.5px;color:#d8eb98'>"
            f"최근 반영 ({esc(last_fb.get('updated_at',''))}): {esc(last_fb.get('instruction',''))}</div>"
            if last_fb.get("instruction")
            else ""
        )
        sec_html_list.append(f"""
        <div class="sec-card {'done' if is_sec_ok else ''}" id="sec_card_{idx}">
          <div class="sec-top">
            <div class="row" style="gap:8px">
              <span id="sec_bd_{idx}" class="status-chip {'ok' if is_sec_ok else 'wait'}">{'✓ 컨펌 완료' if is_sec_ok else f'파트 {idx+1}/{len(sec_blocks)}'}</span>
              <h3 class="sec-title">{esc(first_ln)}</h3>
            </div>
            <div class="row" style="gap:6px">
              <button type="button" class="sm" onclick="toggleSecEdit({idx},'ai')">💬 부분 피드백 재작업</button>
              <button type="button" class="sm" onclick="toggleSecEdit({idx},'dir')">✏ 직접 수정</button>
              <button type="button" id="btn_sec_cfm_{idx}" data-confirmed="{'1' if is_sec_ok else '0'}" class="{'ok' if is_sec_ok else 'pri'} sm" onclick="toggleSectionConfirm(this,'{esc(ep)}',{idx},{len(sec_blocks)})">
                {'✓ 컨펌됨 (해제)' if is_sec_ok else '✓ 이 파트 컨펌'}
              </button>
            </div>
          </div>
          {last_fb_html}
          <div id="sec_edit_{idx}" class="sec-edit-panel" style="margin-top:0;margin-bottom:10px">
            <div class="sec-edit-tabs">
              <button type="button" id="tab_ai_{idx}" class="sec-tab on" onclick="toggleSecEdit({idx},'ai')">AI 부분 수정</button>
              <button type="button" id="tab_dir_{idx}" class="sec-tab" onclick="toggleSecEdit({idx},'dir')">직접 고치기</button>
              <button type="button" class="ghost" style="margin-left:auto" onclick="document.getElementById('sec_edit_{idx}').style.display='none'">닫기</button>
            </div>
            <div id="fbbox_{idx}">
              <div class="row" style="gap:8px">
                <input type="text" id="fbinp_{idx}" placeholder="예: 가격 차이 예시를 넣어 더 쉽게 설명해줘" style="flex:1;min-height:38px;margin:0">
                <button type="button" class="pri sm" onclick="var v=document.getElementById('fbinp_{idx}').value.trim();if(!v){{toast('수정 요청 내용을 입력해 주세요',true);return;}}this.disabled=true;this.textContent='수정 중...';toast('해당 파트만 다시 작성 중입니다...');api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},instruction:v}},'reload')">🔄 이 파트만 재작업</button>
              </div>
            </div>
            <div id="pfix_{idx}" style="display:none">
              <textarea id="pfix_inp_{idx}" style="min-height:110px;margin:0">{esc(cur_say_txt)}</textarea>
              <div class="row" style="justify-content:flex-end;margin-top:8px">
                <button type="button" class="pri sm" onclick="var v=document.getElementById('pfix_inp_{idx}').value.trim();if(!v){{toast('내용을 입력해 주세요',true);return;}}api(P+'/api/ep/partial_fix',{{ep:'{esc(ep)}',section_idx:{idx},direct_text:v,instruction:v}},'reload')">✓ 직접 수정 저장</button>
              </div>
            </div>
          </div>
          <div>{rendered_blk}</div>
        </div>
        """)

    # ───────────────── ④ 완성 영상 · 1~8단계 실시간 보드 · 구간 점프 · 핀셋 부분 재편집 (EP01 전체 기능 탑재) ─────────────────
    st_list = S.get_stages_state(ep)
    any_running = any(x["state"] == "running" for x in st_list)
    err_stage = next((x for x in st_list if x["state"] == "error"), None)
    has_err = err_stage is not None
    done_cnt = sum(1 for x in st_list if x["state"] == "done")
    running_stage = next((x for x in st_list if x["state"] == "running"), None)
    pct_overall = int(round((done_cnt + (0.5 if running_stage else 0.0)) / 8.0 * 100))
    bars = "".join(
        "<i id='pbar_%d' class='%s'></i>" % (
            x["num"],
            "on" if x["state"] == "done" else "cur" if x["state"] == "running" else "err" if x["state"] == "error" else "",
        )
        for x in st_list
    )

    acfg = C.get_automation_config()
    auto_edit_js = "true" if acfg.get("auto_edit_on_confirm", True) else "false"
    thumb_locked = G.is_thumb_locked(ep, meta)
    dur_ko = _fmt_dur_ko(s.get("final_dur_sec"))
    mt_ko = _fmt_mtime_ko(s.get("final_mtime"))
    mins_est = round(s["chars"] / 6.9 / 60, 1) if s["chars"] else 0
    dur_badge_txt = f"{s['chars']:,}자 · 완성 영상 {dur_ko}" if (s["has_final"] and dur_ko) else f"{s['chars']:,}자 · 예상 약 {mins_est}분"
    poster_file = f"thumbnail_{chosen_tid}.jpg" if (C.ep_dir(ep) / f"thumbnail_{chosen_tid}.jpg").exists() else "thumbnail.jpg"
    poster_url = _img_src_or_data_uri(ep, poster_file, ts_now)
    poster_attr = f'poster="{poster_url}"' if (s["has_thumb"] or (C.ep_dir(ep) / poster_file).exists()) else ""

    sec_cards = S.get_section_produce_cards(ep)
    ep_src_paths = [Path(p) for p in (meta.get("source_videos") or []) if p and Path(p).exists()]
    all_mov_names = sorted({
        p.name for p in (
            list(C.SOURCE.glob("drive_*/*.MOV"))
            + list(C.SOURCE.glob("drive_*/*.mp4"))
            + list(C.SOURCE.glob("drive_*/*.mov"))
            + ep_src_paths
        )
    })
    style_ov = meta.get("produce_style_overrides") or {}
    base_sub_sz = S.default_sub_style(ep)[0]
    cur_sub_sz = int(style_ov.get("sub_fontsize") or base_sub_sz)
    cur_bgm_vol = float(style_ov.get("bgm_volume") if style_ov.get("bgm_volume") is not None else 0.07)

    # 1~8단계 개별 상태 카드 & 개별/연속 실행 & 실시간 작업 로그 (EP01 원본 기능)
    st_badge_map = {
        "done": ("✓ 완료", "ok"),
        "running": ("⏳ 현재 진행 중", "wait"),
        "waiting": ("⏸ 순서 대기", "unk"),
        "not_ready": ("🔒 앞 단계 대기", "unk"),
        "error": ("⚠ 확인 필요", "err"),
    }
    stage_rows_html = []
    for x in st_list:
        b_txt, b_cls = st_badge_map.get(x["state"], ("대기", "unk"))
        is_run = (x["state"] == "running")
        is_err = (x["state"] == "error")
        row_bg = "#1b2414" if is_run else ("#261518" if is_err else ("#121b16" if x["state"] == "done" else "var(--bg-input)"))
        row_bd = "var(--accent)" if is_run else ("#e05252" if is_err else ("#1f5c38" if x["state"] == "done" else "var(--bd-subtle)"))
        log_open = "open" if (is_run or is_err) else ""
        stage_rows_html.append(f"""
        <div id="st_card_{x['num']}" style="padding:12px 15px;background:{row_bg};border:1.5px solid {row_bd};border-radius:10px;margin:7px 0">
          <div class="row" style="justify-content:space-between;gap:10px">
            <div style="flex:1;min-width:220px">
              <div class="row" style="gap:8px">
                <span id="st_bd_{x['num']}" class="status-chip {b_cls}">{esc(b_txt)}</span>
                <b style="font-size:15px;color:var(--tx-primary)">{esc(x['title'])}</b>
              </div>
              <div id="st_msg_{x['num']}" style="color:{'var(--accent)' if is_run else 'var(--tx-secondary)'};font-size:13.5px;margin-top:4px;font-weight:{'700' if is_run else '500'}">{esc(x['msg'])}</div>
            </div>
            <div class="row" style="gap:6px">
              <button type="button" class="sm" style="font-size:12.5px;min-height:34px" onclick="runStageOnly('{esc(ep)}',{x['num']})">이 단계만 실행</button>
              <button type="button" class="pri sm" style="font-size:12.5px;min-height:34px" onclick="runFromStage('{esc(ep)}',{x['num']})">▶ {x['num']}단계부터 순서대로</button>
            </div>
          </div>
          <details id="st_det_{x['num']}" style="margin-top:5px" {log_open}>
            <summary style="font-size:12px;min-height:24px;padding:2px 0;color:var(--tx-muted);cursor:pointer">실시간 작업 로그 보기</summary>
            <pre id="st_log_{x['num']}" style="margin-top:6px;padding:10px;background:#0b0d11;border:1px solid var(--bd-subtle);border-radius:8px;font-size:12px;line-height:1.5;max-height:150px;overflow:auto;white-space:pre-wrap;color:#cfd6e4">{esc(x.get('log_tail') or '아직 실행 로그가 없습니다.')}</pre>
          </details>
        </div>
        """)

    # 타임스탬프 파트 점프 버튼 바 (EP01 원본 기능)
    ts_btns = "".join(
        f"<button type='button' class='sm' style='font-size:12.5px;min-height:32px;padding:0 10px' onclick=\"jumpVideoAndSelectSec({sc['start_sec']},{sc['idx']})\">⏱ {esc(sc['ts_label'])} · {sc['num']}파트</button>"
        for sc in sec_cards
    )

    # 파트별 그래픽 장면 & 실사 매칭 카드 (EP01 원본 기능)
    sec_options = "".join(
        f"<option value='{sc['idx']}'>[{sc['ts_label']}] {sc['num']}번 파트 — {esc(sc['heading'][:34])} (실사: {esc(', '.join(sc['clips']) or '자동')})</option>"
        for sc in sec_cards
    )
    mov_options = "<option value=''>기존 매칭 실사 유지</option>" + "".join(
        f"<option value='{esc(mn)}'>{esc(mn)} 로 실사 교체</option>" for mn in all_mov_names
    )
    sec_preview_cards = []
    for sc in sec_cards:
        prev_html = (
            f"<img src='{PREFIX}/media/{esc(ep)}/work/scenes/sec_{sc['num']:02d}/preview.jpg?t={sc['preview_mtime']}' style='width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;border:1px solid var(--bd-default)'>"
            if sc["has_preview"]
            else "<div style='width:100%;aspect-ratio:16/9;background:var(--bg-canvas);border:1px dashed var(--bd-default);border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:12.5px;color:var(--tx-muted)'>6단계 그래픽 렌더링 후 표시</div>"
        )
        fb_badge = f"<div style='margin-top:4px;font-size:12px;color:var(--ok-tx)'>✓ 최근 수정 반영: {esc(sc['last_feedback'])}</div>" if sc["last_feedback"] else ""
        sec_preview_cards.append(f"""
        <div style="background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:10px;padding:10px;display:flex;flex-direction:column;justify-content:space-between;gap:6px">
          <div>
            {prev_html}
            <div class="row" style="justify-content:space-between;margin-top:6px">
              <b style="font-size:13px;color:var(--accent)">{sc['num']}파트 ({esc(sc['ts_label'])})</b>
              <span class="status-chip" style="font-size:11px">실사: {esc(', '.join(sc['clips'][:2]) or '자동')}</span>
            </div>
            <div style="font-size:13.5px;font-weight:700;margin-top:3px;color:var(--tx-primary)">{esc(sc['heading'])}</div>
            <div style="font-size:12px;color:var(--tx-secondary);margin-top:2px">{esc(sc['headline'])}</div>
            {fb_badge}
          </div>
          <div class="row" style="gap:6px;margin-top:6px">
            <button type="button" class="sm" style="flex:1;min-height:32px;font-size:12px" onclick="jumpVideoAndSelectSec({sc['start_sec']},{sc['idx']})">▶ 이 구간 보기 · 부분수정 선택</button>
          </div>
        </div>
        """)

    efbs_map = meta.get("edit_feedbacks") or {}
    latest_fb = efbs_map.get("latest") or ""
    latest_fb_html = (
        f"<div style='margin-bottom:8px;padding:7px 10px;background:var(--ok-bg);border:1px solid var(--ok-bd);border-radius:8px;font-size:12.5px;color:var(--ok-tx)'>"
        f"최근 반영: {esc(latest_fb)}</div>"
        if latest_fb
        else ""
    )

    banner_txt = (
        f"🔄 현재 {running_stage['num']}단계 진행 중: {running_stage['msg']}"
        if running_stage
        else (
            f"⚠ 오류 확인 필요: {err_stage.get('msg') or '작업 중 오류가 발생했습니다.'}"
            if has_err
            else (
                "✅ 8단계 전체 완료! 영상을 시청하시고 수정할 파트는 아래 [핀셋 부분 재편집]에서 고쳐 주세요."
                if done_cnt == 8
                else f"순서 대기 중 ({done_cnt}/8단계 완료)"
            )
        )
    )
    all_pre_ok = bool(c_title and c_thumb and c_script)

    if s["has_final"]:
        final_p = C.ep_dir(ep) / "final.mp4"
        sz_mb = final_p.stat().st_size / 1e6
        mt = int(final_p.stat().st_mtime)
        video_player_block = f"""
        <div id="final_video_card" style="margin-top:14px">
          <video id="prod_vplayer" class="vplayer" controls preload="metadata" {poster_attr} src="{PREFIX}/media/{esc(ep)}/final.mp4?t={mt}"></video>
          <div class="row" style="gap:6px;margin-top:10px">{ts_btns}</div>
        </div>
        """
        dl_btn_html = f"""<a class="btn sm" href="{PREFIX}/media/{esc(ep)}/final.mp4?t={mt}" download="{esc(ep)}_final.mp4">MP4 다운로드 ({sz_mb:.1f} MB)</a>"""
    else:
        video_player_block = """
        <div id="final_video_card" style="margin-top:14px;padding:18px;border:1px dashed var(--bd-default);border-radius:10px;background:var(--bg-input)">
          <b style="font-size:15.5px;color:var(--accent)">🎬 영상 출력 대기 중</b>
          <div class="muted" style="margin-top:4px;font-size:13.5px">제목·썸네일·대본 확정 후 [영상 제작 시작]을 누르면 1단계부터 8단계까지 순서대로 완료되어 이 자리에 1080p 플레이어와 구간 점프 바가 열립니다.</div>
        </div>
        """
        dl_btn_html = ""

    stages_drawer_open = "open" if (any_running or has_err or not s["has_final"]) else ""
    step4_video_card = f"""
    <div class="card sec-anchor" id="sec-video">
      <div class="row" style="justify-content:space-between;gap:12px;flex-wrap:wrap">
        <div style="flex:1;min-width:260px">
          <div class="row" style="gap:10px">
            <span class="step-num {'ok' if s['has_final'] else ('cur' if all_pre_ok else '')}">04</span>
            <h2 class="sec-heading">영상 제작 · 핀셋 부분 재편집</h2>
            <span id="prod_top_status" class="status-chip {'wait' if any_running else ('err' if has_err else ('ok' if done_cnt==8 else 'wait'))}">{esc(s['status'])} · {done_cnt}/8단계 ({pct_overall}%)</span>
          </div>
          <div id="prod_live_banner" style="margin-top:6px;font-size:14px;font-weight:700;color:{'var(--accent)' if any_running else ('var(--dan-tx)' if has_err else 'var(--tx-secondary)')}">{esc(banner_txt)}</div>
        </div>
        <div class="row" style="gap:8px">
          <label class="row" style="gap:6px;cursor:pointer;font-size:13px;color:var(--accent);font-weight:700">
            <input type="checkbox" id="prod_auto_up" {"checked" if acfg.get("auto_upload_on_produce") else ""}>
            <span>완성 직후 자동 업로드({esc(acfg.get("auto_upload_privacy","unlisted"))})</span>
          </label>
          <button type="button" id="btn_run_all_main" class="pri" style="min-height:42px;font-size:14.5px;padding:0 18px" {"disabled" if (any_running or not all_pre_ok) else ""} onclick="startFullOrderedProduce('{esc(ep)}')">
            {"⏳ 영상 제작 중..." if any_running else ("전체 다시 렌더링" if s["has_final"] else ("영상 제작 시작" if all_pre_ok else ("제목·썸네일 확정 후 제작 가능" if c_script else "제목·썸네일·대본 확정 후 제작 가능")))}
          </button>
          {dl_btn_html}
        </div>
      </div>
      <div class="steps" style="margin-top:10px">{bars}</div>

      {video_player_block}

      <!-- 🔧 EP01 핀셋 부분 재편집 스튜디오 (특정 파트 핀셋 수정 + 자막/배경음 고속 재합성 + 자연어 피드백) -->
      <div id="reedit_studio_card" style="margin-top:16px;padding-top:16px;border-top:1px solid var(--bd-subtle)">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <div>
            <b style="font-size:16.5px;color:var(--accent)">🔧 편집 피드백 & 핀셋 부분 재편집 (처음부터 다시 안 만듦 · 로직남 음성/나머지 파트 100% 보존)</b>
            <div class="muted" style="font-size:13px;margin-top:2px">특정 파트(실사 교체·그래픽 비중·문구)만 골라 고치거나, 자막 크기·배경음 볼륨만 8단계 고속 재합성할 수 있습니다.</div>
          </div>
        </div>
        {latest_fb_html}
        <div class="r2" style="gap:14px;margin-top:8px;align-items:stretch">
          <div style="flex:1.4;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:12px;padding:14px">
            <b style="font-size:15px;color:var(--ok-tx)">① 특정 파트(장면) 핀셋 수정 또는 자연어 피드백</b>
            <div style="margin-top:8px">
              <label class="field-lbl" style="font-size:12.5px">수정할 파트 선택</label>
              <select id="re_sec_idx" style="width:100%;margin-top:4px;margin-bottom:8px">{sec_options}</select>
              <div class="r2" style="gap:8px;margin-bottom:8px">
                <div>
                  <label class="field-lbl" style="font-size:12.5px">실물 쇼케이스 영상 교체 (선택)</label>
                  <select id="re_ov_vid" style="width:100%;margin-top:4px">{mov_options}</select>
                </div>
                <div>
                  <label class="field-lbl" style="font-size:12.5px">그래픽 ↔ 실물 영상 비중 (선택)</label>
                  <select id="re_broll_ratio" style="width:100%;margin-top:4px">
                    <option value="keep">현재 비중 유지</option>
                    <option value="more_graphic">그래픽 장면 비중 더 길게</option>
                    <option value="more_video">실물 쇼케이스 영상 비중 더 길게</option>
                    <option value="only_graphic">이 파트는 그래픽 장면만 표시</option>
                  </select>
                </div>
              </div>
              <label for="re_fb_txt" class="field-lbl" style="font-size:12.5px">편집 수정 지시 (그래픽 문구·강조점·구성 메모)</label>
              <textarea id="re_fb_txt" style="min-height:84px;margin-top:4px;font-size:14px;background:var(--bg-surface)" placeholder="예: 글씨를 더 크게 키우고 핵심 기준을 더 강조해줘 / 실사 영상을 IMG_0475.MOV로 바꿔줘" {"disabled" if any_running else ""}></textarea>
              <div class="row" style="justify-content:flex-end;margin-top:8px;gap:8px">
                <button type="button" id="btn_rework_submit" class="sm" {"disabled" if any_running else ""} onclick="submitReworkFeedback('{esc(ep)}')">✨ 자연어 자동 구간 판별 재작업</button>
                <button type="button" class="pri sm" {"disabled" if any_running else ""} onclick="submitPartialReedit('{esc(ep)}','section')">🔧 선택한 파트만 부분 재편집 실행 →</button>
              </div>
            </div>
          </div>

          <div style="flex:0.95;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:12px;padding:14px;display:flex;flex-direction:column;justify-content:space-between">
            <div>
              <b style="font-size:15px;color:#9cc2ff">② 전체 자막 크기 · 배경음 볼륨만 고속 재합성 (8단계만 실행)</b>
              <div class="muted" style="font-size:12.5px;margin-top:4px">1~7단계(음성·그래픽·실사)는 그대로 두고 최종 자막·배경음만 빠르게 다시 입힙니다.</div>
              <div class="r2" style="gap:8px;margin-top:10px">
                <div>
                  <label class="field-lbl" style="font-size:12.5px">하단 자막 크기 (기본 {base_sub_sz})</label>
                  <input type="number" id="re_sub_sz" value="{cur_sub_sz}" min="14" max="80" style="margin-top:4px">
                </div>
                <div>
                  <label class="field-lbl" style="font-size:12.5px">배경음 볼륨 (기본 0.07)</label>
                  <input type="number" id="re_bgm_vol" value="{cur_bgm_vol}" step="0.01" min="0" max="0.3" style="margin-top:4px">
                </div>
              </div>
              <label class="field-lbl" style="font-size:12.5px;display:block;margin-top:8px">자막·음향 메모 (선택)</label>
              <input type="text" id="re_global_fb" placeholder="예: 자막 크기를 조금 더 키움" style="margin-top:4px">
            </div>
            <div class="row" style="justify-content:flex-end;margin-top:10px">
              <button type="button" class="ok sm" {"disabled" if any_running else ""} onclick="submitPartialReedit('{esc(ep)}','subtitle_audio')">⚡ 자막·음향만 빠르게 재합성</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 📋 1단계 → 8단계 순차 제작 실시간 현황 및 단계별 개별 실행 -->
      <details class="sub-drawer" style="margin-top:14px" {stages_drawer_open}>
        <summary>📋 1단계 → 8단계 순차 제작 실시간 현황 및 단계별 개별 실행 ({done_cnt}/8단계 완료)</summary>
        <div class="in">{"".join(stage_rows_html)}</div>
      </details>

      <!-- 🖼 파트별 그래픽 장면 & 실사 매칭 한눈에 보기 -->
      <details class="sub-drawer" style="margin-top:10px" open>
        <summary>🖼 파트별 그래픽 장면 & 실사 매칭 한눈에 보기 (총 {len(sec_cards)}개 파트)</summary>
        <div class="in" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px;padding-top:10px">
          {"".join(sec_preview_cards)}
        </div>
      </details>
    </div>
    """

    # ───────────────── ⑤ 유튜브 SEO 패키지 & 업로드 ─────────────────
    yt_meta = meta.get("youtube_metadata") or SK.build_youtube_metadata_from_skills(
        ep, s["title"], meta.get("keyword") or "정육 쇼케이스",
        [{"title": b.splitlines()[0] if b.splitlines() else "", "speech": _extract_section_dialogue_text(b)} for b in sec_blocks]
    )
    posty_upload_block = _render_posty_and_upload_panel(ep, s, yt_meta)
    rec = Y.get_publish_record(ep) or {}
    emb_info = Y.probe_embedded_seo_metadata(ep) if s["has_final"] else {"embedded": False, "tag_count": 0}
    if s["has_final"] and not emb_info.get("embedded"):
        try:
            Y.embed_seo_metadata_into_media(ep)
            emb_info = Y.probe_embedded_seo_metadata(ep)
        except Exception:
            pass
    if s["has_final"] and emb_info.get("embedded"):
        embed_badge_html = (
            f"<div id='mp4_embed_status' style='margin-top:6px;padding:6px 10px;background:var(--ok-bg);border:1px solid var(--ok-bd);border-radius:7px;font-size:12px;color:var(--ok-tx)'>"
            f"✓ <b>final.mp4 · thumbnail.jpg</b> 파일 내부 숨김 속성(메타데이터) + 유튜브 스튜디오 숨김 태그 <b>{emb_info['tag_count']}개</b> 삽입됨</div>"
        )
    else:
        embed_badge_html = (
            "<div id='mp4_embed_status' style='margin-top:6px;padding:6px 10px;background:var(--bg-input);border:1px solid var(--bd-subtle);border-radius:7px;font-size:12px;color:var(--tx-secondary)'>"
            "영상 완성 및 저장 시 final.mp4 · thumbnail.jpg 파일 내부 숨김 메타태그와 유튜브 스튜디오 숨김 태그에 자동 삽입됩니다.</div>"
        )

    step5_seo_upload_card = f"""
    <div class="card sec-anchor" id="sec-seo-upload">
      <div class="row" style="justify-content:space-between">
        <div class="row" style="gap:10px">
          <span id="seo_step_num" class="step-num {'ok' if (rec.get('url') or all_seo_ok) else ('cur' if s['has_final'] else '')}">05</span>
          <div>
            <div class="row" style="gap:8px">
              <h2 class="sec-heading">유튜브 SEO · 업로드</h2>
              <span id="seo_cnt_bd" class="status-chip {'ok' if all_seo_ok else 'wait'}">컨펌 {seo_done_cnt}/3</span>
            </div>
            <div class="muted" style="font-size:13px;margin-top:2px">설명란·검색 태그·고정 첫 댓글을 각각 컨펌하면 유튜브 업로드가 활성화됩니다.</div>
          </div>
        </div>
        <div class="row" style="gap:6px">
          <button type="button" class="ghost" onclick="var b=this;b.disabled=true;b.textContent='작성 중...';toast('대본 기준으로 설명·타임라인·태그를 다시 작성합니다...');api(P+'/api/ep/generate_seo',{{ep:'{esc(ep)}',use_llm:true}},'reload').catch(function(){{b.disabled=false;b.textContent='자동 재작성';}})">자동 재작성</button>
          <button type="button" class="sm" onclick="api(P+'/api/ep/save_seo',{{ep:'{esc(ep)}',description:document.getElementById('ep_seo_desc').value,tags:document.getElementById('ep_seo_tags').value,comment:document.getElementById('ep_seo_comm').value}},null)">SEO 저장</button>
          <button type="button" id="btn_confirm_all_seo" data-confirmed="{'1' if all_seo_ok else '0'}" class="{'ok' if all_seo_ok else 'pri'} sm" onclick="toggleAllSeoConfirm(this,'{esc(ep)}')">
            {"✓ SEO 전체 컨펌됨" if all_seo_ok else "SEO 전체 컨펌"}
          </button>
        </div>
      </div>

      <div class="seo-grid">
        <div class="seo-field {'done' if c_seo_desc else ''}" id="seo_card_seo_desc">
          <div class="field-head">
            <div class="row" style="gap:8px">
              <button type="button" id="btn_seo_cfm_seo_desc" data-confirmed="{'1' if c_seo_desc else '0'}" class="sec-cfm-pill {'ok' if c_seo_desc else ''}" onclick="toggleSeoConfirm(this,'{esc(ep)}','seo_desc')">
                {"✓ 설명란 컨펌됨" if c_seo_desc else "설명란 컨펌"}
              </button>
              <label for="ep_seo_desc" class="field-lbl">유튜브 설명란 (요약 · 챕터 · 해시태그)</label>
            </div>
            <button type="button" class="ghost" style="min-height:26px;font-size:12px;padding:0 8px" onclick="copyTextById('ep_seo_desc','유튜브 설명란')">복사</button>
          </div>
          <textarea id="ep_seo_desc" style="min-height:236px" oninput="onSeoFieldInput('{esc(ep)}','seo_desc')">{esc(yt_meta.get('description',''))}</textarea>
        </div>
        <div class="seo-col">
          <div class="seo-field {'done' if c_seo_tags else ''}" id="seo_card_seo_tags">
            <div class="field-head">
              <div class="row" style="gap:8px">
                <button type="button" id="btn_seo_cfm_seo_tags" data-confirmed="{'1' if c_seo_tags else '0'}" class="sec-cfm-pill {'ok' if c_seo_tags else ''}" onclick="toggleSeoConfirm(this,'{esc(ep)}','seo_tags')">
                  {"✓ 내부 태그 컨펌됨" if c_seo_tags else "내부 태그 컨펌"}
                </button>
                <label for="ep_seo_tags" class="field-lbl">보이지 않는 내부 태그 (영상 파일 속성 · 유튜브 숨김 태그)</label>
              </div>
              <button type="button" class="ghost" style="min-height:26px;font-size:12px;padding:0 8px" onclick="copyTextById('ep_seo_tags','보이지 않는 내부 태그')">복사</button>
            </div>
            {embed_badge_html}
            <textarea id="ep_seo_tags" style="min-height:102px" oninput="onSeoFieldInput('{esc(ep)}','seo_tags')">{esc(', '.join(yt_meta.get('tags') or []))}</textarea>
          </div>
          <div class="seo-field {'done' if c_seo_comm else ''}" id="seo_card_seo_comm">
            <div class="field-head">
              <div class="row" style="gap:8px">
                <button type="button" id="btn_seo_cfm_seo_comm" data-confirmed="{'1' if c_seo_comm else '0'}" class="sec-cfm-pill {'ok' if c_seo_comm else ''}" onclick="toggleSeoConfirm(this,'{esc(ep)}','seo_comm')">
                  {"✓ 고정 댓글 컨펌됨" if c_seo_comm else "고정 댓글 컨펌"}
                </button>
                <label for="ep_seo_comm" class="field-lbl">고정 첫 댓글</label>
              </div>
              <button type="button" class="ghost" style="min-height:26px;font-size:12px;padding:0 8px" onclick="copyTextById('ep_seo_comm','고정 첫 댓글')">복사</button>
            </div>
            <textarea id="ep_seo_comm" style="min-height:102px" oninput="onSeoFieldInput('{esc(ep)}','seo_comm')">{esc(yt_meta.get('comment',''))}</textarea>
          </div>
        </div>
      </div>

      {posty_upload_block}

      <details class="sub-drawer" style="margin-top:14px">
        <summary>⚡ 대표님 확정 기준본(제목 {GD.summary_for_ui()['title_count']} · 썸네일 {GD.summary_for_ui()['thumb_count']} · 원고파트 {GD.summary_for_ui()['section_count']}) · 클로드코드 플러그인({SK.summary_for_ui()['installed_plugin_count']}종) · 마케팅 스킬({SK.summary_for_ui()['total_loaded_count']}종) 상세 보기</summary>
        <div class="in" style="padding-top:10px">
          <div style="margin-bottom:10px;background:var(--bg-surface);border:1px solid rgba(212,242,90,.4);border-radius:10px;padding:10px 12px">
            <b style="font-size:13.5px;color:var(--accent)">✓ 대표님 확정(컨펌 완료) 기준본 자동 학습 · 다음 작업물 일관 주입 ON</b>
            <div style="font-size:12.5px;color:var(--tx-secondary);margin-top:5px;line-height:1.6">
              <div>• 확정 제목 기준: {" / ".join(esc(x) for x in GD.summary_for_ui()['titles']) or "없음"}</div>
              <div>• 확정 썸네일 기준: {" / ".join(esc(x) for x in GD.summary_for_ui()['thumbs']) or "없음"}</div>
              <div>• 확정 원고 {GD.summary_for_ui()['script_count']}편 · 개별 컨펌 파트 {GD.summary_for_ui()['section_count']}개 · 확정 SEO {GD.summary_for_ui()['seo_count']}편 자동 반영 중</div>
            </div>
          </div>
          <div style="margin-bottom:10px;background:var(--bg-surface);border:1px solid var(--ok-bd);border-radius:10px;padding:10px 12px">
            <b style="font-size:13.5px;color:var(--ok-tx)">🔌 설치된 Claude Code 공식 플러그인</b>
            <div class="row" style="gap:6px;margin-top:6px">
              {"".join(f"<span class='status-chip ok'>{esc(p['name'])} v{esc(p.get('version',''))} ({esc(p.get('stage',''))})</span>" for p in (SK.summary_for_ui().get('installed_plugins') or [])) or "<span class='status-chip'>공식 플러그인 미설치</span>"}
            </div>
          </div>
          {"".join(f"<div style='background:var(--bg-surface);border:1px solid var(--bd-subtle);border-radius:10px;padding:10px 12px;margin-bottom:8px'><div style='font-size:14px;font-weight:800;color:var(--accent)'>{esc(ft['title'])} <span class='status-chip {'ok' if ft.get('prompt_injected') else ''}' style='margin-left:4px'>{'프롬프트 실제 주입 ON' if ft.get('prompt_injected') else '파이프라인 참조'}</span></div><div class='row' style='gap:5px;margin:6px 0'>" + "".join(f"<span class='status-chip' style='font-size:11.5px'>{esc(sn)}</span>" for sn in ft['skills']) + "</div><div style='font-size:12.5px;color:var(--tx-secondary);line-height:1.55'>" + "<br>".join(esc(rl) for rl in ft['action_rules']) + "</div></div>" for ft in SK.summary_for_ui()['features'])}
        </div>
      </details>
    </div>
    """

    gen_banner = ""
    if gen_running:
        gen_banner = f"""
        <div class="card" style="background:rgba(212,242,90,.07);border-color:rgba(212,242,90,.35)">
          <div style="font-size:16px;font-weight:800;color:var(--accent)">제목 · 썸네일 · 대본을 생성하고 있습니다...</div>
          <div class="muted" style="margin-top:3px">{esc(meta.get('gen_msg') or '')}</div>
        </div>
        """
    elif gen_state == "error":
        gen_banner = f"""
        <div class="card" style="background:var(--dan-bg);border-color:var(--dan-bd)">
          <div class="row" style="justify-content:space-between;gap:12px">
            <div style="font-size:15px;font-weight:700;color:var(--dan-tx);flex:1">{esc(meta.get('gen_msg') or '생성 실패, 다시 시도해 주세요.')}</div>
            <button type="button" class="pri sm" onclick="this.disabled=true;this.textContent='⏳ 다시 생성 중...';toast('제목·썸네일·대본 생성을 다시 시작합니다...');api(P+'/api/ep/regenerate_with_skills',{{ep:'{esc(ep)}'}},'reload')">🔄 다시 생성하기</button>
          </div>
        </div>
        """

    if s["has_final"] and not any_running:
        ep_status_chip = f"<span class='status-chip ok'>렌더링 완료 · {esc(dur_ko)} · {s['final_mb']:.1f} MB · {esc(mt_ko)}</span>"
    elif any_running:
        ep_status_chip = "<span class='status-chip wait'>렌더링 진행 중</span>"
    else:
        ep_status_chip = f"<span class='status-chip wait'>준비 중 · 대본 {confirmed_sec_cnt}/{len(sec_blocks)}</span>"

    top_status_strip = f"""
    <div class="ep-head-bar">
      <div style="min-width:0;flex:1">
        <div class="ep-head-meta">
          <b style="color:var(--accent);font-size:13px">{esc(ep.upper())}</b>
          {ep_status_chip}
        </div>
        <h1 class="ep-head-title">{esc(s['title'] or '새 회차 작업')}</h1>
      </div>
      <div class="row" style="gap:8px">
        <button type="button" class="sm" style="border-color:rgba(212,242,90,.45);color:var(--accent)" onclick="if(!confirm('{esc(ep.upper())} 회차를 마케팅 스킬 파이프라인으로 처음부터 다시 생성하시겠습니까?'))return;toast('마케팅 스킬 파이프라인으로 다시 생성 중입니다...');api(P+'/api/ep/regenerate_with_skills',{{ep:'{esc(ep)}'}},'reload')">⚡ 마케팅 스킬로 다시 생성</button>
        <button type="button" class="sm" onclick="toast('바탕화면에 최종본 파일을 저장하고 브라우저로 엽니다...');api(P+'/api/ep/export_desktop',{{ep:'{esc(ep)}'}})">📂 바탕화면에 최종본 저장 · 열기</button>
      </div>
    </div>
    """

    # Auto-collapse confirmed steps (01, 02, 03) so current unconfirmed step (or 04 Video once 01-03 are done) sits right on screen!
    title_open = "" if c_title else "open"
    thumb_open = "" if c_thumb else "open"
    script_open = "" if c_script else "open"
    # Never auto-scroll past unconfirmed 01/02/03 steps to sec-video; only scroll to sec-video if 01-03 are all confirmed or rendering/final exists
    effective_anchor = focus_anchor
    if focus_anchor == "sec-video" and not (c_title and c_thumb and c_script) and not any_running and not s["has_final"]:
        effective_anchor = ""
    should_focus_scroll = bool(effective_anchor) and not (effective_anchor == "sec-video" and c_title and c_thumb and c_script)
    focus_js = f"window.addEventListener('DOMContentLoaded',function(){{var t=document.getElementById('{esc(effective_anchor)}');if(t)setTimeout(function(){{t.scrollIntoView({{behavior:'smooth'}});}},80);}});" if should_focus_scroll else ""

    all_pre_cfm = bool(c_title and c_thumb and c_script)
    script_prod_btn_html = (
        ""
        if s["has_final"]
        else f"""<button type="button" id="btn_produce_start" class="pri sm" {"disabled" if (any_running or not all_pre_cfm) else ""} onclick="startFullOrderedProduce('{esc(ep)}')">{"렌더링 중..." if any_running else ("영상 제작 시작" if all_pre_cfm else ("제목·썸네일 확정 후 제작" if c_script else "제목·썸네일·대본 확정 후 제작"))}</button>"""
    )

    body = f"""
    {create_html}
    {top_status_strip}
    {gen_banner}

    <!-- 01 유튜브 제목 (확정 시 1줄 자동 접힘) -->
    <details class="step-card sec-anchor" id="sec-title" {title_open}>
      <summary class="step-sum">
        <span class="step-num {'ok' if c_title else 'cur'}">01</span>
        <span class="sec-heading">제목</span>
        <span class="status-chip {'ok' if c_title else 'wait'}">{'확정' if c_title else '미확정'}</span>
        <div class="sum-preview">
          <span class="sum-text">{esc(cur_clean_title or s['title'])}</span>
        </div>
      </summary>
      <div class="step-body">
        <div class="row" style="margin-bottom:8px">
          <input type="text" id="title_inp" value="{esc(cur_clean_title or s['title'], True)}" style="flex:1;font-weight:700;font-size:15.5px;margin:0" oninput="var sb=document.getElementById('btn_save_title');if(sb)sb.className='pri sm'">
          <button type="button" id="btn_save_title" class="sm" onclick="saveTitleInput('{esc(ep)}')">직접 수정 저장</button>
          <button type="button" id="btn_confirm_title" data-confirmed="{'1' if c_title else '0'}" class="{'ok' if c_title else 'pri'} sm" onclick="togglePartConfirm(this,'{esc(ep)}','title',{auto_edit_js})">
            {"✓ 확정됨 (해제)" if c_title else "✓ 이 제목으로 확정"}
          </button>
        </div>
        <div class="row" style="margin-bottom:10px;padding:9px 12px;background:#161b12;border:1px solid #394a24;border-radius:10px;gap:8px">
          <input type="text" id="title_regen_hint" placeholder="강조할 손실 포인트 (선택 — 비워두면 추가금·여름폐기·철거불가·전기세·습기 5각도로 생성)" style="flex:1;min-height:38px;font-size:14px;margin:0">
          <button type="button" class="sm" style="background:#222c14;border:1px solid var(--accent);color:var(--accent);font-weight:800;min-height:38px;padding:0 14px" onclick="var btn=this;var h=document.getElementById('title_regen_hint').value.trim();btn.disabled=true;btn.textContent='⏳ 생성 중...';toast('손실회피 + 사람 구어체 스킬로 제목 5개를 새로 뽑는 중입니다...');api(P+'/api/ep/regenerate_titles',{{ep:'{esc(ep)}',hint:h}},'reload').catch(function(){{btn.disabled=false;btn.textContent='⚡ 마케팅 스킬로 제목 5개 다시 뽑기';}})">⚡ 마케팅 스킬로 제목 5개 다시 뽑기</button>
        </div>
        <div class="cand-list">{cand_rows}</div>
      </div>
    </details>

    <!-- 02 썸네일 3안 (확정 시 미니 프리뷰 1줄 자동 접힘) -->
    <details class="step-card sec-anchor" id="sec-thumb" {thumb_open}>
      <summary class="step-sum">
        <span class="step-num {'ok' if c_thumb else 'cur'}">02</span>
        <span class="sec-heading">썸네일</span>
        <span class="status-chip {'ok' if c_thumb else 'wait'}">{'확정' if c_thumb else '미확정'}</span>
        <div class="sum-preview">
          <img class="mini-th" src="{chosen_thumb_url}" alt="선택된 썸네일">
          <span class="sum-text">{esc(chosen_tid)}안</span>
          <span class="sum-sub">{esc(chosen_thumb_caption)}</span>
        </div>
      </summary>
      <div class="step-body">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <span class="muted" style="font-size:13px">원하는 썸네일 시안을 선택하고 확정해 주세요.</span>
          <button type="button" id="btn_confirm_thumb" data-confirmed="{'1' if c_thumb else '0'}" class="{'ok' if c_thumb else 'pri'} sm" onclick="togglePartConfirm(this,'{esc(ep)}','thumb',{auto_edit_js})">
            {"🔒 확정됨 (해제)" if (thumb_locked or c_thumb) else "✓ 선택한 썸네일 확정"}
          </button>
        </div>
        <div class="row" style="margin-bottom:10px;padding:9px 12px;background:#161b12;border:1px solid #394a24;border-radius:10px;gap:8px">
          <input type="text" id="thumb_regen_hint" placeholder="원하는 썸네일 후킹 톤 (선택 — 예: 위기감 더 강하게 / 반전 질문형)" style="flex:1;min-height:38px;font-size:14px;margin:0">
          <button type="button" class="sm" style="background:#222c14;border:1px solid var(--accent);color:var(--accent);font-weight:800;min-height:38px;padding:0 14px" onclick="regenThumbsWithSkills(this,'{esc(ep)}')">⚡ 카피라이팅 스킬로 썸네일 3안 다시 뽑기</button>
        </div>
        <div class="alt-grid">{"".join(var_cards)}</div>
        <details class="sub-drawer" style="margin-top:10px">
          <summary id="th_edit_sum">✏ 선택한 {esc(chosen_tid)}안 문구 직접 수정하기</summary>
          <div class="in">
            <div class="r2">
              <div><label class="field-lbl">상단 따옴표 앞부분 (흰색)</label><input type="text" id="th_qw" value="{esc(cur_tv.get('quote_white',''), True)}"></div>
              <div><label class="field-lbl">상단 따옴표 뒷부분 (초록색)</label><input type="text" id="th_qg" value="{esc(cur_tv.get('quote_green',''), True)}"></div>
            </div>
            <div class="r2">
              <div><label class="field-lbl">첫째 줄 문구</label><input type="text" id="th_l1" value="{esc(cur_tv.get('line1',''), True)}"></div>
              <div><label class="field-lbl">둘째 줄 핵심 문구</label><input type="text" id="th_l2" value="{esc(cur_tv.get('line2',''), True)}"></div>
            </div>
            <input type="hidden" id="th_lbl" value="{esc(cur_tv.get('label','박사'), True)}">
            <input type="hidden" id="th_col" value="{esc(cur_tv.get('line2_color','MINT'), True)}">
            <div class="row" style="margin-top:8px;justify-content:flex-end">
              <button type="button" id="btn_rerender_thumb" data-vid="{esc(chosen_tid)}" class="pri sm" onclick="rerenderThumbVariant('{esc(ep)}','{esc(chosen_tid)}')">문구 반영하기</button>
            </div>
          </div>
        </details>
      </div>
    </details>

    <!-- 03 대본 (확정 시 1줄 자동 접힘) -->
    <details class="step-card sec-anchor" id="sec-script" {script_open}>
      <summary class="step-sum">
        <span class="step-num {'ok' if c_script else 'cur'}">03</span>
        <span class="sec-heading">대본</span>
        <span id="sec_cnt_bd" class="status-chip {'ok' if confirmed_sec_cnt==len(sec_blocks) and len(sec_blocks)>0 else 'wait'}">확정 {confirmed_sec_cnt}/{len(sec_blocks)}</span>
        <div class="sum-preview">
          <span class="sum-sub">{esc(dur_badge_txt)}</span>
        </div>
      </summary>
      <div class="step-body">
        <div class="row" style="justify-content:space-between;margin-bottom:10px;flex-wrap:wrap;gap:8px">
          <div class="row" style="gap:8px">
            <span class="muted" style="font-size:13px">아래 각 파트 우측의 <b>[✓ 이 파트 컨펌]</b>으로 부분마다 하나씩 확정하거나 피드백으로 부분 재작업할 수 있습니다.</span>
            <button type="button" id="btn_font_xl" class="ghost" onclick="toggleScriptFontSize()">글자 크게</button>
          </div>
          <div class="row" style="gap:8px">
            <button type="button" id="btn_confirm_all_script" data-confirmed="{'1' if c_script else '0'}" class="{'ok' if c_script else ''} sm" onclick="toggleAllScriptConfirm(this,'{esc(ep)}',{auto_edit_js})">
              {"✓ 전체 파트 확정됨 (해제)" if c_script else "전체 파트 한 번에 확정"}
            </button>
            {script_prod_btn_html}
          </div>
        </div>
        <div id="script_reader_box" class="script-wrap">{"".join(sec_html_list)}</div>
      </div>
    </details>

    <!-- 04 완성 영상 + 피드백 스튜디오 -->
    {step4_video_card}

    <!-- 05 유튜브 SEO · 업로드 -->
    {step5_seo_upload_card}

    <script>
    window._cTitle={'true' if c_title else 'false'};
    window._cThumb={'true' if c_thumb else 'false'};
    window._cScript={'true' if c_script else 'false'};
    window._cSeoDesc={'true' if c_seo_desc else 'false'};
    window._cSeoTags={'true' if c_seo_tags else 'false'};
    window._cSeoComm={'true' if c_seo_comm else 'false'};
    window._alreadyPublished={'true' if rec.get('url') else 'false'};
    window._finalMetaSummary={json.dumps(f"{ep.upper()} 완성 영상 ({dur_ko} · {s['final_mb']:.1f} MB)" if s['has_final'] else f"{ep.upper()} 영상 미완성", ensure_ascii=False)};
    window._thumbLocked={'true' if thumb_locked else 'false'};
    window._thumbVarsMap={json.dumps(thumb_vars_js_map, ensure_ascii=False)};
    window._anyStageRunning={'true' if any_running else 'false'};
    window._hasFinal={'true' if s['has_final'] else 'false'};
    window._prodEp = '{esc(ep)}';
    window._prodHadFinal = {'true' if s['has_final'] else 'false'};
    window._prodWasRunning = {'true' if any_running else 'false'};
    {focus_js}

    function jumpVideoAndSelectSec(secTime, secIdx){{
      var sel = document.getElementById('re_sec_idx');
      if(sel) sel.value = String(secIdx);
      var vp = document.getElementById('prod_vplayer');
      if(vp){{
        vp.currentTime = Math.max(0, secTime);
        vp.play().catch(function(){{}});
        vp.scrollIntoView({{behavior:'smooth', block:'center'}});
      }} else {{
        var fb = document.getElementById('re_fb_txt');
        if(fb){{ fb.focus(); fb.scrollIntoView({{behavior:'smooth', block:'center'}}); }}
      }}
    }}

    function startFullOrderedProduce(ep){{
      if(window._prodHadFinal){{
        if(!confirm('이미 완성된 영상(final.mp4)이 있습니다. 정말 처음부터 전체를 다시 제작하시겠습니까?\\n(특정 구간이나 자막·음향만 바꾸시려면 아래 [핀셋 부분 재편집]을 이용해 주세요.)')) return;
      }}
      var vSec = document.getElementById('sec-video');
      if(vSec) vSec.scrollIntoView({{behavior:'smooth'}});
      var autoUp = document.getElementById('prod_auto_up') ? document.getElementById('prod_auto_up').checked : false;
      api(P+'/api/stage/run_all', {{ep:ep, start_num:1, auto_upload:autoUp, upload_privacy:'{esc(acfg.get('auto_upload_privacy','unlisted'))}'}}, null).then(function(j){{
        if(j && j.ok){{ window._prodWasRunning = true; pollProduceStatusOnce(); }}
      }});
    }}

    function runStageOnly(ep, num){{
      api(P+'/api/stage/run', {{ep:ep, num:num}}, null).then(function(j){{
        if(j && j.ok){{ window._prodWasRunning = true; pollProduceStatusOnce(); }}
      }});
    }}

    function runFromStage(ep, startNum){{
      var autoUp = document.getElementById('prod_auto_up') ? document.getElementById('prod_auto_up').checked : false;
      api(P+'/api/stage/run_all', {{ep:ep, start_num:startNum, auto_upload:autoUp, upload_privacy:'{esc(acfg.get('auto_upload_privacy','unlisted'))}'}}, null).then(function(j){{
        if(j && j.ok){{ window._prodWasRunning = true; pollProduceStatusOnce(); }}
      }});
    }}

    function submitPartialReedit(ep, scope){{
      var payload = {{ep: ep, scope: scope}};
      if(scope === 'section'){{
        payload.section_idx = parseInt(document.getElementById('re_sec_idx').value || '0', 10);
        payload.override_video = document.getElementById('re_ov_vid').value || '';
        payload.broll_ratio = document.getElementById('re_broll_ratio').value || 'keep';
        payload.feedback = document.getElementById('re_fb_txt').value.trim();
        if(!payload.feedback && !payload.override_video && payload.broll_ratio === 'keep'){{
          toast('수정할 내용이나 교체할 실사 영상·비중을 선택해 주세요.', true);
          return;
        }}
      }} else if(scope === 'subtitle_audio'){{
        payload.sub_fontsize = parseInt(document.getElementById('re_sub_sz').value || document.getElementById('re_sub_sz').defaultValue, 10);
        payload.bgm_volume = parseFloat(document.getElementById('re_bgm_vol').value || '0.07');
        payload.feedback = document.getElementById('re_global_fb').value.trim() || ('자막 '+payload.sub_fontsize+'pt · BGM '+payload.bgm_volume);
      }}
      api(P+'/api/produce/partial_reedit', payload, null).then(function(j){{
        if(j && j.ok){{
          window._prodWasRunning = true;
          window._prodHadFinal = false;
          pollProduceStatusOnce();
          var vSec = document.getElementById('sec-video');
          if(vSec) vSec.scrollIntoView({{behavior:'smooth'}});
        }}
      }});
    }}

    function submitReworkFeedback(ep){{
      var el = document.getElementById('re_fb_txt');
      var fb = el ? el.value.trim() : '';
      if(!fb){{
        toast('수정할 피드백 내용을 입력해 주세요.', true);
        if(el) el.focus();
        return;
      }}
      var btn = document.getElementById('btn_rework_submit');
      if(btn){{ btn.disabled = true; btn.textContent = '⏳ 재작업 요청 중...'; }}
      api(P+'/api/produce/partial_reedit', {{ep: ep, scope: 'auto', feedback: fb}}, null).then(function(j){{
        if(j && j.ok){{
          window._prodWasRunning = true;
          window._prodHadFinal = false;
          pollProduceStatusOnce();
        }} else if(btn){{
          btn.disabled = false;
          btn.textContent = '✨ 자연어 자동 구간 판별 재작업';
        }}
      }}).catch(function(){{
        if(btn){{ btn.disabled = false; btn.textContent = '✨ 자연어 자동 구간 판별 재작업'; }}
      }});
    }}

    async function pollProduceStatusOnce(){{
      if(!window._prodWasRunning) return;
      try {{
        var r = await fetch(P+'/api/stages?ep='+encodeURIComponent(window._prodEp)+'&lite=1&_='+Date.now(), {{cache:'no-store'}});
        if(!r.ok) return;
        var d = await r.json();
        if(!d || !d.ok) return;
        var stList = d.stages || [];
        var doneCnt = 0, runStage = null, errStage = null;
        var badgeMap = {{
          'done': ['✓ 완료', 'status-chip ok', '#121b16', '#1f5c38', 'var(--tx-secondary)'],
          'running': ['⏳ 현재 진행 중', 'status-chip wait', '#1b2414', 'var(--accent)', 'var(--accent)'],
          'waiting': ['⏸ 순서 대기', 'status-chip unk', 'var(--bg-input)', 'var(--bd-subtle)', 'var(--tx-secondary)'],
          'not_ready': ['🔒 앞 단계 대기', 'status-chip unk', 'var(--bg-input)', 'var(--bd-subtle)', 'var(--tx-muted)'],
          'error': ['⚠ 확인 필요', 'status-chip err', '#261518', '#e05252', 'var(--dan-tx)']
        }};
        stList.forEach(function(x){{
          if(x.state === 'done') doneCnt++;
          if(x.state === 'running') runStage = x;
          if(x.state === 'error') errStage = x;
          var pb = document.getElementById('pbar_'+x.num);
          if(pb) pb.className = x.state==='done' ? 'on' : (x.state==='running' ? 'cur' : (x.state==='error' ? 'err' : ''));
          var info = badgeMap[x.state] || badgeMap['waiting'];
          var bd = document.getElementById('st_bd_'+x.num);
          if(bd){{ bd.textContent = info[0]; bd.className = info[1]; }}
          var card = document.getElementById('st_card_'+x.num);
          if(card){{ card.style.background = info[2]; card.style.borderColor = info[3]; }}
          var msg = document.getElementById('st_msg_'+x.num);
          if(msg){{ msg.textContent = x.msg || ''; msg.style.color = info[4]; msg.style.fontWeight = x.state==='running' ? '700' : '500'; }}
          var lg = document.getElementById('st_log_'+x.num);
          if(lg && x.log_tail){{ lg.textContent = x.log_tail; lg.scrollTop = lg.scrollHeight; }}
          var det = document.getElementById('st_det_'+x.num);
          if(det && (x.state === 'running' || x.state === 'error')) det.open = true;
        }});
        var pct = Math.round(((doneCnt + (runStage ? 0.5 : 0)) / 8.0) * 100);
        var topSt = document.getElementById('prod_top_status');
        if(topSt){{
          topSt.textContent = (d.summary ? d.summary.status : '') + ' · ' + doneCnt + '/8단계 (' + pct + '%)';
          topSt.className = 'status-chip ' + (runStage ? 'wait' : (errStage ? 'err' : (doneCnt===8 ? 'ok' : 'wait')));
        }}
        var ban = document.getElementById('prod_live_banner');
        if(ban){{
          ban.textContent = runStage
            ? ('🔄 현재 ' + runStage.num + '단계 진행 중: ' + (runStage.msg || ''))
            : (errStage ? ('⚠ 오류 발생: ' + (errStage.msg || '')) : (doneCnt===8 ? '✅ 8단계 전체 완료! 플레이어에서 영상을 확인하시고 필요 시 핀셋 부분 재편집을 실행하세요.' : ('순서 대기 중 (' + doneCnt + '/8단계 완료)')));
          ban.style.color = runStage ? 'var(--accent)' : (errStage ? 'var(--dan-tx)' : 'var(--ok-tx)');
        }}
        var nowHasFinal = !!(d.summary && d.summary.has_final);
        if(window._prodWasRunning && !runStage && (nowHasFinal || errStage)){{
          window._prodWasRunning = false;
          safeReload();
        }}
      }} catch(e) {{}}
    }}
    setInterval(pollProduceStatusOnce, 2500);
    </script>
    """
    return page_wrap(f"{ep.upper()} 통합 스튜디오", body, nav="home", cur_ep=ep, auto_poll_sec=3 if gen_running else 0)


def render_home():
    return render_unified_episode()


def render_plan(preselect_rel=""):
    return render_unified_episode(open_create=True, preselect_rel=preselect_rel)


def render_sources():
    return render_plan()


def render_ep_detail(ep):
    return render_unified_episode(ep=ep)


def render_produce(ep):
    return render_unified_episode(ep=ep, focus_anchor="sec-video")


def render_history(open_create=False, preselect_rel=""):
    eps = E.list_eps()
    working_eps = [e for e in eps if not _is_ep_uploaded(e)]
    uploaded_eps = list(reversed([e for e in eps if _is_ep_uploaded(e)]))
    create_html = _render_create_form_card(preselect_rel, eager_thumbs=bool(open_create)).replace(
        "{DRAWER_DISPLAY}", "block" if open_create else "none"
    )
    priv_ko = {"public": "전체 공개", "unlisted": "일부공개", "private": "비공개"}
    ts_now = int(time.time())
    cards = []
    for e in uploaded_eps:
        s = E.summary(e)
        meta = G.get_meta(e) or {}
        rec = Y.get_publish_record(e) or meta.get("youtube") or {}
        chosen_tid = str(meta.get("chosen_thumb") or "A").upper()
        th_file = f"thumbnail_{chosen_tid}.jpg" if (C.ep_dir(e) / f"thumbnail_{chosen_tid}.jpg").exists() else "thumbnail.jpg"
        th_url = _img_src_or_data_uri(e, th_file, ts_now)
        yt_url = str(rec.get("url") or "").strip()
        yt_title = str(rec.get("title") or meta.get("chosen_title") or s.get("title") or e.upper()).strip()
        pub_at = str(rec.get("published_at") or rec.get("updated_at") or "").strip()
        priv = priv_ko.get(str(rec.get("privacy") or "public"), str(rec.get("privacy") or "업로드 완료"))
        ch_title = str(rec.get("channel_title") or "쇼케이스 연구소").strip()
        dur_lbl = _fmt_dur_ko(s.get("final_dur_sec"))
        yt_btn = (
            f"<a href='{esc(yt_url)}' target='_blank' rel='noopener' class='btn ok sm'>유튜브에서 보기 ↗</a>"
            if yt_url
            else ""
        )
        cards.append(f"""
        <div class="card" id="up-{esc(e)}" style="display:grid;grid-template-columns:280px minmax(0,1fr);gap:18px;align-items:center">
          <a href="{esc(yt_url or (PREFIX + '/ep/' + e + '/produce'))}" {"target='_blank' rel='noopener'" if yt_url else ""} style="display:block">
            <img src="{th_url}" alt="{esc(e.upper())} 썸네일" style="width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;border:1px solid var(--bd-default);display:block">
          </a>
          <div style="min-width:0">
            <div class="row" style="gap:8px;margin-bottom:6px">
              <span class="status-chip ok">✓ {esc(e.upper())} 업로드 완료</span>
              <span class="status-chip">{esc(priv)}</span>
              {f"<span class='muted' style='font-size:13px'>{esc(pub_at)}</span>" if pub_at else ""}
              {f"<span class='muted' style='font-size:13px'>· {esc(dur_lbl)}</span>" if dur_lbl else ""}
            </div>
            <h3 style="margin:0 0 6px;font-size:18px;font-weight:800;color:var(--tx-primary);line-height:1.4">{esc(yt_title)}</h3>
            <div class="muted" style="font-size:13.5px;margin-bottom:12px">
              채널: {esc(ch_title)}
              {f" · <a href='{esc(yt_url)}' target='_blank' rel='noopener'>{esc(yt_url)}</a>" if yt_url else ""}
            </div>
            <div class="row" style="gap:8px">
              {yt_btn}
              <a href="{PREFIX}/ep/{esc(e)}/produce" class="btn sm">스튜디오 상세 보기</a>
            </div>
          </div>
        </div>
        """)

    empty_html = (
        "<div class='card muted' style='text-align:center;padding:36px 20px'>아직 유튜브에 업로드 완료된 회차가 없습니다.</div>"
        if not cards
        else "".join(cards)
    )
    body = f"""
    {create_html}
    <div class="page-hd">
      <div>
        <h1>유튜브 업로드 내역</h1>
        <div class="ph-sub">업로드가 완료된 영상들은 작업 회차에서 분리되어 이곳에 보관됩니다 (총 {len(uploaded_eps)}건).</div>
      </div>
      <div class="row" style="gap:8px">
        {f"<a href='{PREFIX}/ep/{esc(working_eps[-1])}/produce' class='btn sm'>← 현재 작업 회차({esc(working_eps[-1].upper())})로 이동</a>" if working_eps else ""}
        <button type="button" class="pri sm" onclick="toggleCreateDrawer(true)">+ 새 영상 만들기</button>
      </div>
    </div>
    {empty_html}
    """
    cur_ref = working_eps[-1] if working_eps else (eps[-1] if eps else "ep01")
    return page_wrap("업로드 내역", body, nav="history", cur_ep=cur_ref)


def render_accounts():
    Y.get_account_status(force_check=True)
    return render_unified_episode(focus_anchor="sec-seo-upload")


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
        _DRV_VIDS_CACHE["at"] = 0.0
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
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def _send_redirect(self, url: str, code: int = 302):
        try:
            self.send_response(code)
            self.send_header("Location", url)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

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

    def _serve_static_file(self, fpath: Path, ctype: str, allow_range: bool = False, max_age: int = 86400):
        try:
            st = fpath.stat()
            fsize = st.st_size
            etag = f'W/"{st.st_mtime_ns:x}-{fsize:x}"'
            rng = self.headers.get("Range") if allow_range else None
            inm = (self.headers.get("If-None-Match") or "").strip()
            if not rng and inm and inm == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", f"public, max-age={max_age}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if allow_range and rng and rng.startswith("bytes="):
                s_str, e_str = rng[6:].split("-", 1)
                start_b = int(s_str) if s_str else 0
                if e_str:
                    end_b = int(e_str)
                else:
                    # Cap open-ended video Range probes (bytes=0-) to 4 MiB so <video preload="metadata">
                    # and timeline seeks return in <10ms without pumping 75~355 MB down one socket.
                    max_open = 4 * 1024 * 1024
                    end_b = min(fsize - 1, start_b + max_open - 1) if fsize > max_open else (fsize - 1)
                start_b = max(0, min(start_b, fsize - 1)) if fsize > 0 else 0
                end_b = max(start_b, min(end_b, fsize - 1)) if fsize > 0 else 0
                rem = (end_b - start_b + 1) if fsize > 0 else 0
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", f"public, max-age={max_age}")
                self.send_header("Content-Range", f"bytes {start_b}-{end_b}/{fsize}")
                self.send_header("Content-Length", str(rem))
                self.end_headers()
                with open(fpath, "rb") as fp:
                    fp.seek(start_b)
                    while rem > 0:
                        chunk = fp.read(min(262144, rem))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        rem -= len(chunk)
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            if allow_range:
                self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", f"public, max-age={max_age}")
            self.send_header("Content-Length", str(fsize))
            self.end_headers()
            with open(fpath, "rb") as fp:
                shutil.copyfileobj(fp, self.wfile, length=262144)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, ValueError):
            pass

    def do_GET(self):
        pu = urlparse(self.path)
        path = unquote(pu.path.rstrip("/") or "/")
        qs = parse_qs(pu.query)

        if path in ("/ping", PREFIX + "/ping"):
            return self._send_json({"ok": True, "ts": time.time()})

        if path == "/":
            return self._send_redirect(PREFIX)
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
            return self._send_redirect(auth_url)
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
                    return self._send_redirect(f"{state_origin}{PREFIX}/oauth/sync?data={payload}")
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
            if not (C.EPISODES / ep).is_dir():
                G.ensure_episode_exists(ep)
            if not C.valid_ep(ep):
                return self._send_json({"ok": False, "error": "회차 없음"}, 404)
            if (qs.get("lite") or [""])[0] == "1":
                return self._send_json({
                    "ok": True,
                    "ep": ep,
                    "summary": E.summary(ep),
                    "stages": S.get_stages_state(ep),
                })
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
            rest = [seg for seg in path[len(PREFIX + "/ep/"):].split("/") if seg]
            if rest:
                ep = rest[0]
                q_kw = (qs.get("kw") or [""])[0]
                q_notes = (qs.get("notes") or [""])[0]
                if C.valid_ep(ep) and (q_kw or q_notes or not (C.EPISODES / ep).is_dir()):
                    G.ensure_episode_exists(ep, keyword=q_kw, notes=q_notes)
                if len(rest) == 1:
                    return self._send_html(render_ep_detail(ep))
                if len(rest) >= 2 and rest[1] == "produce":
                    return self._send_html(render_produce(ep))
                if len(rest) >= 2 and rest[1].startswith("produce") and C.valid_ep(ep):
                    return self._send_redirect(f"{PREFIX}/ep/{ep}/produce")

        if path.startswith(PREFIX + "/source_thumb/"):
            fn = Path(path[len(PREFIX + "/source_thumb/"):]).name
            fpath = (C.SOURCE / "thumbs" / fn).resolve()
            if fpath.is_file() and (C.SOURCE / "thumbs").resolve() in fpath.parents:
                return self._serve_static_file(fpath, "image/jpeg", allow_range=False, max_age=86400)
            self.send_error(404)
            return

        if path.startswith(PREFIX + "/source_media/"):
            rel = path[len(PREFIX + "/source_media/"):]
            parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            base = C.SOURCE.resolve()
            fpath = (base / "/".join(parts)).resolve()
            if fpath.is_file() and base in fpath.parents:
                ctype = mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
                return self._serve_static_file(fpath, ctype, allow_range=True, max_age=3600)
            self.send_error(404)
            return

        if path.startswith(PREFIX + "/media/"):
            rel = path[len(PREFIX + "/media/"):]
            parts = [p for p in rel.split("/") if p and p not in (".", "..")]
            if len(parts) >= 2 and C.valid_ep(parts[0]):
                if not (C.EPISODES / parts[0]).is_dir():
                    G.ensure_episode_exists(parts[0])
                base = C.ep_dir(parts[0]).resolve()
                fpath = (base / "/".join(parts[1:])).resolve()
                if fpath.is_file() and (base in fpath.parents or fpath == base):
                    ctype = mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
                    is_vid = ctype.startswith("video/") or ctype.startswith("audio/")
                    return self._serve_static_file(fpath, ctype, allow_range=is_vid, max_age=86400)
            self.send_error(404)
            return

        return self._send_redirect(PREFIX)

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
                sk_cnt_now = SK.summary_for_ui().get("total_loaded_count", 52)
                meta["gen_msg"] = f"클로드코드 마케팅 스킬 {sk_cnt_now}종(손실회피·사람말투·CLICK·TEACH·SCENE·FACTS) 파이프라인으로 다시 생성 중..."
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
                    "message": f"전망이론 손실회피 스킬(ad-loss-aversion·4 U's·서술어 완결)로 새 제목 {len(scored)}개를 생성했습니다!"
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
                GD.sync_confirmed_golden_bank()
                auto_msg = ""
                started_pipeline = False
                all_ready = bool(cfm.get("title") and cfm.get("thumb") and cfm.get("script"))
                if all_ready:
                    E.set_status(ep, "컨펌 완료", "제목 · 썸네일 · 대본 전체 파트 컨펌 완료")
                    threading.Thread(target=G.trigger_youtube_seo_on_confirm, args=(ep,), daemon=True).start()
                    auto_msg += " · 유튜브 SEO 설명·챕터 타임라인·메타태그 자동 생성 시작"
                    if C.get_automation_config().get("auto_edit_on_confirm", True):
                        ok_p, p_msg = S.start_pipeline(ep, 1)
                        if ok_p:
                            started_pipeline = True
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
                    "started_pipeline": started_pipeline,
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
                elif part == "thumb" and val:
                    chosen_tid_now = str(meta.get("chosen_thumb") or "A").upper()
                    src_th = C.ep_dir(ep) / f"thumbnail_{chosen_tid_now}.jpg"
                    if src_th.exists():
                        shutil.copy2(str(src_th), str(C.ep_dir(ep) / "thumbnail.jpg"))
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)
                GD.sync_confirmed_golden_bank()
                if part == "thumb" and val:
                    threading.Thread(target=Y.embed_seo_metadata_into_media, args=(ep,), daemon=True).start()

                part_ko = {"title": "제목", "thumb": "썸네일", "script": "대본 전체 파트"}[part]
                all_ready = bool(cfm.get("title") and cfm.get("thumb") and cfm.get("script"))
                if all_ready:
                    E.set_status(ep, "컨펌 완료", "제목 · 썸네일 · 대본 확정 완료")
                    msg = f"{part_ko} 확정 완료! 유튜브 SEO 패키지 자동 업데이트 중..."
                    threading.Thread(target=G.trigger_youtube_seo_on_confirm, args=(ep,), daemon=True).start()
                    started_pipeline = False
                    if auto_edit:
                        ok_p, p_msg = S.start_pipeline(ep, 1)
                        if ok_p:
                            started_pipeline = True
                            msg += f" ({p_msg})"
                    return self._send_json({"ok": True, "val": val, "all_ready": True, "started_pipeline": started_pipeline, "message": msg})
                if not val and E.summary(ep)["status"] == "컨펌 완료":
                    E.set_status(ep, "컨펌 대기", f"{part_ko} 확정 해제됨")
                return self._send_json({
                    "ok": True,
                    "val": val,
                    "all_ready": False,
                    "started_pipeline": False,
                    "message": f"{part_ko} {'확정 완료!' if val else '확정 해제됨.'}"
                })

            if path == PREFIX + "/api/ep/confirm":
                ep = data.get("ep") or ""
                if not C.valid_ep(ep):
                    return self._send_json({"ok": False, "error": "올바른 회차가 아닙니다."})
                auto_edit = bool(data.get("auto_edit", False))
                new_line = E.set_status(ep, "컨펌 완료", "제목·썸네일·대본 확정")
                meta = G.get_meta(ep)
                cfm = meta.setdefault("confirm", {})
                cfm.update({"title": True, "thumb": True, "script": True})
                meta["auto_edit_on_confirm"] = auto_edit
                G.save_meta(ep, meta)
                GD.sync_confirmed_golden_bank()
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

            if path == PREFIX + "/api/ep/confirm_seo":
                ep = data.get("ep") or ""
                part = str(data.get("part") or "")
                val = bool(data.get("val", True))
                silent = bool(data.get("silent", False))
                if not C.valid_ep(ep) or part not in ("seo_desc", "seo_tags", "seo_comm", "all"):
                    return self._send_json({"ok": False, "error": "회차 또는 SEO 컨펌 항목이 올바르지 않습니다."})
                upd = (
                    {"seo_desc": val, "seo_tags": val, "seo_comm": val}
                    if part == "all"
                    else {part: val}
                )
                if val and any(data.get(k) is not None for k in ("description", "tags", "comment")):
                    pkg_saved = G.save_custom_youtube_seo(
                        ep,
                        description=data.get("description"),
                        tags=data.get("tags"),
                        comment=data.get("comment"),
                        confirm_updates=upd,
                        async_embed=True,
                    )
                    tag_cnt = len(pkg_saved.get("tags") or [])
                else:
                    meta = G.get_meta(ep)
                    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
                    cfm.update(upd)
                    G.save_meta(ep, meta)
                    tag_cnt = len(((meta.get("youtube_metadata") or {}).get("tags")) or [])
                GD.sync_confirmed_golden_bank()
                missing_now = Y.get_missing_upload_confirms(ep)
                label_map = {
                    "seo_desc": "유튜브 설명란",
                    "seo_tags": "보이지 않는 내부 태그",
                    "seo_comm": "고정 첫 댓글",
                    "all": "유튜브 SEO 전체(설명란·내부 태그·고정 댓글)",
                }
                has_mp4 = (C.ep_dir(ep) / "final.mp4").exists()
                msg = "" if silent else (
                    f"{label_map[part]} {'컨펌 완료!' if val else '컨펌 해제됨.'}"
                    + (f" (파일 내부 태그 {tag_cnt}개 반영)" if val and part in ("seo_tags", "all") and has_mp4 and tag_cnt else "")
                    + (" · 전 항목 컨펌 완료" if not missing_now else "")
                )
                return self._send_json({
                    "ok": True,
                    "val": val,
                    "missing": missing_now,
                    "embedded_count": tag_cnt if has_mp4 else 0,
                    "message": msg,
                })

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
                    async_embed=True,
                )
                return self._send_json({
                    "ok": True,
                    "youtube_metadata": pkg,
                    "message": f"{ep.upper()} 유튜브 SEO 설명 · 챕터 · 메타태그({len(pkg.get('tags') or [])}개)를 저장했습니다."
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
    allow_reuse_address = (os.name != "nt")
    daemon_threads = True
    request_queue_size = 64

    def server_bind(self):
        if os.name == "nt":
            import socket as _sock
            if hasattr(_sock, "SO_EXCLUSIVEADDRUSE"):
                try:
                    self.socket.setsockopt(_sock.SOL_SOCKET, _sock.SO_EXCLUSIVEADDRUSE, 1)
                except OSError:
                    pass
        super().server_bind()

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)


def main():
    C.STATE.mkdir(parents=True, exist_ok=True)
    C.LOGS.mkdir(parents=True, exist_ok=True)
    watcher_started = False
    while True:
        try:
            srv = ImmortalThreadingHTTPServer((HOST, PORT), Handler)
            if not watcher_started:
                threading.Thread(target=_drive_auto_watcher_loop, daemon=True).start()
                watcher_started = True
            print(f"Hansung YouTube WebApp listening on http://{HOST}:{PORT}{PREFIX}", flush=True)
            srv.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            break
        except OSError as e:
            if getattr(e, "winerror", None) in (10048, 10013) or getattr(e, "errno", None) in (98, 48, 13):
                return
            traceback.print_exc()
            time.sleep(0.5)
        except Exception:
            traceback.print_exc()
            time.sleep(0.5)


if __name__ == "__main__":
    main()
