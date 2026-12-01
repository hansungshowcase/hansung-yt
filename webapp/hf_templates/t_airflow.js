function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center';
  var v = p.variant, W=1060, Ht=660;
  function g(n,s){ return '<g data-el="'+n+'" data-act="fade">'+s+'</g>'; }
  function arrow(d,c){ return '<path class="flow" d="'+d+'" stroke="'+c+'" stroke-width="18" fill="none" stroke-linecap="round" marker-end="url(#m'+(c==='#e8503a'?'h':'c')+')"/>'; }
  function tx(x,y,s,sz,c){ return '<text x="'+x+'" y="'+y+'" font-size="'+(sz||44)+'" fill="'+(c||'#151515')+'" text-anchor="middle">'+s+'</text>'; }
  var defs = '<defs><marker id="mc" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0 0L4 2L0 4z" fill="#2f78b5"/></marker><marker id="mh" markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0 0L4 2L0 4z" fill="#e8503a"/></marker></defs>';
  function meat(x,y){ return '<g transform="translate('+x+' '+y+')"><ellipse cx="55" cy="40" rx="62" ry="34" fill="#c9402f" stroke="#151515" stroke-width="4"/><path d="M20 38c22-18 50-6 68 4" stroke="#fff" stroke-width="7" fill="none"/></g>'; }
  var s = defs;
  if(v.indexOf('cond')===0){
    s += '<rect x="40" y="590" width="980" height="14" fill="#151515"/><rect x="640" y="90" width="34" height="500" fill="#8a7d66"/>'+tx(300,70,'가게 안')+tx(860,70,'건물 밖');
    s += g('case','<rect x="110" y="190" width="440" height="270" rx="18" fill="#d9eef7" stroke="#151515" stroke-width="7"/>'+meat(160,350)+meat(340,350)+tx(330,260,'쇼케이스',48));
    var unit = function(x,y){ return '<rect x="'+x+'" y="'+y+'" width="300" height="120" rx="12" fill="#6c877c" stroke="#151515" stroke-width="7"/>'+tx(x+150,y+78,'냉각 기계',44,'#fff'); };
    if(v==='cond_define'){ s += g('inner',unit(180,465)); s += g('outer',unit(710,465)+'<path class="flow" d="M550 330H700V460" stroke="#1f3a4a" stroke-width="12" fill="none"/>'+tx(770,300,'배관',40)); }
    if(v==='cond_in'){ s += unit(180,465); s += g('plug','<path d="M560 520h70v-60" stroke="#151515" stroke-width="12" fill="none"/><rect x="590" y="400" width="50" height="62" rx="8" fill="#f2d21f" stroke="#151515" stroke-width="5"/>');
      s += g('cold',arrow('M180 292H470','#2f78b5')+arrow('M470 322H180','#2f78b5')); s += g('heat',arrow('M170 520C60 520 60 430 70 300','#e8503a')+arrow('M500 560C590 560 590 470 600 360','#e8503a')+tx(330,150,'열은 밖으로',46,'#e8503a')); }
    if(v==='cond_out'){ s += g('outer',unit(710,465)+'<path class="flow" d="M550 330H700V460" stroke="#1f3a4a" stroke-width="12" fill="none"/>'+arrow('M860 440V250','#e8503a'));
      s += g('cold','<rect x="60" y="110" width="560" height="470" fill="#5b86a0" opacity="0.28"/>'+tx(330,540,'조용 · 시원',68,'#1f3a4a')); }
  } else {
    var open = v==='open';
    s += '<path d="M150 90H900V570H150z" fill="#d9eef7" stroke="none"/><path d="M900 90V570H150" stroke="#151515" stroke-width="14" fill="none"/><path d="M150 90H900" stroke="#151515" stroke-width="14" fill="none"/>';
    s += '<rect x="150" y="570" width="750" height="64" fill="#6c877c" stroke="#151515" stroke-width="6"/>';
    s += '<rect x="170" y="440" width="710" height="14" fill="#151515"/><rect x="330" y="280" width="550" height="12" fill="#151515"/>'+meat(240,360)+meat(430,360)+meat(620,360)+meat(450,200)+meat(660,200);
    if(v==='open'){ s += g('open','<path d="M150 90V430" stroke="#e8503a" stroke-width="12" stroke-dasharray="30 22" fill="none"/>'+tx(300,150,'앞이 뚫림',46,'#e8503a'));
      s += g('hand','<path d="M30 330h170" stroke="#f4a97a" stroke-width="46" stroke-linecap="round"/>'+tx(78,415,'손님',40));
      s += g('leak',arrow('M780 150C520 150 300 200 40 200','#2f78b5')+arrow('M780 520C520 520 300 520 40 560','#2f78b5')); }
    if(v==='closed'){ s += g('glass','<path d="M150 90C110 250 110 420 150 570" stroke="#2f78b5" stroke-width="26" fill="none" opacity="0.75"/>'+tx(300,150,'유리로 막힘',46,'#1f3a4a'));
      s += g('loop',arrow('M800 140H250C180 200 180 460 250 520','#2f78b5')+arrow('M300 530H790C850 480 850 320 840 240','#2f78b5')); }
    if(v==='direct'){ s += g('wall','<path d="M884 104V556H180" stroke="#2f78b5" stroke-width="30" fill="none"/>'+tx(660,150,'차가운 벽면',48,'#1f3a4a'));
      s += g('nowind','<g transform="translate(260 190)"><circle r="76" fill="#fff" stroke="#e8503a" stroke-width="14"/><path d="M-44 -14h60c26 0 22-30 2-24M-44 16h78c28 0 24 34 2 26" stroke="#2f78b5" stroke-width="9" fill="none"/><path d="M-54 -54L54 54" stroke="#e8503a" stroke-width="14"/></g>'+tx(260,320,'바람 X',40,'#e8503a'));
      s += g('moist',[470,600,730,830].map(function(x,i){return '<path transform="translate('+x+' '+(i%2?490:300)+')" d="M0 0c12 18 20 28 20 40a20 20 0 0 1-40 0c0-12 8-22 20-40z" fill="#2f78b5"/>';}).join('')); }
    if(v==='direct_frost'){ var fr=''; for(var i=0;i<22;i++){ var x= i<11? 862 : 190+(i-11)*66, y = i<11? 120+i*40 : 540; fr+='<g transform="translate('+x+' '+y+')"><path d="M-26 0H26M-13 -22L13 22M13 -22L-13 22" stroke="#fff" stroke-width="9"/><circle r="9" fill="#bfe3f5"/></g>'; }
      s += g('frost','<path d="M884 104V556H180" stroke="#bfe3f5" stroke-width="52" fill="none"/>'+fr+tx(660,150,'벽에 성에',52,'#1f3a4a')); }
    if(v==='fan'){ s += g('fan','<g transform="translate(790 150)"><circle r="56" fill="#fff" stroke="#151515" stroke-width="7"/><g class="spin" data-origin="0 0"><path d="M0 0C-8-44 30-44 12-6zM0 0C42 14 22 46-6 12zM0 0C-34 30-50-8-12-8z" fill="#1f3a4a"/></g></g>');
      s += g('wind',arrow('M710 150H260C190 200 190 330 260 340H780','#2f78b5')+arrow('M720 500H240','#2f78b5'));
      s += g('melt',tx(460,150,'성에 자동으로 녹음',46,'#1f3a4a')); }
  }
  H.svg(b,W,Ht,s);
  var c = H.add(b,'div','col labels'); H.labels(c,p.labels); b.firstChild.classList.add('shift');
}
