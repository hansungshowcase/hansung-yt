function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center';
  function side(k, v){
    var c = H.add(b,'div','col'); H.block(c,{type:'cut',el:'cut',height:390,src:v.src});
    H.block(c,{type:'count',el:k,from:0,to:v.value,suffix:v.unit});
  }
  side('left',p.left);
  var m = H.add(b,'div','col'); m.style.flex='0 0 300px'; H.block(m,{type:'stamp',el:'why',text:p.why,size:110});
  side('right',p.right);
}
