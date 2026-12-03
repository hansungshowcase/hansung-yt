function build(root, p, beats, tl, H){
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'stretch';

  var isMeat = (p.isMeat !== false);
  var leftHero = isMeat ? (p.left.src || 'p100_1.png') : (p.left.src || p.heroImg || 'ep_still.jpg');
  var rightHero = isMeat ? (p.right.src || 'p100_0.png') : (p.right.src || p.heroImg || 'ep_still.jpg');
  var leftSpec = p.left.spec || (isMeat ? '일반 단창 · 내치형 · 기본 등기구' : '일반 단창 · 내치형 · 상단 기본등');
  var rightSpec = p.right.spec || (isMeat ? '2겹 열선유리 · 외치형 · 고연색 LED' : '2겹 페어유리 · 외치형 · 단별 전용 LED');

  function makeSide(k, v, tagTxt, tagCls, heroFile, specTxt){
    var c = H.add(b, 'div', 'col card');
    c.style.cssText = 'flex:1;justify-content:space-between;padding:20px 24px;gap:12px;position:relative;overflow:hidden';
    var badge = H.add(c, 'div', 'chip ' + tagCls, tagTxt);
    badge.style.cssText = 'font-size:28px;padding:8px 24px';

    var pWrap = H.add(c, 'div', '', null, 'cut');
    pWrap.style.cssText = 'position:relative;width:100%;height:310px;display:flex;align-items:center;justify-content:center';
    var sh = H.add(pWrap, 'div', 'contact-shadow');
    sh.style.cssText = 'bottom:6px;left:12%;width:76%;height:38px';
    var im = H.add(pWrap, 'img', '');
    im.src = 'assets/' + heroFile; H.preload(heroFile);
    var isPhoto = /\.(jpg|jpeg)$/i.test(heroFile);
    im.style.cssText = isPhoto
      ? 'width:88%;height:276px;object-fit:cover;border-radius:14px;border:2px solid #151515;filter:drop-shadow(8px 10px 0 rgba(0,0,0,0.22))'
      : 'max-width:92%;max-height:290px;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';

    var sp = H.add(c, 'div', '', specTxt);
    sp.style.cssText = 'font-size:23px;color:#3f5025;letter-spacing:-0.01em';

    H.block(c, {type:'count', el:k, from:0, to:v.value, suffix:v.unit});
  }

  makeSide('left', p.left, p.left.badge || '외형 동일 · 기본 사양 구성', 'cool', leftHero, leftSpec);

  /* 중앙: 4대 핵심 부품 실사 X-Ray 해부 그리드 */
  var m = H.add(b, 'div', 'col');
  m.style.cssText = 'flex:0 0 390px;gap:14px;justify-content:center';
  H.block(m, {type:'stamp', el:'why', text:p.why, size:72});

  var grid = H.add(m, 'div', 'card');
  grid.style.cssText = 'width:100%;padding:16px;display:grid;grid-template-columns:1fr 1fr;gap:12px';
  var parts = [
    {src:'macro_pair_glass.jpg', lbl:'단열·결로 차단'},
    {src:'macro_controller_off.jpg', lbl:'온도·제상 제어'},
    {src:'macro_radiator_coil.jpg', lbl:'내치·외치 기계'},
    {src: isMeat ? 'vault_hanwoo_macro.jpg' : (p.heroImg || 'macro_glass_shelf.jpg'), lbl:'단별 전용 LED'}
  ];
  parts.forEach(function(pt){
    H.preload(pt.src);
    var cell = H.add(grid, 'div', '');
    cell.style.cssText = 'position:relative;height:112px;border-radius:10px;overflow:hidden;border:2px solid #151515';
    var pim = H.add(cell, 'img', '');
    pim.src = 'assets/' + pt.src;
    pim.style.cssText = 'width:100%;height:100%;object-fit:cover';
    var cap = H.add(cell, 'div', '', pt.lbl);
    cap.style.cssText = 'position:absolute;inset:auto 0 0 0;background:#faf7f0;color:#151515;border-top:2px solid #151515;font-size:19px;padding:4px 6px;text-align:center';
  });

  makeSide('right', p.right, p.right.badge || '외형 동일 · 풀옵션 사양 구성', 'bad', rightHero, rightSpec);
}
