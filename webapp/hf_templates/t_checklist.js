function build(root, p, beats, tl, H){
  H.title(root, p);
  var b = H.add(root, 'div', 'body');
  var c = H.add(b, 'div', 'col card');
  c.style.cssText = 'flex:3;padding:24px 32px;gap:18px;align-items:stretch';

  var hdr = H.add(c, 'div', 'row');
  hdr.style.cssText = 'justify-content:space-between;border-bottom:1px solid rgba(21,21,21,0.28);padding-bottom:12px';
  H.add(hdr, 'div', '', '✔ 계약 · 시공 전 필수 점검 리스트').style.cssText = 'font-size:34px;color:#3f5025';
  H.add(hdr, 'div', 'hud-pill cyan', '현장 실측 체크').style.cssText = 'position:static;font-size:20px;padding:5px 16px';

  p.items.forEach(function(it, i){
    var e = H.add(c, 'div', 'item ghost', null, it.el, 'slide');
    e.style.background = '#faf7f0';
    H.add(e, 'div', 'mark', it.mark || String(i + 1));
    var t = H.add(e, 'div', '', H.nl(it.text));
    t.style.flex = '1'; t.style.textAlign = 'left';
    if(it.em) H.add(t, 'span', 'sub', it.em, it.el + '_em');
    H.add(e, 'div', '', H.icon('check', 76), it.el + '_ok', 'stamp');
  });

  if(p.side){
    var s = H.add(b, 'div', 'col');
    s.style.flex = '1.35';
    H.blocks(s, p.side);
  }
}
