# -*- coding: utf-8 -*-
"""#6949 썸네일 좌측 상단 기본 꼬리표 '필독' 단위 시험. 모델 호출·전송·실제 회차 쓰기 없음.
실행: python -X utf8 tests/test_thumb_label_6949.py
"""
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))
sys.path.insert(0, str(ROOT / "tools"))

import thumb_jisik as tj  # noqa: E402
from hy import generator as G  # noqa: E402
from hy import golden as GD  # noqa: E402
from hy import skills as SK  # noqa: E402

SOURCES = ("webapp/server.py", "webapp/hy/generator.py", "webapp/hy/golden.py", "webapp/hy/skills.py")
VARIANT = {"id": "A", "quote_white": "가격만 보면 ", "quote_green": "후회합니다",
           "line1": "반찬쇼케이스 사기 전", "line2": "꼭 봐야 할 '4가지'", "line2_color": "MINT"}


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class ThumbLabelTest(unittest.TestCase):
    def test_t1_validator_forces_label(self):
        base = {k: v for k, v in VARIANT.items() if k != "id"}
        raw = [dict(base, id="A", label="박사"), dict(base, id="B", label="주의"), dict(base, id="C")]
        out = SK.validate_and_fix_thumbs_with_skills(raw, chosen_title="반찬쇼케이스 아무 데서나 사면 후회합니다")
        self.assertEqual(len(out), 3)
        self.assertEqual([v["label"] for v in out], ["필독", "필독", "필독"])
        self.assertEqual([v["id"] for v in out], ["A", "B", "C"])

    def _render_label(self, variant):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(G, "get_meta", return_value={}), \
                mock.patch.object(tj, "label", wraps=tj.label) as spy:
            out = G.render_jisik_thumbnail_variant("ep02", variant, Path(tmp) / "a.jpg", stills=[])
            with Image.open(out) as img:
                size = img.size
        return spy.call_args.args[1], size

    def test_t2_renderer_fallback(self):
        lbl, size = self._render_label(dict(VARIANT))
        self.assertEqual(lbl, "필독")
        self.assertEqual(size, (1280, 720))

    def test_t3_explicit_label_kept(self):
        lbl, size = self._render_label(dict(VARIANT, label="박사"))
        self.assertEqual(lbl, "박사")
        self.assertEqual(size, (1280, 720))

    def test_t4_golden_prompt(self):
        item = {"ep": "ep01", "variant_id": "B", "label": "박사",
                "quote_white": "겉모습만 보면 ", "quote_green": "손해 봅니다",
                "line1": "정육 쇼케이스 사기 전", "line2": "꼭 봐야 할 '7가지'", "line2_color": "MINT"}
        with mock.patch.object(GD, "collect_confirmed_golden_bank", return_value={"confirmed_thumbs": [item]}):
            block = GD.build_confirmed_thumbs_prompt_block(exclude_ep="ep03")
        self.assertIn("label='필독' 고정", block)
        self.assertNotIn("박사", block)
        self.assertIn("겉모습만 보면", block)

    def test_t5_no_label_regression_in_sources(self):
        allowed = ("쇼케이스 박사", r"쇼케이스\s*박사", r"(?:클래스|박사)", '`"박사"`,')
        for rel in SOURCES:
            for no, line in enumerate(read(rel).splitlines(), 1):
                for token in allowed:
                    line = line.replace(token, "")
                self.assertNotIn("박사", line, f"{rel}:{no}")

    def test_t6_persona_preserved(self):
        src = read("webapp/hy/generator.py")
        self.assertGreaterEqual(src.count("'쇼케이스 박사'의 수석 에디터다"), 2)
        self.assertEqual(len(re.findall(re.escape(r"쇼케이스\s*(?:클래스|박사)"), src)), 1)
        self.assertEqual(src.count('무조건 **`"필독"`**'), 2)


if __name__ == "__main__":
    unittest.main()
