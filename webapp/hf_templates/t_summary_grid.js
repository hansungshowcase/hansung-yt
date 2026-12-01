function build(root, p, beats, tl, H){
  var top = H.add(root,'div','row'); top.style.flexWrap='nowrap';
  p.cards.forEach(function(t,i){
    var on = (i+1)===p.focus, e = H.add(top,'div','card ghost '+(on?'yellow':''),null,'tab'+(i+1));
    e.style.cssText='flex:1;font-size:48px;padding:18px 10px;position:relative'+(on?'':';opacity:.82');
    H.add(e,'div','',t);
    var k = H.add(e,'div','',H.icon('check',76),'done'+(i+1),'stamp'); k.style.cssText='position:absolute;right:-10px;top:-18px';
    if(i+1<p.focus) k.removeAttribute('data-el'); if(i+1>=p.focus && !beats.some(function(b){return b.el==='done'+(i+1);})) k.style.display='none';
  });
  var b = H.add(root,'div','body'); b.style.marginBottom='22px';
  var panel = H.add(b,'div','col card',null,'panel'); panel.style.cssText='flex:3;align-items:stretch;gap:18px';
  p.rows.forEach(function(r){ var e=H.add(panel,'div','item ghost '+(r.color||''),'<span>'+H.nl(r.text)+'</span>',r.el,'slide'); e.style.fontSize=(r.size||54)+'px'; });
  if(p.side || SCENE.real){ var s = H.add(b,'div','col'); s.style.flex='1.5'; if(SCENE.real){ s.style.flex='0 0 700px'; s.style.justifyContent='flex-end'; } H.blocks(s,p.side); }
}
