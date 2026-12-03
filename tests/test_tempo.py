# -*- coding: utf-8 -*-
"""말속도(tempo.py) 단위 시험. 임시 폴더의 합성 wav 만 쓴다(전사·TTS·전송·업로드 없음, ffmpeg 만 실행).
실행: python -X utf8 tests/test_tempo.py
"""
import hashlib
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))

from hy import common as C  # noqa: E402
from hy import tempo as T  # noqa: E402

MAP = {"sections": [
    {"base_start": 0.0, "base_end": 10.0, "new_start": 0.0, "new_end": 7.5, "scale": 7.5 / 9.0, "removed": [[2.0, 3.0]]},
    {"base_start": 10.5, "base_end": 20.5, "new_start": 7.75, "new_end": 16.0, "scale": 0.825, "removed": []},
]}


class MapTimeTest(unittest.TestCase):
    def test_values(self):
        k = 7.5 / 9.0
        self.assertAlmostEqual(T.map_time(1.0, MAP), 1.0 * k, places=3)      # 잘린 구간 앞
        self.assertAlmostEqual(T.map_time(2.5, MAP), 2.0 * k, places=3)      # 잘린 구간 안 -> 구간 시작
        self.assertAlmostEqual(T.map_time(5.0, MAP), 4.0 * k, places=3)      # 잘린 구간 뒤
        self.assertAlmostEqual(T.map_time(10.25, MAP), 7.625, places=3)      # 섹션 쉼
        self.assertAlmostEqual(T.map_time(12.5, MAP), 7.75 + 2 * 0.825, places=3)
        self.assertEqual(T.map_time(99.0, MAP), 16.0)                        # 끝 너머
        self.assertEqual(T.map_time(-1.0, MAP), 0.0)

    def test_monotonic(self):
        vals = [T.map_time(i * 0.01, MAP) for i in range(2200)]
        self.assertTrue(all(b >= a for a, b in zip(vals, vals[1:])))

    def test_short_line_pushes_next(self):
        srt = "1\n00:00:02,000 --> 00:00:03,000\n가\n\n2\n00:00:03,000 --> 00:00:05,000\n나\n"
        out = T.map_srt(srt, MAP)
        self.assertIn("00:00:01,667 --> 00:00:01,917\n가", out)
        self.assertIn("00:00:01,917 --> ", out)


class CheckSyncTest(unittest.TestCase):
    def test_merge_blips(self):
        sil = [(1.0, 1.5), (1.512, 1.59), (1.7, 1.75), (3.0, 3.05)]
        self.assertEqual(T.merge_blips(sil, 0.03, 0.18), ([(1.0, 1.59)], 1))

    def test_pairs_head_and_unpaired(self):
        tmap = {**MAP, "params": {"tempo": 1.2}}
        sil = [[(0.0, 0.05), (4.0, 5.0), (7.0, 8.0), (9.5, 9.99)], []]
        new = [(3.0, T.map_time(5.0, MAP) + 0.01)]
        c = T.check_sync(tmap, sil, new, [{"w": "a", "start": 5.12, "end": 5.5}])
        self.assertEqual((c["n"], c["unpaired"]), (1, 1))   # 섹션 맨 앞 제외, 0.3초 밖은 짝 없음
        self.assertAlmostEqual(c["max"], 0.01, places=3)
        self.assertEqual(c["word"]["n"], 1)


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(C, "EPISODES", Path(self.tmp.name)),
                  # 순음 합성음은 atempo 가 말 시작을 약 0.0215초 고르게 밀어 실제 기준(0.02)을 살짝 넘는다
                  mock.patch.object(T, "CHECK_MEDIAN", 0.03),
                  # 순음은 음량이 평평한 창이 많아 검사 창 비율이 낮다
                  mock.patch.object(T, "WAVE_COVER", 0.3)):
            p.start()
            self.addCleanup(p.stop)
        self.w = C.work_dir("ep99")
        (self.w / "tts").mkdir(parents=True)
        C.write_json(C.ep_dir("ep99") / "meta.json", {"produce_style_overrides": {"narration_tempo": 1.2}})
        tone = lambda sec: (8000 * np.sin(2 * np.pi * 220 * np.arange(int(sec * T.RATE)) / T.RATE)).astype("<i2")
        quiet = lambda sec: np.zeros(int(sec * T.RATE), dtype="<i2")
        sec = np.concatenate([tone(1.5), quiet(0.6), tone(1.5), quiet(0.35), tone(1.5)])
        dur = len(sec) / T.RATE
        timings, words, srt, parts, cur = [], [], [], [], 0.0
        for i in range(2):
            T._write_wav(self.w / "tts" / f"sec_{i+1:02d}.wav", sec)
            timings.append({"section_idx": i, "heading": "h", "dialogue": "d", "start_sec": round(cur, 3),
                            "duration_sec": round(dur, 3), "end_sec": round(cur + dur, 3), "wav": f"sec_{i+1:02d}.wav"})
            for n, st in enumerate((0.0, 2.1, 3.95)):
                words.append({"w": f"말{i}{n}", "start": round(cur + st, 3), "end": round(cur + st + 1.4, 3)})
                srt.append(f"{len(srt)+1}\n{T._srt_ts(cur+st)} --> {T._srt_ts(cur+st+1.4)}\n자막 {i} {n}\n")
            parts += [sec, quiet(0.55)] if i == 0 else [sec]
            cur += dur + 0.55
        T._write_wav(self.w / "narration.wav", np.concatenate(parts))
        C.write_json(self.w / "section_timing.json", timings)
        C.write_json(self.w / "words.json", words)
        C.atomic_write_text(self.w / "narration.srt", "\n".join(srt))
        self.orig = self.hashes()

    def hashes(self):
        return {n: hashlib.sha1((self.w / n).read_bytes()).hexdigest() for n in T.OUTPUTS}

    def test_twice_same_and_restore(self):
        base_srt = (self.w / "narration.srt").read_text(encoding="utf-8")
        m = T.apply("ep99", lambda s: None)
        first = self.hashes()
        T.apply("ep99", lambda s: None)
        self.assertEqual(first, self.hashes())
        (self.w / "tempo" / "tempo_map.json").write_text(json.dumps({**m, "base_sig": "x"}), encoding="utf-8")
        T.apply("ep99", lambda s: None)  # 다시 만들어도 같은 결과
        self.assertEqual(first, self.hashes())
        new_srt = (self.w / "narration.srt").read_text(encoding="utf-8")
        strip = lambda s: [ln for ln in s.split("\n") if "-->" not in ln]
        self.assertEqual(strip(base_srt), strip(new_srt))
        self.assertEqual(len(re.findall("-->", new_srt)), 6)
        timing = C.read_json(self.w / "section_timing.json", [])
        self.assertEqual(timing[0]["tempo"], 1.2)
        self.assertAlmostEqual(timing[1]["start_sec"] - timing[0]["end_sec"], 0.38, places=2)
        self.assertLess(T._wav_dur(self.w / "narration.wav"), 8.8)
        T.restore_base("ep99")
        self.assertEqual(self.orig, self.hashes())
        self.assertIsNone(T.load_map("ep99"))

    def test_option_off_restores(self):
        T.apply("ep99", lambda s: None)
        C.write_json(C.ep_dir("ep99") / "meta.json", {})
        T.apply("ep99", lambda s: None)
        self.assertEqual(self.orig, self.hashes())

    def test_map_without_base_fails(self):
        T.apply("ep99", lambda s: None)
        import shutil
        shutil.rmtree(self.w / "tempo" / "base")
        with self.assertRaises(RuntimeError):
            T.apply("ep99", lambda s: None)
        with self.assertRaises(RuntimeError):
            T.restore_base("ep99")

    def test_failed_check_leaves_live(self):
        with mock.patch.object(T, "_length_range", lambda ep: [999.0, 1000.0]), self.assertRaises(RuntimeError):
            T.apply("ep99", lambda s: None)
        self.assertEqual(self.orig, self.hashes())
        self.assertIsNone(T.load_map("ep99"))


if __name__ == "__main__":
    unittest.main()
