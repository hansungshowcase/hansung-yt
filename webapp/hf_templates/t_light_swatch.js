function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body');
  function meat(fill, fat){ return '<path d="M60 190c-14-70 70-120 160-108s130 66 100 126-100 80-170 62-82-34-90-80z" fill="'+fill+'" stroke="#151515" stroke-width="6"/><path d="M120 150c50-34 110-14 150 18M130 215c46 22 90 14 120-14" fill="none" stroke="'+fat+'" stroke-width="18"/>'; }
  p.panels.forEach(function(q){
    var c = H.add(b,'div','col ghost',null,q.el);
    var s = '';
    if(q.mode==='shelf'){
      for(var i=0;i<3;i++){ var y=40+i*120; s+='<g data-el="shelf'+(i+1)+'" data-act="fade"><rect x="30" y="'+y+'" width="440" height="16" fill="#fff3a0" stroke="#151515" stroke-width="3"/><path d="M60 '+(y+16)+'L20 '+(y+100)+'H480L440 '+(y+16)+'z" fill="#fff3a0" opacity="0.45"/></g><rect x="30" y="'+(y+100)+'" width="440" height="12" fill="#151515"/><ellipse cx="150" cy="'+(y+74)+'" rx="80" ry="26" fill="#b8302a"/><ellipse cx="350" cy="'+(y+74)+'" rx="80" ry="26" fill="#b8302a"/>'; }
    } else if(q.mode==='white'){ s = '<rect width="500" height="400" fill="#eef3f6"/>'+meat('#c99a98','#ffffff')+'<rect width="500" height="400" fill="#fff" opacity="0.38"/>'; }
    else if(q.mode==='red'){ s = '<rect width="500" height="400" fill="#ffd3d6"/>'+meat('#d4122a','#ff9db0')+'<rect width="500" height="400" fill="#ff2050" opacity="0.18"/>'; }
    else { s = '<rect width="500" height="400" fill="#fff2de"/>'+meat('#b32b22','#fff8ee'); }
    H.svg(c,500,400,s); H.blocks(c,q.items);
  });
}
