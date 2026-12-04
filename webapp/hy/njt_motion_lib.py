# -*- coding: utf-8 -*-
"""njt_detail 엔진의 내부 요소 모션 JS (공용 도우미 5개 · 모션 도해 24종 · 도해 추가 오버레이 18종).

원칙: 캔버스 배율 변환과 시간에 따라 변하는 그림 크기를 쓰지 않는다.
움직임은 위치 이동·회전(팬)·투명도·색 섞기·선 그리기·막대 길이·숫자 올리기만 쓴다.
njt_detail_engine._build_section_hf_html 이 MOTION_JS 를 <script> 안에 그대로 끼워 넣는다.
"""

MOTION_KINDS = (
    "sliding_door", "air_curtain", "outdoor_fan", "wall_pipe", "heat_exchange", "clearance_gap",
    "vent_flow", "drain_evap", "kelvin_switch_6500", "kelvin_switch_4000", "kelvin_switch_3000",
    "kelvin_cycle", "color_true", "color_cast_warn", "led_shelves", "size_ruler", "twin_cases",
    "quote_sheets", "quote_pick", "checklist_cards", "three_questions", "spec_options",
    "cost_stack_recap", "as_response",
)

MOTION_TITLES = {
    "sliding_door": "앞문형 미닫이 · 유리문이 냉기를 가둠",
    "air_curtain": "오픈형 · 찬 바람막 구조",
    "outdoor_fan": "외치형 · 열기와 소음을 밖으로",
    "wall_pipe": "외치형 · 벽 타공과 배관 연결",
    "heat_exchange": "안은 차갑게 · 열기는 밖으로",
    "clearance_gap": "내치형 · 벽·천장 이격 거리",
    "vent_flow": "하단 통풍구는 막지 않기",
    "drain_evap": "녹은 물 · 자동 증발접시",
    "kelvin_switch_6500": "6500K 주광색 · 쨍한 하얀빛",
    "kelvin_switch_4000": "4000K 주백색 · 낮 햇살빛",
    "kelvin_switch_3000": "3000K 전구색 · 따뜻한 윤기",
    "kelvin_cycle": "반찬 종류별 조명 색온도",
    "color_true": "원래 반찬 색감 그대로",
    "color_cast_warn": "초록·흰 반찬은 누렇게 보일 수 있음",
    "led_shelves": "선반마다 LED · 아랫단까지 환하게",
    "size_ruler": "기성 규격 4~8자",
    "twin_cases": "겉모양은 같아도 견적은 다름",
    "quote_sheets": "두세 군데 견적 비교",
    "quote_pick": "최저가만 고르면 붙는 추가비",
    "checklist_cards": "계약 전 확인할 네 가지",
    "three_questions": "계약 전에 물어볼 세 가지",
    "spec_options": "사양에 따라 달라지는 가격",
    "cost_stack_recap": "최종 안착 총액으로 비교",
    "as_response": "한여름 고장 · 동네 수리망",
}

OVERLAY_EXTRA_MODES = (
    "banchan_shop_open", "elec_bill_shock", "summer_humidity", "heavy_move", "thermos_lid",
    "woodwork_measure", "ladder_truck", "mealkit_6500k", "korean_banchan_4000k", "home_unbox_color",
    "fried_3000k", "showroom_test", "narrow_shop_ac", "floor_break", "hidden_fees_truck",
    "local_tech_van", "compressor_warranty", "happy_owner_closing",
)

MOTION_JS = r"""
// ─────── 공용 도우미 5개 ───────
function slideIn(lt, t0, dur, dx, dy) {
  const k = easeOutCubic((lt - t0) / (dur || 0.28));
  return { k: k, x: (dx || 0) * (1 - k), y: (dy || 0) * (1 - k) };
}
function countUp(v0, v1, k) { return Math.round(v0 + (v1 - v0) * clamp(k, 0, 1)); }
function lerpColor(a, b, k) {
  const p = h => {
    const s = h.replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16),
            s.length >= 8 ? parseInt(s.slice(6, 8), 16) / 255 : 1];
  };
  const x = p(a), y = p(b), t = clamp(k, 0, 1);
  const c = i => x[i] + (y[i] - x[i]) * t;
  return 'rgba(' + Math.round(c(0)) + ',' + Math.round(c(1)) + ',' + Math.round(c(2)) + ',' + c(3).toFixed(3) + ')';
}
function drawParticle(x, y, r, col, alpha) {
  ctx.save(); ctx.globalAlpha = clamp(alpha, 0, 1); ctx.fillStyle = col;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.restore();
}
function drawTick(x0, y, len, n) {
  ctx.save(); ctx.strokeStyle = '#334155'; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x0 + len, y); ctx.stroke();
  for (let i = 0; i <= n; i++) {
    const x = x0 + len * i / n;
    ctx.beginPath(); ctx.moveTo(x, y - (i % 5 === 0 ? 24 : 12)); ctx.lineTo(x, y); ctx.stroke();
  }
  ctx.restore();
}

// ─────── 그리기 조각 ───────
function mdBox(x, y, w, h, r, fill, stroke, lw) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 5; ctx.stroke(); }
}
function mdLine(x0, y0, x1, y1, col, lw) {
  ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = lw || 6; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke(); ctx.restore();
}
function mdText(txt, x, y, size, col, align) {
  ctx.save(); ctx.font = '900 ' + size + 'px "PT", sans-serif'; ctx.fillStyle = col || '#0F172A';
  ctx.textAlign = align || 'center'; ctx.fillText(txt, x, y); ctx.restore();
}
function mdSlide(lt, t0, x, y, dx, dy, draw) {
  const s = slideIn(lt, t0, 0.28, dx, dy);
  if (s.k <= 0.001) return;
  ctx.save(); ctx.globalAlpha = s.k; ctx.translate(x + s.x, y + s.y); draw(); ctx.restore();
}
function mdPill(txt, col, w) {
  mdBox(-w / 2, -38, w, 76, 38, col, null);
  mdText(txt, 0, 12, 34, '#FFFFFF');
}
function mdCue(b, i, fallback) {
  const c = b.cue_offsets || [];
  return (c.length > i) ? c[i] : fallback;
}
function mdCaseBody(x, y, w, h) {
  mdBox(x, y, w, h, 22, '#FFFFFF', '#334155', 6);
  mdBox(x, y, w, 64, [22, 22, 0, 0], '#99D5CB', '#334155', 4);
  mdBox(x, y + h - 90, w, 90, [0, 0, 22, 22], '#CBD5E1', '#334155', 4);
  for (let i = 1; i <= 3; i++) mdLine(x + 24, y + 64 + i * (h - 154) / 3.4, x + w - 24, y + 64 + i * (h - 154) / 3.4, '#94A3B8', 5);
}
function mdTrays(x, y, w, cols) {
  for (let i = 0; i < cols.length; i++) {
    const tx = x + i * (w / cols.length) + 14, tw = w / cols.length - 28;
    mdBox(tx, y + 44, tw, 70, [8, 8, 28, 28], '#E2E8F0', '#475569', 4);
    for (let k = 0; k < 7; k++) drawParticle(tx + 26 + k * (tw - 52) / 6, y + 38 - (k % 2) * 16, 24, cols[i], 1);
  }
}
function mdLightCone(col) {
  const g = ctx.createLinearGradient(0, 230, 0, 800);
  g.addColorStop(0, col); g.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = g;
  ctx.beginPath(); ctx.moveTo(870, 230); ctx.lineTo(1050, 230); ctx.lineTo(1370, 800); ctx.lineTo(550, 800); ctx.closePath(); ctx.fill();
  mdBox(850, 190, 220, 46, 16, '#334155', null);
}
function mdKelvinScene(b, lt, col, caption) {
  mdBox(520, 150, 880, 720, 28, '#475569', null);
  mdLightCone(col);
  mdTrays(600, 640, 720, ['#16A34A', '#DC2626', '#B45309']);
  mdBox(560, 756, 800, 22, 8, '#CBD5E1', null);
  const sx = 600 + 720 * ((lt * 0.5) % 1);
  ctx.save(); ctx.globalAlpha = 0.45; mdLine(sx - 18, 735, sx + 38, 600, '#FFFFFF', 16); ctx.restore();
  mdText(caption, 960, 928, 42, '#0F172A');
}
const KELVIN_COL = { k6500: '#DCEBFF', k4000: '#FFF4DC', k3000: '#FFD9A0' };

// ─────── 모션 도해 24종 ───────
function drawMotionKind(kind, b, lt) {
  const dur = Math.max(0.5, b.dur || 2.5);
  const c1 = mdCue(b, 1, Math.min(0.9, dur * 0.45));

  if (kind === 'sliding_door') {
    mdCaseBody(660, 220, 600, 640);
    const u = lt / 2.4, tri = 1 - Math.abs(2 * (u % 1) - 1), g = 270 * tri;
    const n = Math.round(g / 45);
    if (g < 20) {
      for (let k = 0; k < 8; k++) {
        const a = lt * 2.3 + k * Math.PI / 4;
        drawParticle(960 + Math.cos(a) * 210, 540 + Math.sin(a) * 180, 13, '#38BDF8', 0.9);
      }
    } else {
      for (let k = 0; k < n; k++) {
        const v = (lt * 0.9 + k / n) % 1;
        drawParticle(1230 + 140 * v, 340 + (k % 4) * 110, 13, '#38BDF8', Math.sin(v * Math.PI));
      }
    }
    mdBox(960, 292, 292, 470, 8, 'rgba(186,230,253,0.35)', '#0F766E', 7);
    const fx = 668 + 270 * tri;
    mdBox(fx, 296, 292, 470, 8, 'rgba(186,230,253,0.45)', '#0D9488', 7);
    mdLine(fx + 260, 480, fx + 260, 590, '#0F172A', 10);
    mdText(g < 20 ? '닫힘 · 냉기 보존' : '열림 · 냉기 유출', 960, 900, 40, g < 20 ? '#0D9488' : '#DC2626');
  }
  else if (kind === 'air_curtain') {
    mdBox(660, 220, 600, 640, 22, '#FFFFFF', '#334155', 6);
    mdBox(700, 220, 520, 56, 10, '#94A3B8', '#334155', 4);
    for (let i = 1; i <= 3; i++) mdLine(700, 330 + i * 130, 1160, 330 + i * 130, '#94A3B8', 6);
    const w = easeOutCubic((lt - c1) / 0.5);
    for (let k = 0; k < 12; k++) {
      const u = (lt * 0.9 + k / 12) % 1;
      drawParticle(1195 + (k % 3) * 18 + 180 * u * u * w, 280 + 520 * u, 14, '#38BDF8', Math.sin(u * Math.PI) * 0.95);
    }
    if (w > 0) {
      const ax = 1500 - 260 * w;
      for (let i = 0; i < 3; i++) drawChevron(ax + 90, 420 + i * 120, Math.PI, 26, '#DC2626', w);
      mdText('옆바람 → 찬 공기 유출', 1500, 320, 36, '#DC2626');
    }
    mdText('위에서 아래로 찬 바람막', 960, 900, 40, '#0369A1');
  }
  else if (kind === 'outdoor_fan') {
    mdBox(1300, 150, 46, 740, 6, '#D6D3D1', '#57534E', 4);
    mdCaseBody(660, 300, 420, 540);
    mdBox(1380, 430, 220, 320, 18, '#F1F5F9', '#334155', 6);
    ctx.save(); ctx.translate(1490, 590); ctx.rotate(lt * 2 * Math.PI * 1.2);
    for (let i = 0; i < 4; i++) {
      ctx.rotate(Math.PI / 2); ctx.fillStyle = '#64748B';
      ctx.beginPath(); ctx.ellipse(42, 14, 46, 20, 0.5, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
    drawParticle(1490, 590, 18, '#0F172A', 1);
    for (let k = 0; k < 6; k++) {
      const u = (lt * 0.9 + k / 6) % 1;
      drawChevron(1560 + 220 * u, 480 + (k % 3) * 100, 0, 20, '#DC2626', Math.sin(Math.PI * u));
    }
    mdLine(1080, 760, 1380, 700, '#B45309', 10);
    const t = 31 - 6 * easeOutCubic(lt / 1.6);
    mdText('실내 ' + Math.round(t) + '℃ ↓', 870, 230, 52, '#0D9488');
  }
  else if (kind === 'wall_pipe') {
    mdBox(1120, 150, 90, 740, 6, '#D6D3D1', '#57534E', 4);
    mdCaseBody(540, 330, 400, 520);
    mdBox(1420, 560, 270, 230, 18, '#F1F5F9', '#334155', 6);
    drawParticle(1530, 675, 70, '#94A3B8', 1);
    if (lt < 1.4) drawPulseRing(1165, 620, 24, lt, '#DC2626');
    const p = easeOutCubic((lt - 0.4) / 1.2);
    const path = [[940, 620], [1165, 620], [1320, 620], [1320, 700], [1420, 700]];
    const lens = [225, 155, 80, 100], L = 560;
    let left = L * p;
    for (let i = 0; i < 4 && left > 0; i++) {
      const f = Math.min(1, left / lens[i]), a = path[i], z = path[i + 1];
      mdLine(a[0], a[1], a[0] + (z[0] - a[0]) * f, a[1] + (z[1] - a[1]) * f, '#B45309', 14);
      left -= lens[i];
    }
    if (p > 0.99) {
      for (let k = 0; k < 3; k++) {
        let d = L * ((lt * 0.6 + k / 3) % 1);
        for (let i = 0; i < 4; i++) {
          if (d <= lens[i]) { const a = path[i], z = path[i + 1], f = d / lens[i];
            drawParticle(a[0] + (z[0] - a[0]) * f, a[1] + (z[1] - a[1]) * f, 11, '#38BDF8', 1); break; }
          d -= lens[i];
        }
      }
    }
    mdText('배관 거리 ' + countUp(0, 5, p) + 'm', 1470, 910, 46, '#B45309');
  }
  else if (kind === 'heat_exchange') {
    mdBox(660, 220, 600, 640, 22, '#FFFFFF', '#334155', 6);
    mdBox(690, 250, 540, 400, 14, '#E0F2FE', '#0284C7', 4);
    mdBox(690, 670, 540, 160, 14, '#FEE2E2', '#DC2626', 4);
    for (let k = 0; k < 8; k++) {
      const a = lt * 2.2 + k * Math.PI / 4;
      drawChevron(960 + Math.cos(a) * 200, 450 + Math.sin(a) * 140, Math.atan2(Math.cos(a) * 140, -Math.sin(a) * 200), 20, '#0284C7', 0.95);
    }
    for (let k = 0; k < 4; k++) {
      const u = (lt * 0.9 + k / 4) % 1, fade = Math.sin(u * Math.PI);
      drawChevron(590, 780 - 300 * u, -Math.PI / 2, 24, '#DC2626', fade);
      drawChevron(1330, 780 - 300 * u, -Math.PI / 2, 24, '#DC2626', fade);
    }
    mdText('안쪽: 냉기', 960, 462, 40, '#0369A1');
    mdText('기계실: 열기 배출', 960, 765, 40, '#B91C1C');
  }
  else if (kind === 'clearance_gap') {
    const k = easeOutCubic(lt / 1.0), d = 40 + 70 * k;
    mdBox(600, 130, 60, 750, 4, '#D6D3D1', '#57534E', 4);
    mdBox(600, 130, 780, 50, 4, '#D6D3D1', '#57534E', 4);
    mdCaseBody(660 + d, 300, 500, 560);
    mdLine(664, 560, 656 + d, 560, '#DC2626', 7);
    mdLine(664, 535, 664, 585, '#DC2626', 7); mdLine(656 + d, 535, 656 + d, 585, '#DC2626', 7);
    for (let i = 0; i < 4; i++) {
      const u = (lt * 0.8 + i / 4) % 1;
      drawChevron(660 + d / 2, 840 - 620 * u, -Math.PI / 2, 18, '#0D9488', Math.sin(u * Math.PI));
    }
    mdText('벽·천장 ' + countUp(0, 20, k) + 'cm 이격', 1480, 520, 48, '#B45309');
  }
  else if (kind === 'vent_flow') {
    mdCaseBody(860, 220, 560, 640);
    mdBox(880, 780, 520, 66, 8, '#334155', null);
    for (let i = 0; i < 9; i++) mdLine(910 + i * 58, 794, 910 + i * 58, 832, '#94A3B8', 6);
    const m = easeOutCubic((lt - c1) / 0.6);
    mdBox(650 - 220 * m, 700, 200, 160, 12, '#D6A66B', '#78350F', 5);
    mdText('상자', 750 - 220 * m, 792, 36, '#451A03');
    if (m > 0.35) {
      for (let k = 0; k < 5; k++) {
        const u = (lt * 0.85 + k / 5) % 1;
        drawChevron(520 + 500 * u, 813, 0, 20, '#38BDF8', Math.sin(u * Math.PI) * m);
      }
    }
    ctx.save(); ctx.globalAlpha = 1 - m; mdText('✕ 통풍구 막힘', 760, 650, 44, '#DC2626'); ctx.restore();
    mdSlide(lt, c1 + 0.45, 640, 600, 0, 18, () => mdPill('✓ 통풍 확보', '#0D9488', 340));
  }
  else if (kind === 'drain_evap') {
    mdCaseBody(660, 160, 600, 470);
    mdBox(780, 800, 360, 60, [8, 8, 30, 30], '#7DD3FC', '#334155', 6);
    for (let k = 0; k < 3; k++) {
      const u = (lt * 0.85 + k / 3) % 1;
      drawParticle(960, 640 + 150 * u, 15, '#0284C7', 1 - Math.max(0, u - 0.9) * 8);
      if (u > 0.9 || u < 0.35) {
        const v = u > 0.9 ? (u - 0.9) * 2.2 : 0.22 + u * 2.2;
        for (let j = 0; j < 3; j++) drawParticle(860 + j * 100, 790 - 120 * v, 20, '#94A3B8', 1 - v);
      }
    }
    mdText('물받이 접시에서 스스로 증발', 960, 910, 42, '#0369A1');
  }
  else if (kind === 'kelvin_switch_6500' || kind === 'kelvin_switch_4000' || kind === 'kelvin_switch_3000') {
    const key = 'k' + kind.slice(-4), k = easeOutCubic(lt / 0.5);
    mdKelvinScene(b, lt, lerpColor('#FFFFFF00', KELVIN_COL[key], k), kind.slice(-4) + 'K 조명');
  }
  else if (kind === 'kelvin_cycle') {
    const cues = b.cue_offsets || [0];
    let n = 0, t0 = 0;
    for (let i = 0; i < cues.length; i++) if (lt >= cues[i]) { n = i; t0 = cues[i]; }
    if (cues.length < 3) { n = Math.floor(lt / 0.9); t0 = n * 0.9; }
    const seq = [KELVIN_COL.k6500, KELVIN_COL.k4000, KELVIN_COL.k3000], names = ['6500K 주광색', '4000K 주백색', '3000K 전구색'];
    const i = n % 3, prev = n === 0 ? '#FFFFFF00' : seq[(n - 1) % 3];
    mdKelvinScene(b, lt, lerpColor(prev, seq[i], easeOutCubic((lt - t0) / 0.4)), names[i]);
  }
  else if (kind === 'color_true') {
    mdBox(560, 340, 800, 460, 24, '#FFFFFF', '#334155', 6);
    mdTrays(600, 520, 720, ['#16A34A', '#DC2626', '#B45309']);
    const edge = 600 + 720 * (1 - easeOutCubic((lt - 0.3) / 0.9));
    if (edge > 601) { ctx.fillStyle = 'rgba(214,199,140,0.78)'; ctx.fillRect(600, 420, edge - 600, 290); }
    mdLine(edge, 405, edge, 725, '#0F172A', 6);
    mdSlide(lt, 1.0, 960, 880, 0, 18, () => mdPill('✓ 원래 색 그대로', '#0D9488', 440));
  }
  else if (kind === 'color_cast_warn') {
    mdBox(560, 300, 800, 460, 24, '#FFFFFF', '#334155', 6);
    mdTrays(600, 480, 720, ['#16A34A', '#F8FAFC', '#E7F0D8']);
    ctx.save(); ctx.globalAlpha = 0.45 * easeOutCubic(lt / 0.8); ctx.fillStyle = '#EAB308'; ctx.fillRect(570, 310, 780, 440); ctx.restore();
    mdText('초록 나물 · 백김치 · 연두부', 960, 250, 44, '#334155');
    mdSlide(lt, c1, 960, 860, 0, 18, () => mdPill('! 누렇게 보일 수 있음', '#DC2626', 520));
  }
  else if (kind === 'led_shelves') {
    mdBox(630, 190, 660, 690, 22, '#FFFFFF', '#334155', 6);
    for (let i = 0; i < 3; i++) {
      const y = 260 + i * 210, k = easeOutCubic((lt - 0.2 - 0.3 * i) / 0.4);
      mdTrays(660, y + 24, 600, ['#16A34A', '#DC2626', '#B45309']);
      mdBox(655, y + 150, 610, 16, 6, '#CBD5E1', null);
      const g = ctx.createLinearGradient(0, y, 0, y + 150);
      g.addColorStop(0, 'rgba(15,23,42,0.35)'); g.addColorStop(1, 'rgba(15,23,42,0.85)');
      ctx.save(); ctx.globalAlpha = 0.55 * (1 - k) / 0.85; ctx.fillStyle = g; ctx.fillRect(655, y, 610, 150); ctx.restore();
      if (k > 0) mdLine(660, y, 660 + 600 * k, y, '#F59E0B', 11);
    }
    mdText('단별 LED 점등', 1540, 540, 46, '#B45309');
  }
  else if (kind === 'size_ruler') {
    const p = easeOutCubic(lt / dur * 1.1), len = 1400 * p;
    mdText('1자 ≈ 30cm', 960, 220, 52, '#0F172A');
    const labels = ['4자', '5자', '6자', '7자', '8자'];
    for (let i = 0; i < 5; i++) {
      const x = 260 + i * 280, on = len > i * 280 + 140;
      mdBox(x + 12, 330, 256, 200, 20, on ? '#0D9488' : '#E2E8F0', '#334155', 4);
      mdText(labels[i], x + 140, 455, 60, on ? '#FFFFFF' : '#64748B');
    }
    if (len > 4) { mdBox(260, 610, len, 90, 8, '#FDE68A', null); drawTick(260, 700, len, Math.max(1, Math.round(len / 40))); }
    mdText(countUp(1200, 2400, p) + 'mm', 960, 850, 92, '#B45309');
  }
  else if (kind === 'twin_cases') {
    mdSlide(lt, 0.0, 360, 280, -120, 0, () => mdCaseBody(0, 0, 440, 560));
    mdSlide(lt, 0.25, 1120, 280, 120, 0, () => mdCaseBody(0, 0, 440, 560));
    mdSlide(lt, 0.50, 580, 190, 0, -40, () => mdPill('A 업체 견적', '#0284C7', 320));
    mdSlide(lt, 0.75, 1340, 190, 0, -40, () => mdPill('B 업체 견적', '#DC2626', 320));
    mdSlide(lt, c1, 960, 570, 0, 18, () => mdText('=', 0, 0, 120, '#334155'));
  }
  else if (kind === 'quote_sheets' || kind === 'quote_pick') {
    const pick = kind === 'quote_pick';
    for (let i = 0; i < 3; i++) {
      const s = slideIn(lt, 0.15 * i, 0.28, 0, 60);
      if (s.k <= 0.001) continue;
      ctx.save(); ctx.globalAlpha = s.k; ctx.translate(560 + i * 400 + s.x, 520 + s.y); ctx.rotate((i - 1) * 0.12 * s.k);
      mdBox(-150, -220, 300, 440, 14, '#FFFFFF', '#334155', 5);
      mdText('견적서', 0, -150, 40, '#0F172A');
      for (let j = 0; j < 4; j++) mdLine(-105, -90 + j * 55, 105, -90 + j * 55, '#CBD5E1', 10);
      const q = pick ? 1 : easeOutCubic((lt - 0.5 - 0.3 * i) / 0.3);
      ctx.save(); ctx.globalAlpha = s.k * q;
      mdText(pick ? ['최저가', '견적 B', '견적 C'][i] : '₩ ?', 0, 170, pick ? 46 : 66, i === 0 && pick ? '#DC2626' : '#B45309');
      ctx.restore();
      ctx.restore();
    }
    if (pick) {
      mdSlide(lt, 0.55, 560, 230, 0, 18, () => mdPill('✓ 이걸로?', '#0284C7', 270));
      const tags = ['+ 부가세', '+ 운송·안착', '+ 배관비'];
      for (let j = 0; j < 3; j++) mdSlide(lt, c1 + 0.25 * j, 330 + j * 330, 860, 60, 0, () => mdPill(tags[j], '#DC2626', 300));
    } else {
      mdSlide(lt, c1, 960, 870, 0, 18, () => mdPill('어느 견적이 맞을까?', '#0F172A', 480));
    }
  }
  else if (kind === 'checklist_cards' || kind === 'three_questions') {
    const four = kind === 'checklist_cards';
    const faces = four ? ['앞문형·규격', '조명 색온도', '외치형·배수', '총액·여름 AS'] : ['1년 무상 보증?', '동네 수리망?', '국산 호환 부품?'];
    const n = faces.length, w = four ? 360 : 440, gap = 40, x0 = 960 - (n * w + (n - 1) * gap) / 2;
    for (let i = 0; i < n; i++) {
      const t0 = mdCue(b, i, 0.3 * i);
      mdSlide(lt, t0, x0 + i * (w + gap), 320, 0, 40, () => {
        const flip = four ? easeOutCubic((lt - t0 - 0.5) / 0.35) : 0;
        const a = ctx.globalAlpha;
        mdBox(0, 0, w, 460, 26, '#FFFFFF', '#0D9488', 6);
        ctx.globalAlpha = a * (1 - flip);
        mdText('?', w / 2, 280, 170, '#0D9488');
        if (!four) mdText(faces[i], w / 2, 390, 36, '#0F172A');
        if (flip > 0) {
          ctx.globalAlpha = a * flip;
          mdText('0' + (i + 1), w / 2, 180, 90, '#D97706');
          mdText(faces[i], w / 2, 320, 40, '#0F172A');
        }
      });
    }
    for (let k = 0; k < 3; k++) drawChevron(960 - 90 + k * 90, 860 + Math.sin(lt * 6 + k) * 9, Math.PI / 2, 18, '#0D9488', 0.9);
  }
  else if (kind === 'spec_options') {
    mdCaseBody(460, 280, 420, 560);
    const chips = ['열선 유리', '내치형 / 외치형', '크기 · 선반 구성'];
    let h = 120, p = 0;
    for (let i = 0; i < 3; i++) {
      const k = easeOutCubic((lt - 0.4 * i) / 0.28);
      h += 90 * k; p += k / 3;
      mdSlide(lt, 0.4 * i, 1090, 360 + i * 140, 80, 0, () => mdPill(chips[i], ['#0284C7', '#0D9488', '#D97706'][i], 360));
    }
    mdBox(1450, 840 - h, 130, h, [18, 18, 0, 0], '#DC2626', null);
    mdLine(1400, 842, 1630, 842, '#334155', 6);
    mdText(countUp(350, 550, p) + '만 원', 1515, 815 - h, 52, '#DC2626');
  }
  else if (kind === 'cost_stack_recap') {
    const items = [['본체값', 520, '#0284C7'], ['부가세', 260, '#F59E0B'], ['운송비', 260, '#F97316'], ['안착비', 300, '#EF4444']];
    mdText('최종 안착 총액', 960, 260, 60, '#0F172A');
    let x = 290, sum = 0;
    for (let i = 0; i < 4; i++) {
      const it = items[i], k = easeOutCubic((lt - mdCue(b, i, 0.35 * i)) / 0.34), ww = it[1] * k;
      if (ww > 12) {
        mdBox(x, 420, ww - 10, 200, 18, it[2], null);
        if (k > 0.55) mdText(it[0], x + ww / 2 - 5, 538, 38, '#FFFFFF');
      }
      sum += ww; x += it[1];
    }
    mdText(countUp(0, 100, sum / 1340) + '% 합산', 960, 780, 84, '#DC2626');
    mdLine(290, 650, 290 + sum, 650, '#0F172A', 8);
  }
  else if (kind === 'as_response') {
    mdBox(250, 170, 400, 280, 22, '#FFFFFF', '#334155', 5);
    mdBox(250, 170, 400, 80, [22, 22, 0, 0], '#DC2626', null);
    mdText('7 · 8월', 450, 226, 44, '#FFFFFF');
    for (let i = 0; i < 12; i++) drawParticle(300 + (i % 4) * 100, 300 + Math.floor(i / 4) * 55, 15, i === 6 ? '#DC2626' : '#CBD5E1', 1);
    drawPulseRing(500, 355, 18, lt, '#DC2626');
    mdBox(1420, 420, 330, 300, 16, '#FFFFFF', '#334155', 5);
    mdBox(1400, 380, 370, 80, 18, '#0D9488', null);
    mdText('우리 가게', 1585, 434, 38, '#FFFFFF');
    const p0 = { x: 350, y: 800 }, p1 = { x: 700, y: 560 }, p2 = { x: 980, y: 940 }, p3 = { x: 1370, y: 700 };
    ctx.save(); ctx.strokeStyle = '#94A3B8'; ctx.lineWidth = 12; ctx.setLineDash([26, 18]);
    ctx.beginPath(); ctx.moveTo(p0.x, p0.y); ctx.bezierCurveTo(p1.x, p1.y, p2.x, p2.y, p3.x, p3.y); ctx.stroke(); ctx.restore();
    const u = easeOutCubic((lt - 0.4) / 1.6), pt = bezier(p0, p1, p2, p3, u);
    mdBox(pt.x - 95, pt.y - 105, 190, 90, [18, 40, 10, 10], '#99D5CB', '#334155', 5);
    drawParticle(pt.x - 55, pt.y - 10, 24, '#0F172A', 1); drawParticle(pt.x + 55, pt.y - 10, 24, '#0F172A', 1);
    mdText('AS', pt.x - 20, pt.y - 45, 38, '#0F172A');
    const arrive = 0.4 + 1.6 * 0.74;
    if (u > 0.98) mdSlide(lt, arrive, 1585, 800, 0, 18, () => mdPill('당일·익일 방문', '#DC2626', 360));
  }
}

function renderMotionDiagram(b, lt) {
  drawGridBg('#FAF7F0', 'rgba(15,23,42,0.035)');
  drawMotionKind(b.motion_kind, b, lt);
  const lp = easeOutCubic(lt / 0.25);
  ctx.save(); ctx.globalAlpha = lp; ctx.translate(74, 34 + (1 - lp) * 10);
  ctx.fillStyle = b.accent || '#0D9488'; ctx.fillRect(0, 6, 8, 40);
  ctx.font = '800 36px "PT", sans-serif'; ctx.fillStyle = '#1E293B'; ctx.textAlign = 'left';
  ctx.fillText(b.motion_title || b.label || '', 22, 39);
  ctx.restore();
}

// ─────── 그림 도해 추가 오버레이 18종 (좌표는 그림을 1920x1080 에 놓고 잰 값) ───────
function drawOverlayExtra(mode, lt, ox, oy) {
  const s = ox(1) - ox(0);
  const chev = (x, y, ang, size, col, a) => drawChevron(ox(x), oy(y), ang, size * s, col, a);
  const ring = (x, y, r, t, col) => drawPulseRing(ox(x), oy(y), r * s, t, col);
  const circle = (x, y, rx, ry, p, col) => drawHandCircle(ox(x), oy(y), rx * s, ry * s, p, col, 7);
  const dot = (x, y, r, col, a) => drawParticle(ox(x), oy(y), r * s, col, a);
  const line = (x0, y0, x1, y1, col, lw) => mdLine(ox(x0), oy(y0), ox(x1), oy(y1), col, lw * s);
  const rect = (x, y, w, h, col, a) => { ctx.save(); ctx.globalAlpha = clamp(a, 0, 1); ctx.fillStyle = col; ctx.fillRect(ox(x), oy(y), w * s, h * s); ctx.restore(); };
  const badge = (x, y, t0, dx, dy, txt, col, w) => mdSlide(lt, t0, ox(x), oy(y), dx, dy, () => mdPill(txt, col, w));
  const check = (x, y, r, t0, col) => drawCheckBadge(ox(x), oy(y), r * s, slideIn(lt, t0, 0.28, 0, 18), col);
  const flow = (x0, y0, x1, y1, n, speed, col, size) => {
    for (let k = 0; k < n; k++) {
      const u = (lt * speed + k / n) % 1;
      chev(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, Math.atan2(y1 - y0, x1 - x0), size, col, Math.sin(u * Math.PI) * 0.95);
    }
  };

  if (mode === 'banchan_shop_open') {
    flow(1640, 960, 1190, 960, 4, 0.8, '#0D9488', 24);
    const blink = lt < 0.7 ? (Math.sin(lt * 26) > 0 ? 0.26 : 0.04) : 0.2 + 0.06 * Math.sin(lt * 3);
    rect(780, 225, 350, 590, '#FDE68A', blink);
    line(700, 105, 700 + 440 * easeOutCubic((lt - 0.5) / 0.5), 105, '#F59E0B', 10);
  }
  else if (mode === 'elec_bill_shock') {
    for (let k = 0; k < 3; k++) {
      const a = lt * 4.2 + k * Math.PI * 2 / 3;
      dot(850 + Math.cos(a) * 135, 580 + Math.sin(a) * 36, 13, '#DC2626', 0.95);
    }
    flow(1360, 560, 1470, 250, 3, 0.8, '#DC2626', 30);
  }
  else if (mode === 'summer_humidity') {
    for (let k = 0; k < 14; k++) {
      const u = (lt * 0.9 + k / 14) % 1, x = (k % 2 ? 1470 + (k % 7) * 24 : 280 + (k % 7) * 28);
      line(x - 26 * u, 340 + 420 * u, x - 26 * u - 8, 372 + 420 * u, '#0284C7', 5);
    }
    for (let k = 0; k < 7; k++) {
      const u = (lt * 0.55 + k / 7) % 1;
      dot(600 + k * 125, 400 + 380 * u, 11, '#38BDF8', Math.sin(u * Math.PI) * 0.9);
    }
    rect(560, 345, 870, 500, '#FFFFFF', 0.26 * easeOutCubic((lt - 0.3) / 1.2));
  }
  else if (mode === 'heavy_move') {
    const push = Math.sin(lt * 7) * 18;
    for (let i = 0; i < 3; i++) chev(150 + i * 55 + push, 600, 0, 24, '#DC2626', 0.45 + i * 0.2);
    const sw = Math.sin(lt * 5) * 14;
    line(1210 + sw, 750, 1190 + sw * 1.6, 715, '#334155', 7);
    line(1470 + sw, 750, 1492 + sw * 1.6, 715, '#334155', 7);
    ring(1340, 1000, 24, lt, '#DC2626');
  }
  else if (mode === 'thermos_lid') {
    for (let k = 0; k < 6; k++) {
      const a = lt * 2.4 + k * Math.PI / 3, up = k % 2;
      const cy = up ? 430 : 760;
      dot(960 + Math.cos(a) * 95, cy + Math.sin(a) * 100, 11, '#0284C7', 0.95);
    }
    for (let k = 0; k < 3; k++) {
      const u = (lt * 0.9 + k / 3) % 1, d = u < 0.5 ? u * 2 : (1 - u) * 2, y = 385 + k * 165;
      chev(470 + 260 * d, y, u < 0.5 ? 0 : Math.PI, 24, '#DC2626', 0.95);
      chev(1450 - 260 * d, y, u < 0.5 ? Math.PI : 0, 24, '#DC2626', 0.95);
    }
  }
  else if (mode === 'woodwork_measure') {
    const p = easeOutCubic((lt - 0.2) / 0.9);
    line(670, 290, 670 + 570 * p, 290, '#DC2626', 10);
    line(670, 258, 670, 322, '#DC2626', 8);
    if (p > 0.98) { line(1240, 258, 1240, 322, '#DC2626', 8); ring(1240, 290, 18, lt, '#DC2626'); }
    const q = easeOutCubic((lt - 0.7) / 0.7);
    if (q > 0) line(674, 290, 674, 290 + 560 * q, '#0284C7', 8);
  }
  else if (mode === 'ladder_truck') {
    flow(740, 760, 1030, 410, 4, 0.75, '#DC2626', 26);
    ring(1040, 300, 60, lt, '#DC2626');
    badge(560, 360, 0.45, 40, 0, '사다리차 추가비', '#DC2626', 350);
  }
  else if (mode === 'mealkit_6500k') {
    const on = easeOutCubic(lt / 0.5);
    ctx.save(); ctx.globalAlpha = 0.34 * on; ctx.fillStyle = '#DCEBFF';
    ctx.beginPath(); ctx.moveTo(ox(990), oy(190)); ctx.lineTo(ox(1080), oy(190)); ctx.lineTo(ox(1160), oy(820)); ctx.lineTo(ox(720), oy(820)); ctx.closePath(); ctx.fill(); ctx.restore();
    const x = 660 + 380 * ((lt * 0.6) % 1);
    ctx.save(); ctx.globalAlpha = 0.65; line(x, 810, x + 70, 700, '#FFFFFF', 16); ctx.restore();
    drawGlowingDot(ox(1045), oy(170), 26 * s, 'rgba(56,189,248,0.8)', 0.6 + 0.4 * Math.sin(lt * 5));
  }
  else if (mode === 'korean_banchan_4000k') {
    const ys = [320, 455, 600, 735], n = Math.floor(lt / 0.45) % 4, k = easeOutCubic((lt % 0.45) / 0.2);
    ctx.save(); ctx.globalAlpha = 0.85 * k; ctx.strokeStyle = '#0D9488'; ctx.lineWidth = 8 * s;
    ctx.beginPath(); ctx.roundRect(ox(710), oy(ys[n] - 5), 565 * s, 100 * s, 16 * s); ctx.stroke(); ctx.restore();
    chev(585 + Math.sin(lt * 7) * 12, ys[n] + 45, 0, 26, '#0D9488', 0.95);
  }
  else if (mode === 'home_unbox_color') {
    flow(660, 720, 660, 500, 3, 0.8, '#0D9488', 26);
    circle(848, 770, 135, 85, easeOutCubic((lt - 0.2) / 0.6), '#DC2626');
    check(1340, 520, 46, 0.6, '#0D9488');
  }
  else if (mode === 'fried_3000k') {
    const on = easeOutCubic(lt / 0.5);
    ctx.save(); ctx.globalAlpha = 0.36 * on; ctx.fillStyle = '#FFD9A0';
    ctx.beginPath(); ctx.moveTo(ox(870), oy(180)); ctx.lineTo(ox(1050), oy(180)); ctx.lineTo(ox(1230), oy(900)); ctx.lineTo(ox(690), oy(900)); ctx.closePath(); ctx.fill(); ctx.restore();
    const x = 730 + 440 * ((lt * 0.55) % 1);
    ctx.save(); ctx.globalAlpha = 0.6; line(x, 840, x + 65, 735, '#FFFFFF', 16); line(x + 30, 620, x + 85, 535, '#FFFFFF', 12); ctx.restore();
    drawGlowingDot(ox(960), oy(165), 30 * s, 'rgba(245,158,11,0.8)', 0.55 + 0.35 * Math.sin(lt * 4));
  }
  else if (mode === 'showroom_test') {
    const k = easeOutCubic((lt - 0.2) / 0.5);
    rect(540, 652, 540, 175, '#FDE68A', 0.34 * k * (0.85 + 0.15 * Math.sin(lt * 6)));
    line(545, 648, 545 + 530 * k, 648, '#F59E0B', 10);
    flow(1140, 520, 990, 700, 3, 0.8, '#DC2626', 22);
  }
  else if (mode === 'narrow_shop_ac') {
    for (let c = 0; c < 4; c++) for (let k = 0; k < 2; k++) {
      const u = (lt * 0.8 + k / 2 + c * 0.17) % 1;
      chev(730 + c * 150 + Math.sin(u * 8) * 14, 440 - 190 * u, -Math.PI / 2, 22, '#DC2626', Math.sin(u * Math.PI));
    }
    const weak = 1 - 0.7 * easeOutCubic((lt - 0.4) / 1.2);
    flow(850, 270, 800, 380, 2, 0.7, '#38BDF8', 18 * weak + 6);
    flow(1100, 270, 1150, 380, 2, 0.7, '#38BDF8', 18 * weak + 6);
  }
  else if (mode === 'floor_break') {
    ring(760, 760, 60, lt, '#DC2626');
    flow(960, 470, 960, 900, 5, 0.8, '#0284C7', 20);
    ring(960, 125 + 60, 55, lt + 0.3, '#DC2626');
  }
  else if (mode === 'hidden_fees_truck') {
    flow(830, 990, 1120, 990, 4, 0.8, '#0D9488', 24);
    const tags = ['운송비', '안착비', '배관비'];
    for (let j = 0; j < 3; j++) badge(380, 130 + j * 120, 0.25 + 0.35 * j, 60, 0, '+ ' + tags[j], '#DC2626', 250);
  }
  else if (mode === 'local_tech_van') {
    flow(40, 700, 190, 700, 3, 0.9, '#0D9488', 32);
    badge(520, 260, 0.35, 0, 18, '당일 · 익일 방문', '#DC2626', 380);
    ring(1480, 620, 40, lt, '#0D9488');
  }
  else if (mode === 'compressor_warranty') {
    const p = easeOutCubic((lt - 0.15) / 0.55);
    const a = clamp(p / 0.4, 0, 1), z = clamp((p - 0.4) / 0.6, 0, 1);
    if (a > 0) line(882, 322, 882 + 64 * a, 322 + 64 * a, '#0F766E', 22);
    if (z > 0) line(946, 386, 946 + 124 * z, 386 - 154 * z, '#0F766E', 22);
    const parts = [[464, 252], [460, 500], [464, 790], [1460, 272], [1456, 496], [1456, 780]];
    const i = Math.floor(lt / 0.4) % parts.length;
    ring(parts[i][0], parts[i][1], 62, lt, '#D97706');
  }
  else if (mode === 'happy_owner_closing') {
    flow(1700, 760, 1570, 760, 3, 0.65, '#0D9488', 24);
    rect(1285, 300, 190, 640, '#FDE68A', 0.14 + 0.09 * Math.sin(lt * 3));
    for (let k = 0; k < 4; k++) drawGlowingDot(ox(720 + k * 95), oy(300 + (k % 2) * 190), 13 * s, 'rgba(245,158,11,0.75)', 0.45 + 0.45 * Math.sin(lt * 4 + k * 1.6));
  }
}
"""
