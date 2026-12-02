function build(root, p, beats, tl, H){
  var top = H.add(root, 'div', 'row'); top.style.flexWrap = 'nowrap';
  p.cards.forEach(function(t, i){
    var on = (i + 1) === p.focus;
    var e = H.add(top, 'div', 'card ghost ' + (on ? 'cool' : ''), null, 'tab' + (i + 1));
    e.style.cssText = 'flex:1;font-size:38px;padding:15px 12px;position:relative' + (on ? ';border:2px solid #151515;box-shadow:8px 8px 0 rgba(0,0,0,0.26)' : ';opacity:0.68');
    H.add(e, 'div', '', t);
    var k = H.add(e, 'div', '', H.icon('check', 62), 'done' + (i + 1), 'stamp');
    k.style.cssText = 'position:absolute;right:-8px;top:-14px';
    if(i + 1 < p.focus) k.removeAttribute('data-el');
    if(i + 1 >= p.focus && !beats.some(function(b){ return b.el === 'done' + (i + 1); })) k.style.display = 'none';
  });

  var b = H.add(root, 'div', 'body'); b.style.marginBottom = '12px';
  var panel = H.add(b, 'div', 'col card', null, 'panel');
  panel.style.cssText = 'flex:3;align-items:stretch;gap:14px;padding:22px 30px';

  p.rows.forEach(function(r, idx){
    var prefix = '<span style="display:inline-flex;width:44px;height:44px;border-radius:50%;background:#faf7f0;border:1.5px solid #151515;color:#151515;align-items:center;justify-content:center;font-size:24px;margin-right:16px;flex:none">' + (idx + 1) + '</span>';
    var e = H.add(panel, 'div', 'item ghost ' + (r.color || ''), prefix + '<span style="text-align:left">' + H.nl(r.text) + '</span>', r.el, 'slide');
    e.style.fontSize = Math.min(r.size || 44, 48) + 'px';
  });

  if(p.side || SCENE.real){
    var s = H.add(b, 'div', 'col');
    s.style.flex = '1.5';
    if(SCENE.real){ s.style.flex = '0 0 700px'; s.style.justifyContent = 'flex-end'; }
    H.blocks(s, p.side);
  }
}
