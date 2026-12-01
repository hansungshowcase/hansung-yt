function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body');
  var l = H.add(b,'div','col'); H.blocks(l,p.left);
  if(p.right){ var r = H.add(b,'div','col'); H.blocks(r,p.right); }
  Array.prototype.forEach.call(b.querySelectorAll('.col > *'),function(e){ if(!e.classList.contains('stamp') && !e.classList.contains('row')) e.classList.add('ghost'); });
}
