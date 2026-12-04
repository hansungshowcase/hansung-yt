# -*- coding: utf-8 -*-
"""njt_detail 엔진의 내부 요소 모션 JS (공용 도우미 5개 · 모션 도해 22종 · 도해 추가 오버레이 18종).

원칙: 캔버스 배율 변환과 시간에 따라 변하는 그림 크기를 쓰지 않는다.
움직임은 위치 이동·회전(팬)·투명도·색 섞기·선 그리기·막대 길이·숫자 올리기만 쓴다.
njt_detail_engine._build_section_hf_html 이 MOTION_JS 를 <script> 안에 그대로 끼워 넣는다.
"""

MOTION_KINDS = (
    "sliding_door", "air_curtain", "outdoor_fan", "wall_pipe", "heat_exchange", "clearance_gap",
    "vent_flow", "drain_evap", "kelvin_switch_6500", "kelvin_switch_4000", "kelvin_switch_3000",
    "kelvin_trio", "led_shelves", "size_ruler", "twin_cases",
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
    "kelvin_switch_6500": "6500K 주광색 · 쨍하고 시원한 하얀빛",
    "kelvin_switch_4000": "4000K 주백색 · 은은한 낮 햇살빛",
    "kelvin_switch_3000": "3000K 전구색 · 따뜻한 노란빛",
    "kelvin_trio": "같은 반찬 · 조명 색온도 3종",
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

# 도해 종류별로 캔버스에 깔 실물 누끼 (episodes/<ep>/showcase/ 의 파일 이름). 없으면 JS 가 벡터 대체 그림을 그린다.
MOTION_ASSETS = {
    "sliding_door": ("ep_case.png",),
    "air_curtain": ("banchan_open.png",),
    "outdoor_fan": ("ep_case.png", "outdoor_ac.png"),
    "wall_pipe": ("ep_case.png", "outdoor_ac.png"),
    "heat_exchange": ("ep_case.png",),
    "clearance_gap": ("ep_case.png",),
    "vent_flow": ("ep_case.png",),
    "drain_evap": ("ep_case.png",),
    "kelvin_switch_6500": ("banchan_sliding.png",),
    "kelvin_switch_4000": ("banchan_sliding.png",),
    "kelvin_switch_3000": ("banchan_sliding.png",),
    "kelvin_trio": ("banchan_sliding.png",),
    "led_shelves": ("banchan_sliding.png",),
    "twin_cases": ("banchan_sliding.png",),
    "spec_options": ("banchan_sliding.png",),
}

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
// 실물 누끼: 가로/세로 고정 상수 (naturalWidth 에 기대지 않아 컷 내내 같은 크기)
const MD_ASPECT = { case: 0.6617, slide: 0.9401, open: 0.7661, ac: 1.1574 };
const MD_FILE = { case: 'ep_case.png', slide: 'banchan_sliding.png', open: 'banchan_open.png', ac: 'outdoor_ac.png' };
// 그림 안 부위의 정규화 좌표 (u=가로 0~1, v=세로 0~1). 원본 누끼 4장을 픽셀로 재서 확정한 값.
const MD_R = {
  case: {
    clip:   [0.027, 0.005, 0.968, 0.992],
    glass:  [[0.060, 0.050], [0.935, 0.050], [0.935, 0.692], [0.060, 0.692]],
    doorL:  [0.060, 0.050, 0.497, 0.692],
    doorR:  [0.497, 0.050, 0.935, 0.692],
    shelfV: [0.228, 0.376, 0.524],
    ledV:   0.072,
    base:   [0.030, 0.703, 0.968, 0.990],
    louver: [0.142, 0.838, 0.853, 0.975],
  },
  slide: {
    glass:  [[0.062, 0.076], [0.832, 0.076], [0.832, 0.645], [0.062, 0.607]],
    side:   [[0.845, 0.060], [0.975, 0.035], [0.975, 0.585], [0.845, 0.690]],
    tiers:  [[0.085, 0.235], [0.262, 0.425], [0.452, 0.630]],
    tierU:  [0.070, 0.825],
    ledV:   0.083,
    green:  [0.300, 0.360],
    white:  [0.780, 0.390],
    louver: [0.060, 0.750, 0.800, 0.920],
    led: { ceil: [[0.072, 0.076], [0.817, 0.098]],      // 천장 1줄
           s1:   [[0.110, 0.230], [0.813, 0.267]],      // 1단 선반 아래
           s2:   [[0.107, 0.413], [0.813, 0.467]],      // 2단 선반 아래
           pl:   [[0.064, 0.082], [0.064, 0.590]],      // 앞쪽 왼 기둥 세로
           pr:   [[0.822, 0.104], [0.822, 0.640]] },    // 앞쪽 오른 기둥 세로
    // 단 경계의 세로 위치 [u=0, u=앞유리 오른끝(0.832), u=1] — 0:천장 위, 1:1단 선반, 2:2단 선반, 3:바닥 아래
    tierEdge: [[0, 0, 0], [0.222, 0.262, 0.222], [0.405, 0.468, 0.420], [1, 1, 1]],
  },
  open: {
    top:    [[0.295, 0.140], [0.980, 0.170]],
    bottom: [[0.295, 0.768], [0.980, 0.706]],
  },
  ac: { fan: [0.259, 0.495], fanR: 0.19, port: [0.905, 0.600] },
};
// 그림 파일이 없을 때 그리는 벡터 대체 그림의 부위 표 (같은 이름의 부위를 채운다)
const MD_VR = {
  case: MD_R.case,
  slide: Object.assign({}, MD_R.case, {
    side: MD_R.case.glass, tiers: [[0.085, 0.228], [0.240, 0.376], [0.388, 0.524]], tierU: [0.075, 0.920],
    ledV: 0.072, green: [0.220, 0.345], white: [0.775, 0.345],
    led: { ceil: [[0.075, 0.072], [0.920, 0.072]], s1: [[0.075, 0.240], [0.920, 0.240]],
           s2: [[0.075, 0.388], [0.920, 0.388]], pl: [[0.068, 0.060], [0.068, 0.685]], pr: [[0.927, 0.060], [0.927, 0.685]] },
    tierEdge: [[0, 0, 0], [0.228, 0.228, 0.228], [0.376, 0.376, 0.376], [1, 1, 1]],
  }),
  open: Object.assign({}, MD_R.case, { top: [[0.060, 0.115], [0.935, 0.115]], bottom: [[0.060, 0.690], [0.935, 0.690]] }),
  ac: { fan: [0.340, 0.500], fanR: 0.23, port: [0.930, 0.600] },
};
function mdAsset(name, x, y, h) {
  const w = h * MD_ASPECT[name];
  ctx.save(); ctx.fillStyle = 'rgba(15,23,42,0.14)';
  ctx.beginPath(); ctx.ellipse(x + w / 2, y + h - 4, w * 0.46, 14, 0, 0, Math.PI * 2); ctx.fill(); ctx.restore();
  const im = IMGS[MD_FILE[name]];
  let R;
  if (im && im.naturalWidth) {
    R = MD_R[name];
    ctx.save();
    if (R.clip) {
      const c = R.clip;
      ctx.beginPath(); ctx.roundRect(x + c[0] * w, y + c[1] * h, (c[2] - c[0]) * w, (c[3] - c[1]) * h, 6); ctx.clip();
    }
    ctx.drawImage(im, x, y, w, h);
    ctx.restore();
  } else {
    R = MD_VR[name];
    if (name === 'ac') mdAcVector(x, y, w, h);
    else mdCaseVector(x, y, w, h, { doors: name !== 'open', trays: name !== 'case' });
  }
  return { x: x, y: y, w: w, h: h, R: R, px: u => x + u * w, py: v => y + v * h };
}
function mdSteel(x0, y0, x1, y1) {
  const g = ctx.createLinearGradient(x0, y0, x1, y1);
  g.addColorStop(0, '#E5E7EB'); g.addColorStop(0.5, '#F8FAFC'); g.addColorStop(1, '#CBD5E1');
  return g;
}
function mdCircle(x, y, r, fill, stroke, lw) {
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
  if (fill) { ctx.fillStyle = fill; ctx.fill(); }
  if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 3; ctx.stroke(); }
}
function mdCaseVector(x, y, w, h, opt) {
  const R = MD_R.case, px = u => x + u * w, py = v => y + v * h;
  ctx.save();
  // 1 조절발
  for (const u of [0.14, 0.86]) {
    mdBox(px(u) - 17, y + h - 14, 34, 12, 4, '#475569', null);
    mdBox(px(u) - 23, y + h - 4, 46, 6, 3, '#1F2937', null);
  }
  // 2 스텐 외곽 몸체
  mdBox(x, y, w, h - 12, 10, mdSteel(0, y, 0, y + h), '#475569', 4);
  ctx.fillStyle = 'rgba(15,23,42,0.10)'; ctx.fillRect(px(0.955), py(0.008), w * 0.03, h - 24);
  // 3 상단 캐노피
  const cv = opt.doors ? 0.045 : 0.110;
  const cg = ctx.createLinearGradient(0, py(0.005), 0, py(cv));
  cg.addColorStop(0, '#94A3B8'); cg.addColorStop(1, '#CBD5E1');
  mdBox(px(0.008), py(0.005), w * 0.984, h * (cv - 0.005), 6, cg, null);
  mdLine(px(0.015), py(cv) - 1, px(0.985), py(cv) - 1, '#FFFFFF', 1);
  // 4 진열실 안쪽
  const gx = px(R.doorL[0]), gy = py(opt.doors ? 0.050 : cv), gw = w * (R.doorR[2] - R.doorL[0]), gh = py(0.692) - gy;
  const bg = ctx.createLinearGradient(0, gy, 0, gy + gh);
  bg.addColorStop(0, '#DDE3EA'); bg.addColorStop(1, '#F1F5F9');
  mdBox(gx, gy, gw, gh, 4, bg, '#64748B', 3);
  if (!opt.doors) for (let i = 0; i < 12; i++) mdLine(gx + 20 + i * (gw - 50) / 11, gy + 5, gx + 28 + i * (gw - 50) / 11, gy + 5, '#334155', 4);
  ctx.save(); ctx.shadowColor = '#FEF9C3'; ctx.shadowBlur = 18;
  mdLine(gx + 14, py(opt.doors ? R.ledV : cv + 0.016), gx + gw - 14, py(opt.doors ? R.ledV : cv + 0.016), '#FEF9C3', 8);
  ctx.restore();
  // 5 선반 3단
  for (const v of R.shelfV) {
    mdBox(gx + 6, py(v), gw - 12, 8, 2, 'rgba(148,163,184,0.9)', null);
    mdLine(gx + 8, py(v) + 11, gx + gw - 8, py(v) + 11, 'rgba(71,85,105,0.45)', 2);
    mdBox(gx + 2, py(v) - 4, 8, 22, 2, '#64748B', null);
    mdBox(gx + gw - 10, py(v) - 4, 8, 22, 2, '#64748B', null);
  }
  // 6 반찬 용기 3개씩
  if (opt.trays) {
    const food = [['#DC2626', '#F97316'], ['#15803D', '#22C55E'], ['#92400E', '#B45309']];
    const order = [[0, 1, 2], [1, 0, 2], [2, 1, 0]];
    R.shelfV.forEach((v, i) => {
      for (let j = 0; j < 3; j++) {
        const cx = gx + gw * (0.19 + 0.31 * j), base = py(v), tw = gw * 0.25, th = h * 0.036;
        const col = food[order[i][j]];
        for (let k = 0; k < 7; k++) mdCircle(cx - tw * 0.33 + k * tw * 0.11, base - th - (k % 2) * h * 0.009, tw * 0.11, col[k % 2], null);
        ctx.beginPath(); ctx.moveTo(cx - tw / 2, base - th); ctx.lineTo(cx + tw / 2, base - th);
        ctx.lineTo(cx + tw * 0.4, base); ctx.lineTo(cx - tw * 0.4, base); ctx.closePath();
        ctx.fillStyle = j === 2 ? '#FFFFFF' : 'rgba(255,255,255,0.45)'; ctx.fill();
        ctx.strokeStyle = '#94A3B8'; ctx.lineWidth = 3; ctx.stroke();
      }
    });
  }
  // 7 미닫이 유리문 2짝 (오른쪽 먼저, 왼쪽이 위에 겹침) 또는 오픈형 토출구
  if (opt.doors) {
    for (const d of [[R.doorR[0], R.doorR[2], -3, 0], [R.doorL[0], R.doorL[2], 3, 1]]) {
      const left = d[3] === 1;
      const x0 = px(d[0]) - (left ? 0 : 3), x1 = px(d[1]) + (left ? 3 : 0), y0 = py(0.050), dh = h * 0.642, dw = x1 - x0;
      mdBox(x0, y0, dw, dh, 4, 'rgba(186,230,253,0.16)', '#94A3B8', 5);
      mdLine(x0 + dw * 0.18, y0 + dh * 0.42, x0 + dw * 0.55, y0 + dh * 0.08, 'rgba(255,255,255,0.45)', 14);
      mdLine(x0 + dw * 0.30, y0 + dh * 0.52, x0 + dw * 0.76, y0 + dh * 0.12, 'rgba(255,255,255,0.45)', 6);
      const hx = left ? x1 - 20 : x0 + 20;
      mdLine(hx, y0 + dh * 0.45, hx, y0 + dh * 0.45 + h * 0.12, '#334155', 8);
    }
  } else {
    mdLine(gx + 10, py(cv) - 8, gx + gw - 10, py(cv) - 8, '#334155', 4);
  }
  // 8 기계실 + 온도 표시창
  const b = R.base;
  mdBox(px(b[0]), py(b[1]), w * (b[2] - b[0]), h * (b[3] - b[1]) - 12, 6, mdSteel(px(b[0]), 0, px(b[2]), 0), '#64748B', 3);
  mdLine(px(b[0]), py(0.810), px(b[2]), py(0.810), '#64748B', 3);
  mdBox(px(0.700), py(0.735), w * 0.2, h * 0.035, 6, '#0F172A', null);
  mdText('3℃', px(0.800), py(0.7625), h * 0.028, '#22D3EE');
  // 9 루버
  const l = R.louver;
  mdBox(px(l[0]), py(l[1]), w * (l[2] - l[0]), h * (l[3] - l[1]), 8, '#1E293B', null);
  for (let i = 0; i < 6; i++) {
    const ly = py(l[1]) + h * (l[3] - l[1]) * (i + 0.5) / 6;
    mdLine(px(l[0]) + 10, ly, px(l[2]) - 10, ly, '#CBD5E1', h * 0.011);
  }
  ctx.restore();
}
function mdAcVector(x, y, w, h) {
  const R = MD_VR.ac, cx = x + R.fan[0] * w, cy = y + R.fan[1] * h, r = R.fanR * w * 1.25;
  ctx.save();
  mdBox(x + w * 0.12, y + h * 0.94, w * 0.12, h * 0.05, 4, '#8D7B5A', null);
  mdBox(x + w * 0.68, y + h * 0.94, w * 0.12, h * 0.05, 4, '#8D7B5A', null);
  mdBox(x, y + h * 0.04, w * 0.92, h * 0.91, 14, '#E7DCC3', '#8D7B5A', 4);
  mdBox(x + 6, y + h * 0.05, w * 0.92 - 12, h * 0.07, 8, '#F2EBDA', '#8D7B5A', 2);
  mdCircle(cx, cy, r, '#3F3A30', '#8D7B5A', 5);
  for (let i = 1; i <= 6; i++) mdCircle(cx, cy, r * i / 6.4, null, '#E7DCC3', 3);
  for (let i = 0; i < 8; i++) {
    const a = i * Math.PI / 4;
    mdLine(cx, cy, cx + Math.cos(a) * r, cy + Math.sin(a) * r, '#E7DCC3', 3);
  }
  mdBox(x + w * 0.66, y + h * 0.18, w * 0.22, h * 0.70, 10, '#DDD0B2', '#8D7B5A', 3);
  ctx.strokeStyle = '#B45309'; ctx.lineWidth = 8; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(x + w * 0.90, y + h * 0.40);
  ctx.bezierCurveTo(x + w * 1.02, y + h * 0.50, x + w * 0.86, y + h * 0.66, x + w * 0.99, y + h * 0.78); ctx.stroke();
  ctx.restore();
}
// 그림 안 네 점으로 경로만 만든다. 칠하기·자르기는 부르는 쪽이 한다.
function mdQuad(pts, a) {
  ctx.beginPath(); ctx.moveTo(a.px(pts[0][0]), a.py(pts[0][1]));
  for (let i = 1; i < pts.length; i++) ctx.lineTo(a.px(pts[i][0]), a.py(pts[i][1]));
  ctx.closePath();
}
// 앞유리와 옆유리를 한 번에 자르는 영역 (부르는 쪽이 save/restore)
function mdClipGlass(a) {
  ctx.beginPath();
  for (const q of [a.R.glass, a.R.side]) {
    ctx.moveTo(a.px(q[0][0]), a.py(q[0][1]));
    for (let i = 1; i < q.length; i++) ctx.lineTo(a.px(q[i][0]), a.py(q[i][1]));
    ctx.closePath();
  }
  ctx.clip();
}
function mdGlassLeaf(x, y, w, h) {
  mdBox(x, y, w, h, 4, 'rgba(186,230,253,0.30)', null);
  mdBox(x, y, w, h, 4, null, mdSteel(x, y, x + w, y + h), 7);
  mdBox(x - 3, y - 3, w + 6, h + 6, 6, null, '#64748B', 2);
  mdLine(x + w * 0.16, y + h * 0.40, x + w * 0.56, y + h * 0.10, 'rgba(255,255,255,0.55)', 14);
  mdLine(x + w * 0.28, y + h * 0.50, x + w * 0.78, y + h * 0.13, 'rgba(255,255,255,0.55)', 6);
  mdLine(x + w - 22, y + h * 0.40, x + w - 22, y + h * 0.64, '#0F172A', 10);
}
// 사진 위 글자: 흰 둥근 판을 깔고 올린다 (cy = 글자 기준선)
function mdLabelPlate(txt, cx, cy, size, col) {
  ctx.save(); ctx.font = '900 ' + size + 'px "PT", sans-serif';
  const w = ctx.measureText(txt).width + 56;
  mdBox(cx - w / 2, cy - size * 1.08, w, size * 1.52, size * 0.76, 'rgba(255,255,255,0.92)', col, 3);
  ctx.restore();
  mdText(txt, cx, cy, size, col);
}
// a = mdAsset 결과, tintHex = KELVIN_TINT 값, k = 0(꺼짐)~1(켜짐)
function mdKelvinLit(a, tintHex, k) {
  const R = a.R, tint = lerpColor('#FFFFFF', tintHex, k), dimK = 1 - k;
  const gy0 = a.py(R.glass[0][1]), gh = a.py(R.glass[2][1]) - gy0;
  ctx.save(); mdClipGlass(a);
  ctx.fillStyle = 'rgba(15,23,42,' + (0.30 * dimK).toFixed(3) + ')'; ctx.fillRect(a.x, a.y, a.w, a.h);
  ctx.globalCompositeOperation = 'multiply'; ctx.fillStyle = tint; ctx.fillRect(a.x, a.y, a.w, a.h);
  ctx.globalCompositeOperation = 'source-over';
  const g = ctx.createLinearGradient(0, gy0, 0, gy0 + gh * 0.45);
  g.addColorStop(0, tint); g.addColorStop(1, tint.replace(/[\d.]+\)$/, '0)'));
  ctx.globalAlpha = 0.45 * k; ctx.fillStyle = g; ctx.fillRect(a.x, gy0, a.w, gh * 0.45);
  ctx.restore();
  ctx.save(); ctx.globalAlpha = clamp(k, 0, 1); ctx.shadowColor = tint; ctx.shadowBlur = 24;
  mdLine(a.px(R.tierU[0]), a.py(R.ledV), a.px(R.tierU[1]), a.py(R.ledV), tint, 10);
  ctx.restore();
}
const KELVIN_PANEL = {
  k6500: { badge: '6500K 주광색', col: '#0284C7', sub: '쨍하고 시원한 하얀빛',
           chips: ['밀키트 · 샐러드', '해물 · 젓갈 · 포장 김치', '셀프 픽업 매장'],
           note: '! 나물·전·조림은 창백해 보임', noteCol: '#DC2626' },
  k4000: { badge: '4000K 주백색', col: '#0D9488', sub: '은은한 아이보리 낮 햇살빛',
           chips: ['나물 · 김치 · 무생채', '간장 조림 · 국류', '동네 종합 반찬가게'],
           note: '✓ 색 왜곡 없이 집에서도 같은 색', noteCol: '#0D9488' },
  k3000: { badge: '3000K 전구색', col: '#D97706', sub: '따뜻한 노란빛',
           chips: ['모둠전 · 생선구이 · 튀김', '족발 · 강정', '즉석 조리 · 델리풍 매장'],
           note: '! 초록 나물·백김치는 누렇게 보임', noteCol: '#DC2626' },
};
const KELVIN_COL = { k6500: '#DCEBFF', k4000: '#FFF4DC', k3000: '#FFD9A0' };
const KELVIN_TINT = { k6500: '#BFD9FF', k4000: '#FFEFC8', k3000: '#FFC070' };

// 큰 알약 배지: 글자 크기를 받아 높이를 맞춘다 (mdPill 은 34px 고정이라 따로 둔다)
function mdPillBig(txt, col, w, size) {
  const h = Math.round(size * 1.85);
  mdBox(-w / 2, -h / 2, w, h, h / 2, col, null);
  mdText(txt, 0, Math.round(size * 0.35), size, '#FFFFFF');
}
// 단 경계 i0 ~ i1 사이 영역의 경로만 만든다
function mdTierBand(a, i0, i1) {
  const E = a.R.tierEdge, t = E[i0], b = E[i1], ug = a.R.glass[1][0];
  ctx.beginPath();
  ctx.moveTo(a.px(0), a.py(t[0])); ctx.lineTo(a.px(ug), a.py(t[1])); ctx.lineTo(a.px(1), a.py(t[2]));
  ctx.lineTo(a.px(1), a.py(b[2])); ctx.lineTo(a.px(ug), a.py(b[1])); ctx.lineTo(a.px(0), a.py(b[0]));
  ctx.closePath();
}
// 유리 안쪽의 그 영역만 칠한다 (어두운 막·밝기 막 공용)
function mdShade(a, i0, i1, rgb, alpha) {
  if (alpha <= 0.001) return;
  ctx.save(); mdClipGlass(a); mdTierBand(a, i0, i1);
  ctx.fillStyle = 'rgba(' + rgb + ',' + clamp(alpha, 0, 1).toFixed(3) + ')'; ctx.fill(); ctx.restore();
}
// LED 한 줄: seg 의 첫 점에서 k(0~1)만큼 그린다. 굵은 호박색 빛 + 밝은 심
function mdLedLine(a, seg, k) {
  if (k <= 0.001) return;
  const q = clamp(k, 0, 1), x0 = a.px(seg[0][0]), y0 = a.py(seg[0][1]);
  const x1 = x0 + (a.px(seg[1][0]) - x0) * q, y1 = y0 + (a.py(seg[1][1]) - y0) * q;
  ctx.save(); ctx.shadowColor = '#F59E0B'; ctx.shadowBlur = 22;
  mdLine(x0, y0, x1, y1, 'rgba(251,191,36,0.60)', 16);
  mdLine(x0, y0, x1, y1, '#FFF7C8', 9);
  ctx.restore();
}
// 선반마다 + 양 기둥: 천장 → 1단 아래 → 2단 아래 → 양 기둥 순서로 step 초 간격 점등, 켜진 단부터 환해진다
function mdLedAllOn(a, lt, t0, step) {
  const L = a.R.led, keys = ['ceil', 's1', 's2'], ks = [];
  for (let i = 0; i < 3; i++) {
    ks[i] = easeOutCubic((lt - t0 - step * i) / 0.25);
    mdShade(a, i, i + 1, '8,12,24', 0.45 * (1 - ks[i]));
    mdShade(a, i, i + 1, '255,244,214', 0.16 * ks[i]);
  }
  for (let i = 0; i < 3; i++) mdLedLine(a, L[keys[i]], ks[i]);
  const kp = easeOutCubic((lt - t0 - step * 3) / 0.30);
  mdLedLine(a, L.pl, kp); mdLedLine(a, L.pr, kp);
}
// 천장 1줄만: 1단은 밝아지고 2·3단은 0.45 → 0.74 로 더 어두워진다
function mdLedTopOnly(a, lt, t0) {
  const k = easeOutCubic((lt - t0) / 0.25), s = easeOutCubic((lt - t0 - 0.15) / 0.40);
  mdShade(a, 0, 1, '8,12,24', 0.45 * (1 - k));
  mdShade(a, 1, 3, '8,12,24', 0.45 + 0.29 * s);
  mdLedLine(a, a.R.led.ceil, k);
}
// 조명 위치 실물 비교 (data_chart · led_pos_compare): 왼쪽 천장 1줄, 오른쪽 선반마다 + 양 기둥
function drawLedPosCompare(b, lt) {
  const H = 550, w = H * MD_ASPECT.slide, y = 212;
  const aL = mdAsset('slide', 540 - w / 2, y, H);
  mdLedTopOnly(aL, lt, 0.10);
  const aR = mdAsset('slide', 1380 - w / 2, y, H);
  mdLedAllOn(aR, lt, 0.15, 0.15);
  mdLine(960, 130, 960, 870, '#E2E8F0', 4);
  mdSlide(lt, 0.00, 540, 148, 0, -18, () => mdPillBig('천장 1줄만 있는 경우', '#475569', 620, 52));
  mdSlide(lt, 0.10, 1380, 148, 0, -18, () => mdPillBig('선반마다 · 양 기둥 LED', '#0D9488', 660, 52));
  mdSlide(lt, 0.55, 540, 836, 0, 18, () => mdPillBig('윗단에 가려 아랫단 그늘', '#DC2626', 640, 48));
  mdSlide(lt, 0.70, 1380, 836, 0, 18, () => mdPillBig('맨 아래 칸까지 환하게 비춤', '#0D9488', 720, 48));
}

// ─────── 모션 도해 22종 ───────
function drawMotionKind(kind, b, lt) {
  const dur = Math.max(0.5, b.dur || 2.5);
  const c1 = mdCue(b, 1, Math.min(0.9, dur * 0.45));

  if (kind === 'sliding_door') {
    const a = mdAsset('case', 728, 175, 700), d = a.R.doorL;
    const u = lt / 2.4, tri = 1 - Math.abs(2 * (u % 1) - 1), g = 182 * tri;
    const x0 = a.px(d[0]), y0 = a.py(d[1]), dw = a.px(d[2]) - x0, dh = a.py(d[3]) - y0, fx = x0 + g;
    const n = Math.round(g / 30);
    if (g < 14) {
      for (let k = 0; k < 8; k++) {
        const q = lt * 2.3 + k * Math.PI / 4;
        drawParticle(a.px(0.497) + Math.cos(q) * 150, a.py(0.37) + Math.sin(q) * 170, 13, '#38BDF8', 0.9);
      }
    }
    mdGlassLeaf(fx, y0, dw, dh);
    if (g >= 14) {
      ctx.save(); ctx.strokeStyle = '#DC2626'; ctx.lineWidth = 5; ctx.setLineDash([16, 10]);
      ctx.strokeRect(x0, y0, g, dh); ctx.restore();
      for (let k = 0; k < n; k++) {
        const v = (lt * 0.9 + k / n) % 1;
        drawParticle(x0 + g * 0.5 - 260 * v, 260 + (k % 4) * 100 + 60 * v, 13, '#38BDF8', Math.sin(v * Math.PI));
      }
    }
    mdText(g < 14 ? '닫힘 · 냉기 보존' : '열림 · 냉기 유출', 960, 918, 40, g < 14 ? '#0D9488' : '#DC2626');
  }
  else if (kind === 'air_curtain') {
    const a = mdAsset('open', 692, 175, 700);
    const at = (q, t) => ({ x: a.px(q[0][0] + (q[1][0] - q[0][0]) * t), y: a.py(q[0][1] + (q[1][1] - q[0][1]) * t) });
    const w = easeOutCubic((lt - c1) / 0.5);
    for (let k = 0; k < 12; k++) {
      const u = (lt * 0.9 + k / 12) % 1, t = (k % 6) / 5, p = at(a.R.top, t), z = at(a.R.bottom, t);
      drawParticle(p.x + (z.x - p.x) * u - 170 * u * u * w, p.y + (z.y - p.y) * u + 30 * u * w, 14, '#38BDF8', Math.sin(u * Math.PI) * 0.95);
    }
    if (w > 0) {
      const ax = 1500 - 260 * w;
      for (let i = 0; i < 3; i++) drawChevron(ax + 90, 420 + i * 120, Math.PI, 26, '#DC2626', w);
      mdText('옆바람 → 찬 공기 유출', 1500, 320, 36, '#DC2626');
    }
    mdText('위에서 아래로 찬 바람막', 960, 918, 40, '#0369A1');
  }
  else if (kind === 'outdoor_fan') {
    mdLine(1071, 760, 1380, 700, '#B45309', 10);
    mdBox(1300, 150, 46, 740, 6, '#D6D3D1', '#57534E', 4);
    mdAsset('case', 712, 290, 560);
    const o = mdAsset('ac', 1372, 440, 285), fx = o.px(o.R.fan[0]), fy = o.py(o.R.fan[1]);
    ctx.save(); ctx.translate(fx, fy); ctx.rotate(lt * 2 * Math.PI * 1.2);
    for (let i = 0; i < 4; i++) {
      ctx.rotate(Math.PI / 2); ctx.fillStyle = 'rgba(51,65,85,0.78)';
      ctx.beginPath(); ctx.ellipse(30, 10, 34, 15, 0.5, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
    drawParticle(fx, fy, 14, '#0F172A', 1);
    for (let k = 0; k < 6; k++) {
      const u = (lt * 0.9 + k / 6) % 1;
      drawChevron(1715 + 150 * u, 480 + (k % 3) * 100, 0, 20, '#DC2626', Math.sin(Math.PI * u));
    }
    const t = 31 - 6 * easeOutCubic(lt / 1.6);
    mdText('실내 ' + Math.round(t) + '℃ ↓', 870, 230, 52, '#0D9488');
  }
  else if (kind === 'wall_pipe') {
    mdBox(1120, 150, 90, 740, 6, '#D6D3D1', '#57534E', 4);
    mdAsset('case', 581, 320, 540);
    mdAsset('ac', 1410, 545, 251);
    if (lt < 1.4) drawPulseRing(1165, 620, 24, lt, '#DC2626');
    const p = easeOutCubic((lt - 0.4) / 1.2);
    const path = [[927, 620], [1165, 620], [1320, 620], [1320, 700], [1410, 700]];
    const lens = [238, 155, 80, 90], L = 563;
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
    const a = mdAsset('case', 728, 175, 700), b0 = a.R.base;
    ctx.save(); mdQuad(a.R.glass, a); ctx.clip();
    ctx.fillStyle = 'rgba(56,189,248,0.22)'; ctx.fillRect(a.x, a.y, a.w, a.h); ctx.restore();
    ctx.fillStyle = 'rgba(220,38,38,0.18)'; ctx.fillRect(a.px(b0[0]), a.py(b0[1]), a.px(b0[2]) - a.px(b0[0]), a.py(b0[3]) - a.py(b0[1]));
    const cx = a.px(0.497), cy = a.py(0.37);
    for (let k = 0; k < 8; k++) {
      const q = lt * 2.2 + k * Math.PI / 4;
      drawChevron(cx + Math.cos(q) * 150, cy + Math.sin(q) * 165, Math.atan2(Math.cos(q) * 165, -Math.sin(q) * 150), 20, '#0284C7', 0.95);
    }
    for (let k = 0; k < 4; k++) {
      const u = (lt * 0.9 + k / 4) % 1, fade = Math.sin(u * Math.PI);
      drawChevron(658, 860 - 300 * u, -Math.PI / 2, 24, '#DC2626', fade);
      drawChevron(1261, 860 - 300 * u, -Math.PI / 2, 24, '#DC2626', fade);
    }
    mdLabelPlate('안쪽: 냉기', 960, cy + 14, 40, '#0369A1');
    mdLabelPlate('기계실: 열기 배출', 960, a.py(0.775), 36, '#B91C1C');
  }
  else if (kind === 'clearance_gap') {
    const k = easeOutCubic(lt / 1.0), d = 40 + 70 * k;
    mdBox(600, 130, 60, 750, 4, '#D6D3D1', '#57534E', 4);
    mdBox(600, 130, 780, 50, 4, '#D6D3D1', '#57534E', 4);
    mdAsset('case', 649 + d, 262, 600);   // 가장자리를 잘라낸 만큼 당겨 치수선 끝에 맞춘다
    mdLine(664, 560, 656 + d, 560, '#DC2626', 7);
    mdLine(664, 535, 664, 585, '#DC2626', 7); mdLine(656 + d, 535, 656 + d, 585, '#DC2626', 7);
    for (let i = 0; i < 4; i++) {
      const u = (lt * 0.8 + i / 4) % 1;
      drawChevron(660 + d / 2, 840 - 620 * u, -Math.PI / 2, 18, '#0D9488', Math.sin(u * Math.PI));
    }
    mdText('벽·천장 ' + countUp(0, 20, k) + 'cm 이격', 1480, 520, 48, '#B45309');
  }
  else if (kind === 'vent_flow') {
    const a = mdAsset('case', 930, 185, 680);
    const m = easeOutCubic((lt - c1) / 0.6), bx = 1004 - 700 * m, by = 715;
    mdBox(bx, by, 300, 150, 8, '#D6A66B', '#78350F', 5);
    mdLine(bx + 6, by + 30, bx + 144, by + 30, '#A16207', 4); mdLine(bx + 156, by + 30, bx + 294, by + 30, '#A16207', 4);
    mdLine(bx + 40, by + 6, bx + 62, by + 28, '#A16207', 3); mdLine(bx + 260, by + 6, bx + 238, by + 28, '#A16207', 3);
    ctx.fillStyle = '#B45309'; ctx.fillRect(bx + 132, by + 3, 36, 144);
    mdBox(bx + 90, by + 62, 120, 54, 8, '#F5E6C8', '#78350F', 3);
    mdText('상자', bx + 150, by + 101, 36, '#451A03');
    if (m > 0.35) {
      for (let k = 0; k < 5; k++) {
        const u = (lt * 0.85 + k / 5) % 1;
        drawChevron(640 + 340 * u, a.py(0.906), 0, 20, '#38BDF8', Math.sin(u * Math.PI) * m);
      }
    }
    ctx.save(); ctx.globalAlpha = 1 - m; mdText('✕ 통풍구 막힘', 700, 660, 44, '#DC2626'); ctx.restore();
    mdSlide(lt, c1 + 0.45, 640, 600, 0, 18, () => mdPill('✓ 통풍 확보', '#0D9488', 340));
  }
  else if (kind === 'drain_evap') {
    mdAsset('case', 782, 120, 540);
    const tray = () => { ctx.beginPath(); ctx.moveTo(780, 800); ctx.lineTo(1140, 800); ctx.lineTo(1120, 860); ctx.lineTo(800, 860); ctx.closePath(); };
    tray(); ctx.fillStyle = mdSteel(780, 0, 1140, 0); ctx.fill();
    ctx.save(); tray(); ctx.clip(); ctx.fillStyle = '#7DD3FC'; ctx.fillRect(780, 800, 360, 22); ctx.restore();
    tray(); ctx.strokeStyle = '#475569'; ctx.lineWidth = 5; ctx.stroke();
    for (let k = 0; k < 3; k++) {
      const u = (lt * 0.85 + k / 3) % 1;
      drawParticle(960, 668 + 124 * u, 15, '#0284C7', 1 - Math.max(0, u - 0.9) * 8);
      if (u > 0.9 || u < 0.35) {
        const v = u > 0.9 ? (u - 0.9) * 2.2 : 0.22 + u * 2.2;
        for (let j = 0; j < 3; j++) drawParticle(860 + j * 100, 790 - 120 * v, 20, '#94A3B8', 1 - v);
      }
    }
    mdText('물받이 접시에서 스스로 증발', 960, 910, 42, '#0369A1');
  }
  else if (kind === 'kelvin_switch_6500' || kind === 'kelvin_switch_4000' || kind === 'kelvin_switch_3000') {
    // 세 색온도는 같은 분기: 좌표·등장 시간표가 같고 빛 색과 글만 다르다
    const key = 'k' + kind.slice(-4), P = KELVIN_PANEL[key];
    const kp = b.kp || {};
    const tRec = (typeof kp.t_rec === 'number') ? kp.t_rec : 0.9;
    const tNote = (typeof kp.t_note === 'number') ? kp.t_note : null;
    const chipStep = (tNote !== null && tNote > tRec) ? clamp((tNote - tRec - 0.8) / 3, 0.3, 4.2) : 0.3;
    const a = mdAsset('slide', 300, 190, 640);
    mdKelvinLit(a, KELVIN_TINT[key], easeOutCubic((lt - 0.3) / 0.5));
    mdSlide(lt, 0.5, 1405, 250, 60, 0, () => mdPill(P.badge, P.col, 560));
    mdSlide(lt, 0.7, 1405, 345, 0, 18, () => mdText(P.sub, 0, 0, 38, '#334155'));
    mdSlide(lt, tRec, 1405, 440, 0, 18, () => mdText('잘 맞는 반찬 · 매장', 0, 0, 32, '#64748B'));
    for (let i = 0; i < 3; i++) {
      mdSlide(lt, tRec + chipStep * i, 1405, 510 + 90 * i, 60, 0, () => mdPill(P.chips[i], '#0F172A', 600));
    }
    if (tNote !== null) mdSlide(lt, tNote, 1405, 800, 0, 18, () => mdPill(P.note, P.noteCol, 720));
  }
  else if (kind === 'kelvin_trio') {
    const keys = ['k6500', 'k4000', 'k3000'], xs = [212, 772, 1332], k = easeOutCubic((lt - 0.3) / 0.5);
    keys.forEach((key, i) => {
      const a = mdAsset('slide', xs[i], 300, 400), P = KELVIN_PANEL[key];
      mdKelvinLit(a, KELVIN_TINT[key], k);
      mdSlide(lt, 0.8, a.x + a.w / 2, 780, 0, 18, () => mdPill(P.badge, P.col, 340));
    });
  }
  else if (kind === 'led_shelves') {
    const H = 640, a = mdAsset('slide', 960 - H * MD_ASPECT.slide / 2, 120, H);   // x 659.2~1260.8, y 120~760
    mdLedAllOn(a, lt, 0.05, 0.13);                       // 천장 0.05, 1단 아래 0.18, 2단 아래 0.31, 양 기둥 0.44~0.74
    const ly = a.py(a.R.led.s2[0][1]), lx = a.px(a.R.led.s2[0][0]) - 8;      // 실물 기준 (715.6, 384.3)
    const ry = a.py(0.370), rx = a.px(a.R.led.pr[0][0]) + 8;                 // 실물 기준 (1161.7, 356.8)
    mdSlide(lt, 0.20, 0, 0, -40, 0, () => { mdLine(570, ly, lx, ly, '#B45309', 5); mdCircle(lx, ly, 9, '#B45309', null); });
    mdSlide(lt, 0.20, 390, ly, -40, 0, () => mdPillBig('선반 아래 LED', '#B45309', 360, 44));
    mdSlide(lt, 0.40, 0, 0, 40, 0, () => { mdLine(rx, ry, 1320, ry, '#B45309', 5); mdCircle(rx, ry, 9, '#B45309', null); });
    mdSlide(lt, 0.40, 1530, ry, 40, 0, () => mdPillBig('양 기둥 세로 LED', '#B45309', 420, 44));
    mdSlide(lt, 0.50, 960, 838, 0, 18, () => mdPillBig('맨 아래 칸까지 환하게', '#0D9488', 700, 56));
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
    mdSlide(lt, 0.0, 345, 300, -120, 0, () => mdAsset('slide', 0, 0, 500));
    mdSlide(lt, 0.25, 1105, 300, 120, 0, () => mdAsset('slide', 0, 0, 500));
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
    mdAsset('slide', 410, 310, 500);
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
