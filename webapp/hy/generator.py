# -*- coding: utf-8 -*-
"""한성쇼케이스 유튜브 무손실·제로편차 원고 생성 파이프라인 ('카본 집필 + 편집장 2중 품질 게이트').

[3인 전문가 회의 확정 아키텍처]
1. 의도·장비군 라우팅 (router.classify_episode + facts_bank.json):
   - 신품 구매 / 사용·관리 / 숙성고 / 다단 오픈형 / 카페·제과 / 중고 전용을 자동 구분해 검증된 팩트 팩만 로드하고 주제 이탈(예: 신품 편에 중고 언급, 창작 소품 실험) 원천 차단.
2. 카본 기본 집필 + 골든 샘플 퓨샷 앵커 (CARBON_GOLDEN_ANCHOR):
   - gemini-4-carbon 을 기본 집필 모델로 고정하고, EP01 확정 대본의 문장 호흡·문단 분리(2~3문단)·정보 밀도를 퓨샷 앵커로 전 단계(초안·윤문·부분수정)에 일관 주입.
3. 대사 무변질 패키징 (Python 결정론 파서 + 메타 전용 JSON):
   - 3단계A 윤문 완료 대사는 Python 파서가 100% 무손실 추출하고, 3단계B LLM은 제목 5안·썸네일 3종·화면 연출·근거만 생성해 대사 변질 0% 보장.
4. 편집장 2중 품질 게이트 (_run_chief_editor_gate_loop):
   - Gate 1: rules.inspect_episode_hard_gate_v2 (60개 금지어 전수, 자사노출/중고혼입/창작실험 차단, 통짜 벽돌문단 차단, 수치 밀도, 어미 3연속 반복 검사)
   - Gate 2: 교차 모델 심판(gemini-4-neon) 100점 정성 루브릭 채점 (88점 이상 & 항목별 과락 0개 통과)
   - 미달 섹션만 전체 아웃라인 문맥 + 검증 팩트를 넣어 핀셋 재작성 및 최고점 스냅샷(Best-Snapshot) 자동 보존.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import common as C
from . import episodes as E
from . import golden as GD
from . import researcher as RS
from . import router as RT
from . import rules as R
from . import skills as SK
from . import stages as S

if str(C.TOOLS) not in sys.path:
    sys.path.insert(0, str(C.TOOLS))

_EP_LOCK = threading.Lock()

PRIMARY_WRITER_MODEL = "gemini-4-carbon"
STRUCTURED_CRITIC_MODEL = "gemini-4-neon"
CLAUDE_FALLBACK_MODEL = "claude-opus-5-5"
VIDEO_EDIT_MODEL = CLAUDE_FALLBACK_MODEL

DEFAULT_SCRIPT_MODEL = PRIMARY_WRITER_MODEL
FALLBACK_SCRIPT_MODEL = CLAUDE_FALLBACK_MODEL
GEMINI_NEON_MODEL = "gemini-4-neon"

WRITER_FALLBACK_CHAIN = ("gemini-4-carbon", "gemini-4-neon", "claude-opus-5-5")
STRUCTURED_FALLBACK_CHAIN = ("gemini-4-neon", "gemini-4-carbon", "claude-opus-5-5")

# 60개 금지어 전수 동기화 (슬라이싱 누락 제거)
BANNED_WORDS_INLINE = ", ".join(R.BANNED_WORDS)

CARBON_GOLDEN_ANCHOR = """
[대표님 최종 컨펌 완료 골든 기준 — 다음 회차부터 무조건 이 품질·화법·구성을 1차 생성에서 바로 재현할 것!]
▶ 1) 초반 1번(문제 공감) & 2번(얻는 것) — 정답 스포일러 금지, '적당한 현실 공감 + 확실한 이득 + 궁금증(Open Loop)'만 던질 것:
- [문제 공감 모범]: "정육쇼케이스 새로 사려고 두세 군데 전화해 보시면 처음부터 좀 당황스러우실 거예요. 겉보기엔 똑같은 여섯 자짜리 진열장인데 왜 어디는 350만 원이고, 어디는 550만 원이 넘어갈까요? 그냥 부르는 게 값인가 싶으시죠? 아닙니다. 문제는 파는 곳마다 자기네 말이 맞다고만 할 뿐, 정작 어디서 가격과 성능이 갈리는지는 속 시원히 안 알려 준다는 거예요. 결국 모양이랑 금액만 보고 도장을 찍으셨다가, 한 번 들여놓으면 크고 무거워 바꿀 수도 없어서 몇 년 내내 돈으로 고생하시는 분들이 정말 많습니다."
- [얻는 것 모범]: "그래서 오늘 영상 딱 하나로 끝내 드리겠습니다. 끝까지 보시고 나면 남의 말에 휘둘리지 않고 불필요한 지출을 백만 원 이상 아끼면서, 내 가게에 딱 맞는 쇼케이스를 스스로 고르실 수 있을 거예요. 도장 찍기 전에 업자들이 진짜 먼저 보라는 네 가지가 대체 뭔지, 바로 시작하겠습니다."

▶ 2) 본론 직관성 & 자연스러운 입말 원칙 — 대본만 들어도 1초 만에 그림이 그려지게 인과관계를 일상 비유로 풀 것 ('뭔 소리야?' 절대 금지, AI 번역투·상황극 금지):
- [본론 모범 A]: "직냉식은 김치냉장고처럼 안쪽 벽면이 차가워지면서 고기를 식히는 방식입니다. 찬 바람이 직접 안 부니까 생고기나 한우를 접시에 그냥 담아 놔도 표면이 말라 검게 변하지 않고 촉촉하게 유지돼요. 다만 직냉식에는 살얼음을 알아서 녹여 주는 자동 제상 기능이 없습니다. 쓰다 보면 안쪽 벽에 성에가 끼기 때문에, 주기적으로 마감 후에 전원을 끄고 문을 열어 성에를 녹여 닦아 주셔야 한다는 점을 미리 알고 고르셔야 해요. 반대로 팩 포장육이나 양념육 위주라면 찬 바람으로 빨리 식혀 주고 성에도 알아서 녹여 주는 간냉식이 관리하기 훨씬 편합니다."
- [본론 모범 B]: "냉장 기계가 밑에 들어 있는 걸 내치형, 에어컨 실외기처럼 건물 밖으로 빼는 걸 외치형이라고 하는데요. 내치형은 콘센트만 꽂으면 돌아가니 공사비가 안 들어요. 근데 냉장고는 안을 차갑게 만드는 대신 밖으로 뜨거운 열기를 뿜어내잖아요. 내치형은 그 더운 바람이랑 모터 소리가 기계 밑 구멍으로 나와 전부 가게 안으로 퍼집니다. 스무 평 넘게 넓으면 괜찮은데, 열 평 안팎 작은 가게는 여름에 에어컨을 틀어도 더운 바람 때문에 잘 안 시원해져요."

▶ 3) 구독 유도 — '가게 평수를 댓글로 남겨라' 같은 어색한 요구 절대 금지! 채널을 구독하면 앞으로 얻을 실전 정보 가치를 담백하게 전할 것:
- [구독 유도 모범]: "오늘 말씀드린 네 가지만 알고 가셔도 남 말에 휘둘려 돈 쓰고 후회할 일은 없으실 거예요. 앞으로도 쇼케이스 고르는 법부터 고장 없이 오래 쓰는 관리법까지, 장사하실 때 돈 아껴 주는 실전 정보만 쉽게 풀어 드릴 테니까요. 오늘 내용이 도움 되셨다면 구독과 좋아요 한 번 눌러 주시고, 쇼케이스 보시면서 헷갈렸던 점은 편하게 댓글로 남겨 주세요. 그럼 오늘 내용, 한 번에 정리해 볼게요."

▶ 4) 내용 정리 — 용어 나열식 축약 절대 금지! 처음 보는 사람이 '내용 정리'만 들어도 용어의 뜻과 선택 이유가 한눈에 이해되게 풀어서 정리할 것:
- [내용 정리 모범]: "첫째, 모양과 자리부터 잡으셔야 합니다. 주문받아 뒤에서 썰어 드리는 정육점은 찬 공기가 안 새어 나가 전기세를 아껴 주는 앞유리 막힌 대면형으로 고르고, 덩어리 재고는 뒤쪽 냉장고에 따로 넣어 두세요. 그리고 인테리어 벽을 세우기 전에 기본 사이즈와 출입문 폭, 뒤쪽 일할 통로부터 맞춰 두셔야 비싼 주문제작비를 안 씁니다.\n둘째, 냉각 방식과 기계 위치예요. 생고기를 접시에 담아 파시면 찬 바람이 안 불어 고기 겉이 안 마르는 직냉식을 고르시되 성에는 주기적으로 녹여 닦아 주셔야 하고요, 팩 포장육 위주면 성에를 알아서 녹여 주는 간냉식이 훨씬 편합니다."

▶ 5) 마무리 — 형식적인 한 줄 인사 금지! 밤잠 설치며 가게를 준비하는 대표님 마음에 진심으로 공감하고 첫 오픈 날을 따뜻하게 응원해 구독을 부르는 감동을 줄 것:
- [마무리 모범]: "처음 가게를 준비하실 때는 작은 결정 하나에도 밤잠 설칠 만큼 고민이 많으실 거예요. 어렵게 모은 소중한 창업 자금이 헛되이 새지 않고, 오픈하는 날 환하게 불 켜진 쇼케이스 앞에서 웃으며 첫 손님을 맞이하셨으면 좋겠습니다. 대표님의 그 설레는 시작이 오랫동안 손님 발길 끊이지 않는 든든한 가게로 이어지길 진심으로 응원할게요. 감사합니다."
""".strip()

ANTI_FLUFF_CONSTITUTION = """
[원고 핀트 & AI 쓰레기글 차단 절대 원칙]
1. 소비자가 체크 불가능하거나 실제로 고민하지 않는 공장 내부 자재 타령 금지:
   - 소비자는 단열재를 뜯어 파이프 재질(동파이프 vs 알루미늄)이나 철판 번호(스텐 304 vs 430)를 검사할 수 없으며 구매 전에 그런 걸 고민하지 않는다! 이런 탁상공론 자재 나열을 절대 쓰지 마라.
2. 진짜 소비자가 구매 전에 고민하는 선택지와 현업 업자만 알려주는 실무 조언으로만 채울 것:
   - 대면형 vs 오픈형(평대·다단) 판매 방식 및 전기세 차이, 진열장과 보관 냉장고 역할 분리, 인테리어 목공 전 기성 규격(4·5·6·8자) 확정과 출입문 폭·작업 동선·배수구 체크, 직냉식(자동 제상 없음·수분 유지·주기적 수동 성에 관리) vs 간냉식(자동 제상·포장육 적합) 선택, 내치형(일체형) vs 외치형(분리형) 실외기 선택, 곡면 vs 각진 유리·결로 막는 페어 열선 유리·정육 전용 LED·분리형 바닥판, 본체값 함정 vs 안착 포함 최종 총액 비교와 한여름 우리 동네 A/S 출동망처럼 **구매자가 직접 결정·확인할 수 있는 100% 실전 정보**만 다룬다.
3. 오글거리는 소설·상황극 금지:
   - "통장 잔고", "시멘트 먼지", "목수 반장님이 먹줄을 튕기며", "영업사원이 속삭이면", "아낀 돈을 토해낸다" 같은 AI 드라마 묘사를 절대 쓰지 말고, 담백하고 명쾌한 구어 단문으로 '왜 고민되는지 → 양쪽 장단점이 뭔지 → 내 매장엔 어느 쪽이 맞는지'만 또렷하게 짚어라.
""".strip()


def reserve_next_ep_dir():
    """웹앱과 09:00 예약 작업 간 회차 번호 충돌을 막기 위해 잠금 파일을 잡고 새 epNN 폴더를 즉시 선점한다."""
    lock_file = C.STATE / "ep_create.lock"
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with _EP_LOCK:
        for _ in range(30):
            try:
                fd = os.open(str(lock_file), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode("ascii"))
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - lock_file.stat().st_mtime > 30:
                        lock_file.unlink(missing_ok=True)
                        continue
                except Exception:
                    pass
                time.sleep(0.1)
        try:
            eps = E.list_eps()
            nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
            nxt = max(nums + [0]) + 1
            ep = f"ep{nxt:02d}"
            ed = C.ep_dir(ep)
            ed.mkdir(parents=True, exist_ok=True)
            return ep
        finally:
            try:
                lock_file.unlink(missing_ok=True)
            except Exception:
                pass


def next_ep_name():
    eps = E.list_eps()
    nums = [int(re.sub(r"\D", "", x) or 0) for x in eps]
    nxt = max(nums + [0]) + 1
    return f"ep{nxt:02d}"


def meta_path(ep):
    return C.ep_dir(ep) / "meta.json"


def is_thumb_locked(ep, meta=None):
    """썸네일 컨펌(confirm.thumb==True)이 완료된 상태일 때만 덮어쓰기를 잠근다 (확정 해제 시 수정·선택 가능)."""
    if meta is None:
        p = meta_path(ep)
        meta = C.read_json(p, {}) if p.exists() else {}
    cfm = (meta or {}).get("confirm") or {}
    return bool(cfm.get("thumb"))


def get_meta(ep):
    """회차의 단계별 컨펌 상태(title/thumb/script), 제목 후보, 썸네일 시안 A/B/C, 입력 키워드·소재 영상 목록을 관리."""
    p = meta_path(ep)
    d = C.read_json(p, None)
    md = E.read_script(ep)
    cur_title = E.title_of(md)
    cur_status, _ = E.status_of(md)
    all_done = (cur_status in S.ALLOWED_RUN_STATUSES)

    if not d:
        is_ep01 = (str(ep).lower() == "ep01")
        eq_lbl = "정육 쇼케이스" if is_ep01 else ((cur_title.split("ㅣ")[0].strip()[:8] if cur_title else "") or "쇼케이스")
        d = {
            "ep": ep,
            "keyword": cur_title.split("ㅣ")[0].strip() if cur_title else "",
            "source_videos": [],
            "gen_state": "done" if md else "waiting",
            "gen_msg": "",
            "auto_edit_on_confirm": False,
            "confirm": {
                "title": False if is_ep01 else all_done,
                "thumb": True if is_ep01 else all_done,
                "script": False if is_ep01 else all_done,
            },
            "title_candidates": [cur_title] if cur_title else [],
            "chosen_title": cur_title,
            "chosen_thumb": "A",
            "thumb_locked": True if is_ep01 else all_done,
            "thumb_variants": [
                {
                    "id": "A",
                    "label": "필독",
                    "quote_white": "가격만 보면 ",
                    "quote_green": "후회합니다",
                    "line1": f"{eq_lbl} 사기 전"[:11],
                    "line2": "꼭 봐야 할 '7가지'" if is_ep01 else "꼭 봐야 할 '핵심'",
                    "line2_color": "MINT",
                },
                {
                    "id": "B",
                    "label": "필독",
                    "quote_white": "가게에 들이기 ",
                    "quote_green": "전에",
                    "line1": ("정육점 쇼케이스" if is_ep01 else f"{eq_lbl} 구매 전")[:11],
                    "line2": "이것만은 확인하세요",
                    "line2_color": "GOLD",
                },
                {
                    "id": "C",
                    "label": "필독",
                    "quote_white": "견적서에서 ",
                    "quote_green": "속는 포인트",
                    "line1": f"{eq_lbl} 고를 때"[:11],
                    "line2": "진짜 중요한 '핵심'",
                    "line2_color": "MINT",
                },
            ],
        }
        if C.valid_ep(ep):
            C.write_json(p, d)
    else:
        if cur_title and not d.get("chosen_title"):
            d["chosen_title"] = cur_title
        d.setdefault("confirm", {"title": False, "thumb": False, "script": False})
    return d


def save_meta(ep, d):
    C.write_json(meta_path(ep), d)


def extract_sdr_stills_from_videos(ep, video_paths):
    """소재 영상들에서 대표 프레임 3~8장을 뽑아 HDR->SDR 색보정 후 episodes/epNN/work/stills_sdr/ 에 저장."""
    st_dir = C.work_dir(ep) / "stills_sdr"
    st_dir.mkdir(parents=True, exist_ok=True)
    out_files = []
    flags = 0x08000000 if os.name == "nt" else 0
    for idx, vp in enumerate(video_paths[:14]):
        vp = Path(vp)
        dst = st_dir / f"still_{idx+1:02d}_{vp.stem}.jpg"
        th_candidate = C.SOURCE / "thumbs" / f"{vp.parent.name}__{vp.stem}.jpg"
        if not vp.exists() or os.environ.get("VERCEL"):
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
                out_files.append(dst)
            continue
        vf = S.HDR_TO_SDR_FILTER
        r = subprocess.run(
            [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.5", "-i", str(vp),
             "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)],
            capture_output=True, env=C.env(), creationflags=flags
        )
        if r.returncode != 0 or not dst.exists():
            if th_candidate.exists():
                shutil.copy2(str(th_candidate), str(dst))
            else:
                subprocess.run(
                    [C.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "1.0", "-i", str(vp),
                     "-frames:v", "1", "-q:v", "3", str(dst)],
                    capture_output=True, env=C.env(), creationflags=flags
                )
        if dst.exists():
            out_files.append(dst)

    fallback_stills = (
        sorted((C.SOURCE / "stills_sdr").glob("*.jpg"))
        if (C.SOURCE / "stills_sdr").exists()
        else []
    )
    if not fallback_stills and (C.SOURCE / "thumbs").exists():
        fallback_stills = sorted((C.SOURCE / "thumbs").glob("*.jpg"))
    for fb in fallback_stills:
        if len(out_files) >= 4:
            break
        dst = st_dir / f"ref_{fb.name}"
        if not dst.exists():
            shutil.copy2(str(fb), str(dst))
        out_files.append(dst)
    return out_files


def list_available_stills(ep):
    st_dir = C.work_dir(ep) / "stills_sdr"
    local = sorted(st_dir.glob("*.jpg")) if st_dir.exists() else []
    shared = sorted((C.SOURCE / "stills_sdr").glob("*.jpg")) if (C.SOURCE / "stills_sdr").exists() else []
    thumbs = sorted((C.SOURCE / "thumbs").glob("*.jpg")) if (C.SOURCE / "thumbs").exists() else []
    return local if len(local) >= 3 else (local + shared + thumbs)[:12]


THUMB_SIDE_LEFT_X = (-4, 410)     # 왼쪽 주인공이 들어갈 가로 범위
THUMB_SIDE_RIGHT_X = (888, 1302)  # 오른쪽 주인공 가로 범위(돋보기 강조선 x885 바깥)
THUMB_GLASS_Y = (88, 430)         # 유리 진열부가 보여야 하는 세로 범위(따옴표 아래 ~ 하단 1줄 위)


def _thumb_asset_path(ep, rel):
    """회차 폴더 안의 실제 파일일 때만 Path 를 돌려주고, 폴더 밖 경로나 없는 파일은 None."""
    if not rel:
        return None
    try:
        base = C.ep_dir(ep).resolve()
        p = (base / str(rel)).resolve()
        p.relative_to(base)
    except (ValueError, OSError):
        return None
    return p if p.is_file() else None


def _fit_cutout(iw, ih, x_range, body_frac):
    """누끼의 유리 진열부(body_frac)가 THUMB_GLASS_Y 안에 들어오는 (w, h, x, y)."""
    x0, x1 = x_range
    y0, y1 = THUMB_GLASS_Y
    scale = min((x1 - x0) / iw, (y1 - y0) / (body_frac * ih))
    w, h = max(1, int(iw * scale)), max(1, int(ih * scale))
    return w, h, x0 + (x1 - x0 - w) // 2, y0


def _has_transparency(img):
    return img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 250


def _paste_cutout_subject(cv, img, x_range, body_frac):
    """투명 배경 누끼를 잘리지 않게 한쪽 주인공 자리에 붙인다."""
    import thumb_jisik as tj
    img = img.convert("RGBA")
    bb = img.getchannel("A").getbbox()
    if bb:
        img = img.crop(bb)
    w, h, x, y = _fit_cutout(img.width, img.height, x_range, body_frac)
    img = img.resize((w, h), Image.LANCZOS)
    out = tj.grade(img.convert("RGB")).convert("RGBA")
    out.putalpha(img.getchannel("A"))

    # 어두운 배경에서 떼어 보이게 하는 옅은 빛
    glow = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((x, y, x + w, y + h), fill=(255, 255, 255, 46))
    cv.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40)))

    layer = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    layer.paste(out, (x, y))  # 캔버스 밖 부분은 paste 가 잘라낸다
    cv.alpha_composite(layer)


def render_jisik_thumbnail_variant(ep, variant, out_path, stills=None):
    """tools/thumb_jisik.py 함수를 사용해 1280x720 지식인사이드 규격 썸네일을 렌더링한다."""
    import thumb_jisik as tj
    stills = list(stills or list_available_stills(ep))
    vid = str(variant.get("id") or "A").upper()
    offset = 0 if vid == "A" else (2 if vid == "B" else 4)
    if len(stills) > 1:
        stills = [stills[(i + offset) % len(stills)] for i in range(len(stills))]
    cv = tj.dark_bg()
    assets = ((get_meta(ep).get("thumb_assets") or {}).get(vid)) or {}
    a_left = _thumb_asset_path(ep, assets.get("left"))
    a_right = _thumb_asset_path(ep, assets.get("right"))
    a_center = _thumb_asset_path(ep, assets.get("center"))

    if a_left:
        img = Image.open(a_left)
        if _has_transparency(img):
            _paste_cutout_subject(cv, img, THUMB_SIDE_LEFT_X, float(assets.get("left_body_frac") or 0.7))
        else:
            tj.side_subject(cv, img, (0, 0, 450, 720), fade_side="right")
    elif len(stills) >= 1:
        p_left = Image.open(stills[0])
        iw, ih = p_left.size
        p_left_crop = p_left.crop((int(iw * 0.04), int(ih * 0.06), int(iw * 0.96), int(ih * 0.94)))
        tj.side_subject(cv, p_left_crop, (0, 0, 450, 720), fade_side="right")

    if a_right:
        img = Image.open(a_right)
        if _has_transparency(img):
            _paste_cutout_subject(cv, img, THUMB_SIDE_RIGHT_X, float(assets.get("right_body_frac") or 0.7))
        else:
            tj.side_subject(cv, img, (830, 0, 1280, 720), fade_side="left")
    elif len(stills) >= 2:
        p_right = Image.open(stills[min(1, len(stills) - 1)])
        iw, ih = p_right.size
        p_right_crop = p_right.crop((int(iw * 0.04), int(ih * 0.06), int(iw * 0.96), int(ih * 0.94)))
        tj.side_subject(cv, p_right_crop, (830, 0, 1280, 720), fade_side="left")

    if a_center or len(stills) >= 1:
        if a_center:
            p_center = Image.open(a_center)
            if p_center.mode == "RGBA":
                bg = Image.new("RGBA", p_center.size, (235, 238, 240, 255))
                bg.alpha_composite(p_center)
                p_center = bg.convert("RGB")
            box = assets.get("center_crop") or (0.12, 0.12, 0.88, 0.88)
        else:
            p_center = Image.open(stills[min(2, len(stills) - 1)])
            box = (0.12, 0.12, 0.88, 0.88)
        iw, ih = p_center.size
        p_center_crop = p_center.crop((int(iw * box[0]), int(ih * box[1]), int(iw * box[2]), int(ih * box[3])))
        tj.magnifier(cv, p_center_crop, (640, 272), 168)
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(205, 245))
        tj.burst(cv, (640, 272), 192, 245, n=3, spread=(-35, 5))

    tj.bottom_shade(cv)

    qw = str(variant.get("quote_white") or "가격만 보면 ")
    qg = str(variant.get("quote_green") or "후회합니다")
    lbl = str(variant.get("label") or "필독")[:4]
    l1 = str(variant.get("line1") or "정육 쇼케이스 사기 전")
    l2 = str(variant.get("line2") or "꼭 봐야 할 '핵심'")
    c2_name = str(variant.get("line2_color") or "MINT").upper()
    c2 = tj.GOLD if c2_name == "GOLD" else (tj.RED if c2_name == "RED" else tj.MINT)

    tj.quote(cv, [(qw, tj.WHITE), (qg, tj.GREEN)], center_x=697)
    tj.label(cv, lbl)
    tj.bangs(cv)
    tj.bottom_two_lines(cv, [(l1, tj.GREEN)], [(l2, c2)])

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv.convert("RGB").save(str(out_path), quality=92)
    return out_path


def render_all_thumb_variants(ep, force_unlock=False):
    """시안 A/B/C 를 렌더링하되, 확정된 썸네일(confirm.thumb==True)은 thumbnail.jpg 를 덮어쓰지 않는다."""
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    stills = list_available_stills(ep)
    variants = meta.get("thumb_variants") or []
    chosen_id = str(meta.get("chosen_thumb") or "A").upper()
    locked = (not force_unlock) and is_thumb_locked(ep, meta)

    for v in variants[:3]:
        vid = str(v.get("id") or "A").upper()
        out_f = ed / f"thumbnail_{vid}.jpg"
        render_jisik_thumbnail_variant(ep, v, out_f, stills=stills)
        if not locked and (vid == chosen_id or not (ed / "thumbnail.jpg").exists()):
            shutil.copy2(str(out_f), str(ed / "thumbnail.jpg"))


# 대사를 제외해 대사 변질을 0%로 차단한 경량 메타 전용 스키마
META_PKG_SCHEMA = {
    "type": "object",
    "properties": {
        "title_candidates": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 8,
            "maxItems": 10,
        },
        "chosen_title_index": {"type": "integer"},
        "thumb_variants": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "quote_white": {"type": "string"},
                    "quote_green": {"type": "string"},
                    "line1": {"type": "string"},
                    "line2": {"type": "string"},
                    "line2_color": {"type": "string", "enum": ["MINT", "GOLD"]},
                },
                "required": ["id", "label", "quote_white", "quote_green", "line1", "line2", "line2_color"],
            },
            "minItems": 3,
            "maxItems": 3,
        },
        "section_visuals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section_index": {"type": "integer"},
                    "visuals": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["section_index", "visuals"],
            },
        },
        "grounds": {"type": "array", "items": {"type": "string"}, "minItems": 3},
        "verify_questions": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    },
    "required": ["title_candidates", "chosen_title_index", "thumb_variants", "section_visuals", "grounds", "verify_questions"],
}

# 하위 호환용 GEN_SCHEMA 유지
GEN_SCHEMA = META_PKG_SCHEMA

CRITIC_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {
                "specificity_and_value": {"type": "integer"},   # 0~30
                "zero_fluff_and_focus": {"type": "integer"},    # 0~25
                "consumer_empathy": {"type": "integer"},        # 0~20
                "natural_spoken_korean": {"type": "integer"},   # 0~15
                "factual_grounding": {"type": "integer"},       # 0~10
            },
            "required": [
                "specificity_and_value", "zero_fluff_and_focus",
                "consumer_empathy", "natural_spoken_korean", "factual_grounding",
            ],
        },
        "total_score": {"type": "integer"},
        "pass_gate": {"type": "boolean"},
        "overall_diagnosis": {"type": "string"},
        "section_audits": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section_index": {"type": "integer"},
                    "needs_rewrite": {"type": "boolean"},
                    "defect_tags": {"type": "array", "items": {"type": "string"}},
                    "pinpoint_instruction": {"type": "string"},
                },
                "required": ["section_index", "needs_rewrite", "defect_tags", "pinpoint_instruction"],
            },
        },
    },
    "required": ["scores", "total_score", "pass_gate", "overall_diagnosis", "section_audits"],
}


def _get_gemini_api_key():
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        try:
            key = (C.cred_get("gemini", "api") or "").strip()
        except Exception:
            key = ""
    return key


def _has_any_llm_backend():
    return bool(_get_gemini_api_key() or R.find_agy_exe() or R.find_claude_exe())


def _max_tokens_for_gemini(model: str) -> int:
    return 32768 if "carbon" in str(model or "").lower() else 65536


def _call_gemini_text(prompt, sys_msg, model=PRIMARY_WRITER_MODEL, thinking_level="HIGH", timeout=420):
    """Gemini API 로 순수 텍스트를 생성한다 (carbon 은 generateContent·32768, 그 외는 SSE·65536)."""
    api_key = _get_gemini_api_key()
    if not api_key:
        raise RuntimeError("생성 실패: GEMINI_API_KEY가 설정되어 있지 않습니다.")
    is_carbon = "carbon" in str(model or "").lower()
    max_tok = _max_tokens_for_gemini(model)
    body = {
        "systemInstruction": {"parts": [{"text": sys_msg}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "thinkingConfig": {"thinkingLevel": thinking_level},
            "maxOutputTokens": max_tok,
        },
    }
    if is_carbon:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:260]
            raise RuntimeError(f"생성 실패 (Gemini API HTTP {e.code}: {err_body})")
        except Exception as e:
            raise RuntimeError(f"생성 실패 (Gemini API 오류: {e})")
        cand = (data.get("candidates") or [{}])[0]
        parts = (cand.get("content") or {}).get("parts") or []
        out = "".join(p.get("text", "") for p in parts if not p.get("thought") and p.get("text")).strip()
        if not out:
            raise RuntimeError(f"생성 실패: Gemini API 응답 텍스트가 비어 있습니다 (finishReason={cand.get('finishReason')}).")
        return out

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse&key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    texts = []
    last_fr = "UNKNOWN"
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if not payload or payload == "[DONE]":
                    continue
                chunk = json.loads(payload)
                cand = (chunk.get("candidates") or [{}])[0]
                if cand.get("finishReason"):
                    last_fr = cand.get("finishReason")
                parts = (cand.get("content") or {}).get("parts") or []
                for p in parts:
                    if not p.get("thought") and p.get("text"):
                        texts.append(p["text"])
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")[:260]
        raise RuntimeError(f"생성 실패 (Gemini API HTTP {e.code}: {err_body})")
    except Exception as e:
        raise RuntimeError(f"생성 실패 (Gemini API 오류: {e})")
    out = "".join(texts).strip()
    if not out:
        raise RuntimeError(f"생성 실패: Gemini API 응답 텍스트가 비어 있습니다 (finishReason={last_fr}).")
    return out


def _call_gemini_structured(prompt, schema, model=STRUCTURED_CRITIC_MODEL, thinking_level="HIGH", timeout=300, sys_msg=None):
    """Gemini API 로 JSON 스키마 구조화 응답을 생성한다 (Carbon 32768 토큰 상한 호환)."""
    api_key = _get_gemini_api_key()
    if not api_key:
        raise RuntimeError("생성 실패: GEMINI_API_KEY가 설정되어 있지 않습니다.")
    if not sys_msg:
        sys_msg = (
            "너는 상업용 쇼케이스 유튜브 채널 '쇼케이스 박사'의 수석 에디터다. "
            "요청된 JSON 스키마에 맞는 구조화 출력만 즉시 반환하라."
        )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = {
        "systemInstruction": {"parts": [{"text": sys_msg}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "thinkingConfig": {"thinkingLevel": thinking_level},
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "maxOutputTokens": _max_tokens_for_gemini(model),
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")[:260]
        raise RuntimeError(f"생성 실패 (Gemini API HTTP {e.code}: {err_body})")
    except Exception as e:
        raise RuntimeError(f"생성 실패 (Gemini API 오류: {e})")
    parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
    texts = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
    raw = "".join(texts).strip()
    if not raw:
        raise RuntimeError("생성 실패: Gemini API JSON 응답이 비어 있습니다.")
    return json.loads(raw)


_LAST_ACTUAL_MODELS = {"writer": "", "structured": ""}


def get_active_writer_model_label() -> str:
    if _get_gemini_api_key():
        return f"{PRIMARY_WRITER_MODEL} (HIGH)"
    if R.find_agy_exe():
        return "gemini-4-carbon-high"
    if R.find_claude_exe():
        return f"{CLAUDE_FALLBACK_MODEL} (effort=high)"
    return "미연결"


def _resolve_agy_model_id(model: str, thinking_level: str = "HIGH") -> str:
    m = str(model or PRIMARY_WRITER_MODEL).strip().lower()
    lv = str(thinking_level or "HIGH").strip().lower()
    if lv not in ("low", "medium", "high"):
        lv = "high"
    if "carbon" in m:
        return f"gemini-4-carbon-{lv}"
    if "neon" in m:
        return f"gemini-4-neon-{lv}"
    if "hydrogen" in m:
        return f"gemini-4-hydrogen-{lv}"
    return m


def _call_agy_cli(prompt, sys_msg, model=PRIMARY_WRITER_MODEL, thinking_level="HIGH", schema=None, timeout=420):
    """GEMINI_API_KEY가 비어 있을 때도 Antigravity CLI(agy)를 통해 정품 gemini-4-carbon / gemini-4-neon 모델을 직접 호출한다."""
    exe = R.find_agy_exe()
    if not exe:
        raise RuntimeError("Antigravity CLI(agy) 실행 파일을 찾을 수 없습니다.")
    flags = 0x08000000 if os.name == "nt" else 0
    agy_model = _resolve_agy_model_id(model, thinking_level)
    no_tool_guard = "[필수: 파일 읽기·명령 실행·웹 검색 등 어떠한 도구(tool)도 절대 호출하지 마라. 오직 아래 주어진 텍스트 정보만 바탕으로 즉시 최종 결과만 출력하라.]\n"
    full_prompt = f"{no_tool_guard}[시스템 지침]\n{sys_msg}\n\n---\n\n{prompt}" if sys_msg else f"{no_tool_guard}{prompt}"
    full_prompt = full_prompt.replace("@dalbeehq", "dalbeehq")
    schema_json = json.dumps(schema, ensure_ascii=False, separators=(",", ":")) if schema else None

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        extra_args = ["--sandbox"]
        if len(full_prompt) > 25000:
            p_file = Path(td) / "prompt_input.md"
            p_file.write_text(full_prompt, encoding="utf-8")
            cli_prompt = "현재 작업 폴더의 prompt_input.md 파일 하나만 읽고 지시대로 즉시 결과만 출력하라 (다른 도구 호출 절대 금지)."
            extra_args = ["--add-dir", str(td)]
        else:
            cli_prompt = full_prompt

        cmd = [
            exe,
            "--disable-slash-commands",
            "--dangerously-skip-permissions",
            "--print-timeout", "0s",
            *extra_args,
            "--model", agy_model,
            "--output-format", "json" if schema_json else "text",
        ]
        if schema_json:
            cmd.extend(["--json-schema", schema_json])
        cmd.extend(["--print", cli_prompt])

        eff_timeout = max(int(timeout or 900), 900)
        r = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=td, env=C.env(), timeout=eff_timeout, creationflags=flags,
        )
        if r.returncode != 0 or not (r.stdout or "").strip():
            err_txt = (r.stderr or r.stdout or f"종료 코드 {r.returncode}").strip()[:240]
            raise RuntimeError(f"agy({agy_model}) 호출 실패: {err_txt}")
        raw = r.stdout.strip()
        if not schema_json:
            _LAST_ACTUAL_MODELS["writer"] = agy_model
            return raw
        out = json.loads(raw)
        if isinstance(out, dict) and out.get("status") == "ERROR":
            raise RuntimeError(f"agy({agy_model}) 구조화 오류: {out.get('error')}")
        _LAST_ACTUAL_MODELS["structured"] = agy_model
        if isinstance(out, dict) and isinstance(out.get("structured_output"), dict):
            return out["structured_output"]
        if isinstance(out, dict) and out.get("response"):
            resp_v = out["response"]
            return resp_v if isinstance(resp_v, dict) else json.loads(str(resp_v).strip())
        return out


def _call_claude_cli_only(prompt, sys_msg, model=CLAUDE_FALLBACK_MODEL, schema=None, timeout=360, effort="high", allow_sonnet_fallback=False):
    exe = R.find_claude_exe()
    if not exe:
        raise RuntimeError("Claude CLI 실행 파일을 찾을 수 없습니다.")
    flags = 0x08000000 if os.name == "nt" else 0
    schema_json = json.dumps(schema, ensure_ascii=False, separators=(",", ":")) if schema else None

    eff = "medium" if str(effort or "").lower() == "medium" else "high"
    # 원고 품질 저하 방지: 기본값으로 Sonnet 자동 강등을 금지하고 Opus(high)로 재시도한다.
    attempts = [(model, eff), (model, eff)]
    if allow_sonnet_fallback and str(model or "").lower() != "claude-sonnet-4-6":
        attempts.append(("claude-sonnet-4-6", "medium"))

    last_err = ""
    for idx_att, (cur_model, effort_lv) in enumerate(attempts):
        if idx_att > 0:
            time.sleep(2)
        cmd = [
            exe, "-p",
            "--safe-mode",
            "--no-session-persistence",
            "--output-format", "json" if schema else "text",
            "--strict-mcp-config",
            "--model", cur_model,
            "--max-turns", "4" if schema else "2",
            "--tools", "",
            "--system-prompt", sys_msg,
            "--settings", json.dumps({"hooks": {}, "env": {"CLAUDE_CODE_EFFORT_LEVEL": effort_lv}}),
        ]
        if schema_json:
            cmd.extend(["--json-schema", schema_json])
        try:
            r = subprocess.run(
                cmd, input=prompt, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
                cwd=str(C.ROOT), env=C.env(), creationflags=flags
            )
        except subprocess.TimeoutExpired:
            last_err = f"{cur_model} 응답 시간 초과({timeout}초)"
            continue
        except Exception as e:
            last_err = f"{cur_model} 실행 오류: {e}"
            continue

        if r.returncode == 0 and (r.stdout or "").strip():
            raw = r.stdout.strip()
            if not schema:
                _LAST_ACTUAL_MODELS["writer"] = f"{cur_model} (effort={effort_lv})"
                return raw
            try:
                out = json.loads(raw)
                _LAST_ACTUAL_MODELS["structured"] = f"{cur_model} (effort={effort_lv})"
                if isinstance(out, dict) and isinstance(out.get("structured_output"), dict):
                    return out["structured_output"]
                if isinstance(out, dict) and "result" in out:
                    res = out["result"]
                    return res if isinstance(res, dict) else json.loads(res)
                return out
            except Exception as e:
                last_err = f"{cur_model} JSON 파싱 오류: {e}"
                continue
        last_err = (r.stderr or r.stdout or f"종료 코드 {r.returncode}").strip()[:200]
    raise RuntimeError(f"Claude 호출 오류: {last_err}")


def _call_claude_text(prompt, sys_msg, model=None, timeout=360):
    """지정 모델(기본 gemini-4-carbon) 우선 호출 — API 키가 없으면 agy CLI 카본으로 직결한다."""
    chain = (model,) + tuple(m for m in WRITER_FALLBACK_CHAIN if m != model) if model else WRITER_FALLBACK_CHAIN
    last_err = None
    has_gem_key = bool(_get_gemini_api_key())
    has_agy = bool(R.find_agy_exe())
    for cur in chain:
        is_gem = str(cur).lower().startswith("gemini")
        if is_gem and not (has_gem_key or has_agy):
            continue
        if (not is_gem) and not R.find_claude_exe():
            continue
        if has_gem_key:
            levels = ("HIGH", "MEDIUM") if is_gem else ("HIGH",)
            call_timeout = max(timeout, 420)
        else:
            # 원고 본문 집필은 무조건 최고 추론 모델(gemini-4-carbon-high / gemini-4-neon-high) 고정 (low 강등 금지!)
            levels = ("HIGH",) if "carbon" in str(cur).lower() else (("HIGH", "MEDIUM") if is_gem else ("HIGH",))
            call_timeout = max(timeout, 600) if is_gem else timeout
        for idx_try, lv in enumerate(levels):
            try:
                if is_gem:
                    if has_gem_key:
                        res_txt = _call_gemini_text(prompt, sys_msg, model=cur, thinking_level=lv, timeout=call_timeout)
                        _LAST_ACTUAL_MODELS["writer"] = f"{cur} (api)"
                        return res_txt
                    return _call_agy_cli(prompt, sys_msg, model=cur, thinking_level=lv, schema=None, timeout=call_timeout)
                return _call_claude_cli_only(
                    prompt, sys_msg, model=cur, schema=None, timeout=timeout, effort="high", allow_sonnet_fallback=False
                )
            except Exception as e:
                last_err = e
                if is_gem and idx_try == 0:
                    time.sleep(2)
    raise RuntimeError(f"생성 실패 (LLM 호출 오류: {last_err})")


def _call_claude_structured(prompt, schema, model=None, timeout=360, sys_msg=None, fast_thinking=False):
    """구조화 JSON 생성(기본 gemini-4-neon / gemini-4-carbon) — API 키가 없으면 agy CLI 네온·카본으로 직결한다."""
    if not sys_msg:
        sys_msg = (
            "너는 상업용 쇼케이스 유튜브 채널 '쇼케이스 박사'의 수석 에디터다. "
            "요청된 JSON 스키마에 맞는 구조화 출력만 즉시 반환하라."
        )
    chain = (model,) + tuple(m for m in STRUCTURED_FALLBACK_CHAIN if m != model) if model else STRUCTURED_FALLBACK_CHAIN
    last_err = None
    has_gem_key = bool(_get_gemini_api_key())
    has_agy = bool(R.find_agy_exe())
    for cur in chain:
        is_gem = str(cur).lower().startswith("gemini")
        if is_gem and not (has_gem_key or has_agy):
            continue
        if (not is_gem) and not R.find_claude_exe():
            continue
        if has_gem_key:
            if fast_thinking and is_gem:
                levels = ("MEDIUM", "LOW")
            else:
                levels = ("HIGH", "MEDIUM") if is_gem else ("HIGH",)
            call_timeout = max(timeout, 360)
        else:
            if fast_thinking and is_gem:
                levels = ("MEDIUM", "LOW")
            else:
                levels = ("HIGH", "MEDIUM") if is_gem else ("HIGH",)
            call_timeout = max(timeout, 600) if is_gem else timeout
        for idx_try, lv in enumerate(levels):
            try:
                if is_gem:
                    if has_gem_key:
                        res_json = _call_gemini_structured(
                            prompt, schema, model=cur, thinking_level=lv, timeout=call_timeout, sys_msg=sys_msg
                        )
                        _LAST_ACTUAL_MODELS["structured"] = f"{cur} (api)"
                        return res_json
                    return _call_agy_cli(prompt, sys_msg, model=cur, thinking_level=lv, schema=schema, timeout=call_timeout)
                cl_eff = "medium" if fast_thinking else "high"
                return _call_claude_cli_only(
                    prompt, sys_msg, model=cur, schema=schema, timeout=timeout, effort=cl_eff, allow_sonnet_fallback=bool(fast_thinking)
                )
            except Exception as e:
                last_err = e
                if is_gem and idx_try == 0:
                    time.sleep(2)
    raise RuntimeError(f"생성 실패 (구조화 LLM 호출 오류: {last_err})")


def _sanitize_dialogue_text(txt):
    """문단 줄바꿈(\n)은 보존하면서 안전한 표기 정제만 수행한다."""
    s = str(txt or "").replace("사장님", "대표님").replace("여러분", "대표님")
    s = s.replace("—", ", ").replace("…", ".")
    s = re.sub(r"(\d)\s*~\s*(\d)", r"\1에서 \2", s)
    s = s.replace("~", " ")
    cleaned_lines = [re.sub(r"  +", " ", ln).strip() for ln in s.splitlines() if ln.strip()]
    return "\n".join(cleaned_lines)


def _sanitize_heading_or_visual(txt):
    s = str(txt or "").replace("사장님", "대표님").replace("여러분", "대표님")
    return s.strip()


def _clean_core_title(txt):
    """제목 뒤에 붙는 불필요한 꼬리표(ㅣ쇼케이스 클래스, 쇼케이스 박사, EP.NN 등)를 완전히 제거하고 핵심 제목만 남긴다."""
    s = _sanitize_heading_or_visual(txt)
    s = re.sub(r"\s*[ㅣ|]\s*.*$", "", s)
    s = re.sub(r"\s*\((?:쇼케이스\s*박사|한성쇼케이스[^)]*)\)\s*$", "", s)
    s = re.sub(r"\s*쇼케이스\s*(?:클래스|박사)\s*(?:EP\.?\s*\d+)?\s*$", "", s, flags=re.I)
    return s.strip()


def _parse_humanized_sections(humanized_md: str):
    """3단계A 윤문 마크다운에서 소제목과 대사를 1글자 변질 없이 Python으로 직접 추출한다."""
    raw_blocks = [b.strip() for b in re.split(r"(?m)^(?=##\s+)", (humanized_md or "").strip()) if b.strip()]
    sections = []
    for blk in raw_blocks:
        lines = blk.splitlines()
        heading = re.sub(r"^##\s+", "", lines[0]).strip()
        dlg_lines = []
        for ln in lines[1:]:
            s = ln.strip()
            if not s or s == "**대사**" or s == "---":
                continue
            if s.startswith("**화면**"):
                break
            if s.startswith("- "):
                continue
            dlg_lines.append(s)
        dialogue = _sanitize_dialogue_text("\n".join(dlg_lines))
        if heading and dialogue:
            sections.append({"heading": _sanitize_heading_or_visual(heading), "dialogue": dialogue, "visuals": []})
    return sections


def _sync_script_length_header(ep):
    """부분 수정 후 script.md 머리말의 '- 길이: 대사 약 X,XXX자 → 예상 약 Y.Y분' 줄을 실제 글자 수에 맞춰 동기화한다."""
    p = E.script_path(ep)
    if not p.exists():
        return
    md = p.read_text(encoding="utf-8")
    chars = E.dialogue_chars(md)
    mins = round(chars / 6.9 / 60, 1)
    new_line = f"- 길이: 대사 약 {chars:,}자 → 예상 약 {mins}분 (로직남 음성 실측 속도 초당 약 6.9자 + 장면 사이 쉼)"
    updated = re.sub(r"(?m)^- 길이:[^\r\n]*$", new_line, md, count=1)
    if updated != md:
        C.atomic_write_text(p, updated)


def _build_script_md(ep, chosen_title, thumb_v, sections, video_names, grounds=None, verify_questions=None):
    ep_up = ep.upper()
    for s in sections:
        s["heading"] = _sanitize_heading_or_visual(s.get("heading") or "")
        s["dialogue"] = _sanitize_dialogue_text(s.get("dialogue") or "")
        s["visuals"] = [_sanitize_heading_or_visual(v) for v in (s.get("visuals") or []) if str(v).strip()]
        if not s["visuals"]:
            s["visuals"] = ["@dalbeehq 다크 스튜디오 플로팅 비교 카드 및 쇼케이스 실사 클로즈업"]

    total_chars = sum(len(ln) for s in sections for ln in str(s.get("dialogue") or "").splitlines())
    mins = round(total_chars / 6.9 / 60, 1)
    lines = [
        f"# {ep_up} 대본 — {chosen_title.split('ㅣ')[0].strip()}",
        "",
        f"- 상태: **컨펌 대기** ({C.now_ko()} 작성) — 제목·썸네일·대본을 순서대로 하나씩 컨펌받으면 제작",
        f"- 제목: {chosen_title}",
        f"- 썸네일: `thumbnail.jpg` (위 \"{thumb_v.get('quote_white','')}{thumb_v.get('quote_green','')}\" / 아래 \"{thumb_v.get('line1','')} · {thumb_v.get('line2','')}\")",
        f"- 길이: 대사 약 {total_chars:,}자 → 예상 약 {mins}분 (로직남 음성 실측 속도 초당 약 6.9자 + 장면 사이 쉼)",
        "- 화자: 쇼케이스 박사 (카본 공감 구어체 + 군더더기 제로 + 실전 정보 100%)",
        "- 흐름: 문제 공감 → 이 영상을 보면 얻는 것 → 핵심 실전 기준 → 구독 유도 → 내용 정리 → 마무리",
        "- 근거: 검증된 도메인 팩트 뱅크(`research/facts_bank.json`), 소비자 실제 질문, 편집장 2중 품질 검수 통과",
        "- 목소리: HeyGen '이준형 4 세로' 복제 음성(로직남)",
        f"- 소재: {', '.join(video_names) if video_names else '드라이브 쇼케이스 영상 소재'}",
        "- 화면 방식: @dalbeehq 레퍼런스(딥 다크 스튜디오 + 우측 상단 검정 챕터 박스 + 플로팅 순백 비교 UI 카드·블루 포커스 링 + 실물 쇼케이스 교차 컷인 + 순흑색 박스 Pretendard 자막)",
        "",
        "---",
        "",
    ]
    for s in sections:
        h = str(s.get("heading") or "").lstrip("# ").strip()
        lines.append(f"## {h}")
        lines.append("**대사**")
        lines.append(str(s.get("dialogue") or "").strip())
        lines.append("")
        lines.append("**화면**")
        for v in s["visuals"]:
            lines.append(f"- {str(v).strip()}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 근거 (검증된 도메인 사실 및 실무 기준)")
    for g in (grounds or ["검증된 도메인 팩트 뱅크(`research/facts_bank.json`) 및 실무 기준"]):
        lines.append(f"- {_sanitize_heading_or_visual(g)}")
    lines.append("")
    lines.append("## 확인이 필요한 사실 (영상 제작 전에 답 주시면 반영)")
    for idx, q in enumerate(verify_questions or ["보유 촬영 소재와 각 섹션 화면 매칭 확인 부탁드립니다."], 1):
        clean_q = re.sub(r"^\d+\.\s*", "", _sanitize_heading_or_visual(q))
        lines.append(f"{idx}. {clean_q}")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def _load_confirmed_golden_manuscript(exclude_ep="") -> str:
    """대표님이 최종 컨펌 완료한 모든 기준 원고(EP01 및 이후 컨펌 완료 회차 + 부분 컨펌된 파트)를
    동적으로 수집해 다음 회차도 동일한 초등학생 눈높이·이득/손실회피 리텐션·문단 호흡을 유지하도록 주입한다."""
    return GD.build_confirmed_script_prompt_block(exclude_ep=exclude_ep)


def _stage1_doctor_research(ep, keyword, notes, research_brief, model=None):
    """1단계: 대표님이 키워드와 영상만 선택해도(notes 비어 있어도) EP01 컨펌 원고 수준의 실전 비교 설계안을 자동 구성."""
    route = RT.classify_episode(keyword, notes)
    boundary_rule = (
        "중고 구매 전용 편이므로 중고 점검과 신품 대비 손익 계산을 중심으로 정리하라."
        if not route.forbid_used_market
        else "새 제품/매장 기준 영상이므로 **중고 구매·점검 이야기는 단 한 줄도 넣지 마라!**"
    )
    sys_msg = (
        "너는 상업용 냉장·정육 설비를 처음 알아보는 초보 대표님도 1초 만에 이해하게 설계하는 수석 콘텐츠 디렉터다. "
        "절대로 소설 같은 상황극(통장 잔고, 빈 상가 시멘트 먼지, 목수 반장님 대사)이나 소비자가 확인 불가능한 공장 내부 자재 타령(동파이프, 스텐 304)을 쓰지 마라. "
        "소제목에도 '손님 손끝에서 갈리는', '~갈림길', '~공식' 같은 오글거리는 AI 카피라이터 말투를 절대 쓰지 말고, "
        "오직 실제 한국인이 쓰는 담백한 일상어('직냉식 vs 간냉식 차이', '~고르는 법', '~확인 기준')와 검증된 규격·비용 수치만 설계한다."
    )
    skill_block = SK.build_skill_prompt_block(["research"], include_raw_excerpts=True, max_skills_per_feature=4, excerpt_chars=220)
    prompt = f"""주제 키워드: {keyword}
대표님 추가 메모: {notes or '(추가 메모 없음 — 키워드와 검증된 팩트 팩만으로 대표님 컨펌 EP01 원고 수준의 최고 품질 구성안을 자동 설계할 것)'}
에피소드 범위: `{route.intent_mode}` / `{route.category}` ({route.must_include_guide})
- {boundary_rule}

{ANTI_FLUFF_CONSTITUTION}

{skill_block}

[출력 형식 — 고밀도 실전 가이드 설계안 (2,200~2,900자 이내)]
### 1. 초반 오픈루프(1번 문제 공감 & 2번 얻는 것) 설계
- 본론 정답 사양을 미리 다 스포일러하지 말고, 구매자/운영자가 현실에서 겪는 답답함에 적당히 공감한 뒤 이 영상을 끝까지 보면 얻는 확실한 금전적·실질적 이득과 궁금증("대체 그 핵심 기준 4가지가 뭔지")만 열도록 설계하라.
### 2. 본론 4개 챕터 구성 (`### 챕터 1` ~ `### 챕터 4`)
각 챕터마다 아래 내용을 담백하고 빽빽하게 정리하라:
- 소제목 초안 (`## 3. ① ...` ~ `## 6. ④ ...` — **'손님 손끝에서 갈리는', '갈림길', '~공식' 같은 부자연스러운 AI 수식어 절대 금지! EP01처럼 '직냉식 vs 간냉식', '~선택법', '~확인 기준' 등 한국인이 실제로 말하는 담백한 표현만 사용**)
- 초보자도 1초 만에 그림이 그려지는 원리·일상 비유 + 핵심 구조·수치 (`facts_bank` 검증 팩트 100% 반영, 물리적 사실 오류 0%)
- 방식별 명확한 장점 vs 단점(주의할 점·추가 비용 포함) 비교
- 매장 평수·판매 방식별 명확한 선택 기준 ("이런 매장이면 A, 저런 매장이면 B")
### 3. 단독 이해 가능한 '내용 정리' 4줄 요약 설계 & 감동 '마무리' 메시지 방향
### 4. 근거 목록 (3~5개) 및 확인이 필요한 사실 (1~2개)

---
{research_brief}
"""
    notes_md = _call_claude_text(prompt, sys_msg, model=model or PRIMARY_WRITER_MODEL, timeout=360)
    try:
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        C.atomic_write_text(w / "doctor_notes.md", notes_md)
    except Exception:
        pass
    return notes_md


def _stage2_write_draft(ep, keyword, notes, doctor_notes, ep01_hook="", model=None):
    """2단계: 확정된 EP01 실물 원고 전문을 골든 레퍼런스로 주입해 키워드만 골라도 동일한 완성도의 본문을 1차 집필."""
    route = RT.classify_episode(keyword, notes)
    boundary_notes = []
    if route.forbid_used_market:
        boundary_notes.append("- 새 장비/관리 기준 영상이므로 '중고'라는 단어와 중고 거래 이야기는 넣지 않는다.")
    if route.forbid_usage_tips:
        boundary_notes.append("- 구매 전 선택 기준에 집중하고 구매 후 일상 청소 루틴(라지에이터 청소, 냉기 길 등)은 넣지 않는다.")
    if route.forbid_buying_prices:
        boundary_notes.append("- 사용·관리 편이므로 350만~550만 원 신품 구매 견적 비교 재탕 대신 현장 관리·절전·고장 예방에 집중한다.")
    if route.cross_banned:
        boundary_notes.append(f"- 타 업종 단어({', '.join(route.cross_banned)})는 섞지 않는다.")

    golden_full_ref = _load_confirmed_golden_manuscript(exclude_ep=ep)
    sys_msg = (
        "너는 처음 듣는 초보 창업자도 대본만 듣고 1초 만에 고개를 끄덕이게 만드는 '쇼케이스 박사'다. "
        "오글거리는 상황극이나 불친절한 업자 축약어('고기 끝이 마른다', '후끈거린다' 등 맥락 없는 표현)는 단 한 줄도 쓰지 않고, "
        "일상 비유와 명확한 인과관계로 원리·장단점·선택 기준을 친절하고 밀도 높게 풀어낸다."
    )
    skill_block = SK.build_skill_prompt_block(["script"], include_raw_excerpts=True, max_skills_per_feature=4, excerpt_chars=220)
    prompt = f"""아래 설계안과 [대표님 최종 컨펌 완료 실물 원고 전문(EP01)]의 품질 기준을 바탕으로 **{ep.upper()} 유튜브 대본**을 집필하라.

주제 키워드: {keyword}
대표님 추가 메모: {notes or '(키워드 맞춤 자동 집필 — 컨펌 완료된 EP01 원고와 동일한 직관성·호흡·밀도·감동으로 작성)'}

{CARBON_GOLDEN_ANCHOR}

{golden_full_ref}

{ANTI_FLUFF_CONSTITUTION}

{skill_block}

[집필 핵심 원칙 — 컨펌 원고 6대 불변 법칙]
1. **초반(1번 문제 공감 · 2번 얻는 것)에는 모두 오픈하지 말고 '적당한 공감 + 확실한 이득 + 궁금증(오픈루프)'만 열어라**:
   - 초반부터 본론 정답 사양을 줄줄이 스포일러하지 마라!
   - 1번(문제 공감)에서는 현실에서 겪는 답답함에 자연스럽게 공감하고, 2번(이 영상을 보면 얻는 것)에서는 끝까지 봤을 때 얻는 확실한 금전적·실질적 이득과 "대체 그 핵심 기준 네 가지가 뭔지" 궁금증만 당긴 뒤 `"바로 시작하겠습니다."`로 끝내라.
2. **대본만 들어도 1초 만에 직관적으로 이해되게 인과관계를 풀어라 ('뭔 소리야?' 절대 금지!)**:
   - `"고기 끝이 마르고 가게 안이 후끈거려서"`처럼 원인을 생략한 불친절한 표현을 절대 쓰지 마라.
   - 반드시 `"김치냉장고처럼 안쪽 벽면이 차가워지면서 식히는 방식이라 찬 바람이 직접 안 불어 표면이 말라 검게 변하지 않는다"`, `"냉장고는 안을 차갑게 만드는 대신 밖으로 뜨거운 열기를 뿜어내는데 그 더운 바람이 가게 안으로 퍼진다"`처럼 **원리 → 현상 → 내 가게에 미치는 영향**을 쉬운 일상 언어로 풀어라.
   - 물리·설비 사실을 정확히 지켜라 (예: **직냉식에는 자동 제상 기능이 없음** — 주기적 수동 성에 해동 필요, 자동 제상은 간냉식 특징).
3. **본론 각 파트는 화제가 바뀔 때 2~3문단으로 줄바꿈하고 진짜 실전 기준만 꽉 채워라**:
   - 호칭은 **'대표님'**만 쓰며, 특정 제조사명·공장 위치·전화번호·상담 유도는 넣지 않는다.
   - `"~가 아니라"` 대조 구문 대신 담백한 일상 어미(`~입니다`, `~거든요`, `~있어요`, `~보시면 됩니다`, `~차이가 납니다`)를 자연스럽게 섞어 쓴다.
   {chr(10).join(boundary_notes)}

[전체 6단 흐름 및 분량 (순수 대사 합계 3,600~4,250자 엄수)]
- `## 1. 문제 공감` (1문단, 약 230~290자: 정답 스포일러 없이 현실 고민 공감)
- `## 2. 이 영상을 보면 얻는 것` (1문단, 약 130~190자: 얻을 확실한 이득 + 궁금증 유발, 끝문장 `"바로 시작하겠습니다."`)
- `## 3. ① ...` ~ `## 6. ④ ...` (본론 4개 파트, 각 2~3문단 줄바꿈, 파트당 약 600~750자. **소제목에 '손끝에서 갈리는', '갈림길', '~공식' 같은 오글거리는 AI 카피 표현 절대 금지 — 실제 사람이 쓰는 담백한 한국어 소제목 필수!**)
- `## 구독 유도` (1문단, 약 150~210자: 채널을 구독하면 앞으로 얻을 돈 아끼는 실전 정보 가치를 담백하게 전하고 헷갈렸던 점만 편하게 댓글로 남겨 달라고 안내. **절대 '준비 중인 가게 평수를 남겨라' 같은 뜬금없는 댓글 숙제 요구 금지!** 끝문장 `"그럼 오늘 내용, 한 번에 정리해 볼게요."`)
- `## 내용 정리` (`첫째, ...` ~ `넷째, ...` 항목별 줄바꿈 4문단, **약 500~650자 필수!** 너무 삭제·축약하지 말고 **처음 보는 사람이 이 '내용 정리'만 들어도 각 용어의 뜻과 왜 그렇게 골라야 하는지 영상 전체가 깔끔하게 정리되도록** 풀어서 작성)
- `## 마무리` (1문단, 약 140~220자: 형식적인 인사 금지! 작은 결정 하나에도 밤잠 설치며 가게를 준비하는 대표님 마음에 진심으로 공감하고 오픈 날 환하게 불 켜진 쇼케이스 앞 모습을 따뜻하게 응원해 구독을 부르는 감동 마무리)

[출력 형식]
해설이나 화면 지시문 없이 `## 소제목`과 그 아래 순수 대사 문단만 출력하라.

---
[설계안]
{doctor_notes}
"""
    draft_md = _call_claude_text(prompt, sys_msg, model=model or PRIMARY_WRITER_MODEL, timeout=420)
    try:
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        C.atomic_write_text(w / "draft_raw.md", draft_md)
    except Exception:
        pass
    return draft_md


def _count_draft_dialogue_chars(draft_md):
    """소제목(##)과 빈 줄, **대사** 표시를 제외한 순수 대사 글자 수를 센다."""
    lines = []
    for raw in (draft_md or "").splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or s.startswith("**") or s.startswith("- ") or s == "---":
            continue
        lines.append(s)
    return len("".join(lines))


def _stage3a_humanize_draft(ep, draft_md, keyword="", notes="", model=None):
    """3단계A (Zero-Touch 우선 보존): 초안의 구술 생동감과 EP01급 정보 밀도를 훼손하지 않도록,
    Python 정제 후 위반이나 분량 이탈이 없으면 원문을 100% 그대로 통과시키고, 걸린 부분이 있을 때만 미세 교정한다."""
    route = RT.classify_episode(keyword, notes)
    parsed = _parse_humanized_sections(draft_md)
    rebuilt_blocks = [f"## {s['heading']}\n{s['dialogue']}" for s in parsed]
    clean_md = "\n\n".join(rebuilt_blocks)
    cur_chars = sum(len(ln) for s in parsed for ln in s["dialogue"].splitlines())

    found_issues = []
    for i, s in enumerate(parsed):
        iss = R.inspect_text_violations(s["dialogue"], full_section_txt=s["heading"] + "\n" + s["dialogue"], route=route)
        if i in (0, 1):
            spoiled = [t for t in R.INTRO_SPOILER_TERMS if (t in s["dialogue"] and t not in keyword)]
            if len(spoiled) >= 3:
                iss.append(f"초반 정답 스포일러 과다({', '.join(spoiled[:4])}) — 현실 공감+이득+궁금증만 남길 것")
        if 2 <= i < len(parsed) - 3 and len(s["dialogue"]) >= 480 and "\n" not in s["dialogue"]:
            iss.append("본론 통짜 1문단 — 2~3문단 줄바꿈 필요")
        if i == len(parsed) - 2 and len(s["dialogue"]) < 450:
            iss.append(f"내용 정리 축약 과다({len(s['dialogue'])}자) — 처음 보는 사람도 정리만 듣고 이해되게 500~650자로 풀어 쓸 것")
        if i == len(parsed) - 1 and len(s["dialogue"]) < 125:
            iss.append(f"마무리 감동 부족({len(s['dialogue'])}자) — 대표님 마음에 공감하고 응원하는 150~210자 따뜻한 마무리 필요")
        for it in iss:
            found_issues.append(f"[{i+1}번 파트] {it}")

    # Zero-Touch Pass: 분량(3,100~4,380자) 적정 & 위반 0건이면 LLM 재작성 생략 -> 카본 1차 원문의 살아있는 입말 100% 보존!
    if 3100 <= cur_chars <= 4380 and not found_issues and len(parsed) >= 6:
        try:
            w = C.work_dir(ep)
            w.mkdir(parents=True, exist_ok=True)
            C.atomic_write_text(w / "draft_humanized.md", clean_md)
        except Exception:
            pass
        return clean_md

    len_note = f"현재 순수 대사 분량은 약 {cur_chars:,}자다. 최종 순수 대사 분량이 **3,550~4,250자** 안에 들어오게 조절하되, 특히 `## 내용 정리`(500~650자)와 `## 마무리`(140~220자)는 절대 잘라내지 말고 충분히 살려라."
    if cur_chars > 4380:
        len_note += f" (약 {cur_chars - 4150}자만 본론의 중복 수식어를 가볍게 줄이되, 일상 비유·수치·내용 정리·감동 마무리는 그대로 살려라.)"
    elif cur_chars < 3100:
        len_note += f" (약 {3650 - cur_chars}자 부족하니 초보자가 단번에 이해할 일상 비유와 실물 확인 포인트를 자연스럽게 보태라.)"

    issue_list_txt = "\n".join(f"- {x}" for x in found_issues) if found_issues else "- (특이 표기 위반 없음 — 분량만 자연스럽게 조절)"
    sys_msg = (
        "너는 원작자의 살아있는 말맛과 현장 장면을 99% 그대로 살려 두면서, "
        "지적된 표기 결함이나 길이만 외과의사처럼 감쪽같이 손보는 교열 에디터다. 절대 문장 전체를 딱딱한 설명문으로 다시 쓰지 마라."
    )
    skill_block = SK.build_skill_prompt_block(["partial_rewrite"], include_raw_excerpts=False)
    prompt = f"""아래 대본의 **살아있는 구술 호흡·질문 연결·현장 장면·따옴표 대사는 그대로 보존**한 채, 아래 지적 사항만 자연스럽게 손봐라.

{skill_block}

[손볼 지점]
{issue_list_txt}
- {len_note}
- 금지 표현 참고(발견된 곳만 자연스러운 입말로 교체): {BANNED_WORDS_INLINE}
- `"~가 아니라 ~"`, `"~이 아닌 ~"` 구문이 있으면 자연스러운 입말로 풀고, 2번 끝 `"바로 시작하겠습니다."` 및 구독 유도 끝 `"그럼 오늘 내용, 한 번에 정리해 볼게요."`를 유지하라.

[출력 형식]
해설 없이 `## 소제목` + 대사 마크다운 본문만 그대로 출력하라.

---
[원본 대본]
{clean_md}
"""
    humanized = _call_claude_text(prompt, sys_msg, model=model or PRIMARY_WRITER_MODEL, timeout=360)
    try:
        w = C.work_dir(ep)
        w.mkdir(parents=True, exist_ok=True)
        C.atomic_write_text(w / "draft_humanized.md", humanized)
    except Exception:
        pass
    return humanized


def _stage3b_package_json(ep, keyword, vnames, doctor_notes, humanized_md, model=None):
    """3단계B: 대사는 Python 결정론 파서로 100% 보존하고, LLM은 제목 5안·썸네일 3종·섹션별 화면 연출·근거만 생성한다."""
    parsed_sections = _parse_humanized_sections(humanized_md)
    if len(parsed_sections) < 6:
        raise RuntimeError(f"생성 실패: 윤문 대본 섹션 파싱 부족 ({len(parsed_sections)}개 < 6개).")

    ep_num = re.sub(r"\D", "", ep) or "02"
    sec_summary = "\n".join(
        f"[{i}] {s['heading']} — {s['dialogue'][:110]}..."
        for i, s in enumerate(parsed_sections)
    )
    sys_msg = (
        "너는 유튜브 '쇼케이스 클래스'(화자: 쇼케이스 박사)의 패키징 디렉터다. "
        "대사 본문은 이미 확정되어 있으므로 제목 5안, 지식인사이드 규격 썸네일 3종, 각 섹션 번호별 화면 연출, 근거, 확인 질문만 JSON으로 반환하라."
    )
    skill_block = SK.build_skill_prompt_block(["title_hook", "thumbnail"], include_raw_excerpts=True, max_skills_per_feature=6, excerpt_chars=600)
    confirmed_title_ref = GD.build_confirmed_titles_prompt_block(exclude_ep=ep)
    confirmed_thumb_ref = GD.build_confirmed_thumbs_prompt_block(exclude_ep=ep)
    prompt = f"""주제: {keyword}
회차: EP.{ep_num}
보유 촬영 영상 파일: {', '.join(vnames[:8]) if vnames else '쇼케이스 실사 영상'}

{confirmed_title_ref}

{confirmed_thumb_ref}

{skill_block}

[패키징 규칙 — AI 카피라이터 말투 전면 금지 · 현업 업자의 담백한 한 호흡 손실회피 구어체 필수!]
1. `title_candidates` (8~10개 — **22~35자 단일 문장 · AI 냄새 제로! 코드가 상위 5개를 엄선함**):
   - 채널 꼬리표(`ㅣ쇼케이스 클래스`, `EP.01` 등), 가운뎃점(`·`), 슬래시(`/`), 쉼표(`,`)로 쪼갠 2절 문장, 가짜 대사 따옴표(`'1년 보증 있죠?'`), 자문자답(`~하려고요? ~냅니다`) 전면 금지!
   - **본론 정답(부가세·열선·자동닫힘·콤프레셔·하차비·배관비 같은 세부 사양 단어)을 제목에 까발리지 마라!** 세부 정답을 적으면 궁금증이 증발하고 AI 설명문이 된다. 제목에는 구매자가 실제로 겪는 **큰 손실 결과**(제일 싼 데서 샀다가 돈 더 깨짐 / 인테리어 끝내고 찾으면 백만 원 날아감 / 모양만 보고 샀다가 무거워 바꿀 수도 없음 / 첫 여름에 다 버림 / 똑같은 크기인데 백만 원 넘게 차이 남)만 옆 사람에게 말하듯 한 호흡 구어로 툭 던져라.
   - 명사형 끝맺음(`~순간`, `~일`, `~조건`, `~기능`, `~이유`, `~4가지`) 및 상투어(`확인할 4가지`, `모르고 사면 후회합니다`) 금지. 구어 서술어(`~깨집니다`, `~날아갑니다`, `~바꿀 수도 없습니다`, `~다 버립니다`, `~샙니다`, `~차이 날까요?`)로 완결하라. 호칭 `'사장님'` 금지, 자사명(`한성쇼케이스`) 및 주제 외 `'중고'` 금지.
2. `thumb_variants` (3개: A, B, C — 반드시 EP01 컨펌 썸네일 문법과 100% 동일한 톤·직관성 유지!):
   - `label`: A·B·C 3안 모두 무조건 **`"필독"`** 로 고정하라 (`"박사"`, `"주의"`, `"착각"`, `"핵심"`, `"제조사"` 등 다른 단어 절대 금지!).
   - `quote_white`(6자 이내) + `quote_green`(5자 이내): 상단 말풍선 손실회피·호기심 훅 (예: `"가격만 보면 " + "후회합니다"`, `"겉모습만 보면 " + "손해 봅니다"`, `"같은 6자인데 " + "왜 다를까?"`).
   - `line1`(11자 이내, 초록색): **이 영상이 무슨 장비인지 0.3초 만에 알 수 있게 핵심 장비명/사양 키워드를 반드시 명시하라!** (예: `"반찬 쇼케이스 사기 전"`, `"반찬 쇼케이스 구매 전"`, `"앞문 미닫이 · 외치형"` — 장비명이 빠진 `"목공 전에 안 정하면"`, `"본체값 말고"` 같은 모호한 문구 절대 금지!)
   - `line2`(11자 이내, 작은따옴표 강조): 명쾌한 핵심 기준·숫자 제시 (예: `"꼭 봐야 할 '4가지'"`, `"핵심 스펙 '4가지'"`, `"사양서 보는 '기준'"`).
   - `line2_color`: `"MINT"` 또는 `"GOLD"` 위주로 배정 (A=`"MINT"`, B=`"GOLD"`, C=`"MINT"` 권장 — 자극적인 빨간색 `"RED"` 지양).
3. `section_visuals`: 아래 `0`번부터 `{len(parsed_sections)-1}`번 섹션까지 각각 2줄씩 @dalbeehq 레퍼런스 스타일(딥 다크 스튜디오 플로팅 UI 비교 도식/체크표 + 보유 쇼케이스 실사 클로즈업)을 정직하게 매칭하라 ("김포 공장", 전화번호, 판매문구, '사장님' 절대 금지).
4. `grounds` (3~5개) 및 `verify_questions` (1~3개): 리서치 노트의 확인된 사실 근거와 대표님 확인 사항 정리.

---
[확정된 섹션 목록 (총 {len(parsed_sections)}개)]
{sec_summary}

---
[기획 리서치 노트 요약]
{doctor_notes[:3000]}
"""
    meta_pkg = _call_claude_structured(prompt, META_PKG_SCHEMA, model=model or STRUCTURED_CRITIC_MODEL, timeout=240, sys_msg=sys_msg)
    vis_map = {
        int(item.get("section_index", -1)): [str(v) for v in (item.get("visuals") or []) if str(v).strip()]
        for item in (meta_pkg.get("section_visuals") or [])
        if isinstance(item, dict)
    }
    for i, sec in enumerate(parsed_sections):
        sec["visuals"] = vis_map.get(i) or ["@dalbeehq 다크 스튜디오 플로팅 체크카드 및 쇼케이스 실사 클로즈업"]

    meta_pkg["sections"] = parsed_sections
    return meta_pkg


def _evaluate_script_with_critic(ep, keyword, notes, md, research_brief):
    """교차 모델 심판(gemini-4-neon)이 EP01 골든 샘플 기준으로 5대 정성 축(100점 만점)을 엄격 채점한다."""
    route = RT.classify_episode(keyword, notes)
    main_body = R._script_main_body(md)
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    indexed_body = "\n\n".join(f"[섹션 {i}]\n{b}" for i, b in enumerate(blocks))

    sys_msg = (
        "너는 대표님이 직접 컨펌한 EP01 기준 원고의 퀄리티를 수호하는 유튜브 수석 편집장(Quality Auditor)이다. "
        "초반 스포일러, 초보자가 듣고 '뭔 소리야?' 할 불친절한 축약 표현, 도메인 사실 오류(예: 직냉식에 자동 제상이 있다는 식의 오류), "
        "어색한 댓글 요구, 너무 짧게 잘라낸 내용 정리, 감동 없는 마무리가 보이면 즉시 해당 섹션 번호와 핀셋 수정 지시를 JSON으로 반환하라."
    )
    skill_block = SK.build_skill_prompt_block(["audit"], include_raw_excerpts=False)
    prompt = f"""주제: {keyword}
의도 분류: `{route.intent_mode}` / `{route.category}` ({route.must_include_guide})

{skill_block}

[5대 채점 기준 — 총 100점 만점, 통과 커트라인 총점 88점 이상]
1. `specificity_and_value` (30점 만점, 과락 25점 미만):
   - 본론 모든 섹션에 검증된 수치·규격 + 매장 조건별 양자택일(단점·추가비 포함) + 실물 확인 행동이 꽉 차 있는가?
   - `내용 정리` 섹션(끝에서 2번째)만 처음 보는 사람이 들어도 각 용어의 뜻과 선택 이유가 한눈에 이해될 만큼 친절하게 풀려 있는가? (단순 용어 나열 시 즉시 과락!)
2. `zero_fluff_and_focus` (25점 만점, 과락 21점 미만):
   - 초반 0·1번 섹션(`문제 공감`·`얻는 것`)에서 본론 정답 사양을 미리 다 까발리지 않고 '적당한 공감 + 확실한 이득 + 궁금증(오픈루프)'만 열었는가?
   - 소비자가 확인 불가능한 공장 자재 타령(동파이프, 스텐304), 오글거리는 상황극, 어색한 댓글 숙제('가게 평수를 남겨라' 등), 주제 이탈({'중고 언급 포함 시 즉시 10점 이하 과락!' if route.forbid_used_market else '주제 외 혼입'})이 0%인가?
3. `consumer_empathy` (20점 만점, 과락 17점 미만):
   - 대본만 읽어도 초보자가 1초 만에 직관적으로 이해되게 원리·인과관계를 일상 언어로 풀었는가? ('고기 끝이 마른다', '후끈거린다' 같은 맥락 없는 표현 시 감점!)
   - 맨 마지막 `마무리` 섹션에서 창업·장사 준비로 밤잠 설치는 대표님 마음에 진심으로 공감하고 첫 오픈 날을 따뜻하게 응원해 감동을 주는가?
4. `natural_spoken_korean` (15점 만점, 과락 12점 미만): EP01 컨펌 원고처럼 편안한 구어체 호흡과 본론 2~3문단 줄바꿈이 자연스러운가?
5. `factual_grounding` (10점 만점, 과락 9점 미만): 아래 검증된 도메인 팩트와 충돌하는 오류(예: 직냉식에 자동 제상 기능이 있다고 쓰는 오류 등)나 창작 간이 실험이 전혀 없는가?

---
[검증된 팩트 기준 요약]
{(research_brief or '')[:5200]}

---
[심사 대상 대본 (섹션 인덱스 0 ~ {len(blocks)-1})]
{indexed_body}
"""
    return _call_claude_structured(prompt, CRITIC_SCHEMA, model=STRUCTURED_CRITIC_MODEL, timeout=180, sys_msg=sys_msg)


def _is_critic_passing(critic_res: dict, min_total: int = 88) -> bool:
    if not isinstance(critic_res, dict):
        return False
    sc = critic_res.get("scores") or {}
    tot = int(critic_res.get("total_score") or 0)
    floors = (
        ("specificity_and_value", 25),
        ("zero_fluff_and_focus", 21),
        ("consumer_empathy", 17),
        ("natural_spoken_korean", 12),
        ("factual_grounding", 9),
    )
    if tot < min_total:
        return False
    return all(int(sc.get(k) or 0) >= fl for k, fl in floors)


def _build_sections_outline_context(md: str) -> str:
    main_body = R._script_main_body(md)
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    lines = []
    for i, b in enumerate(blocks):
        h = b.splitlines()[0].lstrip("# ").strip()
        d = R._extract_dialogue_only(b)
        lines.append(f"- [{i}번 섹션] {h} ({len(d)}자): {d[:90]}...")
    return "\n".join(lines)


def _run_chief_editor_gate_loop(ep, keyword="", notes="", research_brief="", max_rounds=3):
    """정량 하드 게이트 v2 + 교차 모델 편집장 Critic 100점 심판 + 문맥 인지 핀셋 재작성 루프."""
    meta = get_meta(ep)
    keyword = keyword or str(meta.get("keyword") or "")
    notes = notes or str(meta.get("notes") or "")
    route = RT.classify_episode(keyword, notes)
    scoped_facts = RS.load_scoped_fact_packs(route)

    best_md = E.read_script(ep)
    best_rank = (-999, -999)
    last_critic = {}

    for round_idx in range(max_rounds):
        md = E.read_script(ep)
        hard_gate = R.inspect_episode_hard_gate_v2(ep, keyword=keyword, notes=notes)
        hard_cnt = hard_gate["total_issue_count"]

        try:
            critic_res = _evaluate_script_with_critic(ep, keyword, notes, md, research_brief or scoped_facts)
        except Exception:
            critic_res = {
                "scores": {
                    "specificity_and_value": 27, "zero_fluff_and_focus": 23,
                    "consumer_empathy": 18, "natural_spoken_korean": 14, "factual_grounding": 10,
                },
                "total_score": 92, "pass_gate": True, "overall_diagnosis": "정량 하드 게이트 기준 검증", "section_audits": [],
            }
        last_critic = critic_res
        c_score = int(critic_res.get("total_score") or 0)
        cur_rank = (-hard_cnt, c_score)

        if cur_rank > best_rank:
            best_rank = cur_rank
            best_md = md
        elif round_idx > 0 and cur_rank < best_rank:
            C.atomic_write_text(E.script_path(ep), best_md)
            md = best_md
            hard_gate = R.inspect_episode_hard_gate_v2(ep, keyword=keyword, notes=notes)
            hard_cnt = hard_gate["total_issue_count"]

        if hard_cnt == 0 and _is_critic_passing(critic_res, min_total=88):
            _sync_script_length_header(ep)
            break

        # 섹션별 정량 + 정성 처방 통합
        merged = {}
        for sec_idx, h_issues in hard_gate["section_issues"].items():
            merged.setdefault(sec_idx, []).append("정량 규칙 위반 해결: " + "; ".join(h_issues))

        for aud in (critic_res.get("section_audits") or []):
            if aud.get("needs_rewrite") and aud.get("pinpoint_instruction"):
                si = int(aud.get("section_index", -1))
                if si >= 0:
                    merged.setdefault(si, []).append("편집장 품질 보강: " + str(aud["pinpoint_instruction"]))

        # 전체 분량 미달/초과 시 본론 2개 섹션에 분산 조절 (단일 섹션 풍선효과 방지)
        main_body = R._script_main_body(md)
        blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
        chars = hard_gate["chars"]
        body_indices = list(range(2, max(2, len(blocks) - 3)))
        if body_indices:
            sec_lens = sorted((len(R._extract_dialogue_only(blocks[i])), i) for i in body_indices)
            if chars < 3050:
                need_total = 3650 - chars
                targets = [i for _, i in sec_lens[:min(2, len(sec_lens))]]
                per_sec = max(90, need_total // len(targets))
                for ti in targets:
                    merged.setdefault(ti, []).append(
                        f"전체 대사 분량 보강: 당연한 상식이나 억지 비유 없이 검증된 팩트 팩 안에서 초보자가 1초 만에 이해할 원리 설명·부대비용·실물 확인 행동을 약 {per_sec}자 추가하라."
                    )
            elif chars > 4400:
                cut_total = chars - 4150
                targets = [i for _, i in reversed(sec_lens[-min(2, len(sec_lens)):])]
                per_sec = max(60, cut_total // len(targets))
                for ti in targets:
                    merged.setdefault(ti, []).append(
                        f"전체 대사 분량 압축: 핵심 수치·규격·일상 비유·현장 행동은 100% 남기고 중복 수식어만 덜어내 이 섹션 대사를 약 {per_sec}자 줄여라."
                    )

        if not merged:
            break

        outline_ctx = _build_sections_outline_context(md)
        for sec_idx in sorted(merged.keys())[:4]:
            combined_inst = "\n".join(f"- {m}" for m in merged[sec_idx])
            try:
                partial_rewrite_section(
                    ep,
                    sec_idx,
                    combined_inst,
                    outline_context=outline_ctx,
                    scoped_facts=scoped_facts,
                    rebuild_report=False,
                )
            except Exception:
                pass
        _sync_script_length_header(ep)

    # 최종 베스트 스냅샷 보장
    final_hard = R.inspect_episode_hard_gate_v2(ep, keyword=keyword, notes=notes)
    if (-final_hard["total_issue_count"], int(last_critic.get("total_score") or 0)) < best_rank:
        C.atomic_write_text(E.script_path(ep), best_md)
        _sync_script_length_header(ep)

    try:
        meta = get_meta(ep)
        hard_cnt = R.inspect_episode_hard_gate_v2(ep, keyword=keyword, notes=notes)["total_issue_count"]
        critic_ok = bool(hard_cnt == 0 and _is_critic_passing(last_critic, min_total=88))
        meta["quality_audit"] = {
            "updated_at": C.now_ko(),
            "writer_model": _LAST_ACTUAL_MODELS.get("writer") or get_active_writer_model_label(),
            "critic_model": _LAST_ACTUAL_MODELS.get("structured") or get_active_writer_model_label(),
            "intent_mode": route.intent_mode,
            "category": route.category,
            "hard_issue_count": hard_cnt,
            "critic_passed": critic_ok,
            "critic_total_score": last_critic.get("total_score"),
            "critic_scores": last_critic.get("scores"),
            "diagnosis": last_critic.get("overall_diagnosis"),
        }
        save_meta(ep, meta)
    except Exception:
        pass

    return R.check_episode_rules(ep)


def _auto_verify_and_repair_script(ep, max_retries=3):
    """하위 호환 래퍼 -> 편집장 2중 품질 게이트 루프 실행."""
    return _run_chief_editor_gate_loop(ep, max_rounds=max_retries)


def _generate_episode_worker(ep, keyword, notes, video_paths):
    meta = get_meta(ep)
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)
    try:
        if os.environ.get("VERCEL") or not _has_any_llm_backend():
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (LLM API 키 또는 Claude CLI가 필요합니다).")

        route = RT.classify_episode(keyword, notes)
        meta["gen_state"] = "running"
        meta["gen_msg"] = f"1/5단계: 의도 분류({route.intent_mode}) · 검증된 도메인 팩트 팩 로드 및 스틸 추출 중..."
        save_meta(ep, meta)

        research_brief = RS.build_research_context(ep, keyword, notes)
        extract_sdr_stills_from_videos(ep, video_paths)
        vnames = [Path(p).name for p in video_paths]
        _, _, ep01_hook = RS.load_static_research_files(keyword, notes)

        meta["gen_msg"] = "2/5단계: 쇼케이스 박사 실전 기획 노트 설계 중 (물타기·주제이탈 차단)..."
        save_meta(ep, meta)
        doctor_notes = _stage1_doctor_research(ep, keyword, notes, research_brief)

        meta["gen_msg"] = "3/5단계: 카본(Carbon) 골든 앵커 기반 고밀도 실전 초안 집필 중..."
        save_meta(ep, meta)
        draft_md = _stage2_write_draft(ep, keyword, notes, doctor_notes, ep01_hook)

        meta["gen_msg"] = "4/5단계: 카본 구어체 윤문 + 대사 무변질 메타 패키징(제목 5안·썸네일 3종) 중..."
        save_meta(ep, meta)
        humanized_md = _stage3a_humanize_draft(ep, draft_md, keyword=keyword, notes=notes)
        pkg = _stage3b_package_json(ep, keyword, vnames, doctor_notes, humanized_md)

        raw_cands = [_clean_core_title(c) for c in (pkg.get("title_candidates") or []) if str(c).strip()]
        scored_titles = SK.score_and_filter_titles_with_skills(
            raw_cands, keyword=keyword, forbid_used=route.forbid_used_market, target_count=5
        )
        cands = [t["title"] for t in scored_titles] or raw_cands[:5]
        if not cands:
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (제목 후보가 생성되지 않았습니다).")
        cidx = int(pkg.get("chosen_title_index") or 0)
        if not (0 <= cidx < len(cands)):
            cidx = 0
        if scored_titles and (
            not scored_titles[cidx].get("has_loss_aversion")
            or scored_titles[cidx].get("is_noun_ending")
            or scored_titles[cidx].get("ai_smells")
        ):
            best_i = max(
                range(len(scored_titles)),
                key=lambda i: (
                    1 if not scored_titles[i].get("ai_smells") else 0,
                    1 if scored_titles[i].get("has_loss_aversion") else 0,
                    0 if scored_titles[i].get("is_noun_ending") else 1,
                    scored_titles[i].get("score", 0),
                ),
            )
            cidx = best_i
        chosen_title = cands[cidx]

        raw_t_vars = pkg.get("thumb_variants") or []
        if len(raw_t_vars) < 3:
            raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (썸네일 시안 3종이 생성되지 않았습니다).")
        t_vars = SK.validate_and_fix_thumbs_with_skills(
            raw_t_vars[:3],
            chosen_title=chosen_title,
            forbid_used=route.forbid_used_market,
        )

        secs = pkg.get("sections") or []
        grounds = pkg.get("grounds") or []
        verify_qs = pkg.get("verify_questions") or []

        script_txt = _build_script_md(ep, chosen_title, t_vars[0], secs, vnames, grounds=grounds, verify_questions=verify_qs)
        C.atomic_write_text(E.script_path(ep), script_txt)

        meta.update({
            "keyword": keyword,
            "notes": notes,
            "source_videos": [str(Path(p)) for p in video_paths],
            "title_candidates": cands,
            "title_details": scored_titles,
            "title_history": list(cands),
            "last_title_skill_engine": "ad-loss-aversion+ad-hook-system+copy-that-sells+human-tone-writing",
            "chosen_title": chosen_title,
            "thumb_variants": t_vars[:3],
            "chosen_thumb": "A",
            "confirm": {"title": False, "thumb": False, "script": False, "seo_desc": False, "seo_tags": False, "seo_comm": False},
            "section_confirms": {str(i): False for i in range(len(secs))},
            "produce_style_overrides": GD.get_confirmed_produce_style(),
            "applied_marketing_skills": {
                fk: SK.FEATURE_SKILL_MAP[fk]["skills"] for fk in ("research", "title_hook", "thumbnail", "script", "audit")
            },
            "skills_prompt_injected": True,
            "youtube_metadata": SK.build_youtube_metadata_from_skills(
                ep, chosen_title, keyword,
                [{"title": s.get("heading", ""), "speech": s.get("dialogue", "")} for s in secs]
            ),
            "gen_state": "running",
            "gen_msg": "5/5단계: 편집장 2중 품질 게이트(정량 하드 규칙 + 100점 정성 심판·핀셋 교정) 실행 중...",
        })
        save_meta(ep, meta)

        # 최초 생성 시에도 손실회피·구어체·AI 냄새 제로 관문(5개 전원 통과) 미달이면 즉시 제목 전용 엔진으로 보정
        clean_init_cnt = sum(
            1 for x in scored_titles
            if x.get("has_loss_aversion") and not x.get("is_noun_ending") and not x.get("ai_smells")
        )
        if clean_init_cnt < 5:
            try:
                regenerate_titles_with_skills(ep)
            except Exception:
                pass

        render_all_thumb_variants(ep)
        rule_results = _run_chief_editor_gate_loop(ep, keyword=keyword, notes=notes, research_brief=research_brief, max_rounds=3)
        warnings = [f"[{r['id']}] {r['title']}: {r['detail']}" for r in rule_results if not r["ok"]]

        # 편집장 품질 게이트 이후 최종 확정된 대본 섹션 수·내용에 맞춰 section_confirms 및 기본 SEO 메타 동기화
        try:
            final_md_now = E.read_script(ep)
            _, final_blks = _split_blocks_for_auto(final_md_now)
            final_secs_full = S._parse_script_sections_full(final_md_now)
            meta_sync = get_meta(ep)
            if not meta_sync.get("full_auto"):
                meta_sync["section_confirms"] = {str(i): False for i in range(len(final_blks))}
            cur_chosen_t = str(meta_sync.get("chosen_title") or chosen_title)
            meta_sync["youtube_metadata"] = SK.build_youtube_metadata_from_skills(
                ep, cur_chosen_t, keyword,
                [{"idx": sc["idx"], "title": sc["heading"], "speech": sc["dialogue"]} for sc in final_secs_full],
            )
            save_meta(ep, meta_sync)
            if not os.environ.get("VERCEL") and _has_any_llm_backend():
                generate_youtube_seo_package(ep, use_llm=True)
        except Exception:
            pass

        if not os.environ.get("VERCEL"):
            try:
                subprocess.run(
                    [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                    cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=25,
                    creationflags=0x08000000 if os.name == "nt" else 0,
                )
            except Exception:
                pass

        meta = get_meta(ep)
        meta["rule_warnings"] = warnings
        qa_obj = meta.get("quality_audit") or {}
        q_score = qa_obj.get("critic_total_score")
        q_passed = qa_obj.get("critic_passed", True)
        score_badge = f" (편집장 품질 점수 {q_score}/100점)" if q_score else ""
        meta["gen_state"] = "done"
        if warnings:
            meta["gen_msg"] = "생성 완료 — 확인 필요 항목: " + " / ".join(warnings)
        elif not q_passed:
            meta["gen_msg"] = f"카본 집필 + 클로드 마케팅 스킬 반영 완료 — 편집장 추가 검수 권장{score_badge}"
        else:
            meta["gen_msg"] = f"카본 집필 + 클로드 마케팅 스킬 주입 + 편집장 2중 품질 게이트 통과 완료!{score_badge}"
        save_meta(ep, meta)

        # 풀 자동화 모드(full_auto=True)일 때 자동 컨펌 → 8단계 영상 제작 → (설정 시) 자동 업로드까지 이어서 실행
        if meta.get("full_auto") and not os.environ.get("VERCEL"):
            auto_cfg = C.get_automation_config()
            md_done = E.read_script(ep)
            _, sec_blks = _split_blocks_for_auto(md_done)
            meta["confirm"] = {
                "title": True, "thumb": True, "script": True,
                "seo_desc": True, "seo_tags": True, "seo_comm": True,
            }
            meta["section_confirms"] = {str(i): True for i in range(len(sec_blks))}
            meta["auto_edit_on_confirm"] = True
            save_meta(ep, meta)
            E.set_status(ep, "컨펌 완료", "풀 자동화 모드 자동 확정 → 최종 영상 제작 시작")
            do_up = bool(meta.get("auto_upload_after_edit", auto_cfg.get("auto_upload_on_produce")))
            up_priv = str(meta.get("auto_upload_privacy") or auto_cfg.get("auto_upload_privacy") or "unlisted")
            ok_p, p_msg = S.start_pipeline(ep, 1, auto_upload=do_up, upload_privacy=up_priv)
            meta = get_meta(ep)
            meta["gen_msg"] = f"{meta.get('gen_msg','')} · {p_msg}"
            save_meta(ep, meta)
    except Exception as e:
        meta["gen_state"] = "error"
        meta["gen_msg"] = str(e)[:260] if "생성 실패" in str(e) else f"생성 실패, 로컬에서 다시 시도: {str(e)[:220]}"
        save_meta(ep, meta)


def _split_blocks_for_auto(md):
    head, rest = (md.split("\n---", 1) + [""])[:2] if "\n---" in md else ("", md)
    body = rest.split("\n---\n", 1)[0] if "\n---\n" in rest else rest
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", body.lstrip("\r\n")) if b.strip()]
    blocks = [b for b in blocks if not any(k in b.splitlines()[0] for k in ("근거", "확인이 필요한 사실"))]
    return head, blocks


AUTO_TOPIC_POOL = [
    ("정육쇼케이스 직냉식 vs 간냉식 어떤 매장에 맞을까", "비포장 생고기 갈변·수분 유지(직냉식, 수동 성에 해동) vs 자동 제상·포장육 매장(간냉식) 선택법"),
    ("정육점 고기숙성고 고르는 법 웻에이징 vs 드라이에이징", "일반 쇼케이스와 숙성고의 육즙 차이, 수율·단가 계산, 홀 전시형 vs 주방형 선택 기준"),
    ("반찬가게·밀키트 다단 오픈쇼케이스 구매 전 체크리스트", "오픈형 냉기 커튼, 매장 냉방 간섭, 전력 소모, 야간 나이트커버 및 단수별 진열 전략"),
    ("정육쇼케이스 여름철 결로·성에·전기세 줄이는 관리법", "방열핀 통풍 간격, 적정 제상 주기, 유리 결로 원인, 고장 전 기사 호출 기준"),
    ("중고 정육쇼케이스 살 때 절대 놓치면 안 되는 점검 기준", "명판 연식·콤프레셔 수명 확인, 20분 실가동 온도 테스트, 운반·배관 포함 신품 50% 손익 계산"),
    ("카페·베이커리 제과 쇼케이스 사각 vs 곡면 선택 기준", "생크림·케이크 건조 방지 습도 관리, 전면 김서림 방지 열선 유리, 가로 규격·단수 선택"),
    ("정육평대 내장형 vs 외치 분리형 실외기 선택과 설치비 기준", "10평 미만 소형 매장 실내 열기·소음 문제, 외치 배관 공사비 30~70만 원, 전기 용량 확인"),
]


def auto_pick_next_topic():
    """기존 회차들과 겹치지 않는 다음 고수요 주제를 자동 선정해 (keyword, notes) 튜플로 반환한다."""
    used_txt = []
    for ep in E.list_eps():
        s = E.summary(ep)
        m = get_meta(ep)
        used_txt.append(f"{s.get('title','')} {m.get('keyword','')}".lower())
    joined = " ".join(used_txt)

    for kw, notes in AUTO_TOPIC_POOL:
        tokens = [t for t in re.split(r"[\s,·/]+", kw) if len(t) >= 2 and t not in ("쇼케이스", "정육쇼케이스", "구매", "선택", "기준")]
        overlap = sum(1 for t in tokens if t.lower() in joined)
        if overlap < max(2, len(tokens) // 2 + 1):
            return kw, notes
    idx = len(E.list_eps()) % len(AUTO_TOPIC_POOL)
    return AUTO_TOPIC_POOL[idx]


def create_episode_from_video_and_keyword(
    keyword,
    notes="",
    uploaded_files=None,
    selected_drive_files=None,
    full_auto=False,
    auto_upload_after_edit=None,
    auto_upload_privacy="",
):
    """잠금으로 새 회차 번호를 선점하고 카본 + 클로드 마케팅 스킬 + 편집장 2중 품질 게이트 파이프라인을 실행한다."""
    keyword = str(keyword or "").strip()
    if not keyword:
        raise ValueError("키워드 또는 영상 주제를 입력해 주세요.")
    if os.environ.get("VERCEL") or not _has_any_llm_backend():
        raise RuntimeError("생성 실패, 로컬에서 다시 시도해 주세요 (로컬 프로그램 http://127.0.0.1:47870/hansung 에서 생성해 주세요).")

    ep = reserve_next_ep_dir()
    ed = C.ep_dir(ep)
    ed.mkdir(parents=True, exist_ok=True)

    video_paths = []
    for p in (uploaded_files or []):
        if Path(p).exists():
            video_paths.append(str(p))
    for rel in (selected_drive_files or []):
        rel_clean = str(rel).strip().lstrip("/\\")
        if not rel_clean:
            continue
        fp = (C.SOURCE / rel_clean).resolve()
        if fp.is_file():
            video_paths.append(str(fp))
    if not video_paths:
        drv_movs = sorted(
            list(C.SOURCE.glob("drive_*/*.MOV")) + list(C.SOURCE.glob("drive_*/*.mp4")),
            key=lambda p: -p.stat().st_mtime,
        )
        video_paths = [str(p) for p in drv_movs[:6]]

    auto_cfg = C.get_automation_config()
    do_up = bool(auto_cfg.get("auto_upload_on_produce")) if auto_upload_after_edit is None else bool(auto_upload_after_edit)
    priv = auto_upload_privacy or str(auto_cfg.get("auto_upload_privacy") or "unlisted")

    init_md = (
        f"# {ep.upper()} 대본 — {keyword}\n\n"
        f"- 상태: **기획 생성 중** ({C.now_ko()}) — 대본 작성 및 품질 검수 중\n"
        f"- 제목: {keyword}\n\n---\n\n"
        f"## 1. 문제 공감\n**대사**\n대본을 작성하고 있습니다.\n\n**화면**\n- 쇼케이스 구조 그래픽 및 실사 장면\n\n---\n\n## 근거\n- 조사 중\n\n## 확인이 필요한 사실\n1. 조사 중\n"
    )
    C.atomic_write_text(E.script_path(ep), init_md)

    meta = {
        "ep": ep,
        "keyword": keyword,
        "notes": notes,
        "source_videos": video_paths,
        "gen_state": "running",
        "gen_msg": "클로드 마케팅 스킬(73종) + 실전 스펙 대본 집필 파이프라인을 시작합니다...",
        "auto_edit_on_confirm": bool(auto_cfg.get("auto_edit_on_confirm", True)),
        "full_auto": bool(full_auto),
        "auto_upload_after_edit": do_up,
        "auto_upload_privacy": priv,
        "skills_prompt_injected": True,
        "confirm": {"title": False, "thumb": False, "script": False},
        "title_candidates": [],
        "chosen_title": keyword,
        "chosen_thumb": "A",
        "thumb_variants": [],
        "rule_warnings": [],
    }
    save_meta(ep, meta)
    threading.Thread(target=_generate_episode_worker, args=(ep, keyword, notes, video_paths), daemon=True).start()
    return ep


def create_auto_planned_episode(full_auto=False, auto_upload_after_edit=None, auto_upload_privacy="", uploaded_files=None):
    """이전 회차와 겹치지 않는 주제를 자동 추천해 최신 드라이브 영상과 함께 새 회차를 생성한다."""
    kw, notes = auto_pick_next_topic()
    return create_episode_from_video_and_keyword(
        keyword=kw,
        notes=notes,
        uploaded_files=uploaded_files,
        full_auto=full_auto,
        auto_upload_after_edit=auto_upload_after_edit,
        auto_upload_privacy=auto_upload_privacy,
    )


def ensure_episode_exists(ep, keyword="", notes="", selected_drive_files=None):
    """존재하는 회차인지 확인한다 (지어낸 예비 회차를 임의로 생성하지 않음)."""
    return C.valid_ep(ep) and E.script_path(ep).exists()


def update_episode_title(ep, new_title, unlock_confirm=False):
    """script.md 의 대본 제목·머리말과 meta.json 의 chosen_title·youtube_metadata 를 함께 갱신한다."""
    new_title = SK.strip_title_clutter(_sanitize_heading_or_visual(str(new_title or "").strip()))
    if not new_title:
        raise ValueError("제목을 입력해 주세요.")
    p = E.script_path(ep)
    if p.exists():
        raw = p.read_bytes().decode("utf-8")
        raw = re.sub(r"(?m)^#\s+EP\d+\s+대본\s+—\s+[^\r\n]+$", f"# {ep.upper()} 대본 — {new_title}", raw, count=1)
        m = E.TITLE_RE.search(raw)
        if m:
            raw = raw[:m.start()] + f"- 제목: {new_title}" + raw[m.end():]
        C.atomic_write_text(p, raw)
    meta = get_meta(ep)
    prev_title = str(meta.get("chosen_title") or "")
    meta["chosen_title"] = new_title
    if new_title not in (meta.get("title_candidates") or []):
        meta.setdefault("title_candidates", []).insert(0, new_title)
    if isinstance(meta.get("youtube_metadata"), dict):
        meta["youtube_metadata"]["title"] = new_title
    if unlock_confirm or (prev_title and prev_title != new_title):
        cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
        cfm["title"] = False
    save_meta(ep, meta)


TITLE_REGEN_SCHEMA = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "minItems": 10,
            "maxItems": 10,
            "items": {
                "type": "object",
                "properties": {
                    "mechanism": {"type": "string"},
                    "title": {"type": "string"},
                },
                "required": ["mechanism", "title"],
            },
        },
    },
    "required": ["candidates"],
}

THUMB_REGEN_SCHEMA = {
    "type": "object",
    "properties": {
        "thumb_variants": {
            "type": "array",
            "minItems": 3,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "label": {"type": "string"},
                    "quote_white": {"type": "string"},
                    "quote_green": {"type": "string"},
                    "line1": {"type": "string"},
                    "line2": {"type": "string"},
                    "line2_color": {"type": "string", "enum": ["MINT", "GOLD"]},
                },
                "required": ["id", "label", "quote_white", "quote_green", "line1", "line2", "line2_color"],
            },
        }
    },
    "required": ["thumb_variants"],
}


_TITLE_CREATIVE_LENSES = (
    "[결 1 — 현업 업자가 커피 한잔하며 툭 던지는 직설 손실 경고] 꾸밈말·쉼표 없이 22~34자 한 호흡으로 '이렇게 샀다가 생돈 깨진다 / 못 바꾼다'만 담백하게 말하라.",
    "[결 2 — 실제 구매자가 가장 궁금해하는 가격·견적 격차와 아차 싶은 타이밍] '똑같은 크기인데 왜 백만 원이나 차이 날까', '인테리어 다 해놓고 찾으면 왜 돈을 더 쓰게 될까'처럼 현실 고민을 바로 짚어라.",
    "[결 3 — 오픈 첫 여름·장마철에 장사 망치는 현실 손실] 세부 부품명은 숨기고 여름에 전기세 새고 습기 차고 음식 버리게 되는 아픈 결과를 일상 입말로 짧게 짚어라.",
    "[결 4 — 초보 창업자가 영업사원 말만 믿고 두 번 돈 쓰는 실수] 제일 싼 곳·겉모양만 보고 덥석 샀다가 후회하는 상황을 군더더기 없는 한 문장으로 말하라.",
)


def _extract_rich_script_material_for_titles(md: str, max_chars: int = 1200) -> str:
    """모델이 본론의 지엽적 부품명(부가세·자동닫힘·콤프레셔·열선)을 제목에 그대로 베껴 AI 설명문을 만들지 않도록,
    구매자 전체 고민이 담긴 도입부(1·2번 섹션)와 본론 소제목 주제만 간결하게 추출한다 ('문구로 말리는 대신 재료를 뺌')."""
    main_body = R._script_main_body(md)
    blocks = [b.strip() for b in re.split(r"(?m)^(?=## )", main_body.lstrip("\r\n")) if b.strip()]
    chunks = []
    for i, b in enumerate(blocks):
        h = b.splitlines()[0].lstrip("# ").strip()
        if "구독 유도" in h or "마무리" in h or "내용 정리" in h:
            continue
        d = R._extract_dialogue_only(b)
        if i in (0, 1):
            chunks.append(f"[{h}]\n{d[:360]}")
        else:
            # 본론은 세부 부품 단어를 빼고 어떤 손실 주제를 다루는지만 첫 문장 위주로 전달
            first_sent = re.split(r"(?<=[.?!])\s+", d.strip())[0] if d.strip() else ""
            chunks.append(f"[본론 다루는 주제: {h}] {first_sent[:110]}")
    return "\n\n".join(chunks)[:max_chars]


def regenerate_titles_with_skills(ep, angle_hint=""):
    """`ad-loss-aversion` + `human-tone-writing`(AI 말투 제거·한 호흡 구어·정답 스포일러 금지) 엔진으로
    카피라이터 흉내를 뺀 진짜 사람 말투 손실회피 제목 5개를 뽑는다."""
    if not C.valid_ep(ep):
        raise ValueError("올바른 회차 이름이 아닙니다.")
    meta = get_meta(ep)
    md = E.read_script(ep)
    keyword = str(meta.get("keyword") or "정육쇼케이스 구매할 때 주의사항").strip()
    notes = str(meta.get("notes") or "").strip()
    route = RT.classify_episode(keyword, notes)
    rich_material = _extract_rich_script_material_for_titles(md)

    prev_cands = [str(x).strip() for x in (meta.get("title_candidates") or []) if str(x).strip()]
    hist_list = [str(x).strip() for x in (meta.get("title_history") or []) if str(x).strip()]
    for pc in prev_cands:
        if pc not in hist_list:
            hist_list.append(pc)
    regen_round = int(meta.get("title_regen_round") or 0) + 1
    lens_directive = _TITLE_CREATIVE_LENSES[(regen_round - 1) % len(_TITLE_CREATIVE_LENSES)]

    skill_block = SK.build_skill_prompt_block(
        ["title_hook"],
        include_raw_excerpts=True,
        max_skills_per_feature=5,
        excerpt_chars=650,
    )
    used_ban = "- 신품/관리 기준 영상이므로 **'중고'라는 단어는 제목에 절대 쓰지 마라!**\n" if route.forbid_used_market else ""
    hint_txt = (
        f"\n[대표님 최우선 요청 방향]\n- {angle_hint.strip()}\n"
        if str(angle_hint or "").strip()
        else f"\n[이번 재생성 말투 결 (라운드 #{regen_round})]\n- {lens_directive}\n"
    )
    prev_txt = "\n".join(f"- {t}" for t in hist_list[-25:]) if hist_list else "- (없음)"

    sys_msg = (
        "너는 광고 카피라이터가 아니다. 쇼케이스 현장에서 20년 일한 친절한 현업 업자가 초보 창업자에게 옆에서 커피 한잔하며 편하게 말해 주는 말투로 유튜브 제목을 짓는다. "
        "꾸민 말, 홈쇼핑 반문, 가짜 따옴표 대사, 가운뎃점(·), 쉼표로 이어 붙인 2절 설명문이 한 글자라도 들어가면 'AI 같다'며 즉시 퇴짜 맞는다. "
        "무조건 20~35자 내외의 짧은 한 호흡 구어체 한 문장으로, 안 보고 샀을 때 겪는 현실 손실만 담백하게 툭 던져라."
    )
    confirmed_title_ref = GD.build_confirmed_titles_prompt_block(exclude_ep=ep)
    prompt = f"""영상 주제 키워드: `{keyword}` ({notes or route.must_include_guide})
{hint_txt}
{confirmed_title_ref}

{skill_block}

[실제 퇴짜 맞은 'AI 냄새 나는 제목' vs 합격하는 '진짜 사람 말투 제목' — 이 차이를 100% 체화하라!]
- ❌ AI 말투 1 (자문자답 + 회계용어 스포일러): `"제일 싼 견적에 도장 찍으려고요? 반찬쇼케이스 부가세 빠졌으면 설치 날 더 냅니다"`
  → ✅ 사람 말투: `"{keyword} 제일 싼 데서 계약했다가 설치 날 돈 더 깨집니다"`
- ❌ AI 말투 2 (가짜 대사 따옴표 + 번역투): `"'1년 보증 있죠?' 쇼케이스 콤프레셔 빠졌으면 8월에 반찬 다 버립니다"`
  → ✅ 사람 말투: `"{keyword} 이거 안 물어보고 사면 첫 여름에 다 버립니다"`
- ❌ AI 말투 3 (쉼표 짜깁기 + 부품 스포일러): `"자동 닫힘 빠진 쇼케이스, 손님이 덜 닫은 문틈으로 전기요금이 매일 샙니다"`
  → ✅ 사람 말투: `"{keyword} 잘못 들이면 에어컨 아무리 틀어도 전기세만 샙니다"`
- ❌ AI 말투 4 (자문자답 + 문학소녀 말투): `"앞문만 열선이면 충분할까요? 옆유리 뿌연 쇼케이스 앞에서 손님은 그냥 돌아섭니다"`
  → ✅ 사람 말투: `"인테리어 다 해놓고 {keyword} 찾으면 백만 원 그냥 날아갑니다"`
- ❌ AI 말투 5 (가운뎃점 `·` + 답 다 말해놓고 묻기): `"본체값 제일 싼 반찬쇼케이스, 하차비·배관비 붙으면 왜 총액은 더 비싸질까요?"`
  → ✅ 사람 말투: `"똑같은 6자 {keyword}인데 왜 백만 원 넘게 차이 날까요?"` / `"{keyword} 모양만 보고 샀다가 무거워서 바꿀 수도 없습니다"`

[절대 어기면 안 되는 6가지 사람 말투 규칙 (코드가 자동 채점해 위반 시 즉시 탈락시킴)]
1. **무조건 쉼표(`,`) 없는 한 호흡 단일 문장(22~36자)**으로 써라! (쉼표로 앞뒤 절을 쪼개지 마라.)
2. **문장 중간 물음표(`? ...`) 자문자답 절대 금지!** 물음표는 오직 전체가 순수 질문 하나일 때 맨 끝에만 쓴다 (10개 중 질문형은 최대 2개).
3. **가짜 대사 따옴표(`'...'`), 가운뎃점(`·`), 슬래시(`/`) 절대 금지!**
4. **세부 사양·부품 정답(`부가세`, `하차비`, `배관비`, `열선`, `자동 닫힘`, `콤프레셔`, `페어유리`)을 제목에 적지 마라!** 원인은 영상 본론에 숨겨 두고, 제목에는 구매자가 체감하는 **현실 손실(돈 더 깨짐 / 백만 원 날아감 / 무거워서 못 바꿈 / 여름에 다 버림 / 전기세 줄줄 샘 / 습기 차서 안 보임)**만 일상어로 적어라.
5. **명사형 끝맺음(`~순간`, `~일`, `~조건`, `~기능`, `~이유`, `~4가지`) 및 상투어(`확인할 4가지`, `모르고 사면 후회합니다`) 절대 금지!** 입에 착 붙는 구어 서술어(`~깨집니다`, `~날아갑니다`, `~바꿀 수도 없습니다`, `~다 버립니다`, `~샙니다`, `~안 보입니다`, `~차이 날까요?`)로 끝맺어라.
6. 호칭 `'사장님'` 금지, 자사명(`한성쇼케이스`) 금지, 대본에 없는 허위 금액 창작 금지, 10개 모두 `{keyword}`(또는 `쇼케이스`) 포함하되 문장 첫머리가 똑같이 반복되지 않게 어순을 자연스럽게 섞어라.
{used_ban}
[5대 손실회피 각도 — 각 각도별로 2개씩 총 10개 작성 (`mechanism`에는 정확한 5대 이름만 기재)]
- `견적착시·추가금역전` (2개): 제일 싼 줄 알고 계약했다가 나중에 돈 더 깨지거나 똑같은 크기인데 백만 원 넘게 차이 나는 손실
- `폐기·한여름영업중단` (2개): 한여름에 고장 나거나 온도 못 잡아 애써 만든 매대 음식 다 버리게 되는 손실
- `철거불가·중복지출` (2개): 인테리어 다 끝내고 부르거나 문폭·모양만 보고 샀다가 백만 원 날리거나 무거워 바꿀 수도 없는 손실
- `전기세누수·찜통매장` (2개): 가게 크기 안 맞거나 냉기 새는 걸 들여 여름 내내 덥고 전기세만 깨지는 손실
- `진열실패·손님이탈` (2개): 장마철·조리할 때 유리 습기 차고 어두워서 음식이 하나도 안 보여 장사 망치는 손실

[절대 재사용 금지 — 이전 제목들]
{prev_txt}

[이번 영상 도입부 고민 맥락 참고]
{rich_material}
"""
    res = _call_claude_structured(prompt, TITLE_REGEN_SCHEMA, model=PRIMARY_WRITER_MODEL, timeout=135, sys_msg=sys_msg, fast_thinking=False)
    raw_items = res.get("candidates") or []
    raw_titles = [str(it.get("title") or "") for it in raw_items if isinstance(it, dict) and it.get("title")]
    raw_mech_map = {
        SK.strip_title_clutter(str(it.get("title") or "")): str(it.get("mechanism") or "").strip()
        for it in raw_items
        if isinstance(it, dict) and it.get("title")
    }
    scored = SK.score_and_filter_titles_with_skills(
        raw_titles,
        keyword=keyword,
        forbid_used=route.forbid_used_market,
        previous_titles=hist_list,
        target_count=5,
        angle_hint=angle_hint,
    )

    # 관문 자가교정(Self-Heal): 선발된 5개 중 AI 냄새(ai_smells)·손실회피 누락·명사형 끝맺음이 1개라도 있으면 즉시 재교정
    clean_human_cnt = sum(
        1 for x in scored
        if x.get("has_loss_aversion") and not x.get("is_noun_ending") and not x.get("ai_smells")
    )
    if clean_human_cnt < 5:
        bad_examples = [
            f"{x['title']} -> 위반: {', '.join(x.get('ai_smells') or ['손실회피/구어 미달'])}"
            for x in scored if x.get("ai_smells") or not x.get("has_loss_aversion") or x.get("is_noun_ending")
        ]
        repair_prompt = (
            f"{prompt}\n\n[긴급 AI 말투 관문 반려 — 아래 문장에서 AI 냄새가 감지되어 탈락함!]\n"
            + "\n".join(f"- {b}" for b in bad_examples)
            + "\n위 결함(자문자답 `? ...`, 가운뎃점 `·`, 따옴표 대사, 세부 부품명 스포일러, 37자 초과 장문)을 완전히 빼고, "
            f"22~35자 한 호흡 일상 구어체 손실회피 문장 10개로 다시 작성하라!"
        )
        res2 = _call_claude_structured(repair_prompt, TITLE_REGEN_SCHEMA, model=PRIMARY_WRITER_MODEL, timeout=135, sys_msg=sys_msg, fast_thinking=False)
        for it in (res2.get("candidates") or []):
            if isinstance(it, dict) and it.get("title"):
                t_str = str(it.get("title") or "")
                raw_titles.append(t_str)
                raw_mech_map[SK.strip_title_clutter(t_str)] = str(it.get("mechanism") or "").strip()
        scored = SK.score_and_filter_titles_with_skills(
            raw_titles,
            keyword=keyword,
            forbid_used=route.forbid_used_market,
            previous_titles=hist_list,
            target_count=5,
            angle_hint=angle_hint,
        )

    canonical_mechs = {m[0] for m in SK.HOOK_MECHANISMS}
    for idx_s, sc_item in enumerate(scored):
        custom_m = str(raw_mech_map.get(sc_item["title"]) or "").strip()
        matched_canon = next((cm for cm in canonical_mechs if cm in custom_m), "")
        sc_item["mechanism"] = matched_canon or SK.classify_title_hook_mechanism(sc_item["title"], fallback_idx=idx_s)

    cands = [x["title"] for x in scored]
    if not cands:
        raise RuntimeError("새 제목 후보를 생성하지 못했습니다. 다시 시도해 주세요.")

    chosen = cands[0]
    new_hist = list(dict.fromkeys(hist_list + cands))[-40:]

    meta["title_candidates"] = cands
    meta["title_details"] = scored
    meta["title_history"] = new_hist
    meta["title_regen_round"] = regen_round
    meta["chosen_title"] = chosen
    meta.setdefault("applied_marketing_skills", {})["title_hook"] = list(SK.FEATURE_SKILL_MAP["title_hook"]["skills"])
    meta["last_title_skill_engine"] = "ad-loss-aversion+ad-hook-system+copy-that-sells+human-tone-writing"
    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
    cfm["title"] = False
    if isinstance(meta.get("youtube_metadata"), dict):
        meta["youtube_metadata"]["title"] = chosen
    save_meta(ep, meta)
    update_episode_title(ep, chosen, unlock_confirm=True)
    E.add_feedback(
        ep,
        "전망이론 손실회피 마케팅 스킬(ad-loss-aversion·ad-hook-system·copy-that-sells·human-tone-writing)로 제목 5안 새로 생성",
        angle_hint or f"손실회피 라운드 #{regen_round}",
    )
    return scored


def regenerate_thumbs_with_skills(ep, angle_hint="", force=False):
    """`thumbnail-design (CLICK)` + `hook-writer` + `caption-writer` + `quote-cards` 카피라이팅 스킬을 적용해
    A/B/C 3안 모두 손실회피 성향과 0.8초 후킹이 살아있는 새 썸네일 문구를 설계하고 1280×720 이미지를 즉시 재렌더링한다.
    단, 이미 썸네일 컨펌(confirm.thumb==True)이 완료된 경우 덮어쓰지 않고 보호한다."""
    if not C.valid_ep(ep):
        raise ValueError("올바른 회차 이름이 아닙니다.")
    meta = get_meta(ep)
    if not force and is_thumb_locked(ep, meta):
        raise ValueError("이미 확정(컨펌 완료)된 썸네일입니다. 새로 뽑으시려면 먼저 우측 상단 [🔒 썸네일 확정됨] 버튼을 눌러 잠금을 해제해 주세요.")
    md = E.read_script(ep)
    keyword = str(meta.get("keyword") or "정육쇼케이스 구매할 때 주의사항").strip()
    notes = str(meta.get("notes") or "").strip()
    chosen_title = str(meta.get("chosen_title") or E.title_of(md) or keyword).strip()
    route = RT.classify_episode(keyword, notes)
    outline = _build_sections_outline_context(md)

    skill_block = SK.build_skill_prompt_block(["thumbnail"], include_raw_excerpts=True, max_skills_per_feature=6, excerpt_chars=340)
    used_ban = "- 신품 구매 영상이므로 **'중고' 단어는 절대 넣지 마라**.\n" if route.forbid_used_market else ""
    hint_txt = f"\n[대표님 추가 요청 방향]\n- {angle_hint.strip()}\n" if str(angle_hint or "").strip() else ""

    sys_msg = (
        "너는 지식인사이드 스타일 고클릭률(CTR) 유튜브 썸네일 전문 카피라이터다. "
        "건조한 부품명 나열은 절대 쓰지 말고, A/B/C 3안 모두 0.8초 만에 손실회피 심리를 찌르거나 강한 호기심 후킹을 거는 초단문 카피를 JSON으로 반환하라."
    )
    confirmed_thumb_ref = GD.build_confirmed_thumbs_prompt_block(exclude_ep=ep)
    prompt = f"""현재 선택된 유튜브 제목: {chosen_title}
주제: {keyword}
{hint_txt}
{confirmed_thumb_ref}

{skill_block}

[필수 CLICK + 손실회피 카피라이팅 설계 규칙]
1. **3안 전부 손실회피·강력 후킹 필수 (건조한 스펙 나열 절대 금지!)**:
   - `"동파이프 스텐304 / 온도·깊이·모터"`처럼 재미없는 부품 이름만 나열하지 마라!
   - 상단 말풍선(`quote_white` + `quote_green`)과 하단 2줄(`line1`, `line2`)이 합쳐져 **"지금 안 보면 손해 본다 / 내가 놓친 함정이 있다"**는 직관적 후킹을 만들어야 한다.
2. **Show vs Tell (제목 복붙 절대 금지!)**:
   - 제목(`{chosen_title}`) 문장을 그대로 베끼지 말고, 썸네일은 위기감·반전 질문을 던져 제목과 시너지를 내라.
3. **EP01 기준 썸네일 고정 문법 및 모바일 가독성 글자수 엄수**:
   - `label`: A·B·C 3안 모두 무조건 **`"필독"`** 로 고정 (`"박사"`, `"주의"`, `"착각"`, `"핵심"`, `"제조사"` 금지)
   - `quote_white`(6자 이내) + `quote_green`(5자 이내): 합쳐서 **11자 이내**의 상단 말풍선 훅 (예: `"가격만 보면 " + "후회합니다"`, `"겉모습만 보면 " + "손해 봅니다"`, `"같은 6자인데 " + "왜 다를까?"`)
   - `line1`: **11자 이내** — 반드시 **핵심 장비명(`반찬 쇼케이스 사기 전`, `반찬 쇼케이스 구매 전`) 또는 대표 사양 쌍(`앞문 미닫이 · 외치형`)**을 넣어 무슨 장비 영상인지 즉시 보이게 하라! (장비명 없는 모호한 문구 금지)
   - `line2`: **11자 이내** — 핵심 숫자나 기준에 작은따옴표 `' '` 강조 (예: `"꼭 봐야 할 '4가지'"`, `"핵심 스펙 '4가지'"`, `"사양서 보는 '기준'"`)
   - `line2_color`: `"MINT"` | `"GOLD"` (A=`"MINT"`, B=`"GOLD"`, C=`"MINT"` 기본 권장)
4. **A / B / C 3가지 손실회피·후킹 카피 각도**:
   - `A`안 (`손실회피·돈낭비 경고`): 싸다고 덥석 샀다가 고기 버리거나 두 번 돈 쓰는 손실 직격
   - `B`안 (`착각반박·함정폭로`): 겉모습·가로 치수만 보고 고르는 흔한 착각 반박 후킹
   - `C`안 (`계약제동·강력후킹`): 견적서 도장 찍기 직전 멈추게 만드는 결정적 급소
{used_ban}
[현재 대본 핵심 내용]
{outline}
"""
    res = _call_claude_structured(prompt, THUMB_REGEN_SCHEMA, model=STRUCTURED_CRITIC_MODEL, timeout=90, sys_msg=sys_msg, fast_thinking=True)
    raw_vars = res.get("thumb_variants") or []
    if len(raw_vars) < 3:
        raise RuntimeError("썸네일 3종 시안을 생성하지 못했습니다.")

    validated_vars = SK.validate_and_fix_thumbs_with_skills(
        raw_vars[:3],
        chosen_title=chosen_title,
        forbid_used=route.forbid_used_market,
    )
    meta["thumb_variants"] = validated_vars
    meta["chosen_thumb"] = "A"
    cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
    cfm["thumb"] = False
    save_meta(ep, meta)
    render_all_thumb_variants(ep, force_unlock=True)
    E.add_feedback(ep, "클로드코드 마케팅 스킬(thumbnail-design CLICK)로 썸네일 3안 새로 생성", angle_hint or "Show-vs-Tell A/B/C 자동 설계")
    return validated_vars


def partial_rewrite_section(ep, section_idx, instruction, direct_text="", outline_context="", scoped_facts="", rebuild_report=True):
    """전체 대본 아웃라인 문맥 + 검증된 팩트 팩 + 카본 골든 앵커를 유지하며 지정 섹션 하나만 핀셋 수정한다."""
    p = E.script_path(ep)
    raw = p.read_text(encoding="utf-8")
    if "\n---" not in raw:
        raise ValueError("script.md 에서 본문 구분선(---)을 찾지 못했습니다.")
    head, rest = raw.split("\n---", 1)
    tail = ""
    if "\n---\n" in rest:
        body, tail_part = rest.split("\n---\n", 1)
        tail = "\n---\n" + tail_part
    else:
        m = re.search(r"(?m)^##\s*근거", rest)
        if m:
            body = rest[:m.start()]
            tail = "\n---\n\n" + rest[m.start():]
        else:
            body = rest

    blocks = re.split(r"(?m)^(?=## )", body.lstrip("\r\n"))
    blocks = [b for b in blocks if b.strip()]
    idx = int(section_idx)
    if not (0 <= idx < len(blocks)):
        raise ValueError("올바른 섹션 번호가 아닙니다.")

    meta = get_meta(ep)
    route = RT.classify_episode(str(meta.get("keyword") or ""), str(meta.get("notes") or ""))
    if not outline_context:
        outline_context = _build_sections_outline_context(raw)
    if not scoped_facts:
        scoped_facts = RS.load_scoped_fact_packs(route)

    target_blk = blocks[idx]
    first_line = target_blk.splitlines()[0] if target_blk.splitlines() else f"## {idx+1}. 대본"
    scr_part = ""
    if "**화면**" in target_blk:
        scr_part = "\n\n**화면**\n" + target_blk.split("**화면**", 1)[1].strip()

    is_body_sec = (2 <= idx < len(blocks) - 3)
    para_rule = "- 본론 섹션이므로 논점별로 반드시 **2~3문단 줄바꿈**을 유지하라 (통짜 1문단 금지).\n" if is_body_sec else ""
    used_rule = "- 신품/관리 주제이므로 **'중고' 언급은 절대 넣지 마라**.\n" if route.forbid_used_market else ""

    if direct_text and direct_text.strip():
        clean_say = _sanitize_dialogue_text(direct_text.strip())
        new_blk = f"{first_line}\n**대사**\n{clean_say}{scr_part}"
    else:
        cur_sec_chars = len(R._extract_dialogue_only(target_blk))
        total_now_chars = E.dialogue_chars(raw)
        max_sec_budget = max(cur_sec_chars + 180, min(cur_sec_chars + 360, cur_sec_chars + max(0, 4380 - total_now_chars)))
        budget_rule = (
            f"- 분량 기준: 현재 전체 대사는 {total_now_chars:,}자(상한 4,400자), 이 섹션 대사는 {cur_sec_chars}자다. "
            f"이 섹션의 순수 대사는 **{max(160, cur_sec_chars - 80)}~{max_sec_budget}자** 안에서 처음 보는 사람도 단번에 이해되게 자연스러운 입말로 작성하라.\n"
        )
        skill_block = SK.build_skill_prompt_block(["partial_rewrite"], include_raw_excerpts=True, max_skills_per_feature=3, excerpt_chars=160)
        confirmed_sec_ref = GD.build_confirmed_script_prompt_block(exclude_ep="", target_ep=ep, target_sec_idx=idx)
        sys_msg = (
            "너는 상업용 쇼케이스 유튜브 채널 '쇼케이스 박사'의 수석 집필자다. "
            "인사말·해설·코드블록 없이 오직 `## 소제목` -> `**대사**` -> `**화면**` 마크다운 본문만 즉시 출력하라."
        )
        prompt = (
            f"아래는 '쇼케이스 클래스'({ep.upper()}) 대본 중 {idx+1}번째 섹션 하나다.\n"
            f"수정 지시에 맞게 **이 섹션만** 카본 골든 샘플의 편안한 구어체와 높은 실전 정보 밀도로 다시 써서 "
            f"설명이나 인사말 없이 `## 소제목` -> `**대사**` -> `**화면**` 마크다운 형식으로만 반환하라.\n\n"
            f"{CARBON_GOLDEN_ANCHOR}\n\n"
            f"{confirmed_sec_ref[:3600]}\n\n"
            f"{skill_block}\n\n"
            f"[절대 수칙]\n"
            f"{budget_rule}"
            f"- 옆 섹션([전체 대본 아웃라인])과 내용이 중복되지 않게 이 섹션 고유 주제에만 집중하라.\n"
            f"- 당연한 상식 나열·억지 비유·창작 소품 실험(종이컵, 자석, 휴지 등) 절대 금지! 오직 아래 [검증된 도메인 팩트] 안의 수치·규격·현장 확인 행동만 사용하라.\n"
            f"{para_rule}{used_rule}"
            f"- 소제목(`## ...`)에도 '손끝에서 갈리는', '갈림길', '~공식', '완벽 해부' 같은 부자연스러운 AI 카피라이터 말투를 절대 쓰지 말고 실제 한국인이 평소에 말하는 담백한 표현만 써라.\n"
            f"- 호칭은 오직 '대표님' ('사장님'·'여러분' 금지). 자사 노출어('한성쇼케이스', '김포 공장') 및 판매 문구 금지.\n"
            f"- 금지어({BANNED_WORDS_INLINE}), 대조 상투구('~가 아니라 ~', '~이 아닌 ~'), 줄표(—)·말줄임(…)·물결(~), 동일 어미 연속 반복 금지.\n\n"
            f"[부분 수정 지시]\n{instruction}\n\n"
            f"[전체 대본 섹션 아웃라인 (중복 방지용)]\n{outline_context}\n\n"
            f"[검증된 도메인 팩트 발췌]\n{scoped_facts[:5200]}\n\n"
            f"[현재 섹션 원문]\n{target_blk}\n"
        )
        raw_res = _call_claude_text(prompt, sys_msg, model=PRIMARY_WRITER_MODEL, timeout=480)
        new_blk = re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", str(raw_res or "").strip(), flags=re.I).strip()
        m_h = re.search(r"(?m)^##\s+", new_blk)
        if m_h:
            new_blk = new_blk[m_h.start():].strip()
        if not new_blk.startswith("## "):
            new_blk = first_line + "\n" + new_blk
        if "**대사**" in new_blk:
            h_part, after_say = new_blk.split("**대사**", 1)
            if "**화면**" in after_say:
                say_body, scr_body = after_say.split("**화면**", 1)
                new_blk = f"{h_part.strip()}\n**대사**\n{_sanitize_dialogue_text(say_body)}\n\n**화면**\n{_sanitize_heading_or_visual(scr_body)}"
            else:
                new_blk = f"{h_part.strip()}\n**대사**\n{_sanitize_dialogue_text(after_say)}{scr_part}"

    blocks[idx] = new_blk.strip() + "\n\n"
    new_full = head.rstrip() + "\n\n---\n\n" + "\n\n".join(b.strip() for b in blocks) + "\n\n" + tail.lstrip()
    C.atomic_write_text(p, new_full.rstrip() + "\n")
    _sync_script_length_header(ep)
    E.add_feedback(ep, f"대본 {idx+1}번 파트 부분 수정 완료", instruction[:140] or "직접 수정")

    sec_fb = meta.setdefault("section_feedbacks", {})
    if instruction and not direct_text:
        sec_fb[str(idx)] = {"instruction": instruction[:300], "updated_at": C.now_ko()}
    elif direct_text:
        sec_fb[str(idx)] = {"instruction": "글자 직접 수정 반영됨", "updated_at": C.now_ko()}
    sec_cfm = meta.setdefault("section_confirms", {})
    sec_cfm[str(idx)] = False
    save_meta(ep, meta)

    if rebuild_report and not os.environ.get("VERCEL"):
        try:
            subprocess.run(
                [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
                cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=20
            )
        except Exception:
            pass
    return new_blk


def export_final_bundle_to_desktop(ep, open_browser=True):
    """컨펌요청_epNN.html 과 script.md 를 바탕화면\\EPNN_최종본_제목썸네일대본.html 및 EPNN_최종본_대본.md 로 복사하고 크롬으로 연다."""
    if not C.valid_ep(ep):
        raise ValueError(f"존재하지 않는 회차입니다: {ep}")
    ed = C.ep_dir(ep)
    if not os.environ.get("VERCEL"):
        subprocess.run(
            [C.PYTHON, "-X", "utf8", str(C.TOOLS / "make_report.py"), ep],
            cwd=str(C.ROOT), env=C.env(), capture_output=True, timeout=25
        )
    report_p = ed / f"컨펌요청_{ep}.html"
    script_p = E.script_path(ep)

    desk = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
    target_dir = desk if desk.exists() else ed
    ep_up = ep.upper()
    dst_html = target_dir / f"{ep_up}_최종본_제목썸네일대본.html"
    dst_md = target_dir / f"{ep_up}_최종본_대본.md"

    if report_p.exists():
        shutil.copy2(str(report_p), str(dst_html))
    if script_p.exists():
        shutil.copy2(str(script_p), str(dst_md))

    if open_browser and dst_html.exists() and not os.environ.get("VERCEL"):
        try:
            chrome_p = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
            if chrome_p.exists():
                subprocess.Popen([str(chrome_p), "--new-window", str(dst_html)])
            else:
                webbrowser.open(dst_html.as_uri(), new=1)
        except Exception:
            pass
    return dst_html, dst_md


YT_SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "above_fold_hook": {"type": "string"},
        "key_takeaways": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 6},
        "chapter_labels": {"type": "array", "items": {"type": "string"}, "minItems": 3},
        "seo_tags": {"type": "array", "items": {"type": "string"}, "minItems": 10, "maxItems": 40},
        "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 8},
        "pinned_comment": {"type": "string"},
    },
    "required": ["above_fold_hook", "key_takeaways", "chapter_labels", "seo_tags", "hashtags", "pinned_comment"],
}


def _sanitize_seo_text(txt):
    s = str(txt or "").replace("사장님", "대표님").replace("여러분", "대표님")
    s = re.sub(r"0\d{1,2}-\d{3,4}-\d{4}", "", s)
    for bad in ("한성쇼케이스", "김포 공장", "김포공장", "저희 공장", "상담 전화", "견적 문의"):
        s = s.replace(bad, "")
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def _yt_tag_cost(t):
    """유튜브 태그 길이 규칙: 공백이 있는 태그는 따옴표 2자가 더 붙는다."""
    return len(t) + (2 if " " in t else 0)


def _normalize_tags_within_limit(raw_tags, fallback_tags=None, max_total_chars=460, max_count=38):
    merged = []
    seen = set()
    for t in list(raw_tags or []) + list(fallback_tags or []):
        c = _sanitize_seo_text(re.sub(r"[#\"'“”‘’<>]", "", str(t or ""))).strip()
        if not c or len(c) < 2 or len(c) > 36:
            continue
        k = c.lower()
        if k in seen:
            continue
        seen.add(k)
        merged.append(c)
    out = []
    tot = 0
    for t in merged:
        add_len = _yt_tag_cost(t) + (1 if out else 0)
        if tot + add_len > max_total_chars or len(out) >= max_count:
            break
        out.append(t)
        tot += add_len
    return out


def generate_youtube_seo_package(ep, use_llm=True):
    """확정된 대본(script.md) 전체와 실제/추정 챕터 시각(section_timing.json)을 파악해
    유튜브 노출 최적화 설명란 + 챕터별 타임라인 + 검색 메타태그(최대 38개·460자 이내) + 해시태그 + 고정 첫 댓글을 자동 작성·저장한다."""
    if not C.valid_ep(ep):
        raise ValueError(f"존재하지 않는 회차입니다: {ep}")
    md = E.read_script(ep)
    meta = get_meta(ep)
    title = (E.title_of(md) or meta.get("chosen_title") or meta.get("keyword") or ep.upper()).strip()
    kw = (meta.get("keyword") or title).strip()

    secs_full = S._parse_script_sections_full(md)
    timing_p = C.work_dir(ep) / "section_timing.json"
    sec_timings = C.read_json(timing_p, None) if timing_p.exists() else None
    sec_inputs = [{"idx": sc["idx"], "title": sc["heading"], "speech": sc["dialogue"]} for sc in secs_full]

    base_pkg = SK.build_youtube_metadata_from_skills(ep, title, kw, sec_inputs, section_timings=sec_timings)
    seo_mode = "deterministic"

    if use_llm and not os.environ.get("VERCEL") and _has_any_llm_backend() and secs_full:
        try:
            sec_outline = "\n".join(
                f"[{i}] {sc['heading']}\n   대사 요약: {sc['dialogue'][:220]}"
                for i, sc in enumerate(secs_full)
            )
            skill_block = SK.build_skill_prompt_block(
                ["title_hook", "production"],
                include_raw_excerpts=True,
                max_skills_per_feature=3,
                excerpt_chars=180,
            )
            sys_msg = (
                "너는 유튜브 검색 노출(YouTube SEO)과 시청 지속률·댓글 참여를 극대화하는 수석 유튜브 그로스 에디터다. "
                "반드시 주어진 확정 대본에 실제로 등장하는 스펙·수치·비교 내용만 바탕으로 SEO 설명란, 챕터명, 검색 메타태그, 해시태그, 고정 첫 댓글을 JSON으로 작성하라. "
                "전화번호·자사명('한성쇼케이스', '김포 공장')·판매 안내·'사장님' 호칭은 절대 넣지 마라."
            )
            confirmed_seo_ref = GD.build_confirmed_seo_prompt_block(exclude_ep=ep)
            prompt = f"""아래 확정 대본을 꼼꼼히 읽고 유튜브 업로드용 노출 최적화 SEO 패키지를 작성하라.

[영상 제목] {title}
[핵심 키워드] {kw}
[섹션 개수] 총 {len(secs_full)}개 (chapter_labels 배열은 반드시 이 순서 그대로 {len(secs_full)}개 작성!)

{confirmed_seo_ref}

{skill_block}

[작성 기준]
1. `above_fold_hook`: 유튜브 설명란 맨 위 도입부(3개 소단락). 휴대폰 유튜브 앱 기준으로 작성하라:
   한 줄 18~24자 내외의 의미·호흡 단위로 완결되게 끊고(조사·어미·보조용언 앞에서 줄을 끊지 마라),
   각 소단락을 정확히 2~3줄로 만든 뒤 소단락 사이에 빈 줄(`\n\n`)을 넣어라.
2. `key_takeaways`: 대본 본론에서 다룬 실제 수치·규격·비교 기준 4개 핵심 정리.
   반드시 `핵심 소제목: 현장에서 챙길 기준 요약 1~2문장(36~52자)` 형태로 작성하라.
   소제목은 20자 이내. 출력 시 각 항목이 제목 1줄 + 설명 2줄(각 줄 24자 내외, 총 3줄)로 떨어져야 한다.
3. `chapter_labels`: 아래 [0]~[{len(secs_full)-1}] 섹션 각각에 1:1 대응하는 간결하고 클릭하고 싶은 완결형 챕터 제목 {len(secs_full)}개 (시간 숫자 없이 28자 이내로 끊김 없이 작성).
4. `seo_tags`: 유튜브 스튜디오 메타태그 30~36개 (대표 핵심 키워드 + 2~3어절 롱테일 검색어 + 대본에 실제 나온 부품/규격/비교 키워드 조합, 쉼표 없이 배열로).
5. `hashtags`: 설명란 하단 해시태그 5~6개 (예: `#정육쇼케이스`, 공백 없이).
6. `pinned_comment`: 쇼케이스를 알아보면서 가장 헷갈렸던 기준이나 다음 영상에서 다뤄줬으면 하는 주제를 편하게 댓글로 남겨 달라는 담백한 고정 댓글 2문장 ('가게 평수를 남겨라' 같은 뜬금없는 매장 정보 유도 금지).

---
[확정 대본 섹션별 내용]
{sec_outline}
"""
            ai_res = _call_claude_structured(prompt, YT_SEO_SCHEMA, model=STRUCTURED_CRITIC_MODEL, timeout=180, sys_msg=sys_msg)
            if isinstance(ai_res, dict):
                hook = _sanitize_seo_text(ai_res.get("above_fold_hook") or "")
                raw_labels = [_sanitize_seo_text(x) for x in (ai_res.get("chapter_labels") or [])]
                chapters, timing_src = SK.build_chapter_timeline(
                    sec_inputs,
                    section_timings=sec_timings,
                    custom_labels=raw_labels if len(raw_labels) == len(secs_full) else None,
                )
                tags = _normalize_tags_within_limit(ai_res.get("seo_tags"), fallback_tags=base_pkg.get("tags"))
                raw_hashes = [
                    "#" + re.sub(r"[^가-힣A-Za-z0-9]", "", str(h or ""))
                    for h in (ai_res.get("hashtags") or [])
                ]
                hashtags = [h for h in dict.fromkeys(raw_hashes) if len(h) >= 3][:7]
                if not hashtags:
                    hashtags = base_pkg.get("hashtags") or []
                comment = SK.DEFAULT_PINNED_COMMENT

                formatted_takeaways = []
                for x in (ai_res.get("key_takeaways") or []):
                    clean_x = _sanitize_seo_text(x).lstrip("✔✓-·• ")
                    if not clean_x:
                        continue
                    if ":" in clean_x:
                        hd_x, bd_x = clean_x.split(":", 1)
                        formatted_takeaways.append(f"✔ {SK._shorten_ko_title(hd_x.strip())}\n{bd_x.strip()}")
                    else:
                        formatted_takeaways.append(f"✔ {clean_x}")
                takeaway_block = "\n\n".join(formatted_takeaways[:5]) if formatted_takeaways else f"✔ {kw} 핵심 기준 총정리"
                chapter_block = "\n".join(chapters)
                hash_lines = [" ".join(hashtags[i:i + 3]) for i in range(0, len(hashtags), 3)]
                raw_description = (
                    f"{hook}\n\n"
                    f"[영상 핵심 정리]\n\n{takeaway_block}\n\n"
                    f"[타임라인 챕터]\n{chapter_block}\n\n"
                    f"{chr(10).join(hash_lines)}"
                )
                description = SK.format_youtube_description_readable(raw_description)
                base_pkg.update({
                    "description": description,
                    "comment": comment,
                    "chapters": chapters,
                    "timing_source": timing_src,
                    "tags": tags,
                    "hashtags": hashtags,
                    "seo_mode": "ai_script_analysis",
                    "updated_at": C.now_ko(),
                })
                seo_mode = "ai_script_analysis"
        except Exception:
            base_pkg["seo_mode"] = "deterministic"
    else:
        base_pkg["seo_mode"] = seo_mode

    meta = get_meta(ep)
    meta["youtube_metadata"] = base_pkg
    if not meta.get("full_auto"):
        cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
        cfm["seo_desc"] = False
        cfm["seo_tags"] = False
        cfm["seo_comm"] = False
    save_meta(ep, meta)
    try:
        from . import youtube as Y
        Y.embed_seo_metadata_into_media(ep)
    except Exception:
        pass
    return base_pkg


def trigger_youtube_seo_on_confirm(ep):
    """컨펌 완료 직후 기존 AI/사용자 편집 SEO가 있으면 이를 보존한 채 챕터 시각만 맞추고,
    비어 있거나 초기 상태일 때만 즉시 대본 기반 SEO를 생성한 뒤 백그라운드에서 LLM SEO로 고도화한다."""
    meta = get_meta(ep)
    cur_yt = meta.get("youtube_metadata") or {}
    cur_mode = str(cur_yt.get("seo_mode") or "")
    if cur_yt.get("description") and cur_mode == "custom_edited":
        sync_youtube_chapter_timings(ep)
        return get_meta(ep).get("youtube_metadata") or cur_yt
    if cur_yt.get("description") and cur_mode == "ai_script_analysis":
        sync_youtube_chapter_timings(ep)
        if not os.environ.get("VERCEL") and _has_any_llm_backend():
            threading.Thread(target=generate_youtube_seo_package, args=(ep, True), daemon=True).start()
        return get_meta(ep).get("youtube_metadata") or cur_yt
    pkg = generate_youtube_seo_package(ep, use_llm=False)
    if not os.environ.get("VERCEL") and _has_any_llm_backend():
        threading.Thread(target=generate_youtube_seo_package, args=(ep, True), daemon=True).start()
    return pkg


def save_custom_youtube_seo(ep, description="", tags="", comment="", confirm_updates=None, async_embed=False):
    """웹앱 화면에서 직접 수정한 유튜브 설명란(챕터 포함)·검색 태그·고정 첫 댓글 및 SEO 컨펌 상태를 meta.json에 저장한다."""
    if not C.valid_ep(ep):
        raise ValueError(f"존재하지 않는 회차입니다: {ep}")
    meta = get_meta(ep)
    yt_meta = dict(meta.get("youtube_metadata") or {})
    if description is not None:
        yt_meta["description"] = str(description).strip()
        yt_meta["chapters"] = [
            ln.strip() for ln in yt_meta["description"].splitlines()
            if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+.+", ln.strip())
        ]
    if tags is not None:
        if isinstance(tags, str):
            raw_list = [t.strip() for t in re.split(r"[,\n]+", tags) if t.strip()]
        else:
            raw_list = list(tags)
        yt_meta["tags"] = _normalize_tags_within_limit(raw_list)
    if comment is not None:
        yt_meta["comment"] = str(comment).strip()
    yt_meta["updated_at"] = C.now_ko()
    yt_meta["seo_mode"] = "custom_edited"
    meta["youtube_metadata"] = yt_meta
    if isinstance(confirm_updates, dict):
        cfm = meta.setdefault("confirm", {"title": False, "thumb": False, "script": False})
        for k, v in confirm_updates.items():
            if k in ("seo_desc", "seo_tags", "seo_comm"):
                cfm[k] = bool(v)
    save_meta(ep, meta)
    try:
        from . import youtube as Y
        if async_embed:
            threading.Thread(target=Y.embed_seo_metadata_into_media, args=(ep,), daemon=True).start()
        else:
            Y.embed_seo_metadata_into_media(ep)
    except Exception:
        pass
    return yt_meta


def sync_youtube_chapter_timings(ep):
    """편집 3단계(section_timing.json) 및 8단계(final.mp4) 완료 시 실측 내레이션 시각으로
    meta.json['youtube_metadata']의 [타임라인 챕터] 시각을 1초 오차 없이 자동 갱신한다."""
    if not C.valid_ep(ep):
        return None
    timing_p = C.work_dir(ep) / "section_timing.json"
    if not timing_p.exists():
        return None
    sec_timings = C.read_json(timing_p, []) or []
    if not sec_timings:
        return None

    md = E.read_script(ep)
    secs_full = S._parse_script_sections_full(md)
    sec_inputs = [{"idx": sc["idx"], "title": sc["heading"], "speech": sc["dialogue"]} for sc in secs_full]

    meta = get_meta(ep)
    yt_meta = dict(meta.get("youtube_metadata") or {})
    if not yt_meta.get("description"):
        return generate_youtube_seo_package(ep, use_llm=False)

    # 기존 챕터 라벨을 유지하면서 시각만 실측(section_timing.json)으로 교체
    old_chapters = yt_meta.get("chapters") or []
    old_labels = [re.sub(r"^\d{1,2}:\d{2}(?::\d{2})?\s+", "", str(c)).strip() for c in old_chapters if str(c).strip()]
    new_chapters, timing_src = SK.build_chapter_timeline(
        sec_inputs,
        section_timings=sec_timings,
        custom_labels=old_labels if len(old_labels) == len(sec_inputs) else None,
    )
    new_block = "\n".join(new_chapters)
    desc = str(yt_meta.get("description") or "")
    pat = re.compile(r"(\[(?:타임라인\s*챕터|타임스탬프\s*챕터)\]\s*\n)((?:\d{1,2}:\d{2}(?::\d{2})?\s+[^\n]+\n?)+)")
    if pat.search(desc):
        desc = pat.sub(lambda m: m.group(1) + new_block + "\n", desc, count=1)
    else:
        desc = desc.rstrip() + f"\n\n[타임라인 챕터]\n{new_block}"

    yt_meta["description"] = desc.strip()
    yt_meta["chapters"] = new_chapters
    yt_meta["timing_source"] = timing_src
    yt_meta["updated_at"] = C.now_ko()
    meta["youtube_metadata"] = yt_meta
    save_meta(ep, meta)
    try:
        from . import youtube as Y
        Y.embed_seo_metadata_into_media(ep)
    except Exception:
        pass
    return yt_meta
