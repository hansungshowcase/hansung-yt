# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 채널 OAuth 연동 · 발행 내역 · 공식 API 업로드(videos.insert + thumbnails.set + commentThreads.insert).
- 기존 로직남 채널(youtube-oauth)과 섞이지 않도록 자격 증명 서비스 이름을 'hansung-youtube-oauth' 로 분리한다.
- 단, Google Cloud OAuth 앱(client_id / client_secret)은 hansung-youtube-oauth 에 없을 때 기존 youtube-oauth 의 앱 정보를 기본값으로 재사용해
  대표님이 버튼 한 번으로 한성쇼케이스 유튜브 계정 로그인(OAuth 동의)만 하면 refresh_token 이 발급·저장되게 한다.
"""
import datetime as dt
import email.utils
import http.client
import json
import os
import re
import shutil
import struct
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

from . import common as C
from . import episodes as E
from . import generator as G

POSTY_API_BASE = "https://api.posty.hu"
POSTY_CHANNELS_URL = "https://posty.hu/csatornak-kezeles"
LOGICNAM_YT_POSTY_ID = "cmwbacgbj0111r29k2n7rhw81"  # 로직남 본채널 실수 업로드 방지 식별자
HANSUNG_YT_POSTY_ID = "cmx5eiii20084p88w3j269de3"   # qhdl30@gmail.com 연동 쇼케이스 연구소(@hansungshowcase)
HANSUNG_YT_GOOGLE_EMAIL = "qhdl30@gmail.com"
POSTY_MCP_PREFIX = "mcp__plugin_posty_posty__"

CRED_SERVICE = "hansung-youtube-oauth"
FALLBACK_APP_SERVICE = "youtube-oauth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
THUMB_SET_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
COMMENT_URL = "https://www.googleapis.com/youtube/v3/commentThreads?part=snippet"

OAUTH_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.force-ssl "
    "https://www.googleapis.com/auth/youtube.readonly"
)

ACCOUNT_STATE_FILE = C.STATE / "youtube_account.json"
OAUTH_BACKUP_FILE = C.STATE / "youtube_oauth_persist.json"
PUBLISH_HISTORY_FILE = C.STATE / "publish_history.json"


def _save_oauth_persist(cid, sec, rt):
    if cid and sec and rt:
        C.write_json(OAUTH_BACKUP_FILE, {
            "client_id": cid,
            "client_secret": sec,
            "refresh_token": rt,
            "saved_at": C.now_ko(),
        })


def cred_set(service, user, secret_val):
    """cred.ps1 set 래퍼 (Windows 전용, cred.ps1 없는 다른 PC에서는 조용히 건너뛰고 youtube_oauth_persist.json 사용)."""
    if not secret_val or os.name != "nt" or not C.CRED_PS1.is_file():
        return False
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(C.CRED_PS1), "set", service, user, str(secret_val).strip()],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30
        )
        return r.returncode == 0
    except Exception:
        return False


def get_oauth_client():
    """(client_id, client_secret, refresh_token, app_source) 반환 — 디스크 영구 백업 우선 조회로 PowerShell 지연을 없앤다."""
    persisted = C.read_json(OAUTH_BACKUP_FILE, {}) or {}
    cid = persisted.get("client_id") or os.environ.get("HANSUNG_YT_CLIENT_ID") or C.cred_get(CRED_SERVICE, "client_id") or ""
    sec = persisted.get("client_secret") or os.environ.get("HANSUNG_YT_CLIENT_SECRET") or C.cred_get(CRED_SERVICE, "client_secret") or ""
    app_source = CRED_SERVICE if (cid and sec) else ""
    if not (cid and sec):
        cid = C.cred_get(FALLBACK_APP_SERVICE, "client_id") or ""
        sec = C.cred_get(FALLBACK_APP_SERVICE, "client_secret") or ""
        if cid and sec:
            app_source = FALLBACK_APP_SERVICE
    rt = persisted.get("refresh_token") or os.environ.get("HANSUNG_YT_REFRESH_TOKEN") or C.cred_get(CRED_SERVICE, "refresh_token") or ""
    if cid and sec and rt and not persisted.get("refresh_token"):
        _save_oauth_persist(cid, sec, rt)
    return cid, sec, rt, app_source


def _fetch_access_token(cid, sec, rt):
    data = urllib.parse.urlencode({
        "client_id": cid,
        "client_secret": sec,
        "refresh_token": rt,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch_my_channel(access_token):
    req = urllib.request.Request(
        CHANNELS_URL,
        headers={"Authorization": "Bearer " + access_token}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read().decode("utf-8"))
    items = j.get("items") or []
    if not items:
        return None
    it = items[0]
    sn = it.get("snippet") or {}
    st = it.get("statistics") or {}
    thumbs = sn.get("thumbnails") or {}
    th_url = ((thumbs.get("medium") or thumbs.get("default") or {}).get("url")) or ""
    return {
        "channel_id": it.get("id") or "",
        "title": sn.get("title") or "",
        "custom_url": sn.get("customUrl") or "",
        "description": (sn.get("description") or "")[:200],
        "thumbnail": th_url,
        "subscriber_count": st.get("subscriberCount") or "0",
        "video_count": st.get("videoCount") or "0",
        "view_count": st.get("viewCount") or "0",
    }


_YT_MEM_CACHE = {"at": 0.0, "data": None}
_POSTY_KEY_CACHE = {"loaded": False, "read_key": "", "up_key": "", "post_key": ""}
_POSTY_LIST_CACHE = {"at": 0.0, "res": None}


def _load_posty_keys():
    if not _POSTY_KEY_CACHE["loaded"]:
        hs_key = C.cred_get("posty", "hansung-yt") or ""
        _POSTY_KEY_CACHE["post_key"] = hs_key
        _POSTY_KEY_CACHE["read_key"] = hs_key or C.cred_get("posty", "health-read") or ""
        _POSTY_KEY_CACHE["up_key"] = hs_key or C.cred_get("posty", "api") or ""
        _POSTY_KEY_CACHE["loaded"] = True
    return _POSTY_KEY_CACHE


def _posty_get_integrations(force=False):
    """Posty 공개 API(/public/v1/integrations)로 현재 연결된 전체 채널 목록을 조회한다."""
    now = time.time()
    if not force and _POSTY_LIST_CACHE["res"] is not None and (now - _POSTY_LIST_CACHE["at"] < 120):
        return _POSTY_LIST_CACHE["res"]
    ks = _load_posty_keys()
    read_key = ks["read_key"]
    up_key = ks["up_key"]
    if not read_key:
        res = ([], bool(up_key), "Posty 읽기 키(posty / health-read)가 자격 증명에 없습니다.")
        _POSTY_LIST_CACHE["at"] = now
        _POSTY_LIST_CACHE["res"] = res
        return res
    req = urllib.request.Request(
        POSTY_API_BASE + "/public/v1/integrations",
        headers={"Authorization": read_key, "User-Agent": "hansung-yt/1.0 (posty-check)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            raw = json.loads(r.read().decode("utf-8"))
        ints = raw.get("integrations") if isinstance(raw, dict) else raw
        yt_list = []
        for it in (ints or []):
            if not isinstance(it, dict) or it.get("disabled"):
                continue
            if "youtube" not in str(it.get("identifier") or "").lower():
                continue
            cid = str(it.get("id") or "")
            if not cid:
                continue
            is_hansung = (cid == HANSUNG_YT_POSTY_ID or "hansungshowcase" in str(it.get("profile") or "").lower())
            yt_list.append({
                "id": cid,
                "title": str(it.get("name") or it.get("profile") or "YouTube"),
                "custom_url": str(it.get("profile") or ""),
                "thumbnail": str(it.get("picture") or ""),
                "needs_reconnect": bool(it.get("needsReconnect")),
                "account_email": HANSUNG_YT_GOOGLE_EMAIL if is_hansung else "",
                "is_logicnam": (cid == LOGICNAM_YT_POSTY_ID or "로직남" in str(it.get("name") or "") or "logicnam" in str(it.get("profile") or "").lower()),
            })
        res = (yt_list, bool(up_key), "")
        _POSTY_LIST_CACHE["at"] = now
        _POSTY_LIST_CACHE["res"] = res
        return res
    except Exception as e:
        res = ([], bool(up_key), f"Posty 채널 목록 조회 실패: {type(e).__name__}")
        _POSTY_LIST_CACHE["at"] = now
        _POSTY_LIST_CACHE["res"] = res
        return res


def select_posty_channel(channel_id):
    """업로드 대상 Posty 유튜브 채널 ID를 고정 저장한다."""
    channel_id = str(channel_id or "").strip()
    saved = C.read_json(ACCOUNT_STATE_FILE, {}) or {}
    saved["selected_posty_channel_id"] = channel_id
    C.write_json(ACCOUNT_STATE_FILE, saved)
    _YT_MEM_CACHE["at"] = 0.0
    st = get_account_status(force_check=True)
    if not channel_id:
        return True, "업로드 대상 유튜브 채널 선택을 해제했습니다."
    if st.get("connected"):
        ch = st.get("channel") or {}
        return True, f"Posty 업로드 대상 채널이 '{ch.get('title')}' ({ch.get('custom_url') or ch.get('channel_id')}) 로 설정되었습니다!"
    return False, st.get("note") or "선택한 채널을 확인하지 못했습니다."


def get_account_status(force_check=False):
    """한번 연동된 유튜브 채널(Google OAuth '@한성쇼케이스' 또는 선택된 Posty 채널)이 끊기지 않고 영구 유지되도록 관리한다."""
    now = time.time()
    if not force_check and _YT_MEM_CACHE["data"] is not None and (now - _YT_MEM_CACHE["at"] < 300):
        return _YT_MEM_CACHE["data"]
    cached = C.read_json(ACCOUNT_STATE_FILE, {}) or {}
    if not force_check and cached.get("connected") and cached.get("channel"):
        _YT_MEM_CACHE["at"] = now
        _YT_MEM_CACHE["data"] = cached
        return cached

    selected_id = str(cached.get("selected_posty_channel_id") or "").strip()
    yt_channels, has_upload_key, posty_err = _posty_get_integrations(force=force_check)
    posty_account_ok = (not posty_err) and has_upload_key

    # 1) Posty에서 명시적으로 선택한(또는 qhdl30@gmail.com 한성쇼케이스) 유튜브 채널이 있으면 Posty 모드 사용
    if posty_account_ok:
        if not selected_id:
            hs_hit = next((c for c in yt_channels if c["id"] == HANSUNG_YT_POSTY_ID and not c["needs_reconnect"]), None)
            if hs_hit:
                selected_id = hs_hit["id"]
            else:
                non_logicnam = [c for c in yt_channels if not c["is_logicnam"] and not c["needs_reconnect"]]
                if len(non_logicnam) == 1:
                    selected_id = non_logicnam[0]["id"]
        chosen = next((c for c in yt_channels if c["id"] == selected_id), None)
        if chosen and not chosen.get("needs_reconnect") and not chosen.get("is_logicnam"):
            ch_info = {
                "channel_id": chosen["id"],
                "title": chosen["title"],
                "custom_url": chosen["custom_url"],
                "thumbnail": chosen["thumbnail"],
                "account_email": chosen.get("account_email") or "",
                "via": "Posty",
                "is_logicnam": chosen["is_logicnam"],
            }
            st = {
                "mode": "posty",
                "posty_connected": True,
                "posty_channels": yt_channels,
                "selected_posty_channel_id": chosen["id"],
                "connected": True,
                "has_upload_scope": True,
                "channel": ch_info,
                "note": f"Posty 연결됨 · 업로드 채널: {chosen['title']} ({chosen['custom_url'] or chosen['id']})",
                "checked_at": C.now_ko(),
            }
            C.write_json(ACCOUNT_STATE_FILE, st)
            _YT_MEM_CACHE["at"] = time.time()
            _YT_MEM_CACHE["data"] = st
            return st

    # 2) 기본 및 영구 유지: 이미 연동된 Google OAuth 유튜브 채널('@한성쇼케이스') 확인
    cid, sec, rt, app_source = get_oauth_client()
    has_app = bool(cid and sec)

    if rt and has_app:
        try:
            tok_res = _fetch_access_token(cid, sec, rt)
            if tok_res.get("refresh_token"):
                rt = tok_res["refresh_token"]
                cred_set(CRED_SERVICE, "refresh_token", rt)
            _save_oauth_persist(cid, sec, rt)
            acc_tok = tok_res.get("access_token") or ""
            scope = tok_res.get("scope") or ""
            ch = _fetch_my_channel(acc_tok)
            if ch:
                st = {
                    "mode": "oauth",
                    "posty_connected": posty_account_ok,
                    "posty_channels": yt_channels,
                    "selected_posty_channel_id": "",
                    "connected": True,
                    "has_oauth_app": True,
                    "app_source": app_source,
                    "channel": ch,
                    "scope": scope,
                    "has_upload_scope": ("youtube.upload" in scope or "youtube.force-ssl" in scope or "youtube" in scope),
                    "note": f"연결됨: {ch['title']} ({ch['custom_url'] or ch['channel_id']})",
                    "checked_at": C.now_ko(),
                }
                C.write_json(ACCOUNT_STATE_FILE, st)
                _YT_MEM_CACHE["at"] = time.time()
                _YT_MEM_CACHE["data"] = st
                return st
        except urllib.error.HTTPError as e:
            # 일시적 서버 오류(5xx, 429)일 경우 기존 연결 상태를 끊지 않고 그대로 보존!
            if e.code not in (400, 401) and cached.get("connected") and cached.get("channel"):
                _YT_MEM_CACHE["at"] = time.time()
                _YT_MEM_CACHE["data"] = cached
                return cached
        except Exception:
            # 일시적 네트워크 지연 시에도 기존 연동 상태를 끊지 않고 그대로 유지!
            if cached.get("connected") and cached.get("channel"):
                _YT_MEM_CACHE["at"] = time.time()
                _YT_MEM_CACHE["data"] = cached
                return cached

    # 3) 둘 다 미연동일 때만 안내 반환
    st = {
        "mode": "posty" if posty_account_ok else "oauth",
        "posty_connected": posty_account_ok,
        "posty_channels": yt_channels,
        "selected_posty_channel_id": "",
        "connected": False,
        "has_oauth_app": has_app,
        "app_source": app_source,
        "has_upload_scope": posty_account_ok,
        "channel": None,
        "note": (
            "Posty 계정은 연결되었습니다. 유튜브 채널 OAuth 로그인 또는 Posty 채널 선택을 진행해 주세요."
            if posty_account_ok
            else "한성쇼케이스 유튜브 채널 로그인이 필요합니다."
        ),
        "checked_at": C.now_ko(),
    }
    C.write_json(ACCOUNT_STATE_FILE, st)
    _YT_MEM_CACHE["at"] = time.time()
    _YT_MEM_CACHE["data"] = st
    return st


LOCAL_LOOPBACK_REDIRECT = "http://localhost:47870/hansung/oauth/callback"


def build_oauth_url(redirect_uri="", state=""):
    """한성쇼케이스 유튜브 채널 로그인을 위한 Google OAuth 2.0 인증 URL 생성.
    등록된 Google OAuth 클라이언트(Desktop Loopback)가 허용하는 http://localhost:47870/hansung/oauth/callback 을 사용한다."""
    cid, sec, _, _ = get_oauth_client()
    if not (cid and sec):
        return None, "구글 로그인 앱 설정을 확인해 주세요."
    use_redirect = LOCAL_LOOPBACK_REDIRECT
    params = {
        "client_id": cid,
        "redirect_uri": use_redirect,
        "response_type": "code",
        "scope": OAUTH_SCOPES,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent select_account",
    }
    if state:
        params["state"] = state
    return AUTH_URL + "?" + urllib.parse.urlencode(params), ""


def exchange_code_and_save(code, redirect_uri=""):
    """OAuth callback 의 code 로 refresh_token 을 발급받아 hansung-youtube-oauth 에 저장하고 채널 정보를 확인한다."""
    cid, sec, _, _ = get_oauth_client()
    if not (cid and sec):
        return False, "구글 로그인 설정이 없습니다."
    use_redirect = LOCAL_LOOPBACK_REDIRECT
    data = urllib.parse.urlencode({
        "code": code,
        "client_id": cid,
        "client_secret": sec,
        "redirect_uri": use_redirect,
        "grant_type": "authorization_code",
    }).encode("utf-8")
    try:
        req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            tok = json.loads(r.read().decode("utf-8"))
        rt = tok.get("refresh_token") or ""
        if not rt:
            return False, "refresh_token 이 반환되지 않았습니다. Google 계정 권한 동의 화면에서 다시 시도해 주세요."
        cred_set(CRED_SERVICE, "client_id", cid)
        cred_set(CRED_SERVICE, "client_secret", sec)
        cred_set(CRED_SERVICE, "refresh_token", rt)
        st = get_account_status(force_check=True)
        if st.get("connected"):
            ch = st.get("channel") or {}
            return True, f"유튜브 채널 '{ch.get('title')}' ({ch.get('custom_url') or ch.get('channel_id')}) 연동이 완료되었습니다!"
        return False, st.get("note") or "채널 확인 실패"
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        return False, f"OAuth 토큰 교환 실패 (HTTP {e.code}): {body}"
    except Exception as e:
        return False, f"OAuth 오류: {e}"


def save_manual_credentials(client_id="", client_secret="", refresh_token=""):
    """웹 화면에서 직접 입력한 OAuth 자격 증명을 저장하고 즉시 채널 연동을 검증한다."""
    cid, sec, rt, _ = get_oauth_client()
    new_cid = client_id.strip() or cid
    new_sec = client_secret.strip() or sec
    new_rt = refresh_token.strip() or rt
    if not (new_cid and new_sec):
        return False, "Client ID 와 Client Secret 을 입력해 주세요."
    cred_set(CRED_SERVICE, "client_id", new_cid)
    cred_set(CRED_SERVICE, "client_secret", new_sec)
    if new_rt:
        cred_set(CRED_SERVICE, "refresh_token", new_rt)
    st = get_account_status(force_check=True)
    if new_rt and st.get("connected"):
        ch = st.get("channel") or {}
        return True, f"유튜브 채널 '{ch.get('title')}' 연동 확인 완료!"
    if not new_rt:
        return True, "OAuth Client ID / Secret 을 저장했습니다. 이제 [Google 계정으로 유튜브 채널 연동] 버튼을 눌러 로그인해 주세요."
    return False, st.get("note") or "토큰 검증에 실패했습니다."


def disconnect_account():
    """Posty 선택 채널 초기화 및 기존 OAuth refresh_token 해제."""
    saved = C.read_json(ACCOUNT_STATE_FILE, {}) or {}
    saved["selected_posty_channel_id"] = ""
    C.write_json(ACCOUNT_STATE_FILE, saved)
    if os.name == "nt" and C.CRED_PS1.is_file():
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(C.CRED_PS1), "del", CRED_SERVICE, "refresh_token"],
                capture_output=True, text=True, timeout=15
            )
        except Exception:
            pass
    try:
        if OAUTH_BACKUP_FILE.exists():
            persisted = C.read_json(OAUTH_BACKUP_FILE, {}) or {}
            persisted["refresh_token"] = ""
            C.write_json(OAUTH_BACKUP_FILE, persisted)
    except Exception:
        pass
    _YT_MEM_CACHE["at"] = 0.0
    get_account_status(force_check=True)
    return True, "업로드 대상 유튜브 채널 선택을 해제했습니다."


def build_video_metadata(ep):
    """skills.py(youtube-publishing-and-metadata INDEX · social-seo · hashtag-strategy) 기반 유튜브 제목·설명글(타임라인 챕터)·메타태그·첫 댓글을 생성한다.
    100% 정보성 정책을 유지해 설명글에 전화번호·판매 안내를 넣지 않는다."""
    from . import skills as SK
    from . import stages as S

    s = E.summary(ep)
    meta = G.get_meta(ep)
    md = E.read_script(ep)
    kw = meta.get("keyword") or "업소용 쇼케이스 선택 기준"
    title = (s.get("title") or meta.get("chosen_title") or kw).strip()

    timing_p = C.work_dir(ep) / "section_timing.json"
    sec_timings = C.read_json(timing_p, None) if timing_p.exists() else None
    sk_meta = meta.get("youtube_metadata") if isinstance(meta.get("youtube_metadata"), dict) else None
    if not sk_meta or not sk_meta.get("description"):
        secs = S._parse_script_sections_full(md)
        sk_meta = SK.build_youtube_metadata_from_skills(
            ep,
            title,
            kw,
            [{"idx": sec.get("idx", i), "title": sec.get("heading", ""), "speech": sec.get("dialogue", "")} for i, sec in enumerate(secs)],
            section_timings=sec_timings,
        )

    desc = str(sk_meta.get("description") or "").strip()
    if str(sk_meta.get("seo_mode") or "") != "custom_edited":
        desc = SK.format_youtube_description_readable(desc)
    comment = str(sk_meta.get("comment") or "").strip() or SK.DEFAULT_PINNED_COMMENT
    tags = G._normalize_tags_within_limit(sk_meta.get("tags") or [], fallback_tags=[kw, "업소용 쇼케이스", "업소용 냉장고"])
    chapters = list(sk_meta.get("chapters") or [])
    timing_source = str(sk_meta.get("timing_source") or ("실측 내레이션 시각 기준" if sec_timings else "대본 분량 추정 시각"))

    return {
        "title": title[:100],
        "keyword": kw,
        "description": desc,
        "comment": comment,
        "tags": tags,
        "chapters": chapters,
        "timing_source": timing_source,
        "seo_mode": str(sk_meta.get("seo_mode") or "deterministic"),
        "categoryId": str(sk_meta.get("category_id") or "27"),
    }


_MP4_CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf"}
_EMBED_PROBE_CACHE = {}


def _xtra_prop_utf16(prop_name, vals):
    nb = prop_name.encode("ascii")
    v_parts = bytearray()
    for v in vals:
        s_val = str(v or "").strip()
        if not s_val:
            continue
        vb = (s_val + "\x00").encode("utf-16-le")
        v_parts.extend(struct.pack(">IH", 6 + len(vb), 8) + vb)
    body = struct.pack(">I", len(nb)) + nb + struct.pack(">I", len(vals)) + bytes(v_parts)
    return struct.pack(">I", 4 + len(body)) + body


def _shift_mp4_chunk_offsets(buf, start, end, delta):
    pos = start
    while pos + 8 <= end:
        sz = struct.unpack_from(">I", buf, pos)[0]
        bt = bytes(buf[pos + 4:pos + 8])
        hdr = 8
        if sz == 1:
            sz = struct.unpack_from(">Q", buf, pos + 8)[0]
            hdr = 16
        elif sz == 0:
            sz = end - pos
        if sz < hdr or pos + sz > end:
            break
        if bt in _MP4_CONTAINER_BOXES:
            _shift_mp4_chunk_offsets(buf, pos + hdr, pos + sz, delta)
        elif bt == b"stco":
            cnt = struct.unpack_from(">I", buf, pos + hdr + 4)[0]
            base = pos + hdr + 8
            for i in range(cnt):
                old_off = struct.unpack_from(">I", buf, base + i * 4)[0]
                struct.pack_into(">I", buf, base + i * 4, old_off + delta)
        elif bt == b"co64":
            cnt = struct.unpack_from(">I", buf, pos + hdr + 4)[0]
            base = pos + hdr + 8
            for i in range(cnt):
                old_off = struct.unpack_from(">Q", buf, base + i * 8)[0]
                struct.pack_into(">Q", buf, base + i * 8, old_off + delta)
        pos += sz


def _inject_mp4_xtra_faststart_safe(mp4_p, tags_list, subtitle=""):
    """MP4 moov/udta 안에 Microsoft Xtra 박스(WM/Category, WM/SubTitle)를 무손실 삽입해 Windows 파일 속성 > 자세히 > 태그에도 표시되게 한다."""
    raw = bytearray(Path(mp4_p).read_bytes())
    pos = 0
    moov_pos, moov_sz, mdat_pos = -1, 0, -1
    while pos + 8 <= len(raw):
        sz = struct.unpack_from(">I", raw, pos)[0]
        bt = bytes(raw[pos + 4:pos + 8])
        if sz == 1:
            sz = struct.unpack_from(">Q", raw, pos + 8)[0]
        elif sz == 0:
            sz = len(raw) - pos
        if sz < 8:
            break
        if bt == b"moov":
            moov_pos, moov_sz = pos, sz
        elif bt == b"mdat" and mdat_pos < 0:
            mdat_pos = pos
        pos += sz
    if moov_pos < 0 or not tags_list:
        return

    clean_tags = [str(t).strip() for t in tags_list if str(t).strip()]
    if not clean_tags:
        return
    xtra_payload = _xtra_prop_utf16("WM/Category", clean_tags)
    if subtitle:
        xtra_payload += _xtra_prop_utf16("WM/SubTitle", [str(subtitle).strip()])
    xtra_box = struct.pack(">I4s", 8 + len(xtra_payload), b"Xtra") + xtra_payload

    moov_buf = bytearray(raw[moov_pos:moov_pos + moov_sz])
    c_pos = 8
    udta_pos, udta_sz = -1, 0
    while c_pos + 8 <= len(moov_buf):
        csz = struct.unpack_from(">I", moov_buf, c_pos)[0]
        cbt = bytes(moov_buf[c_pos + 4:c_pos + 8])
        if cbt == b"udta":
            udta_pos, udta_sz = c_pos, csz
            break
        if csz < 8:
            break
        c_pos += csz

    if udta_pos >= 0:
        u_children = bytearray()
        up = udta_pos + 8
        u_end = udta_pos + udta_sz
        while up + 8 <= u_end:
            usz = struct.unpack_from(">I", moov_buf, up)[0]
            ubt = bytes(moov_buf[up + 4:up + 8])
            if usz < 8:
                break
            if ubt != b"Xtra":
                u_children.extend(moov_buf[up:up + usz])
            up += usz
        new_udta = struct.pack(">I4s", 8 + len(u_children) + len(xtra_box), b"udta") + bytes(u_children) + xtra_box
        delta = len(new_udta) - udta_sz
        moov_buf[udta_pos:udta_pos + udta_sz] = new_udta
    else:
        new_udta = struct.pack(">I4s", 8 + len(xtra_box), b"udta") + xtra_box
        delta = len(new_udta)
        moov_buf.extend(new_udta)

    struct.pack_into(">I", moov_buf, 0, len(moov_buf))
    if mdat_pos > moov_pos and delta != 0:
        _shift_mp4_chunk_offsets(moov_buf, 8, len(moov_buf), delta)

    Path(mp4_p).write_bytes(bytes(raw[:moov_pos]) + bytes(moov_buf) + bytes(raw[moov_pos + moov_sz:]))


def _embed_jpeg_exif_lossless(jpg_path, title, subject, tags_list, comment):
    """JPEG 픽셀 재압축 없이 APP1 EXIF 헤더(XPTitle, XPSubject, XPKeywords, XPComment)만 무손실 삽입한다."""
    p = Path(jpg_path)
    if not p.exists() or p.stat().st_size < 256:
        return False
    data = p.read_bytes()
    if data[:2] != b"\xff\xd8":
        return False
    from PIL import Image
    exif = Image.Exif()
    if title:
        exif[0x9C9B] = (title[:120] + "\x00").encode("utf-16-le")
    if comment:
        exif[0x9C9C] = (comment[:240] + "\x00").encode("utf-16-le")
    if tags_list:
        exif[0x9C9E] = ("; ".join(tags_list[:25]) + "\x00").encode("utf-16-le")
    if subject:
        exif[0x9C9F] = (subject[:120] + "\x00").encode("utf-16-le")
    exif_bytes = exif.tobytes()  # starts with b'Exif\x00\x00'
    app1_seg = b"\xff\xe1" + struct.pack(">H", 2 + len(exif_bytes)) + exif_bytes

    # 기존 APP1 Exif 세그먼트만 제거 후 SOI 직후에 무손실 삽입
    out = bytearray(b"\xff\xd8")
    out.extend(app1_seg)
    idx = 2
    n = len(data)
    while idx + 4 <= n and data[idx] == 0xFF:
        marker = data[idx + 1]
        if marker == 0xDA:  # SOS (Start of Scan) 이후는 이미지 비트스트림 원본 그대로 복사
            break
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
            out.extend(data[idx:idx + 2])
            idx += 2
            continue
        seg_len = struct.unpack_from(">H", data, idx + 2)[0]
        seg_end = idx + 2 + seg_len
        if not (marker == 0xE1 and data[idx + 4:idx + 10] == b"Exif\x00\x00"):
            out.extend(data[idx:seg_end])
        idx = seg_end
    out.extend(data[idx:])
    tmp_p = p.with_suffix(".exif_tmp.jpg")
    tmp_p.write_bytes(bytes(out))
    os.replace(str(tmp_p), str(p))
    return True


def sync_chosen_thumbnail(ep):
    """meta.json 의 chosen_thumb(A/B/C) 시안 파일이 항상 episodes/<ep>/thumbnail.jpg 와 일치하도록 동기화한다."""
    if not C.valid_ep(ep):
        return None
    ed = C.ep_dir(ep)
    meta = G.get_meta(ep)
    chosen = str(meta.get("chosen_thumb") or "A").strip().upper()
    src = ed / f"thumbnail_{chosen}.jpg"
    dst = ed / "thumbnail.jpg"
    if src.exists():
        if not dst.exists() or src.read_bytes() != dst.read_bytes():
            shutil.copy2(str(src), str(dst))
    return dst if dst.exists() else None


import threading as _yt_threading
_EMBED_LOCK = _yt_threading.Lock()


def embed_seo_metadata_into_media(ep):
    """업로드 전 final.mp4(MP4 컨테이너 ilst + Windows Xtra 태그) 및 썸네일 JPG(EXIF XPKeywords) 파일 내부에 보이지 않는 영상 SEO 태그를 무손실 삽입한다."""
    if not C.valid_ep(ep):
        return {"ok": False, "mp4_embedded": False, "thumb_embedded": False, "tag_count": 0, "tags": []}
    with _EMBED_LOCK:
        sync_chosen_thumbnail(ep)
        pkg = build_video_metadata(ep)
        title = str(pkg.get("title") or "").strip()[:100]
        kw = str(pkg.get("keyword") or title).strip()[:100]
        desc = str(pkg.get("description") or "").strip()
        tags = [str(t).strip() for t in (pkg.get("tags") or []) if str(t).strip()]
        kw_csv = ", ".join(tags)
        first_para = desc.split("\n\n")[0].replace("\n", " ").strip()[:240] if desc else title

        ed = C.ep_dir(ep)
        final_mp4 = ed / "final.mp4"
        mp4_ok = False
        flags = 0x08000000 if os.name == "nt" else 0

        if final_mp4.exists() and final_mp4.stat().st_size > 10_000 and tags:
            cur_probe = probe_embedded_seo_metadata(ep)
            if cur_probe.get("embedded") and cur_probe.get("keywords") == kw_csv and cur_probe.get("title") == title:
                mp4_ok = True
            else:
                orig_mtime = final_mp4.stat().st_mtime
                tmp_mp4 = ed / f"_seo_tag_tmp_{os.getpid()}.mp4"
                try:
                    subprocess.run(
                        [
                            C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                            "-i", str(final_mp4), "-map", "0", "-c", "copy", "-movflags", "+faststart",
                            "-metadata", f"title={title}",
                            "-metadata", f"subtitle={kw}",
                            "-metadata", f"keywords={kw_csv}",
                            "-metadata", f"comment={kw_csv}",
                            "-metadata", f"description={first_para}",
                            "-metadata", f"synopsis={desc[:1500]}",
                            "-metadata", "genre=Education",
                            "-metadata:s:v:0", "language=kor",
                            "-metadata:s:a:0", "language=kor",
                            str(tmp_mp4),
                        ],
                        check=True, env=C.env(), timeout=45, creationflags=flags,
                    )
                    _inject_mp4_xtra_faststart_safe(tmp_mp4, tags, subtitle=kw)
                    os.replace(str(tmp_mp4), str(final_mp4))
                    try:
                        os.utime(str(final_mp4), (orig_mtime, orig_mtime))
                    except Exception:
                        pass
                    _EMBED_PROBE_CACHE.pop(ep, None)
                    mp4_ok = True
                except Exception:
                    tmp_mp4.unlink(missing_ok=True)

        thumb_ok = False
        for tn in ("thumbnail.jpg", "thumbnail_A.jpg", "thumbnail_B.jpg", "thumbnail_C.jpg"):
            tp = ed / tn
            if tp.exists():
                try:
                    if _embed_jpeg_exif_lossless(tp, title=title, subject=kw, tags_list=tags, comment=first_para) and tn == "thumbnail.jpg":
                        thumb_ok = True
                except Exception:
                    pass

        return {
            "ok": mp4_ok or thumb_ok,
            "mp4_embedded": mp4_ok,
            "thumb_embedded": thumb_ok,
            "tag_count": len(tags),
            "tags": tags,
            "title": title,
        }


def probe_embedded_seo_metadata(ep):
    """실제 final.mp4 파일 내부 컨테이너에 삽입된 보이지 않는 메타태그(keywords, title 등)를 ffprobe로 실측 검증해 반환한다."""
    ed = C.ep_dir(ep)
    final_mp4 = ed / "final.mp4"
    if not final_mp4.exists() or final_mp4.stat().st_size < 10_000:
        return {"embedded": False, "tag_count": 0, "keywords": "", "title": ""}
    st = final_mp4.stat()
    cache_key = (st.st_mtime_ns, st.st_size)
    cached = _EMBED_PROBE_CACHE.get(ep)
    if cached and cached[0] == cache_key:
        return cached[1]
    ffprobe = str(Path(C.ffmpeg()).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe"))
    flags = 0x08000000 if os.name == "nt" else 0
    try:
        r = subprocess.run(
            [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(final_mp4)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, creationflags=flags,
        )
        fmt_tags = (json.loads(r.stdout or "{}").get("format") or {}).get("tags") or {}
        kw_raw = str(fmt_tags.get("keywords") or fmt_tags.get("comment") or "").strip()
        kw_list = [x.strip() for x in kw_raw.split(",") if x.strip()]
        res = {
            "embedded": bool(kw_list),
            "tag_count": len(kw_list),
            "keywords": kw_raw,
            "tags": kw_list,
            "title": str(fmt_tags.get("title") or "").strip(),
        }
    except Exception:
        res = {"embedded": False, "tag_count": 0, "keywords": "", "tags": [], "title": ""}
    _EMBED_PROBE_CACHE[ep] = (cache_key, res)
    return res


def get_publish_record(ep):
    """회차별 발행 기록 조회."""
    hist = C.read_json(PUBLISH_HISTORY_FILE, {}) or {}
    rec = hist.get(ep) or {}
    meta = G.get_meta(ep)
    yt_meta = meta.get("youtube") or {}
    merged = dict(yt_meta)
    merged.update(rec)
    return merged


def save_publish_record(ep, info):
    """회차별 발행 기록을 publish_history.json 과 episodes/<ep>/meta.json 양쪽에 저장."""
    hist = C.read_json(PUBLISH_HISTORY_FILE, {}) or {}
    cur = hist.get(ep) or {}
    cur.update(info)
    cur["updated_at"] = C.now_ko()
    hist[ep] = cur
    C.write_json(PUBLISH_HISTORY_FILE, hist)

    meta = G.get_meta(ep)
    yt = meta.get("youtube") or {}
    yt.update(cur)
    meta["youtube"] = yt
    G.save_meta(ep, meta)
    return cur


def list_publish_history():
    """모든 회차의 제작·컨펌·유튜브 발행 상태를 최신 회차 순으로 반환."""
    eps = list(reversed(E.list_eps()))
    out = []
    for ep in eps:
        s = E.summary(ep)
        meta = G.get_meta(ep)
        cfm = meta.get("confirm") or {}
        c_cnt = sum([bool(cfm.get("title")), bool(cfm.get("thumb")), bool(cfm.get("script"))])
        rec = get_publish_record(ep)
        pkg = build_video_metadata(ep)

        vid = rec.get("video_id") or ""
        url = rec.get("url") or (f"https://youtu.be/{vid}" if vid else "")
        studio_url = f"https://studio.youtube.com/video/{vid}/edit" if vid else ""
        yt_state = rec.get("state") or ("published" if url else ("ready" if s["has_final"] else "pending"))

        out.append({
            "ep": ep,
            "title": rec.get("title") or s["title"] or pkg["title"],
            "ep_status": s["status"],
            "ep_kind": s["kind"],
            "confirm_cnt": c_cnt,
            "has_thumb": s["has_thumb"],
            "has_final": s["has_final"],
            "chars": s["chars"],
            "mtime": int(s["mtime"] or time.time()),
            "yt_state": yt_state,  # published | uploading | ready | pending | failed
            "video_id": vid,
            "url": url,
            "studio_url": studio_url,
            "privacy": rec.get("privacy") or "unlisted",
            "published_at": rec.get("published_at") or "",
            "thumb_set": bool(rec.get("thumb_set")),
            "comment_id": rec.get("comment_id") or "",
            "error": rec.get("error") or "",
            "description": rec.get("description") or pkg["description"],
            "comment": rec.get("comment") or pkg["comment"],
            "tags": rec.get("tags") or pkg["tags"],
            "chapters": pkg.get("chapters") or [],
            "timing_source": pkg.get("timing_source") or "",
        })
    return out


POSTY_MAX_UPLOAD_BYTES = 88 * 1024 * 1024  # Cloudflare 100MB 제한 여유 안전선 (88 MiB)


def _ensure_posty_mp4_under_limit(mp4_path, ep=""):
    """Posty Cloudflare 100MB 업로드 제한(HTTP 413)을 넘지 않도록 >88MiB 영상은 1080p30 고화질 그대로 82MiB 이하로 최적화 후 내부 SEO 태그를 보존한다."""
    p = Path(mp4_path)
    if p.suffix.lower() != ".mp4" or not p.exists() or p.stat().st_size <= POSTY_MAX_UPLOAD_BYTES:
        return p
    ffprobe = str(Path(C.ffmpeg()).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe"))
    flags = 0x08000000 if os.name == "nt" else 0
    dur = 360.0
    try:
        r_pr = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(p)],
            capture_output=True, text=True, timeout=10, creationflags=flags,
        )
        dur = max(30.0, float((r_pr.stdout or "360").strip()))
    except Exception:
        pass
    target_kbps = min(2000, max(900, int((82 * 8 * 1024) / dur) - 196))
    tmp_opt = p.with_name(f"_posty_opt_{os.getpid()}.mp4")
    try:
        subprocess.run(
            [
                C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(p), "-map", "0:v:0", "-map", "0:a:0",
                "-map_metadata", "0",
                "-c:v", "libx264", "-preset", "fast", "-crf", "21",
                "-maxrate", f"{target_kbps}k", "-bufsize", f"{target_kbps * 2}k",
                "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
                str(tmp_opt),
            ],
            check=True, env=C.env(), timeout=240, creationflags=flags,
        )
        os.replace(str(tmp_opt), str(p))
        if ep and C.valid_ep(ep):
            embed_seo_metadata_into_media(ep)
    finally:
        tmp_opt.unlink(missing_ok=True)
    return p


def _posty_upload_file_direct(file_path, ep=""):
    """Posty 공개 API(POST /public/v1/upload)로 영상(.mp4) 또는 썸네일(.jpg/.png)을 직접 업로드하고 {id, path, server_date}를 반환한다."""
    ks = _load_posty_keys()
    key = ks["post_key"] or ks["up_key"]
    if not key:
        raise RuntimeError("Posty 미디어 업로드 키(posty / hansung-yt)가 자격 증명에 없습니다.")
    p = _ensure_posty_mp4_under_limit(file_path, ep=ep)
    ext = p.suffix.lower()
    ctype = "video/mp4" if ext == ".mp4" else ("image/png" if ext == ".png" else "image/jpeg")
    data = p.read_bytes()
    bnd = "----hansungyt" + uuid.uuid4().hex
    fname = f"hy_{re.sub(r'[^A-Za-z0-9_.-]', '_', p.stem)[:50] or 'media'}{ext}"
    body = (
        f'--{bnd}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode("ascii")
        + data
        + f"\r\n--{bnd}--\r\n".encode("ascii")
    )
    u = urlparse(POSTY_API_BASE + "/public/v1/upload")
    timeout_total = max(90, len(data) // (1024 * 1024) * 3) if ext == ".mp4" else 120
    conn = http.client.HTTPSConnection(u.netloc, timeout=35)
    t0 = time.time()
    chunk_sz = 256 * 1024

    def _chunks():
        for i in range(0, len(body), chunk_sz):
            if time.time() - t0 > timeout_total:
                raise TimeoutError(f"Posty 파일 업로드 제한시간({timeout_total}초) 초과")
            yield body[i:i + chunk_sz]

    try:
        conn.request(
            "POST",
            u.path,
            body=_chunks(),
            headers={
                "Authorization": key,
                "Content-Type": "multipart/form-data; boundary=" + bnd,
                "Content-Length": str(len(body)),
                "Accept": "application/json",
                "User-Agent": "hansung-yt/1.0 (posty-direct-upload)",
            },
        )
        conn.sock.settimeout(max(35, timeout_total - (time.time() - t0)))
        resp = conn.getresponse()
        st_code, raw = resp.status, resp.read()
        srv_date = resp.getheader("Date") or ""
    finally:
        conn.close()

    if st_code >= 300:
        raise RuntimeError(f"Posty 미디어 업로드 실패 (HTTP {st_code}): {raw[:200].decode('utf-8', 'replace')}")
    js = json.loads(raw.decode("utf-8"))
    if not js.get("id") or not str(js.get("path") or "").startswith("https://"):
        raise RuntimeError("Posty 업로드 응답에 id/path 가 없습니다.")
    js["_server_date"] = srv_date
    return js


def _desc_to_posty_html(text):
    from html import escape
    lines = [ln.strip() for ln in str(text or "").replace("\r", "").split("\n")]
    return "".join(f"<p>{escape(ln)}</p>" if ln else "<p><br></p>" for ln in lines)


def _parse_upload_tags(tags, default_tags):
    if tags is None or tags == "":
        return G._normalize_tags_within_limit(default_tags or [])
    if isinstance(tags, str):
        raw = [t.strip() for t in re.split(r"[,\n]+", tags) if t.strip()]
    else:
        raw = [str(t).strip() for t in tags if str(t).strip()]
    return G._normalize_tags_within_limit(raw, fallback_tags=default_tags if not raw else None)


def _posty_create_post_rest(post_key, body_dict):
    """Posty 공개 REST API(POST /public/v1/posts)로 게시물을 즉시 발행한다."""
    req = urllib.request.Request(
        POSTY_API_BASE + "/public/v1/posts",
        data=json.dumps(body_dict, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": post_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "hansung-yt/1.0 (posty-publish)",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8"))


def _posty_poll_release_url(post_key, post_id, now_utc, max_wait_sec=95):
    """발행 직후 YouTube 실제 영상 URL(releaseURL)이 생성될 때까지 최대 max_wait_sec 동안 조회한다."""
    s_iso = (now_utc - dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    e_iso = (now_utc + dt.timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    deadline = time.time() + max_wait_sec
    last_state = ""
    while time.time() < deadline:
        time.sleep(6)
        try:
            rq = urllib.request.Request(
                f"{POSTY_API_BASE}/public/v1/posts?startDate={s_iso}&endDate={e_iso}",
                headers={"Authorization": post_key, "Accept": "application/json", "User-Agent": "hansung-yt/1.0"},
            )
            with urllib.request.urlopen(rq, timeout=12) as rs:
                d = json.loads(rs.read().decode("utf-8"))
            posts = d.get("posts") if isinstance(d, dict) else d
            hit = next((p for p in (posts or []) if str(p.get("id") or "") == str(post_id)), None)
            if hit:
                last_state = str(hit.get("state") or "")
                rel_url = str(hit.get("releaseURL") or "").strip()
                if rel_url.startswith("http"):
                    return rel_url, last_state
                if last_state == "ERROR":
                    return "", "ERROR"
        except Exception:
            pass
    return "", last_state


def upload_episode_via_posty(ep, channel_info, privacy="unlisted", title="", description="", comment="", tags=None):
    """Posty 공식 REST API(POST /public/v1/upload + /public/v1/posts)로 지정된 쇼케이스 연구소 유튜브 채널에 영상·썸네일·SEO 설명·숨김 태그·첫 댓글을 즉시 발행한다."""
    if channel_info.get("is_logicnam") or channel_info.get("channel_id") == LOGICNAM_YT_POSTY_ID:
        return False, "안전 차단: 로직남 본채널(@logicnam_ai)로는 한성쇼케이스 영상을 업로드할 수 없습니다."
    ks = _load_posty_keys()
    post_key = ks["post_key"]
    if not post_key:
        return False, "Posty 발행 전용 API 키(posty / hansung-yt)가 자격 증명에 없습니다."

    ed = C.ep_dir(ep)
    sync_chosen_thumbnail(ep)
    final_mp4 = ed / "final.mp4"
    th_p = ed / "thumbnail.jpg"
    pkg = build_video_metadata(ep)
    up_title = (title or pkg["title"]).strip()[:100]
    up_desc = (description or pkg["description"]).strip()
    up_comment = (comment or pkg["comment"]).strip()
    up_tags = _parse_upload_tags(tags, pkg.get("tags"))
    if privacy not in ("private", "unlisted", "public"):
        privacy = "unlisted"

    save_publish_record(ep, {
        "state": "uploading",
        "title": up_title,
        "description": up_desc,
        "comment": up_comment,
        "tags": up_tags,
        "privacy": privacy,
        "via": "Posty",
        "channel_title": channel_info.get("title") or "",
        "error": "",
    })

    try:
        vid_media = _posty_upload_file_direct(final_mp4, ep=ep)
        th_media = _posty_upload_file_direct(th_p, ep=ep) if th_p.exists() else None

        srv_date_str = vid_media.get("_server_date") or ""
        try:
            now_utc = email.utils.parsedate_to_datetime(srv_date_str).astimezone(dt.timezone.utc) if srv_date_str else dt.datetime.now(dt.timezone.utc)
        except Exception:
            now_utc = dt.datetime.now(dt.timezone.utc)
        when_utc = now_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")

        yt_settings = {
            "__type": "youtube",
            "title": up_title,
            "type": privacy,
            "selfDeclaredMadeForKids": "no",
            "tags": [{"value": t, "label": t} for t in up_tags[:22]],
        }
        if th_media:
            yt_settings["thumbnail"] = {"id": str(th_media["id"]), "path": str(th_media["path"])}

        main_val = {
            "content": _desc_to_posty_html(up_desc),
            "image": [{"id": str(vid_media["id"]), "path": str(vid_media["path"])}],
        }
        val_with_comment = [main_val]
        if up_comment:
            val_with_comment.append({
                "content": _desc_to_posty_html(up_comment),
                "image": [],
            })

        def _make_body(val_list, post_type="now", pub_date=when_utc):
            return {
                "type": post_type,
                "date": pub_date,
                "shortLink": False,
                "tags": [],
                "posts": [{
                    "integration": {"id": channel_info["channel_id"]},
                    "value": val_list,
                    "settings": yt_settings,
                }],
            }

        comment_included = bool(up_comment)
        scheduled_fallback_date = ""
        try:
            created_res = _posty_create_post_rest(post_key, _make_body(val_with_comment))
        except urllib.error.HTTPError as he1:
            err1 = he1.read().decode("utf-8", "replace")
            m_next_day = re.search(r"next day with room is (\d{4}-\d{2}-\d{2})", err1)
            if m_next_day:
                # Posty 공용 YouTube 일일 쿼터 소진 시 다음 쿼터 리셋 직후(08:05 UTC = 00:05 PST)로 자동 예약
                scheduled_fallback_date = f"{m_next_day.group(1)}T08:05:00.000Z"
                try:
                    created_res = _posty_create_post_rest(post_key, _make_body(val_with_comment, "schedule", scheduled_fallback_date))
                except urllib.error.HTTPError:
                    comment_included = False
                    created_res = _posty_create_post_rest(post_key, _make_body([main_val], "schedule", scheduled_fallback_date))
            elif up_comment and he1.code == 400:
                comment_included = False
                created_res = _posty_create_post_rest(post_key, _make_body([main_val]))
            else:
                raise RuntimeError(f"HTTP {he1.code}: {err1[:240]}")

        first_item = created_res[0] if isinstance(created_res, list) and created_res else (created_res if isinstance(created_res, dict) else {})
        post_id = str(first_item.get("postId") or first_item.get("id") or f"hansung-{ep}-{int(time.time())}")

        if scheduled_fallback_date:
            rel_url, final_state = "", "QUEUE"
        else:
            rel_url, final_state = _posty_poll_release_url(post_key, post_id, now_utc, max_wait_sec=90)
        if final_state == "ERROR":
            raise RuntimeError("Posty 발행 처리 중 YouTube 측 오류(state=ERROR)가 발생했습니다.")

        post_url = rel_url or "https://posty.hu/naptar"
        save_publish_record(ep, {
            "state": "published",
            "video_id": post_id,
            "url": post_url,
            "privacy": privacy,
            "published_at": C.now_ko(),
            "thumb_set": bool(th_media),
            "comment_id": "posty_comment" if comment_included else "",
            "via": "Posty",
            "channel_title": channel_info.get("title") or "",
            "error": "",
        })
        priv_ko = {"public": "전체 공개", "unlisted": "일부공개", "private": "비공개"}.get(privacy, privacy)
        E.set_status(ep, "업로드 완료", f"쇼케이스 연구소 유튜브 {priv_ko} 업로드 완료 ({post_url})")
        return True, f"{ep.upper()} 유튜브 [{priv_ko}] 업로드 완료! (채널: {channel_info.get('title')} · {post_url})"
    except urllib.error.HTTPError as he:
        err_msg = f"HTTP {he.code}: {he.read().decode('utf-8', 'replace')[:220]}"
        save_publish_record(ep, {"state": "failed", "error": err_msg})
        return False, f"Posty 유튜브 업로드 오류: {err_msg}"
    except Exception as e:
        save_publish_record(ep, {"state": "failed", "error": str(e)[:200]})
        return False, f"Posty 유튜브 업로드 오류: {e}"


def get_missing_upload_confirms(ep):
    """유튜브 업로드 전 반드시 확정되어야 하는 항목(제목·썸네일·대본·완성영상·설명란·검색태그·고정댓글) 중 미완료 목록을 반환한다."""
    if not C.valid_ep(ep):
        return ["회차 정보"]
    meta = G.get_meta(ep)
    cfm = meta.get("confirm") or {}
    final_mp4 = C.ep_dir(ep) / "final.mp4"
    missing = []
    if not cfm.get("title"):
        missing.append("제목")
    if not cfm.get("thumb"):
        missing.append("썸네일")
    if not cfm.get("script"):
        missing.append("대본")
    if not final_mp4.exists():
        missing.append("완성 영상(제작 미완료)")
    if not cfm.get("seo_desc"):
        missing.append("유튜브 설명란")
    if not cfm.get("seo_tags"):
        missing.append("보이지 않는 내부 태그")
    if not cfm.get("seo_comm"):
        missing.append("고정 첫 댓글")
    return missing


def upload_episode_to_youtube(ep, privacy="unlisted", title="", description="", comment="", tags=None, require_confirm=True):
    """모든 컨펌이 완료된 경우에만 Posty 채널 또는 Google OAuth 로 업로드한다."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    meta_ep = G.get_meta(ep)
    if require_confirm and not meta_ep.get("full_auto"):
        missing = get_missing_upload_confirms(ep)
        if missing:
            return False, f"컨펌되지 않은 항목이 있습니다: {', '.join(missing)} — 먼저 모두 컨펌해 주세요."
    ed = C.ep_dir(ep)
    final_mp4 = ed / "final.mp4"
    if not final_mp4.exists():
        return False, f"{ep.upper()} 의 최종 영상(final.mp4)이 아직 생성되지 않았습니다. 먼저 [제작 8단계]를 완료해 주세요."

    # 업로드 직전 확정된 제목·설명·보이지 않는 내부 SEO 메타태그를 final.mp4 및 thumbnail.jpg 파일 내부에 무손실 동기화 삽입
    try:
        if any([title, description, comment, tags is not None]):
            G.save_custom_youtube_seo(
                ep,
                description=description if description else None,
                tags=tags if tags is not None else None,
                comment=comment if comment else None,
            )
        embed_seo_metadata_into_media(ep)
    except Exception:
        pass

    st = get_account_status(force_check=True)
    if st.get("mode") == "posty":
        if not st.get("connected") or not st.get("channel"):
            return False, "Posty 계정은 연결되었지만 업로드할 유튜브 채널이 아직 선택되지 않았습니다. [계정 연결] 메뉴에서 한성쇼케이스 유튜브 채널을 선택해 주세요."
        return upload_episode_via_posty(ep, st["channel"], privacy=privacy, title=title, description=description, comment=comment, tags=tags)

    cid, sec, rt, _ = get_oauth_client()
    if not (cid and sec and rt):
        return False, "한성쇼케이스 유튜브 채널 OAuth 연동이 되어 있지 않습니다. [계정 · 엔진 연동] 메뉴에서 채널을 먼저 연동해 주세요."

    pkg = build_video_metadata(ep)
    up_title = (title or pkg["title"]).strip()[:100]
    up_desc = (description or pkg["description"]).strip()
    up_comment = (comment or pkg["comment"]).strip()
    up_tags = _parse_upload_tags(tags, pkg.get("tags"))
    if privacy not in ("private", "unlisted", "public"):
        privacy = "unlisted"

    save_publish_record(ep, {
        "state": "uploading",
        "title": up_title,
        "description": up_desc,
        "comment": up_comment,
        "tags": up_tags,
        "privacy": privacy,
        "error": "",
    })

    try:
        tok_res = _fetch_access_token(cid, sec, rt)
        acc_tok = tok_res["access_token"]
        video_bytes = final_mp4.read_bytes()

        # 1) Resumable upload 세션 시작 (제목 + 챕터 포함 SEO 설명란 + 검색 메타태그 최대 22개)
        meta_body = {
            "snippet": {
                "title": up_title,
                "description": up_desc,
                "tags": up_tags,
                "categoryId": pkg["categoryId"],
                "defaultLanguage": "ko",
                "defaultAudioLanguage": "ko",
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        init_req = urllib.request.Request(
            UPLOAD_URL,
            data=json.dumps(meta_body).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": "Bearer " + acc_tok,
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(len(video_bytes)),
                "X-Upload-Content-Type": "video/mp4",
            },
        )
        with urllib.request.urlopen(init_req, timeout=30) as init_resp:
            upload_loc = init_resp.headers.get("Location")
        if not upload_loc:
            raise RuntimeError("YouTube 업로드 세션 URL(Location)을 받지 못했습니다.")

        # 2) 영상 바이너리 전송
        put_req = urllib.request.Request(
            upload_loc,
            data=video_bytes,
            method="PUT",
            headers={
                "Authorization": "Bearer " + acc_tok,
                "Content-Type": "video/mp4",
                "Content-Length": str(len(video_bytes)),
            },
        )
        with urllib.request.urlopen(put_req, timeout=600) as put_resp:
            vid_res = json.loads(put_resp.read().decode("utf-8"))
        vid = vid_res.get("id") or ""
        if not vid:
            raise RuntimeError("업로드 응답에 video ID 가 없습니다.")

        # 3) 1280x720 썸네일 업로드 (thumbnails.set)
        thumb_ok = False
        th_p = ed / "thumbnail.jpg"
        if th_p.exists():
            try:
                th_bytes = th_p.read_bytes()
                th_req = urllib.request.Request(
                    THUMB_SET_URL + "?" + urllib.parse.urlencode({"videoId": vid, "uploadType": "media"}),
                    data=th_bytes,
                    method="POST",
                    headers={"Authorization": "Bearer " + acc_tok, "Content-Type": "image/jpeg"},
                )
                with urllib.request.urlopen(th_req, timeout=60) as _:
                    thumb_ok = True
            except Exception:
                thumb_ok = False

        # 4) 첫 댓글 등록 (commentThreads.insert)
        comment_id = ""
        if up_comment and privacy in ("public", "unlisted"):
            try:
                c_body = {
                    "snippet": {
                        "videoId": vid,
                        "topLevelComment": {"snippet": {"textOriginal": up_comment}},
                    }
                }
                c_req = urllib.request.Request(
                    COMMENT_URL,
                    data=json.dumps(c_body).encode("utf-8"),
                    method="POST",
                    headers={"Authorization": "Bearer " + acc_tok, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(c_req, timeout=30) as cr:
                    cj = json.loads(cr.read().decode("utf-8"))
                    comment_id = str(cj.get("id") or "")
            except Exception:
                comment_id = ""

        url = f"https://youtu.be/{vid}"
        save_publish_record(ep, {
            "state": "published",
            "video_id": vid,
            "url": url,
            "privacy": privacy,
            "published_at": C.now_ko(),
            "thumb_set": thumb_ok,
            "comment_id": comment_id,
            "error": "",
        })
        E.set_status(ep, "업로드 완료", f"유튜브 업로드 완료 ({url})")
        return True, f"{ep.upper()} 유튜브 업로드 완료! ({url})"
    except urllib.error.HTTPError as e:
        err_txt = f"HTTP {e.code}"
        try:
            err_txt += ": " + e.read().decode("utf-8", "replace")[:180]
        except Exception:
            pass
        save_publish_record(ep, {"state": "failed", "error": err_txt})
        return False, f"유튜브 업로드 실패 ({err_txt})"
    except Exception as e:
        save_publish_record(ep, {"state": "failed", "error": str(e)[:180]})
        return False, f"유튜브 업로드 오류: {e}"
