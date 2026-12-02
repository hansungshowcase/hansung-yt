# -*- coding: utf-8 -*-
"""콜라주 장면 명세 단위 시험 (렌더 없이 episodes/*의 실제 대본·자막으로 확인).
실행: python -X utf8 tests/test_collage_scene.py
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))

from hy import collage_scene as CS  # noqa: E402
from hy import common as C  # noqa: E402
from hy import episodes as E  # noqa: E402
from hy import stages as S  # noqa: E402


def boxes(scene):
    out = []
    for e in scene["events"]:
        if e["kind"] in ("cutout", "swap", "typo_sub"):
            cx, cy, w, h = e["slot"]
            out.append((e["kind"], (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)))
    return out


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def area(a):
    return (a[2] - a[0]) * (a[3] - a[1])


class CollagePlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = []
        for ed in sorted((ROOT / "episodes").glob("ep*")):
            ep = ed.name
            srt = C.work_dir(ep) / "narration.srt"
            if not srt.exists():
                continue
            sections = S._parse_script_sections_full(E.read_script(ep))
            timings = S._load_or_estimate_section_timings(ep, sections)
            caps_all = CS.parse_srt(srt)
            assets = {
                "show": [{"id": f"show:{i}", "sec": i, "paths": []} for i in range(5)],
                "lex": {k: [] for k, *_ in CS.LEXICON},
                "clips": [{"path": "clip.mp4", "portrait": True}],
            }
            offset, carry, plans = 0, None, []
            for i, t in enumerate(timings):
                dur = S._section_seg_dur(i, timings)
                caps = CS.section_captions(caps_all, float(t["start_sec"]), dur)
                p = CS.build_scene_plan(ep, sections[i], t, caps, assets, seg_dur=dur, scene_offset=offset,
                                        is_last_section=i == len(timings) - 1, custom={"_carry_key": carry})
                offset += len(p["scenes"])
                carry = p["carry_key"]
                plans.append(p)
            cls.plans.append((ep, plans))
        assert cls.plans, "자막이 있는 에피소드가 없습니다."

    def each(self):
        for ep, plans in self.plans:
            for p in plans:
                for n, s in enumerate(p["scenes"]):
                    yield ep, p, n, s

    def test_cover_without_gap(self):
        for _ep, plans in self.plans:
            for p in plans:
                t = 0.0
                for s in p["scenes"]:
                    self.assertAlmostEqual(s["t0"], t, delta=0.1)
                    t = s["t1"]
                self.assertAlmostEqual(t, p["seg_dur"], delta=0.1)

    def test_scene_length(self):
        for ep, p, n, s in self.each():
            limit = 12.0 if n == len(p["scenes"]) - 1 else 9.0
            d = s["t1"] - s["t0"]
            self.assertTrue(3.9 <= d <= limit + 0.1, (ep, p["section_idx"], n, round(d, 2)))

    def test_boxes_inside_and_no_overlap(self):
        for ep, p, n, s in self.each():
            bs = boxes(s)
            for _k, b in bs:
                self.assertTrue(b[0] >= 0 and b[2] <= 1920 and b[1] >= 108 and b[3] <= 905, (ep, n, b))
            cuts = [b for k, b in bs if k == "cutout"]
            for i, a in enumerate(cuts):
                for b in cuts[i + 1:]:
                    self.assertLessEqual(overlap(a, b), 0.15 * min(area(a), area(b)), (ep, s["type"], a, b))
            if s["video"]:
                x, y, w, h = s["video"]["win"]
                for _k, b in bs:
                    self.assertEqual(overlap(b, (x, y, x + w, y + h)), 0, (ep, b))

    def test_video_in_every_section_and_bg_alternates(self):
        for _ep, plans in self.plans:
            seq = []
            for p in plans:
                self.assertTrue(any(s["video"] for s in p["scenes"]), p["heading"])
                seq += [s["bg"] for s in p["scenes"]]
            self.assertTrue(all(a != b for a, b in zip(seq, seq[1:])))

    def test_screen_text_only_keywords(self):
        for ep, p, n, s in self.each():
            for e in s["events"]:
                if "text" in e:
                    self.assertIn(e["kind"], ("typo_big", "typo_sub"))
                    self.assertFalse(re.search(r"\d|만\s?원|\d{2,4}-\d{3,4}", e["text"]), e["text"])
                    self.assertTrue(e["text"].strip())

    def test_events_on_caption_starts(self):
        for ep, p, n, s in self.each():
            for e in s["events"]:
                self.assertTrue(any(abs(e["t"] - t) <= 1 / 12 + 1e-3 for t in s["lines"] + [s["t0"]]), (ep, n, e))
                self.assertTrue(s["t0"] - 1e-3 <= e["t"] < s["t1"])

    def test_no_episode_hardcoding(self):
        src = (ROOT / "webapp" / "hy" / "collage_scene.py").read_text(encoding="utf-8")
        self.assertNotIn("ep01", src)


if __name__ == "__main__":
    unittest.main()
