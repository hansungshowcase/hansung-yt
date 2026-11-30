# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 채널 OAuth 연동 · 발행 내역 · 공식 API 업로드(videos.insert + thumbnails.set + commentThreads.insert).
- 기존 로직남 채널(youtube-oauth)과 섞이지 않도록 자격 증명 서비스 이름을 'hansung-youtube-oauth' 로 분리한다.
- 단, Google Cloud OAuth 앱(client_id / client_secret)은 hansung-youtube-oauth 에 없을 때 기존 youtube-oauth 의 앱 정보를 기본값으로 재사용해
  대표님이 버튼 한 번으로 한성쇼케이스 유튜브 계정 로그인(OAuth 동의)만 하면 refresh_token 이 발급·저장되게 한다.
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import common as C
from . import episodes as E
from . import generator as G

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
PUBLISH_HISTORY_FILE = C.STATE / "publish_history.json"


def cred_set(service, user, secret_val):
    """cred.ps1 set 래퍼 (표준입력으로 비밀값 전달)."""
    if not secret_val:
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
    """(client_id, client_secret, refresh_token, app_source) 반환."""
    cid = C.cred_get(CRED_SERVICE, "client_id") or os.environ.get("HANSUNG_YT_CLIENT_ID") or ""
    sec = C.cred_get(CRED_SERVICE, "client_secret") or os.environ.get("HANSUNG_YT_CLIENT_SECRET") or ""
    app_source = CRED_SERVICE if (cid and sec) else ""
    if not (cid and sec):
        cid = C.cred_get(FALLBACK_APP_SERVICE, "client_id") or ""
        sec = C.cred_get(FALLBACK_APP_SERVICE, "client_secret") or ""
        if cid and sec:
            app_source = FALLBACK_APP_SERVICE
    rt = C.cred_get(CRED_SERVICE, "refresh_token") or os.environ.get("HANSUNG_YT_REFRESH_TOKEN") or ""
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


def get_account_status(force_check=False):
    """한성쇼케이스 유튜브 채널 연동 상태를 반환한다.
    저장된 캐시(youtube_account.json)가 있고 force_check=False 이면 캐시를 우선 사용한다."""
    now = time.time()
    if not force_check and _YT_MEM_CACHE["data"] is not None and (now - _YT_MEM_CACHE["at"] < 60):
        return _YT_MEM_CACHE["data"]
    cached = C.read_json(ACCOUNT_STATE_FILE, {}) or {}
    if not force_check and cached.get("checked_at"):
        _YT_MEM_CACHE["at"] = now
        _YT_MEM_CACHE["data"] = cached
        return cached
    cid, sec, rt, app_source = get_oauth_client()
    has_app = bool(cid and sec)

    if not rt:
        st = {
            "connected": False,
            "has_oauth_app": has_app,
            "app_source": app_source,
            "channel": None,
            "note": "한성쇼케이스 유튜브 채널 OAuth 토큰(refresh_token)이 아직 연동되지 않았습니다.",
            "checked_at": C.now_ko(),
        }
        C.write_json(ACCOUNT_STATE_FILE, st)
        return st

    try:
        tok_res = _fetch_access_token(cid, sec, rt)
        acc_tok = tok_res.get("access_token") or ""
        scope = tok_res.get("scope") or ""
        ch = _fetch_my_channel(acc_tok)
        if not ch:
            st = {
                "connected": False,
                "has_oauth_app": has_app,
                "app_source": app_source,
                "channel": None,
                "scope": scope,
                "note": "Google 계정에 연결된 유튜브 채널을 찾지 못했습니다.",
                "checked_at": C.now_ko(),
            }
        else:
            st = {
                "connected": True,
                "has_oauth_app": has_app,
                "app_source": app_source,
                "channel": ch,
                "scope": scope,
                "has_upload_scope": ("youtube.upload" in scope or "youtube.force-ssl" in scope or "youtube" in scope),
                "note": f"연결됨: {ch['title']} ({ch['custom_url'] or ch['channel_id']})",
                "checked_at": C.now_ko(),
            }
    except urllib.error.HTTPError as e:
        st = {
            "connected": False,
            "has_oauth_app": has_app,
            "app_source": app_source,
            "channel": None,
            "note": f"유튜브 OAuth 토큰 검증 실패 (HTTP {e.code})",
            "checked_at": C.now_ko(),
        }
    except Exception as e:
        st = {
            "connected": False,
            "has_oauth_app": has_app,
            "app_source": app_source,
            "channel": None,
            "note": f"연결 확인 오류: {type(e).__name__}",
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
    """한성쇼케이스 유튜브 채널 refresh_token 연결 해제."""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(C.CRED_PS1), "del", CRED_SERVICE, "refresh_token"],
            capture_output=True, text=True, timeout=15
        )
    except Exception:
        pass
    st = get_account_status(force_check=True)
    return True, "한성쇼케이스 유튜브 채널 연동을 해제했습니다."


def build_video_metadata(ep):
    """회차 대본(script.md)과 meta.json 을 바탕으로 유튜브 업로드용 제목·설명글·해시태그·고정댓글 초안을 생성한다."""
    s = E.summary(ep)
    meta = G.get_meta(ep)
    md = E.read_script(ep)
    title = s.get("title") or f"정육 쇼케이스 구매 전 필수 체크리스트ㅣ쇼케이스 클래스 {ep.upper()} (한성쇼케이스 김포 공장)"
    kw = meta.get("keyword") or "업소용 정육 쇼케이스 선택 기준"

    # 대본 소제목(## ) 추출해 핵심 요약 구성
    sec_titles = []
    for ln in md.splitlines():
        st = ln.strip()
        if st.startswith("## "):
            t = re.sub(r"^\d+\.\s*", "", st[3:].strip())
            sec_titles.append(t)

    bullet_lines = "\n".join(f"✔ {t}" for t in sec_titles[:6]) if sec_titles else (
        "✔ 문제 공감: 매장에서 흔히 겪는 쇼케이스 선택 실수\n"
        "✔ 핵심 비교: 매장 환경에 맞는 방식과 규격 고르는 기준\n"
        "✔ 현장 체크리스트: 설치 전 반드시 확인해야 할 항목 총정리"
    )

    desc = (
        f"{title}\n\n"
        f"이번 영상에서는 '{kw}'를 주제로 대표님들이 쇼케이스를 고르실 때 가장 많이 묻는 핵심 기준을 현장에서 바로 확인하실 수 있게 정리했습니다.\n\n"
        f"[영상 핵심 내용]\n"
        f"{bullet_lines}\n\n"
        f"[한성쇼케이스 안내]\n"
        f"· 김포 공장 자체 제작 · 매장 맞춤 제작 · 전국 설치 · 365일 A/S\n"
        f"· 대표번호: 031-986-2458\n\n"
        f"#한성쇼케이스 #정육쇼케이스 #업소용쇼케이스 #쇼케이스클래스 #정육점창업 #업소용냉장고"
    )

    comment = (
        f"대표님 매장은 지금 어떤 쇼케이스(대면형/오픈형, 직냉식/간냉식)를 쓰고 계신가요?\n"
        f"매장 가로 폭이나 설치 환경에서 궁금한 점을 댓글로 남겨주시면 다음 쇼케이스 클래스 영상에서 실물로 비교해 드리겠습니다!"
    )

    tags = ["한성쇼케이스", "정육쇼케이스", "업소용쇼케이스", "쇼케이스클래스", "정육점창업", "업소용냉장고", "김포쇼케이스공장"]
    return {
        "title": title[:100],
        "description": desc,
        "comment": comment,
        "tags": tags,
        "categoryId": "27",  # Education / 정보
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
        })
    return out


def upload_episode_to_youtube(ep, privacy="unlisted", title="", description="", comment=""):
    """공식 YouTube Data API v3 로 final.mp4 업로드 + thumbnail.jpg 설정 + 첫 댓글 등록."""
    if not C.valid_ep(ep):
        return False, "올바른 회차 이름이 아닙니다."
    ed = C.ep_dir(ep)
    final_mp4 = ed / "final.mp4"
    if not final_mp4.exists():
        return False, f"{ep.upper()} 의 최종 영상(final.mp4)이 아직 생성되지 않았습니다. 먼저 [제작 8단계]를 완료해 주세요."

    cid, sec, rt, _ = get_oauth_client()
    if not (cid and sec and rt):
        return False, "한성쇼케이스 유튜브 채널 OAuth 연동이 되어 있지 않습니다. [계정 · 엔진 연동] 메뉴에서 채널을 먼저 연동해 주세요."

    pkg = build_video_metadata(ep)
    up_title = (title or pkg["title"]).strip()[:100]
    up_desc = (description or pkg["description"]).strip()
    up_comment = (comment or pkg["comment"]).strip()
    if privacy not in ("private", "unlisted", "public"):
        privacy = "unlisted"

    save_publish_record(ep, {
        "state": "uploading",
        "title": up_title,
        "description": up_desc,
        "comment": up_comment,
        "privacy": privacy,
        "error": "",
    })

    try:
        tok_res = _fetch_access_token(cid, sec, rt)
        acc_tok = tok_res["access_token"]
        video_bytes = final_mp4.read_bytes()

        # 1) Resumable upload 세션 시작
        meta_body = {
            "snippet": {
                "title": up_title,
                "description": up_desc,
                "tags": pkg["tags"],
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
