function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center';
  var v = p.variant;
  function g(n,s){ return '<g data-el="'+n+'" data-act="fade">'+s+'</g>'; }
  function tx(x,y,s,sz,c){ return '<text x="'+x+'" y="'+y+'" font-size="'+(sz||44)+'" fill="'+(c||'#151515')+'" text-anchor="middle">'+s+'</text>'; }
  function box(x,y,w,h,f,t,tc){ return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="10" fill="'+f+'" stroke="#151515" stroke-width="6"/>'+(t?tx(x+w/2,y+h/2+16,t,44,tc):''); }
  function dim(x1,y1,x2,y2){ var v=x1===x2; return '<path d="M'+x1+' '+y1+'L'+x2+' '+y2+(v?'M'+(x1-24)+' '+y1+'h48M'+(x2-24)+' '+y2+'h48':'M'+x1+' '+(y1-24)+'v48M'+x2+' '+(y2-24)+'v48')+'" stroke="#e8503a" stroke-width="10" fill="none"/>'; }
  var s = '<rect x="30" y="30" width="1000" height="600" fill="none" stroke="#8a7d66" stroke-width="20"/>';
  if(v==='storage'){
    s += g('case8',box(110,420,860,130,'#d9eef7','8자 큰 진열장'));
    var pile=''; for(var q=0;q<8;q++){ pile+=box(130+(q%4)*118, 180+Math.floor(q/4)*112, 104, 100, '#e8503a', '재고', '#fff'); }
    s += g('pile',pile);
    s += g('small',box(110,420,520,130,'#9fd0e6','진열장 4~6자')+'<rect x="630" y="414" width="348" height="144" fill="#faf7f0"/>');
    s += g('back',box(660,100,340,230,'#c9ced3')+tx(830,150,'뒤 냉장고')+box(690,180,130,110,'#e8503a','재고','#fff')+box(840,180,130,110,'#e8503a','재고','#fff'));
    s += g('move','<path class="flow" d="M780 480C800 420 810 380 810 320" stroke="#e8503a" stroke-width="18" fill="none"/>'+tx(370,110,'덩어리 재고 이동',50,'#e8503a'));
  }
  if(v==='wall_gap'){
    s += '<rect x="60" y="190" width="60" height="380" fill="#8a7d66"/><rect x="800" y="190" width="60" height="380" fill="#8a7d66"/>'+tx(90,170,'벽')+tx(830,170,'벽');
    s += g('gap',dim(120,260,800,260)+tx(460,235,'남은 자리',48,'#e8503a'));
    s += g('bar',box(120,360,760,140,'#d9eef7','기본 사이즈'));
    s += g('custom',tx(460,590,'안 들어감 → 주문제작',56,'#e8503a'));
  }
  if(v==='door'){
    s += g('wid',box(180,110,520,250,'#d9eef7','쇼케이스')+dim(180,400,700,400)+tx(440,455,'가로',46));
    s += g('depth',dim(760,110,760,360)+tx(890,250,'앞뒤 폭',48,'#e8503a'));
    s += '<path d="M30 630H300M640 630H1030" stroke="#151515" stroke-width="34"/>';
    s += g('door',dim(300,580,640,580)+tx(470,550,'출입문 폭',48,'#e8503a'));
    s += g('stuck','<path d="M300 630L640 520" stroke="#e8503a" stroke-width="16"/><circle cx="850" cy="530" r="70" fill="#e8503a"/><path d="M815 495l70 70M885 495l-70 70" stroke="#fff" stroke-width="16"/>');
  }
  if(v==='aisle'){
    s += box(120,360,760,170,'#d9eef7','쇼케이스')+tx(500,590,'손님 쪽',42);
    s += g('aisle',dim(940,40,940,360)+'<circle cx="440" cy="170" r="48" fill="#5b86a0" stroke="#151515" stroke-width="6"/><path d="M380 300c0-96 120-96 120 0z" fill="#5b86a0" stroke="#151515" stroke-width="6"/>'+tx(720,220,'뒤쪽 통로',54,'#e8503a'));
    s += g('drain','<circle cx="180" cy="200" r="56" fill="#c9ced3" stroke="#151515" stroke-width="7"/><path d="M145 185h70M140 205h80M150 225h60" stroke="#151515" stroke-width="7"/>'+tx(180,305,'배수구',44));
  }
  H.svg(b,1060,660,s);
  var c = H.add(b,'div','col labels'); H.labels(c,p.labels); b.firstChild.classList.add('shift');
}
