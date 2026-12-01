# -*- coding: utf-8 -*-
"""대본 생성 전 사전 조사 모듈 (의도별 모듈형 팩트 뱅크 + 기출 중복 방지 + 미검증 웹 스니펫 격리).
1. router.classify_episode(keyword, notes)로 장비군·의도에 맞는 검증된 팩트 팩만 선별 로드
2. 네이버 월간 검색량 캐시 및 유튜브 인기 영상 도입부 수집
3. 다각도 웹서치는 '소비자 불편 사례 파악 참고용(수치·실험 인용 금지)'으로 격리 제공
4. 이전 회차(EP01~)에서 이미 다룬 본론 소제목을 스캔해 회차 간 복제 방지
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from . import common as C
from . import router as RT


def _resolve_volume_cache() -> Path:
    env_p = (os.environ.get("VOLUME_CACHE_PATH") or "").strip()
    if env_p:
        return Path(env_p)
    for cand in (
        C.ROOT / "research" / "volume_cache.json",
        C.ROOT.parent / "hansung-cafe-keywords" / "pool" / "volume_cache.json",
    ):
        if cand.is_file():
            return cand
    return C.ROOT / "research" / "volume_cache.json"


def _resolve_ytdlp() -> Path:
    env_p = (os.environ.get("YTDLP_EXE") or "").strip()
    if env_p:
        return Path(env_p)
    found = shutil.which("yt-dlp")
    if found:
        return Path(found)
    py_dir = Path(C.PYTHON).resolve().parent
    cand = py_dir / ("Scripts/yt-dlp.exe" if os.name == "nt" else "yt-dlp")
    return cand


VOLUME_CACHE_PATH = _resolve_volume_cache()
YTDLP_EXE = _resolve_ytdlp()
RESEARCH_DIR = C.ROOT / "research"
FACTS_BANK_PATH = RESEARCH_DIR / "facts_bank.json"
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
            for ln in lines[:10]:
                if ln not in out:
                    out.append(f"- {ln}")
        except Exception:
            pass
    return "\n".join(out[:14]) if out else "- 정육/쇼케이스 주요 검색어: 쇼케이스냉장고(13,090), 숙성고(890), 고기숙성고(590), 간냉식냉장고(580), 평대(550)"


def search_youtube_popular_and_transcripts(keyword):
    """yt-dlp 로 유튜브 인기 영상을 검색하고 상위 영상의 한국어 자막 도입부를 수집한다."""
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

    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        api = YouTubeTranscriptApi()
        for v in videos[:2]:
            try:
                tx = api.fetch(v["id"], languages=["ko"])
                snippets = [s.text for s in list(tx)[:18] if getattr(s, "text", "")]
                if snippets:
                    joined = " ".join(snippets)[:360]
                    lines.append(f"  · [{v['title'][:24]}] 도입 자막: {joined}")
            except Exception:
                continue
    except Exception:
        pass

    return "\n".join(lines)


def _fetch_naver_snippets(query, limit=5):
    """단일 네이버 검색어에서 광고성 번호를 제외한 텍스트 조각을 추출한다."""
    url = "https://search.naver.com/search.naver?" + urllib.parse.urlencode({"where": "nexearch", "query": query})
    out = []
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw_html = resp.read().decode("utf-8", errors="replace")
        cleaned = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw_html)
        text_blocks = re.findall(r'class="(?:dsc_txt|api_txt_lines[^"]*)"[^>]*>([\s\S]{30,420}?)<', cleaned)
        seen = set()
        for tb in text_blocks:
            plain = html.unescape(re.sub(r"<[^>]+>", " ", tb))
            plain = re.sub(r"\s+", " ", plain).strip()
            if len(plain) < 28 or plain in seen:
                continue
            if re.search(r"0\d{1,2}-\d{3,4}-\d{4}", plain):
                continue
            if any(ad in plain for ad in ("견적 문의", "전화 상담", "무료 상담", "카톡 상담")):
                continue
            seen.add(plain)
            out.append(plain[:260])
            if len(out) >= limit:
                break
    except Exception:
        pass
    return out


def search_web_deep_facts(keyword, notes="", forbid_used=True):
    """소비자 불편·고민 사례 파악을 위한 다각도 웹 스니펫 수집 (신품 편일 경우 중고 관련 조각은 제외)."""
    base_kw = (keyword or "정육 쇼케이스").strip()
    note_hint = re.sub(r"\s+", " ", (notes or "").strip())[:40]
    queries = [
        ("사양·구조 고민", f"{base_kw} 사양 차이 선택 기준"),
        ("견적·설비 주의점", f"{base_kw} 견적 설치 주의사항"),
        ("현장 후회·불편", f"{base_kw} 후회 단점 결로 소음" + (f" {note_hint}" if note_hint else "")),
    ]
    lines = []
    seen = set()
    for label, q in queries:
        for txt in _fetch_naver_snippets(q, limit=4):
            if forbid_used and "중고" in txt:
                continue
            if txt in seen:
                continue
            seen.add(txt)
            lines.append(f"- [{label}] {txt}")
    return "\n".join(lines[:14])


def load_scoped_fact_packs(route: RT.EpisodeRoute) -> str:
    """facts_bank.json 에서 현재 에피소드의 route.fact_packs 에 해당하는 검증된 팩트만 선별해 반환한다."""
    if FACTS_BANK_PATH.exists():
        try:
            bank = json.loads(FACTS_BANK_PATH.read_text(encoding="utf-8")).get("packs") or {}
            sections = []
            for pk in route.fact_packs:
                pack = bank.get(pk)
                if not pack:
                    continue
                bullets = "\n".join(f"  - {f}" for f in (pack.get("facts") or []))
                sections.append(f"### [{pack.get('title', pk)}]\n{bullets}")
            if sections:
                return "\n\n".join(sections)
        except Exception:
            pass
    fp = RESEARCH_DIR / "facts_showcase.md"
    if fp.exists():
        raw = fp.read_text(encoding="utf-8", errors="replace").strip()
        if route.forbid_used_market and "7. **중고" in raw:
            raw = raw.split("7. **중고", 1)[0].strip()
        return raw
    return ""


def scan_previous_episode_headings(current_ep: str) -> str:
    """이전 회차들에서 이미 메인 본론으로 다룬 소제목을 스캔해 100% 복제를 방지한다."""
    if not C.EPISODES.is_dir():
        return "(이전 회차 없음)"
    cur = (current_ep or "").lower()
    out = []
    for p in sorted(C.EPISODES.iterdir()):
        if not p.is_dir() or not re.fullmatch(r"ep\d{2,3}", p.name) or p.name.lower() == cur:
            continue
        sp = p / "script.md"
        if not sp.exists():
            continue
        txt = sp.read_text(encoding="utf-8", errors="replace")
        ttl_m = re.search(r"^- 제목:\s*(.+?)\s*$", txt, re.M)
        ttl = ttl_m.group(1) if ttl_m else p.name
        hs = [
            m.group(1).strip()
            for m in re.finditer(r"(?m)^##\s+([3-9]\.\s*.+)$", txt)
        ]
        if hs:
            out.append(f"- {p.name.upper()} ({ttl}): " + " / ".join(hs[:5]))
    return "\n".join(out) if out else "(이전 회차 없음 — 첫 기준 회차)"


def _extract_ep01_hook_sample():
    """EP01의 1번 문제 공감 문단(호흡·말투 앵커용)만 짧게 발췌한다."""
    ep01_p = C.ROOT / "episodes" / "ep01" / "script.md"
    if not ep01_p.exists():
        return ""
    txt = ep01_p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"##\s*1\.\s*문제 공감[\s\S]*?\*\*대사\*\*\s*\n([\s\S]*?)\n\s*\*\*화면\*\*", txt)
    if m:
        return m.group(1).strip()
    return ""


def load_static_research_files(keyword="", notes=""):
    """하위 호환 및 골든 앵커 로드 함수."""
    route = RT.classify_episode(keyword, notes)
    q_analysis = ""
    qa_p = RESEARCH_DIR / "소비자질문_인기영상분석.md"
    if qa_p.exists():
        q_analysis = qa_p.read_text(encoding="utf-8", errors="replace").strip()
        if route.forbid_used_market:
            q_analysis = "\n".join(ln for ln in q_analysis.splitlines() if "중고" not in ln)
    facts_md = load_scoped_fact_packs(route)
    ep01_hook = _extract_ep01_hook_sample()
    return q_analysis, facts_md, ep01_hook


def build_research_context(ep, keyword, notes=""):
    """회차 생성 전 의도 라우팅 기반 1차 조사 자료를 정리한다."""
    route = RT.classify_episode(keyword, notes)
    naver_vol = lookup_naver_volumes(keyword)
    yt_info = search_youtube_popular_and_transcripts(keyword)
    web_facts = search_web_deep_facts(keyword, notes, forbid_used=route.forbid_used_market)
    q_analysis, scoped_facts, ep01_hook = load_static_research_files(keyword, notes)
    prev_topics = scan_previous_episode_headings(ep)

    forbid_notes = []
    if route.forbid_used_market:
        forbid_notes.append("- **중고 이야기 전면 금지**: 새 제품 구매·비교·관리 주제이므로 '중고 쇼케이스, 폐업 장비, 배관 기름때, 신품 반값' 등 중고 언급을 한 줄도 넣지 말 것.")
    if route.forbid_usage_tips:
        forbid_notes.append("- **구매 후 일상 청소·관리 요령 금지**: 라지에이터 먼지 청소 주기, 냉기 길 적재 요령 등 구매 후 사용법은 넣지 말 것.")
    if route.forbid_buying_prices:
        forbid_notes.append("- **신품 가격표·구매 견적 비교 재탕 금지**: 사용·관리 편이므로 350만~550만 원 신품 견적 비교는 넣지 말 것.")
    if route.cross_banned:
        forbid_notes.append(f"- **타 업종 용어 오염 금지**: {', '.join(route.cross_banned)}")

    brief = f"""# {ep.upper()} 1차 사전 조사 자료 ({keyword})

## 0. 에피소드 의도 분류 및 범위 경계 (`{route.intent_mode}` / `{route.category}`)
- **필수 구성 가이드**: {route.must_include_guide}
{chr(10).join(forbid_notes)}

## 1. [유일한 사실·수치 근거] 검증된 도메인 팩트 팩 ({', '.join(route.fact_packs)})
※ 아래 검증된 팩트 팩에 없는 수치·비율·민간 간이 실험(종이컵, 자석, 휴지, 동전 등)은 절대 창작하지 마라!
{scoped_facts}

## 2. 네이버 월간 검색 수요 참고
{naver_vol}

## 3. 유튜브 인기 영상 및 도입 흐름 참고
{yt_info or '(수집된 인기 영상 없음)'}

## 4. 웹 검색 소비자 불편·고민 단서 (※ 미검증 외부 웹 요약 — 수치·실험법 인용 절대 금지, 소비자 고민 상황 파악용으로만 참고)
{web_facts or '(추가 웹서치 결과 없음)'}

## 5. 소비자 질문 패턴 참고
{q_analysis[:2200]}

## 6. 이전 회차 기출 주제 목록 (동일 소제목·예시 복제 금지 — 이번 주제 고유 정보에 집중할 것)
{prev_topics}

## 7. 도입부 문장 호흡 앵커 (소재·단어 복제 금지, 편안한 카본 구어체 리듬만 참고)
{ep01_hook or '(참고 문단 없음)'}
"""
    try:
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        C.atomic_write_text(w / "research_brief.md", brief)
    except Exception:
        pass
    return brief
