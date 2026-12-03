function build(root, p, beats, tl, H){
  H.useOwnPhotos();
  H.title(root, p);
  var b = H.add(root, 'div', 'body'); b.style.alignItems = 'center'; b.style.justifyContent = 'center';
  var isMeat = (p.isMeat !== false);
  var marks = ['01', '02', '03', '04'];
  var hints = (p.hints && p.hints.length >= 4) ? p.hints : ['모양 · 동선 규격', '냉각 · 실외기 위치', '페어유리 · 전용 LED', '견적 총액 · A/S'];
  var photos = (p.photos && p.photos.length >= 4) ? p.photos : [isMeat ? 'p94_0.png' : (p.heroImg || 'ep_still.jpg'), 'macro_radiator_coil.jpg', 'macro_pair_glass.jpg', 'macro_install_site.jpg'];

  for(var i=0; i<p.count; i++){
    var c = H.add(b, 'div', 'card navy ghost', null, 'c' + (i + 1));
    c.style.cssText = 'width:420px;height:515px;display:flex;flex-direction:column;align-items:center;justify-content:space-between;padding:22px 20px;overflow:hidden;position:relative';

    var topRow = H.add(c, 'div', '');
    topRow.style.cssText = 'width:100%;display:flex;justify-content:space-between;align-items:center';
    H.add(topRow, 'div', '', '<span style="font-size:22px;color:#f2d21f;letter-spacing:0.1em">CHECKPOINT</span>');
    H.add(topRow, 'div', '', '<span style="font-size:52px;color:#faf7f0">' + marks[i] + '</span>');

    var imgBox = H.add(c, 'div', '');
    imgBox.style.cssText = 'width:100%;height:285px;border-radius:14px;overflow:hidden;background:#f4efe2;border:2px solid #151515;display:flex;align-items:center;justify-content:center';
    var src = photos[i % 4]; H.preload(src);
    var im = H.add(imgBox, 'img', '');
    im.src = 'assets/' + src;
    im.style.cssText = i === 0
      ? 'width:94%;height:90%;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))'
      : 'width:100%;height:100%;object-fit:cover';

    var qRow = H.add(c, 'div', 'hud-pill cyan', hints[i] || ('핵심 기준 ' + (i + 1)));
    qRow.style.cssText = 'position:static;width:100%;text-align:center;font-size:32px;padding:11px 16px';
  }
  var r = H.add(root, 'div', 'row');
  H.block(r, {type:'head', el:'start', text:p.start});
}
