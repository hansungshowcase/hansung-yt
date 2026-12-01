function build(root, p, beats, tl, H){
  var c = H.add(root,'div','col'); c.style.gap='42px';
  H.add(c,'div','circle',p.num,'num');
  var h = H.add(c,'div','big',H.nl(p.title),'title'); h.style.fontSize='100px';
  H.add(c,'div','',"<svg width='1100' height='36'><path d='M10 22C300 6 760 34 1090 12' stroke='#e8503a' stroke-width='18' fill='none' stroke-linecap='round'/></svg>",'line');
  var r = H.add(c,'div','row'); H.blocks(r, p.parts);
}
