function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.marginBottom='22px';
  [['left',p.left],['right',p.right]].forEach(function(x){
    var s = x[1], c = H.add(b,'div','col card ghost '+(s.color||''),null,x[0]);
    H.add(c,'div','',H.nl(s.head)).style.fontSize='84px';
    if(s.icon) H.add(c,'div','',H.icon(s.icon,s.src?120:230));
    if(s.src) H.block(c,{type:'photo',src:s.src,height:240});
    H.blocks(c,s.items);
  });
}
