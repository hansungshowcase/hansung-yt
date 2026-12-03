function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'center';
  var v = p.variant, W = 1130, Ht = 668;

  /* 모든 variant ('open','closed','direct','direct_frost','fan','cond_define','cond_in','cond_out') 실사 + 유체/열화상 셰이더 */
  var bgPlate = v.indexOf('cond') === 0 ? 'vault_cutaway_shop.jpg' : (v === 'fan' ? 'macro_fan_slots.jpg' : null);
  var stg = H.stage(b, W, Ht, bgPlate);

  if(v.indexOf('cond') === 0){
    /* 다크 오버레이로 가독성 및 열화상 대비 확보 */
    var dim = H.add(stg, 'div', '');
    dim.style.cssText = 'position:absolute;inset:0;background:linear-gradient(180deg,rgba(28,25,20,0.16) 0%,rgba(28,25,20,0.10) 55%,rgba(28,25,20,0.20) 100%)';

    /* 실내/실외 구역 상단 배지 */
    var zIn = H.add(stg, 'div', 'hud-pill cyan', '매장 실내 (작업·고객 공간)');
    zIn.style.cssText = 'left:185px;top:16px';
    var zOut = H.add(stg, 'div', 'hud-pill', '건물 외벽 바깥 (실외)');
    zOut.style.cssText = 'left:770px;top:16px';

    /* 좌측 실내: 실제 쇼케이스 실사 안착 (일반 매장 회차는 회차 자체 실사 heroImg 사용) */
    var isMeatCond = (p.isMeat !== false);
    var condCaseSrc = isMeatCond ? 'p94_0.png' : (p.heroImg || 'ep_still.jpg');
    var shShadow = H.add(stg, 'div', 'contact-shadow');
    shShadow.style.cssText = 'left:70px;top:528px;width:540px;height:52px';
    var caseImg = H.add(stg, 'img', '', null, 'case');
    caseImg.src = 'assets/' + condCaseSrc; H.preload(condCaseSrc);
    var isPngCond = /\.png$/i.test(condCaseSrc);
    caseImg.style.cssText = (isMeatCond || isPngCond)
      ? 'position:absolute;left:76px;top:215px;width:520px;height:330px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : 'position:absolute;left:76px;top:220px;width:510px;height:310px;object-fit:cover;border-radius:14px;border:2px solid #151515;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';

    /* 우측 실외: 외치형 실외기 하우징 + 실제 회전하는 금속 팬 프로펠러 */
    if(v === 'cond_define' || v === 'cond_out'){
      var outGrp = H.add(stg, 'div', v === 'cond_define' ? 'ghost' : '', null, 'outer');
      outGrp.style.cssText = 'position:absolute;inset:0;pointer-events:none';
      /* 벽 타공 보온 동배관 */
      var pipeSvg =
        '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
        '<path d="M578 492 H788 V456" fill="none" stroke="#151515" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>' +
        '<path class="flow" d="M578 492 H788 V456" fill="none" stroke="#c87533" stroke-width="8" stroke-linecap="round"/>' +
        '<circle cx="696" cy="492" r="14" fill="rgba(91,134,160,0.22)" stroke="#5b86a0" stroke-width="2.5"/>' +
        '</svg>';
      H.add(outGrp, 'div', '', pipeSvg);

      var uShadow = H.add(outGrp, 'div', 'contact-shadow');
      uShadow.style.cssText = 'left:782px;top:532px;width:270px;height:40px';
      var unitBox = H.add(outGrp, 'div', '');
      unitBox.style.cssText = 'position:absolute;left:785px;top:316px;width:256px;height:246px';
      var blade = H.add(unitBox, 'img', 'spin');
      blade.src = 'assets/vault_fan_blade.png'; H.preload('vault_fan_blade.png');
      blade.setAttribute('data-origin', '50% 50%');
      blade.style.cssText = 'position:absolute;left:32px;top:54px;width:118px;height:118px;opacity:0.92';
      var unitBody = H.add(unitBox, 'img', '');
      unitBody.src = 'assets/vault_outdoor_unit.png'; H.preload('vault_outdoor_unit.png');
      unitBody.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';
      var outLbl = H.add(outGrp, 'div', 'hud-pill green', v === 'cond_define' ? '② 외치형: 벽 타공 외부 실외기' : '열기·소음 건물 밖 실외 배출');
      outLbl.style.cssText = 'left:910px;top:268px;transform:translateX(-50%)';
    }

    /* 열화상(FLIR) 열기 아지랑이 플룸 & 냉기 파티클 Canvas */
    var cvC = H.add(stg, 'canvas', ''); cvC.width = W; cvC.height = Ht;
    cvC.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
    var cctx = cvC.getContext('2d');
    var rC = H.rng(220), thermPts = [];
    for(var i=0;i<110;i++){
      thermPts.push({x:rC(), y:rC(), s:18 + rC()*38, sp:0.28 + rC()*0.52, ph:rC()*6.28});
    }
    var tHeatIn = H.beatTime(beats, 'heat', 2.4);
    var tOuter = H.beatTime(beats, 'outer', 0.4);

    H.bindTime(function(t){
      cctx.clearRect(0, 0, W, Ht);
      if(v === 'cond_in'){
        var hOn = H.smooth(tHeatIn - 0.3, tHeatIn + 0.8, t);
        if(hOn > 0.02){
          /* 쇼케이스 하부 루버 발열 글로우 + FLIR 열화상 플룸 실내 확산 */
          var lg = cctx.createRadialGradient(340, 500, 12, 340, 440, 260);
          lg.addColorStop(0, 'rgba(254,240,138,' + (0.62 * hOn) + ')');
          lg.addColorStop(0.35, 'rgba(249,115,22,' + (0.45 * hOn) + ')');
          lg.addColorStop(0.7, 'rgba(225,29,72,' + (0.24 * hOn) + ')');
          lg.addColorStop(1, 'rgba(0,0,0,0)');
          cctx.fillStyle = lg; cctx.fillRect(40, 150, 620, 440);

          for(var k=0;k<thermPts.length;k++){
            var p0 = thermPts[k];
            var pr = (p0.y + t * p0.sp) % 1;
            var px = 135 + p0.x * 410 + Math.sin(t * 2.6 + p0.ph) * 28 * pr;
            var py = 515 - pr * 290;
            var al = Math.sin(pr * Math.PI) * 0.34 * hOn;
            var rg = cctx.createRadialGradient(px, py, 1, px, py, p0.s * (0.7 + pr));
            rg.addColorStop(0, 'rgba(251,146,60,' + al + ')');
            rg.addColorStop(1, 'rgba(225,29,72,0)');
            cctx.fillStyle = rg;
            cctx.beginPath(); cctx.arc(px, py, p0.s * (0.7 + pr), 0, Math.PI * 2); cctx.fill();
          }
        }
      } else if(v === 'cond_out'){
        var oOn = H.smooth(tOuter - 0.1, tOuter + 0.6, t);
        /* 실내는 차분한 쿨 시안 오라, 열기는 실외기 상공으로 배출 */
        var cg = cctx.createRadialGradient(340, 390, 20, 340, 390, 230);
        cg.addColorStop(0, 'rgba(91,134,160,0.20)');
        cg.addColorStop(1, 'rgba(0,0,0,0)');
        cctx.fillStyle = cg; cctx.fillRect(60, 160, 560, 420);

        if(oOn > 0.02){
          for(var m=0;m<70;m++){
            var pm = thermPts[m];
            var pr2 = (pm.y + t * pm.sp * 1.2) % 1;
            var ox = 835 + pm.x * 160 + Math.sin(t * 3 + pm.ph) * 18;
            var oy = 350 - pr2 * 240;
            var al2 = Math.sin(pr2 * Math.PI) * 0.36 * oOn;
            var rg2 = cctx.createRadialGradient(ox, oy, 1, ox, oy, pm.s);
            rg2.addColorStop(0, 'rgba(249,115,22,' + al2 + ')');
            rg2.addColorStop(1, 'rgba(249,115,22,0)');
            cctx.fillStyle = rg2;
            cctx.beginPath(); cctx.arc(ox, oy, pm.s, 0, Math.PI * 2); cctx.fill();
          }
        }
      }
    });

    if(v === 'cond_define'){
      H.loupe(stg, {
        el:'inner', src:'macro_radiator_coil.jpg',
        tx:335, ty:490, lx:335, ly:165, size:206, zoom:2.2, ux:0.55, uy:0.52,
        label:'① 내치형: 하부 내장 기계실', tone:'amber'
      });
    } else if(v === 'cond_in'){
      H.loupe(stg, {
        el:'plug', src:'macro_plug_220v.jpg',
        tx:545, ty:498, lx:855, ly:235, size:224, zoom:2.1, ux:0.52, uy:0.48,
        label:'220V 콘센트 직결 즉시 가동', tone:'amber'
      });
      var tempTxt = p.tempLabel || (isMeatCond ? '-1.5°C' : '2~5°C');
      var bCold = H.add(stg, 'div', 'hud-pill cyan ghost', '진열실 내부 냉각 가동 (' + tempTxt + ')', 'cold');
      bCold.style.cssText = 'left:335px;top:208px;transform:translateX(-50%)';
      var bHeat = H.add(stg, 'div', 'hud-pill red ghost', '하단 루버 → 실내 뜨거운 바람·소음 방출 (38°C▲)', 'heat');
      bHeat.style.cssText = 'left:340px;bottom:18px;transform:translateX(-50%);font-size:26px';
    } else if(v === 'cond_out'){
      var bCool = H.add(stg, 'div', 'hud-pill cyan ghost', '✓ 실내 열기·소음 제로 (쾌적 22°C 유지)', 'cold');
      bCool.style.cssText = 'left:335px;bottom:18px;transform:translateX(-50%);font-size:26px';
    }
  } else if(v === 'open' || v === 'closed'){
    /* 오픈형(s10) vs 대면형 밀폐(s11) 실사 + CFD 냉기 유동 시뮬레이션 */
    var isMeatOpen = (p.isMeat !== false);
    var heroSrc = v === 'open'
      ? (isMeatOpen ? 'vault_open_multideck.png' : (p.openImg || p.heroImg || 'macro_glass_shelf.jpg'))
      : (isMeatOpen ? 'p94_0.png' : (p.heroImg || 'ep_still.jpg'));
    H.preload(heroSrc);
    var sh = H.add(stg, 'div', 'contact-shadow');
    sh.style.cssText = 'left:155px;top:548px;width:820px;height:66px';
    var hImg = H.add(stg, 'img', '');
    hImg.src = 'assets/' + heroSrc;
    var isHeroCutout = /\.png$/i.test(heroSrc) && heroSrc.indexOf('ep_case') < 0;
    hImg.style.cssText = (v === 'open' && isMeatOpen)
      ? 'position:absolute;left:240px;top:74px;width:690px;height:520px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : (isHeroCutout
          ? 'position:absolute;left:130px;top:148px;width:870px;height:auto;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
          : (/ep_case\.png$/i.test(heroSrc)
              ? 'position:absolute;left:285px;top:62px;width:560px;height:520px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
              : 'position:absolute;left:150px;top:118px;width:830px;height:445px;object-fit:cover;border-radius:16px;border:2px solid #151515;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'));

    var cvO = H.add(stg, 'canvas', ''); cvO.width = W; cvO.height = Ht;
    cvO.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
    var octx = cvO.getContext('2d');
    var rO = H.rng(v === 'open' ? 101 : 111), mist = [];
    for(var q=0;q<140;q++){
      mist.push({u:rO(), v:rO(), r:14 + rO()*30, sp:0.24 + rO()*0.38, ph:rO()*6.28});
    }
    var tLeak = H.beatTime(beats, v === 'open' ? 'leak' : 'loop', 1.2);

    H.bindTime(function(t){
      octx.clearRect(0, 0, W, Ht);
      var on = H.smooth(tLeak - 0.4, tLeak + 0.7, t);
      if(on <= 0.01) return;
      for(var i=0;i<mist.length;i++){
        var m0 = mist[i];
        var pr = (m0.u + t * m0.sp) % 1;
        var px, py, al;
        if(v === 'open'){
          /* 오픈형 전면 개방부에서 차가운 냉기 안개가 앞바닥으로 쏟아져 유출 */
          px = 460 - pr * 340 + Math.sin(t * 2 + m0.ph) * 20;
          py = 180 + m0.v * 260 + pr * pr * 185;
          al = Math.sin(pr * Math.PI) * 0.30 * on;
        } else {
          /* 대면형 곡면 유리 내부에서 100% 밀폐 회전 순환 */
          var ang = pr * Math.PI * 2 + m0.ph * 0.2;
          px = 565 + Math.cos(ang) * (290 * (0.45 + 0.55 * m0.v));
          py = 315 + Math.sin(ang) * (76 * (0.45 + 0.55 * m0.v));
          al = 0.22 * on;
        }
        var g = octx.createRadialGradient(px, py, 1, px, py, m0.r);
        g.addColorStop(0, 'rgba(91,134,160,' + al + ')');
        g.addColorStop(1, 'rgba(91,134,160,0)');
        octx.fillStyle = g;
        octx.beginPath(); octx.arc(px, py, m0.r, 0, Math.PI * 2); octx.fill();
      }
    });

    if(v === 'open'){
      var bOpen = H.add(stg, 'div', 'hud-pill red ghost', '전면 유리 없음 (완전 개방형)', 'open');
      bOpen.style.cssText = 'left:580px;top:22px;transform:translateX(-50%)';
      var bHand = H.add(stg, 'div', 'hud-pill amber ghost', '셀프 픽업 편리 ↔ 외기 직접 유입', 'hand');
      bHand.style.cssText = 'left:72px;top:210px';
      var bLeak = H.add(stg, 'div', 'hud-pill cyan ghost', '냉기 매장 바닥 유출 → 냉동기 풀가동·전기료 상승', 'leak');
      bLeak.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:26px';
    } else {
      H.loupe(stg, {
        el:'glass', src:'macro_glass_shelf.jpg',
        tx:265, ty:260, lx:210, ly:165, size:205, zoom:2.4, ux:0.72, uy:0.42,
        label: isMeatOpen ? '전면 곡면유리 밀폐 차단' : '전면 미닫이 유리문 밀폐 차단', tone:'cyan'
      });
      var bLoop = H.add(stg, 'div', 'hud-pill green ghost', '✓ 냉기 100% 내부 순환 · 일정 온도 · 전기요금 절감', 'loop');
      bLoop.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:26px';
    }
  } else if(v === 'direct' || v === 'direct_frost'){
    /* 직냉식 실제 상부 노출 구리 냉각 코일 실사(p100_1.png) 해부 */
    var isMeat = (p.isMeat !== false);
    var directCaseSrc = isMeat ? 'p100_1.png' : (p.heroImg || 'ep_still.jpg');
    var stripAsset = isMeat ? 'vault_hanwoo_macro.jpg' : (p.heroImg || 'macro_glass_shelf.jpg');
    H.preload(directCaseSrc); H.preload(stripAsset); H.preload('vault_frost_overlay.png');
    var shD = H.add(stg, 'div', 'contact-shadow');
    shD.style.cssText = 'left:140px;top:566px;width:680px;height:56px';

    /* 하부 선반 위 진열 트레이 합성 */
    var meatStrip = H.add(stg, 'img', '');
    meatStrip.src = 'assets/' + stripAsset;
    meatStrip.style.cssText = 'position:absolute;left:208px;top:318px;width:510px;height:96px;object-fit:cover;border-radius:8px;opacity:0.92';

    var dCase = H.add(stg, 'img', '');
    dCase.src = 'assets/' + directCaseSrc;
    dCase.style.cssText = isMeat
      ? 'position:absolute;left:96px;top:62px;width:740px;height:auto;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : 'position:absolute;left:140px;top:88px;width:650px;height:460px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';

    if(v === 'direct'){
      /* 상부 구리 냉각 배관 3배율 광학 돋보기 + 무풍 냉기 미스트 하강 */
      H.loupe(stg, {
        el:'wall', src: isMeat ? 'p100_1.png' : 'macro_radiator_coil.jpg',
        tx:460, ty:108, lx:935, ly:215, size:248, zoom:3.1, ux:0.52, uy:0.11,
        label:'실물 노출 냉각 배관 직접 냉각', tone:'cyan'
      });
      var cvD = H.add(stg, 'canvas', ''); cvD.width = W; cvD.height = Ht;
      cvD.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
      var dctx = cvD.getContext('2d');
      var rD = H.rng(191), cMist = [];
      for(var c1=0;c1<90;c1++) cMist.push({x:rD(), y:rD(), r:16+rD()*26, sp:0.14+rD()*0.18});
      H.bindTime(function(t){
        dctx.clearRect(0, 0, W, Ht);
        for(var i=0;i<cMist.length;i++){
          var m = cMist[i], pr = (m.y + t * m.sp) % 1;
          var px = 195 + m.x * 540, py = 120 + pr * 270;
          var al = Math.sin(pr * Math.PI) * 0.22;
          var g = dctx.createRadialGradient(px, py, 1, px, py, m.r);
          g.addColorStop(0, 'rgba(91,134,160,' + al + ')');
          g.addColorStop(1, 'rgba(91,134,160,0)');
          dctx.fillStyle = g;
          dctx.beginPath(); dctx.arc(px, py, m.r, 0, Math.PI * 2); dctx.fill();
        }
      });
      var bNoWind = H.add(stg, 'div', 'hud-pill amber ghost', '팬 바람 0% (무풍 복사 냉각)', 'nowind');
      bNoWind.style.cssText = 'left:110px;top:20px';
      var bMoist = H.add(stg, 'div', 'hud-pill green ghost', isMeat ? '✓ 생고기 표면 수분·육즙 윤기 그대로 유지' : '✓ 진열 식재료 표면 수분·윤기 그대로 유지', 'moist');
      bMoist.style.cssText = 'left:465px;bottom:18px;transform:translateX(-50%);font-size:26px';
    } else {
      /* direct_frost (s20): 성에 결빙 실사 텍스처 확장 + 실제 컨트롤러 OFF 조작 매크로 */
      var frostBox = H.add(stg, 'div', 'ghost', null, 'frost');
      frostBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
      var frostIm = H.add(frostBox, 'img', '');
      frostIm.src = 'assets/vault_frost_overlay.png';
      frostIm.style.cssText = 'position:absolute;left:142px;top:82px;width:646px;height:328px;object-fit:cover;border-radius:14px;mix-blend-mode:screen;opacity:0.94';

      H.loupe(stg, {
        el:'frost', src:'macro_controller_off.jpg',
        tx:710, ty:470, lx:945, ly:255, size:256, zoom:1.55, ux:0.50, uy:0.48,
        label:'주기적 전원 OFF · 수동 해동 배수', tone:'red'
      });
      var fWarn = H.add(frostBox, 'div', 'hud-pill red', '냉각 배관 하얀 성에 결빙 → 주기적 해동·배수 필수');
      fWarn.style.cssText = 'left:465px;bottom:18px;transform:translateX(-50%);font-size:26px';
    }
  } else if(v === 'fan'){
    /* 간냉식(s21): 실제 후면 타공 슬롯(macro_fan_slots.jpg) + 금속 팬 회전 + 포장 진열 */
    var dimF = H.add(stg, 'div', '');
    dimF.style.cssText = 'position:absolute;inset:0;background:rgba(28,25,20,0.16)';

    var fanPackSrc = (p.isMeat !== false) ? 'real_pack_meat.jpg' : (p.heroImg || 'macro_glass_shelf.jpg');
    var pack1 = H.add(stg, 'img', '');
    pack1.src = 'assets/' + fanPackSrc; H.preload(fanPackSrc);
    pack1.style.cssText = 'position:absolute;left:92px;top:375px;width:430px;height:195px;object-fit:cover;border-radius:14px;border:1.5px solid #151515;box-shadow:8px 8px 0 rgba(0,0,0,0.26)';

    /* 우측 상단 컷어웨이 냉각 팬 하우징 + 회전 금속 프로펠러 */
    var fanHud = H.add(stg, 'div', 'ghost', null, 'fan');
    fanHud.style.cssText = 'position:absolute;right:56px;top:64px;width:220px;height:220px;border-radius:50%;background:radial-gradient(circle,#faf7f0 0%,#e8e0cc 78%);border:2px solid #151515;box-shadow:8px 8px 0 rgba(0,0,0,0.26)';
    var fBlade = H.add(fanHud, 'img', 'spin');
    fBlade.src = 'assets/vault_fan_blade.png'; H.preload('vault_fan_blade.png');
    fBlade.setAttribute('data-origin', '50% 50%');
    fBlade.style.cssText = 'position:absolute;left:22px;top:22px;width:172px;height:172px';
    var fPill = H.add(fanHud, 'div', 'hud-pill cyan', '내부 냉각 팬 강제 순환');
    fPill.style.cssText = 'left:50%;bottom:-44px;transform:translateX(-50%)';

    /* 고속 시안 스트림라인 유체 파티클 */
    var wMarker = H.add(stg, 'div', '', '', 'wind'); wMarker.style.display = 'none';
    var tWind = H.beatTime(beats, 'wind', 0.8);
    var cvW = H.add(stg, 'canvas', ''); cvW.width = W; cvW.height = Ht;
    cvW.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none';
    var wctx = cvW.getContext('2d');
    var rW = H.rng(211), lines = [];
    for(var l=0;l<48;l++) lines.push({p:rW(), y:135 + rW()*360, len:75 + rW()*110, sp:0.65 + rW()*0.55});
    H.bindTime(function(t){
      wctx.clearRect(0, 0, W, Ht);
      var on = H.smooth(tWind - 0.3, tWind + 0.5, t);
      if(on <= 0.01) return;
      for(var i=0;i<lines.length;i++){
        var ln = lines[i], pr = (ln.p + t * ln.sp) % 1;
        var x1 = W - 260 - pr * (W - 340), y1 = ln.y + Math.sin(pr * 5 + i) * 14;
        var al = Math.sin(pr * Math.PI) * 0.58 * on;
        var g = wctx.createLinearGradient(x1, y1, x1 + ln.len, y1);
        g.addColorStop(0, 'rgba(91,134,160,' + al + ')');
        g.addColorStop(1, 'rgba(91,134,160,0)');
        wctx.strokeStyle = g; wctx.lineWidth = 3.2; wctx.lineCap = 'round';
        wctx.beginPath(); wctx.moveTo(x1, y1); wctx.lineTo(x1 + ln.len, y1); wctx.stroke();
      }
    });

    var fanGoodTxt = (p.isMeat !== false) ? '✓ 자동 제상(성에 없음) · 랩/팩 포장 진열 최적' : '✓ 자동 제상(성에 없음) · 밀폐 용기·포장 반찬 진열 최적';
    var bMelt = H.add(stg, 'div', 'hud-pill green ghost', fanGoodTxt, 'melt');
    bMelt.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:26px';
  }

  var c = H.add(b, 'div', 'col labels');
  H.labels(c, p.labels);
  stg.classList.add('shift');
}
