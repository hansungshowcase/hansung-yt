# -*- coding: utf-8 -*-
"""통합 스튜디오 JS 문법 · 고정 댓글 기본값 · 2~3줄 설명란 · 차기 회차 기본 엔진 불변식 검증."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))

import server as SRV  # noqa: E402
from unittest import mock  # noqa: E402
from hy import common as C, episodes as E, generator as G, golden as GD, hf_scene as HF, router as RT, rules as R, skills as SK, stages as S, youtube as Y  # noqa: E402


class StudioPipelineInvariantsTest(unittest.TestCase):
    def test_rendered_studio_scripts_have_valid_js_syntax(self):
        html = SRV.render_unified_episode("ep01")
        scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
        self.assertGreaterEqual(len(scripts), 2)
        with tempfile.TemporaryDirectory() as td:
            for i, code in enumerate(scripts):
                p = Path(td) / f"inline_{i}.js"
                p.write_text(code, encoding="utf-8")
                r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"JS syntax error in <script> #{i}: {r.stderr}")

    def test_default_pinned_comment_locked(self):
        self.assertIn("pf.kakao.com/_wxlvAn/friend", SK.DEFAULT_PINNED_COMMENT)
        self.assertIn("https://hansungshowcase.kr/", SK.DEFAULT_PINNED_COMMENT)
        pkg = SK.build_youtube_metadata_from_skills(
            "ep99", "정육평대 쇼케이스 고르는 법", "정육평대 쇼케이스",
            [{"title": "1. 대면형 비교", "speech": "대면형과 오픈형을 비교합니다."}],
        )
        self.assertEqual(pkg["comment"], SK.DEFAULT_PINNED_COMMENT)

    def test_description_readable_preserves_contiguous_chapters(self):
        raw = (
            "첫 번째 긴 도입 문장으로 반찬쇼케이스 구매 전에 반드시 알아야 할 가격과 사양의 핵심 차이를 짚어 드립니다. "
            "두 번째 도입 문장으로 계약서 도장 찍기 전에 놓치기 쉬운 추가 비용을 정리합니다. "
            "세 번째 문장으로 여름철 고장을 막는 방법까지 한 번에 알려 드립니다. "
            "네 번째 문장도 읽기 편하게 두세 줄 단위로 끊어져야 합니다.\n\n"
            "[영상 핵심 정리]\n"
            "✔ 앞문 미닫이 vs 오픈형: 반찬이 마르지 않고 전기세를 아끼려면 앞문 미닫이형을 기본으로 잡고 인테리어 목공 전에 반입 동선부터 확인하세요.\n\n"
            "[타임라인 챕터]\n00:00 시작\n01:15 본론\n03:40 마무리\n\n"
            "#태그1 #태그2 #태그3 #태그4"
        )
        fmt = SK.format_youtube_description_readable(raw)
        self.assertIn("[타임라인 챕터]\n00:00 시작\n01:15 본론\n03:40 마무리", fmt)
        self.assertEqual(SK.format_youtube_description_readable(fmt), fmt)
        for blk in fmt.split("\n\n"):
            if blk.startswith("[타임라인") or re.match(r"^\d{1,2}:\d{2}", blk):
                continue
            self.assertLessEqual(len(blk.splitlines()), 3, f"Non-timeline block exceeded 3 lines:\n{blk}")
            for ln in blk.splitlines():
                if ln.startswith(("#", "[")) or re.match(r"^\d{1,2}:\d{2}", ln):
                    continue
                self.assertLessEqual(len(ln), SK.KO_LINE_HARD, f"Line too wide for mobile: {ln}")

        # 결정론적 SEO 빌더가 본론 구어 도입 멘트('세 번째는 ~입니다')를 그대로 설명란에 노출하지 않는지 검증
        det_pkg = SK.build_youtube_metadata_from_skills(
            "ep02",
            "반찬쇼케이스 아무 데서나 사면 한여름에 반찬 통째로 버립니다",
            "반찬쇼케이스",
            [{"idx": sc["idx"], "title": sc["heading"], "speech": sc["dialogue"]} for sc in S._parse_script_sections_full(E.read_script("ep02"))],
        )
        for bad_intro in ("첫 번째는 ", "두 번째는 ", "세 번째는 ", "네 번째는 ", "대표님, 똑같은"):
            self.assertNotIn(bad_intro, det_pkg["description"])

    def test_mobile_preserves_already_formatted(self):
        txt = (
            "반찬쇼케이스를 알아보면\n"
            "견적이 제각각이라 헷갈립니다.\n\n"
            "계약서에 도장 찍기 전에\n"
            "꼭 확인할 기준을 정리했습니다.\n"
            "끝까지 보시면 도움이 됩니다.\n\n"
            "[영상 핵심 정리]\n\n"
            "✔ 앞문 미닫이형 기본\n"
            "반찬 마름과 전기세를 줄이려면\n"
            "앞문 미닫이형을 먼저 보세요.\n\n"
            "✔ 반입 동선 확인\n"
            "목공 전에 출입문 폭과\n"
            "반입 동선을 꼭 재 두세요.\n\n"
            "[타임라인 챕터]\n00:00 시작\n01:15 본론\n03:40 마무리\n\n"
            "#반찬쇼케이스 #쇼케이스 #창업\n#매장창업 #한성쇼케이스"
        )
        self.assertEqual(SK.format_youtube_description_readable(txt), txt)

    def test_mobile_no_dangling_dependent_noun(self):
        fmt = SK.format_youtube_description_readable(
            "사장님이 매장에 맞는 쇼케이스를 스스로 고를 수 있게 계약 전 확인 기준을 전부 정리해 드립니다."
        )
        for ln in fmt.splitlines():
            if not ln:
                continue
            self.assertFalse(ln.endswith("수"), fmt)
            self.assertFalse(ln.startswith("있게"), fmt)
            self.assertLessEqual(len(ln), SK.KO_LINE_HARD, fmt)

    def test_mobile_takeaway_item_three_lines(self):
        raw = (
            "✔ 앞문 미닫이 vs 오픈형: 반찬이 마르지 않고 전기세를 아끼려면 앞문 미닫이형을 "
            "기본으로 잡고 인테리어 목공 전에 반입 동선부터 확인하세요."
        )
        fmt = SK.format_youtube_description_readable(raw)
        first = fmt.split("\n\n")[0].splitlines()
        self.assertEqual(first[0], "✔ 앞문 미닫이 vs 오픈형")
        self.assertLessEqual(len(first), 3, fmt)
        for blk in fmt.split("\n\n"):
            self.assertLessEqual(len(blk.splitlines()), 3, fmt)
            for ln in blk.splitlines():
                self.assertLessEqual(len(ln), SK.KO_LINE_HARD, fmt)
        self.assertEqual(SK.format_youtube_description_readable(fmt), fmt)

    def test_future_episode_defaults(self):
        self.assertEqual(S._visual_engine("ep_future_default"), "collage")
        self.assertEqual(G.VIDEO_EDIT_MODEL, "claude-opus-5-5")
        self.assertEqual(Y.HANSUNG_YT_POSTY_ID, "cmx5eiii20084p88w3j269de3")
        self.assertEqual(Y.HANSUNG_YT_GOOGLE_EMAIL, "qhdl30@gmail.com")

    def test_takeaway_items_mobile_complete(self):
        self.assertEqual(SK._shorten_ko_title("앞문 미닫이 vs 오픈형 선택과 목공 전 기성 규격 맞추는 법"), "앞문 미닫이 vs 오픈형 선택")
        self.assertEqual(
            SK._shorten_ko_title("좁은 가게 찜통 만드는 실외기 위치(내치형 vs 외치형)와 배수 방식 선택법"),
            "좁은 가게 찜통 만드는 실외기 위치",
        )
        self.assertTrue(SK._shorten_ko_title("반찬가게에서 많이 찾는 앞문 미닫이 추천하는기준설명서").endswith("미닫이"))
        desc = SK.build_youtube_metadata_from_skills(
            "ep02",
            "반찬쇼케이스 아무 데서나 사면 한여름에 반찬 통째로 버립니다",
            "반찬쇼케이스",
            [{"idx": sc["idx"], "title": sc["heading"], "speech": sc["dialogue"]} for sc in S._parse_script_sections_full(E.read_script("ep02"))],
        )["description"]
        blocks = desc.split("\n\n")
        seen = 0
        for bi, blk in enumerate(blocks):
            lines = blk.splitlines()
            if not lines or not lines[0].startswith("✔"):
                continue
            seen += 1
            self.assertLessEqual(len(lines[0]), SK.KO_LINE_HARD, lines[0])
            body_txt = " ".join(lines[1:]).strip()
            # 긴 완결 문장은 ✔가 아닌 다음 블록들로 이어지므로 문장이 끝날 때까지 모은다
            j = bi + 1
            while body_txt and not re.search(r"[.?!]$", body_txt):
                nxt = blocks[j] if j < len(blocks) else ""
                self.assertTrue(nxt and not nxt.lstrip().startswith(("✔", "[", "#")), f"문장이 끊김: {blk}")
                body_txt = (body_txt + " " + " ".join(nxt.splitlines())).strip()
                j += 1
            self.assertTrue(body_txt, blk)
            self.assertNotRegex(body_txt, r"(?:이고|하고|시고|이며|하며|는데|지만|거나)\.$", blk)
        self.assertGreaterEqual(seen, 1)
        for cut in ("가둬.", "외치형을.", "안착비까지 다."):
            self.assertNotIn(cut, desc)

    def test_title_scorer_penalizes_cliches_and_enforces_diversity(self):
        prev = ["반찬쇼케이스 본체값만 보고 계약하면 설치 날 돈 더 냅니다, 확인할 4가지"]
        raw = [
            "반찬쇼케이스 본체값만 보고 계약하면 설치 날 돈 더 냅니다, 확인할 4가지",
            "반찬쇼케이스 구매 전 주의사항 4가지 필수 체크",
            "'사장님, 그 가격엔 기계만 갑니다' 반찬쇼케이스 견적서 속 숨은 함정",
            "냉장고를 들였는데 왜 가게가 더워질까? 반찬쇼케이스 고를 때 놓치는 것",
            "문 달면 손님이 안 연다던데? 오픈형 대신 미닫이 반찬쇼케이스로 바꾸는 이유",
            "목공 끝나고 부르면 이미 늦었습니다, 반찬쇼케이스 돈 아끼는 계약 순서",
            "겉은 똑같은 여섯 자 반찬쇼케이스, 반찬 선도와 수명이 갈리는 진짜 기준",
        ]
        scored = SK.score_and_filter_titles_with_skills(raw, keyword="반찬쇼케이스", previous_titles=prev, target_count=5)
        titles = [x["title"] for x in scored]
        self.assertEqual(len(titles), 5)
        self.assertNotIn(prev[0], titles)
        self.assertNotIn("반찬쇼케이스 구매 전 주의사항 4가지 필수 체크", titles)
        kw_starts = sum(1 for t in titles if t.startswith("반찬쇼케이스"))
        self.assertLessEqual(kw_starts, 2)

    def test_loss_aversion_skills_wired_and_noun_ending_cliches_blocked(self):
        bundle = SK.get_feature_skill_bundle("title_hook")
        self.assertEqual(
            bundle["skills"][:4],
            ["ad-loss-aversion", "ad-hook-system", "copy-that-sells", "human-tone-writing"],
        )
        for sname in ("ad-loss-aversion", "ad-hook-system", "copy-that-sells", "human-tone-writing"):
            doc = SK.load_skill_doc(sname)
            self.assertTrue(doc["exists"], f"Missing marketing skill: {sname}")

        block = SK.build_skill_prompt_block(["title_hook"], include_raw_excerpts=True, max_skills_per_feature=6, excerpt_chars=650)
        for must_phrase in ("잃는 게 2배 아프다", "현상 유지 편향", "후회 회피", "심적 회계", "명사형 끝맺음 금지"):
            self.assertIn(must_phrase, block)

        bland_ep02_titles = [
            "'부가세는 별도입니다' 반찬쇼케이스 최저가 견적이 뒤집히는 순간",
            "냉장고를 들였는데 가게가 더워진다? 반찬쇼케이스 밑에서 벌어지는 일",
            "기계값 몇만 원 깎을 때가 아닙니다, 반찬쇼케이스 계약서에 넣을 8월 A/S 조건",
            "손님이 문을 반쯤 열어 두고 가면? 미닫이 반찬쇼케이스에서 먼저 볼 기능",
            "'앞문만 열선 넣었습니다' 반찬쇼케이스 옆유리가 뿌예지는 이유",
        ]
        for bt in bland_ep02_titles:
            self.assertTrue(SK.is_noun_ending_title(bt), f"Expected noun-ending True for: {bt}")

        sharp_loss_titles = [
            "반찬쇼케이스 제일 싼 데서 계약했다가 설치 날 돈 더 깨집니다",
            "반찬쇼케이스 이거 안 물어보고 사면 첫 여름에 반찬 다 버립니다",
            "인테리어 다 해놓고 반찬쇼케이스 찾으면 백만 원 그냥 날아갑니다",
            "반찬쇼케이스 잘못 들이면 에어컨 아무리 틀어도 전기세만 샙니다",
            "반찬쇼케이스 모양만 보고 샀다가 무거워서 바꿀 수도 없습니다",
        ]
        for st in sharp_loss_titles:
            self.assertFalse(SK.is_noun_ending_title(st), f"Expected predicate ending False for: {st}")
            self.assertEqual(SK.detect_ai_title_smells(st, keyword="반찬쇼케이스"), [], f"Unexpected AI smell in: {st}")

        ai_smelly_titles = [
            "제일 싼 견적에 도장 찍으려고요? 반찬쇼케이스 부가세 빠졌으면 설치 날 더 냅니다",
            "'1년 보증 있죠?' 쇼케이스 콤프레셔 빠졌으면 8월에 반찬 다 버립니다",
            "자동 닫힘 빠진 쇼케이스, 손님이 덜 닫은 문틈으로 전기요금이 매일 샙니다",
            "앞문만 열선이면 충분할까요? 옆유리 뿌연 쇼케이스 앞에서 손님은 그냥 돌아섭니다",
            "본체값 제일 싼 반찬쇼케이스, 하차비·배관비 붙으면 왜 총액은 더 비싸질까요?",
        ]
        for at in ai_smelly_titles:
            self.assertTrue(bool(SK.detect_ai_title_smells(at, keyword="반찬쇼케이스")), f"Expected AI smell caught for: {at}")

        # 소제목·대사에서 한국인이 실제로 안 쓰는 AI 수식어('손님 손끝에서 갈리는', '갈림길', '치수 공식') 즉시 차단 검증
        for bad_heading in (
            "## 4. ② 장마철 김서림 막는 열선 유리와 손님 손끝에서 갈리는 문짝·선반 사양",
            "## 3. ① 앞문 미닫이 vs 오픈형 갈림길과 치수 공식",
            "## 5. ③ 매장 운명이 갈리는 실외기 선택 공식",
        ):
            v_iss = R.inspect_text_violations("정상 대사입니다.", full_section_txt=bad_heading + "\n정상 대사입니다.")
            self.assertTrue(any("AI 카피 투" in x or "상투어" in x for x in v_iss), f"Expected heading smell blocked: {bad_heading}")

        mixed = bland_ep02_titles + ai_smelly_titles + ["반찬쇼케이스 모르고 사면 후회합니다"] + sharp_loss_titles
        scored = SK.score_and_filter_titles_with_skills(mixed, keyword="반찬쇼케이스", target_count=5)
        picked = [x["title"] for x in scored]
        self.assertEqual(set(picked), set(sharp_loss_titles))
        self.assertTrue(all(x["has_loss_aversion"] and not x["is_noun_ending"] and not x["ai_smells"] for x in scored))

    def test_per_section_script_confirm_buttons_visible_and_no_premature_scroll(self):
        html = SRV.render_produce("ep02")
        self.assertIn('id="btn_sec_cfm_0"', html)
        self.assertIn("이 파트 컨펌", html)
        self.assertIn("💬 부분 피드백 재작업", html)
        self.assertIn("✏ 직접 수정", html)
        # 미확정 대본 상태에서 페이지 로드시 sec-video 로 자동 스크롤하지 않아야 함
        meta = G.get_meta("ep02")
        if not (meta.get("confirm") or {}).get("script"):
            self.assertNotIn("DOMContentLoaded", html.split("window._prodWasRunning")[1].split("function startFullOrderedProduce")[0])

    def test_ep01_full_feature_parity_preserved(self):
        bloated_tokens = (
            "자연어 자동 구간 판별 재작업",
            "파트별 그래픽 장면 & 실사 매칭 한눈에 보기",
            "편집 피드백 & 핀셋 부분 재편집",
            'id="re_sec_idx"',
            'id="re_ov_vid"',
            'id="re_broll_ratio"',
            'id="re_sub_sz"',
            'id="re_bgm_vol"',
        )
        for ep_name in ("ep01", "ep02"):
            html = SRV.render_produce(ep_name)
            must_have_tokens = (
                "이 제목 선택",
                "이 문구 선택",
                'id="btn_sec_cfm_0"',
                "💬 부분 피드백 재작업",
                "✏ 직접 수정",
                "1단계 → 8단계 영상 제작 진행 현황",
                'id="st_card_1"',
                'id="st_card_8"',
                "submitReworkFeedback(",
            )
            for tok in must_have_tokens:
                self.assertIn(tok, html, f"EP01 feature token missing in {ep_name}: {tok}")
            for bad_tok in bloated_tokens:
                self.assertNotIn(bad_tok, html, f"Removed bloated UI token still present in {ep_name}: {bad_tok}")
            if (C.ep_dir(ep_name) / "final.mp4").exists():
                self.assertIn('id="prod_vplayer"', html)
                self.assertIn('id="re_fb_txt"', html)
                self.assertIn("피드백으로 재작업하기", html)
            scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
            with tempfile.TemporaryDirectory() as td:
                for i, code in enumerate(scripts):
                    p = Path(td) / f"{ep_name}_inline_{i}.js"
                    p.write_text(code, encoding="utf-8")
                    r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, f"JS syntax error in {ep_name} <script> #{i}: {r.stderr}")

    def test_brand_new_future_episodes_isolated_end_to_end_parity(self):
        with tempfile.TemporaryDirectory() as td:
            tmp_eps = Path(td) / "episodes"
            tmp_eps.mkdir(parents=True, exist_ok=True)
            with mock.patch.object(C, "EPISODES", tmp_eps):
                # 1) ep03 생성 직후(gen_state="running") 경합 차단 및 폴링 배너 검증
                ep03_dir = tmp_eps / "ep03"
                ep03_dir.mkdir(parents=True, exist_ok=True)
                init_md = (
                    "# EP03 대본 — 제과쇼케이스\n\n"
                    "- 상태: **기획 생성 중** (2026-12-03) — 대본 작성 및 품질 검수 중\n"
                    "- 제목: 제과쇼케이스\n\n---\n\n"
                    "## 1. 문제 공감\n**대사**\n대본을 작성하고 있습니다.\n\n**화면**\n- 쇼케이스 구조 그래픽\n"
                )
                (ep03_dir / "script.md").write_text(init_md, encoding="utf-8")
                C.write_json(ep03_dir / "meta.json", {
                    "ep": "ep03",
                    "keyword": "제과쇼케이스",
                    "notes": "열선 유리, 습도 유지",
                    "source_videos": [],
                    "gen_state": "running",
                    "gen_msg": "클로드 마케팅 스킬 파이프라인 실행 중...",
                    "confirm": {"title": False, "thumb": False, "script": False},
                    "title_candidates": [],
                    "chosen_title": "제과쇼케이스",
                    "chosen_thumb": "A",
                    "thumb_variants": [],
                })
                running_html = SRV.render_produce("ep03")
                self.assertIn("제목 · 썸네일 · 대본을 생성하고 있습니다...", running_html)
                self.assertIn("safeReload()", running_html)
                self.assertFalse((ep03_dir / "thumbnail_A.jpg").exists(), "gen_running 중 조기 썸네일 렌더링 발생 금지")

                # 2) ep03 생성 완료(gen_state="done") 후 EP01·EP02 100% 기능 동일성 검증
                titles_ep03 = [
                    "제과쇼케이스 제일 싼 데서 계약했다가 설치 날 돈 더 깨집니다",
                    "제과쇼케이스 이거 안 물어보고 사면 첫 여름에 케이크 다 버립니다",
                    "인테리어 다 해놓고 제과쇼케이스 찾으면 백만 원 그냥 날아갑니다",
                    "제과쇼케이스 잘못 들이면 장마철 내내 유리 습기 차서 안 보입니다",
                    "제과쇼케이스 모양만 보고 샀다가 무거워서 바꿀 수도 없습니다",
                ]
                scored_ep03 = SK.score_and_filter_titles_with_skills(titles_ep03, keyword="제과쇼케이스", forbid_used=True, target_count=5)
                self.assertEqual(len(scored_ep03), 5)
                self.assertTrue(all(x["has_loss_aversion"] and not x["is_noun_ending"] and not x["ai_smells"] for x in scored_ep03))

                sec_defs = [
                    ("1. 문제 공감", "카페 오픈 준비하면서 제과쇼케이스 알아보면 모양은 비슷한데 가격이 백만 원 넘게 차이 나서 막막하실 겁니다. 제일 싼 데서 급하게 들였다가 여름 장마철에 앞유리에 물방울이 맺혀 케이크가 하나도 안 보이는 매장이 정말 많습니다."),
                    ("2. 이 영상에서 얻는 것", "오늘 딱 6분만 보셔도 설치 당일 추가금 깨지는 일 없이 우리 매장 크기에 딱 맞는 제과쇼케이스 기준 네 가지를 한눈에 잡으실 수 있습니다."),
                    ("3. 사각 vs 곡면 선택과 열선 유리 기준", "첫째로 사각 쇼케이스는 진열 면적이 넓어 케이크가 시원하게 보이고, 곡면은 부드러운 분위기를 주지만 상단 폭이 좁아집니다.\n\n장마철 결로를 막으려면 전면과 측면 페어유리 열선이 실제로 들어가는지 견적서에서 꼭 확인하셔야 합니다."),
                    ("4. 내치형 vs 외치형 실외기 설치 기준", "둘째로 10평 미만 소형 카페에 기계실 내치형을 들이면 바닥에서 더운 바람이 나와 에어컨을 틀어도 실내가 더워집니다.\n\n인테리어 목공 전에 배관 구멍을 미리 뚫어 외치 분리형으로 빼두면 소음과 열기를 한 번에 잡을 수 있습니다."),
                    ("5. 습도 유지와 바람 방향 점검", "셋째로 생크림 케이크를 포장 없이 진열할 때 찬 바람이 케이크 표면에 바로 닿으면 겉면이 금방 갈라집니다.\n\n선반 뒤쪽 바람길을 가리지 않도록 케이크 판 간격을 띄워 주셔야 하루 종일 촉촉한 상태가 유지됩니다."),
                    ("6. 견적서 총액과 무상 보증 확인", "넷째로 기계 본체 가격만 보고 계약했다가 부가세와 하차비, 야간 반입비가 따로 붙어 총액이 뒤집히는 경우가 흔합니다.\n\n한여름에 멈추면 진열된 디저트를 통째로 버려야 하니 핵심 냉각 부품 무상 보증 범위를 서류로 챙기셔야 합니다."),
                    ("7. 구독 유도", "쇼케이스 고르실 때 헷갈리는 기준을 현장에서 계속 쉽게 풀어드리고 있으니 구독과 좋아요 한 번씩 부탁드립니다."),
                    ("8. 내용 정리", "오늘 말씀드린 네 가지만 기억하시면 됩니다. 첫째 전면 열선 유리 포함 여부, 둘째 소형 매장은 목공 전 외치형 배관 준비, 셋째 바람길을 막지 않는 진열 간격, 넷째 부가세와 운반비를 합친 총액 견적서 확인입니다."),
                    ("9. 마무리", "밤늦게까지 메뉴 준비하고 동선 재보시느라 정말 고생 많으십니다. 대표님 매장이 첫 오픈 날부터 환하게 빛나길 진심으로 응원하겠습니다."),
                ]
                thumbs_ep03 = SK.validate_and_fix_thumbs_with_skills([
                    {"id": "A", "label": "박사", "quote_white": "모양만 보면 ", "quote_green": "후회합니다", "line1": "제과 쇼케이스 사기 전", "line2": "꼭 봐야 할 '4가지'", "line2_color": "MINT"},
                    {"id": "B", "label": "박사", "quote_white": "유리에 습기 ", "quote_green": "꽉 찹니다", "line1": "카페 쇼케이스 구매 전", "line2": "놓치면 손해 '4가지'", "line2_color": "GOLD"},
                    {"id": "C", "label": "박사", "quote_white": "견적서 도장 ", "quote_green": "찍기 전에", "line1": "제과 쇼케이스 고를 때", "line2": "사양서 보는 '기준'", "line2_color": "MINT"},
                ], chosen_title=titles_ep03[0], forbid_used=True)
                self.assertEqual([v["label"] for v in thumbs_ep03], ["필독", "필독", "필독"])

                done_md = G._build_script_md(
                    "ep03",
                    titles_ep03[0],
                    thumbs_ep03[0],
                    [{"heading": h, "dialogue": d, "visuals": ["제과쇼케이스 구조 비교 그래픽 및 실사 클로즈업"]} for h, d in sec_defs],
                    ["1796256000_제과쇼케이스.mp4"],
                    grounds=["열선 페어유리 결로 방지", "내치·외치 열기 배출 구조", "총액 견적 확인 기준"],
                    verify_questions=["매장 출입문 유효 통과 폭 실측 여부"],
                )
                (ep03_dir / "script.md").write_text(done_md, encoding="utf-8")
                fake_up_vid = Path(td) / "1796256000_제과쇼케이스.mp4"
                fake_up_vid.write_bytes(b"fake_mp4")
                C.write_json(ep03_dir / "meta.json", {
                    "ep": "ep03",
                    "keyword": "제과쇼케이스",
                    "notes": "열선 유리, 습도 유지",
                    "source_videos": [str(fake_up_vid)],
                    "gen_state": "done",
                    "gen_msg": "생성 완료",
                    "title_candidates": titles_ep03,
                    "title_details": scored_ep03,
                    "chosen_title": titles_ep03[0],
                    "thumb_variants": thumbs_ep03,
                    "chosen_thumb": "A",
                    "confirm": {"title": False, "thumb": False, "script": False, "seo_desc": False, "seo_tags": False, "seo_comm": False},
                    "section_confirms": {str(i): False for i in range(len(sec_defs))},
                    "produce_style_overrides": {
                        "visual_engine": "hf",
                        "narration_tempo": 1.1,
                        "narration_max_gap": 0.2,
                        "narration_section_pause": 0.38,
                    },
                })
                G.render_all_thumb_variants("ep03")
                self.assertTrue((ep03_dir / "thumbnail_A.jpg").exists())
                self.assertEqual(S._visual_engine("ep03"), "hf")
                self.assertEqual(S.default_sub_style("ep03"), (23, 53))

                done_html = SRV.render_produce("ep03")
                for sec_i in range(len(sec_defs)):
                    self.assertIn(f'id="btn_sec_cfm_{sec_i}"', done_html)
                for tok in (
                    "이 제목 선택",
                    "이 문구 선택",
                    "💬 부분 피드백 재작업",
                    "✏ 직접 수정",
                    "submitReworkFeedback(",
                ):
                    self.assertIn(tok, done_html, f"Missing EP01 parity control on new ep03: {tok}")
                for bad_tok in (
                    "자연어 자동 구간 판별 재작업",
                    "파트별 그래픽 장면 & 실사 매칭 한눈에 보기",
                    "편집 피드백 & 핀셋 부분 재편집",
                    'id="re_sec_idx"',
                    'id="re_ov_vid"',
                ):
                    self.assertNotIn(bad_tok, done_html, f"Bloated control leaked onto new ep03: {bad_tok}")

                # 영상 완성(final.mp4 생성) 직후에도 영상 바로 아래 피드백 입력창 + [피드백으로 재작업하기] 버튼만 깔끔하게 노출되는지 검증
                (ep03_dir / "final.mp4").write_bytes(b"0" * 200_000)
                final_html = SRV.render_produce("ep03")
                self.assertIn('id="prod_vplayer"', final_html)
                self.assertIn('id="re_fb_txt"', final_html)
                self.assertIn("피드백으로 재작업하기", final_html)
                self.assertNotIn("파트별 그래픽 장면 & 실사 매칭 한눈에 보기", final_html)
                self.assertNotIn("자연어 자동 구간 판별 재작업", final_html)

                # JS syntax check on brand-new ep03 HTML
                scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", done_html)
                for i, code in enumerate(scripts):
                    js_p = Path(td) / f"ep03_inline_{i}.js"
                    js_p.write_text(code, encoding="utf-8")
                    r = subprocess.run(["node", "--check", str(js_p)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, f"JS syntax error on ep03 <script> #{i}: {r.stderr}")

                # 3) HyperFrames auto_spec + 비-IMG 한글 파일명 클립 인식 + 짧은 자막 구간 안전 병합 검증
                sdr_dir = C.work_dir("ep03") / "sdr"
                sdr_dir.mkdir(parents=True, exist_ok=True)
                (sdr_dir / "sec01_1_1796256000_제과쇼케이스_sdr.mp4").write_bytes(b"fake")
                raw_sdr = [p for p in sdr_dir.glob("*_sdr.mp4") if "_override_" not in p.name]
                clips = sorted({
                    (m.group(1) if m else p.stem[:-4])
                    for p in raw_sdr
                    for m in [re.match(r"^sec\d+_\d+_(.+)_sdr$", p.stem)]
                    if (m.group(1) if m else p.stem[:-4])
                })
                self.assertEqual(clips, ["1796256000_제과쇼케이스"])

                secs_parsed = S._parse_script_sections_full(E.read_script("ep03"))
                timings_ep03 = S._load_or_estimate_section_timings("ep03", secs_parsed)
                # 의도적으로 1.2초짜리 짧은 자막 조각을 섞어도 auto_spec 이 2초 미만 장면을 만들지 않는지 검증
                caps_ep03 = []
                for st in timings_ep03:
                    s0, s1 = float(st["start_sec"]), float(st["end_sec"])
                    caps_ep03.append({"start": round(s0, 2), "end": round(min(s1, s0 + 8.1), 2), "text": st["heading"]})
                    if s1 - (s0 + 8.1) > 0.5:
                        mid = round(min(s1 - 0.1, s0 + 9.2), 2)
                        caps_ep03.append({"start": round(s0 + 8.1, 2), "end": mid, "text": "짧은 연결 자막"})
                        if s1 - mid > 0.4:
                            caps_ep03.append({"start": mid, "end": round(s1, 2), "text": "마무리 핵심 기준"})
                spec_ep03 = HF.auto_spec("ep03", secs_parsed, timings_ep03, caps_ep03, clips=clips)
                _, _, bad_ep03 = HF.resolve_spec_obj("ep03", spec_ep03, timings_ep03)
                self.assertEqual(bad_ep03, [], f"Expected zero hf_scene validation errors on ep03, got: {bad_ep03}")

                # 4) 중고 주제(ep05) vs 신품 주제(ep03) 라우터 분기 검증
                rt_new = RT.classify_episode("제과쇼케이스 구매 기준", "")
                rt_used = RT.classify_episode("중고 정육쇼케이스 살 때 점검 기준", "")
                self.assertTrue(rt_new.forbid_used_market)
                self.assertFalse(rt_used.forbid_used_market)

        # 실제 운영 episodes/ 폴더에 테스트 잔여물이 절대 남지 않았는지 검증
        self.assertFalse((ROOT / "episodes" / "ep03").exists())
        self.assertFalse((ROOT / "episodes" / "ep99").exists())

    def test_carbon_model_locked_via_agy_and_ep01_rules_preserved(self):
        # 1) 기본 원고 모델은 반드시 gemini-4-carbon 이고 agy CLI 를 통해 직결되어야 함
        self.assertEqual(G.PRIMARY_WRITER_MODEL, "gemini-4-carbon")
        self.assertEqual(G.STRUCTURED_CRITIC_MODEL, "gemini-4-neon")
        self.assertEqual(G._resolve_agy_model_id("gemini-4-carbon", "HIGH"), "gemini-4-carbon-high")
        self.assertEqual(G._resolve_agy_model_id("gemini-4-neon", "HIGH"), "gemini-4-neon-high")
        if R.find_agy_exe() and not G._get_gemini_api_key():
            self.assertEqual(G.get_active_writer_model_label(), "gemini-4-carbon-high")

        # 2) EP02 실제 원고가 5대 품질 규칙 및 정량 하드 게이트를 통과해야 함
        gate_ep02 = R.inspect_episode_hard_gate_v2("ep02")
        self.assertEqual(gate_ep02["total_issue_count"], 0, f"EP02 hard gate issues: {gate_ep02}")
        rules_ep02 = R.check_episode_rules("ep02")
        self.assertTrue(all(r["ok"] for r in rules_ep02), f"EP02 failed rules: {rules_ep02}")

    def test_confirmed_golden_bank_accumulates_and_injects_into_future_prompts(self):
        # 1) 현재까지 실제 컨펌된 EP01·EP02 내역이 ep03 프롬프트에 자동 주입되는지 검증
        t_blk = GD.build_confirmed_titles_prompt_block(exclude_ep="ep03")
        th_blk = GD.build_confirmed_thumbs_prompt_block(exclude_ep="ep03")
        sc_blk = GD.build_confirmed_script_prompt_block(exclude_ep="ep03")
        seo_blk = GD.build_confirmed_seo_prompt_block(exclude_ep="ep03")
        st_ov = GD.get_confirmed_produce_style()

        self.assertIn("정육쇼케이스 모르고 계약하면 두 번 돈 씁니다", t_blk)
        self.assertIn("반찬쇼케이스 아무 데서나 사면 한여름에 반찬 통째로 버립니다", t_blk)
        self.assertIn("겉모습만 보면", th_blk)
        self.assertIn("모양만 보면", th_blk)
        self.assertIn("EP01 확정 원고", sc_blk)
        self.assertIn("[타임라인 챕터]", seo_blk)
        self.assertIn(st_ov.get("visual_engine"), ("collage", "njt_detail"))
        self.assertEqual(float(st_ov.get("narration_tempo")), 1.1)

        # 2) 새 회차(ep03)에서 특정 파트를 컨펌하면 같은 회차 옆 파트 재작성 및 다음 회차(ep04)에 즉시 반영되는지 검증
        with tempfile.TemporaryDirectory() as td:
            tmp_eps = Path(td) / "episodes"
            ep03 = tmp_eps / "ep03"
            ep03.mkdir(parents=True, exist_ok=True)
            (ep03 / "script.md").write_text(
                "# EP03 대본 — 숙성고 테스트\n\n- 상태: **컨펌 대기**\n- 제목: 고기숙성고 제일 싼 데서 샀다가 한여름에 고기 다 버립니다\n\n---\n\n"
                "## 1. 문제 공감\n**대사**\n비싼 한우를 숙성고 온도가 흔들려서 통째로 버리게 되면 눈앞이 캄캄해집니다.\n\n**화면**\n- 비교\n\n"
                "## 2. 이 영상을 보면 얻는 것\n**대사**\n오늘 끝까지 보시면 백만 원 아끼는 기준을 잡으실 수 있습니다. 바로 시작하겠습니다.\n\n**화면**\n- 요약\n",
                encoding="utf-8",
            )
            C.write_json(ep03 / "meta.json", {
                "ep": "ep03",
                "keyword": "고기숙성고",
                "chosen_title": "고기숙성고 제일 싼 데서 샀다가 한여름에 고기 다 버립니다",
                "confirm": {"title": True, "thumb": False, "script": False},
                "section_confirms": {"0": True, "1": False},
            })
            with mock.patch.object(C, "EPISODES", tmp_eps), mock.patch.object(GD, "GOLDEN_BANK_PATH", Path(td) / "bank.json"):
                t_blk_04 = GD.build_confirmed_titles_prompt_block(exclude_ep="ep04")
                sec_blk_03 = GD.build_confirmed_script_prompt_block(exclude_ep="", target_ep="ep03", target_sec_idx=1)
                self.assertIn("고기숙성고 제일 싼 데서 샀다가 한여름에 고기 다 버립니다", t_blk_04)
                self.assertIn("EP03 1번 확정 파트", sec_blk_03)


if __name__ == "__main__":
    unittest.main()
