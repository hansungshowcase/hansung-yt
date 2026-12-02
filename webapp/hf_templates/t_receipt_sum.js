function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'stretch';

  /* 좌측: 다크 슬레이트 데스크 위 실제 업소용 냉동장비 견적서(QUOTATION) 양식지 */
  var desk = H.stage(b, 1020, 668, 'vault_desk_slate.jpg');
  var sheet = H.add(desk, 'div', '');
  sheet.style.cssText = 'position:absolute;left:38px;top:24px;width:944px;height:620px;border-radius:10px;background:linear-gradient(180deg,#fcfbf7 0%,#f3efe4 100%);color:#151515;padding:24px 34px;display:flex;flex-direction:column;gap:12px;box-shadow:10px 10px 0 rgba(0,0,0,0.26);border:1px solid #151515';

  var hdr = H.add(sheet, 'div', '');
  hdr.style.cssText = 'display:flex;justify-content:space-between;align-items:flex-end;border-bottom:3px double #151515;padding-bottom:12px;margin-bottom:4px';
  H.add(hdr, 'div', '', '<div style="font-size:18px;color:#3f5025;letter-spacing:0.12em">COMMERCIAL EQUIPMENT QUOTATION</div><div style="font-size:42px;color:#151515">상 세 견 적 서</div>');
  var stampSeal = H.add(hdr, 'div', '', '부가세 · 설치조건 필독');
  stampSeal.style.cssText = 'font-size:22px;color:#e8503a;border:2px solid #e8503a;border-radius:6px;padding:5px 14px;background:rgba(250,247,240,0.7)';

  p.rows.forEach(function(r){
    var txt = String(r.text || '');
    var isPlus = txt.indexOf('+') === 0;
    var isTotal = txt.indexOf('=') === 0;
    var rowBg = isTotal ? '#1f3a4a' : (isPlus ? 'rgba(242,210,31,0.55)' : '#faf7f0');
    var rowFg = isTotal ? '#faf7f0' : (isPlus ? '#151515' : '#151515');
    var rowBd = isTotal ? '#151515' : (isPlus ? '#151515' : '#151515');
    var tagTxt = isTotal ? '최종 실지불액' : (isPlus ? '별도 청구 주의' : '기본 기계값');
    var tagBg = isTotal ? '#5b86a0' : (isPlus ? '#e8503a' : '#3f5025');

    var rowEl = H.add(sheet, 'div', 'ghost', null, r.el, 'slide');
    rowEl.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:13px 22px;border-radius:8px;background:'+rowBg+';color:'+rowFg+';border:1.5px solid '+rowBd+';font-size:38px';
    rowEl.innerHTML = '<span>' + H.nl(txt) + '</span>' +
      '<span style="font-size:21px;padding:5px 14px;border-radius:999px;background:'+tagBg+';color:#fff">' + tagTxt + '</span>';
  });

  /* 우측: 실제 매장 반입·설치 현장 실사(설치현장.mp4 스틸) + 총액 누적 비교 카드 */
  var rightCol = H.add(b, 'div', 'col');
  rightCol.style.cssText = 'flex:1;gap:16px;justify-content:space-between';

  var siteBox = H.stage(rightCol, 756, 330, 'macro_install_site.jpg');
  var siteCap = H.add(siteBox, 'div', 'hud-pill amber', '실제 현장 반입 · 안착 · 배관 시공 확인');
  siteCap.style.cssText = 'left:20px;bottom:14px;font-size:22px';

  var chartCard = H.add(rightCol, 'div', 'card');
  chartCard.style.cssText = 'width:100%;padding:18px 26px;display:flex;align-items:center;justify-content:space-around;gap:20px';
  chartCard.innerHTML =
    '<div style="text-align:center"><div style="font-size:23px;color:#3f5025;margin-bottom:8px">미끼 최저가 표시</div>' +
    '<div style="width:200px;height:78px;border-radius:10px;background:#e8e0cc;display:flex;align-items:center;justify-content:center;font-size:28px;color:#151515">기계 본체값만</div></div>' +
    '<div style="font-size:44px;color:#5b86a0">➔</div>' +
    '<div style="text-align:center"><div style="font-size:23px;color:#e8503a;margin-bottom:8px">실제 총 지불 금액</div>' +
    '<div style="width:240px;border-radius:10px;overflow:hidden;border:1.5px solid #151515">' +
    '<div style="background:#e8503a;color:#fff;font-size:21px;padding:7px">+ 부가세 · 운임 · 안착 · 배관</div>' +
    '<div style="background:#1f3a4a;color:#faf7f0;font-size:24px;padding:10px">기계 본체값</div></div></div>';

  var lblWrap = H.add(rightCol, 'div', 'row');
  H.blocks(lblWrap, p.labels);
}
