function build(root, p, beats, tl, H){
  var c = H.add(root, 'div', 'col'); c.style.gap = '34px';
  H.add(c, 'div', 'circle', p.num, 'num');
  var h = H.add(c, 'div', 'big', H.nl(p.title), 'title');
  h.style.fontSize = '84px';
  h.style.borderLeft = '6px solid #e8503a';
  H.add(c, 'div', '', "<svg width='960' height='24'><line x1='40' y1='12' x2='920' y2='12' stroke='#151515' stroke-width='4' stroke-linecap='round' opacity='0.85'/><circle cx='480' cy='12' r='6' fill='#f2d21f'/></svg>", 'line');
  var r = H.add(c, 'div', 'row');
  H.blocks(r, p.parts);
}
