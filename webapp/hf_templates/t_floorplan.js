function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'center';
  var v = p.variant, W = 1130, Ht = 668;

  /* 모든 variant ('storage', 'wall_gap', 'door', 'aisle') 실사 매장·아이소메트릭 해부 */
  var bgSrc = v === 'storage' ? 'p93_2.jpg' : (v === 'door' ? 'macro_install_site.jpg' : 'vault_iso_floor.jpg');
  var stg = H.stage(b, W, Ht, bgSrc);

  if(v === 'storage'){
    /* s12: 실제 매장 사진(p93_2.jpg — 앞 대면형 쇼케이스 + 뒤 빌트인 스텐 냉장고) 풀스크린 해부 */
    var dim = H.add(stg, 'div', '');
    dim.style.cssText = 'position:absolute;inset:0;background:radial-gradient(ellipse at 52% 62%,rgba(28,25,20,0.04) 0%,rgba(28,25,20,0.16) 100%)';

    /* 우측 상단 NG 비교 인서트: 진열장 안에 원육 박스 적재 시 비효율 실사 합성 */
    var ngCard = H.add(stg, 'div', 'ghost', null, 'case8');
    ngCard.style.cssText = 'position:absolute;right:24px;top:20px;width:445px;height:238px;border-radius:16px;background:#faf7f0;border:1.5px solid #151515;box-shadow:8px 8px 0 rgba(0,0,0,.26);overflow:hidden';
    var isMeat = (p.isMeat !== false);
    var ngCaseSrc = isMeat ? 'p94_0.png' : (p.heroImg || 'ep_still.jpg');
    var ngCase = H.add(ngCard, 'img', '');
    ngCase.src = 'assets/' + ngCaseSrc; H.preload(ngCaseSrc);
    ngCase.style.cssText = isMeat
      ? 'position:absolute;left:22px;top:52px;width:398px;height:auto;opacity:0.78'
      : 'position:absolute;left:16px;top:46px;width:413px;height:180px;object-fit:cover;border-radius:10px;opacity:0.86';
    var pileSrc = isMeat ? 'vault_meat_cartons.png' : (p.heroImg || 'macro_glass_shelf.jpg');
    var pileImg = H.add(ngCard, 'img', 'ghost', null, 'pile');
    pileImg.src = 'assets/' + pileSrc; H.preload(pileSrc);
    pileImg.style.cssText = 'position:absolute;left:74px;top:44px;width:280px;height:165px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';
    var ngBadge = H.add(ngCard, 'div', 'hud-pill red', '✕ 비효율: 진열장에 박스·재고 적재');
    ngBadge.style.cssText = 'left:14px;top:10px;font-size:20px;padding:5px 14px';

    /* 정석 Zone 1: 전면 대면형 쇼케이스 스포트라이트 브래킷 */
    var okFront = H.add(stg, 'div', 'ghost', null, 'small');
    okFront.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var fSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<rect x="225" y="325" width="655" height="295" rx="18" fill="rgba(91,134,160,0.12)" stroke="#5b86a0" stroke-width="3" stroke-dasharray="10 6"/>' +
      '</svg>';
    H.add(okFront, 'div', '', fSvg);
    var fPill = H.add(okFront, 'div', 'hud-pill cyan', '✓ 전면 대면형(4~6자): 손질 진열 전용');
    fPill.style.cssText = 'left:552px;bottom:18px;transform:translateX(-50%);font-size:25px';

    /* 정석 Zone 2: 후면 빌트인 업소용 스텐 냉장고 스포트라이트 + 실물 누끼(p103_0.png) */
    var okBack = H.add(stg, 'div', 'ghost', null, 'back');
    okBack.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var bSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<rect x="64" y="168" width="286" height="310" rx="14" fill="rgba(108,135,124,0.16)" stroke="#6c877c" stroke-width="3"/>' +
      '</svg>';
    H.add(okBack, 'div', '', bSvg);
    var fridgeCut = H.add(okBack, 'img', '');
    fridgeCut.src = 'assets/p103_0.png'; H.preload('p103_0.png');
    fridgeCut.style.cssText = 'position:absolute;left:28px;top:74px;width:190px;height:auto;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';
    var bPill = H.add(okBack, 'div', 'hud-pill green', isMeat ? '✓ 뒤쪽 업소용 스텐 냉장고: 원육·박스 보관' : '✓ 뒤쪽 업소용 스텐 냉장고: 식자재·박스 보관');
    bPill.style.cssText = 'left:28px;top:22px;font-size:22px';

    /* 역할 분리 이동 궤적 화살표 */
    var mvBox = H.add(stg, 'div', 'ghost', null, 'move');
    mvBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var mvSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<path class="flow" d="M475 340 C 390 250, 310 245, 235 280" fill="none" stroke="#6c877c" stroke-width="7" stroke-linecap="round"/>' +
      '<circle cx="235" cy="280" r="9" fill="#6c877c"/>' +
      '</svg>';
    H.add(mvBox, 'div', '', mvSvg);
    var mvPill = H.add(mvBox, 'div', 'hud-pill amber', '재고는 뒤쪽 냉장고로 역할 분리!');
    mvPill.style.cssText = 'left:385px;top:248px;transform:translateX(-50%);font-size:21px';
  }

  if(v === 'wall_gap'){
    /* s13: 목공 가벽 선시공 시 기성 쇼케이스(p110_2.png) 간섭 충돌 시뮬레이션 */
    var dimW = H.add(stg, 'div', '');
    dimW.style.cssText = 'position:absolute;inset:0;background:rgba(28,25,20,0.16)';

    /* 좌·우 목공 가벽 실사 질감 기둥 */
    var wallCss = 'position:absolute;top:92px;width:96px;height:445px;border-radius:8px;background:linear-gradient(90deg,#78593c 0%,#9c7754 48%,#5c422a 100%);border:1.5px solid #151515;box-shadow:8px 8px 0 rgba(0,0,0,.26)';
    var wL = H.add(stg, 'div', ''); wL.style.cssText = wallCss + ';left:120px';
    var wR = H.add(stg, 'div', ''); wR.style.cssText = wallCss + ';left:820px';
    var wLbl1 = H.add(stg, 'div', 'hud-pill', '목공 가벽 선시공'); wLbl1.style.cssText = 'left:168px;top:38px;transform:translateX(-50%)';
    var wLbl2 = H.add(stg, 'div', 'hud-pill', '목공 가벽 선시공'); wLbl2.style.cssText = 'left:868px;top:38px;transform:translateX(-50%)';

    /* 좁은 내경 치수 레이저 (gap) */
    var gapBox = H.add(stg, 'div', 'ghost', null, 'gap');
    gapBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var gapSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<line x1="220" y1="165" x2="816" y2="165" stroke="#e8503a" stroke-width="4" stroke-dasharray="10 6"/>' +
      '<line x1="220" y1="142" x2="220" y2="188" stroke="#e8503a" stroke-width="4"/>' +
      '<line x1="816" y1="142" x2="816" y2="188" stroke="#e8503a" stroke-width="4"/>' +
      '</svg>';
    H.add(gapBox, 'div', '', gapSvg);
    var gapPill = H.add(gapBox, 'div', 'hud-pill red', '남은 내경 폭이 기성 규격(1,800mm)보다 좁음');
    gapPill.style.cssText = 'left:518px;top:114px;transform:translateX(-50%)';

    /* 실제 스텐 쇼케이스(p110_2.png) 가벽 걸림 충돌 (bar) */
    var barBox = H.add(stg, 'div', 'ghost', null, 'bar');
    barBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var isMeatWg = (p.isMeat !== false);
    var wgSrc = isMeatWg ? 'p110_0.png' : (p.heroImg || 'ep_still.jpg');
    var scImg = H.add(barBox, 'img', '');
    scImg.src = 'assets/' + wgSrc; H.preload(wgSrc);
    var isPngWg = /\.png$/i.test(wgSrc);
    scImg.style.cssText = (isMeatWg || isPngWg)
      ? 'position:absolute;left:212px;top:206px;width:670px;height:335px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : 'position:absolute;left:222px;top:216px;width:640px;height:320px;object-fit:cover;border-radius:14px;border:2px solid #151515;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';
    var hitSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<circle cx="826" cy="368" r="44" fill="rgba(232,80,58,0.28)" stroke="#e8503a" stroke-width="3.5"/>' +
      '<text x="826" y="378" font-size="26" fill="#151515" text-anchor="middle">간섭!</text>' +
      '</svg>';
    H.add(barBox, 'div', '', hitSvg);

    /* 정석 시공 순서 배너 (custom) */
    var cust = H.add(stg, 'div', 'hud-pill green ghost', '✓ 정석 순서: 쇼케이스 모델·규격 먼저 확정 ➔ 실측 치수에 맞춰 목공 시공', 'custom');
    cust.style.cssText = 'left:50%;bottom:18px;transform:translateX(-50%);font-size:24px;padding:11px 26px';
  }

  if(v === 'door'){
    /* s15: 3/4 입체 스텐 쇼케이스(p110_2.png) 가로(W)·앞뒤 폭(D) vs 출입문 통과 폭 걸림 시뮬레이션 */
    var dimD = H.add(stg, 'div', '');
    dimD.style.cssText = 'position:absolute;inset:0;background:linear-gradient(90deg,rgba(28,25,20,0.16) 0%,rgba(28,25,20,0.12) 60%,rgba(28,25,20,0.08) 100%)';

    /* 좌측: 3/4 입체 스텐 쇼케이스 실사 + CAD 가로(W) / 깊이(D) 치수선 */
    var isoCase = H.add(stg, 'img', '');
    isoCase.src = 'assets/p110_2.png'; H.preload('p110_2.png');
    isoCase.style.cssText = 'position:absolute;left:88px;top:94px;width:430px;height:445px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';

    var widBox = H.add(stg, 'div', 'ghost', null, 'wid');
    widBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    H.add(widBox, 'div', '',
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<line x1="95" y1="548" x2="352" y2="588" stroke="#5b86a0" stroke-width="3.5"/>' +
      '<circle cx="95" cy="548" r="5" fill="#5b86a0"/><circle cx="352" cy="588" r="5" fill="#5b86a0"/>' +
      '</svg>'
    );
    var widPill = H.add(widBox, 'div', 'hud-pill cyan', '가로 길이 (W)');
    widPill.style.cssText = 'left:140px;top:586px';

    var depBox = H.add(stg, 'div', 'ghost', null, 'depth');
    depBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    H.add(depBox, 'div', '',
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<line x1="364" y1="582" x2="508" y2="466" stroke="#e8503a" stroke-width="5"/>' +
      '<circle cx="364" cy="582" r="6" fill="#e8503a"/><circle cx="508" cy="466" r="6" fill="#e8503a"/>' +
      '</svg>'
    );
    var depPill = H.add(depBox, 'div', 'hud-pill red', '★ 앞뒤 폭 (깊이 D) 체크 필수!');
    depPill.style.cssText = 'left:390px;top:542px';

    /* 우측: 강화유리 출입문 알루미늄 문틀 통과 폭 vs 반입 걸림 */
    var doorBox = H.add(stg, 'div', 'ghost', null, 'door');
    doorBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    var doorSvg =
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<rect x="655" y="78" width="405" height="450" rx="8" fill="rgba(250,247,240,0.50)" stroke="#151515" stroke-width="8"/>' +
      '<rect x="752" y="86" width="210" height="442" fill="rgba(91,134,160,0.12)" stroke="#d97706" stroke-width="3" stroke-dasharray="8 6"/>' +
      '<line x1="756" y1="260" x2="958" y2="260" stroke="#d97706" stroke-width="4"/>' +
      '</svg>';
    H.add(doorBox, 'div', '', doorSvg);
    var doorPill = H.add(doorBox, 'div', 'hud-pill amber', '출입문 유효 통과 폭');
    doorPill.style.cssText = 'left:857px;top:205px;transform:translateX(-50%)';

    var stuckBox = H.add(stg, 'div', 'ghost', null, 'stuck');
    stuckBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    H.add(stuckBox, 'div', '',
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<rect x="712" y="328" width="290" height="128" rx="10" fill="rgba(232,80,58,0.28)" stroke="#e8503a" stroke-width="4"/>' +
      '<text x="857" y="385" font-size="26" fill="#151515" text-anchor="middle">앞뒤 폭(D) 문틀 걸림!</text>' +
      '<text x="857" y="422" font-size="21" fill="#151515" text-anchor="middle">일체형 프레임 분해 불가</text>' +
      '</svg>'
    );
    var stPill = H.add(stuckBox, 'div', 'hud-pill red', '✕ 출입문·통유리 철거 시 추가 사다리·시공비 발생');
    stPill.style.cssText = 'left:855px;bottom:18px;transform:translateX(-50%);font-size:22px';
  }

  if(v === 'aisle'){
    /* s16: 35° 실사 작업장 바닥(vault_iso_floor.jpg) + 뒤쪽 작업 통로 + 실제 바닥 배수구 3배율 돋보기 */
    var dimA = H.add(stg, 'div', '');
    dimA.style.cssText = 'position:absolute;inset:0;background:rgba(28,25,20,0.16)';

    /* 전면 쇼케이스 배치 (일반 매장 회차는 회차 자체 실사 heroImg 사용) */
    var isMeatAisle = (p.isMeat !== false);
    var aisleCaseSrc = isMeatAisle ? 'p110_0.png' : (p.heroImg || 'ep_still.jpg');
    var frontCase = H.add(stg, 'img', '');
    frontCase.src = 'assets/' + aisleCaseSrc; H.preload(aisleCaseSrc);
    frontCase.style.cssText = isMeatAisle
      ? 'position:absolute;left:86px;top:248px;width:475px;height:auto;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : 'position:absolute;left:86px;top:215px;width:460px;height:290px;object-fit:cover;border-radius:14px;border:2px solid #151515;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';

    /* 뒤쪽 작업자 여유 통로 CAD 존 (aisle) */
    var aisleBox = H.add(stg, 'div', 'ghost', null, 'aisle');
    aisleBox.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    H.add(aisleBox, 'div', '',
      '<svg width="'+W+'" height="'+Ht+'" style="position:absolute;inset:0">' +
      '<polygon points="340,245 785,245 910,425 460,425" fill="rgba(108,135,124,0.26)" stroke="#6c877c" stroke-width="3" stroke-dasharray="10 6"/>' +
      '<line x1="620" y1="252" x2="725" y2="418" stroke="#faf7f0" stroke-width="4"/>' +
      '</svg>'
    );
    var aPill = H.add(aisleBox, 'div', 'hud-pill green', '✓ 쇼케이스 뒤쪽 작업·이동 여유 통로 확보');
    aPill.style.cssText = 'left:640px;top:188px;transform:translateX(-50%)';

    /* 실제 바닥 스텐 트렌치 배수구 2.6배율 광학 돋보기 + 배수 라인 (drain) */
    H.loupe(stg, {
      el:'drain', src:'vault_iso_floor.jpg',
      tx:535, ty:548, lx:895, ly:455, size:230, zoom:2.6, ux:0.48, uy:0.82,
      label:'바닥 배수구 직결 라인 필수', tone:'cyan'
    });
  }

  var c = H.add(b, 'div', 'col labels');
  H.labels(c, p.labels);
  stg.classList.add('shift');
}
