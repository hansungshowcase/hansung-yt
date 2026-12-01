function build(root, p, beats, tl, H){
  H.title(root,p);
  var b = H.add(root,'div','body'); b.style.alignItems='center'; b.style.justifyContent='center';
  var marks = ['①','②','③','④'];
  for(var i=0;i<p.count;i++){
    var c = H.add(b,'div','card navy ghost',null,'c'+(i+1));
    c.style.cssText='width:390px;height:500px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:30px';
    H.add(c,'div','',marks[i]).style.fontSize='150px'; H.add(c,'div','','?').style.cssText='font-size:170px;color:#f2d21f';
  }
  var r = H.add(root,'div','row'); H.block(r,{type:'head',el:'start',text:p.start});
}
