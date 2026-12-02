function build(root, p, beats, tl, H){
  H.title(root,p);
  var s = '', i;
  for(i=0;i<=24;i++){ var x=250+i*50; s+='<path d="M'+x+' 20V'+(i%3?44:62)+'" stroke="#151515" stroke-width="5"/>'; }
  s = '<g data-el="ruler"><rect x="230" y="14" width="1240" height="70" fill="#f2d21f" stroke="#151515" stroke-width="5"/>'+s+'</g>';
  p.bars.forEach(function(b,k){
    var y=112+k*100, w=b.mm*0.46;
    s+='<g data-el="'+b.el+'"><text x="200" y="'+(y+58)+'" font-size="58" text-anchor="end">'+b.label+'</text><rect x="250" y="'+y+'" width="'+w+'" height="80" rx="10" fill="'+['#5b86a0','#6c877c','#e8503a','#1f3a4a'][k]+'" stroke="#151515" stroke-width="5"/><text x="'+(270+w)+'" y="'+(y+60)+'" font-size="64">'+b.mm+'mm</text></g>';
  });
  var d = H.add(root,'div','row'); H.svg(d,1700,525,s);
  var r = H.add(root,'div','row'); H.blocks(r,p.notes);
}
