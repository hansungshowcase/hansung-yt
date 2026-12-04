# -*- coding: utf-8 -*-
"""NJT_BOOK + Vox + @thedalbee 8-포맷 30fps 바이럴 리텐션 엔진 (0ms 자막 싱크 · 무반복 다중 포맷).

핵심 원칙:
1. 0ms 자막↔그래픽 밀리초 싱크: 모든 컷 경계(t0, t1)는 narration.srt 자막 큐 시작 시각에 하드컷 스냅.
   비트 내부의 강조 애니메이션(숫자 카운터, 막대그래프, 말풍선, 손그림 원, 체크마크)도
   해당 키워드가 나오는 정확한 자막 큐 오프셋(cue_offsets)에 트리거됨.
2. 화면 포맷 (같은 포맷 연속 억제):
   - chapter_wipe   : 챕터 전환 카드 (섹션 시작 리셋)
   - kinetic_num    : 대형 카운터·키네틱 숫자
   - data_chart     : Vox 스타일 막대그래프·켈빈 스펙트럼·총액 누적 차트
   - split_vs       : 50:50 좌우 분할 (좌: 크기 고정 일러스트 / 우: 자막 큐 싱크 요약 카드)
   - diagram        : 단면 일러스트(크기 고정) + 30fps 흐르는 화살표·손그림 원
   - motion_diagram : 캔버스에 직접 그리는 내부 요소 모션 도해 (njt_motion_lib)
   - real_clip      : 대사와 1:1로 검증된 실촬영 영상 (source/real_rig_vault/manifest_1to1.json)
   - real_photo     : 대사와 1:1로 검증된 실물 정지 사진
3. 대사와 관련 없는 이미지는 넣지 않는다. 관련 후보가 없으면 앞 컷을 이어 간다.
4. 우리가 만든 그래픽은 확대하지 않는다. 컷 안에서 그림 크기는 변하지 않고 내부 요소만 움직인다.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import common as C
from .njt_motion_lib import MOTION_ASSETS, MOTION_JS, MOTION_TITLES

DIAGRAM_SPECS = {
    "banchan_shop_open": ("exp_banchan_shop_open.png", "반찬가게 · 밀키트 매장 창업 준비", "#0D9488"),
    "cost_trap": ("exp_cost_trap.png", "350만 원 본체값 vs 실제 누적 총액", "#DC2626"),
    "elec_bill_shock": ("exp_elec_bill_shock.png", "전기요금 · 수리비 누적 폭탄 주의", "#DC2626"),
    "summer_humidity": ("exp_summer_humidity.png", "장마철 습기 · 유리 성에/결로 주의", "#0284C7"),
    "heavy_move": ("exp_heavy_move.png", "한 번 들이면 빼기 힘든 대형 장비", "#D97706"),
    "air_open": ("exp_air_open.png", "오픈형 · 에어커튼 냉기 유출", "#DC2626"),
    "rollscreen_breaker": ("exp_rollscreen_breaker.png", "오픈형 필수 · 롤스크린 & 차단기", "#D97706"),
    "air_closed": ("exp_air_closed.png", "앞문형 미닫이 · 유리문 냉기 밀폐", "#0D9488"),
    "thermos_lid": ("exp_thermos_lid.png", "보온병 뚜껑처럼 냉기를 꽉 밀폐", "#0D9488"),
    "rear_service": ("exp_rear_service.png", "매장 동선 · 진열 배치 기준", "#0D9488"),
    "woodwork_measure": ("exp_woodwork_measure.png", "인테리어 목공 전 벽면 공간 확보", "#0284C7"),
    "size_guide": ("exp_size_guide.png", "기성 규격 · 4~8자(1200~2400mm)", "#0284C7"),
    "door_fit": ("exp_door_fit.png", "출입구 폭(850mm) vs 본체 깊이 체크", "#DC2626"),
    "ladder_truck": ("exp_ladder_truck.png", "유리 분해 · 사다리차 추가비용 예방", "#DC2626"),
    "light_6500": ("exp_light_compare.png", "6500K 주광색 · 색온도 비교", "#0284C7"),
    "mealkit_6500k": ("exp_mealkit_6500k.png", "6500K 주광색 · 밀키트·샐러드·해물", "#0284C7"),
    "light_4000": ("exp_light_compare.png", "4000K 주백색 · 색온도 표준 비교", "#0D9488"),
    "korean_banchan_4000k": ("exp_korean_banchan_4000k.png", "4000K 주백색 · 나물·김치·종합반찬", "#0D9488"),
    "home_unbox_color": ("exp_home_unbox_color.png", "집에서 뚜껑 열어도 똑같은 신선한 색감", "#0D9488"),
    "light_3000": ("exp_light_compare.png", "3000K 전구색 · 색온도 비교", "#D97706"),
    "light_overview": ("exp_light_compare.png", "조명 색온도 3종 비교", "#D97706"),
    "fried_3000k": ("exp_fried_3000k.png", "3000K 전구색 · 모둠전·튀김·구이 윤기", "#D97706"),
    "led_shadow": ("exp_led_shadow.png", "천장 1줄 그늘 vs 선반별·세로 LED", "#0D9488"),
    "showroom_test": ("exp_showroom_test.png", "전시장에서 직접 불 켜고 아랫단 확인", "#0D9488"),
    "heat_in": ("exp_heat_inout.png", "내치형 · 실내 열기·소음 & 이격거리", "#DC2626"),
    "narrow_shop_ac": ("exp_narrow_shop_ac.png", "좁은 가게 열기 겹침 → 에어컨 무력화", "#DC2626"),
    "heat_out": ("exp_heat_inout.png", "외치형 · 실외기 배관 외부 배출", "#0D9488"),
    "drain_compare": ("exp_drain_compare.png", "배수 방식 · 자동증발 vs 바닥 직배수", "#0284C7"),
    "floor_break": ("exp_floor_break.png", "완성된 매장 바닥 다시 깨는 낭패 예방", "#DC2626"),
    "hidden_fees_truck": ("exp_hidden_fees_truck.png", "현장 추가비용 · 운송·안착·배관비", "#DC2626"),
    "quote_check": ("exp_quote_check.png", "견적서 필수 5항목 · 최종 총액 비교", "#0D9488"),
    "summer_as": ("exp_summer_as.png", "한여름 폭염 고장 대비 · 당일 AS망", "#DC2626"),
    "local_tech_van": ("exp_local_tech_van.png", "동네 냉동 기사 당일·익일 출동 AS망", "#0D9488"),
    "compressor_warranty": ("exp_compressor_warranty.png", "콤프레셔 1년 무상 보증 & 국산 호환 부품", "#0D9488"),
    "checklist_final": ("exp_checklist_final.png", "반찬쇼케이스 구매 4대 핵심 기준", "#0D9488"),
    "happy_owner_closing": ("exp_happy_owner_closing.png", "오래 사랑받는 든든한 반찬가게 응원", "#0D9488"),
}

# 같은 주제군 대체 일러스트 (주제가 같은 그림만! 상한에 걸려도 다른 주제 그림은 꺼내지 않는다)
TOPIC_GROUP = {
    "cost_trap": ["quote_check"],
    "air_open": ["rollscreen_breaker", "elec_bill_shock"],
    "air_closed": ["thermos_lid"],
    "thermos_lid": ["air_closed"],
    "size_guide": ["woodwork_measure", "door_fit"],
    "woodwork_measure": ["size_guide"],
    "door_fit": ["ladder_truck", "size_guide"],
    "ladder_truck": ["door_fit"],
    "light_6500": ["mealkit_6500k"],
    "mealkit_6500k": ["light_6500"],
    "light_4000": ["korean_banchan_4000k", "home_unbox_color"],
    "korean_banchan_4000k": ["home_unbox_color", "light_4000"],
    "home_unbox_color": ["korean_banchan_4000k"],
    "light_3000": ["fried_3000k"],
    "fried_3000k": ["light_3000"],
    "led_shadow": ["showroom_test"],
    "showroom_test": ["led_shadow"],
    "heat_in": ["narrow_shop_ac"],
    "narrow_shop_ac": ["heat_in"],
    "drain_compare": ["floor_break"],
    "floor_break": ["drain_compare"],
    "quote_check": ["hidden_fees_truck", "cost_trap"],
    "hidden_fees_truck": ["quote_check", "cost_trap"],
    "summer_as": ["local_tech_van", "compressor_warranty"],
    "local_tech_van": ["compressor_warranty", "summer_as"],
    "compressor_warranty": ["local_tech_van", "summer_as"],
    "happy_owner_closing": ["banchan_shop_open"],
}

# 주제별 모션 도해 기본 후보 (모두 그 주제를 직접 설명하는 것만)
MOTION_BY_MODE = {
    "banchan_shop_open": ["quote_sheets", "twin_cases"],
    "cost_trap": ["quote_pick", "twin_cases", "quote_sheets"],
    "air_open": ["air_curtain"],
    "air_closed": ["sliding_door"],
    "size_guide": ["size_ruler"],
    "woodwork_measure": ["size_ruler"],
    "light_6500": ["kelvin_switch_6500"],
    "mealkit_6500k": ["kelvin_switch_6500"],
    "light_4000": ["kelvin_switch_4000"],
    "korean_banchan_4000k": ["kelvin_switch_4000"],
    "home_unbox_color": ["kelvin_switch_4000"],
    "light_3000": ["kelvin_switch_3000"],
    "fried_3000k": ["kelvin_switch_3000"],
    "light_overview": ["kelvin_trio"],
    "led_shadow": ["led_shelves"],
    "showroom_test": ["led_shelves"],
    "heat_in": ["clearance_gap", "heat_exchange", "vent_flow"],
    "narrow_shop_ac": ["clearance_gap"],
    "heat_out": ["outdoor_fan", "wall_pipe"],
    "drain_compare": ["drain_evap"],
    "floor_break": ["drain_evap"],
    "quote_check": ["cost_stack_recap", "quote_pick"],
    "hidden_fees_truck": ["cost_stack_recap"],
    "summer_as": ["as_response"],
    "local_tech_van": ["as_response"],
    "checklist_final": ["checklist_cards", "three_questions"],
}

# 자막에 이 낱말이 직접 나오면 우선하는 모션 도해 (띄어쓰기 제거 후 비교, 위에서부터)
MOTION_CUE_RULES = (
    (("군데받아", "견적을두세"), "quote_sheets"),
    (("똑같은여섯", "진열장인데"), "twin_cases"),
    (("맞바람", "바람이닿으면", "바람막", "바깥더운공기"), "air_curtain"),
    (("안쪽을차갑게", "뜨거운열기"), "heat_exchange"),
    (("통풍구",), "vent_flow"),
    (("15에서20", "20센티"), "clearance_gap"),
    (("살얼음", "증발접시"), "drain_evap"),
    (("벽을뚫", "배관을잇"), "wall_pipe"),
    (("에어컨실외기", "밖으로내보내"), "outdoor_fan"),
    (("여덟자", "여섯자에서", "한자가약"), "size_ruler"),
    (("그늘없이", "아래칸"), "led_shelves"),
    (("열선유리", "사양에따라"), "spec_options"),
    (("제일싼", "본체기계값만"), "quote_pick"),
    (("총액", "안착비"), "cost_stack_recap"),
    (("세가지만",), "three_questions"),
    (("휘둘리지", "네가지기준"), "checklist_cards"),
    (("수리망",), "as_response"),
    (("미닫이", "유리문이"), "sliding_door"),
)

# 색온도 구간: 한 색온도의 자막은 주제가 갈려도 같은 패널 컷 하나로 묶는다 (#6909-2)
KELVIN_FAMILY = {
    "light_6500": "6500", "mealkit_6500k": "6500",
    "light_4000": "4000", "korean_banchan_4000k": "4000", "home_unbox_color": "4000",
    "light_3000": "3000", "fried_3000k": "3000",
    "light_overview": "trio",
}
KELVIN_BLOCK_KIND = {"6500": "kelvin_switch_6500", "4000": "kelvin_switch_4000",
                     "3000": "kelvin_switch_3000", "trio": "kelvin_trio"}
KELVIN_BLOCK_MODE = {"6500": "light_6500", "4000": "light_4000", "3000": "light_3000", "trio": "light_overview"}

MAX_ASSET_USES = 3  # 전체 7.2분 영상 기준 모든 이미지·누끼·차트 최대 3회 엄격 제한!

# 섹션별 챕터 전환 카드 (POINT 01 ~ 04 + 핵심 정리)
CHAPTER_CARDS = {
    2: ("POINT 01", "앞문형 vs 오픈형 & 기성 규격", "#0D9488"),
    3: ("POINT 02", "반찬 색감 살리는 조명 색온도", "#D97706"),
    4: ("POINT 03", "내치형 vs 외치형 & 배수 방식", "#0284C7"),
    5: ("POINT 04", "견적 총액 함정 & 여름 폭염 AS", "#DC2626"),
    7: ("SUMMARY", "계약 전 필수 4대 기준 총정리", "#0D9488"),
}

# 50/50 좌우 분할 화면(split_vs)용 주제별 핵심 요약 불릿 (잘린 자막 조각 대신 깔끔한 에디토리얼 문구!)
SPLIT_BULLETS = {
    "banchan_shop_open": ["반찬가게·밀키트 창업 필수 장비", "눈에 안 보이는 핵심 사양부터 체크"],
    "cost_trap": ["사진은 똑같은 6자 진열장", "본체값만 싸게 부르는 견적 주의"],
    "elec_bill_shock": ["오픈형·저효율 장비는 전기세 폭탄", "몇 년 누적되면 본체값 차이 역전"],
    "summer_humidity": ["장마철 습기·결로로 반찬 안 보임", "열선 유리 사양 반드시 사전 확인"],
    "heavy_move": ["한 번 들이면 무거워 교체 불가", "계약 전 4대 기준 꼼꼼히 체크 필수"],
    "air_open": ["앞유리 없는 찬 바람막 방식", "맞바람·에어컨 닿으면 냉기 유출"],
    "rollscreen_breaker": ["영업 마감 후 롤스크린 덮개 필수", "전용 전기 차단기 용량 사전 확인"],
    "air_closed": ["유리문이 보온병처럼 냉기 밀폐", "2~5℃ 냉장 온도 안정적 유지"],
    "thermos_lid": ["보온병 뚜껑처럼 찬 공기 꽉 가둠", "전기요금·모터 무리 대폭 절감"],
    "rear_service": ["매장 평수·손님 동선 먼저 체크", "동선에 맞아야 회전율·효율 상승"],
    "woodwork_measure": ["인테리어 목공 전 기본 치수 확보", "주문제작비 100만 원·제작기간 절약"],
    "size_guide": ["1자 ≈ 30cm (목공 전 치수 확보)", "기성 규격 맞추면 100만 원 절감"],
    "door_fit": ["가로 길이만 재면 현장 낭패!", "상가 출입문 850~900mm 사전 대조"],
    "ladder_truck": ["문 폭 안 맞으면 유리 분해·사다리차", "사전 실측만으로 추가비용 0원"],
    "light_6500": ["6000~6500K 시원한 하얀 주광색", "밀키트·샐러드·해물·젓갈 추천"],
    "mealkit_6500k": ["투명 용기·실링팩 위생감 극대화", "셀프 픽업 밀키트 매장 강력 추천"],
    "light_4000": ["4000K 맑은 낮 햇살 주백색 표준", "나물·김치·조림·국류 색감 왜곡 0%"],
    "korean_banchan_4000k": ["초록 시금치·빨간 김치 원색 보존", "동네 종합 반찬가게 가장 무난한 표준"],
    "home_unbox_color": ["집에 가서 뚜껑 열어도 똑같은 색감", "손님 신뢰·재방문 만족도 상승"],
    "light_3000": ["2700~3000K 따뜻한 노란 전구색", "모둠전·튀김·생선구이 윤기 극대화"],
    "fried_3000k": ["노릇한 구움색·기름 윤기 살림", "즉석 조리·백화점 델리풍 코너 최적"],
    "led_shadow": ["천장 LED 1줄 → 아랫단 어두운 그늘", "선반별·앞기둥 세로 LED 배치 확인"],
    "showroom_test": ["전시장에서 직접 LED 켜고 확인", "맨 아래 칸까지 그늘 없는지 체크"],
    "heat_in": ["코드만 꽂아 간편·배관 공사비 0원", "뒷벽·천장 15~20cm 이격·통풍 필수"],
    "narrow_shop_ac": ["10~15평 좁은 가게에 열기 겹침", "한여름 에어컨 틀어도 실내 찜통"],
    "heat_out": ["실외기 벽 밖 배출 → 실내 쾌적", "벽 타공·배관비 30~70만 원 사전 확인"],
    "drain_compare": ["설비 전 배수 방식 사전 확인 필수", "자동 증발접시 vs 바닥 배수구 연결"],
    "floor_break": ["배수 확인 안 하면 타일 바닥 재시공", "설비 전 자동증발·직배수 먼저 체크"],
    "hidden_fees_truck": ["부가세 10% + 트럭 운송 + 안착 인건비", "외치형 배관비까지 합쳐야 진짜 총액"],
    "quote_check": ["본체값만 보면 현장에서 총액 역전", "반드시 최종 안착 총액으로 비교!"],
    "summer_as": ["고장은 꼭 7·8월 폭염 주말에 발생", "하루만 멈춰도 반찬 전량 폐기 위험"],
    "local_tech_van": ["폭염 주말 당일·익일 출동 수리망", "동네 기사도 고치는 국산 호환 부품"],
    "compressor_warranty": ["핵심 모터(콤프레셔) 1년 무상 보증", "출장비 포함·국산 호환 부품 체크"],
    "checklist_final": ["① 앞문형·기성 규격  ② 4000K·단별 LED", "③ 외치형·배수  ④ 안착 총액·여름 AS"],
    "happy_owner_closing": ["소중한 창업 자금 헛되이 새지 않게", "오래 사랑받는 든든한 일터 응원!"],
}

ALLOWED_FORMATS = (
    "chapter_wipe", "kinetic_num", "data_chart", "split_vs", "diagram",
    "motion_diagram", "real_clip", "real_photo",
)
TEXT_GRAPHIC_FORMATS = ("chapter_wipe", "kinetic_num", "data_chart")
DIAGRAM_FIT = 0.85  # 좌상단 라벨·하단 자막 여백을 남기는 고정 배치 크기(시간에 따라 변하지 않음)
MAX_MOTION_USES = 3
MAX_REAL_SOURCE_USES = 2  # 실촬영 원본·실물 사진은 2회까지
REAL_CLIP_MAX_RATIO = {"total": 0.08, "section": 0.15}
ALLOWED_PROVENANCE = ("own_shoot", "own_mall", "approved_exception")
PRODUCT_BY_CATEGORY = {"sliding_multideck": ("banchan_sliding", "common")}
FORBIDDEN_REAL_DIRS = ("stock", "cutouts")


def _parse_srt(srt_path: Path) -> list[dict]:
    if not srt_path.exists():
        return []
    txt = srt_path.read_text(encoding="utf-8", errors="replace").strip()
    out = []
    for blk in re.split(r"\r?\n\r?\n+", txt):
        lines = [l.strip() for l in blk.splitlines() if l.strip()]
        if len(lines) < 3:
            continue
        m = re.match(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
            lines[1],
        )
        if not m:
            continue
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        t0 = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
        t1 = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
        out.append({"t0": t0, "t1": t1, "text": " ".join(lines[2:])})
    return out


def detect_cue_mode(text: str, sec_idx: int, prev_mode: str | None) -> tuple[str, str]:
    """(주제, 근거) 를 돌려준다. 근거: keyword(낱말 직접) · inherit(직전 주제) · default(섹션 기본값)."""
    hit = _keyword_mode(text, sec_idx)
    if hit:
        return hit, "keyword"
    if prev_mode:
        return prev_mode, "inherit"
    defaults = {
        0: "banchan_shop_open", 1: "checklist_final", 2: "air_open", 3: "light_overview",
        4: "heat_in", 5: "quote_check", 6: "checklist_final", 7: "checklist_final", 8: "happy_owner_closing",
    }
    return defaults.get(sec_idx, "checklist_final"), "default"


def _keyword_mode(text: str, sec_idx: int) -> str | None:
    t = text.replace(" ", "")
    if any(k in t for k in ("반찬가게나밀키트", "준비하면서쇼케이스")):
        return "banchan_shop_open"
    if any(k in t for k in ("웃으며첫손님", "오래사랑받는", "든든한일터", "응원할게요", "오픈하는날환하게")):
        return "happy_owner_closing"
    if any(k in t for k in ("무거워빼지도",)):
        return "heavy_move"
    if any(k in t for k in ("장마철", "열선유리")):
        return "summer_humidity"
    if any(k in t for k in ("전기세와수리비", "전기소모가큰", "전기요금과", "전기요금을아껴")):
        return "elec_bill_shock"
    if any(k in t for k in ("보온병뚜껑",)):
        return "thermos_lid"
    if any(k in t for k in ("롤스크린", "차단기", "마감후덮")):
        return "rollscreen_breaker"
    if any(k in t for k in ("앞문형", "미닫이", "유리문이", "냉기를가둬", "2도에서5도", "2도~5도", "앞문미닫이")):
        return "air_closed"
    if any(k in t for k in ("출입문맞바람", "에어컨바람", "오픈형", "앞유리가없는", "바람막", "찬공기가밖으로", "손님이바로")):
        return "air_open"
    if any(k in t for k in ("유리를분해", "사다리차")):
        return "ladder_truck"
    if any(k in t for k in ("출입문폭", "850", "900밀리", "앞뒤깊이", "문폭을미리")):
        return "door_fit"
    if any(k in t for k in ("목공전", "벽세우기전", "주문제작보다")):
        return "woodwork_measure"
    if any(k in t for k in ("네다섯자", "여섯자에서", "여덟자", "1200", "1500", "1800", "2100", "2400", "기본규격", "기본치수", "기성규격", "한자가약")):
        return "size_guide"
    if any(k in t for k in ("정하셨으면", "어디에달려", "달려있는지", "잘골라도")):
        return "led_shadow"
    if any(k in t for k in ("쇼케이스불빛", "신선도가", "색온도")):
        return "light_overview"
    if any(k in t for k in ("투명용기", "실링팩", "샐러드", "해물", "젓갈", "셀프픽업")):
        return "mealkit_6500k"
    if any(k in t for k in ("주광색", "6000", "6500", "형광등", "창백하고")):
        return "light_6500"
    if any(k in t for k in ("집에사가서", "뚜껑을열었을")):
        return "home_unbox_color"
    if any(k in t for k in ("시금치", "나물과김치", "무생채", "간장조림", "수십가지반찬")):
        return "korean_banchan_4000k"
    if any(k in t for k in ("주백색", "4000", "아이보리", "낮햇살", "종합반찬", "원래색감")):
        return "light_4000"
    if any(k in t for k in ("모둠전", "생선구이", "돈가스", "튀김", "족발", "강정", "구움색", "델리풍")):
        return "fried_3000k"
    if any(k in t for k in ("전구색", "2700", "3000", "백열등", "백김치", "연두부")):
        return "light_3000"
    if any(k in t for k in ("전시장에서꼭켜",)):
        return "showroom_test"
    if any(k in t for k in ("천장에만", "아랫단이", "선반아래", "양기둥", "세로로", "엘이디", "그늘없이", "단별")):
        return "led_shadow"
    if any(k in t for k in ("바닥을다시깨",)):
        return "floor_break"
    if any(k in t for k in ("배수방식", "살얼음", "증발접시", "바닥배수", "물빠지는")):
        return "drain_compare"
    if any(k in t for k in ("에어컨실외기", "외치형", "벽밖으로", "벽을뚫", "배관을잇", "실외기놓을", "밖으로내보내", "건물밖으로")):
        return "heat_out"
    if any(k in t for k in ("작은가게에여러대", "주방열기까지", "에어컨을틀어도", "여름에에어컨", "안시원해", "열기까지겹치")):
        return "narrow_shop_ac"
    if any(k in t for k in ("내치형", "본체위나", "코드만꽂", "뜨거운바람", "모터소리", "15에서20", "통풍구", "과열을막", "뜨거운열기")):
        return "heat_in"
    if any(k in t for k in ("동네냉동기사", "우리동네까지", "당일이나다음날", "동네수리망")):
        return "local_tech_van"
    if any(k in t for k in ("콤프레셔", "무상보증", "국산호환", "보증끝난")):
        return "compressor_warranty"
    if any(k in t for k in ("폭염", "7월", "8월", "출장비", "수리망", "한여름고장", "한여름에어디서")):
        return "summer_as"
    if any(k in t for k in ("트럭운송비", "운송비와", "인건비", "배관비가현장", "줄줄이붙어")):
        return "hidden_fees_truck"
    if any(k in t for k in ("부가세", "운송비", "안착비", "배관비", "최종총액", "총액으로", "총액계산", "총액비교", "견적서", "본체기계값", "본체값")):
        return "quote_check"
    if any(k in t for k in ("350만원", "550만원", "백만원이상", "돈새는구멍", "돈아껴")):
        return "cost_trap"
    if any(k in t for k in ("네가지기준", "네가지만", "한번에정리", "첫째,", "둘째,", "셋째,", "넷째,", "구독과좋아요")):
        return "checklist_final"
    if any(k in t for k in ("열평에서", "열다섯평")):
        return "narrow_shop_ac" if sec_idx == 4 else "air_closed"
    return None


def _assign_cue_modes(cues: list[dict], sec_idx: int) -> None:
    """자막마다 주제를 붙인다. 새 문장의 앞머리처럼 낱말이 없는 자막은 앞 문장이 아니라
    같은 문장 뒤쪽에서 처음 걸리는 주제를 따른다(근거는 여전히 inherit)."""
    prev_m = None
    for c in cues:
        c["mode"], c["src"] = detect_cue_mode(c["text"], sec_idx, prev_m)
        prev_m = c["mode"]
    ends = (".", "?", "!")
    new_sentence = True
    ahead = None
    for i, c in enumerate(cues):
        if new_sentence:
            ahead = None
            if c["src"] != "keyword":
                for nxt in cues[i:]:
                    if nxt["src"] == "keyword":
                        ahead = nxt["mode"]
                        break
                    if nxt["text"].strip().endswith(ends):
                        break
        if c["src"] == "keyword":
            ahead = None
        elif ahead:
            c["mode"], c["src"] = ahead, "inherit"
        new_sentence = c["text"].strip().endswith(ends)


def _extract_kinetic_payload(cues: list[dict], beat_t0: float) -> dict | None:
    """비트 내 자막에 강조 숫자/핵심 데이터가 있으면 정확한 큐 발화 시각(trig_t)과 함께 반환."""
    rules = [
        (r"350\s*만", "350만 원", "같은 6자(1800mm) 최저가 견적", "#F59E0B", "A업체 본체값 기준"),
        (r"550\s*만", "550만 원+", "사양·열선·외치형 풀옵션 견적", "#EF4444", "최대 200만 원 차이"),
        (r"백만\s*원|100\s*만", "100만 원+", "계약 전 체크로 아끼는 지출", "#14B8A6", "주문제작·옵션 거품 제거"),
        (r"2도\s*에서\s*5도|2도~5도", "2℃ ~ 5℃", "앞문형 미닫이 안정 냉장 온도", "#38BDF8", "전기요금·모터 부하 대폭 절감"),
        (r"850|900\s*밀리|1100\s*밀리", "850mm vs 1100mm", "상가 출입문 폭 vs 본체 앞뒤 깊이", "#EF4444", "사전 실측 안 하면 사다리차 추가비용"),
        (r"6000|6500\s*켈빈", "6500K", "주광색 · 쨍하고 시원한 하얀빛", "#38BDF8", "밀키트 · 샐러드 · 해물 · 젓갈 추천"),
        (r"4000\s*켈빈", "4000K", "주백색 · 맑은 낮 햇살 표준빛", "#14B8A6", "종합 반찬가게 · 나물/김치/조림 최적"),
        (r"2700|3000\s*켈빈", "3000K", "전구색 · 따뜻한 노란 윤기빛", "#F59E0B", "모둠전 · 튀김 · 생선구이 · 족발 추천"),
        (r"30\s*만\s*원\s*에서\s*70|70\s*만", "30~70만 원", "외치형 벽 타공·구리배관 추가비", "#38BDF8", "실외기 자리·소음 민원 사전 확인"),
        (r"15\s*에서\s*20|20\s*센티", "15~20cm↑", "내치형 뒷벽·천장 필수 이격 거리", "#F59E0B", "하단 통풍구 막힘 시 한여름 과열"),
        (r"부가세\s*10|10\s*퍼센트", "부가세 +10%", "운송비 · 안착비 · 배관비 별도 함정", "#EF4444", "반드시 최종 안착 총액으로 비교"),
        (r"7월|8월|폭염", "7·8월 폭염", "한여름 주말 고장 = 반찬 전량 폐기", "#EF4444", "당일·익일 출장 AS망 필수 확인"),
        (r"1년\s*무상", "1년 무상 보증", "콤프레셔(모터) + 출장비 포함 여부", "#14B8A6", "국산 호환 부품 사용 여부 체크"),
    ]
    for idx, c in enumerate(cues):
        txt = c["text"]
        for pat, big, sub, col, pill in rules:
            if re.search(pat, txt):
                return {
                    "big": big,
                    "sub": sub,
                    "color": col,
                    "pill": pill,
                    "trig_t": round(max(0.0, c["t0"] - beat_t0), 3),
                }
    return None


def _pick_data_chart_kind(cues_text: str, mode: str) -> str | None:
    t = cues_text.replace(" ", "")
    if ("350" in t and "550" in t) or "550만원" in t:
        return "bar_price_350_550"
    if any(k in t for k in ("부가세", "운송비", "안착비", "배관비", "최종총액", "총액으로", "총액비교")):
        return "stack_total_cost"
    if any(k in t for k in ("출입문폭", "850", "앞뒤깊이", "1100")):
        return "bar_door_850_1100"
    if mode in ("light_6500", "mealkit_6500k"):
        return "kelvin_6500"
    if mode in ("light_4000", "korean_banchan_4000k", "home_unbox_color"):
        return "kelvin_4000"
    if mode in ("light_3000", "fried_3000k"):
        return "kelvin_3000"
    if mode in ("led_shadow", "showroom_test"):
        return "bar_led_brightness"
    if mode in ("heat_in", "narrow_shop_ac", "summer_humidity"):
        return "gauge_heat_38c"
    if mode in ("air_open", "air_closed", "thermos_lid"):
        return "flow_airflow_vs"
    if mode in ("drain_compare", "floor_break"):
        return "flow_drain_paths"
    if mode in ("summer_as", "local_tech_van", "compressor_warranty"):
        return "gauge_as_downtime"
    if mode in ("checklist_final", "happy_owner_closing", "banchan_shop_open"):
        return "roadmap_4steps"
    if any(k in t for k in ("1200", "1500", "1800", "2100", "2400", "네다섯자", "여덟자")):
        return "bar_sizes_4_8"
    if any(k in t for k in ("2도에서5도", "전기요금", "모터무리")):
        return "temp_stability"
    return None


def _vault_dir() -> Path:
    return C.SOURCE / "real_rig_vault"


def _manifest_path() -> Path:
    return _vault_dir() / "manifest_1to1.json"


def _resolve_real_path(ep: str, entry: dict) -> Path | None:
    """alt_files(회차 폴더의 색보정본·정지 사진) 우선, 없으면 file(source/ 또는 vault 기준)."""
    for pat in entry.get("alt_files") or []:
        rel = pat.replace("{ep}", ep)
        for prefix, base in ((f"episodes/{ep}/work/", C.work_dir(ep)), (f"episodes/{ep}/", C.ep_dir(ep))):
            if rel.startswith(prefix):
                hits = sorted(base.glob(rel[len(prefix):]))
                break
        else:
            hits = sorted(C.ROOT.glob(rel))
        if hits:
            return hits[0]
    fn = str(entry.get("file") or "").replace("{ep}", ep)
    if fn:
        for base in (C.SOURCE, _vault_dir()):
            if (base / fn).is_file():
                return base / fn
    return None


def _allowed_products(ep: str) -> tuple[str, ...]:
    meta = C.read_json(C.ep_dir(ep) / "meta.json", {}) or {}
    cat = str((meta.get("quality_audit") or {}).get("category") or "")
    return PRODUCT_BY_CATEGORY.get(cat, ("common",))


def load_real_manifest(ep: str) -> list[dict]:
    """사람이 검증(verified_by)했고 출처가 허용되며 이 회차 제품과 맞고 파일이 있는 실물만 돌려준다."""
    f = _manifest_path()
    if not f.is_file():
        return []
    products = _allowed_products(ep)
    out = []
    for e in json.loads(f.read_text(encoding="utf-8")):
        if not str(e.get("verified_by") or "").strip():
            continue
        if e.get("provenance") not in ALLOWED_PROVENANCE or e.get("product") not in products:
            continue
        path = _resolve_real_path(ep, e)
        if not path:
            continue
        if any(bad in part.lower() for part in (path.parent.name, path.parent.parent.name) for bad in FORBIDDEN_REAL_DIRS):
            continue
        m = re.search(r"IMG_\d+", path.name)
        out.append(dict(e, path=str(path), src_id=m.group(0) if m else e["id"]))
    return out


def _need_hit(entry: dict, text: str) -> bool:
    t = text.replace(" ", "")
    if any(w.replace(" ", "") in t for w in entry.get("exclude_any") or []):
        return False
    return any(w.replace(" ", "") in t for w in entry.get("need_any") or [])


def pick_real_asset(
    mode: str,
    mode_src: str,
    cue_texts: list[str],
    beat_dur: float,
    manifest: list[dict],
    global_uses: dict,
) -> dict | None:
    """대사에 낱말이 직접 나온 컷(cue_texts = 낱말이 걸린 자막)에만 실물을 고른다. 영상이 우선."""
    if mode_src != "keyword":
        return None
    order = sorted(manifest, key=lambda x: (0 if x.get("kind") == "clip" else 1, global_uses.get("real:" + x["src_id"], 0)))
    for e in order:
        if mode not in (e.get("modes") or []):
            continue
        if not any(_need_hit(e, t) for t in cue_texts):
            continue
        if e.get("kind") == "clip" and float(e["out_sec"]) - float(e["in_sec"]) < beat_dur - 1e-3:
            continue
        if global_uses.get("real:" + e["src_id"], 0) >= MAX_REAL_SOURCE_USES:
            continue
        return e
    return None


def validate_plan_real_assets(plan: dict, manifest: list[dict]) -> list[str]:
    """계획의 실물 컷을 다시 확인해 어긴 점을 문장으로 돌려준다."""
    by_id = {e["id"]: e for e in manifest}
    errs = []
    for b in plan.get("beats") or []:
        if b.get("format") not in ("real_clip", "real_photo"):
            continue
        where = f"섹션 {plan.get('sec_idx', 0) + 1} 컷 {b.get('idx')}"
        e = by_id.get(b.get("real_id"))
        if not e:
            errs.append(f"{where}: 화이트리스트에 없는 실물({b.get('real_id')})입니다.")
            continue
        if not str(e.get("verified_by") or "").strip():
            errs.append(f"{where}: 검증자가 비어 있는 실물입니다.")
        if e.get("provenance") not in ALLOWED_PROVENANCE:
            errs.append(f"{where}: 허용하지 않는 출처({e.get('provenance')})입니다.")
        if b.get("mode_src") != "keyword" or b.get("mode") not in (e.get("modes") or []):
            errs.append(f"{where}: 대사 주제와 실물 주제가 맞지 않습니다.")
        if not any(_need_hit(e, t) for t in b.get("keyword_cues") or []):
            errs.append(f"{where}: 대사에 실물을 가리키는 낱말이 없습니다.")
        if (b.get("format") == "real_clip") != (e.get("kind") == "clip"):
            errs.append(f"{where}: 실물 종류와 컷 포맷이 다릅니다.")
        if e.get("kind") == "clip" and float(e["out_sec"]) - float(e["in_sec"]) < float(b["dur"]) - 1e-3:
            errs.append(f"{where}: 실촬영 구간이 컷보다 짧습니다.")
        if not Path(e.get("path") or "").is_file():
            errs.append(f"{where}: 실물 파일이 없습니다.")
    return errs


def assert_no_banned_formats(plan: dict) -> None:
    """허용 8종 밖의 포맷(폐지한 사진 B-roll·매크로 확대 포함)이 있으면 렌더 전에 멈춘다."""
    bad = [(b.get("idx"), b.get("format")) for b in plan.get("beats") or []
           if b.get("format") not in ALLOWED_FORMATS or b.get("stock_img")]
    if bad:
        raise ValueError(f"섹션 {plan.get('sec_idx', 0) + 1}: 금지된 화면 포맷이 있습니다 {bad}")


def _img_key(mode: str, fn: str) -> str:
    """내치형·외치형은 한 그림의 반쪽씩을 쓰므로 사용 횟수를 반쪽 단위로 센다."""
    if mode in ("heat_in", "heat_out"):
        return f"img:{fn}#{mode[5:]}"
    return "img:" + fn


def _motion_candidates(mode: str, text: str) -> tuple[list[str], list[str]]:
    """(자막 낱말이 직접 가리키는 도해, 주제 기본 도해)."""
    t = text.replace(" ", "")
    direct = [kind for words, kind in MOTION_CUE_RULES if any(w in t for w in words)]
    return direct, [k for k in MOTION_BY_MODE.get(mode, []) if k not in direct]


def _kelvin_panel_times(b_cues: list[dict], cue_offsets: list[float]) -> dict:
    """색온도 패널의 등장 시각: 둘째 문장에서 추천 칩, 문장이 3개 이상이면 마지막 문장에서 끝 카드."""
    starts = [0] + [i for i in range(1, len(b_cues)) if b_cues[i - 1]["text"].strip().endswith((".", "?", "!"))]
    return {
        "t_rec": cue_offsets[starts[1]] if len(starts) >= 2 else 0.9,
        "t_note": cue_offsets[starts[-1]] if len(starts) >= 3 else None,
    }


def build_section_plan(
    ep: str,
    sec_idx: int,
    sec_start: float,
    seg_dur: float,
    all_cues: list[dict],
    global_uses: dict | None = None,
    total_dur: float | None = None,
    manifest: list[dict] | None = None,
) -> dict:
    """0ms 자막 스냅 + 전체 영상 기준 에셋 상한 플랜. 대사와 관련 있는 화면만 고른다."""
    if global_uses is None:
        global_uses = {}
    if manifest is None:
        manifest = load_real_manifest(ep)
    if total_dur is None:
        total_dur = max([c["t1"] for c in all_cues] + [sec_start + seg_dur])
    sec_end = sec_start + seg_dur
    cues = []
    for c in all_cues:
        mid = 0.5 * (c["t0"] + c["t1"])
        if sec_start - 0.12 <= mid <= sec_end + 0.12:
            lt0 = max(0.0, c["t0"] - sec_start)
            lt1 = min(seg_dur, c["t1"] - sec_start)
            if lt1 > lt0 + 0.05:
                cues.append({"t0": lt0, "t1": lt1, "text": c["text"]})

    if not cues:
        cues = [{"t0": 0.0, "t1": seg_dur, "text": ""}]

    _assign_cue_modes(cues, sec_idx)
    for c in cues:
        c["kfam"] = KELVIN_FAMILY.get(c["mode"])

    # 자막 큐 경계에 맞춰 1.5~3.2초 단위 비트로 쪼개기 (주제/문장종결/핵심숫자/번호/챕터 전환 시 즉시 컷!)
    beats_raw = []
    cur = [cues[0]]
    for c in cues[1:]:
        cur_dur = cur[-1]["t1"] - cur[0]["t0"]
        prev_txt = cur[-1]["text"].strip()
        sent_ended = prev_txt.endswith((".", "?", "!"))
        is_ordinal = any(c["text"].strip().startswith(p) for p in ("첫째", "둘째", "셋째", "넷째"))
        mode_changed = (c["mode"] != cur[0]["mode"])
        has_big_num = _extract_kinetic_payload([c], c["t0"]) is not None
        # 챕터 첫 비트(beats_raw 비어있고 CHAPTER_CARDS 섹션)는 최대 2.1초 이내로 깔끔하게 끊기!
        if not beats_raw and sec_idx in CHAPTER_CARDS and cur_dur >= 1.35:
            beats_raw.append(cur)
            cur = [c]
        elif c["kfam"] != cur[-1]["kfam"]:
            beats_raw.append(cur)
            cur = [c]
        elif c["kfam"]:
            cur.append(c)  # 같은 색온도 구간은 한 컷
        elif is_ordinal and cur_dur >= 0.7:
            beats_raw.append(cur)
            cur = [c]
        elif mode_changed and cur_dur >= 0.7:
            beats_raw.append(cur)
            cur = [c]
        elif has_big_num and cur_dur >= 1.0:
            beats_raw.append(cur)
            cur = [c]
        elif sent_ended and cur_dur >= 1.5:
            beats_raw.append(cur)
            cur = [c]
        elif cur_dur >= 2.45:
            beats_raw.append(cur)
            cur = [c]
        else:
            cur.append(c)
    if cur:
        if beats_raw and (cur[-1]["t1"] - cur[0]["t0"]) < 1.25 and cur[0]["mode"] == beats_raw[-1][0]["mode"]:
            beats_raw[-1].extend(cur)
        else:
            beats_raw.append(cur)

    # 1.2초가 안 되는 색온도 컷은 앞 컷이 같은 색온도일 때만 합친다
    n = 1
    while n < len(beats_raw):
        end = beats_raw[n + 1][0]["t0"] if n + 1 < len(beats_raw) else seg_dur
        fam = beats_raw[n][0]["kfam"]
        if fam and end - beats_raw[n][0]["t0"] < 1.2 and beats_raw[n - 1][-1]["kfam"] == fam:
            beats_raw[n - 1].extend(beats_raw.pop(n))
        else:
            n += 1

    # 정확한 0ms 경계 타임스탬프 (beat[i].t0 == 첫 자막 큐의 t0!)
    beat_objs = []
    for i, b_cues in enumerate(beats_raw):
        t0 = 0.0 if i == 0 else b_cues[0]["t0"]
        t1 = seg_dur if i == len(beats_raw) - 1 else beats_raw[i + 1][0]["t0"]
        if t1 <= t0 + 0.1:
            continue
        cue_offsets = [round(max(0.0, c["t0"] - t0), 3) for c in b_cues]
        # 첫 큐가 '첫째/둘째/셋째/넷째/대표님' 등 짧은 도입어면 다음 큐의 모드를 우선 채택!
        if len(b_cues) > 1 and len(b_cues[0]["text"].strip()) <= 5:
            beat_mode = b_cues[1]["mode"]
        else:
            # 비트 내 새 주제 큐가 있으면 그 모드를 채택 (자막과 그래픽 100% 일치!)
            beat_mode = b_cues[-1]["mode"] if (len(b_cues) > 1 and b_cues[-1]["mode"] != b_cues[0]["mode"]) else b_cues[0]["mode"]
        same = [c for c in b_cues if c["mode"] == beat_mode]
        mode_src = "keyword" if any(c["src"] == "keyword" for c in same) else (same[0]["src"] if same else "inherit")
        kfam = b_cues[0]["kfam"]
        if kfam:
            beat_mode, mode_src = KELVIN_BLOCK_MODE[kfam], "keyword"
        beat_objs.append({
            "idx": len(beat_objs),
            "t0": round(t0, 3),
            "t1": round(t1, 3),
            "dur": round(t1 - t0, 3),
            "mode": beat_mode,
            "mode_src": mode_src,
            "keyword_cues": [c["text"] for c in b_cues if c["src"] == "keyword"],
            "cues": [c["text"] for c in b_cues],
            "cue_offsets": cue_offsets,
            "_raw_cues": b_cues,
        })
        if kfam:
            beat_objs[-1]["kfam"] = kfam
            beat_objs[-1]["kblk_kind"] = KELVIN_BLOCK_KIND[kfam]
            if kfam != "trio":
                beat_objs[-1]["kp"] = _kelvin_panel_times(b_cues, cue_offsets)

    last_fmt = None
    fmt_use_count: dict[str, int] = {}
    sec_real = 0.0
    out_beats: list[dict] = []

    def _can_use(key: str, cap: int = MAX_ASSET_USES) -> bool:
        return global_uses.get(key, 0) < cap

    def _mark_use(key: str) -> None:
        global_uses[key] = global_uses.get(key, 0) + 1

    def _pick_avail_mode_img(mode_name: str) -> tuple[str, str] | None:
        """현재 주제 또는 같은 주제군 일러스트 중 상한이 남은 것."""
        for cand_m in [mode_name] + TOPIC_GROUP.get(mode_name, []):
            sp = DIAGRAM_SPECS.get(cand_m)
            if sp and _can_use(_img_key(cand_m, sp[0])):
                return cand_m, sp[0]
        return None

    def _split_title(mode_name: str) -> str:
        return DIAGRAM_SPECS.get(mode_name, DIAGRAM_SPECS["checklist_final"])[1].split("·")[0].strip()

    def _merge_into(prev: dict, b: dict) -> None:
        """컷을 새로 만들지 않고 앞 컷 화면을 이어 간다(요소 모션은 다음 큐에 맞춰 계속)."""
        shift = b["t0"] - prev["t0"]
        prev["cue_offsets"] = prev["cue_offsets"] + [round(shift + o, 3) for o in b["cue_offsets"]]
        prev["cues"] = prev["cues"] + b["cues"]
        prev["keyword_cues"] = prev["keyword_cues"] + b["keyword_cues"]
        prev["t1"] = b["t1"]
        prev["dur"] = round(prev["t1"] - prev["t0"], 3)

    for i, b in enumerate(beat_objs):
        mode = b["mode"]
        raw_cues = b.pop("_raw_cues")
        joined_txt = " ".join(b["cues"])
        kin = _extract_kinetic_payload(raw_cues, b["t0"])
        chart_kind = _pick_data_chart_kind(joined_txt, mode)
        avail_diag = _pick_avail_mode_img(mode)
        prev = out_beats[-1] if out_beats else None

        # - 텍스트 포함 그래픽(차트·숫자·분할카드·챕터)은 최대 1회
        # - 일러스트·모션 도해는 최대 3회, 실물 원본은 최대 2회
        kin_key = ("kin:" + kin["big"]) if kin else None
        can_kin = bool(kin and _can_use(kin_key, 1))
        # 차트도 낱말이 직접 나온 컷에만 (직전 주제를 물려받은 컷에는 넣지 않음)
        can_chart = bool(chart_kind and b["mode_src"] == "keyword" and _can_use("chart:" + chart_kind, 1))
        fmt = None
        real = None
        motion = None

        # 1) 섹션 첫 컷: 주요 챕터는 챕터 전환 카드
        if i == 0 and sec_idx in CHAPTER_CARDS:
            fmt = "chapter_wipe"
            cc = CHAPTER_CARDS[sec_idx]
            b["chapter_tag"] = cc[0]
            b["chapter_title"] = cc[1]
            b["accent"] = cc[2]
        # 2) 인트로 첫 컷: 반찬가게 오픈 전용 일러스트
        elif i == 0 and sec_idx == 0 and avail_diag:
            fmt = "diagram"
        # 색온도 구간: 같은 패널(비교 컷) 하나로 고정
        elif b.get("kblk_kind") and _can_use("motion:" + b["kblk_kind"], MAX_MOTION_USES):
            fmt = "motion_diagram"
            motion = b["kblk_kind"]
        # 3) 차트 데이터 (1회)
        elif can_chart and last_fmt != "data_chart":
            fmt = "data_chart"
            b["chart_kind"] = chart_kind
        # 4) 강조 숫자 (1회)
        elif can_kin and last_fmt not in ("kinetic_num", "chapter_wipe"):
            fmt = "kinetic_num"
            b["kinetic"] = kin
        else:
            # 5) 이 컷 주제와 직접 관련된 후보만: 실촬영 → 실물 사진 → 모션 도해 → 도해 → 분할
            real = pick_real_asset(mode, b["mode_src"], b["keyword_cues"], b["dur"], manifest, global_uses)
            if real and real["kind"] == "clip":
                over = (sec_real + b["dur"] > REAL_CLIP_MAX_RATIO["section"] * seg_dur
                        or global_uses.get("_real_sec", 0.0) + b["dur"] > REAL_CLIP_MAX_RATIO["total"] * total_dur)
                if over or last_fmt == "real_clip":
                    real = pick_real_asset(mode, b["mode_src"], b["keyword_cues"], b["dur"],
                                           [e for e in manifest if e["kind"] != "clip"], global_uses)
            if real and real["kind"] != "clip" and last_fmt == "real_photo":
                real = None
            if real:
                fmt = "real_clip" if real["kind"] == "clip" else "real_photo"
            else:
                direct, by_mode = _motion_candidates(mode, joined_txt)
                direct = [k for k in direct if _can_use("motion:" + k, MAX_MOTION_USES)]
                by_mode = [k for k in by_mode if _can_use("motion:" + k, MAX_MOTION_USES)]
                motions = direct + sorted(by_mode, key=lambda k: global_uses.get("motion:" + k, 0))
                can_split = bool(avail_diag and _can_use("split:" + _split_title(avail_diag[0]), 1))
                cands = []
                if motions:
                    cands.append("motion_diagram")
                if avail_diag:
                    cands.append("diagram")
                if can_split:
                    cands.append("split_vs")
                valid = [c for c in cands if c != last_fmt]
                if direct and "motion_diagram" in valid:
                    fmt = "motion_diagram"
                elif valid:
                    fmt = min(valid, key=lambda c: (fmt_use_count.get(c, 0), cands.index(c)))
                if not fmt:
                    related = bool(prev) and (prev.get("topic") == mode or prev.get("topic") in TOPIC_GROUP.get(mode, []))
                    mergeable = bool(prev) and prev["format"] not in TEXT_GRAPHIC_FORMATS + ("real_clip",) and (
                        prev["format"] != "real_photo" or prev.get("topic") == mode)
                    if cands and not (mergeable and related):
                        # 같은 포맷이 이어지더라도 대사에 맞는 화면이 먼저다
                        fmt = cands[0]
                    elif mergeable:
                        _merge_into(prev, b)
                        continue
                    elif MOTION_BY_MODE.get(mode):
                        # 앞 컷이 글자 그래픽·실촬영이면 그 주제의 모션 도해를 새로 연다
                        fmt, motions = "motion_diagram", MOTION_BY_MODE[mode]
                    elif prev and prev["format"] != "real_clip":
                        _merge_into(prev, b)
                        continue
                    else:
                        fmt, motions = "motion_diagram", ["checklist_cards"]
                if fmt == "motion_diagram":
                    motion = motions[0]

        fmt_use_count[fmt] = fmt_use_count.get(fmt, 0) + 1
        b["topic"] = mode

        # 선택된 포맷에 맞춰 실제 에셋 확정 + 전역 카운터 차감
        if fmt in ("diagram", "split_vs") and avail_diag:
            mode, img_fn = avail_diag
            b["mode"] = mode
            _mark_use(_img_key(mode, img_fn))
            if fmt == "split_vs":
                _mark_use("split:" + _split_title(mode))
        elif fmt == "data_chart":
            _mark_use("chart:" + b["chart_kind"])
        elif fmt == "kinetic_num":
            _mark_use(kin_key)
        elif fmt == "motion_diagram":
            b["motion_kind"] = motion
            b["motion_title"] = MOTION_TITLES[motion]
            _mark_use("motion:" + motion)
        elif fmt in ("real_clip", "real_photo"):
            b["real_id"] = real["id"]
            b["real_src"] = real["src_id"]
            b["real_path"] = real["path"]
            b["real_label"] = real["label"]
            b["real_provenance"] = real["provenance"]
            _mark_use("real:" + real["src_id"])
            if fmt == "real_clip":
                b["real_in"] = float(real["in_sec"])
                sec_real += b["dur"]
                global_uses["_real_sec"] = global_uses.get("_real_sec", 0.0) + b["dur"]
            else:
                b["real_fit"] = real.get("fit") or "cover"

        b["format"] = fmt
        spec = DIAGRAM_SPECS.get(mode, DIAGRAM_SPECS["checklist_final"])
        b["img"] = spec[0]
        b["label"] = spec[1]
        if "accent" not in b:
            b["accent"] = spec[2]

        if fmt == "split_vs":
            b["split_title"] = _split_title(mode)
            bullets = SPLIT_BULLETS.get(mode, SPLIT_BULLETS["checklist_final"])
            b["split_items"] = [
                {"t": round(k * 0.24, 3), "txt": bullets[k]}
                for k in range(min(2, len(bullets)))
            ]

        out_beats.append(b)
        last_fmt = fmt

    for n, b in enumerate(out_beats):
        b["idx"] = n
    beat_objs = out_beats

    return {
        "ep": ep,
        "sec_idx": sec_idx,
        "sec_start": round(sec_start, 3),
        "seg_dur": round(seg_dur, 3),
        "beats": beat_objs,
    }


def _data_uri(p: Path) -> str:
    ext = "jpeg" if p.suffix.lower() in (".jpg", ".jpeg") else "png"
    return f"data:image/{ext};base64," + base64.b64encode(p.read_bytes()).decode("ascii")


def _build_section_hf_html(
    comp_id: str,
    hf_beats: list[dict],
    explain_dir: Path,
    showcase_dir: Path | None = None,
) -> str:
    """섹션 전체를 100% 순수 30fps HyperFrames HTML5 Canvas 컴포지션으로 일괄 컴파일한다 (0.000s 싱크 오차)."""
    img_map = {}
    for b in hf_beats:
        if b["format"] in ("diagram", "split_vs"):
            fn = b["img"]
            if fn not in img_map and (explain_dir / fn).exists():
                img_map[fn] = _data_uri(explain_dir / fn)
        elif b["format"] == "showcase_hero" and showcase_dir:
            for k in ("hero_img", "prop_img"):
                fn = b.get(k, "")
                if fn and fn not in img_map and (showcase_dir / fn).exists():
                    img_map[fn] = _data_uri(showcase_dir / fn)
        elif b["format"] == "motion_diagram" and showcase_dir:
            for fn in MOTION_ASSETS.get(b.get("motion_kind", ""), ()):
                if fn not in img_map and (showcase_dir / fn).is_file():
                    img_map[fn] = _data_uri(showcase_dir / fn)
        elif b["format"] == "real_photo":
            key = "real:" + b["real_id"]
            if key not in img_map:
                img_map[key] = _data_uri(Path(b["real_path"]))

    packed = []
    cur = 0.0
    for b in hf_beats:
        d = float(b["dur"])
        entry = {
            "beat_idx": b["idx"],
            "format": b["format"],
            "mode": b["mode"],
            "img": b.get("img", ""),
            "hero_img": b.get("hero_img", ""),
            "prop_img": b.get("prop_img", ""),
            "hero_tags": b.get("hero_tags", []),
            "motion_kind": b.get("motion_kind", ""),
            "motion_title": b.get("motion_title", ""),
            "kp": b.get("kp"),
            "real_id": b.get("real_id", ""),
            "real_label": b.get("real_label", ""),
            "real_fit": b.get("real_fit", ""),
            "label": b.get("label", ""),
            "accent": b.get("accent", "#0D9488"),
            "chapter_tag": b.get("chapter_tag", ""),
            "chapter_title": b.get("chapter_title", ""),
            "kinetic": b.get("kinetic"),
            "chart_kind": b.get("chart_kind", ""),
            "split_title": b.get("split_title", ""),
            "split_items": b.get("split_items", []),
            "quote_tag": b.get("quote_tag", ""),
            "quote_main": b.get("quote_main", ""),
            "quote_sub": b.get("quote_sub", ""),
            "cue_offsets": b.get("cue_offsets", [0.0]),
            "t0": round(cur, 4),
            "t1": round(cur + d, 4),
            "dur": round(d, 4),
        }
        packed.append(entry)
        cur += d
    total_dur = max(0.5, round(cur, 4))

    motion_js = MOTION_JS
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<style>
@font-face {{ font-family:'PT'; font-weight:800; src:url('assets/Pretendard-ExtraBold.otf'); }}
@font-face {{ font-family:'PT'; font-weight:900; src:url('assets/Pretendard-Black.otf'); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1920px; height:1080px; overflow:hidden; background:#FAF7F0; }}
canvas {{ display:block; width:1920px; height:1080px; }}
</style>
</head>
<body>
<div id="root" data-composition-id="{comp_id}" data-start="0" data-duration="{total_dur:.4f}" data-width="1920" data-height="1080">
  <canvas id="c" width="1920" height="1080"></canvas>
</div>
<script src="assets/gsap.min.js"></script>
<script>
const COMP_ID = {json.dumps(comp_id)};
const DUR = {total_dur:.4f};
const BEATS = {json.dumps(packed, ensure_ascii=False)};
const IMG_SRC = {json.dumps(img_map)};

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
const W = 1920, H = 1080;

const IMGS = {{}};
const loadPromises = Object.keys(IMG_SRC).map(k => new Promise(res => {{
  const im = new Image();
  im.onload = () => {{ IMGS[k] = im; res(); }};
  im.onerror = () => res();
  im.src = IMG_SRC[k];
}}));

function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}
function easeOutCubic(x) {{ return 1 - Math.pow(1 - clamp(x, 0, 1), 3); }}

function bezier(p0, p1, p2, p3, t) {{
  const u = 1 - t;
  return {{
    x: u*u*u*p0.x + 3*u*u*t*p1.x + 3*u*t*t*p2.x + t*t*t*p3.x,
    y: u*u*u*p0.y + 3*u*u*t*p1.y + 3*u*t*t*p2.y + t*t*t*p3.y
  }};
}}
function bezierTangent(p0, p1, p2, p3, t) {{
  const u = 1 - t;
  const dx = 3*u*u*(p1.x-p0.x) + 6*u*t*(p2.x-p1.x) + 3*t*t*(p3.x-p2.x);
  const dy = 3*u*u*(p1.y-p0.y) + 6*u*t*(p2.y-p1.y) + 3*t*t*(p3.y-p2.y);
  return Math.atan2(dy, dx);
}}

function drawGridBg(bg, lineCol) {{
  ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = lineCol; ctx.lineWidth = 1;
  for (let x = 0; x < W; x += 80) {{ ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }}
  for (let y = 0; y < H; y += 80) {{ ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }}
}}

const DIAGRAM_FIT = {DIAGRAM_FIT};

// 실물 사진: 컷 내내 같은 크기·같은 위치 (cover = 화면 채우기, contain = 누끼 전체 보이기)
function drawCoverStatic(im, fit) {{
  if (!im || !im.naturalWidth) return;
  const iw = im.naturalWidth, ih = im.naturalHeight;
  const k = (fit === 'contain') ? Math.min(1500 / iw, 800 / ih) : Math.max(W / iw, H / ih);
  const dw = iw * k, dh = ih * k;
  ctx.drawImage(im, (W - dw)/2, (H - dh)/2, dw, dh);
}}

function drawChevron(x, y, ang, size, color, alpha) {{
  ctx.save(); ctx.translate(x, y); ctx.rotate(ang); ctx.globalAlpha = alpha;
  ctx.strokeStyle = color; ctx.lineWidth = 6.0; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  ctx.beginPath(); ctx.moveTo(-size*0.75, -size*0.68); ctx.lineTo(size*0.48, 0); ctx.lineTo(-size*0.75, size*0.68); ctx.stroke();
  ctx.restore();
}}

function drawGlowingDot(x, y, r, color, alpha) {{
  ctx.save(); ctx.globalAlpha = alpha;
  const g = ctx.createRadialGradient(x, y, 0, x, y, r*2.4);
  g.addColorStop(0, color); g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r*2.4, 0, Math.PI*2); ctx.fill();
  ctx.restore();
}}

function drawHandCircle(cx, cy, rx, ry, progress, color, lw=7.5) {{
  if (progress <= 0) return;
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.lineCap = 'round'; ctx.globalAlpha = 0.90;
  ctx.beginPath();
  const steps = Math.max(4, Math.floor(80 * clamp(progress, 0, 1)));
  for (let i = 0; i <= steps; i++) {{
    const u = i / 80, a = -Math.PI*0.65 + u*Math.PI*2.12;
    const w = 1 + 0.032*Math.sin(a*3) + 0.018*Math.cos(a*5);
    const x = cx + Math.cos(a)*rx*w, y = cy + Math.sin(a)*ry*w;
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  }}
  ctx.stroke(); ctx.restore();
}}

function drawPulseRing(cx, cy, baseR, lt, color) {{
  for (let k = 0; k < 2; k++) {{
    const u = (lt * 0.9 + k * 0.5) % 1.0;
    ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = 5*(1-u); ctx.globalAlpha = (1-u)*0.75;
    ctx.beginPath(); ctx.arc(cx, cy, baseR + u*65, 0, Math.PI*2); ctx.stroke(); ctx.restore();
  }}
}}

function drawCheckBadge(cx, cy, r, sl, color) {{
  if (sl.k <= 0.01) return;
  ctx.save(); ctx.globalAlpha = sl.k; ctx.translate(cx + sl.x, cy + sl.y);
  ctx.fillStyle = color; ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI*2); ctx.fill();
  ctx.strokeStyle = '#FFF'; ctx.lineWidth = 5.5; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  ctx.beginPath(); ctx.moveTo(-r*0.42, 0); ctx.lineTo(-r*0.08, r*0.34); ctx.lineTo(r*0.44, -r*0.32); ctx.stroke();
  ctx.restore();
}}

{motion_js}
// ─────── FORMAT A: BRIGHT EDITORIAL CHAPTER WIPE (밝은 파스텔 민트/크림 챕터 카드) ───────
function renderChapterWipe(b, lt) {{
  drawGridBg('#F0FDF9', 'rgba(13,148,136,0.06)');
  const accent = b.accent || '#0D9488';
  const wp = easeOutCubic(lt / 0.36);
  ctx.save();
  ctx.fillStyle = accent; ctx.globalAlpha = 0.09;
  ctx.fillRect(0, 0, W * wp, H);
  ctx.restore();

  // Clean bright central white card with crisp shadow
  const cardP = easeOutCubic(lt / 0.28);
  ctx.save();
  ctx.globalAlpha = cardP;
  ctx.shadowColor = 'rgba(15,23,42,0.09)'; ctx.shadowBlur = 42; ctx.shadowOffsetY = 14;
  ctx.fillStyle = '#FFFFFF';
  ctx.beginPath(); ctx.roundRect(240, 225, 1440, 520, 36); ctx.fill();
  ctx.restore();
  ctx.strokeStyle = accent; ctx.lineWidth = 5;
  ctx.beginPath(); ctx.roundRect(240, 225, 1440, 520, 36); ctx.stroke();

  const tagS = slideIn(lt, 0, 0.28, 0, 18);
  ctx.save(); ctx.globalAlpha = tagS.k; ctx.translate(W/2 + tagS.x, 345 + tagS.y);
  ctx.fillStyle = accent; ctx.beginPath(); ctx.roundRect(-165, -40, 330, 80, 40); ctx.fill();
  ctx.font = '900 42px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF'; ctx.textAlign = 'center';
  ctx.fillText(b.chapter_tag || 'POINT', 0, 15);
  ctx.restore();

  const titleP = easeOutCubic((lt - 0.10) / 0.32);
  ctx.save(); ctx.globalAlpha = titleP; ctx.translate(W/2, 520 + (1-titleP)*22);
  ctx.font = '900 78px "PT", sans-serif'; ctx.fillStyle = '#0F172A'; ctx.textAlign = 'center';
  ctx.fillText(b.chapter_title || '', 0, 18);
  ctx.fillStyle = accent;
  const barW = 480 * easeOutCubic((lt - 0.22) / 0.38);
  ctx.fillRect(-barW/2, 66, barW, 10);
  ctx.restore(); ctx.textAlign = 'left';
}}

// ─────── FORMAT B: BRIGHT KINETIC NUMBER COUNTER (밝은 스카이화이트 그리드 + 고대비 대형 숫자) ───────
function renderKineticNum(b, lt) {{
  drawGridBg('#F0F9FF', 'rgba(2,132,199,0.055)');
  const kin = b.kinetic || {{ big: b.label, sub: '', color: '#0D9488', pill: '', trig_t: 0 }};
  // 밝은 배경에서 가독성 최상으로 보이는 딥 포인트 컬러 보정
  const rawCol = kin.color || '#0D9488';
  const col = (rawCol === '#38BDF8') ? '#0284C7' : ((rawCol === '#F59E0B') ? '#D97706' : ((rawCol === '#EF4444') ? '#DC2626' : '#0D9488'));
  const trig = Math.max(0, kin.trig_t || 0);
  const klt = Math.max(0, lt - trig * 0.7);

  // Soft pastel radial halo
  const rg = ctx.createRadialGradient(W/2, H/2, 40, W/2, H/2, 720);
  rg.addColorStop(0, col + '1A'); rg.addColorStop(1, 'rgba(248,250,252,0)');
  ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);

  ctx.textAlign = 'center';
  ctx.font = '800 44px "PT", sans-serif'; ctx.fillStyle = '#475569';
  ctx.fillText(kin.sub || '', W/2, 295);

  const bigS = slideIn(klt, 0, 0.28, 0, 28);
  ctx.save(); ctx.globalAlpha = bigS.k; ctx.translate(W/2 + bigS.x, 505 + bigS.y);
  const bigStr = kin.big || '';
  const fsz = bigStr.length > 9 ? 130 : (bigStr.length > 6 ? 164 : 202);
  ctx.font = `900 ${{fsz}}px "PT", sans-serif`; ctx.fillStyle = col;
  // 첫 숫자 덩어리 카운트업 (기간 표기 "7·8월" 같은 문구는 그대로)
  let shown = bigStr;
  const num = /\\d+/.exec(bigStr);
  if (num && bigStr.charAt(num.index + num[0].length) !== '·') {{
    const v = Number(num[0]);
    shown = bigStr.slice(0, num.index) + countUp(0.6 * v, v, easeOutCubic(klt / 0.5)) + bigStr.slice(num.index + num[0].length);
  }}
  ctx.fillText(shown, 0, 40);
  ctx.restore();

  const bw = 600 * easeOutCubic(klt / 0.42);
  ctx.fillStyle = col; ctx.fillRect(W/2 - bw/2, 610, bw, 10);

  if (kin.pill) {{
    const pillS = slideIn(klt, 0.16, 0.28, 0, 18);
    ctx.save(); ctx.globalAlpha = pillS.k; ctx.translate(W/2 + pillS.x, 715 + pillS.y);
    ctx.shadowColor = 'rgba(15,23,42,0.08)'; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8;
    ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.roundRect(-380, -42, 760, 84, 42); ctx.fill();
    ctx.shadowBlur = 0; ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.stroke();
    ctx.font = '800 38px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText(kin.pill, 0, 14);
    ctx.restore();
  }}
  ctx.textAlign = 'left';
}}

// ─────── FORMAT C: BRIGHT VOX-STYLE EDITORIAL DATA CHARTS (밝은 화이트·크림 데이터 차트) ───────
function renderDataChart(b, lt) {{
  drawGridBg('#FAF7F0', 'rgba(15,23,42,0.045)');
  const ck = b.chart_kind || 'bar_price_350_550';
  const c2 = (b.cue_offsets && b.cue_offsets.length > 1) ? b.cue_offsets[1] : 0.35;
  // Clean bright white chart canvas panel
  ctx.save();
  ctx.shadowColor = 'rgba(15,23,42,0.07)'; ctx.shadowBlur = 36; ctx.shadowOffsetY = 12;
  ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.roundRect(120, 75, 1680, 825, 32); ctx.fill();
  ctx.restore();
  ctx.strokeStyle = '#E2E8F0'; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.roundRect(120, 75, 1680, 825, 32); ctx.stroke();

  ctx.textAlign = 'center';

  if (ck === 'bar_price_350_550') {{
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('같은 6자(1800mm) 쇼케이스 견적 비교', W/2, 165);
    const baseY = 790;
    const h1 = 310 * easeOutCubic(lt / 0.42);
    const h2 = 490 * easeOutCubic((lt - 0.18) / 0.48);
    ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(340, baseY); ctx.lineTo(1580, baseY); ctx.stroke();

    ctx.fillStyle = '#F59E0B'; ctx.beginPath(); ctx.roundRect(500, baseY-h1, 260, h1, [18,18,0,0]); ctx.fill();
    ctx.font = '900 58px "PT", sans-serif'; ctx.fillStyle = '#D97706'; ctx.fillText('350만 원', 630, baseY-h1-24);
    ctx.font = '800 34px "PT", sans-serif'; ctx.fillStyle = '#475569'; ctx.fillText('기본 본체값', 630, baseY+52);

    ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.roundRect(1160, baseY-h2, 260, h2, [18,18,0,0]); ctx.fill();
    ctx.font = '900 64px "PT", sans-serif'; ctx.fillStyle = '#DC2626'; ctx.fillText('550만 원+', 1290, baseY-h2-24);
    ctx.font = '800 34px "PT", sans-serif'; ctx.fillStyle = '#475569'; ctx.fillText('풀옵션·실외기', 1290, baseY+52);

    const gs = slideIn(lt, Math.min(0.45, c2), 0.28, 0, 18);
    ctx.save(); ctx.globalAlpha = gs.k; ctx.translate(960 + gs.x, 450 + gs.y);
    ctx.fillStyle = '#DC2626'; ctx.beginPath(); ctx.roundRect(-185, -52, 370, 104, 22); ctx.fill();
    ctx.font = '900 46px "PT", sans-serif'; ctx.fillStyle = '#FFF'; ctx.fillText('+200만 원 차이', 0, 16);
    ctx.restore();
  }}
  else if (ck === 'bar_door_850_1100') {{
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('상가 출입문 폭 vs 쇼케이스 앞뒤 깊이', W/2, 175);
    const p1 = easeOutCubic(lt / 0.45);
    const p2 = easeOutCubic((lt - 0.18) / 0.48);
    const w1 = 760 * p1, w2 = 1020 * p2;
    ctx.textAlign = 'left';
    ctx.font = '800 38px "PT", sans-serif'; ctx.fillStyle = '#334155';
    ctx.fillText('상가 출입문 폭', 280, 345);
    ctx.fillStyle = '#0D9488'; ctx.beginPath(); ctx.roundRect(280, 370, w1, 90, 18); ctx.fill();
    if (p1 > 0.42) {{
      ctx.save(); ctx.globalAlpha = easeOutCubic((p1 - 0.42) / 0.45);
      ctx.font = '900 44px "PT", sans-serif'; ctx.fillStyle = '#FFF'; ctx.fillText('850 ~ 900mm', 310, 430);
      ctx.restore();
    }}

    ctx.font = '800 38px "PT", sans-serif'; ctx.fillStyle = '#334155';
    ctx.fillText('쇼케이스 앞뒤 깊이', 280, 555);
    ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.roundRect(280, 580, w2, 90, 18); ctx.fill();
    if (p2 > 0.42) {{
      ctx.save(); ctx.globalAlpha = easeOutCubic((p2 - 0.42) / 0.45);
      ctx.font = '900 44px "PT", sans-serif'; ctx.fillStyle = '#FFF'; ctx.fillText('900 ~ 1100mm (진입 불가!)', 310, 640);
      ctx.restore();
    }}

    ctx.strokeStyle = '#D97706'; ctx.lineWidth = 6; ctx.setLineDash([14,10]);
    ctx.beginPath(); ctx.moveTo(280+760, 315); ctx.lineTo(280+760, 725); ctx.stroke(); ctx.setLineDash([]);
    ctx.textAlign = 'center';
    ctx.font = '800 36px "PT", sans-serif'; ctx.fillStyle = '#B45309';
    ctx.fillText('사전 실측 필수 — 유리 분해·사다리차 비용 예방', W/2, 815);
  }}
  else if (ck.startsWith('kelvin_')) {{
    const kVal = ck.split('_')[1];
    const targetIdx = kVal === '3000' ? 0 : (kVal === '4000' ? 1 : 2);
    ctx.font = '900 52px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('반찬 쇼케이스 조명 색온도 스펙트럼', W/2, 185);

    const barX = 260, barY = 425, barW = 1400, barH = 84;
    const g = ctx.createLinearGradient(barX, 0, barX + barW, 0);
    g.addColorStop(0, '#F59E0B'); g.addColorStop(0.5, '#FEF3C7'); g.addColorStop(1, '#38BDF8');
    ctx.fillStyle = g; ctx.beginPath(); ctx.roundRect(barX, barY, barW, barH, 42); ctx.fill();
    ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 3; ctx.stroke();

    const labels = [
      {{ x: barX + 190, k: '3000K 전구색', desc: '튀김·전·구이 윤기', col: '#D97706' }},
      {{ x: barX + barW/2, k: '4000K 주백색 (표준)', desc: '나물·김치·종합반찬', col: '#0D9488' }},
      {{ x: barX + barW - 190, k: '6500K 주광색', desc: '밀키트·샐러드·해물', col: '#0284C7' }},
    ];
    const sel = labels[targetIdx];
    const ss = slideIn(lt, 0, 0.28, 0, -22);
    ctx.save(); ctx.globalAlpha = ss.k; ctx.translate(sel.x + ss.x, barY - 36 + ss.y);
    ctx.fillStyle = sel.col; ctx.beginPath(); ctx.moveTo(0, 34); ctx.lineTo(-26, -14); ctx.lineTo(26, -14); ctx.closePath(); ctx.fill();
    ctx.restore();

    for (let i = 0; i < 3; i++) {{
      const lb = labels[i], active = (i === targetIdx);
      ctx.save(); ctx.globalAlpha = active ? 1.0 : 0.38;
      ctx.font = active ? '900 46px "PT", sans-serif' : '800 34px "PT", sans-serif';
      ctx.fillStyle = active ? lb.col : '#64748B';
      ctx.fillText(lb.k, lb.x, barY + 172);
      ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
      ctx.fillText(lb.desc, lb.x, barY + 228);
      ctx.restore();
    }}
  }}
  else if (ck === 'stack_total_cost') {{
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('본체 350만 원에 현장에서 붙는 숨은 추가비용', W/2, 170);
    const items = [
      {{ lbl: '본체값', amt: '350만', w: 500, col: '#0284C7', t: 0.0 }},
      {{ lbl: '부가세 10%', amt: '+35만', w: 230, col: '#F59E0B', t: 0.22 }},
      {{ lbl: '운송·안착', amt: '+25만', w: 230, col: '#F97316', t: 0.44 }},
      {{ lbl: '배관비', amt: '+50만', w: 260, col: '#EF4444', t: 0.66 }},
    ];
    let curX = 350;
    for (const it of items) {{
      const p = easeOutCubic((lt - it.t) / 0.34);
      const ww = it.w * p;
      if (ww > 2) {{
        ctx.fillStyle = it.col;
        ctx.beginPath(); ctx.roundRect(curX, 375, ww - 10, 175, 18); ctx.fill();
        if (p > 0.55) {{
          ctx.font = '800 30px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF';
          ctx.fillText(it.lbl, curX + ww/2 - 5, 445);
          ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF';
          ctx.fillText(it.amt, curX + ww/2 - 5, 505);
        }}
      }}
      curX += it.w;
    }}
    const bs = slideIn(lt, 0.78, 0.28, 0, 18);
    const pillTxt = '실제 최종 안착 총액 460만 원 (+110만 원 역전!)';
    ctx.font = '900 40px "PT", sans-serif';
    const pw = Math.max(880, ctx.measureText(pillTxt).width + 110);
    ctx.save(); ctx.globalAlpha = bs.k; ctx.translate(W/2 + bs.x, 695 + bs.y);
    ctx.fillStyle = '#DC2626'; ctx.beginPath(); ctx.roundRect(-pw/2, -52, pw, 104, 22); ctx.fill();
    ctx.fillStyle = '#FFF';
    ctx.fillText(pillTxt, 0, 15);
    ctx.restore();
  }}
  else if (ck === 'gauge_heat_38c') {{
    // 1) 반원형 실시간 온도계 게이지 (22℃ -> 38℃) + 상승 열기 화살표!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('내치형 실내 발열 · 한여름 매장 온도 상승', W/2, 165);
    const cx = 660, cy = 620, R = 240;
    const p = easeOutCubic(lt / 0.75);
    // Background arc
    ctx.lineWidth = 42; ctx.lineCap = 'round';
    ctx.strokeStyle = '#E2E8F0';
    ctx.beginPath(); ctx.arc(cx, cy, R, Math.PI, 0); ctx.stroke();
    // Active red arc
    const g = ctx.createLinearGradient(cx-R, cy, cx+R, cy);
    g.addColorStop(0, '#0D9488'); g.addColorStop(0.5, '#F59E0B'); g.addColorStop(1, '#DC2626');
    ctx.strokeStyle = g;
    ctx.beginPath(); ctx.arc(cx, cy, R, Math.PI, Math.PI + Math.PI * (0.2 + 0.75 * p)); ctx.stroke();
    const deg = Math.round(22 + 16 * p);
    ctx.font = '900 104px "PT", sans-serif'; ctx.fillStyle = '#DC2626';
    ctx.fillText(deg + '℃', cx, cy - 35);
    ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#475569';
    ctx.fillText('매장 실내 체감 온도', cx, cy + 32);

    // Right: animated rising red heat arrows + impact bar
    for (let c = 0; c < 3; c++) {{
      for (let k = 0; k < 3; k++) {{
        const u = (lt * 0.9 + k/3 + c*0.18) % 1.0, fade = Math.sin(u * Math.PI);
        drawChevron(1160 + c*140, 680 - u*320, -Math.PI/2, 22, '#DC2626', fade * 0.95);
      }}
    }}
    ctx.fillStyle = '#FEF2F2'; ctx.beginPath(); ctx.roundRect(1040, 705, 560, 92, 20); ctx.fill();
    ctx.strokeStyle = '#EF4444'; ctx.lineWidth = 3; ctx.stroke();
    ctx.font = '900 34px "PT", sans-serif'; ctx.fillStyle = '#DC2626';
    ctx.fillText('에어컨 냉방 효율 급감 · 과열 주의', 1320, 764);
  }}
  else if (ck === 'flow_airflow_vs') {{
    // 2) 좌우 벡터 화살표 비교: 오픈형 냉기 유출 vs 앞문형 냉기 순환!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('냉기 흐름 구조 비교 · 오픈형 vs 앞문형', W/2, 160);
    // Left box: Open
    ctx.fillStyle = '#FEF2F2'; ctx.beginPath(); ctx.roundRect(220, 240, 660, 560, 28); ctx.fill();
    ctx.strokeStyle = '#FCA5A5'; ctx.lineWidth = 4; ctx.stroke();
    ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#DC2626'; ctx.fillText('오픈형 · 바람막 붕괴', 550, 315);
    for (let k = 0; k < 5; k++) {{
      const u = (lt * 0.85 + k/5) % 1.0, fade = Math.sin(u*Math.PI);
      drawChevron(390 + u*220, 410 + u*240, 0.78, 18, '#0284C7', fade*0.95);
      drawChevron(760 - u*240, 500, Math.PI, 18, '#DC2626', fade*0.95);
    }}
    ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#991B1B'; ctx.fillText('외부 바람 유입 → 찬 공기 유출 ↑', 550, 745);

    // Right box: Sliding
    ctx.fillStyle = '#F0FDF9'; ctx.beginPath(); ctx.roundRect(1040, 240, 660, 560, 28); ctx.fill();
    ctx.strokeStyle = '#5EEAD4'; ctx.lineWidth = 4; ctx.stroke();
    ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#0D9488'; ctx.fillText('앞문형 · 유리문 밀폐', 1370, 315);
    for (let k = 0; k < 6; k++) {{
      const a = lt * 2.4 + k * (Math.PI*2/6);
      const x = 1320 + Math.cos(a)*150, y = 520 + Math.sin(a)*110;
      drawChevron(x, y, Math.atan2(Math.cos(a)*110, -Math.sin(a)*150), 16, '#0284C7', 0.95);
    }}
    ctx.strokeStyle = '#0D9488'; ctx.lineWidth = 10;
    ctx.beginPath(); ctx.moveTo(1545, 375); ctx.lineTo(1545, 675); ctx.stroke();
    ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#115E59'; ctx.fillText('유리문 차단 → 2~5℃ 내부 순환 ✓', 1370, 745);
  }}
  else if (ck === 'bar_led_brightness') {{
    // 3) 선반 1단·2단·3단 밝기 비교 막대그래프!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('선반 칸별 조명 밝기 비교 (천장 1줄 vs 단별 LED)', W/2, 165);
    const rows = [
      {{ lbl: '1단 (맨 위)', v1: 0.95, v2: 0.98 }},
      {{ lbl: '2단 (중간)',  v1: 0.52, v2: 0.96 }},
      {{ lbl: '3단 (맨 아래)', v1: 0.28, v2: 0.95 }},
    ];
    const p = easeOutCubic(lt / 0.55);
    ctx.textAlign = 'left';
    for (let i = 0; i < 3; i++) {{
      const r = rows[i], y = 290 + i * 175;
      ctx.font = '900 34px "PT", sans-serif'; ctx.fillStyle = '#334155'; ctx.fillText(r.lbl, 210, y + 48);
      // Top-only bar (gray/red)
      const w1 = 440 * r.v1 * p;
      ctx.fillStyle = i === 0 ? '#94A3B8' : '#EF4444';
      ctx.beginPath(); ctx.roundRect(450, y, w1, 56, 12); ctx.fill();
      ctx.font = '800 28px "PT", sans-serif'; ctx.fillStyle = '#64748B';
      ctx.fillText('천장 1줄 ' + Math.round(r.v1*100) + '%', 460 + w1 + 14, y + 38);
      // Per-shelf LED bar (bright teal/gold)
      const w2 = 440 * r.v2 * p;
      ctx.fillStyle = '#0D9488';
      ctx.beginPath(); ctx.roundRect(1120, y, w2, 56, 12); ctx.fill();
      if (p > 0.45) {{
        ctx.fillStyle = '#FFFFFF'; ctx.font = '900 28px "PT", sans-serif';
        ctx.fillText('선반별 LED ' + Math.round(r.v2*100) + '% ✓', 1145, y + 38);
      }}
    }}
  }}
  else if (ck === 'gauge_as_downtime') {{
    // 4) 한여름 고장 복구 시간 타임라인 막대 비교!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('한여름 고장 시 수리 복구 시간 비교', W/2, 170);
    const p1 = easeOutCubic(lt / 0.45), p2 = easeOutCubic((lt - 0.18) / 0.5);
    ctx.textAlign = 'left';
    ctx.font = '900 36px "PT", sans-serif'; ctx.fillStyle = '#0D9488';
    ctx.fillText('동네 AS망 · 국산 호환 부품', 260, 340);
    ctx.fillStyle = '#0D9488'; ctx.beginPath(); ctx.roundRect(260, 365, 360 * p1, 88, 18); ctx.fill();
    if (p1 > 0.5) {{ ctx.fillStyle = '#FFF'; ctx.font = '900 38px "PT", sans-serif'; ctx.fillText('당일~익일 복구 ✓', 290, 423); }}

    ctx.font = '900 36px "PT", sans-serif'; ctx.fillStyle = '#DC2626';
    ctx.fillText('AS망 없는 저가·수입 부품', 260, 560);
    ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.roundRect(260, 585, 1180 * p2, 88, 18); ctx.fill();
    if (p2 > 0.45) {{ ctx.fillStyle = '#FFF'; ctx.font = '900 38px "PT", sans-serif'; ctx.fillText('3~5일 부품 대기 → 반찬 전량 폐기 손실!', 295, 643); }}
  }}
  else if (ck === 'flow_drain_paths') {{
    // 5) 배수 방식 2종 물방울 화살표 흐름 비교!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('살얼음 녹은 물 배수 방식 비교', W/2, 165);
    ctx.fillStyle = '#FFFBEB'; ctx.beginPath(); ctx.roundRect(220, 245, 660, 540, 28); ctx.fill();
    ctx.strokeStyle = '#FCD34D'; ctx.lineWidth = 4; ctx.stroke();
    ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#B45309'; ctx.fillText('① 자동 증발접시 방식', 550, 325);
    for (let k = 0; k < 4; k++) {{ const u = (lt*0.85+k/4)%1.0; drawChevron(430+k*80, 610-u*180, -Math.PI/2, 16, '#D97706', Math.sin(u*Math.PI)*0.95); }}
    ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#78350F'; ctx.fillText('바닥 공사 없이 스스로 증발 ✓', 550, 725);

    ctx.fillStyle = '#EFF6FF'; ctx.beginPath(); ctx.roundRect(1040, 245, 660, 540, 28); ctx.fill();
    ctx.strokeStyle = '#93C5FD'; ctx.lineWidth = 4; ctx.stroke();
    ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#0369A1'; ctx.fillText('② 바닥 직배수 연결 방식', 1370, 325);
    for (let k = 0; k < 4; k++) {{ const u = (lt*0.9+k/4)%1.0; drawChevron(1370, 405+u*210, Math.PI/2, 18, '#0284C7', Math.sin(u*Math.PI)*0.95); }}
    ctx.font = '800 32px "PT", sans-serif'; ctx.fillStyle = '#0C4A6E'; ctx.fillText('설비 전 바닥 배수구 위치 필수 확인!', 1370, 725);
  }}
  else if (ck === 'roadmap_4steps') {{
    // 6) 4단계 화살표 로드맵 그래픽 (계약 전 필수 4대 기준!)
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('계약 전 반드시 확인할 4대 핵심 로드맵', W/2, 180);
    const steps = [
      {{ n: '01', t: '앞문형·기성규격', s: '100만 원 절감', col: '#0D9488' }},
      {{ n: '02', t: '4000K·단별LED', s: '신선한 색감', col: '#D97706' }},
      {{ n: '03', t: '외치형·배수', s: '실내 쾌적 유지', col: '#0284C7' }},
      {{ n: '04', t: '총액·여름AS', s: '폭염 고장 대비', col: '#DC2626' }},
    ];
    const lineP = easeOutCubic(lt / 0.9);
    ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 10;
    ctx.beginPath(); ctx.moveTo(310, 480); ctx.lineTo(310 + 1300 * lineP, 480); ctx.stroke();
    for (let i = 0; i < 4; i++) {{
      const st = steps[i], x = 310 + i * 433;
      const sts = slideIn(lt, i * 0.16, 0.28, 0, 18);
      if (i < 3 && lineP > (i + 0.5) / 3) drawChevron(x + 216, 480, 0, 18, st.col, 0.95);
      ctx.save(); ctx.globalAlpha = sts.k; ctx.translate(x + sts.x, 480 + sts.y);
      ctx.fillStyle = st.col; ctx.beginPath(); ctx.arc(0, 0, 68, 0, Math.PI*2); ctx.fill();
      ctx.font = '900 44px "PT", sans-serif'; ctx.fillStyle = '#FFF'; ctx.fillText(st.n, 0, 15);
      ctx.font = '900 36px "PT", sans-serif'; ctx.fillStyle = '#0F172A'; ctx.fillText(st.t, 0, 130);
      ctx.font = '800 28px "PT", sans-serif'; ctx.fillStyle = st.col; ctx.fillText(st.s, 0, 178);
      ctx.restore();
    }}
  }}
  else if (ck === 'bar_sizes_4_8') {{
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('목공 전 비워야 할 기성 규격 (1자 ≈ 30cm)', W/2, 165);
    const rows = [
      {{ lbl: '4~5자 (작은 코너)', mm: '1200 ~ 1500mm', w: 560, col: '#0284C7', t: 0.0 }},
      {{ lbl: '6~7자 (주력 표준)', mm: '1800 ~ 2100mm', w: 860, col: '#0D9488', t: 0.22 }},
      {{ lbl: '8자 (대형 매장)', mm: '2400mm', w: 1120, col: '#D97706', t: 0.44 }},
    ];
    ctx.textAlign = 'left';
    for (let i = 0; i < rows.length; i++) {{
      const r = rows[i], y = 290 + i * 180;
      const p = easeOutCubic((lt - r.t) / 0.42);
      const ww = r.w * p;
      ctx.font = '800 36px "PT", sans-serif'; ctx.fillStyle = '#334155'; ctx.fillText(r.lbl, 260, y);
      ctx.fillStyle = r.col; ctx.beginPath(); ctx.roundRect(260, y+20, ww, 80, 16); ctx.fill();
      if (p > 0.45) {{
        ctx.save(); ctx.globalAlpha = easeOutCubic((p - 0.45) / 0.4);
        ctx.font = '900 42px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF'; ctx.fillText(r.mm, 290, y+75);
        ctx.restore();
      }}
    }}
  }}
  else {{
    // 동일 지표(전기요금 · 모터 부하)로 통일 비교 + 상단 2~5℃ 안정 배지 분리!
    ctx.font = '900 50px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText('월 전기요금 · 모터 부하 비교 (오픈형 vs 앞문형)', W/2, 165);
    const baseY = 775;
    const h1 = 420 * easeOutCubic(lt / 0.45);
    const h2 = 175 * easeOutCubic((lt - 0.18) / 0.45);
    ctx.strokeStyle = '#CBD5E1'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(340, baseY); ctx.lineTo(1580, baseY); ctx.stroke();

    ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.roundRect(480, baseY-h1, 280, h1, [18,18,0,0]); ctx.fill();
    ctx.font = '900 48px "PT", sans-serif'; ctx.fillStyle = '#DC2626'; ctx.fillText('전기·부하 높음 ↑', 620, baseY-h1-24);
    ctx.font = '800 34px "PT", sans-serif'; ctx.fillStyle = '#475569'; ctx.fillText('오픈형 에어커튼', 620, baseY+50);

    ctx.fillStyle = '#0D9488'; ctx.beginPath(); ctx.roundRect(1160, baseY-h2, 280, h2, [18,18,0,0]); ctx.fill();
    ctx.font = '900 48px "PT", sans-serif'; ctx.fillStyle = '#0D9488'; ctx.fillText('전기·부하 절감 ↓', 1300, baseY-h2-24);
    ctx.font = '800 34px "PT", sans-serif'; ctx.fillStyle = '#475569'; ctx.fillText('앞문형 미닫이', 1300, baseY+50);

    const bs = slideIn(lt, 0.35, 0.28, 0, 18);
    ctx.save(); ctx.globalAlpha = bs.k; ctx.translate(1300 + bs.x, 355 + bs.y);
    ctx.fillStyle = '#0D9488'; ctx.beginPath(); ctx.roundRect(-220, -44, 440, 88, 44); ctx.fill();
    ctx.font = '900 38px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF';
    ctx.fillText('2~5℃ 냉장온도 안정 ✓', 0, 14);
    ctx.restore();
  }}
  ctx.textAlign = 'left';
}}

// ─────── FORMAT D: BRIGHT 50/50 EDITORIAL SPLIT (좌: 전용 일러스트 액자 / 우: 큐 싱크 핵심 요약 카드!) ───────
function renderSplitRight(b, lt) {{
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);
  const accent = b.accent || '#0D9488';

  // 좌측: 깔끔한 화이트 액자 안에 주제별 전용 일러스트 배치 (중복 공장 스텐 영상 0%!)
  const im = IMGS[b.img];
  ctx.save();
  ctx.shadowColor = 'rgba(15,23,42,0.08)'; ctx.shadowBlur = 32; ctx.shadowOffsetY = 10;
  ctx.fillStyle = '#FFFFFF';
  ctx.beginPath(); ctx.roundRect(68, 130, 840, 740, 28); ctx.fill();
  ctx.restore();
  ctx.save();
  ctx.beginPath(); ctx.roundRect(68, 130, 840, 740, 28); ctx.clip();
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(68, 130, 840, 740);
  if (im && im.naturalWidth) {{
    const iw = im.naturalWidth, ih = im.naturalHeight;
    const scale = Math.min(820 / iw, 720 / ih);
    const dw = iw * scale, dh = ih * scale;
    ctx.drawImage(im, 68 + (840 - dw)/2, 130 + (740 - dh)/2, dw, dh);
  }}
  ctx.restore();
  ctx.strokeStyle = '#E2DDD2'; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.roundRect(68, 130, 840, 740, 28); ctx.stroke();

  // 우측: 제목 + 큐 발화 타이밍 정확 팝인 화이트 요약 카드 3장
  ctx.fillStyle = accent; ctx.fillRect(985, 144, 10, 46);
  ctx.font = '900 46px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
  ctx.fillText(b.split_title || b.label || '', 1012, 184);

  const items = b.split_items || [];
  const cols = [accent, '#0284C7', '#D97706'];
  for (let i = 0; i < items.length; i++) {{
    const it = items[i];
    const cs = slideIn(lt, Math.max(0, it.t), 0.28, 40, 0);
    if (cs.k <= 0.01) continue;
    const yy = items.length <= 2 ? (385 + i * 210) : (335 + i * 175);
    ctx.save(); ctx.globalAlpha = cs.k; ctx.translate(1415 + cs.x, yy + cs.y);
    ctx.shadowColor = 'rgba(15,23,42,0.08)'; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8;
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.roundRect(-430, -64, 860, 128, 24); ctx.fill();
    ctx.shadowBlur = 0;
    ctx.fillStyle = cols[i % cols.length];
    ctx.beginPath(); ctx.roundRect(-430, -64, 16, 128, [24,0,0,24]); ctx.fill();
    ctx.font = '900 41px "PT", sans-serif'; ctx.fillStyle = '#0F172A'; ctx.textAlign = 'center';
    ctx.fillText(it.txt, 12, 15);
    ctx.restore();
  }}
  ctx.textAlign = 'left';
}}

// ─────── FORMAT E: 1:1 실물 (사진은 정지·고정 크기, 라벨만 슬라이드 / 영상은 ffmpeg 가 위에 얹음) ───────
function drawRealLabel(b, lt) {{
  const s = slideIn(lt, 0, 0.28, 0, 12);
  ctx.save(); ctx.globalAlpha = s.k; ctx.translate(64, 52 + s.y);
  ctx.font = '900 36px "PT", sans-serif';
  const lbl = b.real_label || b.label || '';
  const tw = ctx.measureText(lbl).width;
  ctx.fillStyle = 'rgba(255,255,255,0.94)';
  ctx.beginPath(); ctx.roundRect(0, 0, tw + 68, 68, 16); ctx.fill();
  ctx.fillStyle = b.accent || '#0D9488'; ctx.fillRect(16, 15, 8, 38);
  ctx.fillStyle = '#0F172A'; ctx.fillText(lbl, 38, 47);
  ctx.restore();
}}
function renderRealPhoto(b, lt) {{
  drawCoverStatic(IMGS['real:' + b.real_id], b.real_fit);
  drawRealLabel(b, lt);
}}
function renderRealClipBase(b, lt) {{
  drawRealLabel(b, lt);
}}

// ─────── FORMAT G: FULL EDITORIAL DIAGRAM + PIXEL-VERIFIED OVERLAYS ───────
function drawDiagramOverlay(mode, lt, ox, oy) {{
  // 좌표는 그림을 1920x1080 에 놓고 잰 값. ox/oy 가 실제 배치 위치로 옮기고 크기는 k_ 를 곱한다.
  const k_ = ox(1) - ox(0);
  const P = p => ({{ x: ox(p.x), y: oy(p.y) }});
  const chev = (x, y, ang, size, col, a) => drawChevron(ox(x), oy(y), ang, size * k_, col, a);
  const glow = (x, y, r, col, a) => drawGlowingDot(ox(x), oy(y), r * k_, col, a);
  const circle = (x, y, rx, ry, p, col, lw=7.5) => drawHandCircle(ox(x), oy(y), rx * k_, ry * k_, p, col, lw * k_);
  const ring = (x, y, r, t, col) => drawPulseRing(ox(x), oy(y), r * k_, t, col);
  const check = (x, y, r, t0, col) => drawCheckBadge(ox(x), oy(y), r * k_, slideIn(lt, t0, 0.28, 0, 18), col);
  const rect = (x, y, w, h) => ctx.fillRect(ox(x), oy(y), w * k_, h * k_);
  const seg = (x0, y0, x1, y1) => {{ ctx.beginPath(); ctx.moveTo(ox(x0), oy(y0)); ctx.lineTo(ox(x1), oy(y1)); ctx.stroke(); }};
  if (mode === 'cost_trap') {{
    // 좌측 금 간 저가 쇼케이스 + 수리비 청구서 더미만 정확히 빨간 원 강조 (우측 정상 제품엔 이미 그림 체크마크 존재)
    circle(485, 575, 290, 265, easeOutCubic((lt - 0.2)/0.65), '#DC2626', 8);
  }}
  else if (mode === 'air_open') {{
    const coldPaths = [
      [{{x:1010,y:175}}, {{x:1015,y:390}}, {{x:1060,y:660}}, {{x:1350,y:925}}],
      [{{x:1055,y:175}}, {{x:1065,y:405}}, {{x:1115,y:675}}, {{x:1375,y:860}}],
      [{{x:1088,y:175}}, {{x:1095,y:370}}, {{x:1100,y:580}}, {{x:1145,y:765}}],
    ];
    for (let pIdx = 0; pIdx < coldPaths.length; pIdx++) {{
      const [p0, p1, p2, p3] = coldPaths[pIdx].map(P);
      for (let k = 0; k < 6; k++) {{
        const u = ((lt * 0.78 + k / 6 + pIdx * 0.11) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u), ang = bezierTangent(p0, p1, p2, p3, u), fade = Math.sin(u*Math.PI);
        drawGlowingDot(pt.x, pt.y, 13 * k_, 'rgba(56,189,248,0.65)', fade*0.85);
        drawChevron(pt.x, pt.y, ang, 18 * k_, '#0284C7', fade*0.96);
      }}
    }}
    const warmPaths = [
      [{{x:1415,y:365}}, {{x:1320,y:335}}, {{x:1240,y:390}}, {{x:1135,y:365}}],
      [{{x:1415,y:505}}, {{x:1285,y:460}}, {{x:1175,y:535}}, {{x:970,y:460}}],
      [{{x:1415,y:630}}, {{x:1320,y:605}}, {{x:1235,y:645}}, {{x:1145,y:625}}],
    ];
    for (let wIdx = 0; wIdx < warmPaths.length; wIdx++) {{
      const [p0, p1, p2, p3] = warmPaths[wIdx].map(P);
      for (let k = 0; k < 4; k++) {{
        const u = ((lt * 0.9 + k / 4 + wIdx * 0.17) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u), ang = bezierTangent(p0, p1, p2, p3, u), fade = Math.sin(u*Math.PI);
        drawGlowingDot(pt.x, pt.y, 13 * k_, 'rgba(239,68,68,0.55)', fade*0.85);
        drawChevron(pt.x, pt.y, ang, 18 * k_, '#DC2626', fade*0.96);
      }}
    }}
    circle(1065, 510, 145, 115, easeOutCubic((lt - 0.25)/0.65), '#DC2626');
  }}
  else if (mode === 'air_closed') {{
    const loops = [{{cx:885,cy:350,rx:165,ry:52}},{{cx:885,cy:550,rx:165,ry:52}},{{cx:885,cy:760,rx:165,ry:58}}];
    for (let lIdx = 0; lIdx < loops.length; lIdx++) {{
      const lp = loops[lIdx];
      for (let k = 0; k < 5; k++) {{
        const a = (lt * 2.3 + k*(Math.PI*2/5) + lIdx*0.6);
        const x = lp.cx + Math.cos(a)*lp.rx, y = lp.cy + Math.sin(a)*lp.ry;
        glow(x, y, 12, 'rgba(14,165,233,0.6)', 0.82);
        chev(x, y, Math.atan2(Math.cos(a)*lp.ry, -Math.sin(a)*lp.rx), 16, '#0284C7', 0.95);
      }}
    }}
    const bounces = [[{{x:1525,y:375}},{{x:1165,y:375}},{{x:1355,y:265}}],[{{x:1525,y:545}},{{x:1165,y:545}},{{x:1345,y:445}}],[{{x:1525,y:705}},{{x:1165,y:705}},{{x:1345,y:815}}]];
    for (let bIdx = 0; bIdx < bounces.length; bIdx++) {{
      const [p0, p2, p3] = bounces[bIdx];
      for (let k = 0; k < 3; k++) {{
        const u = ((lt * 0.92 + k/3 + bIdx*0.2) % 1.0);
        let x, y, ang;
        if (u < 0.45) {{ const s = u/0.45; x = p0.x+(p2.x-p0.x)*s; y = p0.y+Math.sin(s*Math.PI*2)*10; ang = Math.PI; }}
        else {{ const s = (u-0.45)/0.55; x = p2.x+(p3.x-p2.x)*s; y = p2.y+(p3.y-p2.y)*s; ang = Math.atan2(p3.y-p2.y, p3.x-p2.x); }}
        const fade = Math.sin(u*Math.PI);
        glow(x, y, 13, 'rgba(239,68,68,0.55)', fade*0.82);
        chev(x, y, ang, 16, '#DC2626', fade*0.95);
      }}
    }}
    const barP = easeOutCubic((lt - 0.2)/0.6);
    if (barP > 0) {{ ctx.save(); ctx.strokeStyle='#0D9488'; ctx.lineWidth=8; ctx.lineCap='round'; seg(1128, 220, 1128, 220+685*barP); ctx.restore(); }}
  }}
  else if (mode === 'rollscreen_breaker') {{
    // 정확히 그려진 롤스크린 하강 화살표(x=1225) 위로 파란 하강 쉐브론 + 우측 빨간 차단기 스위치(1535, 415) 펄스!
    for (let k=0;k<4;k++) {{ const u=(lt*0.85+k*0.25)%1.0; chev(1225, 255+u*280, Math.PI/2, 16, '#0284C7', Math.sin(u*Math.PI)*0.95); }}
    ring(1535, 415, 26, lt, '#DC2626');
  }}
  else if (mode === 'rear_service') {{
    // 쓸데없는 중앙 원 제거 -> 좌측 손님 동선(녹색)과 우측 직원 보충(파란색) 방향에만 깔끔한 화살표 펄스!
    for (let k=0;k<3;k++) {{
      const u = (lt*0.8 + k/3)%1.0, fade = Math.sin(u*Math.PI);
      chev(390 + u*170, 540, 0, 15, '#0D9488', fade*0.92);
      chev(1660 - u*150, 540, Math.PI, 15, '#0284C7', fade*0.92);
    }}
  }}
  else if (mode === 'size_guide') {{
    // 3번째 주력 6자 쇼케이스(1090, 545)에만 정확히 강조 원!
    circle(1090, 545, 210, 275, easeOutCubic((lt-0.2)/0.65), '#0D9488', 7.5);
  }}
  else if (mode === 'door_fit') {{
    // 출입문 좌/우 실제 충돌 폭발 지점(580, 795 / 1045, 795)에만 빨간 펄스 링! (쇼케이스 중앙 가림 제거)
    ring(580, 795, 34, lt, '#DC2626');
    ring(1045, 795, 34, lt + 0.35, '#DC2626');
  }}
  else if (mode === 'light_6500' || mode === 'light_4000' || mode === 'light_3000') {{
    const activeCol = mode === 'light_6500' ? 0 : (mode === 'light_4000' ? 1 : 2);
    const colColors = ['#0284C7', '#0D9488', '#D97706'], colW = W/3;
    for (let c=0;c<3;c++) if (c!==activeCol) {{ ctx.fillStyle='rgba(250,247,240,0.56)'; rect(c*colW, 40, colW, H-80); }}
    const ax = activeCol*colW + colW*0.5;
    chev(ax, 195 + Math.sin(lt*7.5)*10, Math.PI/2, 22, colColors[activeCol], 0.95);
    // 정확히 실제 반찬 트레이 영역(y=650)에 맞춰 강조 원!
    circle(ax, 660, 255, 235, easeOutCubic((lt-0.2)/0.65), colColors[activeCol], 7.5);
  }}
  else if (mode === 'led_shadow') {{
    // 좌측 어두운 아랫단 그늘(510, 755) 빨간 펄스 + 우측 3단 선반 LED 황금 빛줄기 (반찬통 위 체크마크 완전 제거!)
    ring(510, 755, 52, lt, '#DC2626');
    const shelfY = [135, 425, 695];
    for (let i=0;i<shelfY.length;i++) {{
      const p = easeOutCubic((lt - 0.15 - i*0.16)/0.4);
      if (p > 0) {{
        ctx.save(); ctx.strokeStyle='#F59E0B'; ctx.lineWidth=8; ctx.lineCap='round'; ctx.globalAlpha=0.88;
        seg(1035, shelfY[i], 1035 + 755*p, shelfY[i]); ctx.restore();
      }}
    }}
  }}
  else if (mode === 'heat_in' || mode === 'heat_out') {{
    const isOut = (mode === 'heat_out');
    ctx.fillStyle = 'rgba(250,247,240,0.50)';
    rect(isOut ? 0 : W*0.51, 40, W*0.49, H-80);
    if (!isOut) {{
      for (let c=0;c<3;c++) for (let k=0;k<4;k++) {{
        const u = (lt*0.88 + k*0.25 + c*0.15)%1.0, fade = Math.sin(u*Math.PI);
        chev(350+c*160+Math.sin(u*9+c)*18, 760-u*420, -Math.PI/2, 16, '#DC2626', fade*0.94);
      }}
      circle(485, 585, 240, 225, easeOutCubic((lt-0.2)/0.65), '#DC2626', 7.5);
    }} else {{
      // 구리 배관을 따라 실외기로 배출되는 청록 화살표 + 실외기 위 깔끔한 체크마크
      for (let k=0;k<5;k++) {{
        const u = (lt*0.92 + k/5)%1.0, fade = Math.sin(u*Math.PI);
        chev(1260+u*360, 745 - u*95, -0.25, 16, '#0D9488', fade*0.95);
      }}
      check(1715, 445, 30, 0.35, '#0D9488');
    }}
  }}
  else if (mode === 'drain_compare') {{
    // 좌측 자동 증발 물받이(555, 735) 앰버 펄스 + 우측 실제 바닥 배수 호스 경로 따라 파란 물방울 화살표!
    ring(555, 735, 36, lt, '#D97706');
    const hp0=P({{x:1285,y:665}}), hp1=P({{x:1290,y:760}}), hp2=P({{x:1430,y:770}}), hp3=P({{x:1445,y:890}});
    for (let k=0;k<5;k++) {{
      const u = (lt*0.95 + k/5)%1.0, fade = Math.sin(u*Math.PI);
      const pt = bezier(hp0, hp1, hp2, hp3, u), ang = bezierTangent(hp0, hp1, hp2, hp3, u);
      drawGlowingDot(pt.x, pt.y, 11 * k_, 'rgba(2,132,199,0.58)', fade*0.85);
      drawChevron(pt.x, pt.y, ang, 14 * k_, '#0284C7', fade*0.96);
    }}
  }}
  else if (mode === 'quote_check') {{
    // 정확히 클립보드 안의 실제 체크박스 5칸(x=745, y=360..760)에 순차적으로 초록 체크!
    const boxY = [360, 460, 560, 660, 760];
    for (let i=0;i<boxY.length;i++) check(745, boxY[i], 20, 0.1+i*0.2, '#0D9488');
  }}
  else if (mode === 'summer_as') {{
    // 좌측 폭염 태양·경고(455, 225) 빨간 펄스 + 우측 출장 AS 밴 위(1555, 215) 체크마크 (사람/쇼케이스 위 화살표 완전 제거!)
    ring(455, 225, 42, lt, '#DC2626');
    check(1555, 215, 28, 0.35, '#0D9488');
  }}
  else if (mode === 'checklist_final') {{
    // 정확히 5개 동그라미 아이콘 상단 중앙(x=295, 625, 960, 1295, 1625, y=375)에 정렬!
    const stepX = [295, 625, 960, 1295, 1625];
    for (let i=0;i<5;i++) check(stepX[i], 375, 24, 0.1+i*0.18, '#0D9488');
  }}
  else {{
    drawOverlayExtra(mode, lt, ox, oy);
  }}
}}

// ─────── FORMAT H: BRIGHT 3D-FEEL ANIMATED GRAPHIC SHOWCASE HERO (공장 실사 대신 고품질 그래픽 쇼케이스!) ───────
function renderShowcaseHero(b, lt, dur) {{
  drawGridBg('#F8FAFC', 'rgba(15,23,42,0.045)');
  const accent = b.accent || '#0D9488';
  // Soft pastel studio arch pedestal behind the showcase
  const archP = easeOutCubic(lt / 0.35);
  ctx.save();
  ctx.fillStyle = accent; ctx.globalAlpha = 0.09 * archP;
  ctx.beginPath(); ctx.roundRect(140, 120, 720, 760, [360, 360, 36, 36]); ctx.fill();
  ctx.restore();

  // Floor contact shadow under floating graphic showcase
  ctx.save();
  const sg = ctx.createRadialGradient(500, 825, 20, 500, 825, 260);
  sg.addColorStop(0, 'rgba(15,23,42,0.18)'); sg.addColorStop(1, 'rgba(15,23,42,0)');
  ctx.fillStyle = sg;
  ctx.beginPath(); ctx.ellipse(500, 825, 260, 34, 0, 0, Math.PI*2); ctx.fill();
  ctx.restore();

  // 실물 누끼: 크기 고정, 아래에서 위로 슬라이드
  const im = IMGS[b.hero_img];
  if (im && im.naturalWidth) {{
    const heroS = slideIn(lt, 0, 0.28, 0, 24);
    const hoverY = heroS.y;
    const scale = Math.min(640 / im.naturalWidth, 640 / im.naturalHeight);
    const dw = im.naturalWidth * scale, dh = im.naturalHeight * scale;
    ctx.save(); ctx.globalAlpha = heroS.k;
    ctx.shadowColor = 'rgba(15,23,42,0.16)'; ctx.shadowBlur = 34; ctx.shadowOffsetY = 16;
    ctx.drawImage(im, 500 - dw/2, 490 - dh/2 + hoverY, dw, dh);
    ctx.restore();
  }}

  // Companion floating graphic prop badge (top-right of showcase arch)
  const propIm = IMGS[b.prop_img];
  if (propIm && propIm.naturalWidth) {{
    const prS = slideIn(lt, 0.18, 0.28, 0, 18);
    ctx.save(); ctx.globalAlpha = prS.k;
    ctx.translate(790, 255 + prS.y + Math.cos(lt * 3.4) * 6);
    ctx.shadowColor = 'rgba(15,23,42,0.12)'; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8;
    ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.arc(0, 0, 92, 0, Math.PI*2); ctx.fill();
    ctx.shadowBlur = 0; ctx.strokeStyle = accent; ctx.lineWidth = 4; ctx.stroke();
    const ps = Math.min(125 / propIm.naturalWidth, 125 / propIm.naturalHeight);
    ctx.drawImage(propIm, -propIm.naturalWidth*ps/2, -propIm.naturalHeight*ps/2, propIm.naturalWidth*ps, propIm.naturalHeight*ps);
    ctx.restore();
  }}

  // Right side: crisp editorial header + cue-synced animated spec callout cards
  const hp = easeOutCubic(lt / 0.28);
  ctx.save(); ctx.globalAlpha = hp; ctx.translate(970, 140 + (1-hp)*14);
  ctx.fillStyle = accent; ctx.fillRect(0, 6, 10, 46);
  ctx.font = '900 44px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
  ctx.fillText(b.label || '', 26, 44);
  ctx.restore();

  const tags = b.hero_tags || [];
  const cols = [accent, '#0284C7', '#D97706'];
  for (let i = 0; i < tags.length; i++) {{
    const tg = tags[i];
    const tgS = slideIn(lt, Math.max(0, tg.t), 0.28, 40, 0);
    if (tgS.k <= 0.01) continue;
    const yy = tags.length <= 2 ? (385 + i * 210) : (335 + i * 172);
    ctx.save(); ctx.globalAlpha = tgS.k; ctx.translate(1405 + tgS.x, yy + tgS.y);
    ctx.shadowColor = 'rgba(15,23,42,0.08)'; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8;
    ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.roundRect(-430, -64, 860, 128, 24); ctx.fill();
    ctx.shadowBlur = 0;
    ctx.fillStyle = cols[i % cols.length]; ctx.beginPath(); ctx.roundRect(-430, -64, 16, 128, [24,0,0,24]); ctx.fill();
    ctx.fillStyle = cols[i % cols.length]; ctx.beginPath(); ctx.arc(-364, 0, 26, 0, Math.PI*2); ctx.fill();
    ctx.font = '900 28px "PT", sans-serif'; ctx.fillStyle = '#FFFFFF'; ctx.textAlign = 'center';
    ctx.fillText(String(i + 1), -364, 10);
    ctx.textAlign = 'left';
    ctx.font = '900 40px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
    ctx.fillText(tg.txt, -316, 15);
    ctx.restore();
  }}
}}

// ─────── FORMAT I: BRIGHT EDITORIAL QUOTE TAKEAWAY CARD (이미지 0장 순수 타이포 요약 — 반복 0%!) ───────
function renderQuoteCard(b, lt) {{
  drawGridBg('#FFFBF5', 'rgba(217,119,6,0.05)');
  const accent = b.accent || '#0D9488';
  const cp = easeOutCubic(lt / 0.28);
  ctx.save(); ctx.globalAlpha = cp;
  ctx.shadowColor = 'rgba(15,23,42,0.08)'; ctx.shadowBlur = 38; ctx.shadowOffsetY = 12;
  ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.roundRect(190, 210, 1540, 540, 36); ctx.fill();
  ctx.restore();
  ctx.fillStyle = accent; ctx.beginPath(); ctx.roundRect(190, 210, 22, 540, [36,0,0,36]); ctx.fill();

  // Top category pill
  const qs = slideIn(lt, 0, 0.28, 0, 18);
  ctx.save(); ctx.globalAlpha = qs.k; ctx.translate(310 + qs.x, 315 + qs.y);
  ctx.font = '900 34px "PT", sans-serif';
  const tag = b.quote_tag || '핵심 포인트';
  const tw = ctx.measureText(tag).width;
  ctx.fillStyle = accent; ctx.beginPath(); ctx.roundRect(0, -32, tw + 56, 64, 32); ctx.fill();
  ctx.fillStyle = '#FFFFFF'; ctx.fillText(tag, 28, 12);
  ctx.restore();

  // Giant crisp main takeaway line
  const mp = easeOutCubic((lt - 0.1) / 0.32);
  ctx.save(); ctx.globalAlpha = mp; ctx.translate(310, 480 + (1-mp)*18);
  ctx.font = '900 64px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
  ctx.fillText(b.quote_main || '', 0, 0);
  // Animated accent underline
  const uw = Math.min(1180, ctx.measureText(b.quote_main || '').width) * easeOutCubic((lt - 0.2) / 0.42);
  ctx.fillStyle = accent; ctx.fillRect(0, 26, uw, 10);
  ctx.restore();

  // Secondary clean supporting line
  const sp = easeOutCubic((lt - 0.28) / 0.32);
  ctx.save(); ctx.globalAlpha = sp; ctx.translate(310, 610 + (1-sp)*14);
  ctx.font = '800 42px "PT", sans-serif'; ctx.fillStyle = '#475569';
  ctx.fillText('✓  ' + (b.quote_sub || ''), 0, 0);
  ctx.restore();
}}

function renderAt(t) {{
  let b = BEATS[BEATS.length - 1];
  for (let i = 0; i < BEATS.length; i++) {{
    if (t >= BEATS[i].t0 - 1e-4 && t < BEATS[i].t1) {{ b = BEATS[i]; break; }}
  }}
  if (!b) return;
  const lt = clamp(t - b.t0, 0, b.dur);
  const f = b.format;

  // 컷 진입은 요소별 슬라이드·페이드가 맡는다 (화면 전체 크기는 고정)
  ctx.save();
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);

  if (f === 'chapter_wipe') renderChapterWipe(b, lt);
  else if (f === 'kinetic_num') renderKineticNum(b, lt);
  else if (f === 'data_chart') renderDataChart(b, lt);
  else if (f === 'quote_card') renderQuoteCard(b, lt);
  else if (f === 'split_vs') renderSplitRight(b, lt);
  else if (f === 'showcase_hero') renderShowcaseHero(b, lt, b.dur);
  else if (f === 'motion_diagram') renderMotionDiagram(b, lt);
  else if (f === 'real_photo') renderRealPhoto(b, lt);
  else if (f === 'real_clip') renderRealClipBase(b, lt);
  else {{
    // 상단 110px 크림 헤더 여백을 남기는 고정 배치(0.85, y=54.5%) -> 라벨·자막이 그림과 겹치지 않음
    ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);
    const dw = W * DIAGRAM_FIT, dh = H * DIAGRAM_FIT;
    const dx = W/2 - dw/2, dy = H*0.545 - dh/2;
    const ox = x => dx + x * DIAGRAM_FIT, oy = y => dy + y * DIAGRAM_FIT;
    const im = IMGS[b.img];
    if (im && im.naturalWidth) ctx.drawImage(im, dx, dy, dw, dh);
    drawDiagramOverlay(b.mode, lt, ox, oy);
    const lp = easeOutCubic(lt / 0.25);
    ctx.save(); ctx.globalAlpha = lp; ctx.translate(74, 34 + (1-lp)*10);
    ctx.fillStyle = b.accent || '#0D9488'; ctx.fillRect(0, 6, 8, 40);
    ctx.font = '800 36px "PT", sans-serif'; ctx.fillStyle = '#1E293B';
    ctx.fillText(b.label || '', 22, 39);
    ctx.restore();
  }}
  ctx.restore();
}}

const tl = gsap.timeline({{ paused: true }});
const clock = {{ t: 0 }};
tl.to(clock, {{ t: DUR, duration: DUR, ease: 'none', onUpdate: () => renderAt(clock.t) }}, 0);
window.__timelines = window.__timelines || {{}};
window.__timelines[COMP_ID] = tl;
window.addEventListener('hf-seek', (ev) => {{
  const st = (ev && ev.detail && typeof ev.detail.time === 'number') ? ev.detail.time : tl.time();
  renderAt(st);
}});
window.__hf = window.__hf || {{}};
window.__hf.buildReady = window.__hf.buildReady || {{}};
window.__hf.buildReady[COMP_ID] = Promise.all([document.fonts.ready, ...loadPromises]).then(() => {{
  tl.seek(0, false); renderAt(0);
}});
renderAt(0);
</script>
</body>
</html>
"""


def _section_span(section_timings: list[dict], i: int) -> tuple[float, float]:
    info = section_timings[i]
    start = float(info.get("start_sec", 0.0))
    if i + 1 < len(section_timings):
        dur = float(section_timings[i + 1]["start_sec"]) - start
    else:
        dur = float(info.get("duration_sec", 20.0))
    return start, max(1.0, round(dur, 3))


def build_plans(ep: str, section_timings: list[dict], upto: int | None = None) -> list[dict]:
    """0번 섹션부터 결정론적으로 쌓아 전역 에셋 카운터를 맞춘 계획 목록."""
    all_cues = _parse_srt(C.work_dir(ep) / "narration.srt")
    manifest = load_real_manifest(ep)
    last = len(section_timings) - 1
    total = sum(_section_span(section_timings, last))
    uses: dict = {}
    return [
        build_section_plan(ep, i, *_section_span(section_timings, i), all_cues, global_uses=uses,
                           total_dur=total, manifest=manifest)
        for i in range((last if upto is None else upto) + 1)
    ]


def engine_rev() -> str:
    h = hashlib.sha1()
    for p in (Path(__file__), Path(__file__).with_name("njt_motion_lib.py"), _manifest_path()):
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def srt_hash(ep: str) -> str:
    p = C.work_dir(ep) / "narration.srt"
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12] if p.is_file() else ""


def section_dir(ep: str, sec_idx: int) -> Path:
    return C.work_dir(ep) / "njt_detail" / f"sec_{sec_idx+1:02d}"


def cached_segment(ep: str, sec_idx: int) -> tuple[Path, dict] | None:
    """지금 엔진·자막으로 만든 세그먼트가 있으면 (경로, 계획)."""
    sc_dir = section_dir(ep, sec_idx)
    seg, plan_f = sc_dir / "seg.mp4", sc_dir / "plan.json"
    if not (seg.is_file() and plan_f.is_file()):
        return None
    plan = C.read_json(plan_f, {}) or {}
    if plan.get("engine_rev") != engine_rev() or plan.get("srt_hash") != srt_hash(ep):
        return None
    return seg, plan


def transition_times(plan: dict) -> list[float]:
    return [float(b["t0"]) for b in (plan.get("beats") or [])[1:] if b.get("format") in ("chapter_wipe", "kinetic_num", "data_chart")]


def _real_label_png(b: dict, out: Path) -> Path:
    from PIL import Image, ImageDraw

    from . import stages as S  # 순환 import 방지
    font = S._pil_ko_font(36)
    txt = b.get("real_label") or b.get("label") or ""
    cv = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(cv)
    tw = int(d.textlength(txt, font=font))
    d.rounded_rectangle([64, 52, 64 + tw + 68, 120], radius=16, fill=(255, 255, 255, 240))
    accent = str(b.get("accent") or "#0D9488").lstrip("#")
    d.rectangle([80, 67, 88, 105], fill=tuple(int(accent[i:i + 2], 16) for i in (0, 2, 4)) + (255,))
    d.text((102, 86), txt, font=font, fill=(15, 23, 42, 255), anchor="lm")
    cv.save(out)
    return out


def _compose_cmd(hf_master: Path, beats: list[dict], seg_dur: float, sc_dir: Path, out: Path) -> list[str]:
    """HyperFrames 바탕 위에 실촬영 영상(원본 속도·고정 크기)과 라벨을 얹어 seg_dur 로 정규화하는 ffmpeg 명령."""
    inputs = ["-i", str(hf_master)]
    chain = [f"[0:v]trim=0:{seg_dur:.4f},setpts=PTS-STARTPTS,fps=30,setsar=1[v0]"]
    last, n = "v0", 1
    for k, b in enumerate([x for x in beats if x["format"] == "real_clip"]):
        t0, d = float(b["t0"]), float(b["dur"])
        a = float(b["real_in"])
        png = _real_label_png(b, sc_dir / f"real_label_{k}.png")
        inputs += ["-i", str(b["real_path"]), "-i", str(png)]
        en = f"enable='gte(t,{t0:.4f})*lt(t,{t0 + d:.4f})'"
        chain.append(
            f"[{n}:v]trim={a:.3f}:{a + d + 0.04:.3f},setpts=PTS-STARTPTS+{t0:.4f}/TB,"
            f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1[rk{k}]")
        chain.append(f"[{last}][rk{k}]overlay=0:0:eof_action=pass:{en}[c{k}]")
        chain.append(f"[c{k}][{n + 1}:v]overlay=0:0:{en}[v{k + 1}]")
        last, n = f"v{k + 1}", n + 2
    chain.append(f"[{last}]format=yuv420p[out]")
    return ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chain), "-map", "[out]",
            "-an", "-t", f"{seg_dur:.4f}",
            "-c:v", "libx264", "-profile:v", "main", "-level", "4.1", "-pix_fmt", "yuv420p",
            "-preset", "veryfast", "-crf", "18", "-r", "30", str(out)]


def render_section_njt(
    ep: str,
    sec_idx: int,
    section_timings: list[dict],
    seg_out: Path,
    log=print,
) -> tuple[Path, list[float], float]:
    """단일 섹션의 0ms 자막싱크 30fps 세그먼트를 정확히 seg_dur 길이로 렌더링한다."""
    w = C.work_dir(ep)
    explain_dir = w / "explain_cards"
    sc_dir = section_dir(ep, sec_idx)
    sc_dir.mkdir(parents=True, exist_ok=True)

    _, seg_dur = _section_span(section_timings, sec_idx)
    plan = build_plans(ep, section_timings, upto=sec_idx)[-1]
    assert_no_banned_formats(plan)
    errs = validate_plan_real_assets(plan, load_real_manifest(ep))
    if errs:
        raise ValueError("실물 검증 실패: " + " / ".join(errs))
    plan["engine_rev"] = engine_rev()
    plan["srt_hash"] = srt_hash(ep)
    seg_cache = sc_dir / "seg.mp4"
    seg_cache.unlink(missing_ok=True)  # 렌더가 실패해도 옛 세그먼트가 새 계획과 짝지어지지 않게
    (sc_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    beats = plan["beats"]
    # HyperFrames 30fps 단일 컴포지션 렌더링
    hf_master = sc_dir / "hf_master.mp4"
    hf_proj = sc_dir / "hf_proj"
    if hf_proj.exists():
        shutil.rmtree(hf_proj)
    (hf_proj / "assets").mkdir(parents=True)
    root_dir = Path(__file__).resolve().parents[2]
    shutil.copy2(next(root_dir.rglob("gsap.min.js")), hf_proj / "assets/gsap.min.js")
    shutil.copy2(next(root_dir.rglob("Pretendard-ExtraBold.otf")), hf_proj / "assets/Pretendard-ExtraBold.otf")
    shutil.copy2(next(root_dir.rglob("Pretendard-Black.otf")), hf_proj / "assets/Pretendard-Black.otf")

    comp_id = f"purehf_sec{sec_idx+1:02d}"
    showcase_dir = C.ep_dir(ep) / "showcase"
    html = _build_section_hf_html(comp_id, beats, explain_dir, showcase_dir=showcase_dir)
    (hf_proj / "index.html").write_text(html, encoding="utf-8")

    hf_cli = C.HYPERFRAMES / "node_modules" / ".bin" / "hyperframes.cmd"
    log(f"[순수HF 섹션 {sec_idx+1}] HyperFrames 30fps {len(beats)}컷 렌더 중...")
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.run(
        [str(hf_cli), "render", str(hf_proj), "-o", str(hf_master),
         "--fps", "30", "--quality", "high", "--quiet"],
        check=True,
        creationflags=flags,
    )

    # 정확한 seg_dur 길이·표준 H.264 Main yuv420p로 정규화 (실촬영 컷은 여기서 얹음)
    tmp_seg = sc_dir / "seg_tmp.mp4"
    subprocess.run(_compose_cmd(hf_master, beats, seg_dur, sc_dir, tmp_seg), check=True, creationflags=flags)
    tmp_seg.replace(seg_cache)
    seg_out = Path(seg_out)
    if seg_out.resolve() != seg_cache.resolve():
        seg_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(seg_cache, seg_out)

    trans_sec = transition_times(plan)
    fmt_counts = {}
    for b in beats:
        fmt_counts[b["format"]] = fmt_counts.get(b["format"], 0) + 1
    log(f"[순수HF 섹션 {sec_idx+1}] 완료: {len(beats)}컷 ({fmt_counts}), {seg_dur:.2f}초")
    return seg_out, trans_sec, seg_dur


def plan_stats(plans: list[dict]) -> dict:
    beats = [b for p in plans for b in p.get("beats") or []]
    fmts = [str(b.get("format") or "") for b in beats]
    return {
        "beats": len(beats),
        "stock": sum(1 for b, f in zip(beats, fmts) if f.startswith("stock") or b.get("stock_img")),
        "zoom": sum(1 for f in fmts if "zoom" in f),
        "real_clip": fmts.count("real_clip"),
        "real_photo": fmts.count("real_photo"),
        "motion_diagram": fmts.count("motion_diagram"),
        "real_assets": sorted({b["real_id"] for b in beats if b.get("real_id")}),
    }


def render_all(ep: str, section_timings: list[dict], log=print, on_progress=None) -> dict:
    """모든 섹션을 차례로 렌더하고 실제 계획에서 센 집계를 돌려준다."""
    plans = []
    for i in range(len(section_timings)):
        if on_progress:
            on_progress(i + 1, len(section_timings))
        render_section_njt(ep, i, section_timings, section_dir(ep, i) / "seg.mp4", log=log)
        plans.append(C.read_json(section_dir(ep, i) / "plan.json", {}))
    return plan_stats(plans)
