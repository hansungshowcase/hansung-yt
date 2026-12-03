function build(root, p, beats, tl, H){
  H.title(root, p);
  var b = H.add(root, 'div', 'body');
  b.style.marginBottom = '12px';
  b.style.alignItems = 'stretch';

  var isMeat = (p.isMeat !== false);
  var fallbackPhoto = p.heroImg || 'macro_glass_shelf.jpg';
  var iconPhotoMap = {
    meat: isMeat ? 'vault_hanwoo_macro.jpg' : fallbackPhoto,
    hand: isMeat ? 'real_pack_meat.jpg' : fallbackPhoto,
    plug: 'macro_plug_220v.jpg'
  };

  function makeSide(key, s, accentBorder, hdrBg){
    var c = H.add(b, 'div', 'col card ghost ' + (s.color || ''), null, key);
    c.style.cssText = 'justify-content:space-between;padding:22px 28px;gap:16px;border-top:4px solid ' + accentBorder;

    var hdr = H.add(c, 'div', '');
    hdr.style.cssText = 'width:100%;background:' + hdrBg + ';color:#faf7f0;border:1px solid ' + accentBorder + ';border-radius:14px;padding:13px 20px;font-size:52px;text-align:center';
    hdr.innerHTML = H.nl(s.head);

    var midWrap = H.add(c, 'div', '');
    midWrap.style.cssText = 'width:100%;height:268px;border-radius:14px;overflow:hidden;background:#f4efe2;border:2px solid #151515;display:flex;align-items:center;justify-content:center;position:relative';

    if(s.src){
      H.preload(s.src);
      var customIm = H.add(midWrap, 'img', '');
      customIm.src = 'assets/' + s.src;
      customIm.style.cssText = /\.png$/i.test(s.src)
        ? 'max-height:242px;max-width:92%;object-fit:contain;filter:drop-shadow(8px 10px 0 rgba(0,0,0,0.22))'
        : 'width:100%;height:100%;object-fit:cover';
    } else if(s.icon && iconPhotoMap[s.icon]){
      var pSrc = iconPhotoMap[s.icon]; H.preload(pSrc);
      var pim = H.add(midWrap, 'img', '');
      pim.src = 'assets/' + pSrc;
      pim.style.cssText = 'width:100%;height:100%;object-fit:cover';
    } else if(key === 'right' && (isMeat || String(s.head || '').indexOf('외치') >= 0) && !s.icon){
      H.preload('vault_outdoor_unit.png');
      var oim = H.add(midWrap, 'img', '');
      oim.src = 'assets/vault_outdoor_unit.png';
      oim.style.cssText = 'height:236px;width:auto;object-fit:contain;filter:drop-shadow(10px 12px 0 rgba(0,0,0,0.22))';
    } else if(s.icon){
      H.add(midWrap, 'div', '', H.icon(s.icon, 160));
    } else {
      H.preload(fallbackPhoto);
      var fbIm = H.add(midWrap, 'img', '');
      fbIm.src = 'assets/' + fallbackPhoto;
      fbIm.style.cssText = /\.png$/i.test(fallbackPhoto)
        ? 'max-height:242px;max-width:92%;object-fit:contain;filter:drop-shadow(8px 10px 0 rgba(0,0,0,0.22))'
        : 'width:100%;height:100%;object-fit:cover';
    }

    var botWrap = H.add(c, 'div', 'col');
    botWrap.style.cssText = 'width:100%;flex:none;gap:12px';
    H.blocks(botWrap, s.items);
  }

  makeSide('left', p.left, '#5b86a0', '#1f3a4a');
  H.add(b, 'div', 'vs-badge', 'VS');
  makeSide('right', p.right, '#e8503a', '#e8503a');
}
