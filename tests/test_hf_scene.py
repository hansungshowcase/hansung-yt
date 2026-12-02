"""hf 설명 그래픽 엔진 단위시험 (렌더 없이)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))
from hy import collage_scene as CS  # noqa: E402
from hy import hf_scene as HF  # noqa: E402

EP = ROOT / "episodes" / "ep01"
WORK = EP / "work"


def _texts(o):
    """명세 props 에서 화면에 보이는 글만 모은다(좌표·식별자 제외)."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("el", "type", "color", "name", "icon", "mode", "variant", "size", "height", "focus", "count", "mark"):
                continue
            if k in ("value", "from", "to", "mm"):
                if v:
                    yield str(v)
                continue
            yield from _texts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _texts(v)
    elif isinstance(o, str):
        yield o


@unittest.skipUnless((WORK / "words.json").exists(), "ep01 작업 산출물 없음")
class HfSpecTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((EP / "hf_spec.json").read_text(encoding="utf-8"))
        t = json.loads((WORK / "section_timing.json").read_text(encoding="utf-8"))
        cls.tim = t if isinstance(t, list) else t["sections"]
        cls.words = json.loads((WORK / "words.json").read_text(encoding="utf-8"))
        mp = WORK / "tempo" / "tempo_map.json"
        cls.tmap = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else None
        cls.spec = HF.resolve_times(HF.map_spec(cls.raw, cls.tmap), cls.words, cls.tim)
        for sc in cls.spec["scenes"]:
            sc["beats"] = HF._tidy_beats(sc["beats"], sc["start"], sc["end"])
        cls.end = float(cls.tim[-1]["end_sec"])

    def test_cover_gap_beats(self):
        self.assertEqual(HF.validate_spec(self.spec, self.end, self.tim), [])

    def test_variants_exist(self):
        for s in self.raw["scenes"]:
            v = s["props"].get("variant")
            if v:
                src = (HF.TPL / f"t_{s['template']}.js").read_text(encoding="utf-8")
                self.assertTrue(f"'{v}'" in src or v.startswith("cond_") or v == "single", (s["id"], v))

    def test_frame_sum_matches_sections(self):
        for i in range(len(self.tim)):
            s0, s1 = HF._section_range(i, self.tim)
            frames = sum(HF.scene_frames(self.spec["scenes"][k]) for k in HF.section_scene_indexes(self.spec, i, self.tim))
            self.assertEqual(frames, round(s1 * 30) - round(s0 * 30))

    def test_scene_length(self):
        ds = [s["end"] - s["start"] for s in self.spec["scenes"]]
        self.assertTrue(all(2.0 <= d <= 25 for d in ds), ds)
        self.assertLessEqual(sum(ds) / len(ds), 11)

    def test_numbers_from_script(self):
        script = (EP / "script.md").read_text(encoding="utf-8") + (WORK / "narration.srt").read_text(encoding="utf-8")
        script += " ".join(w["w"] for w in self.words)
        have = set(re.findall(r"\d+", script.replace(",", " ")))
        # 대본이 한글 수사로 말한 값 (여섯 자→6, 백만 원→100, 스무 평→20, 열 평→10, 한 자→1)
        for word, num in (("여섯", "6"), ("네 가지", "4"), ("다섯", "5"), ("여덟", "8"), ("넉 자", "4"), ("네 자", "4"),
                          ("백만", "100"), ("스무", "20"), ("열 평", "10"), ("한 자", "1"), ("세 가지", "3"),
                          ("두 겹", "2"), ("한 겹", "1"), ("2겹", "2"), ("영하", "2")):
            if word in script:
                have.add(num)
        bad = []
        for s in self.raw["scenes"]:
            for t in _texts(s["props"]):
                bad += [(s["id"], n, t) for n in re.findall(r"\d+", t) if n not in have and n != "0"]
        self.assertEqual(bad, [])

    def test_no_brand_or_phone(self):
        blob = " ".join(t for s in self.raw["scenes"] for t in _texts(s["props"]))
        self.assertNotRegex(blob, r"한성|\d{2,4}-\d{3,4}-\d{4}")

    def test_html_contract(self):
        for s in self.spec["scenes"]:
            h = HF.build_scene_html(s, "olive")
            for need in ("data-composition-id", "data-duration", "window.__timelines[", "paused"):
                self.assertIn(need, h)
            body = h.replace((HF.TPL / "base.js").read_text(encoding="utf-8"), "")
            js = (HF.TPL / "base.js").read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
            for ban in ("Date.now", "Math.random(", "setTimeout", "setInterval", "repeat: -1", "repeat:-1", "https://"):
                self.assertNotIn(ban, body + js)

    def test_cache_key_changes(self):
        a, b = self.spec["scenes"][0], self.spec["scenes"][1]
        k = HF.scene_cache_key(a)
        c = json.loads(json.dumps(a))
        c["props"]["title"] = "다른 제목"
        self.assertNotEqual(k, HF.scene_cache_key(c))
        self.assertEqual(HF.scene_cache_key(b), HF.scene_cache_key(json.loads(json.dumps(b))))

    def test_auto_spec_generic(self):
        caps = CS.parse_srt(WORK / "narration.srt")
        secs = [{"heading": f"파트 {i}"} for i in range(len(self.tim))]
        a = HF.auto_spec("new", secs, self.tim, caps, ["IMG_0001"])
        self.assertTrue(any(s["real"] for s in a["scenes"]))
        res = HF.resolve_times(a, self.words, self.tim)
        self.assertEqual(HF.validate_spec(res, self.end, self.tim), [])

    def test_anchor_resolve(self):
        by = {s["id"]: s for s in self.spec["scenes"]}
        left = next(b for b in by["s02"]["beats"] if b.get("anchor") == "350만")
        b8 = next(b for b in by["s14"]["beats"] if b.get("anchor") == "2400")
        k = 1.0
        if self.tmap:
            from hy import tempo as T
            f = lambda t: T.map_time(t, self.tmap)
        else:
            f = lambda t: t
        self.assertTrue(f(8) - 0.1 <= left["at"] <= f(9.1) + 0.1, left)
        self.assertTrue(f(107.9) - 0.1 <= b8["at"] <= f(110) + 0.1, b8)

    def test_map_spec(self):
        spec = {"timebase": "base", "scenes": [{"id": "a", "start": 0.0, "end": 10.0, "real": {"clip": "x", "from": 2.0, "to": 6.0},
                "photos": [{"src": "p.png", "at": 4.0, "circle": {"at": 6.0}, "swap": [{"src": "q.png", "at": 8.0}]}],
                "beats": [{"at": 0.0, "el": "a"}, {"at": 0.1, "el": "b"}, {"at": 5.0, "el": "a", "act": "hl"}, {"at": 5.4, "el": "a", "act": "hl"}]}]}
        half = lambda t, m: t * 0.5
        out = HF.map_spec(spec, {"x": 1}, mt=half)["scenes"][0]
        self.assertEqual((out["end"], out["real"]["from"], out["real"]["to"]), (5.0, 1.0, 3.0))
        ph = out["photos"][0]
        self.assertEqual((ph["at"], ph["circle"]["at"], ph["swap"][0]["at"]), (2.0, 3.0, 4.0))
        self.assertGreaterEqual(out["beats"][1]["at"], 0.16)
        self.assertEqual(len(out["beats"]), 3)
        live = dict(spec, timebase="live")
        self.assertEqual(HF.map_spec(live, {"x": 1}, mt=half), live)
        self.assertEqual(spec["scenes"][0]["end"], 10.0)

    def test_photos_validated(self):
        d = HF.showcase_dir("ep01")
        self.assertEqual(HF.validate_spec(self.spec, self.end, self.tim, d), [])
        bad = json.loads(json.dumps(self.spec))
        bad["scenes"][0]["photos"] = [{"src": "none.png", "dock": [500, 800, 300]}]
        msg = " ".join(HF.validate_spec(bad, self.end, self.tim, d))
        self.assertIn("사진 없음", msg)
        self.assertIn("자막 영역", msg)

    def test_models_in_first_minute(self):
        names = {n for s in self.spec["scenes"] if s["start"] < 60 for n in HF.photo_sources(s)}
        self.assertGreaterEqual(len({n.split("_")[0] for n in names}), 6, names)

    def test_no_episode_hardcoding(self):
        src = (ROOT / "webapp/hy/hf_scene.py").read_text(encoding="utf-8")
        for p in HF.TPL.glob("t_*.js"):
            src += p.read_text(encoding="utf-8")
        self.assertNotRegex(src, r"ep01|정육")


if __name__ == "__main__":
    unittest.main()
