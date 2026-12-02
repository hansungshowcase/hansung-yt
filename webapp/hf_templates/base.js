var H = (function(){
  var NS = 'http://www.w3.org/2000/svg';
  var tl = null, DUR = 0, preloads = [], suppressFloating = false, timeFns = [];

  function el(tag, cls, html, name, act){
    var e = document.createElement(tag);
    if(cls) e.className = cls;
    if(html!=null) e.innerHTML = html;
    if(name) e.setAttribute('data-el', name);
    if(act) e.setAttribute('data-act', act);
    return e;
  }
  function add(p, tag, cls, html, name, act){ var e = el(tag, cls, html, name, act); p.appendChild(e); return e; }
  function nl(s){ return String(s==null?'':s).replace(/\n/g,'<br>'); }

  /* 시드 고정 결정론적 난수 (멀티 워커 프레임 100% 일치) */
  function rng(seed){
    var a = (seed >>> 0) || 1;
    return function(){
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function clamp(v, a, b){ return v < a ? a : (v > b ? b : v); }
  function smooth(e0, e1, x){
    var t = clamp((x - e0) / Math.max(0.0001, e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  }
  function beatTime(beats, name, fallback){
    for(var i=0;i<(beats||[]).length;i++){
      if(beats[i].el===name) return beats[i].at;
    }
    return fallback==null ? 0 : fallback;
  }

  function preload(src){
    var im = new Image();
    im.src = src.indexOf('assets/')===0 ? src : ('assets/' + src);
    preloads.push(im);
    return im;
  }
  function bindTime(fn){ timeFns.push(fn); }
  function useOwnPhotos(){ suppressFloating = true; }

  /* 정밀 엔지니어링 스튜디오 벡터 HUD 아이콘 (얇은 메탈릭/시안 라인) */
  var ICONS = {
    phone:
      '<rect x="34" y="14" width="52" height="92" rx="10" fill="#faf7f0" stroke="#151515" stroke-width="4"/>' +
      '<rect x="40" y="24" width="40" height="66" rx="4" fill="#e8e0cc"/>' +
      '<circle cx="60" cy="98" r="3" fill="#151515"/>' +
      '<path d="M48 64c4 8 9 13 17 16l5-5 8 4-2 8c-2 3-5 4-9 3-14-4-23-13-27-27-1-4 0-7 3-9l8-2 4 8z" fill="#e8503a" stroke="#151515" stroke-width="3.5" stroke-linejoin="round"/>' +
      '<path d="M94 28c7 6 9 16 3 24M102 20c11 9 13 25 4 38" fill="none" stroke="#5b86a0" stroke-width="3.5" stroke-linecap="round"/>',
    calendar:
      '<rect x="18" y="24" width="84" height="78" rx="12" fill="#faf7f0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M18 36a12 12 0 0 1 12-12h60a12 12 0 0 1 12 12v14H18z" fill="#f2d21f" stroke="#151515" stroke-width="3.5" stroke-linejoin="round"/>' +
      '<line x1="38" y1="14" x2="38" y2="30" stroke="#151515" stroke-width="4" stroke-linecap="round"/>' +
      '<line x1="82" y1="14" x2="82" y2="30" stroke="#151515" stroke-width="4" stroke-linecap="round"/>' +
      '<g fill="#e8e0cc"><rect x="28" y="60" width="16" height="12" rx="3"/><rect x="52" y="60" width="16" height="12" rx="3"/><rect x="76" y="60" width="16" height="12" rx="3"/><rect x="28" y="80" width="16" height="12" rx="3"/><rect x="52" y="80" width="16" height="12" rx="3"/></g>' +
      '<circle cx="84" cy="86" r="10" fill="#e8503a" stroke="#151515" stroke-width="3.5"/><path d="M80 82l8 8M88 82l-8 8" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/>',
    lock:
      '<path d="M40 52V36c0-16 40-16 40 0v16" fill="none" stroke="#151515" stroke-width="6" stroke-linecap="round"/>' +
      '<rect x="26" y="50" width="68" height="54" rx="12" fill="#f2d21f" stroke="#151515" stroke-width="4"/>' +
      '<circle cx="60" cy="74" r="6" fill="#151515"/><path d="M57 78l-2 13h10l-2-13z" fill="#151515"/>',
    piggy:
      '<rect x="18" y="52" width="68" height="40" rx="8" fill="#6c877c" stroke="#151515" stroke-width="3.5"/>' +
      '<rect x="28" y="42" width="68" height="40" rx="8" fill="#faf7f0" stroke="#151515" stroke-width="3.5"/>' +
      '<circle cx="62" cy="62" r="12" fill="#f2d21f" stroke="#151515" stroke-width="3.5"/>' +
      '<text x="62" y="68" font-size="16" text-anchor="middle" fill="#151515">₩</text>' +
      '<circle cx="88" cy="28" r="14" fill="#faf7f0" stroke="#151515" stroke-width="3.5"/>' +
      '<path d="M88 20v15M82 29l6 7 6-7" fill="none" stroke="#e8503a" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
    shield:
      '<path d="M60 14l40 14v28c0 28-17 44-40 52-23-8-40-24-40-52V28z" fill="#6c877c" stroke="#151515" stroke-width="4"/>' +
      '<path d="M40 60l14 15 28-30" fill="none" stroke="#faf7f0" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>',
    moon:
      '<circle cx="56" cy="60" r="40" fill="#5b86a0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M66 30a26 26 0 1 0 20 44 21 21 0 0 1-20-44z" fill="#f2d21f" stroke="#151515" stroke-width="3.5" stroke-linejoin="round"/>' +
      '<rect x="64" y="76" width="44" height="24" rx="6" fill="#e8503a" stroke="#151515" stroke-width="3.5"/>' +
      '<text x="86" y="93" font-size="14" text-anchor="middle" fill="#fff">OFF</text>',
    face:
      '<circle cx="60" cy="60" r="42" fill="#e8503a" stroke="#151515" stroke-width="4"/>' +
      '<line x1="60" y1="34" x2="60" y2="66" stroke="#faf7f0" stroke-width="6" stroke-linecap="round"/>' +
      '<circle cx="60" cy="82" r="4" fill="#faf7f0"/>',
    plug:
      '<rect x="42" y="16" width="8" height="22" rx="3" fill="#e8e0cc" stroke="#151515" stroke-width="3"/>' +
      '<rect x="70" y="16" width="8" height="22" rx="3" fill="#e8e0cc" stroke="#151515" stroke-width="3"/>' +
      '<path d="M28 38h64v18c0 18-13 30-32 30S28 74 28 56z" fill="#faf7f0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M63 45l-10 16h10l-5 15 15-18H62z" fill="#f2d21f" stroke="#151515" stroke-width="2.5" stroke-linejoin="round"/>' +
      '<path d="M60 86v20" stroke="#151515" stroke-width="6" stroke-linecap="round"/>',
    drop:
      '<path d="M60 16c20 28 32 44 32 60a32 32 0 0 1-64 0c0-16 12-32 32-60z" fill="#5b86a0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M46 68c0 10 6 18 14 20" fill="none" stroke="#faf7f0" stroke-width="4" stroke-linecap="round"/>',
    sparkle:
      '<path d="M60 14l11 35 35 11-35 11-11 35-11-35-35-11 35-11z" fill="#f2d21f" stroke="#151515" stroke-width="4" stroke-linejoin="round"/>' +
      '<circle cx="60" cy="60" r="8" fill="#faf7f0" stroke="#151515" stroke-width="3"/>',
    meat:
      '<rect x="14" y="34" width="92" height="58" rx="12" fill="#faf7f0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M26 64c-3-18 16-28 38-26 22 2 34 14 28 30-5 14-25 19-44 15-14-2-20-9-22-19z" fill="#e8503a" stroke="#151515" stroke-width="3.5"/>' +
      '<path d="M34 56c12-8 30-5 42 4M40 70c12 5 24 3 34-4" fill="none" stroke="#faf7f0" stroke-width="3" stroke-linecap="round"/>',
    hand:
      '<rect x="16" y="38" width="88" height="54" rx="10" fill="#e8e0cc" stroke="#151515" stroke-width="4"/>' +
      '<rect x="24" y="46" width="48" height="38" rx="6" fill="#e8503a" stroke="#151515" stroke-width="3.5"/>' +
      '<rect x="76" y="48" width="20" height="24" rx="3" fill="#faf7f0" stroke="#151515" stroke-width="3.5"/>' +
      '<path d="M22 42l76 46M50 38l52 32" stroke="#faf7f0" stroke-width="2" opacity="0.55"/>',
    thumb:
      '<rect x="20" y="54" width="18" height="44" rx="5" fill="#5b86a0" stroke="#151515" stroke-width="3.5"/>' +
      '<path d="M38 56l18-34c9-2 14 8 9 23h22c9 0 11 12 3 16 7 3 5 14-3 16 5 4 2 14-8 14H52l-14-5z" fill="#faf7f0" stroke="#151515" stroke-width="3.5" stroke-linejoin="round"/>',
    truck:
      '<rect x="12" y="30" width="60" height="46" rx="6" fill="#5b86a0" stroke="#151515" stroke-width="4"/>' +
      '<path d="M72 44h22l12 16v16H72z" fill="#f2d21f" stroke="#151515" stroke-width="4" stroke-linejoin="round"/>' +
      '<circle cx="32" cy="82" r="10" fill="#faf7f0" stroke="#151515" stroke-width="4"/>' +
      '<circle cx="90" cy="82" r="10" fill="#faf7f0" stroke="#151515" stroke-width="4"/>',
    wrench:
      '<path d="M78 18a24 24 0 0 0-23 32L20 84a10 10 0 0 0 14 14l35-35a24 24 0 0 0 32-23l-14 12-13-4-4-13z" fill="#e8e0cc" stroke="#151515" stroke-width="4" stroke-linejoin="round"/>',
    check:
      '<circle cx="60" cy="60" r="44" fill="#6c877c" stroke="#151515" stroke-width="4"/>' +
      '<path d="M36 62l16 16 32-34" fill="none" stroke="#faf7f0" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
    cross:
      '<circle cx="60" cy="60" r="44" fill="#e8503a" stroke="#151515" stroke-width="4"/>' +
      '<path d="M40 40l40 40M80 40L40 80" stroke="#faf7f0" stroke-width="7" stroke-linecap="round"/>'
  };

  function icon(name, size){
    var sz = size || 136;
    return '<svg width="'+sz+'" height="'+sz+'" viewBox="0 0 120 120">'+(ICONS[name]||ICONS.check)+'</svg>';
  }

  /* 레거시 호환 보조 SVG 트레이 */
  function meatTray(x, y, scale, opts){
    opts = opts || {};
    var sc = scale || 1;
    var lean = opts.lean || '#e8503a';
    var fat = opts.fat || '#faf7f0';
    var tray = opts.tray || '#faf7f0';
    var s = '<g transform="translate('+x+' '+y+') scale('+sc+')">';
    s += '<rect x="0" y="18" width="148" height="62" rx="10" fill="'+tray+'" stroke="#151515" stroke-width="3.5"/>';
    s += '<path d="M18 48c-3-19 22-31 56-29 33 2 52 15 45 33-6 15-34 21-62 17-22-2-35-10-39-21z" fill="'+lean+'"/>';
    s += '<path d="M32 40c18-9 44-5 64 5M36 54c18 7 40 4 54-5" fill="none" stroke="'+fat+'" stroke-width="4" stroke-linecap="round"/>';
    s += '</g>';
    return s;
  }

  /* 실사 다큐멘터리 뷰포트 스테이지 & 3배율 광학 돋보기(Loupe) 콜아웃 */
  function stage(parent, w, h, bgPlate){
    var box = add(parent, 'div', 'stage-box');
    box.style.width = w + 'px';
    box.style.height = h + 'px';
    if(bgPlate){
      preload(bgPlate);
      var bg = add(box, 'img', 'plate-bg');
      bg.src = 'assets/' + bgPlate;
    }
    return box;
  }

  function loupe(stageBox, opts){
    /* opts: {el, src, tx, ty, lx, ly, size, zoom, ux, uy, label, tone} */
    var sz = opts.size || 236, r = sz / 2, zm = opts.zoom || 2.6;
    preload(opts.src);
    var wrap = add(stageBox, 'div', '', null, opts.el, opts.act || 'in');
    wrap.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    if(opts.el) wrap.classList.add('ghost');
    var col = {cyan:'#5b86a0', red:'#e8503a', green:'#6c877c', amber:'#d97706'}[opts.tone||'cyan'] || '#5b86a0';
    var mx = opts.tx + (opts.lx - opts.tx) * 0.42, my = opts.ly;
    var svgHtml =
      '<svg width="100%" height="100%" style="position:absolute;inset:0;overflow:visible">' +
      '<circle cx="'+opts.tx+'" cy="'+opts.ty+'" r="28" fill="none" stroke="#151515" stroke-width="3.5"/>' +
      '<circle cx="'+opts.tx+'" cy="'+opts.ty+'" r="24" fill="rgba(250,247,240,0.35)" stroke="'+col+'" stroke-width="2" stroke-dasharray="5 4"/>' +
      '<circle cx="'+opts.tx+'" cy="'+opts.ty+'" r="8" fill="'+col+'" stroke="#151515" stroke-width="2.5"/>' +
      '<polyline points="'+opts.tx+','+opts.ty+' '+mx+','+my+' '+opts.lx+','+opts.ly+'" fill="none" stroke="'+col+'" stroke-width="2.2" opacity="0.9"/>' +
      '</svg>';
    add(wrap, 'div', '', svgHtml);

    var lens = add(wrap, 'div', 'loupe');
    lens.style.cssText = 'left:'+(opts.lx - r)+'px;top:'+(opts.ly - r)+'px;width:'+sz+'px;height:'+sz+'px';
    var im = add(lens, 'img', '');
    im.src = 'assets/' + opts.src;
    var ux = opts.ux==null ? 0.5 : opts.ux, uy = opts.uy==null ? 0.5 : opts.uy;
    im.style.cssText = 'position:absolute;width:'+(sz*zm)+'px;height:'+(sz*zm)+'px;object-fit:cover;left:'+(r - sz*zm*ux)+'px;top:'+(r - sz*zm*uy)+'px';

    if(opts.label){
      var pill = add(wrap, 'div', 'hud-pill '+(opts.tone||'cyan'), nl(opts.label));
      var py = (opts.ly + r + 10 > stageBox.clientHeight - 44) ? (opts.ly - r - 46) : (opts.ly + r + 10);
      pill.style.cssText = 'left:'+opts.lx+'px;top:'+py+'px;transform:translateX(-50%)';
    }
    return wrap;
  }

  function stk(src){
    var g = el('div','stk'), inf = SCENE.info[src];
    var s = inf ? inf.stem : src.replace(/\.[^.]+$/, '');
    var im = add(g,'img','v0');
    im.src = 'assets/' + s + '_v0.png';
    preloads.push(im);
    return g;
  }

  function block(p, b){
    var t = b.type || 'chip', e;
    if(t==='row'){
      e = add(p,'div','row',null,b.el,b.act);
      (b.items||[]).forEach(function(x){ var k=block(e,x); if((b.items||[]).length>3) k.style.zoom=0.72; });
      if((b.items||[]).length>3) e.style.flexWrap='nowrap';
      return e;
    }
    if(t==='icon'){
      e = add(p,'div','ico ghost',null,b.el,b.act);
      add(e,'div','disc',icon(b.name,132));
      if(b.text) add(e,'div','lbl',nl(b.text));
      return e;
    }
    if(t==='photo' || (t==='cut' && b.src)){
      e = add(p,'div','inph',null,b.el,b.act);
      var hp = b.height||260, inf = SCENE.info[b.src] || {ar:1.3};
      e.style.height = hp+'px';
      e.style.width = Math.round(hp*inf.ar)+'px';
      var c0 = stk(b.src); e.appendChild(c0);
      (b.swap||[]).forEach(function(w){
        var n = stk(w.src); e.appendChild(n);
        tl.set(n,{opacity:0},0);
        tl.to(n,{opacity:1,duration:0.28},Math.min(w.t,DUR-0.2));
        tl.to(c0,{opacity:0,duration:0.28},Math.min(w.t,DUR-0.2));
        c0 = n;
      });
      return e;
    }
    if(t==='cut'){
      e = add(p,'div','',null,b.el,b.act);
      var im = add(e,'img','cut');
      im.src = 'assets/'+SCENE.cutout;
      preloads.push(im);
      var hh = b.height||480;
      im.style.height = hh+'px'; im.style.maxHeight = hh+'px';
      return e;
    }
    if(t==='count'){
      e = add(p,'div','card',null,b.el,'count');
      if(b.label) add(e,'div','mid',nl(b.label));
      var n = add(e,'div','num',(b.prefix||'')+'<span>'+b.from+'</span>'+(b.suffix||''));
      var s = n.querySelector('span');
      s.setAttribute('data-from',b.from); s.setAttribute('data-to',b.to);
      return e;
    }
    var cls = {big:'big',mid:'card mid',chip:'chip',head:'head',stamp:'stamp',bubble:'bubble'}[t] || 'chip';
    e = add(p,'div',cls+' '+(b.color||''),nl(b.text),b.el,b.act || (t==='stamp'?'stamp':null));
    if(b.size) e.style.fontSize = Math.min(b.size, 78)+'px';
    return e;
  }

  function blocks(p, list){ (list||[]).forEach(function(b){ block(p,b); }); }
  function title(root, props){ if(props.title) add(root,'div','title',nl(props.title),'title'); }
  function labels(p, list){ blocks(p, list); }
  function svg(p, w, h, inner){
    var d = add(p,'div','','<svg class="diagram" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'">'+inner+'</svg>');
    return d.firstChild;
  }

  function real(root){
    (SCENE.real||[]).forEach(function(r,i){
      var w = r.win;
      if(i && SCENE.real[0].win.join()===w.join()) return;
      var h = document.createElement('div'); h.className='hole';
      var f = document.createElement('div'); f.className='frame';
      h.style.cssText='left:'+w[0]+'px;top:'+w[1]+'px;width:'+w[2]+'px;height:'+w[3]+'px';
      f.style.cssText='left:'+(w[0]-10)+'px;top:'+(w[1]-10)+'px;width:'+(w[2]+20)+'px;height:'+(w[3]+20)+'px';
      var cam = document.getElementById('cam'); cam.appendChild(h); cam.appendChild(f);
    });
  }

  function ghost(e){ return e.classList.contains('ghost')?0.15:0; }
  function enter(e,t){
    if(e.ownerSVGElement){
      if(t>0.03){ tl.set(e,{opacity:0},0); tl.fromTo(e,{opacity:0.92},{opacity:1,duration:0.10,ease:'power2.out',immediateRender:false},t); }
      else { tl.set(e,{opacity:1},0); }
      return;
    }
    if(t>0.03){
      tl.set(e,{opacity:ghost(e)},0);
      tl.fromTo(e,{scale:0.965,y:6,opacity:0.92},{scale:1,y:0,opacity:1,duration:0.10,ease:'power2.out',immediateRender:false},t);
    } else {
      tl.set(e,{scale:1,y:0,opacity:1},0);
    }
  }
  function slide(e,t){
    if(t>0.03){
      tl.set(e,{opacity:ghost(e)},0);
      tl.fromTo(e,{x:ghost(e)?0:22,opacity:0.92},{x:0,opacity:1,duration:0.11,ease:'power2.out',immediateRender:false},t);
    } else {
      tl.set(e,{x:0,opacity:1},0);
    }
  }
  function stamp(e,t){
    if(t>0.03){
      tl.set(e,{opacity:0},0);
      tl.fromTo(e,{scale:1.14,opacity:0.95},{scale:1,opacity:1,duration:0.12,ease:'back.out(1.6)',immediateRender:false},t);
    } else {
      tl.set(e,{scale:1,opacity:1},0);
    }
  }
  function countUp(e,from,to,t){
    var o={v:from};
    tl.to(o,{v:to,duration:0.75,ease:'power2.out',onUpdate:function(){ e.textContent=Math.round(o.v); }},t);
    tl.fromTo(e.parentNode,{scale:1},{scale:1.06,duration:0.16,yoyo:true,repeat:1,transformOrigin:'50% 50%',immediateRender:false},t+0.75);
  }
  function draw(p,t){
    var L = p.getTotalLength ? p.getTotalLength() : 1000;
    p.style.strokeDasharray = L+' '+L;
    tl.fromTo(p,{strokeDashoffset:L,opacity:1},{strokeDashoffset:0,opacity:1,duration:0.38,ease:'power2.inOut',immediateRender:true},t);
  }
  function flow(p,t0,t1){
    p.style.strokeDasharray = '22 14';
    tl.fromTo(p,{strokeDashoffset:0},{strokeDashoffset:-Math.round((t1-t0)*125),duration:Math.max(0.1,t1-t0),ease:'none',immediateRender:false},t0);
  }
  function pulse(e,t){
    if(e.ownerSVGElement){ tl.to(e,{opacity:0.45,duration:0.18,yoyo:true,repeat:3},t); return; }
    tl.to(e,{scale:1.045,duration:0.20,yoyo:true,repeat:1,ease:'power2.out'},t);
  }
  function shake(e,t){ tl.to(e,{x:'+=10',duration:0.06,yoyo:true,repeat:5,ease:'none'},t); }

  function used(c){
    var g=parseFloat(getComputedStyle(c).rowGap)||0, h=0, wd=0, n=0, cr=c.getBoundingClientRect();
    Array.prototype.forEach.call(c.children,function(k){ var q=k.getBoundingClientRect(); h+=q.height; wd=Math.max(wd,q.width); n++; });
    var par=c.parentElement, ch=(par && par.classList.contains('body'))?par.clientHeight:cr.height;
    return {h:h+g*Math.max(0,n-1), w:wd, cw:cr.width, ch:ch};
  }
  function fit(grow){
    Array.prototype.forEach.call(document.querySelectorAll('#content .col'),function(c){
      if(!c.children.length || getComputedStyle(c).flexDirection!=='column') return;
      var z=1, i, u=used(c);
      function set(v){ z=v; Array.prototype.forEach.call(c.children,function(k){ k.style.zoom=v; }); u=used(c); }
      if(grow){ for(i=0;i<6 && u.h*1.08<u.ch*0.84 && u.w*1.08<u.cw-12;i++) set(z*1.06); }
      for(i=0;i<16 && u.h>u.ch-20;i++){ if(i===0) c.style.gap='12px'; set(z*0.95); }
    });
  }

  function photos(){
    var cam = document.getElementById('cam');
    if(SCENE.typo){
      var ty = el('img','typo'); ty.src='assets/typo.png'; preloads.push(ty);
      cam.insertBefore(ty, cam.firstChild);
    }
    if(suppressFloating) return;
    (SCENE.photos||[]).forEach(function(q){
      var inf = SCENE.info[q.src]; if(!inf) return;
      var big = q.big||q.dock, dock = q.dock, ar = inf.ar, h = big[2];
      var box = add(cam,'div','ph');
      box.style.cssText='left:'+(big[0]-h*ar/2)+'px;top:'+(big[1]-h/2)+'px;width:'+(h*ar)+'px;height:'+h+'px';
      var inner = add(box,'div','phin');
      var cur = stk(q.src); inner.appendChild(cur);
      var t = q.at||0;
      if(t>0.05){
        tl.set(box,{opacity:0},0);
        tl.fromTo(box,{opacity:0,scale:0.92,y:16},{opacity:1,scale:1,y:0,duration:0.35,ease:'power3.out',immediateRender:false},t);
      }
      (q.swap||[]).forEach(function(w){
        var n=stk(w.src); inner.appendChild(n);
        tl.set(n,{opacity:0},0);
        tl.to(n,{opacity:1,duration:0.28},w.at);
        tl.to(cur,{opacity:0,duration:0.28},w.at);
        cur=n;
      });
      if(q.big){
        var go = t + Math.max(1.2, q.hold||1.0);
        if(go > DUR-0.25) go = Math.max(0, DUR-0.25);
        if(dock){
          var targetH = Math.max(dock[2], 210);
          var safeY = Math.min(dock[1], 835 - targetH*0.5);
          tl.to(box,{x:dock[0]-big[0],y:safeY-big[1],scale:targetH/h,duration:0.48,ease:'power3.inOut'},go);
        } else {
          tl.to(box,{opacity:0,duration:0.3},go);
        }
      }
      if(q.circle){
        var d = add(cam,'div','pen',"<svg width='1920' height='1080'><path d='"+q.circle.d+"' fill='none' stroke='"+(q.circle.color==='yellow'?'#f2d21f':'#e8503a')+"' stroke-width='4' stroke-linecap='round' stroke-linejoin='round' opacity='0.85'/></svg>");
        var path = d.querySelector('path'); tl.set(d,{opacity:0},0); tl.set(d,{opacity:1},q.circle.at); draw(path,q.circle.at);
      }
    });
  }

  function run(scene, build){
    DUR = scene.dur; tl = gsap.timeline({paused:true});
    preloads = []; suppressFloating = false; timeFns = [];
    var root = document.getElementById('content');
    if(scene.typo){ root.style.top='335px'; root.style.height='525px'; }
    build(root, scene.props, scene.beats, tl, H);
    if(scene.real) real(root);
    fit(!!scene.grow);
    photos();

    var seen = [];
    scene.beats.forEach(function(b){
      var list = document.querySelectorAll('[data-el="'+b.el+'"]');
      for(var i=0;i<list.length;i++){
        var e = list[i], first = seen.indexOf(e)<0, act = b.act || (first ? (e.getAttribute('data-act')||'in') : 'hl'), t = Math.max(0,b.at);
        if(first){
          seen.push(e);
          if(e.ownerSVGElement && (act==='in'||act==='fade'||act==='stamp'||act==='hl')) enter(e,t);
          else if(act==='stamp' && t>0.1) stamp(e,t);
          else if(act==='slide') slide(e,t);
          else if(act==='count'){ enter(e,t); var s=e.querySelector('span[data-to]'); if(s) countUp(s,+s.getAttribute('data-from'),+s.getAttribute('data-to'),t); }
          else if(act==='draw') draw(e,t);
          else enter(e,t);
        } else if(act==='off'){ tl.to(e,{opacity:0.20,duration:0.3},t); }
        else if(act==='shake'){ shake(e,t); }
        else pulse(e,t);
      }
    });

    var flows = document.querySelectorAll('.flow');
    for(var k=0;k<flows.length;k++){
      var g = flows[k].closest('[data-el]'), t0 = 0;
      if(g){ var n=g.getAttribute('data-el'); for(var j=0;j<scene.beats.length;j++){ if(scene.beats[j].el===n){ t0=scene.beats[j].at; break; } } }
      flow(flows[k], t0, DUR);
    }
    var sp = document.querySelectorAll('.spin');
    for(var m=0;m<sp.length;m++){
      var org = sp[m].getAttribute('data-origin');
      if(sp[m].ownerSVGElement){
        tl.fromTo(sp[m],{rotation:0,svgOrigin:org},{rotation:Math.round(DUR*320),duration:DUR,ease:'none'},0);
      } else {
        tl.fromTo(sp[m],{rotation:0,transformOrigin:org||'50% 50%'},{rotation:Math.round(DUR*360),duration:DUR,ease:'none'},0);
      }
    }
    var sh = document.querySelector('.shift');
    if(sh){
      var first=1e9;
      scene.beats.forEach(function(b){ var n=document.querySelector('.labels [data-el="'+b.el+'"]'); if(n) first=Math.min(first,b.at); });
      if(first<1e9 && first>0.4) tl.fromTo(sh,{x:210},{x:0,duration:0.16,ease:'power2.out',immediateRender:true},Math.max(0,first-0.06));
    }

    if(timeFns.length){
      var clock = {t:0};
      tl.to(clock,{t:DUR,duration:DUR,ease:'none',onUpdate:function(){
        for(var z=0;z<timeFns.length;z++) timeFns[z](clock.t);
      }},0);
      window.addEventListener('hf-seek', function(ev){
        var st = (ev && ev.detail && typeof ev.detail.time==='number') ? ev.detail.time : tl.time();
        for(var z=0;z<timeFns.length;z++) timeFns[z](st);
      });
    }

    if(!scene.real) tl.fromTo('#cam',{scale:1},{scale:1.020,duration:DUR,ease:'none'},0);
    if(!scene.real) tl.fromTo('#content',{scale:1.015},{scale:1,duration:0.10,ease:'power2.out',immediateRender:true},0);
    tl.fromTo('#flash',{opacity:0.08},{opacity:0,duration:0.08,immediateRender:true},0);
    tl.to({}, {duration:0.001}, Math.max(0,DUR-0.001));
    window.__timelines = window.__timelines || {}; window.__timelines[scene.id] = tl;

    /* HyperFrames 비동기 이미지 디코딩 보장 (프레임 0 캡처 전 100% 로드 완료) */
    var allImgs = Array.prototype.slice.call(document.querySelectorAll('img')).concat(preloads);
    window.__hf = window.__hf || {buildReady:{}};
    window.__hf.buildReady[scene.id] = Promise.all(allImgs.map(function(img){
      if(img.complete && img.naturalWidth>0) return Promise.resolve();
      if(img.decode) return img.decode().catch(function(){});
      return new Promise(function(res){ img.onload=res; img.onerror=res; });
    })).then(function(){
      tl.seek(0, false);
      for(var z=0;z<timeFns.length;z++) timeFns[z](0);
    });
    tl.seek(0, false);
  }

  return {
    NS:NS, el:el, add:add, nl:nl, rng:rng, clamp:clamp, smooth:smooth, beatTime:beatTime,
    preload:preload, bindTime:bindTime, useOwnPhotos:useOwnPhotos, stage:stage, loupe:loupe,
    icon:icon, meatTray:meatTray, block:block, blocks:blocks, labels:labels, title:title, svg:svg, run:run,
    enter:enter, countUp:countUp, draw:draw, stamp:stamp, flow:flow
  };
})();
