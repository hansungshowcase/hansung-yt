function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center';
  var paper = H.add(b,'div','card'); paper.style.cssText='width:940px;display:flex;flex-direction:column;gap:12px;padding:18px 44px';
  H.add(paper,'div','mid','견 적 서').style.borderBottom='6px dashed #151515';
  p.rows.forEach(function(r){ var e=H.add(paper,'div','item ghost '+(r.color||''),'<span>'+H.nl(r.text)+'</span>',r.el,'slide'); e.style.fontSize='46px'; e.style.padding='9px 30px'; });
  var c = H.add(b,'div','col'); H.blocks(c,p.labels);
}
