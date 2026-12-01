# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 채널 OAuth 연동 · 발행 내역 · 공식 API 업로드(videos.insert + thumbnails.set + commentThreads.insert).
- 기존 로직남 채널(youtube-oauth)과 섞이지 않도록 자격 증명 서비스 이름을 'hansung-youtube-oauth' 로 분리한다.
- 단, Google Cloud OAuth 앱(client_id / client_secret)은 hansung-youtube-oauth 에 없을 때 기존 youtube-oauth 의 앱 정보를 기본값으로 재사용해
  대표님이 버튼 한 번으로 한성쇼케이스 유튜브 계정 로그인(OAuth 동의)만 하면 refresh_token 이 발급·저장되게 한다.
"""
import datetime as dt
import http.client
import json
import os
import re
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
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(C.CRED_PS1), "set", service, user],
            input=str(secret_val).strip(),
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
_POSTY_KEY_CACHE = {"loaded": False, "read_key": "", "up_key": ""}
_POSTY_LIST_CACHE = {"at": 0.0, "res": None}


def _posty_get_integrations(force=False):
    """Posty 공개 API(/public/v1/integrations)로 현재 연결된 전체 채널 목록을 조회한다."""
    now = time.time()
    if not force and _POSTY_LIST_CACHE["res"] is not None and (now - _POSTY_LIST_CACHE["at"] < 120):
        return _POSTY_LIST_CACHE["res"]
    if not _POSTY_KEY_CACHE["loaded"]:
        _POSTY_KEY_CACHE["read_key"] = C.cred_get("posty", "health-read") or ""
        _POSTY_KEY_CACHE["up_key"] = C.cred_get("posty", "api") or ""
        _POSTY_KEY_CACHE["loaded"] = True
    read_key = _POSTY_KEY_CACHE["read_key"]
    up_key = _POSTY_KEY_CACHE["up_key"]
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
            yt_list.append({
                "id": cid,
                "title": str(it.get("name") or it.get("profile") or "YouTube"),
                "custom_url": str(it.get("profile") or ""),
                "thumbnail": str(it.get("picture") or ""),
                "needs_reconnect": bool(it.get("needsReconnect")),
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

    # 1) Posty에서 명시적으로 선택한(또는 로직남 외 새로 추가된) 유튜브 채널이 있으면 Posty 모드 사용
    if posty_account_ok:
        if not selected_id:
            non_logicnam = [c for c in yt_channels if not c["is_logicnam"] and not c["needs_reconnect"]]
            if len(non_logicnam) == 1:
                selected_id = non_logicnam[0]["id"]
        chosen = next((c for c in yt_channels if c["id"] == selected_id), None)
        if chosen and not chosen.get("needs_reconnect"):
            ch_info = {
                "channel_id": chosen["id"],
                "title": chosen["title"],
                "custom_url": chosen["custom_url"],
                "thumbnail": chosen["thumbnail"],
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
    comment = str(sk_meta.get("comment") or "").strip() or (
        f"'{kw}' 알아보시면서 가장 헷갈렸던 기준이나 다음 영상에서 다뤄줬으면 하는 주제가 있다면 편하게 댓글로 남겨 주세요.\n"
        f"현장에서 바로 쓰실 수 있는 실전 기준으로 쉽게 정리해 드리겠습니다."
    )
    tags = G._normalize_tags_within_limit(sk_meta.get("tags") or [], fallback_tags=[kw, "업소용 쇼케이스", "업소용 냉장고"])
    chapters = list(sk_meta.get("chapters") or [])
    timing_source = str(sk_meta.get("timing_source") or ("실측 내레이션 시각 기준" if sec_timings else "대본 분량 추정 시각"))

    return {
        "title": title[:100],
        "description": desc,
        "comment": comment,
        "tags": tags,
        "chapters": chapters,
        "timing_source": timing_source,
        "seo_mode": str(sk_meta.get("seo_mode") or "deterministic"),
        "categoryId": str(sk_meta.get("category_id") or "27"),
    }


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


def _posty_upload_file_direct(file_path):
    """Posty 공개 API(POST /public/v1/upload)로 영상(.mp4) 또는 썸네일(.jpg/.png)을 직접 업로드하고 {id, path}를 반환한다."""
    key = C.cred_get("posty", "api")
    if not key:
        raise RuntimeError("Posty 미디어 업로드 키(posty / api)가 자격 증명에 없습니다.")
    p = Path(file_path)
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
    finally:
        conn.close()

    if st_code >= 300:
        raise RuntimeError(f"Posty 미디어 업로드 실패 (HTTP {st_code}): {raw[:200].decode('utf-8', 'replace')}")
    js = json.loads(raw.decode("utf-8"))
    if not js.get("id") or not str(js.get("path") or "").startswith("https://"):
        raise RuntimeError("Posty 업로드 응답에 id/path 가 없습니다.")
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


def upload_episode_via_posty(ep, channel_info, privacy="unlisted", title="", description="", comment="", tags=None):
    """Posty API + MCP 플러그인을 통해 지정된 유튜브 채널로 영상 + 1280x720 커스텀 썸네일 + SEO 설명글/챕터/메타태그/첫 댓글을 업로드(즉시 예약)한다."""
    from . import rules as R
    ed = C.ep_dir(ep)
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
        vid_media = _posty_upload_file_direct(final_mp4)
        th_media = _posty_upload_file_direct(th_p) if th_p.exists() else None

        when_utc = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        idem_key = f"hansung-{ep}-{int(time.time())}"
        yt_settings = {
            "title": up_title,
            "type": privacy,
            "selfDeclaredMadeForKids": "no",
            "tags": [{"value": t, "label": t} for t in up_tags[:22]],
        }
        if th_media:
            yt_settings["thumbnail"] = {"id": str(th_media["id"]), "path": str(th_media["path"])}

        posts_and_comments = [{
            "content": _desc_to_posty_html(up_desc),
            "attachments": [str(vid_media["path"])],
        }]
        if up_comment:
            posts_and_comments.append({
                "content": _desc_to_posty_html(up_comment),
                "delay": 1,
            })

        payload = {
            "socialPost": [{
                "integrationId": channel_info["channel_id"],
                "date": when_utc,
                "type": "schedule",
                "postsAndComments": posts_and_comments,
                "settings": yt_settings,
                "shortLink": False,
            }]
        }
        schema = {
            "type": "object",
            "properties": {
                "created": {"type": "boolean"},
                "post_id": {"type": "string"},
                "post_url": {"type": "string"},
                "status": {"type": "string"},
                "comment_included": {"type": "boolean"},
                "problems": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["created", "problems"],
        }
        allowed = ",".join([
            POSTY_MCP_PREFIX + "get_workspace_context",
            POSTY_MCP_PREFIX + "preview_post",
            POSTY_MCP_PREFIX + "create_post",
        ])
        prompt = (
            f"Posty MCP 도구로 유튜브 영상 1건을 업로드 예약한다.\n"
            f"입력 payload(JSON): {json.dumps(payload, ensure_ascii=False)}\n"
            f"순서:\n"
            f"1) {POSTY_MCP_PREFIX}preview_post 를 위 payload(type=schedule) 그대로 호출한다.\n"
            f"2) 만약 YouTube 댓글(postsAndComments 2번째 항목)이 지원되지 않아 problems가 생기면, 2번째 댓글 항목만 빼고 본문 1개만으로 preview_post를 한 번 더 검증한다.\n"
            f"3) 여전히 problems 가 있으면 create_post 를 호출하지 말고 created=false 와 problems 를 반환하라.\n"
            f"4) 문제가 없을 때만 {POSTY_MCP_PREFIX}create_post 를 최종 검증된 payload 그대로, idempotencyKey=\"{idem_key}\" 로 딱 1회 호출하고 created=true, post_id, post_url(있으면), status, comment_included 를 반환하라."
        )
        exe = R.find_claude_exe()
        if not exe:
            raise RuntimeError("로컬 Claude CLI 실행 파일을 찾을 수 없습니다.")
        env = dict(C.env(), ENABLE_CLAUDEAI_MCP_SERVERS="false")
        flags = 0x08000000 if os.name == "nt" else 0
        r = subprocess.run(
            [exe, "-p", prompt, "--model", "claude-sonnet-5-5", "--allowedTools", allowed,
             "--output-format", "json", "--json-schema", json.dumps(schema), "--max-turns", "8"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=240, cwd=str(C.ROOT), creationflags=flags
        )
        if r.returncode != 0 or not (r.stdout or "").strip():
            raise RuntimeError(f"Posty MCP 호출 실패: {(r.stderr or r.stdout or '')[:200]}")
        js = json.loads(r.stdout.strip())
        so = js.get("structured_output") or (json.loads(js["result"]) if isinstance(js.get("result"), str) else js)
        if not so.get("created"):
            probs = "; ".join(so.get("problems") or ["알 수 없는 검증 오류"])
            raise RuntimeError(f"Posty 업로드 검증 거절: {probs}")

        post_id = str(so.get("post_id") or idem_key)
        post_url = str(so.get("post_url") or "").strip() or "https://posty.hu"
        save_publish_record(ep, {
            "state": "published",
            "video_id": post_id,
            "url": post_url,
            "privacy": privacy,
            "published_at": C.now_ko(),
            "thumb_set": bool(th_media),
            "comment_id": "posty_comment" if so.get("comment_included") else "",
            "via": "Posty",
            "channel_title": channel_info.get("title") or "",
            "error": "",
        })
        E.set_status(ep, "업로드 완료", f"Posty 유튜브 업로드 예약 완료 ({channel_info.get('title')}, ID: {post_id})")
        return True, f"{ep.upper()} Posty 유튜브 업로드 완료! (채널: {channel_info.get('title')} · 약 2분 뒤 자동 게시)"
    except Exception as e:
        save_publish_record(ep, {"state": "failed", "error": str(e)[:200]})
        return False, f"Posty 유튜브 업로드 오류: {e}"


def upload_episode_to_youtube(ep, privacy="unlisted", title="", description="", comment="", tags=None):
    """Posty 채널이 연결되어 있으면 Posty 로 업로드하고, 아니면 기존 Google OAuth 로 업로드한다."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    ed = C.ep_dir(ep)
    final_mp4 = ed / "final.mp4"
    if not final_mp4.exists():
        return False, f"{ep.upper()} 의 최종 영상(final.mp4)이 아직 생성되지 않았습니다. 먼저 [제작 8단계]를 완료해 주세요."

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
