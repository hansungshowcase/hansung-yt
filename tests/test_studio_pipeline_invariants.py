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
from hy import generator as G, skills as SK, stages as S, youtube as Y  # noqa: E402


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
            "첫 번째 긴 도입 문장입니다. 두 번째 도입 문장이 이어집니다. 세 번째 문장도 이어집니다.\n\n"
            "[타임라인 챕터]\n00:00 시작\n01:15 본론\n03:40 마무리\n\n"
            "#태그1 #태그2 #태그3 #태그4"
        )
        fmt = SK.format_youtube_description_readable(raw)
        self.assertIn("[타임라인 챕터]\n00:00 시작\n01:15 본론\n03:40 마무리", fmt)
        self.assertEqual(SK.format_youtube_description_readable(fmt), fmt)

    def test_future_episode_defaults(self):
        self.assertEqual(S._visual_engine("ep_future_default"), "hf")
        self.assertEqual(G.VIDEO_EDIT_MODEL, "claude-opus-5-5")
        self.assertEqual(Y.HANSUNG_YT_POSTY_ID, "cmx5eiii20084p88w3j269de3")
        self.assertEqual(Y.HANSUNG_YT_GOOGLE_EMAIL, "qhdl30@gmail.com")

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
            "'운반·하차비는 별도예요' 제일 싼 반찬쇼케이스 골랐다가 설치 날 돈을 더 냅니다",
            "8월 폭염에 반찬쇼케이스 멈추면? 이 조건 빼먹었다가 새벽에 만든 반찬 다 버립니다",
            "인테리어 목공 끝난 뒤 반찬쇼케이스 부르면 앉은자리에서 백만 원 날립니다",
            "열 평 가게에 내치형 반찬쇼케이스 잘못 들이면 여름 내내 에어컨 전기세만 샙니다",
            "'앞문만 열선 넣었습니다' 반찬쇼케이스 사양서 한 줄 놓치면 장마철 내내 반찬이 안 보입니다",
        ]
        for st in sharp_loss_titles:
            self.assertFalse(SK.is_noun_ending_title(st), f"Expected predicate ending False for: {st}")

        mixed = bland_ep02_titles + ["반찬쇼케이스 모르고 사면 후회합니다"] + sharp_loss_titles
        scored = SK.score_and_filter_titles_with_skills(mixed, keyword="반찬쇼케이스", target_count=5)
        picked = [x["title"] for x in scored]
        self.assertEqual(set(picked), set(sharp_loss_titles))
        self.assertTrue(all(x["has_loss_aversion"] and not x["is_noun_ending"] for x in scored))


if __name__ == "__main__":
    unittest.main()
