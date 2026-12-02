function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'center';
  var pair = p.variant === 'pair', isSingle = p.variant === 'single' || !pair;
  var W = 1130, Ht = 668;

  var stg = H.stage(b, W, Ht);
  var cv = H.add(stg, 'canvas', '');
  cv.width = W; cv.height = Ht;
  cv.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
  var ctx = cv.getContext('2d');

  var isMeat = (p.isMeat !== false);
  var meatImg = H.preload(isMeat ? 'vault_hanwoo_macro.jpg' : (p.heroImg || 'macro_glass_shelf.jpg'));
  var glassMacro = H.preload('macro_pair_glass.jpg');

  /* 오프스크린 선명 원본 버퍼 & 김서림 블러 버퍼 */
  var sharpC = document.createElement('canvas'); sharpC.width = W; sharpC.height = Ht;
  var fogC = document.createElement('canvas'); fogC.width = W; fogC.height = Ht;
  var baked = false;

  /* 시드 고정 광학 굴절 물방울 230개 */
  var rand = H.rng(pair ? 311 : 301), drops = [];
  for(var i=0;i<230;i++){
    drops.push({
      x: 78 + rand() * (W - 156),
      y: 92 + rand() * (Ht - 184),
      r: 3.2 + Math.pow(rand(), 2.2) * 13.5,
      vy: 4 + Math.pow(rand(), 2.6) * 42,
      delay: rand() * 0.55
    });
  }

  function ensureBaked(){
    if(baked || !meatImg.naturalWidth) return;
    baked = true;
    var sc = sharpC.getContext('2d');
    sc.fillStyle = '#f4efe2';
    sc.fillRect(0, 0, W, Ht);
    /* 쇼케이스 내부 스테인리스 챔버 프레임 안 원육 진열 실사 */
    var gx = 56, gy = 74, gw = W - 112, gh = Ht - 140;
    sc.save();
    sc.beginPath(); sc.roundRect(gx, gy, gw, gh, 16); sc.clip();
    var scale = Math.max(gw / meatImg.naturalWidth, gh / meatImg.naturalHeight) * 1.04;
    var dw = meatImg.naturalWidth * scale, dh = meatImg.naturalHeight * scale;
    sc.drawImage(meatImg, gx + (gw - dw) * 0.5, gy + (gh - dh) * 0.5, dw, dh);
    /* 쇼케이스 상단 고연색 조명 그라데이션 & 디지털 온도계 */
    var lg = sc.createLinearGradient(0, gy, 0, gy + 110);
    lg.addColorStop(0, 'rgba(255,228,235,0.28)');
    lg.addColorStop(1, 'rgba(0,0,0,0)');
    sc.fillStyle = lg; sc.fillRect(gx, gy, gw, 110);
    sc.restore();

    /* 김서림 블러 캔버스 생성 */
    var fc = fogC.getContext('2d');
    fc.save();
    fc.filter = 'blur(20px) brightness(1.16) contrast(0.72)';
    fc.drawImage(sharpC, 0, 0);
    fc.restore();
    var mist = fc.createLinearGradient(0, gy, 0, gy + gh);
    mist.addColorStop(0, 'rgba(218,232,244,0.74)');
    mist.addColorStop(0.5, 'rgba(203,221,236,0.82)');
    mist.addColorStop(1, 'rgba(186,208,226,0.78)');
    fc.fillStyle = mist;
    fc.fillRect(gx, gy, gw, gh);
  }

  var tHumid = H.beatTime(beats, 'humid', 1.4);
  var tDew = H.beatTime(beats, 'dew', pair ? 0.4 : 2.4);
  var tHeat = H.beatTime(beats, 'heat', 3.0);
  var tClear = H.beatTime(beats, 'clear', 4.6);

  var fogTemp = document.createElement('canvas'); fogTemp.width = W; fogTemp.height = Ht;

  H.bindTime(function(t){
    ensureBaked();
    ctx.clearRect(0, 0, W, Ht);
    var gx = 56, gy = 74, gw = W - 112, gh = Ht - 140;

    /* 1. 내부 선명한 쇼케이스 원육 실사 */
    ctx.drawImage(sharpC, 0, 0);

    /* 2. 결로 진행률 & 열선 증발 진행률 계산 */
    var fogAmt = 0, clearAmt = 0;
    if(isSingle){
      fogAmt = H.smooth(tHumid - 0.2, tDew + 1.4, t);
    } else {
      fogAmt = 0.92;
      clearAmt = H.smooth(tHeat - 0.1, tClear + 1.1, t);
    }
    var netFog = fogAmt * (1 - clearAmt * 0.96);

    if(netFog > 0.01){
      var ft = fogTemp.getContext('2d');
      ft.clearRect(0, 0, W, Ht);
      ft.save();
      ft.beginPath(); ft.roundRect(gx, gy, gw, gh, 16); ft.clip();
      ft.globalAlpha = netFog;
      ft.drawImage(fogC, 0, 0);

      /* 물방울 중력 흘러내림 투명 궤적 (실제 유리에 물방울이 닦고 내려간 길) */
      ft.globalCompositeOperation = 'destination-out';
      for(var i=0;i<drops.length;i++){
        var dr = drops[i];
        if(dr.r < 9.5) continue;
        var prog = H.clamp((t - dr.delay) * 0.35, 0, 1);
        var dy = prog * dr.vy * 3.1;
        if(dy > 4){
          var tg = ft.createLinearGradient(dr.x, dr.y, dr.x, dr.y + dy);
          tg.addColorStop(0, 'rgba(0,0,0,0.14)');
          tg.addColorStop(1, 'rgba(0,0,0,0.42)');
          ft.strokeStyle = tg;
          ft.lineWidth = dr.r * 1.15;
          ft.lineCap = 'round';
          ft.beginPath(); ft.moveTo(dr.x, dr.y); ft.lineTo(dr.x, Math.min(gy + gh - 12, dr.y + dy)); ft.stroke();
        }
      }

      /* 열선 가동 시 수평 열선 라인부터 상하로 퍼지는 증발 마스크 */
      if(!isSingle && clearAmt > 0.01){
        for(var wLine=0; wLine<6; wLine++){
          var wy = gy + 48 + wLine * ((gh - 96) / 5);
          var bandH = clearAmt * 135;
          var cg = ft.createLinearGradient(0, wy - bandH, 0, wy + bandH);
          cg.addColorStop(0, 'rgba(0,0,0,0)');
          cg.addColorStop(0.5, 'rgba(0,0,0,' + H.clamp(clearAmt * 1.35, 0, 1) + ')');
          cg.addColorStop(1, 'rgba(0,0,0,0)');
          ft.fillStyle = cg;
          ft.fillRect(gx, wy - bandH, gw, bandH * 2);
        }
      }
      ft.restore();
      ctx.drawImage(fogTemp, 0, 0);

      /* 광학 볼록렌즈 굴절 물방울 렌더링 */
      ctx.save();
      ctx.beginPath(); ctx.roundRect(gx, gy, gw, gh, 16); ctx.clip();
      for(var j=0;j<drops.length;j++){
        var d0 = drops[j];
        var appear = H.smooth(d0.delay, d0.delay + 0.45, isSingle ? fogAmt : 1);
        var rad = d0.r * appear * (1 - clearAmt * 0.98);
        if(rad < 1.3) continue;
        var curY = d0.y + (d0.r > 9.5 ? H.clamp((t - d0.delay)*0.35, 0, 1) * d0.vy * 3.1 : 0);
        if(curY > gy + gh - 10) continue;

        ctx.save();
        ctx.beginPath(); ctx.arc(d0.x, curY, rad, 0, Math.PI * 2); ctx.clip();
        /* 물방울 내부 굴절 확대 샘플 */
        var sx = H.clamp(d0.x - rad * 2.2, 0, W - rad * 4.4);
        var sy = H.clamp(curY - rad * 2.2, 0, Ht - rad * 4.4);
        ctx.drawImage(sharpC, sx, sy, rad * 4.4, rad * 4.4, d0.x - rad, curY - rad, rad * 2, rad * 2);
        ctx.restore();

        /* 물방울 하단 미세 음영 & 상단 스페큘러 점광원 */
        ctx.beginPath(); ctx.arc(d0.x, curY, rad, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(21,21,21,0.34)'; ctx.lineWidth = 1.1; ctx.stroke();
        ctx.beginPath(); ctx.arc(d0.x - rad * 0.32, curY - rad * 0.34, Math.max(1.0, rad * 0.26), 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(255,255,255,0.86)'; ctx.fill();
      }

      /* 열선 가동 중 미세 발열 필라멘트 광선 연출 */
      if(!isSingle && t >= tHeat - 0.15){
        var glowA = H.smooth(tHeat - 0.15, tHeat + 0.5, t) * (1 - H.smooth(tClear + 0.8, tClear + 2.2, t) * 0.55);
        ctx.strokeStyle = 'rgba(251,146,60,' + (0.48 * glowA) + ')';
        ctx.lineWidth = 1.6;
        for(var k=0; k<6; k++){
          var ky = gy + 48 + k * ((gh - 96) / 5);
          ctx.beginPath(); ctx.moveTo(gx + 8, ky); ctx.lineTo(gx + gw - 8, ky); ctx.stroke();
        }
      }
      ctx.restore();
    }

    /* 3. 스테인리스 쇼케이스 외부 프레임 베젤 & 유리 반사광 */
    ctx.save();
    ctx.strokeStyle = 'rgba(250,247,240,0.95)'; ctx.lineWidth = 10;
    ctx.beginPath(); ctx.roundRect(gx, gy, gw, gh, 16); ctx.stroke();
    ctx.strokeStyle = '#151515'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(gx + 5, gy + 5, gw - 10, gh - 10, 12); ctx.stroke();
    /* 우측 상단 실제 디지털 온도 표시창 */
    ctx.fillStyle = '#faf7f0';
    ctx.beginPath(); ctx.roundRect(gx + gw - 134, gy + 16, 114, 42, 8); ctx.fill();
    ctx.strokeStyle = '#151515'; ctx.lineWidth = 1.2; ctx.stroke();
    ctx.fillStyle = '#3f5025'; ctx.font = '800 24px PT'; ctx.textAlign = 'center';
    ctx.fillText(isMeat ? '-1.5°C' : (p.tempLabel || '2.0°C'), gx + gw - 77, gy + 45);
    ctx.restore();
  });

  /* 비트 연동 다큐멘터리 HUD & 실물 페어유리 단면 3배율 광학 돋보기 */
  if(isSingle){
    var bOne = H.add(stg, 'div', 'hud-pill amber ghost', '단창 유리 1겹 · 단열 공기층 없음', 'one');
    bOne.style.cssText = 'left:76px;top:20px';
    var bHumid = H.add(stg, 'div', 'hud-pill red ghost', '장마·여름 습기 충돌 → 이슬점 결로 발생', 'humid');
    bHumid.style.cssText = 'right:76px;top:20px';
    var bDew = H.add(stg, 'div', '', '', 'dew'); bDew.style.display = 'none';
    var bHide = H.add(stg, 'div', 'hud-pill red ghost', isMeat ? '물방울·김서림으로 내부 진열 육류 식별 불가' : '물방울·김서림으로 내부 진열 상품 식별 불가', 'hide');
    bHide.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:28px;padding:10px 28px';
  } else {
    var bDew2 = H.add(stg, 'div', '', '', 'dew'); bDew2.style.display = 'none';
    H.loupe(stg, {
      el:'two', src:'macro_pair_glass.jpg',
      tx:140, ty:290, lx:235, ly:255, size:248, zoom:2.3, ux:0.50, uy:0.48,
      label:'실물 2겹 페어유리 + 단열 공기층', tone:'cyan'
    });
    var bHeat = H.add(stg, 'div', 'hud-pill amber ghost', '투명 미세 열선 가동 → 표면 습기 즉시 증발', 'heat');
    bHeat.style.cssText = 'right:72px;top:20px';
    var bClear = H.add(stg, 'div', 'hud-pill green ghost', isMeat ? '유리 결로 0% · 선홍빛 마블링 선명 노출' : '유리 결로 0% · 내부 진열 용기·색감 선명 노출', 'clear');
    bClear.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:28px;padding:10px 28px';
  }

  var c = H.add(b, 'div', 'col labels');
  H.labels(c, p.labels);
  stg.classList.add('shift');
}
