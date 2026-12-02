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


if __name__ == "__main__":
    unittest.main()
