function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body');
  var c = H.add(b,'div','col'); c.style.flex='3';
  p.items.forEach(function(it,i){
    var e = H.add(c,'div','item ghost',null,it.el,'slide');
    H.add(e,'div','mark',it.mark||String(i+1));
    var t = H.add(e,'div','',H.nl(it.text)); t.style.flex='1';
    if(it.em) H.add(t,'span','sub',it.em,it.el+'_em');
    H.add(e,'div','',H.icon('check',100),it.el+'_ok','stamp');
  });
  if(p.side){ var s = H.add(b,'div','col'); s.style.flex='1.3'; H.blocks(s,p.side); }
}
