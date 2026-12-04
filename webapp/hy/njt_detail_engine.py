# -*- coding: utf-8 -*-
"""NJT_BOOK + Vox + @thedalbee 8-포맷 30fps 바이럴 리텐션 엔진 (0ms 자막 싱크 · 무반복 다중 포맷).

핵심 원칙:
1. 0ms 자막↔그래픽 밀리초 싱크: 모든 컷 경계(t0, t1)는 narration.srt 자막 큐 시작 시각에 하드컷 스냅.
   비트 내부의 강조 애니메이션(숫자 카운터, 막대그래프, 말풍선, 손그림 원, 체크마크)도
   해당 키워드가 나오는 정확한 자막 큐 오프셋(cue_offsets)에 트리거됨.
2. 8가지 이질적 화면 포맷 순환 (절대 같은 포맷·같은 배경색 연속 금지):
   - chapter_wipe : 다크 틸/앰버 챕터 전환 카드 (섹션 시작 리셋)
   - kinetic_num  : 딥 차콜(#11161D) 그리드 + 대형 카운터·키네틱 숫자 (색감 리셋)
   - data_chart   : 딥 네이비(#0F172A) Vox 스타일 막대그래프·켈빈 스펙트럼·총액 누적 차트
   - split_vs     : 50:50 좌우 분할 (좌: 움직이는 실사 영상 / 우: 자막 큐 싱크 핵심 카드·말풍선)
   - diagram      : #FAF7F0 크림 단면 일러스트 + 30fps 흐르는 화살표·손그림 원
   - diagram_zoom : 단면 일러스트 특정 핵심 부위 1.6x 매크로 줌 + 실시간 게이지/치수선
   - real_showcase: 실제 촬영 SDR 쇼케이스 움직이는 영상 (8종 원본 중복 억제)
   - stock_broll  : 생생한 실사 델리·밀키트·매장 푸드 B-roll (동적 줌인)
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import common as C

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

# 같은 주제군 대체 일러스트 (주 이미지가 전체 3회 상한에 도달하면 자동으로 같은 주제군의 다른 일러스트로 분산!)
MODE_FALLBACKS = {
    "cost_trap": ["elec_bill_shock", "hidden_fees_truck", "heavy_move"],
    "elec_bill_shock": ["cost_trap", "air_open"],
    "summer_humidity": ["summer_as", "narrow_shop_ac"],
    "heavy_move": ["cost_trap", "door_fit"],
    "air_open": ["rollscreen_breaker", "elec_bill_shock"],
    "air_closed": ["thermos_lid", "banchan_shop_open"],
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
    "heat_in": ["narrow_shop_ac", "summer_humidity"],
    "narrow_shop_ac": ["heat_in"],
    "heat_out": ["hidden_fees_truck", "compressor_warranty"],
    "drain_compare": ["floor_break"],
    "floor_break": ["drain_compare"],
    "quote_check": ["hidden_fees_truck", "cost_trap"],
    "hidden_fees_truck": ["quote_check", "cost_trap"],
    "summer_as": ["local_tech_van", "compressor_warranty", "summer_humidity"],
    "local_tech_van": ["compressor_warranty", "summer_as"],
    "compressor_warranty": ["local_tech_van", "summer_as"],
    "checklist_final": ["banchan_shop_open", "happy_owner_closing"],
    "happy_owner_closing": ["banchan_shop_open", "checklist_final"],
}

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

# 시각 검수 통과한 밝은 Unsplash 실사 사진 17종 (어두운 사진·육류 사진 0%, 주제별 1:1 매칭, 전체 최대 2회 제한!)
STOCK_BY_MODE = {
    "banchan_shop_open": ["sb_shop_open.jpg", "sb_clean_cafe_morning.jpg"],
    "happy_owner_closing": ["sb_clean_cafe_morning.jpg", "sb_shop_open.jpg"],
    "cost_trap": ["sb_invoice_desk.jpg"],
    "quote_check": ["sb_invoice_desk.jpg"],
    "hidden_fees_truck": ["sb_invoice_desk.jpg"],
    "rollscreen_breaker": ["sb_elec_panel.jpg"],
    "elec_bill_shock": ["sb_elec_panel.jpg"],
    "air_open": ["sb_open_fridge.jpg"],
    "thermos_lid": ["sb_cold_ice.jpg"],
    "air_closed": ["sb_cold_ice.jpg", "sb_deli_display.jpg"],
    "summer_humidity": ["sb_cold_ice.jpg"],
    "woodwork_measure": ["sb_wood_measure.jpg", "sb_tape_blueprint.jpg"],
    "size_guide": ["sb_tape_blueprint.jpg", "sb_wood_measure.jpg"],
    "door_fit": ["sb_tape_blueprint.jpg"],
    "ladder_truck": ["sb_wood_measure.jpg"],
    "mealkit_6500k": ["sb_salad_mealkit.jpg"],
    "light_6500": ["sb_salad_mealkit.jpg"],
    "korean_banchan_4000k": ["sb_korean_banchan.jpg", "sb_fresh_veg.jpg"],
    "light_4000": ["sb_korean_banchan.jpg", "sb_fresh_veg.jpg"],
    "home_unbox_color": ["sb_fresh_veg.jpg", "sb_korean_banchan.jpg"],
    "fried_3000k": ["sb_fried_food.jpg"],
    "light_3000": ["sb_fried_food.jpg"],
    "led_shadow": ["sb_led_display.jpg"],
    "showroom_test": ["sb_led_display.jpg"],
    "heat_out": ["sb_outdoor_ac.jpg"],
    "drain_compare": ["sb_kitchen_floor.jpg"],
    "floor_break": ["sb_kitchen_floor.jpg"],
    "heat_in": ["sb_kitchen_floor.jpg"],
    "narrow_shop_ac": ["sb_kitchen_floor.jpg"],
    "summer_as": ["sb_wrench_tools.jpg"],
    "local_tech_van": ["sb_wrench_tools.jpg"],
    "compressor_warranty": ["sb_wrench_tools.jpg"],
    "checklist_final": ["sb_deli_display.jpg", "sb_clean_cafe_morning.jpg"],
}
MAX_STOCK_USES = 2  # 실사 사진은 최대 2회(엄격 <=3)만 사용!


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


def detect_cue_mode(text: str, sec_idx: int, prev_mode: str | None) -> str:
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
    if any(k in t for k in ("투명용기", "실링팩", "샐러드", "해물", "젓갈", "셀프픽업")):
        return "mealkit_6500k"
    if any(k in t for k in ("주광색", "6000", "6500", "형광등", "창백하고")):
        return "light_6500"
    if any(k in t for k in ("집에사가서", "뚜껑을열었을")):
        return "home_unbox_color"
    if any(k in t for k in ("시금치", "무생채", "간장조림", "수십가지반찬")):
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
    if prev_mode:
        return prev_mode
    defaults = {
        0: "banchan_shop_open", 1: "checklist_final", 2: "air_open", 3: "light_4000",
        4: "heat_in", 5: "quote_check", 6: "checklist_final", 7: "checklist_final", 8: "happy_owner_closing",
    }
    return defaults.get(sec_idx, "checklist_final")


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


def _list_sdr_clips(w: Path) -> list[dict]:
    sdrs = sorted((w / "sdr").glob("*.mp4"))
    out = []
    for p in sdrs:
        try:
            dur = float(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=nw=1:nk=1", str(p)],
                    text=True,
                ).strip()
            )
        except Exception:
            dur = 5.0
        m = re.match(r"sec(\d+)_", p.name)
        sec_hint = int(m.group(1)) - 1 if m else -1
        # 원본 촬영 번호(IMG_0472 등) 추출해 같은 원본 연속 반복 방지
        m_img = re.search(r"IMG_\d+", p.name)
        src_id = m_img.group(0) if m_img else p.name
        out.append({"path": p, "name": p.name, "src_id": src_id, "dur": dur, "sec_hint": sec_hint})
    return out


def build_section_plan(
    ep: str,
    sec_idx: int,
    sec_start: float,
    seg_dur: float,
    all_cues: list[dict],
    sdr_clips: list[dict],
    global_uses: dict | None = None,
) -> dict:
    """0ms 자막 스냅 + 전체 7.2분 기준 모든 이미지·그래픽 최대 3회 엄격 상한(MAX_ASSET_USES=3) 플랜 생성."""
    if global_uses is None:
        global_uses = {}
    w = C.work_dir(ep)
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

    prev_m = None
    for c in cues:
        m = detect_cue_mode(c["text"], sec_idx, prev_m)
        c["mode"] = m
        prev_m = m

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
        beat_objs.append({
            "idx": len(beat_objs),
            "t0": round(t0, 3),
            "t1": round(t1, 3),
            "dur": round(t1 - t0, 3),
            "mode": beat_mode,
            "cues": [c["text"] for c in b_cues],
            "cue_offsets": cue_offsets,
            "_raw_cues": b_cues,
        })

    # 중복 억제 SDR 풀 (원본 IMG_ 번호 기준으로 다양하게 분산)
    unique_by_src = []
    seen_src = set()
    for s in [x for x in sdr_clips if x["sec_hint"] == sec_idx] + sdr_clips:
        if s["src_id"] not in seen_src:
            seen_src.add(s["src_id"])
            unique_by_src.append(s)
    stock_bright_dir = w / "stock_bright"
    sdr_pool = unique_by_src or sdr_clips
    sdr_cursor = sec_idx * 2
    last_fmt = None
    last_tone = None  # "graphic" | "cream" | "hero"
    used_full_diagrams = set()
    used_charts = set()
    fmt_use_count = {}

    def _tone_of(fmt: str) -> str:
        if fmt in ("chapter_wipe", "kinetic_num", "data_chart", "split_vs", "quote_card"):
            return "graphic"
        if fmt in ("diagram", "diagram_zoom"):
            return "cream"
        return "hero"

    def _can_use(key: str, cap: int = MAX_ASSET_USES) -> bool:
        return global_uses.get(key, 0) < cap

    def _mark_use(key: str) -> None:
        global_uses[key] = global_uses.get(key, 0) + 1

    def _pick_stock_photo(mode_name: str) -> str | None:
        cands = STOCK_BY_MODE.get(mode_name) or []
        if isinstance(cands, str):
            cands = [cands]
        for fn in cands:
            if (stock_bright_dir / fn).exists() and _can_use("stock:" + fn, MAX_STOCK_USES):
                return fn
        return None

    def _can_use_quote(mode_name: str) -> bool:
        bullets = SPLIT_BULLETS.get(mode_name, SPLIT_BULLETS["checklist_final"])
        qkey = "quote:" + bullets[0]
        # 텍스트 전용 카드는 전체 7.2분 중 최대 1회(중복 0%) & 총 5장 이하로 극소화!
        return global_uses.get(qkey, 0) < 1 and global_uses.get("_total_quotes", 0) < 5

    def _pick_avail_mode_img(mode_name: str) -> tuple[str, str] | None:
        """현재 모드 또는 같은 주제군 대체 모드 중 전체 3회 미만 남은 일러스트 반환."""
        for cand_m in [mode_name] + MODE_FALLBACKS.get(mode_name, []):
            sp = DIAGRAM_SPECS.get(cand_m)
            if sp and _can_use("img:" + sp[0]):
                return cand_m, sp[0]
        return None

    def _pick_hero_asset(mode_name: str) -> tuple[str, str] | None:
        hero_png = "banchan_open.png" if mode_name in ("air_open", "rollscreen_breaker") else "banchan_sliding.png"
        if not _can_use("hero:" + hero_png):
            return None
        if mode_name in ("air_open", "rollscreen_breaker"):
            prop_png = "thermometer_ice.png"
        elif mode_name in ("heat_out", "heat_in", "narrow_shop_ac"):
            prop_png = "outdoor_ac.png"
        elif mode_name in ("size_guide", "door_fit", "woodwork_measure", "ladder_truck"):
            prop_png = "tape_measure.png"
        elif mode_name in ("quote_check", "cost_trap", "hidden_fees_truck", "elec_bill_shock"):
            prop_png = "quotation_sheet.png"
        elif mode_name in ("summer_as", "compressor_warranty", "local_tech_van"):
            prop_png = "wrench_tools.png"
        else:
            prop_png = "thermometer_ice.png"
        return hero_png, prop_png

    for i, b in enumerate(beat_objs):
        mode = b["mode"]
        raw_cues = b.pop("_raw_cues")
        joined_txt = " ".join(b["cues"])
        kin = _extract_kinetic_payload(raw_cues, b["t0"])
        chart_kind = _pick_data_chart_kind(joined_txt, mode)
        avail_diag = _pick_avail_mode_img(mode)
        avail_hero = _pick_hero_asset(mode)
        avail_stock = _pick_stock_photo(mode)

        # 전체 7.2분 기준:
        # - 텍스트 포함 그래픽(차트·숫자·분할카드·인용카드·챕터)은 무조건 최대 1회(중복 0건!)
        # - 순수 이미지/일러스트/실사/누끼는 최대 3회(MAX_ASSET_USES=3) 엄격 상한!
        kin_key = ("kin:" + kin["big"]) if kin else None
        can_kin = bool(kin and _can_use(kin_key, 1))
        can_chart = bool(chart_kind and _can_use("chart:" + chart_kind, 1))
        split_title_cand = DIAGRAM_SPECS.get(avail_diag[0] if avail_diag else mode, DIAGRAM_SPECS["checklist_final"])[1].split("·")[0].strip()
        can_split = bool(avail_diag and _can_use("split:" + split_title_cand, 1))
        fmt = None

        # 1) 섹션 첫 컷: 주요 챕터는 밝은 챕터 전환 카드 (각 1회!)
        if i == 0 and sec_idx in CHAPTER_CARDS:
            fmt = "chapter_wipe"
            cc = CHAPTER_CARDS[sec_idx]
            b["chapter_tag"] = cc[0]
            b["chapter_title"] = cc[1]
            b["accent"] = cc[2]
        # 2) 인트로 첫 컷: 반찬가게 오픈 전용 일러스트!
        elif i == 0 and sec_idx == 0 and avail_diag:
            fmt = "diagram"
        # 3) 명확한 차트 데이터가 있고 아직 0회 사용(최대 1회!)이며 직전이 차트가 아니면 -> 밝은 Vox 데이터 차트!
        elif can_chart and last_fmt != "data_chart":
            fmt = "data_chart"
            b["chart_kind"] = chart_kind
        # 4) 강조 숫자가 있고 아직 0회 사용(최대 1회!)이며 직전이 숫자 카드가 아니면 -> 밝은 키네틱 숫자 카운터!
        elif can_kin and last_fmt not in ("kinetic_num", "chapter_wipe"):
            fmt = "kinetic_num"
            b["kinetic"] = kin
        # 5) 새 개념 도해가 처음 등장하고 이미지 3회 미만이면 -> 풀 단면 애니메이션 도해!
        elif avail_diag and avail_diag[0] not in used_full_diagrams and last_tone != "cream":
            fmt = "diagram"
        # 6) 그 외: 텍스트 그래픽은 1회 엄격 제한, 시각 에셋(도해·줌인·실사·쇼케이스 히어로) 최우선!
        else:
            if last_tone == "cream":
                pool = ["stock_broll", "data_chart", "showcase_hero", "split_vs", "kinetic_num", "diagram_zoom"]
            elif last_tone == "graphic":
                pool = ["diagram", "stock_broll", "diagram_zoom", "showcase_hero", "data_chart"]
            else:  # hero / stock
                pool = ["diagram", "data_chart", "split_vs", "diagram_zoom", "kinetic_num"]

            valid = []
            for cand in pool:
                if cand == last_fmt:
                    continue
                if cand == "stock_broll" and not avail_stock:
                    continue
                if cand in ("diagram", "diagram_zoom") and not avail_diag:
                    continue
                if cand == "split_vs" and not can_split:
                    continue
                if cand == "showcase_hero" and not avail_hero:
                    continue
                if cand == "kinetic_num" and not can_kin:
                    continue
                if cand == "data_chart" and not can_chart:
                    continue
                valid.append(cand)
            if valid:
                valid.sort(key=lambda c: (fmt_use_count.get(c, 0), (pool.index(c) + i + sec_idx) % len(pool)))
                fmt = valid[0]
            else:
                # 텍스트 중복 절대 금지! 가용한 실사 -> 미사용 1회 차트 -> 가용 도해/줌인 -> 전체 풀에서 3회 미만 남은 밝은 실사/도해 순!
                if avail_stock:
                    fmt = "stock_broll"
                elif can_chart:
                    fmt = "data_chart"
                    b["chart_kind"] = chart_kind
                elif avail_diag:
                    fmt = "diagram_zoom" if last_fmt == "diagram" else "diagram"
                else:
                    # 1회 미사용 차트 탐색
                    picked_fb = False
                    for fb_c in ("roadmap_4steps", "flow_airflow_vs", "gauge_heat_38c", "bar_led_brightness", "gauge_as_downtime", "flow_drain_paths", "temp_stability", "bar_sizes_4_8", "bar_door_850_1100", "bar_price_350_550", "stack_total_cost"):
                        if _can_use("chart:" + fb_c, 1):
                            fmt = "data_chart"
                            b["chart_kind"] = fb_c
                            picked_fb = True
                            break
                    if not picked_fb:
                        # 전체 밝은 실사 사진 중 3회 미만 남은 것 우선 (텍스트 중복 0%!)
                        for fn_s in ("sb_clean_cafe_morning.jpg", "sb_shop_open.jpg", "sb_deli_display.jpg", "sb_korean_banchan.jpg", "sb_salad_mealkit.jpg", "sb_fried_food.jpg", "sb_fresh_veg.jpg", "sb_kitchen_floor.jpg", "sb_outdoor_ac.jpg", "sb_tape_blueprint.jpg", "sb_wrench_tools.jpg", "sb_invoice_desk.jpg", "sb_cold_ice.jpg", "sb_led_display.jpg"):
                            if (stock_bright_dir / fn_s).exists() and _can_use("stock:" + fn_s, MAX_ASSET_USES):
                                fmt = "stock_broll"
                                avail_stock = fn_s
                                picked_fb = True
                                break
                    if not picked_fb:
                        # 전체 32종 일러스트 중 3회 미만 남은 가장 연관 높은 일러스트 사용
                        for m_fb, sp_fb in DIAGRAM_SPECS.items():
                            if _can_use("img:" + sp_fb[0], MAX_ASSET_USES):
                                fmt = "diagram" if last_fmt != "diagram" else "diagram_zoom"
                                avail_diag = (m_fb, sp_fb[0])
                                picked_fb = True
                                break
                    if not picked_fb:
                        fmt = "quote_card"

        fmt_use_count[fmt] = fmt_use_count.get(fmt, 0) + 1

        # 선택된 포맷에 맞춰 실제 에셋 확정 + 전역 카운터 차감 (텍스트류=1회, 이미지류<=3회 엄격 보장!)
        if fmt in ("diagram", "diagram_zoom", "split_vs") and avail_diag:
            mode, img_fn = avail_diag
            b["mode"] = mode
            _mark_use("img:" + img_fn)
            if fmt == "split_vs":
                _mark_use("split:" + DIAGRAM_SPECS.get(mode, DIAGRAM_SPECS["checklist_final"])[1].split("·")[0].strip())
        elif fmt == "stock_broll" and avail_stock:
            b["stock_img"] = avail_stock
            _mark_use("stock:" + avail_stock)
        elif fmt == "showcase_hero" and avail_hero:
            _mark_use("hero:" + avail_hero[0])
        elif fmt == "data_chart":
            if "chart_kind" not in b:
                b["chart_kind"] = chart_kind or "roadmap_4steps"
            _mark_use("chart:" + b["chart_kind"])
        elif fmt == "kinetic_num" and kin_key:
            _mark_use(kin_key)
        elif fmt == "quote_card":
            bullets_q = SPLIT_BULLETS.get(mode, SPLIT_BULLETS["checklist_final"])
            _mark_use("quote:" + bullets_q[0])
            _mark_use("_total_quotes")

        b["format"] = fmt
        spec = DIAGRAM_SPECS.get(mode, DIAGRAM_SPECS["checklist_final"])
        b["img"] = spec[0]
        b["label"] = spec[1]
        if "accent" not in b:
            b["accent"] = spec[2]

        if fmt == "stock_broll":
            b["stock_tag"] = b["label"].split("·")[0].strip()

        if fmt == "kinetic_num" and "kinetic" not in b:
            b["kinetic"] = kin or {
                "big": b["label"].split("·")[0].strip(),
                "sub": b["label"],
                "color": b["accent"],
                "pill": b["cues"][0][:18],
                "trig_t": 0.0,
            }
        elif fmt == "quote_card":
            # 이미지 0장 순수 밝은 에디토리얼 타이포 요약 카드 (중복 텍스트 절대 금지!)
            bullets = SPLIT_BULLETS.get(mode, SPLIT_BULLETS["checklist_final"])
            q_main = bullets[0]
            if global_uses.get("quote:" + q_main, 0) > 1:
                q_main = b["cues"][0][:24] if b.get("cues") else b["label"]
            b["quote_tag"] = b["label"].split("·")[0].strip()
            b["quote_main"] = q_main
            b["quote_sub"] = bullets[1] if len(bullets) > 1 else b["label"]
        elif fmt == "showcase_hero" and avail_hero:
            b["hero_img"] = avail_hero[0]
            b["prop_img"] = avail_hero[1]
            bullets = SPLIT_BULLETS.get(mode, SPLIT_BULLETS["checklist_final"])
            b["hero_tags"] = [
                {"t": round(k * 0.24, 3), "txt": bullets[k]}
                for k in range(min(2, len(bullets)))
            ]
        elif fmt == "split_vs":
            b["split_title"] = b["label"].split("·")[0].strip()
            bullets = SPLIT_BULLETS.get(mode, SPLIT_BULLETS["checklist_final"])
            n_items = min(2, len(bullets))
            b["split_items"] = [
                {"t": round(k * 0.24, 3), "txt": bullets[k]}
                for k in range(n_items)
            ]

        if fmt == "diagram":
            used_full_diagrams.add(mode)
        last_fmt = fmt
        last_tone = _tone_of(fmt)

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
    unsplash_dir: Path,
    showcase_dir: Path | None = None,
) -> str:
    """섹션 전체를 100% 순수 30fps HyperFrames HTML5 Canvas 컴포지션으로 일괄 컴파일한다 (0.000s 싱크 오차)."""
    img_map = {}
    for b in hf_beats:
        if b["format"] in ("diagram", "diagram_zoom", "split_vs"):
            fn = b["img"]
            if fn not in img_map and (explain_dir / fn).exists():
                img_map[fn] = _data_uri(explain_dir / fn)
        elif b["format"] == "showcase_hero" and showcase_dir:
            for k in ("hero_img", "prop_img"):
                fn = b.get(k, "")
                if fn and fn not in img_map and (showcase_dir / fn).exists():
                    img_map[fn] = _data_uri(showcase_dir / fn)
        elif b["format"] == "stock_broll":
            fn = b["stock_img"]
            if fn not in img_map and (unsplash_dir / fn).exists():
                img_map[fn] = _data_uri(unsplash_dir / fn)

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
            "stock_img": b.get("stock_img", ""),
            "stock_tag": b.get("stock_tag", ""),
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
function easeOutBack(x) {{ const t = clamp(x, 0, 1) - 1; return 1 + t*t*(2.7*t + 1.7); }}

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

function drawCover(im, zoom=1.0, panX=0, panY=0) {{
  if (!im || !im.naturalWidth) return;
  const ir = im.naturalWidth / im.naturalHeight, cr = W / H;
  let dw, dh;
  if (ir > cr) {{ dh = H * zoom; dw = dh * ir; }} else {{ dw = W * zoom; dh = dw / ir; }}
  ctx.drawImage(im, (W - dw)/2 + panX, (H - dh)/2 + panY, dw, dh);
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

function drawCheckBadge(cx, cy, r, sc, color) {{
  if (sc <= 0.01) return;
  ctx.save(); ctx.translate(cx, cy); ctx.scale(sc, sc);
  ctx.fillStyle = color; ctx.beginPath(); ctx.arc(0, 0, r, 0, Math.PI*2); ctx.fill();
  ctx.strokeStyle = '#FFF'; ctx.lineWidth = 5.5; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  ctx.beginPath(); ctx.moveTo(-r*0.42, 0); ctx.lineTo(-r*0.08, r*0.34); ctx.lineTo(r*0.44, -r*0.32); ctx.stroke();
  ctx.restore();
}}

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

  const tagP = easeOutBack(lt / 0.30);
  ctx.save(); ctx.translate(W/2, 345); ctx.scale(tagP, tagP);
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

  const sc = 0.84 + 0.16 * easeOutBack(klt / 0.34);
  ctx.save(); ctx.translate(W/2, 505); ctx.scale(sc, sc);
  const bigStr = kin.big || '';
  const fsz = bigStr.length > 9 ? 130 : (bigStr.length > 6 ? 164 : 202);
  ctx.font = `900 ${{fsz}}px "PT", sans-serif`; ctx.fillStyle = col;
  ctx.fillText(bigStr, 0, 40);
  ctx.restore();

  const bw = 600 * easeOutCubic(klt / 0.42);
  ctx.fillStyle = col; ctx.fillRect(W/2 - bw/2, 610, bw, 10);

  if (kin.pill) {{
    const pp = easeOutBack((klt - 0.16) / 0.30);
    ctx.save(); ctx.translate(W/2, 715); ctx.scale(pp, pp);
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

    const gp = easeOutBack((lt - Math.min(0.45, c2)) / 0.32);
    ctx.save(); ctx.translate(960, 450); ctx.scale(gp, gp);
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
    const sp = easeOutBack(lt / 0.36);
    ctx.save(); ctx.translate(sel.x, barY - 36); ctx.scale(sp, sp);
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
    const bp = easeOutBack((lt - 0.78) / 0.32);
    const pillTxt = '실제 최종 안착 총액 460만 원 (+110만 원 역전!)';
    ctx.font = '900 40px "PT", sans-serif';
    const pw = Math.max(880, ctx.measureText(pillTxt).width + 110);
    ctx.save(); ctx.translate(W/2, 695); ctx.scale(bp, bp);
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
      const sc = easeOutBack((lt - i * 0.16) / 0.32);
      if (i < 3 && lineP > (i + 0.5) / 3) drawChevron(x + 216, 480, 0, 18, st.col, 0.95);
      ctx.save(); ctx.translate(x, 480); ctx.scale(sc, sc);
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

    const bp = easeOutBack((lt - 0.35) / 0.32);
    ctx.save(); ctx.translate(1300, 355); ctx.scale(bp, bp);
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
    const z = 1.02 + 0.06 * easeOutCubic(lt / Math.max(0.5, b.dur || 2.5));
    const iw = im.naturalWidth, ih = im.naturalHeight;
    const scale = Math.min(820 / iw, 720 / ih) * z;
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
    const sp = easeOutBack((lt - Math.max(0, it.t)) / 0.28);
    if (sp <= 0.01) continue;
    const yy = items.length <= 2 ? (385 + i * 210) : (335 + i * 175);
    ctx.save(); ctx.translate(1415, yy); ctx.scale(sp, sp);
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

// ─────── FORMAT E: STOCK B-ROLL PHOTO (밝은 푸드·매장 사진 동적 줌 + 깔끔한 화이트 태그) ───────
function renderStockBroll(b, lt, dur) {{
  const p = dur > 0 ? lt / dur : 0;
  drawCover(IMGS[b.stock_img], 1.04 + 0.09 * easeOutCubic(p), 0, -14 * p);
  const lp = easeOutCubic(lt / 0.25);
  ctx.save(); ctx.globalAlpha = lp; ctx.translate(64, 52 + (1-lp)*12);
  ctx.font = '900 36px "PT", sans-serif';
  const lbl = b.stock_tag || b.label || '';
  const tw = ctx.measureText(lbl).width;
  ctx.shadowColor = 'rgba(15,23,42,0.18)'; ctx.shadowBlur = 20; ctx.shadowOffsetY = 6;
  ctx.fillStyle = 'rgba(255,255,255,0.94)';
  ctx.beginPath(); ctx.roundRect(0, 0, tw + 68, 68, 16); ctx.fill();
  ctx.shadowBlur = 0;
  ctx.fillStyle = b.accent || '#0D9488'; ctx.fillRect(16, 15, 8, 38);
  ctx.fillStyle = '#0F172A'; ctx.fillText(lbl, 38, 47);
  ctx.restore();
}}

// ─────── FORMAT F: CLEAN BRIGHT MACRO ZOOM (쓸데없는 중앙 원 완전 제거 + 텍스트 잘림 0%!) ───────
function renderDiagramZoom(b, lt, dur) {{
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);
  const p = dur > 0 ? lt / dur : 0;
  const m = b.mode;
  const focus = {{
    light_6500: [350, 520, 1.48],
    light_4000: [960, 520, 1.48],
    light_3000: [1560, 520, 1.48],
    heat_in:    [520, 540, 1.42],
    heat_out:   [1420, 540, 1.42],
    summer_as:  [540, 520, 1.38],
    size_guide: [1080, 520, 1.42],
    air_open:   [1060, 500, 1.36],
    air_closed: [960, 520, 1.36],
    door_fit:   [960, 520, 1.36],
  }}[m] || [960, 520, 1.32];

  const z = focus[2] + 0.10 * easeOutCubic(p);
  ctx.save();
  ctx.translate(W/2, H*0.54); ctx.scale(z, z); ctx.translate(-focus[0], -focus[1]);
  const im = IMGS[b.img];
  if (im && im.naturalWidth) ctx.drawImage(im, 0, 0, W, H);
  ctx.restore();

  // 상단 밝은 반투명 크림 헤더 바 + 자동 너비 측정 배지 (절대 짤리지 않음, 쓸데없는 중앙 동그라미 0!)
  ctx.fillStyle = 'rgba(250, 247, 240, 0.94)';
  ctx.fillRect(0, 0, W, 102);
  ctx.strokeStyle = '#E5DFD3'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(0, 102); ctx.lineTo(W, 102); ctx.stroke();

  const lp = easeOutCubic(lt / 0.25);
  ctx.save(); ctx.globalAlpha = lp; ctx.translate(74, 28 + (1-lp)*8);
  ctx.fillStyle = b.accent || '#0D9488'; ctx.fillRect(0, 6, 8, 40);
  ctx.font = '900 36px "PT", sans-serif'; ctx.fillStyle = '#0F172A';
  ctx.fillText(b.label || '', 22, 39);
  ctx.restore();
}}

// ─────── FORMAT G: FULL EDITORIAL DIAGRAM + PIXEL-VERIFIED OVERLAYS ───────
function drawDiagramOverlay(mode, lt) {{
  if (mode === 'cost_trap') {{
    // 좌측 금 간 저가 쇼케이스 + 수리비 청구서 더미만 정확히 빨간 원 강조 (우측 정상 제품엔 이미 그림 체크마크 존재)
    drawHandCircle(485, 575, 290, 265, easeOutCubic((lt - 0.2)/0.65), '#DC2626', 8);
  }}
  else if (mode === 'air_open') {{
    const coldPaths = [
      [{{x:1010,y:175}}, {{x:1015,y:390}}, {{x:1060,y:660}}, {{x:1350,y:925}}],
      [{{x:1055,y:175}}, {{x:1065,y:405}}, {{x:1115,y:675}}, {{x:1375,y:860}}],
      [{{x:1088,y:175}}, {{x:1095,y:370}}, {{x:1100,y:580}}, {{x:1145,y:765}}],
    ];
    for (let pIdx = 0; pIdx < coldPaths.length; pIdx++) {{
      const [p0, p1, p2, p3] = coldPaths[pIdx];
      for (let k = 0; k < 6; k++) {{
        const u = ((lt * 0.78 + k / 6 + pIdx * 0.11) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u), ang = bezierTangent(p0, p1, p2, p3, u), fade = Math.sin(u*Math.PI);
        drawGlowingDot(pt.x, pt.y, 13, 'rgba(56,189,248,0.65)', fade*0.85);
        drawChevron(pt.x, pt.y, ang, 18, '#0284C7', fade*0.96);
      }}
    }}
    const warmPaths = [
      [{{x:1415,y:365}}, {{x:1320,y:335}}, {{x:1240,y:390}}, {{x:1135,y:365}}],
      [{{x:1415,y:505}}, {{x:1285,y:460}}, {{x:1175,y:535}}, {{x:970,y:460}}],
      [{{x:1415,y:630}}, {{x:1320,y:605}}, {{x:1235,y:645}}, {{x:1145,y:625}}],
    ];
    for (let wIdx = 0; wIdx < warmPaths.length; wIdx++) {{
      const [p0, p1, p2, p3] = warmPaths[wIdx];
      for (let k = 0; k < 4; k++) {{
        const u = ((lt * 0.9 + k / 4 + wIdx * 0.17) % 1.0);
        const pt = bezier(p0, p1, p2, p3, u), ang = bezierTangent(p0, p1, p2, p3, u), fade = Math.sin(u*Math.PI);
        drawGlowingDot(pt.x, pt.y, 13, 'rgba(239,68,68,0.55)', fade*0.85);
        drawChevron(pt.x, pt.y, ang, 18, '#DC2626', fade*0.96);
      }}
    }}
    drawHandCircle(1065, 510, 145, 115, easeOutCubic((lt - 0.25)/0.65), '#DC2626');
  }}
  else if (mode === 'air_closed') {{
    const loops = [{{cx:885,cy:350,rx:165,ry:52}},{{cx:885,cy:550,rx:165,ry:52}},{{cx:885,cy:760,rx:165,ry:58}}];
    for (let lIdx = 0; lIdx < loops.length; lIdx++) {{
      const lp = loops[lIdx];
      for (let k = 0; k < 5; k++) {{
        const a = (lt * 2.3 + k*(Math.PI*2/5) + lIdx*0.6);
        const x = lp.cx + Math.cos(a)*lp.rx, y = lp.cy + Math.sin(a)*lp.ry;
        drawGlowingDot(x, y, 12, 'rgba(14,165,233,0.6)', 0.82);
        drawChevron(x, y, Math.atan2(Math.cos(a)*lp.ry, -Math.sin(a)*lp.rx), 16, '#0284C7', 0.95);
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
        drawGlowingDot(x, y, 13, 'rgba(239,68,68,0.55)', fade*0.82);
        drawChevron(x, y, ang, 16, '#DC2626', fade*0.95);
      }}
    }}
    const barP = easeOutCubic((lt - 0.2)/0.6);
    if (barP > 0) {{ ctx.save(); ctx.strokeStyle='#0D9488'; ctx.lineWidth=8; ctx.lineCap='round'; ctx.beginPath(); ctx.moveTo(1128,220); ctx.lineTo(1128,220+685*barP); ctx.stroke(); ctx.restore(); }}
  }}
  else if (mode === 'rollscreen_breaker') {{
    // 정확히 그려진 롤스크린 하강 화살표(x=1225) 위로 파란 하강 쉐브론 + 우측 빨간 차단기 스위치(1535, 415) 펄스!
    for (let k=0;k<4;k++) {{ const u=(lt*0.85+k*0.25)%1.0; drawChevron(1225, 255+u*280, Math.PI/2, 16, '#0284C7', Math.sin(u*Math.PI)*0.95); }}
    drawPulseRing(1535, 415, 26, lt, '#DC2626');
  }}
  else if (mode === 'rear_service') {{
    // 쓸데없는 중앙 원 제거 -> 좌측 손님 동선(녹색)과 우측 직원 보충(파란색) 방향에만 깔끔한 화살표 펄스!
    for (let k=0;k<3;k++) {{
      const u = (lt*0.8 + k/3)%1.0, fade = Math.sin(u*Math.PI);
      drawChevron(390 + u*170, 540, 0, 15, '#0D9488', fade*0.92);
      drawChevron(1660 - u*150, 540, Math.PI, 15, '#0284C7', fade*0.92);
    }}
  }}
  else if (mode === 'size_guide') {{
    // 3번째 주력 6자 쇼케이스(1090, 545)에만 정확히 강조 원!
    drawHandCircle(1090, 545, 210, 275, easeOutCubic((lt-0.2)/0.65), '#0D9488', 7.5);
  }}
  else if (mode === 'door_fit') {{
    // 출입문 좌/우 실제 충돌 폭발 지점(580, 795 / 1045, 795)에만 빨간 펄스 링! (쇼케이스 중앙 가림 제거)
    drawPulseRing(580, 795, 34, lt, '#DC2626');
    drawPulseRing(1045, 795, 34, lt + 0.35, '#DC2626');
  }}
  else if (mode === 'light_6500' || mode === 'light_4000' || mode === 'light_3000') {{
    const activeCol = mode === 'light_6500' ? 0 : (mode === 'light_4000' ? 1 : 2);
    const colColors = ['#0284C7', '#0D9488', '#D97706'], colW = W/3;
    for (let c=0;c<3;c++) if (c!==activeCol) {{ ctx.fillStyle='rgba(250,247,240,0.56)'; ctx.fillRect(c*colW, 40, colW, H-80); }}
    const ax = activeCol*colW + colW*0.5;
    drawChevron(ax, 195 + Math.sin(lt*7.5)*10, Math.PI/2, 22, colColors[activeCol], 0.95);
    // 정확히 실제 반찬 트레이 영역(y=650)에 맞춰 강조 원!
    drawHandCircle(ax, 660, 255, 235, easeOutCubic((lt-0.2)/0.65), colColors[activeCol], 7.5);
  }}
  else if (mode === 'led_shadow') {{
    // 좌측 어두운 아랫단 그늘(510, 755) 빨간 펄스 + 우측 3단 선반 LED 황금 빛줄기 (반찬통 위 체크마크 완전 제거!)
    drawPulseRing(510, 755, 52, lt, '#DC2626');
    const shelfY = [135, 425, 695];
    for (let i=0;i<shelfY.length;i++) {{
      const p = easeOutCubic((lt - 0.15 - i*0.16)/0.4);
      if (p > 0) {{
        ctx.save(); ctx.strokeStyle='#F59E0B'; ctx.lineWidth=8; ctx.lineCap='round'; ctx.globalAlpha=0.88;
        ctx.beginPath(); ctx.moveTo(1035, shelfY[i]); ctx.lineTo(1035 + 755*p, shelfY[i]); ctx.stroke(); ctx.restore();
      }}
    }}
  }}
  else if (mode === 'heat_in' || mode === 'heat_out') {{
    const isOut = (mode === 'heat_out');
    ctx.fillStyle = 'rgba(250,247,240,0.50)';
    ctx.fillRect(isOut ? 0 : W*0.51, 40, W*0.49, H-80);
    if (!isOut) {{
      for (let c=0;c<3;c++) for (let k=0;k<4;k++) {{
        const u = (lt*0.88 + k*0.25 + c*0.15)%1.0, fade = Math.sin(u*Math.PI);
        drawChevron(350+c*160+Math.sin(u*9+c)*18, 760-u*420, -Math.PI/2, 16, '#DC2626', fade*0.94);
      }}
      drawHandCircle(485, 585, 240, 225, easeOutCubic((lt-0.2)/0.65), '#DC2626', 7.5);
    }} else {{
      // 구리 배관을 따라 실외기로 배출되는 청록 화살표 + 실외기 위 깔끔한 체크마크
      for (let k=0;k<5;k++) {{
        const u = (lt*0.92 + k/5)%1.0, fade = Math.sin(u*Math.PI);
        drawChevron(1260+u*360, 745 - u*95, -0.25, 16, '#0D9488', fade*0.95);
      }}
      drawCheckBadge(1715, 445, 30, easeOutBack((lt-0.35)/0.3), '#0D9488');
    }}
  }}
  else if (mode === 'drain_compare') {{
    // 좌측 자동 증발 물받이(555, 735) 앰버 펄스 + 우측 실제 바닥 배수 호스 경로 따라 파란 물방울 화살표!
    drawPulseRing(555, 735, 36, lt, '#D97706');
    const hp0={{x:1285,y:665}}, hp1={{x:1290,y:760}}, hp2={{x:1430,y:770}}, hp3={{x:1445,y:890}};
    for (let k=0;k<5;k++) {{
      const u = (lt*0.95 + k/5)%1.0, fade = Math.sin(u*Math.PI);
      const pt = bezier(hp0, hp1, hp2, hp3, u), ang = bezierTangent(hp0, hp1, hp2, hp3, u);
      drawGlowingDot(pt.x, pt.y, 11, 'rgba(2,132,199,0.58)', fade*0.85);
      drawChevron(pt.x, pt.y, ang, 14, '#0284C7', fade*0.96);
    }}
  }}
  else if (mode === 'quote_check') {{
    // 정확히 클립보드 안의 실제 체크박스 5칸(x=745, y=360..760)에 순차적으로 초록 체크!
    const boxY = [360, 460, 560, 660, 760];
    for (let i=0;i<boxY.length;i++) drawCheckBadge(745, boxY[i], 20, easeOutBack((lt-0.1-i*0.2)/0.25), '#0D9488');
  }}
  else if (mode === 'summer_as') {{
    // 좌측 폭염 태양·경고(455, 225) 빨간 펄스 + 우측 출장 AS 밴 위(1555, 215) 체크마크 (사람/쇼케이스 위 화살표 완전 제거!)
    drawPulseRing(455, 225, 42, lt, '#DC2626');
    drawCheckBadge(1555, 215, 28, easeOutBack((lt-0.35)/0.3), '#0D9488');
  }}
  else if (mode === 'checklist_final') {{
    // 정확히 5개 동그라미 아이콘 상단 중앙(x=295, 625, 960, 1295, 1625, y=375)에 정렬!
    const stepX = [295, 625, 960, 1295, 1625];
    for (let i=0;i<5;i++) drawCheckBadge(stepX[i], 375, 24, easeOutBack((lt-0.1-i*0.18)/0.26), '#0D9488');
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

  // Main graphic showcase cutout (smooth spring pop-in + gentle living hover!)
  const im = IMGS[b.hero_img];
  if (im && im.naturalWidth) {{
    const scIn = 0.88 + 0.12 * easeOutBack(lt / 0.42);
    const hoverY = Math.sin(lt * 3.0) * 7;
    const scale = Math.min(640 / im.naturalWidth, 640 / im.naturalHeight) * scIn;
    const dw = im.naturalWidth * scale, dh = im.naturalHeight * scale;
    ctx.save();
    ctx.shadowColor = 'rgba(15,23,42,0.16)'; ctx.shadowBlur = 34; ctx.shadowOffsetY = 16;
    ctx.drawImage(im, 500 - dw/2, 490 - dh/2 + hoverY, dw, dh);
    ctx.restore();
  }}

  // Companion floating graphic prop badge (top-right of showcase arch)
  const propIm = IMGS[b.prop_img];
  if (propIm && propIm.naturalWidth) {{
    const pp = easeOutBack((lt - 0.18) / 0.36);
    ctx.save();
    ctx.translate(790, 255 + Math.cos(lt * 3.4) * 6); ctx.scale(pp, pp);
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
    const tp = easeOutBack((lt - Math.max(0, tg.t)) / 0.28);
    if (tp <= 0.01) continue;
    const yy = tags.length <= 2 ? (385 + i * 210) : (335 + i * 172);
    ctx.save(); ctx.translate(1405, yy); ctx.scale(tp, tp);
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
  const tp = easeOutBack(lt / 0.3);
  ctx.save(); ctx.translate(310, 315); ctx.scale(tp, tp);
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

  // Smooth crisp entrance motion on every beat boundary (0.18s silky scale-in, 0ms lag!)
  const enterP = easeOutCubic(lt / 0.18);
  ctx.save();
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);
  const enterSc = 0.985 + 0.015 * enterP;
  ctx.translate(W/2, H/2); ctx.scale(enterSc, enterSc); ctx.translate(-W/2, -H/2);

  if (f === 'chapter_wipe') renderChapterWipe(b, lt);
  else if (f === 'kinetic_num') renderKineticNum(b, lt);
  else if (f === 'data_chart') renderDataChart(b, lt);
  else if (f === 'quote_card') renderQuoteCard(b, lt);
  else if (f === 'split_vs') renderSplitRight(b, lt);
  else if (f === 'showcase_hero') renderShowcaseHero(b, lt, b.dur);
  else if (f === 'stock_broll') renderStockBroll(b, lt, b.dur);
  else if (f === 'diagram_zoom') renderDiagramZoom(b, lt, b.dur);
  else {{
    // 상단 110px 깔끔한 크림 헤더 여백 확보(scale 0.85, y=54%) -> 좌상단 라벨이 일러스트와 절대 겹치지 않음!
    ctx.fillStyle = '#FAF7F0'; ctx.fillRect(0, 0, W, H);
    const zoom = 0.85 + 0.038 * (b.dur > 0 ? lt / b.dur : 0);
    ctx.save(); ctx.translate(W/2, H*0.545); ctx.scale(zoom, zoom); ctx.translate(-W/2, -H/2);
    const im = IMGS[b.img];
    if (im && im.naturalWidth) ctx.drawImage(im, 0, 0, W, H);
    drawDiagramOverlay(b.mode, lt);
    ctx.restore();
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


def render_section_njt(
    ep: str,
    sec_idx: int,
    section_timings: list[dict],
    seg_out: Path,
    log=print,
) -> tuple[Path, list[float], float]:
    """단일 섹션의 8-포맷 0ms 자막싱크 30fps 세그먼트를 정확히 seg_dur 길이로 렌더링한다."""
    w = C.work_dir(ep)
    explain_dir = w / "explain_cards"
    unsplash_dir = w / "stock_bright"
    sc_dir = w / "njt_detail" / f"sec_{sec_idx+1:02d}"
    sc_dir.mkdir(parents=True, exist_ok=True)

    t_info = section_timings[sec_idx]
    sec_start = float(t_info.get("start_sec", 0.0))
    if sec_idx + 1 < len(section_timings):
        seg_dur = float(section_timings[sec_idx + 1]["start_sec"]) - sec_start
    else:
        seg_dur = float(t_info.get("duration_sec", 20.0))
    seg_dur = max(1.0, round(seg_dur, 3))

    all_cues = _parse_srt(w / "narration.srt")
    sdr_clips = _list_sdr_clips(w)
    # 전체 9개 섹션(0..sec_idx)에 걸쳐 결정론적 전역 에셋 카운터를 누적해 모든 이미지·그래픽 최대 3회(MAX_ASSET_USES=3) 엄격 보장!
    global_uses: dict[str, int] = {}
    plan = None
    for s_i in range(sec_idx + 1):
        si_info = section_timings[s_i]
        si_start = float(si_info.get("start_sec", 0.0))
        if s_i + 1 < len(section_timings):
            si_dur = float(section_timings[s_i + 1]["start_sec"]) - si_start
        else:
            si_dur = float(si_info.get("duration_sec", 20.0))
        si_dur = max(1.0, round(si_dur, 3))
        plan = build_section_plan(ep, s_i, si_start, si_dur, all_cues, sdr_clips, global_uses=global_uses)
    (sc_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")

    beats = plan["beats"]
    # 100% 순수 HyperFrames 30fps 단일 컴포지션 렌더링 (공장 실사 0%, 0.000s 프레임 정확 싱크!)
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
    html = _build_section_hf_html(comp_id, beats, explain_dir, unsplash_dir, showcase_dir=showcase_dir)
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

    # 정확한 seg_dur 길이·표준 H.264 Main yuv420p로 정규화 (멀티클립 concat 오차 0.000s!)
    seg_out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(hf_master),
        "-vf", f"trim=0:{seg_dur:.4f},setpts=PTS-STARTPTS,fps=30,setsar=1,format=yuv420p",
        "-c:v", "libx264", "-profile:v", "main", "-level", "4.1", "-pix_fmt", "yuv420p",
        "-preset", "veryfast", "-crf", "18", "-r", "30",
        str(seg_out),
    ]
    subprocess.run(cmd, check=True, creationflags=flags)

    trans_sec = [float(b["t0"]) for b in beats[1:] if b["format"] in ("chapter_wipe", "kinetic_num", "data_chart")]
    fmt_counts = {}
    for b in beats:
        fmt_counts[b["format"]] = fmt_counts.get(b["format"], 0) + 1
    log(f"[순수HF 섹션 {sec_idx+1}] 완료: {len(beats)}컷 ({fmt_counts}), {seg_dur:.2f}초")
    return seg_out, trans_sec, seg_dur
