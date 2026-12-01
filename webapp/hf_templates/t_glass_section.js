function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center';
  var pair = p.variant==='pair';
  function g(n,s){ return '<g data-el="'+n+'" data-act="fade">'+s+'</g>'; }
  function tx(x,y,s,sz,c){ return '<text x="'+x+'" y="'+y+'" font-size="'+(sz||46)+'" fill="'+(c||'#151515')+'" text-anchor="middle">'+s+'</text>'; }
  var s = '<rect x="40" y="40" width="430" height="580" fill="#d9eef7"/><rect x="560" y="40" width="460" height="580" fill="#fde4cf"/>'+tx(190,100,'차가운 안')+tx(850,100,'습한 바깥');
  function drops(){ var d=''; for(var i=0;i<18;i++){ var x=(pair?640:590)+(i%3)*34, y=140+i*26; d+='<path transform="translate('+x+' '+y+')" d="M0 0c9 14 16 22 16 31a16 16 0 0 1-32 0c0-9 7-17 16-31z" fill="#2f78b5"/>'; } return d; }
  var meat = '<ellipse cx="220" cy="460" rx="120" ry="70" fill="#c9402f" stroke="#151515" stroke-width="5"/><path d="M150 450c40-32 100-16 140 8" stroke="#fff" stroke-width="12" fill="none"/>';
  s += meat;
  if(!pair){
    s += g('one','<rect x="490" y="130" width="40" height="460" fill="#a8d8ea" stroke="#151515" stroke-width="6"/>'+tx(510,640,'유리 1겹'));
    s += g('humid','<path class="flow" d="M920 220H600M920 340H600M920 460H600" stroke="#e8503a" stroke-width="14" fill="none"/>'+tx(850,180,'장마철 습기',44,'#e8503a'));
    s += g('dew',drops()+'<rect x="530" y="130" width="130" height="460" fill="#fff" opacity="0.6"/>');
    s += g('hide','<rect x="60" y="360" width="330" height="200" fill="#fff" opacity="0.82"/>'+tx(225,475,'안 보임',60,'#e8503a'));
  } else {
    s += g('dew',drops());
    s += g('two','<rect x="450" y="130" width="34" height="460" fill="#a8d8ea" stroke="#151515" stroke-width="6"/><rect x="550" y="130" width="34" height="460" fill="#a8d8ea" stroke="#151515" stroke-width="6"/>'+tx(515,640,'2겹 + 공기층'));
    var h=''; for(var j=0;j<9;j++){ h+='<path class="flow" d="M552 '+(160+j*50)+'H590" stroke="#e8503a" stroke-width="12"/>'; }
    s += g('heat','<rect x="586" y="130" width="14" height="460" fill="#e8503a"/>'+h+tx(780,600,'열선 ON',54,'#e8503a'));
    s += g('clear','<rect x="602" y="130" width="140" height="440" fill="#fde4cf"/>'+tx(820,350,'습기 제거',60,'#1f3a4a'));
  }
  H.svg(b,1060,660,s);
  var c = H.add(b,'div','col labels'); H.labels(c,p.labels); b.firstChild.classList.add('shift');
}
