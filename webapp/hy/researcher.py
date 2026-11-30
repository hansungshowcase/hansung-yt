# -*- coding: utf-8 -*-
"""대본 생성 전 사전 조사 모듈 (3-1 ① 소비자 질문 조사 + ② 확인된 사실표 + 웹서치 기반 심층 사실 조사).
1. 네이버 월간 검색량 캐시(hansung-cafe-keywords/pool/volume_cache.json, research/naver_volume_meat.txt) 조회
2. 유튜브 인기 영상(yt-dlp ytsearch) 및 댓글·자막(youtube_transcript_api, research/comments.txt) 소비자 질문 수집
3. 웹서치(네이버 검색 등)를 통한 주제별 심층 사실·원리·비교 기준 수집
4. 확인된 사실표(research/facts_showcase.md) 및 기준 대본(episodes/ep01/script.md v4) 결합
"""
import html
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from . import common as C
from . import skills as SK

VOLUME_CACHE_PATH = Path(r"C:\Users\123123\AgentWork\hansung-cafe-keywords\pool\volume_cache.json")
YTDLP_EXE = Path(r"C:\Users\123123\AppData\Local\Programs\Python\Python313\Scripts\yt-dlp.exe")
RESEARCH_DIR = C.ROOT / "research"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}


def lookup_naver_volumes(keyword):
    """네이버 월간 검색량 캐시 및 naver_volume_meat.txt 에서 관련 키워드 검색량을 추출한다."""
    out = []
    tokens = [t.strip() for t in re.split(r"[\s,·/()]+", keyword or "") if len(t.strip()) >= 2]
    if not tokens:
        tokens = ["쇼케이스", "정육", "숙성고"]

    if VOLUME_CACHE_PATH.exists():
        try:
            cache = json.loads(VOLUME_CACHE_PATH.read_text(encoding="utf-8"))
            scored = []
            for k, v in cache.items():
                if not isinstance(v, list) or len(v) < 2:
                    continue
                if any(t in k for t in tokens) or any(w in k for w in ("쇼케이스", "정육", "숙성고", "냉장고", "평대")):
                    pc = int(v[0] or 0) if str(v[0]).isdigit() else 0
                    mob = int(v[1] or 0) if str(v[1]).isdigit() else 0
                    tot = pc + mob
                    if tot > 0:
                        scored.append((tot, k, pc, mob))
            scored.sort(reverse=True)
            for tot, k, pc, mob in scored[:12]:
                out.append(f"- '{k}': 월간 {tot:,}건 (PC {pc:,} / 모바일 {mob:,})")
        except Exception:
            pass

    nv_txt = RESEARCH_DIR / "naver_volume_meat.txt"
    if nv_txt.exists():
        try:
            lines = [ln.strip() for ln in nv_txt.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            for ln in lines[:12]:
                if ln not in out:
                    out.append(f"- {ln}")
        except Exception:
            pass
    return "\n".join(out[:15]) if out else "- 정육/쇼케이스 주요 검색어: 숙성고(890), 고기숙성고(590), 간냉식냉장고(580), 중고쇼케이스(550), 평대(550)"


def search_youtube_popular_and_transcripts(keyword):
    """yt-dlp 로 유튜브 인기 영상을 검색하고 상위 영상의 한국어 자막/구조를 수집한다."""
    if os.environ.get("VERCEL") or not YTDLP_EXE.exists():
        return ""
    q = (keyword or "정육 쇼케이스").strip()
    flags = 0x08000000 if os.name == "nt" else 0
    videos = []
    try:
        r = subprocess.run(
            [str(YTDLP_EXE), "--flat-playlist", "--dump-json", f"ytsearch8:{q}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=25, env=C.env(), creationflags=flags
        )
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
                vid = obj.get("id") or ""
                title = obj.get("title") or ""
                views = obj.get("view_count") or 0
                if vid and title:
                    videos.append({"id": vid, "title": title, "views": int(views or 0)})
            except Exception:
                pass
    except Exception:
        pass

    videos.sort(key=lambda x: x["views"], reverse=True)
    lines = []
    for v in videos[:5]:
        lines.append(f"- 인기 영상: {v['title']} (조회수 {v['views']:,}회, ID: {v['id']})")

    # 상위 영상 1~2개의 한국어 자막 앞부분(도입 훅·구조 참고용) 추출
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        for v in videos[:2]:
            try:
                tx = api.fetch(v["id"], languages=["ko"])
                snippets = [s.text for s in list(tx)[:18] if getattr(s, "text", "")]
                if snippets:
                    joined = " ".join(snippets)[:360]
                    lines.append(f"  · [{v['title'][:24]}] 도입 자막 구조: {joined}")
            except Exception:
                continue
    except Exception:
        pass

    return "\n".join(lines)


def search_web_deep_facts(keyword, notes=""):
    """웹서치(네이버 웹/블로그/지식iN 검색)를 통해 홈페이지·블로그를 넘어선 사실 기반의 깊이 있는 기술·현장 정보를 수집한다."""
    q = f"{keyword} {notes}".strip() or "정육 쇼케이스 선택 기준"
    url = "https://search.naver.com/search.naver?" + urllib.parse.urlencode({"where": "nexearch", "query": q})
    snippets = []
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw_html = resp.read().decode("utf-8", errors="replace")
        # 텍스트 조각에서 광고성 번호를 제외한 기술·정보 문장 추출
        cleaned = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw_html)
        text_blocks = re.findall(r'class="(?:dsc_txt|api_txt_lines[^"]*)"[^>]*>([\s\S]{30,350}?)<', cleaned)
        seen = set()
        for tb in text_blocks:
            plain = html.unescape(re.sub(r"<[^>]+>", " ", tb))
            plain = re.sub(r"\s+", " ", plain).strip()
            if len(plain) < 25 or plain in seen:
                continue
            if re.search(r"0\d{1,2}-\d{3,4}-\d{4}", plain):
                continue
            seen.add(plain)
            snippets.append(f"- [웹서치 사실 참고] {plain[:220]}")
            if len(snippets) >= 8:
                break
    except Exception:
        pass
    return "\n".join(snippets)


def load_static_research_files():
    """research/소비자질문_인기영상분석.md, research/facts_showcase.md, episodes/ep01/script.md 기준본을 읽는다."""
    q_analysis = ""
    qa_p = RESEARCH_DIR / "소비자질문_인기영상분석.md"
    if qa_p.exists():
        q_analysis = qa_p.read_text(encoding="utf-8", errors="replace").strip()

    facts_md = ""
    fp = RESEARCH_DIR / "facts_showcase.md"
    if fp.exists():
        facts_md = fp.read_text(encoding="utf-8", errors="replace").strip()

    ep01_md = ""
    ep01_p = C.ROOT / "episodes" / "ep01" / "script.md"
    if ep01_p.exists():
        ep01_md = ep01_p.read_text(encoding="utf-8", errors="replace").strip()

    return q_analysis, facts_md, ep01_md


def build_research_context(ep, keyword, notes=""):
    """회차 생성 전 클로드 코드 마케팅 스킬(audience-research, customer-research, keyword-research,
    youtube, viral-reverse-engineering, content-research-and-sourcing)을 활용해
    소비자 질문 조사 + 네이버 검색량 + 유튜브 인기 영상 역설계 + 웹서치 심층 사실 + 확인된 사실표를 종합한다."""
    naver_vol = lookup_naver_volumes(keyword)
    yt_info = search_youtube_popular_and_transcripts(keyword)
    web_facts = search_web_deep_facts(keyword, notes)
    q_analysis, facts_md, ep01_md = load_static_research_files()
    skill_block = SK.build_skill_prompt_block(["research"], include_raw_excerpts=True)

    brief = f"""# {ep.upper()} 사전 조사 보고서 (클로드 코드 마케팅 스킬 기반: JTBD/VOC · Keyword Opportunity · Viral Reverse-Engineering · FACTS 검증)

{skill_block}

## 1. [keyword-research] 네이버 월간 검색량 및 Opportunity Score 우선순위 키워드
{naver_vol}

## 2. [youtube / viral-reverse-engineering] 유튜브 인기 영상 및 핵심 메커니즘 역설계
{yt_info or '(기존 수집된 인기 영상 구조 분석 참고)'}

## 3. [content-research-and-sourcing (FACTS)] 웹서치(Web Search) 기반 심층 사실 조사 ({keyword})
{web_facts or '(확인된 사실표 및 전문 기술 기준 참고)'}

## 4. [audience-research / customer-research (JTBD & VOC)] 소비자 실제 질문 & 터진 정보 영상 대본 구조 (`research/소비자질문_인기영상분석.md`)
{q_analysis}

## 5. [content-research-and-sourcing (FACTS 1차 근거)] 한성쇼케이스 확인된 사실표 (`research/facts_showcase.md`)
{facts_md}

## 6. [voice-builder / brand-profile] 기준 대본 예시 (`episodes/ep01/script.md` v4 — 문체·1번 문제 공감·6단 구조·꼬리말 기준)
{ep01_md}
"""
    try:
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        C.atomic_write_text(w / "research_brief.md", brief)
    except Exception:
        pass
    return brief
