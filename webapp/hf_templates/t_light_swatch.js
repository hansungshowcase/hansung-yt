function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body');
  var count = (p.panels || []).length;
  var W = count >= 3 ? 556 : 840, Ht = 472;

  var isMeat = (p.isMeat !== false);
  var meatHero = H.preload(isMeat ? 'vault_hanwoo_macro.jpg' : (p.heroImg || 'macro_glass_shelf.jpg'));
  var caseShelf = H.preload(isMeat ? 'p100_0.png' : (p.caseImg || p.heroImg || 'ep_still.jpg'));
  var shelfMacro = H.preload('macro_glass_shelf.jpg');

  /* 동일 1++ 마블링 원육 실사의 살코기(M)·지방(F) 픽셀 분리 광학 프리베이크 */
  var buffers = {}, bakedW = 0;
  function ensureMeatBuffers(cw, ch){
    if(bakedW === cw || !meatHero.naturalWidth) return;
    bakedW = cw;
    var baseC = document.createElement('canvas'); baseC.width = cw; baseC.height = ch;
    var bc = baseC.getContext('2d');
    var sc = Math.max(cw / meatHero.naturalWidth, ch / meatHero.naturalHeight) * 1.06;
    var dw = meatHero.naturalWidth * sc, dh = meatHero.naturalHeight * sc;
    bc.drawImage(meatHero, (cw - dw) * 0.5, (ch - dh) * 0.5 + 10, dw, dh);

    var srcData = bc.getImageData(0, 0, cw, ch);
    var modes = ['white', 'red', 'home', 'good'];
    modes.forEach(function(m){
      var mc = document.createElement('canvas'); mc.width = cw; mc.height = ch;
      var mctx = mc.getContext('2d');
      var out = mctx.createImageData(cw, ch);
      var d = srcData.data, o = out.data;
      for(var i=0; i<d.length; i+=4){
        var r = d[i], g = d[i+1], bl = d[i+2];
        var minC = Math.min(r, g, bl);
        var leanM = H.clamp((r - g) / 78, 0, 1);
        var fatM = H.clamp((minC - 128) / 88, 0, 1);
        var nr = r, ng = g, nb = bl;
        if(m === 'white'){
          /* 일반 차가운 백색광 (낮은 R9 적색 연색성 → 살코기가 창백한 회갈색으로 죽음) */
          nr = r * (1 - 0.34 * leanM) + g * 0.16 * leanM + 18;
          ng = g * 1.03 + 12;
          nb = bl * 1.14 + 22;
        } else if(m === 'red'){
          /* 과도한 눈속임 핑크·적색 형광등 → 원래 하얀 마블링 비계(fatM)까지 분홍빛으로 착색 */
          nr = Math.min(255, r * 1.24 + 54 * fatM + 20);
          ng = g * (0.58 - 0.14 * fatM);
          nb = Math.min(255, bl * 0.96 + 44 * fatM + 26);
        } else if(m === 'home'){
          /* 집 식탁 일반 전구색 조명 개봉 시 칙칙한 암갈색 대비 */
          nr = r * 0.78 + 14;
          ng = g * 0.84 + 10;
          nb = bl * 0.70 + 4;
        } else {
          /* 고연색 전용 LED (Ra 95+, 고 R9) → 살코기 선홍빛 복원 + 마블링 지방 순백색 유지 */
          nr = Math.min(255, r * (1 + 0.16 * leanM) + 6 * fatM);
          ng = g * (1 - 0.05 * leanM) + 6 * fatM;
          nb = bl * (1 - 0.04 * leanM) + 8 * fatM;
        }
        o[i] = H.clamp(nr, 0, 255);
        o[i+1] = H.clamp(ng, 0, 255);
        o[i+2] = H.clamp(nb, 0, 255);
        o[i+3] = 255;
      }
      mctx.putImageData(out, 0, 0);
      buffers[m] = mc;
    });
  }

  p.panels.forEach(function(q){
    var col = H.add(b, 'div', 'col ghost', null, q.el);
    col.style.gap = '16px';
    var stg = H.stage(col, W, Ht);

    if(q.mode === 'daylight' || q.mode === 'neutral' || q.mode === 'warm'){
      var cvK = H.add(stg, 'canvas', ''); cvK.width = W; cvK.height = Ht;
      cvK.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
      var kctx = cvK.getContext('2d');
      var kHead = {
        daylight: '주광색 (6000~6500K · 시원한 백색광)',
        neutral: '주백색 (4000K · 자연 낮 햇살광)',
        warm: '전구색 (2700~3000K · 따뜻한 노란광)'
      }[q.mode];
      var kFoot = {
        daylight: '밀키트 · 샐러드 · 포장 진열에 적합',
        neutral: '✓ 나물 · 김치 · 조림 종합 매장 표준',
        warm: '전 · 구이 · 튀김 노릇한 윤기 강조'
      }[q.mode];
      var kTone = q.mode === 'neutral' ? 'green' : (q.mode === 'warm' ? 'amber' : '');

      H.bindTime(function(t){
        kctx.clearRect(0, 0, W, Ht);
        var srcIm = meatHero.naturalWidth ? meatHero : shelfMacro;
        if(!srcIm.naturalWidth) return;
        var sc = Math.max(W / srcIm.naturalWidth, Ht / srcIm.naturalHeight) * 1.05;
        var dw = srcIm.naturalWidth * sc, dh = srcIm.naturalHeight * sc;
        kctx.save();
        if(q.mode === 'daylight'){
          kctx.filter = 'saturate(0.92) contrast(1.06) brightness(1.06)';
        } else if(q.mode === 'warm'){
          kctx.filter = 'sepia(0.28) saturate(1.18) brightness(1.02)';
        } else {
          kctx.filter = 'saturate(1.08) contrast(1.04) brightness(1.03)';
        }
        kctx.drawImage(srcIm, (W - dw) * 0.5, (Ht - dh) * 0.5, dw, dh);
        kctx.restore();

        var coneC = q.mode === 'daylight'
          ? 'rgba(186,230,253,0.34)'
          : (q.mode === 'warm' ? 'rgba(251,191,36,0.34)' : 'rgba(254,249,195,0.24)');
        var cg = kctx.createLinearGradient(0, 0, 0, Ht * 0.72);
        cg.addColorStop(0, coneC);
        cg.addColorStop(1, 'rgba(0,0,0,0)');
        kctx.fillStyle = cg;
        kctx.fillRect(0, 0, W, Ht * 0.72);
      });

      var khp = H.add(stg, 'div', 'hud-pill', kHead);
      khp.style.cssText = 'left:50%;top:14px;transform:translateX(-50%);font-size:20px;padding:6px 16px;white-space:nowrap';
      var kfp = H.add(stg, 'div', 'hud-pill ' + kTone, kFoot);
      kfp.style.cssText = 'left:50%;bottom:14px;transform:translateX(-50%);font-size:21px;padding:7px 18px;white-space:nowrap';
    } else if(q.mode === 'shelf' || !isMeat){
      /* 실제 3단 개별 LED 쇼케이스 실사 누끼(p100_0.png) + 선반별 광원 스윕 */
      var cvS = H.add(stg, 'canvas', ''); cvS.width = W; cvS.height = Ht;
      cvS.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
      var sctx = cvS.getContext('2d');
      /* 보이지 않는 beat 앵커 마커 등록 */
      ['shelf1', 'shelf2', 'shelf3'].forEach(function(sn){
        var mk = H.add(stg, 'div', '', '', sn); mk.style.display = 'none';
      });
      var tS1 = H.beatTime(beats, 'shelf1', 1.2);
      var tS2 = H.beatTime(beats, 'shelf2', 2.2);
      var tS3 = H.beatTime(beats, 'shelf3', 3.2);

      H.bindTime(function(t){
        sctx.clearRect(0, 0, W, Ht);
        if(caseShelf.naturalWidth){
          var sc = Math.min((W * 0.74) / caseShelf.naturalWidth, (Ht * 0.88) / caseShelf.naturalHeight);
          var dw = caseShelf.naturalWidth * sc, dh = caseShelf.naturalHeight * sc;
          var dx = (W - dw) * 0.34, dy = (Ht - dh) * 0.52;
          sctx.drawImage(caseShelf, dx, dy, dw, dh);
          /* 1단·2단·3단 개별 LED 하이라이트 콘 */
          var bands = [
            {at:tS1, y:dy + dh * 0.13, h:dh * 0.16, txt:'1단 LED ON'},
            {at:tS2, y:dy + dh * 0.30, h:dh * 0.16, txt:'2단 LED ON'},
            {at:tS3, y:dy + dh * 0.47, h:dh * 0.16, txt:'3단 LED ON'}
          ];
          bands.forEach(function(bd){
            var on = H.smooth(bd.at - 0.15, bd.at + 0.35, t);
            if(on > 0.02){
              var g = sctx.createLinearGradient(0, bd.y, 0, bd.y + bd.h);
              g.addColorStop(0, 'rgba(253,224,71,' + (0.48 * on) + ')');
              g.addColorStop(0.35, 'rgba(255,228,235,' + (0.22 * on) + ')');
              g.addColorStop(1, 'rgba(0,0,0,0)');
              sctx.fillStyle = g;
              sctx.fillRect(dx + dw * 0.09, bd.y, dw * 0.82, bd.h);
              sctx.fillStyle = 'rgba(254,240,138,' + (0.95 * on) + ')';
              sctx.fillRect(dx + dw * 0.09, bd.y, dw * 0.82, 3.5);
            }
          });
        }
      });
      H.loupe(stg, {
        el:'shelf1', src:'macro_glass_shelf.jpg',
        tx:Math.round(W*0.52), ty:Math.round(Ht*0.34),
        lx:Math.round(W*0.80), ly:Math.round(Ht*0.44),
        size:206, zoom:2.4, ux:0.45, uy:0.35,
        label:'선반 하부 개별 LED 바', tone:'amber'
      });
      var topBadge = H.add(stg, 'div', 'hud-pill green', '✓ 3단 전 층 그림자 제로 · 균일 조도');
      topBadge.style.cssText = 'left:22px;top:16px';
    } else {
      var modeKey = (q.el === 'home' || q.mode === 'home') ? 'home' : (q.mode || 'good');
      var cv = H.add(stg, 'canvas', ''); cv.width = W; cv.height = Ht;
      cv.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
      var ctx = cv.getContext('2d');

      var headTxt = {
        white: '일반 백색광 (6500K · 낮은 적색 연색성)',
        red: '과도한 핑크 형광등 (착시 조명)',
        home: '가정 식탁 조명 아래 개봉 시',
        good: '고연색 전용 LED (Ra 95+ 자연 발색)'
      }[modeKey];
      var footTxt = {
        white: '✕ 살코기 핏기가 창백하게 죽어 보임',
        red: '✕ 하얀 마블링 비계까지 분홍빛 착색',
        home: '✕ 매장 색과 달라 소비자 재방문 하락',
        good: '✓ 살코기 선홍빛 · 마블링 순백색 분리'
      }[modeKey];
      var tone = modeKey === 'good' ? 'green' : (modeKey === 'home' ? 'amber' : 'red');

      H.bindTime(function(t){
        ensureMeatBuffers(W, Ht);
        ctx.clearRect(0, 0, W, Ht);
        if(!buffers[modeKey]) return;

        if(modeKey === 'good'){
          /* 일반 백색광(좌) ↔ 고연색 전용 LED(우) 실시간 광학 Before/After 슬라이더 */
          ctx.drawImage(buffers['white'], 0, 0);
          var splitX = Math.round(W * (0.18 + 0.64 * (0.5 - 0.5 * Math.cos(Math.min(1, t / 3.2) * Math.PI))));
          /* 초반 0.4초 이후에는 우측 78%가 고연색 LED로 넓게 열려 한눈에 비교 */
          splitX = Math.round(W * (0.48 - 0.24 * H.smooth(0.4, 2.6, t)));
          ctx.save();
          ctx.beginPath(); ctx.rect(splitX, 0, W - splitX, Ht); ctx.clip();
          ctx.drawImage(buffers['good'], 0, 0);
          ctx.restore();
          ctx.strokeStyle = '#f2d21f'; ctx.lineWidth = 3;
          ctx.beginPath(); ctx.moveTo(splitX, 54); ctx.lineTo(splitX, Ht - 58); ctx.stroke();
          ctx.fillStyle = '#faf7f0';
          ctx.beginPath(); ctx.roundRect(14, 62, 138, 34, 8); ctx.fill();
          ctx.fillStyle = '#151515'; ctx.font = '700 18px PT'; ctx.textAlign = 'center';
          ctx.fillText('일반 백색등', 83, 85);
          ctx.fillStyle = '#6c877c';
          ctx.beginPath(); ctx.roundRect(splitX + 14, 62, 162, 34, 8); ctx.fill();
          ctx.fillStyle = '#faf7f0';
          ctx.fillText('고연색 전용 LED', splitX + 95, 85);
        } else {
          ctx.drawImage(buffers[modeKey], 0, 0);
          /* 상단 조명 광원 볼류메트릭 콘 오버레이 */
          var coneCol = modeKey === 'red' ? 'rgba(244,63,94,0.22)' : (modeKey === 'white' ? 'rgba(186,230,253,0.18)' : 'rgba(253,230,138,0.16)');
          var cg = ctx.createLinearGradient(0, 0, 0, Ht * 0.65);
          cg.addColorStop(0, coneCol);
          cg.addColorStop(1, 'rgba(0,0,0,0)');
          ctx.fillStyle = cg; ctx.fillRect(0, 0, W, Ht * 0.65);

          if(modeKey === 'home'){
            /* 랩 포장 반사광 표현 */
            var wg = ctx.createLinearGradient(0, 80, W, Ht - 80);
            wg.addColorStop(0.35, 'rgba(255,255,255,0)');
            wg.addColorStop(0.48, 'rgba(255,255,255,0.16)');
            wg.addColorStop(0.55, 'rgba(255,255,255,0)');
            ctx.fillStyle = wg; ctx.fillRect(0, 0, W, Ht);
          }

          if(modeKey === 'red'){
            /* 분홍 착시 비계 부위 2.4배율 원형 클로즈업 렌즈 */
            var lx = W - 118, ly = 168, lr = 78;
            ctx.save();
            ctx.beginPath(); ctx.arc(lx, ly, lr, 0, Math.PI * 2); ctx.clip();
            ctx.drawImage(buffers['red'], W * 0.28, Ht * 0.42, 110, 110, lx - lr, ly - lr, lr * 2, lr * 2);
            ctx.restore();
            ctx.beginPath(); ctx.arc(lx, ly, lr, 0, Math.PI * 2);
            ctx.strokeStyle = '#e8503a'; ctx.lineWidth = 3; ctx.stroke();
          }
        }
      });

      var hp = H.add(stg, 'div', 'hud-pill', headTxt);
      hp.style.cssText = 'left:50%;top:14px;transform:translateX(-50%);font-size:21px;padding:6px 18px';
      var fp = H.add(stg, 'div', 'hud-pill ' + tone, footTxt);
      fp.style.cssText = 'left:50%;bottom:14px;transform:translateX(-50%);font-size:22px;padding:7px 20px';
    }

    H.blocks(col, q.items);
  });
}
