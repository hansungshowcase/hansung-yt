# -*- coding: utf-8 -*-
"""#6939 업로드 준비(태그 30개+, 실물 쇼케이스 썸네일) 단위 시험. 업로드·전송 없음, 임시 폴더에만 그린다.
실행: python -X utf8 tests/test_upload_prep_6939.py
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))
sys.path.insert(0, str(ROOT / "tools"))

import thumb_jisik as tj  # noqa: E402
from hy import common as C  # noqa: E402
from hy import generator as G  # noqa: E402
from hy import skills as SK  # noqa: E402

BANNED = ("한성쇼케이스", "김포공장", "031-", "사장님")


def yt_len(tags):
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


class TagLimitTest(unittest.TestCase):
    def test_many_tags(self):
        raw = [f"태그{i:02d} 검색" if i % 2 else f"태그{i:02d}" for i in range(45)]
        out = G._normalize_tags_within_limit(raw)
        self.assertGreaterEqual(len(out), 30)
        self.assertLessEqual(len(out), 38)
        self.assertLessEqual(yt_len(out), 460)

    def test_quotes_counted(self):
        spaced = [f"긴 검색어 태그 번호 {i:02d}" for i in range(45)]
        out = G._normalize_tags_within_limit(spaced)
        naive, tot = 0, 0
        for t in spaced:
            tot += len(t) + (1 if naive else 0)
            if tot > 460:
                break
            naive += 1
        self.assertLess(len(out), naive)
        self.assertLessEqual(yt_len(out), 460)

    def test_cleanup_unchanged(self):
        out = G._normalize_tags_within_limit(['#반찬냉장고', '"반찬냉장고"', "한성쇼케이스", "쇼케이스"])
        self.assertEqual(out, ["반찬냉장고", "쇼케이스"])

    def test_script_tags_32_or_more(self):
        cases = (
            ("반찬 쇼케이스 사기 전 꼭 봐야 할 4가지", "반찬쇼케이스 구매 가이드", "앞문 미닫이 6자 조명 외치형 견적"),
            ("꽃 쇼케이스", "꽃집 쇼케이스 선택", ""),
        )
        for args in cases:
            out = SK._extract_script_seo_tags(*args)
            self.assertGreaterEqual(len(out), 32, out)
            self.assertLessEqual(yt_len(out), 460, out)
            self.assertFalse([t for t in out if any(b in t for b in BANNED)])


class CutoutFitTest(unittest.TestCase):
    def test_fit(self):
        for iw, ih, rng, frac in ((769, 818, G.THUMB_SIDE_LEFT_X, 0.61), (669, 1011, G.THUMB_SIDE_RIGHT_X, 0.70)):
            w, h, x, y = G._fit_cutout(iw, ih, rng, frac)
            self.assertLessEqual(w, 414)
            self.assertEqual(y, 88)
            self.assertLessEqual(y + h * frac, 430)
            self.assertGreaterEqual(x, rng[0])

    def test_asset_path_stays_inside_episode(self):
        self.assertIsNone(G._thumb_asset_path("ep02", "../ep01/meta.json"))
        self.assertIsNone(G._thumb_asset_path("ep02", "showcase/없는파일.png"))


class ThumbRenderTest(unittest.TestCase):
    ASSETS = {"A": {"left": "showcase/banchan_sliding.png", "left_body_frac": 0.61,
                    "right": "showcase/ep_case.png", "right_body_frac": 0.70,
                    "center": "showcase/banchan_sliding.png", "center_crop": [0.14, 0.12, 0.69, 0.635]}}
    VARIANT = {"id": "A", "label": "박사", "quote_white": "가격만 보면 ", "quote_green": "후회합니다",
               "line1": "반찬쇼케이스 사기 전", "line2": "꼭 봐야 할 '4가지'", "line2_color": "MINT"}

    def _render(self, meta, tmp):
        with mock.patch.object(G, "get_meta", return_value=meta):
            return Image.open(G.render_jisik_thumbnail_variant("ep02", self.VARIANT, Path(tmp) / "a.jpg")).convert("RGB")

    def test_with_assets(self):
        if not (C.ep_dir("ep02") / "showcase" / "banchan_sliding.png").exists():
            self.skipTest("ep02 자산 없음")
        with tempfile.TemporaryDirectory() as tmp:
            img = self._render({"thumb_assets": self.ASSETS}, tmp)
            self.assertEqual(img.size, (1280, 720))
            box = (40, 120, 380, 400)
            got = np.asarray(img.crop(box), np.float32).mean()
            bg = np.asarray(tj.dark_bg().convert("RGB").crop(box), np.float32).mean()
            self.assertGreater(got, bg + 20)

    def test_without_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self._render({}, tmp).size, (1280, 720))


if __name__ == "__main__":
    unittest.main()
