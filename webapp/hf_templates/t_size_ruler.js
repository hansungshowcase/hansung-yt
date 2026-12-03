function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var main = H.add(root, 'div', 'body'); main.style.alignItems = 'stretch';

  /* 좌측(1160px): 실제 강철 줄자 스케일 + 비례형 실물 쇼케이스 규격 비교 */
  var stg = H.stage(main, 1160, 560);
  stg.style.padding = '20px 28px';

  var rulerSvg = '<svg width="1104" height="74" viewBox="0 0 1104 74" data-el="ruler">';
  rulerSvg += '<rect x="0" y="8" width="1104" height="56" rx="10" fill="#faf7f0" stroke="#151515" stroke-width="2"/>';
  rulerSvg += '<rect x="0" y="8" width="154" height="56" rx="10" fill="#f2d21f"/>';
  rulerSvg += '<text x="77" y="45" font-size="26" fill="#151515" text-anchor="middle">1자 = 300mm</text>';
  for(var i=0; i<=32; i++){
    var rx = 178 + i * 28.2, maj = (i % 4 === 0);
    rulerSvg += '<line x1="'+rx+'" y1="10" x2="'+rx+'" y2="'+(maj?36:(i%2===0?26:20))+'" stroke="'+(maj?'#e8503a':'#151515')+'" stroke-width="'+(maj?2.8:1.5)+'"/>';
    if(maj && i > 0){
      rulerSvg += '<text x="'+rx+'" y="56" font-size="18" fill="#151515" text-anchor="middle">'+(i/4*300)+'</text>';
    }
  }
  rulerSvg += '</svg>';
  H.add(stg, 'div', '', rulerSvg);

  var isMeat = (p.isMeat !== false);
  var caseSrc = isMeat ? 'p94_0.png' : (p.heroImg || 'ep_still.jpg');
  H.preload(caseSrc);
  var guides = ['소형·보조 진열', '중소형 실속 규격', '가장 많이 쓰는 표준 주력', '대형 매장 와이드'];
  var tones = ['cyan', 'cyan', 'amber', 'green'];
  p.bars.forEach(function(bar, k){
    var row = H.add(stg, 'div', 'ghost', null, bar.el);
    var topY = 104 + k * 110;
    var barW = Math.round(bar.mm * 0.245);
    row.style.cssText = 'position:absolute;left:28px;top:'+topY+'px;width:1104px;height:96px;display:flex;align-items:center;gap:18px';

    var tag = H.add(row, 'div', 'card ' + (k===2 ? 'yellow' : 'navy'), bar.label);
    tag.style.cssText = 'width:136px;padding:12px 10px;font-size:38px;flex:none';

    /* 실제 쇼케이스 실사(p94_0.png)를 규격 폭(1200~2400mm)에 정확히 비례시켜 배치 */
    var caseWrap = H.add(row, 'div', '');
    caseWrap.style.cssText = 'position:relative;width:'+barW+'px;height:86px;border-radius:10px;background:#f4efe2;border:1.5px solid '+(k===2?'#e8503a':'#151515')+';overflow:hidden;flex:none;box-shadow:8px 8px 0 rgba(0,0,0,0.26)';
    var cim = H.add(caseWrap, 'img', '');
    cim.src = 'assets/' + caseSrc;
    cim.style.cssText = isMeat ? 'width:100%;height:100%;object-fit:fill;opacity:0.94' : 'width:100%;height:100%;object-fit:cover;opacity:0.94';

    var mmTxt = H.add(row, 'div', '', bar.mm + ' mm');
    mmTxt.style.cssText = 'font-size:40px;color:'+(k===2?'#e8503a':'#1f3a4a')+';white-space:nowrap';

    var gPill = H.add(row, 'div', 'hud-pill ' + tones[k%4], guides[k] || '표준 규격');
    gPill.style.cssText = 'position:static;font-size:21px;padding:7px 18px';
  });

  /* 우측(620px): 실제 공장 강철 줄자 가로·세로 실측 클로즈업 실사 */
  var rightCol = H.add(main, 'div', '');
  rightCol.style.cssText = 'flex:1;display:flex;flex-direction:column;align-items:center;justify-content:space-between;gap:14px;min-width:0';
  var rStage = H.stage(rightCol, 616, 428, 'macro_tape_width.jpg');
  H.loupe(rStage, {
    el:'ruler', src:'macro_tape_height.jpg',
    tx:220, ty:285, lx:465, ly:165, size:206, zoom:1.5, ux:0.55, uy:0.50,
    label:'가로·세로 외경 줄자 실측', tone:'amber'
  });
  var cap = H.add(rStage, 'div', 'hud-pill cyan', '실제 강철 줄자 외경 측정 기준 (1자 = 30cm)');
  cap.style.cssText = 'left:50%;bottom:14px;transform:translateX(-50%);font-size:21px';

  var noteRow = H.add(rightCol, 'div', 'row');
  noteRow.style.cssText = 'width:100%;flex-wrap:nowrap;gap:12px';
  H.blocks(noteRow, p.notes);
  Array.prototype.forEach.call(noteRow.children, function(el){ el.style.fontSize = '30px'; el.style.padding = '10px 20px'; });
}
