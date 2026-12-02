function build(root, p, beats, tl, H){
  var band = H.add(root,'div','col card'); band.style.cssText='position:absolute;left:0;top:668px;width:1800px;height:172px;flex-direction:row;justify-content:center;gap:34px;padding:10px';
  H.blocks(band,p.band); Array.prototype.forEach.call(band.children,function(e){ e.style.whiteSpace='nowrap'; e.style.fontSize='50px'; e.classList.add('ghost'); });
}
