function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body');
  var wins = SCENE.real, uniq = [];
  wins.forEach(function(r){ if(uniq.indexOf(r.win.join())<0) uniq.push(r.win.join()); });
  if(p.under){
    b.style.alignItems='flex-end';
    p.under.forEach(function(list){ var c=H.add(b,'div','col'); c.style.justifyContent='flex-end'; c.style.gap='14px'; H.blocks(c,list); });
  } else {
    var sp = H.add(b,'div',''); sp.style.flex='0 0 '+(wins[0].win[0]+wins[0].win[2]-40)+'px';
    var c = H.add(b,'div','col'); c.style.gap='24px'; H.blocks(c,p.right); Array.prototype.forEach.call(c.children,function(e){ e.classList.add('ghost'); });
  }
}
