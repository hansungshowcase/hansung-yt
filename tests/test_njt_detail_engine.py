# -*- coding: utf-8 -*-
"""njt_detail 엔진 시험 (#6876): 스톡·확대 0, 대사와 1:1인 실물, 모션 도해, 컷 싱크.
실제 에피소드는 건드리지 않고 tests/fixtures/njt_ep02 를 임시 에피소드로 복사해 계획만 만든다(렌더·네트워크 없음).
실행: python -m pytest tests/test_njt_detail_engine.py -q
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webapp"))

from hy import common as C  # noqa: E402
from hy import njt_detail_engine as N  # noqa: E402
from hy import njt_motion_lib as L  # noqa: E402
from hy import stages as S  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "njt_ep02"
EP = "ep_njttest"
ENGINE_FILES = (ROOT / "webapp" / "hy" / "njt_detail_engine.py", ROOT / "webapp" / "hy" / "njt_motion_lib.py")
ALLOWED = {"chapter_wipe", "kinetic_num", "data_chart", "split_vs", "diagram", "motion_diagram", "real_clip", "real_photo"}
CHART_KINDS = ("bar_price_350_550", "bar_door_850_1100", "stack_total_cost", "gauge_heat_38c", "flow_airflow_vs",
               "led_pos_compare", "gauge_as_downtime", "flow_drain_paths", "roadmap_4steps", "bar_sizes_4_8")

# 브라우저 없이 컴포지션 스크립트를 돌리는 가짜 캔버스: 크기 변환 호출과 drawImage 크기만 기록한다.
NODE_HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const code = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'));
let banned = [], draws = [], bad = [];
const grad = { addColorStop() {} };
const base = {
  measureText: s => ({ width: String(s).length * 20 }),
  createLinearGradient: () => grad, createRadialGradient: () => grad, createPattern: () => grad,
  getLineDash: () => [],
  drawImage: (im, ...a) => {
    const wh = a.length >= 8 ? a.slice(6, 8) : a.slice(2, 4);
    draws.push({ key: im._key, w: wh[0], h: wh[1] });
  },
};
const ctx = new Proxy(base, {
  get(t, k) {
    if (k in t) return t[k];
    if (k === 'scale' || k === 'setTransform' || k === 'transform') return () => banned.push(k);
    return (...a) => { if (a.some(v => typeof v === 'number' && !Number.isFinite(v))) bad.push(String(k)); };
  },
  set(t, k, v) { t[k] = v; return true; },
});
const keys = {};
class Image {
  set src(v) { this._key = keys[v]; this.naturalWidth = 1376; this.naturalHeight = 768; this.width = 1376; this.height = 768;
    queueMicrotask(() => this.onload && this.onload()); }
}
const sandbox = {
  Image, console, Math, JSON, Promise, queueMicrotask,
  document: { getElementById: () => ({ getContext: () => ctx }), fonts: { ready: Promise.resolve() } },
  gsap: { timeline: () => ({ to() {}, seek() {}, time: () => 0 }) },
};
sandbox.window = { addEventListener() {} };
const srcMap = JSON.parse(/const IMG_SRC = (\{.*?\});\r?\n/s.exec(code)[1]);
for (const [k, v] of Object.entries(srcMap)) keys[v] = keys[v] || k;
vm.createContext(sandbox);
vm.runInContext(code + '\n;globalThis.__t = { BEATS, renderAt, loadPromises };', sandbox);
(async () => {
  const t = sandbox.__t;
  await Promise.all(t.loadPromises);
  const out = { banned: [], varying: [], nonfinite: [], beats: t.BEATS.length, images: 0 };
  for (const b of t.BEATS) {
    const seen = {};
    for (const lt of [0, 0.1, 0.25, b.dur / 2, b.dur - 0.03]) {
      banned = []; draws = []; bad = [];
      t.renderAt(b.t0 + lt);
      if (banned.length) out.banned.push([b.beat_idx, lt, banned]);
      if (bad.length) out.nonfinite.push([b.beat_idx, b.format, b.mode, b.motion_kind, lt, bad.slice(0, 3)]);
      const now = {};
      for (const d of draws) (now[d.key] = now[d.key] || []).push(d.w.toFixed(4) + 'x' + d.h.toFixed(4));
      for (const [k, v] of Object.entries(now)) {
        const sig = [...new Set(v)].sort().join(',');
        out.images++;
        if (seen[k] === undefined) seen[k] = sig;
        else if (seen[k] !== sig) out.varying.push([b.beat_idx, b.format, k, seen[k], sig]);
      }
    }
  }
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(e.stack || e); process.exit(1); });
"""


def make_episode(base: Path) -> None:
    """고정 자료로 임시 에피소드를 만든다. 영상·그림은 파일 존재만 필요해서 아주 작은 대체 파일을 쓴다."""
    from PIL import Image

    ed = base / EP
    w = ed / "work"
    for d in (w / "sdr", w / "explain_cards", ed / "showcase"):
        d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(FIX / "narration.srt", w / "narration.srt")
    shutil.copy2(FIX / "section_timing.json", w / "section_timing.json")
    meta = {"quality_audit": {"category": "sliding_multideck"}, "produce_style_overrides": {"visual_engine": "njt_detail"}}
    (ed / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    for code in ("0473", "0474", "0475", "0476", "0478", "0480", "0483"):
        (w / "sdr" / f"IMG_{code}_sdr.mp4").write_bytes(b"stub")
    tiny = Image.new("RGBA", (8, 8), (13, 148, 136, 255))
    for fn in {spec[0] for spec in N.DIAGRAM_SPECS.values()}:
        tiny.save(w / "explain_cards" / fn)
    for fn in ("ep_case.png", "ep_prop.png"):
        tiny.save(ed / "showcase" / fn)


class _TempEpisode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="njt_test_"))
        make_episode(cls.tmp)
        cls.patch = mock.patch.object(C, "EPISODES", cls.tmp)
        cls.patch.start()
        cls.timings = json.loads((FIX / "section_timing.json").read_text(encoding="utf-8"))
        cls.manifest = N.load_real_manifest(EP)
        cls.plans = N.build_plans(EP, cls.timings)
        cls.beats = [(p, b) for p in cls.plans for b in p["beats"]]

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def html(self, beats):
        return N._build_section_hf_html("t", beats, C.work_dir(EP) / "explain_cards", showcase_dir=C.ep_dir(EP) / "showcase")


class NjtPlanTest(_TempEpisode):
    def test_no_stock_symbols_in_engine(self):
        for f in ENGINE_FILES:
            body = f.read_text(encoding="utf-8").lower()
            for word in ("stock_broll", "stock_by_mode", "stock_bright", "renderstockbroll", "unsplash", "pexels"):
                self.assertNotIn(word, body, f"{f.name}: {word}")

    def test_plan_has_zero_stock_and_zoom(self):
        self.assertEqual(len(self.plans), 9)
        for plan in self.plans:
            N.assert_no_banned_formats(plan)
        for _, b in self.beats:
            self.assertIn(b["format"], ALLOWED)
            self.assertNotIn("stock_img", b)
        with self.assertRaises(ValueError):
            N.assert_no_banned_formats({"sec_idx": 0, "beats": [{"idx": 0, "format": "diagram_zoom"}]})

    def test_html_has_no_scale_calls(self):
        for plan in self.plans:
            html = self.html(plan["beats"])
            self.assertIsNone(re.search(r"ctx\.scale\(", html))
            for word in ("enterSc", "renderDiagramZoom", "zoompan"):
                self.assertNotIn(word, html)
        for f in ENGINE_FILES:
            self.assertNotIn("ctx.scale(", f.read_text(encoding="utf-8"))

    def _synthetic_beats(self):
        """고정 자료에 안 나오는 도해·오버레이·차트·카드까지 모두 한 번씩 그려 보게 하는 컷."""
        rows = []
        for kind in L.MOTION_KINDS:
            rows.append({"format": "motion_diagram", "mode": "checklist_final", "motion_kind": kind,
                         "motion_title": L.MOTION_TITLES[kind]})
        for mode, spec in N.DIAGRAM_SPECS.items():
            rows.append({"format": "diagram", "mode": mode, "img": spec[0], "label": spec[1]})
        rows.append({"format": "split_vs", "mode": "air_closed", "img": N.DIAGRAM_SPECS["air_closed"][0],
                     "split_title": "앞문형", "split_items": [{"t": 0.0, "txt": "하나"}, {"t": 0.24, "txt": "둘"}]})
        for ck in CHART_KINDS:
            rows.append({"format": "data_chart", "mode": "cost_trap", "chart_kind": ck})
        rows.append({"format": "chapter_wipe", "mode": "air_closed", "chapter_tag": "POINT 01", "chapter_title": "제목"})
        rows.append({"format": "kinetic_num", "mode": "cost_trap", "kinetic": {"big": "350만 원", "sub": "본체값", "pill": "확인"}})
        rows.append({"format": "quote_card", "mode": "checklist_final", "quote_main": "총액을 보세요", "quote_sub": "항목"})
        rows.append({"format": "showcase_hero", "mode": "air_closed", "hero_img": "ep_case.png", "prop_img": "ep_prop.png",
                     "hero_tags": [{"t": 0.0, "txt": "미닫이"}, {"t": 0.8, "txt": "유리문"}]})
        photo = next(e for e in self.manifest if e["id"] == "photo_outdoor_unit_wall")
        for fit in ("cover", "contain"):
            rows.append({"format": "real_photo", "mode": "heat_out", "real_id": photo["id"], "real_path": photo["path"],
                         "real_label": "실외기", "real_fit": fit})
        for n, b in enumerate(rows):
            b.update(idx=n, dur=2.4, cue_offsets=[0.0, 0.8, 1.6])
        return rows

    def test_graphic_scale_invariant_runtime(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node 없음")
        self.assertEqual(len(L.MOTION_KINDS), 22)
        self.assertEqual(len(L.OVERLAY_EXTRA_MODES), 18)
        harness = self.tmp / "harness.js"
        harness.write_text(NODE_HARNESS, encoding="utf-8")
        groups = [p["beats"] for p in self.plans] + [self._synthetic_beats()]
        images = 0
        for n, beats in enumerate(groups):
            page = self.tmp / f"page_{n}.html"
            page.write_text(self.html(beats), encoding="utf-8")
            r = subprocess.run([node, str(harness), str(page)], capture_output=True, text=True, encoding="utf-8",
                               timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(r.returncode, 0, f"묶음 {n}: {r.stderr[-1500:]}")
            out = json.loads(r.stdout)
            self.assertEqual(out["beats"], len(beats))
            self.assertEqual(out["banned"], [], f"묶음 {n}: 크기 변환 호출")
            self.assertEqual(out["varying"], [], f"묶음 {n}: 그림 크기가 시간에 따라 변함")
            self.assertEqual(out["nonfinite"], [], f"묶음 {n}: 좌표 계산 오류")
            images += out["images"]
        self.assertGreater(images, 100)

    def test_real_assets_are_whitelisted(self):
        by_id = {e["id"]: e for e in self.manifest}
        real = [(p, b) for p, b in self.beats if b["format"] in ("real_clip", "real_photo")]
        self.assertTrue(real)
        for plan, b in real:
            e = by_id[b["real_id"]]
            self.assertTrue(e["verified_by"])
            self.assertEqual(b["mode_src"], "keyword")
            self.assertTrue(any(N._need_hit(e, t) for t in b["keyword_cues"]), b["cues"])
            path = b["real_path"].replace("\\", "/").lower()
            for bad in ("stock_bright", "unsplash", "source/cutouts"):
                self.assertNotIn(bad, path)
        for plan in self.plans:
            self.assertEqual(N.validate_plan_real_assets(plan, self.manifest), [])
        forged = {"sec_idx": 0, "beats": [{"idx": 0, "format": "real_photo", "real_id": "없는것", "dur": 1.0}]}
        self.assertTrue(N.validate_plan_real_assets(forged, self.manifest))
        # Q1: 실외기 사진은 외치형을 설명하는 두 대목에만 나오고 가격·배관비·마무리 자막에는 안 나온다
        outdoor = [(p["sec_idx"] + 1, " ".join(b["cues"])) for p, b in real if b["real_id"] == "photo_outdoor_unit_wall"]
        self.assertEqual([s for s, _ in outdoor], [5, 8])
        self.assertIn("에어컨 실외기처럼", outdoor[0][1])
        self.assertIn("외치형을 먼저", outdoor[1][1])

    def _plans_with_manifest(self, entries):
        f = self.tmp / "manifest_tmp.json"
        f.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        with mock.patch.object(N, "_manifest_path", return_value=f):
            return N.load_real_manifest(EP), N.build_plans(EP, self.timings)

    def _raw_manifest(self):
        return json.loads(N._manifest_path().read_text(encoding="utf-8"))

    def test_unverified_manifest_entry_is_ignored(self):
        loaded, plans = self._plans_with_manifest([dict(e, verified_by="") for e in self._raw_manifest()])
        self.assertEqual(loaded, [])
        stat = N.plan_stats(plans)
        self.assertEqual(stat["real_clip"] + stat["real_photo"], 0)

    def test_wrong_product_is_rejected(self):
        entries = self._raw_manifest()
        meat = dict(entries[0], id="clip_meat_case", product="meat")
        loaded, plans = self._plans_with_manifest([meat] + entries)
        self.assertNotIn("clip_meat_case", [e["id"] for e in loaded])
        self.assertNotIn("clip_meat_case", N.plan_stats(plans)["real_assets"])

    def test_visual_matches_beat_topic(self):
        wrong = []
        for plan, b in self.beats:
            if b["format"] not in ("diagram", "split_vs"):
                continue
            topic = b["topic"]
            ok = {N.DIAGRAM_SPECS[m][0] for m in [topic] + N.TOPIC_GROUP.get(topic, []) if m in N.DIAGRAM_SPECS}
            if b["img"] not in ok:
                wrong.append((plan["sec_idx"] + 1, b["idx"], topic, b["img"]))
        self.assertEqual(wrong, [])

    def test_asset_caps_preserved(self):
        uses: dict = {}

        def add(key):
            uses[key] = uses.get(key, 0) + 1

        for _, b in self.beats:
            f = b["format"]
            if f == "data_chart":
                add(("text", "chart", b["chart_kind"]))
            elif f == "kinetic_num":
                add(("text", "kin", b["kinetic"]["big"]))
            elif f == "chapter_wipe":
                add(("text", "chapter", b["chapter_title"]))
            elif f == "split_vs":
                add(("text", "split", b["split_title"]))
                add(("image", N._img_key(b["mode"], b["img"])))
            elif f == "diagram":
                add(("image", N._img_key(b["mode"], b["img"])))
            elif f == "motion_diagram":
                add(("image", "motion", b["motion_kind"]))
            else:
                add(("real", b["real_src"]))
        cap = {"text": 1, "image": 3, "real": 2}
        self.assertEqual({k: v for k, v in uses.items() if v > cap[k[0]]}, {})

    def test_beats_cover_section_and_snap_to_cues(self):
        cues = N._parse_srt(C.work_dir(EP) / "narration.srt")
        for plan in self.plans:
            beats = plan["beats"]
            self.assertAlmostEqual(beats[0]["t0"], 0.0, delta=0.001)
            self.assertAlmostEqual(beats[-1]["t1"], plan["seg_dur"], delta=0.001)
            for a, b in zip(beats, beats[1:]):
                self.assertAlmostEqual(a["t1"], b["t0"], delta=0.001)
                at = plan["sec_start"] + b["t0"]
                self.assertLessEqual(min(abs(c["t0"] - at) for c in cues), 0.0011, (plan["sec_idx"] + 1, b["idx"]))

    def test_real_clip_budget(self):
        total = clips = 0.0
        for plan in self.plans:
            sec = sum(b["dur"] for b in plan["beats"] if b["format"] == "real_clip")
            self.assertLessEqual(sec, 0.15 * plan["seg_dur"] + 1e-6, plan["sec_idx"] + 1)
            clips += sec
            total += plan["seg_dur"]
        self.assertLessEqual(clips, 0.08 * total + 1e-6)

    def test_kelvin_blocks_are_uniform(self):
        """#6909-2 재발 방지: 색온도 세 구간은 같은 패널 컷 하나씩, 순서 고정, 사이에 다른 화면 없음."""
        panels = ["kelvin_switch_6500", "kelvin_switch_4000", "kelvin_switch_3000"]
        for sec in (4, 8):
            beats = self.plans[sec - 1]["beats"]
            at = [n for n, b in enumerate(beats) if str(b.get("motion_kind", "")).startswith("kelvin_switch_")]
            self.assertEqual([beats[n]["motion_kind"] for n in at], panels, sec)
            self.assertEqual(at, list(range(at[0], at[0] + 3)), sec)
            self.assertEqual(beats[at[0] - 1].get("motion_kind"), "kelvin_trio", sec)
            for n in at:
                kp = beats[n]["kp"]
                self.assertIsInstance(kp["t_rec"], (int, float), sec)
                if sec == 4:
                    self.assertIsInstance(kp["t_note"], (int, float))
                else:
                    self.assertIsNone(kp["t_note"])
        single = {"exp_mealkit_6500k.png", "exp_korean_banchan_4000k.png", "exp_fried_3000k.png",
                  "exp_home_unbox_color.png", "exp_light_compare.png"}
        self.assertEqual([(p["sec_idx"] + 1, b["idx"], b["img"]) for p, b in self.beats
                          if b["format"] in ("diagram", "split_vs") and b["img"] in single], [])
        for gone in ("kelvin_cycle", "color_true", "color_cast_warn"):
            self.assertNotIn(gone, L.MOTION_JS)
        branch = " || ".join(f"kind === '{k}'" for k in panels)
        self.assertEqual(L.MOTION_JS.count(branch), 1)
        self.assertEqual(L.MOTION_JS.count("kind === 'kelvin_switch_"), 3)
        packed = self.html(self.plans[3]["beats"])
        self.assertIn('"t_note"', packed)

    def test_connector_goes_to_led(self):
        """#6909-3: 색온도에서 조명 위치로 넘어가는 연결 대사는 조명 위치 주제."""
        for text in ("불빛 색깔을 정하셨으면 그 불이", "어디에 달려 있는지도 같이", "색깔을 아무리 잘 골라도 맨 위"):
            self.assertEqual(N._keyword_mode(text, 3), "led_shadow", text)
        self.assertEqual(N._keyword_mode("똑같은 반찬도 쇼케이스 불빛", 3), "light_overview")

    def test_ep02_fixture_counts(self):
        stat = N.plan_stats(self.plans)
        self.assertEqual(stat["stock"], 0)
        self.assertEqual(stat["zoom"], 0)
        self.assertGreaterEqual(stat["real_clip"], 5)
        self.assertGreaterEqual(stat["motion_diagram"], 20)


class NjtMotionAssetTest(_TempEpisode):
    """#6897: 모션 도해의 냉장고·실외기는 실물 누끼(없으면 정밀 벡터)로 그린다."""

    FILES = ("ep_case.png", "banchan_sliding.png", "banchan_open.png", "outdoor_ac.png")

    def _motion_html(self, kind):
        beat = {"format": "motion_diagram", "mode": "checklist_final", "motion_kind": kind,
                "motion_title": L.MOTION_TITLES[kind], "idx": 0, "dur": 2.4, "cue_offsets": [0.0, 0.8, 1.6]}
        html = self.html([beat])
        return json.loads(re.search(r"const IMG_SRC = (\{.*?\});\r?\n", html, re.S).group(1))

    def test_motion_assets_table(self):
        self.assertLessEqual(set(L.MOTION_ASSETS), set(L.MOTION_KINDS))
        self.assertEqual(set(L.MOTION_ASSETS), {
            "sliding_door", "air_curtain", "outdoor_fan", "wall_pipe", "heat_exchange", "clearance_gap",
            "vent_flow", "drain_evap", "kelvin_switch_6500", "kelvin_switch_4000", "kelvin_switch_3000",
            "kelvin_trio", "led_shelves", "twin_cases", "spec_options"})
        for files in L.MOTION_ASSETS.values():
            self.assertLessEqual(set(files), set(self.FILES))

    def test_motion_asset_injected(self):
        self.assertIn("ep_case.png", self._motion_html("sliding_door"))
        self.assertNotIn("ep_case.png", self._motion_html("quote_sheets"))

    def test_motion_asset_missing_is_safe(self):
        self.assertFalse((C.ep_dir(EP) / "showcase" / "banchan_sliding.png").exists())
        self.assertNotIn("banchan_sliding.png", self._motion_html("kelvin_trio"))

    def test_no_box_fridge_helpers(self):
        body = ENGINE_FILES[1].read_text(encoding="utf-8")
        for gone in ("mdCaseBody", "mdLightCone"):
            self.assertNotIn(gone, body)
        for need in ("mdAsset(", "mdCaseVector(", "mdAcVector("):
            self.assertIn(need, body)
        self.assertGreaterEqual(body.count("mdAsset("), 17)

    def test_ep02_motion_assets_exist(self):
        folder = ROOT / "episodes" / "ep02" / "showcase"
        if not folder.is_dir():
            self.skipTest("ep02 showcase 없음")
        for fn in self.FILES:
            self.assertTrue((folder / fn).is_file(), fn)


class NjtLedCompareTest(_TempEpisode):
    """#6926: 조명 위치 설명은 막대표 대신 좌우 실물 쇼케이스 비교 모션."""

    OLD_KIND = "bar_led_" + "brightness"

    def _real_image_html(self, beats):
        from PIL import Image

        folder = Path(tempfile.mkdtemp(prefix="njt_led_", dir=self.tmp))
        Image.new("RGBA", (8, 8), (13, 148, 136, 255)).save(folder / "banchan_sliding.png")
        return N._build_section_hf_html("t", beats, C.work_dir(EP) / "explain_cards", showcase_dir=folder)

    @staticmethod
    def _img_src(html):
        return json.loads(re.search(r"const IMG_SRC = (\{.*?\});\r?\n", html, re.S).group(1))

    @staticmethod
    def _led_beats():
        return [{"format": "data_chart", "mode": "led_shadow", "chart_kind": "led_pos_compare",
                 "idx": 0, "dur": 3.231, "cue_offsets": [0, 1.837]},
                {"format": "motion_diagram", "mode": "led_shadow", "motion_kind": "led_shelves",
                 "motion_title": L.MOTION_TITLES["led_shelves"], "idx": 1, "dur": 1.636, "cue_offsets": [0]}]

    def test_led_compare_replaces_bar_chart(self):
        for f in ENGINE_FILES:
            self.assertNotIn(self.OLD_KIND, f.read_text(encoding="utf-8"), f.name)
        self.assertEqual(N._pick_data_chart_kind("", "led_shadow"), "led_pos_compare")
        beats = self.plans[3]["beats"]
        at = [n for n, b in enumerate(beats)
              if b["format"] == "data_chart" and b.get("chart_kind") == "led_pos_compare"]
        self.assertEqual(len(at), 1)
        # 고정 자료의 자막 나눔은 실제 ep02 와 달라 이 컷이 '천장에만 불이 하나' 대목에 온다
        self.assertIn("천장에만 불이 하나", " ".join(beats[at[0]]["cues"]))
        self.assertTrue(any(b.get("motion_kind") == "led_shelves" for b in beats[at[0] + 1:]))

    def test_chart_asset_injected(self):
        self.assertEqual(N.CHART_ASSETS, {"led_pos_compare": ("banchan_sliding.png",)})
        chart = self._led_beats()[:1]
        self.assertIn("banchan_sliding.png", self._img_src(self._real_image_html(chart)))
        self.assertNotIn("banchan_sliding.png", self._img_src(self.html(chart)))

    def test_led_cuts_runtime_with_real_image(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node 없음")
        harness = self.tmp / "harness_led.js"
        harness.write_text(NODE_HARNESS, encoding="utf-8")
        page = self.tmp / "page_led.html"
        page.write_text(self._real_image_html(self._led_beats()), encoding="utf-8")
        r = subprocess.run([node, str(harness), str(page)], capture_output=True, text=True, encoding="utf-8",
                           timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        out = json.loads(r.stdout)
        self.assertEqual(out["beats"], 2)
        self.assertEqual(out["banned"], [])
        self.assertEqual(out["varying"], [])
        self.assertEqual(out["nonfinite"], [])
        self.assertGreaterEqual(out["images"], 2)
        compare = re.search(r"function drawLedPosCompare\(b, lt\) \{(.*?)\n\}", L.MOTION_JS, re.S).group(1)
        shelves = re.search(r"kind === 'led_shelves'\) \{(.*?)\n  \}", L.MOTION_JS, re.S).group(1)
        for body, count in ((compare, 4), (shelves, 3)):
            self.assertNotIn("%", body)
            self.assertNotIn("mdPill(", body)
            sizes = [int(v) for v in re.findall(r"mdPillBig\([^()]*,\s*(\d+)\)", body)]
            self.assertEqual(len(sizes), count)
            self.assertGreaterEqual(min(sizes), 44)


class NjtStagesTest(_TempEpisode):
    def test_stage5_skips_stock_for_njt(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("네트워크 호출")) as net:
            msg = S._run_stage_impl(EP, 5, lambda *a: None)
        net.assert_not_called()
        self.assertIn("건너뜀", msg)
        self.assertFalse((C.work_dir(EP) / "unsplash.txt").exists())

    def test_stage8_sfx_uses_format_field(self):
        idx = 2
        plan = dict(self.plans[idx], engine_rev=N.engine_rev(), srt_hash=N.srt_hash(EP))
        sc = N.section_dir(EP, idx)
        sc.mkdir(parents=True, exist_ok=True)
        (sc / "seg.mp4").write_bytes(b"cached")
        (sc / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        timeline = C.work_dir(EP) / "timeline"
        timeline.mkdir(exist_ok=True)
        want = S._section_seg_dur(idx, self.timings)
        self.assertTrue(N.transition_times(plan))
        sections = [{"idx": i, "heading": t["heading"]} for i, t in enumerate(self.timings)]
        with mock.patch.object(S, "_probe_duration", return_value=want), \
                mock.patch.object(S, "_build_section_visual_spec", return_value={}), \
                mock.patch.object(N, "render_section_njt", side_effect=AssertionError("이중 렌더")):
            segs, trans, got = S._render_single_section_timeline_beats(
                EP, idx, self.timings[idx], self.timings, sections, [], 100.0, lambda *a: None)
        self.assertTrue(trans)
        self.assertEqual(got, want)
        self.assertEqual(segs[0].read_bytes(), b"cached")


if __name__ == "__main__":
    unittest.main()
