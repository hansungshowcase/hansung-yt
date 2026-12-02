# -*- coding: utf-8 -*-
"""에피소드 주제 의도(Intent) × 장비군(Category) 자동 분류 라우터.
기계적인 ①②③④ 목차 강제를 배제하고, 주제에 맞는 검증된 팩트 팩과 도메인 경계만 깔끔하게 설정하여
작가가 시청자의 시간순 현장 여정과 질문 연쇄(Curiosity Chain)로 자유롭게 서사를 구성하도록 돕는다."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class EpisodeRoute:
    intent_mode: str          # NEW_BUYING | CARE_SAVING | USED_BUYING | SPECIAL_AGING | CATEGORY_COMPARE
    category: str             # meat_counter | meat_aging | open_multideck | cafe_bakery | general_commercial
    fact_packs: tuple
    forbid_used_market: bool
    forbid_usage_tips: bool
    forbid_buying_prices: bool
    cross_banned: tuple
    must_include_guide: str


def classify_episode(keyword: str, notes: str = "") -> EpisodeRoute:
    kw = (keyword or "").strip()
    full = f"{kw} {(notes or '').strip()}"

    target_for_cat = kw if kw else full
    if re.search(r"숙성고|드라이에이징|웻에이징|빙온", target_for_cat):
        cat = "meat_aging"
        packs = ["common_core", "meat_aging"]
        cross_banned = ("생크림", "케이크", "마카롱", "반찬통")
    elif re.search(r"카페|제과|케이크|베이커리|디저트|마카롱|음료", target_for_cat):
        cat = "cafe_bakery"
        packs = ["common_core", "cafe_bakery"]
        cross_banned = ("정육 전용", "핏물", "마블링", "한우", "돼지고기", "생고기", "덩어리 재고")
    elif re.search(r"다단|오픈형|오픈쇼케이스|반찬|밀키트|마트", full):
        if re.search(r"앞문|미닫이|슬라이딩|유리문|도어형", full):
            cat = "sliding_multideck"
            packs = ["common_core", "sliding_multideck", "open_multideck"]
        else:
            cat = "open_multideck"
            packs = ["common_core", "open_multideck", "sliding_multideck"]
        cross_banned = ("케이크", "드라이에이징", "원육", "마블링", "핏물")
    elif re.search(r"정육|식육|한우|한돈|고기|평대", full):
        cat = "meat_counter"
        packs = ["common_core", "meat_counter"]
        cross_banned = ("생크림", "케이크", "마카롱")
    else:
        cat = "general_commercial"
        packs = ["common_core", "meat_counter"]
        cross_banned = ()

    if re.search(r"중고|폐업|직거래|리퍼", kw):
        packs = list(dict.fromkeys(packs + ["used_check"]))
        return EpisodeRoute(
            intent_mode="USED_BUYING",
            category=cat,
            fact_packs=tuple(packs),
            forbid_used_market=False,
            forbid_usage_tips=True,
            forbid_buying_prices=False,
            cross_banned=cross_banned,
            must_include_guide=(
                "중고 구매 전용 편: 중고 매장에 발을 들이는 순간부터 명판 연식·모터 수명 확인, 20분 실가동 테스트, "
                "부대비용 합산 신품 50% 손익 계산, 단기 보증의 함정까지 구매자의 발걸음 순서대로 풀어내라."
            ),
        )

    if re.search(r"관리|청소|절전|전기세 줄|성에 제거|결로 해결|고장 예방|사용법", kw):
        packs = list(dict.fromkeys(["care_summer", "common_core"] + packs))
        return EpisodeRoute(
            intent_mode="CARE_SAVING",
            category=cat,
            fact_packs=tuple(packs),
            forbid_used_market=True,
            forbid_usage_tips=False,
            forbid_buying_prices=True,
            cross_banned=cross_banned,
            must_include_guide=(
                "매장 사용·관리·절전 편 (신품 구매 가격표·중고 거래 제외): 여름철 매장 현장에서 겪는 열기·성에·결로·전기세 문제를 "
                "방열핀 통풍, 냉기 순환, 안전한 해동법, 기사 호출 기준의 현장 이야기로 풀어내라."
            ),
        )

    if cat == "meat_aging":
        return EpisodeRoute(
            intent_mode="SPECIAL_AGING",
            category=cat,
            fact_packs=tuple(packs),
            forbid_used_market=True,
            forbid_usage_tips=True,
            forbid_buying_prices=False,
            cross_banned=cross_banned,
            must_include_guide=(
                "숙성고 신품 선택 편 (중고·일상 청소 제외): 일반 쇼케이스와 숙성고의 육즙 차이부터 "
                "웻에이징과 드라이에이징의 수율·단가 계산, 홀 전시형 vs 주방형 선택, 사후 정밀 수리망까지 구매자의 고민 흐름을 따라 풀어내라."
            ),
        )

    intent = "CATEGORY_COMPARE" if re.search(r"비교|차이|vs", kw, re.I) else "NEW_BUYING"
    return EpisodeRoute(
        intent_mode=intent,
        category=cat,
        fact_packs=tuple(packs),
        forbid_used_market=True,
        forbid_usage_tips=True,
        forbid_buying_prices=False,
        cross_banned=cross_banned,
        must_include_guide=(
            "새 쇼케이스 구매·선택 가이드 (중고 이야기·일상 청소법 완전 제외): "
            "주제 키워드의 핵심 궁금증에 정면으로 답하되, 인테리어 공사 전 치수·역할 설계부터 매장 현장의 사양 갈림길, "
            "손님 눈에 보이는 외관·재질, 계약 직전 총액과 폭염 수리 확인까지 구매자의 시간순 의사결정 흐름을 따라 이야기를 엮어라."
        ),
    )
