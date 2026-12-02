var H = (function(){
  var NS = 'http://www.w3.org/2000/svg';
  var tl = null, DUR = 0;
  function el(tag, cls, html, name, act){
    var e = document.createElement(tag); if(cls) e.className = cls; if(html!=null) e.innerHTML = html;
    if(name) e.setAttribute('data-el', name); if(act) e.setAttribute('data-act', act); return e;
  }
  function add(p, tag, cls, html, name, act){ var e = el(tag, cls, html, name, act); p.appendChild(e); return e; }
  function nl(s){ return String(s==null?'':s).replace(/\n/g,'<br>'); }
  var ICONS = {
    phone:'<path d="M28 18l16-4 12 24-10 9c6 13 14 21 27 27l9-10 24 12-4 16c-2 6-8 9-14 8C48 94 26 72 20 32c-1-6 2-12 8-14z" fill="#1f3a4a"/>',
    calendar:'<rect x="16" y="24" width="88" height="80" rx="8" fill="#fff" stroke="#151515" stroke-width="6"/><rect x="16" y="24" width="88" height="24" fill="#e8503a"/><path d="M36 14v22M84 14v22" stroke="#151515" stroke-width="8"/><path d="M32 64h14M54 64h14M76 64h14M32 84h14M54 84h14M76 84h14" stroke="#151515" stroke-width="9"/>',
    lock:'<rect x="26" y="52" width="68" height="54" rx="8" fill="#f2d21f" stroke="#151515" stroke-width="6"/><path d="M40 52V38c0-28 40-28 40 0v14" fill="none" stroke="#151515" stroke-width="9"/><circle cx="60" cy="78" r="9" fill="#151515"/>',
    piggy:'<ellipse cx="58" cy="66" rx="42" ry="30" fill="#e8503a"/><circle cx="94" cy="58" r="16" fill="#e8503a"/><path d="M34 90v18M78 90v18" stroke="#e8503a" stroke-width="12"/><path d="M42 44h30" stroke="#151515" stroke-width="7"/><circle cx="60" cy="22" r="13" fill="#f2d21f" stroke="#151515" stroke-width="4"/>',
    shield:'<path d="M60 10l42 16v32c0 28-18 44-42 54-24-10-42-26-42-54V26z" fill="#6c877c" stroke="#151515" stroke-width="5"/><path d="M40 60l15 16 27-32" fill="none" stroke="#fff" stroke-width="11"/>',
    moon:'<path d="M76 14a48 48 0 1 0 30 76A40 40 0 0 1 76 14z" fill="#f2d21f" stroke="#151515" stroke-width="5"/><circle cx="96" cy="30" r="6" fill="#e8503a"/><circle cx="102" cy="58" r="4" fill="#e8503a"/>',
    face:'<circle cx="60" cy="60" r="46" fill="#f2d21f" stroke="#151515" stroke-width="6"/><circle cx="43" cy="50" r="6"/><circle cx="77" cy="50" r="6"/><path d="M38 86c12-18 32-18 44 0" fill="none" stroke="#151515" stroke-width="7"/>',
    plug:'<path d="M42 12v28M78 12v28" stroke="#151515" stroke-width="11"/><path d="M28 40h64v18c0 20-14 30-32 30S28 78 28 58z" fill="#5b86a0" stroke="#151515" stroke-width="6"/><path d="M60 88v24" stroke="#151515" stroke-width="10"/>',
    drop:'<path d="M60 10c20 30 34 48 34 66a34 34 0 0 1-68 0c0-18 14-36 34-66z" fill="#5b86a0" stroke="#151515" stroke-width="5"/>',
    sparkle:'<path d="M60 8l12 40 40 12-40 12-12 40-12-40L8 60l40-12z" fill="#f2d21f" stroke="#151515" stroke-width="5"/>',
    meat:'<path d="M22 66c-6-26 22-46 48-42s38 24 28 46-30 30-48 24-24-12-28-28z" fill="#c9402f" stroke="#151515" stroke-width="5"/><path d="M40 52c14-12 32-6 40 4M46 76c12 6 24 4 30-6" fill="none" stroke="#fff" stroke-width="6"/>',
    hand:'<path d="M38 66V28c0-10 14-10 14 0v28-38c0-10 14-10 14 0v38-32c0-10 14-10 14 0v36-22c0-10 14-10 14 0v38c0 22-14 36-34 36-18 0-26-10-40-34-4-9 6-15 12-6z" fill="#f4c9a5" stroke="#151515" stroke-width="5"/>',
    thumb:'<path d="M20 54h18v52H20zM44 54l22-42c14 0 16 14 8 32h26c14 0 12 18 4 20 8 4 6 18-4 20 6 6 2 18-10 18H62l-18-8z" fill="#5b86a0" stroke="#151515" stroke-width="5"/>',
    truck:'<rect x="6" y="34" width="68" height="48" fill="#5b86a0" stroke="#151515" stroke-width="5"/><path d="M74 48h24l16 18v16H74z" fill="#f2d21f" stroke="#151515" stroke-width="5"/><circle cx="30" cy="88" r="12"/><circle cx="92" cy="88" r="12"/>',
    wrench:'<path d="M78 14a28 28 0 0 0-26 38L16 88a11 11 0 0 0 16 16l36-36a28 28 0 0 0 38-26l-18 16-18-4-4-18z" fill="#6c877c" stroke="#151515" stroke-width="5"/>',
    check:'<circle cx="60" cy="60" r="48" fill="#6c877c" stroke="#151515" stroke-width="5"/><path d="M34 62l18 18 34-38" fill="none" stroke="#fff" stroke-width="13"/>',
    cross:'<circle cx="60" cy="60" r="48" fill="#e8503a" stroke="#151515" stroke-width="5"/><path d="M38 38l44 44M82 38L38 82" stroke="#fff" stroke-width="13"/>'
  };
  function icon(name, size){ return '<svg width="'+(size||150)+'" height="'+(size||150)+'" viewBox="0 0 120 120">'+(ICONS[name]||ICONS.check)+'</svg>'; }
  function block(p, b){
    var t = b.type || 'chip', e;
    if(t==='row'){ e = add(p,'div','row',null,b.el,b.act); (b.items||[]).forEach(function(x){ var k=block(e,x); if((b.items||[]).length>3) k.style.zoom=0.62; }); if((b.items||[]).length>3){ e.style.flexWrap='nowrap'; } return e; }
    if(t==='icon'){ e = add(p,'div','ico ghost',null,b.el,b.act); add(e,'div','disc',icon(b.name,150)); if(b.text) add(e,'div','lbl',nl(b.text)); return e; }
    if(t==='photo' || (t==='cut' && b.src)){ e = add(p,'div','inph',null,b.el,b.act); var hp=b.height||240, inf=SCENE.info[b.src]; e.style.height=hp+'px'; e.style.width=Math.round(hp*inf.ar)+'px'; var c0=stk(b.src); e.appendChild(c0); (b.swap||[]).forEach(function(w){ var n=stk(w.src); e.appendChild(n); tl.set(n,{opacity:0},0); tl.set(n,{opacity:1},Math.min(w.t,DUR-0.2)); tl.set(c0,{opacity:0},Math.min(w.t,DUR-0.2)); c0=n; }); return e; }
    if(t==='cut'){ e = add(p,'div','',null,b.el,b.act); var im = add(e,'img','cut'); im.src = 'assets/'+SCENE.cutout; var hh=b.height||520; im.style.height=hh+'px'; im.style.maxHeight=hh+'px'; return e; }
    if(t==='count'){ e = add(p,'div','card',null,b.el,'count'); if(b.label) add(e,'div','mid',nl(b.label));
      var n = add(e,'div','num', (b.prefix||'')+'<span>'+b.from+'</span>'+(b.suffix||''));
      var s = n.querySelector('span'); s.setAttribute('data-from',b.from); s.setAttribute('data-to',b.to); return e; }
    var cls = {big:'big',mid:'card mid',chip:'chip',head:'head',stamp:'stamp',bubble:'bubble'}[t] || 'chip';
    e = add(p,'div', cls+' '+(b.color||''), nl(b.text), b.el, b.act || (t==='stamp'?'stamp':null)); if(b.size) e.style.fontSize=b.size+'px'; return e;
  }
  function blocks(p, list){ (list||[]).forEach(function(b){ block(p,b); }); }
  function title(root, props){ if(props.title) add(root,'div','title',nl(props.title),'title'); }
  function labels(p, list){ blocks(p, list); }
  function svg(p, w, h, inner){ var d = add(p,'div','', '<svg class="diagram" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'">'+inner+'</svg>'); return d.firstChild; }
  function real(root){
    (SCENE.real||[]).forEach(function(r,i){
      var w = r.win; if(i && SCENE.real[0].win.join()===w.join()) return;
      var h = document.createElement('div'); h.className='hole'; var f = document.createElement('div'); f.className='frame';
      h.style.cssText='left:'+w[0]+'px;top:'+w[1]+'px;width:'+w[2]+'px;height:'+w[3]+'px';
      f.style.cssText='left:'+(w[0]-14)+'px;top:'+(w[1]-14)+'px;width:'+(w[2]+28)+'px;height:'+(w[3]+28)+'px';
      var cam = document.getElementById('cam'); cam.appendChild(h); cam.appendChild(f);
    });
  }
  /* motion */
  function ghost(e){ return e.classList.contains('ghost')?0.28:0; }
  function enter(e,t){
    if(e.ownerSVGElement){ tl.fromTo(e,{opacity:t<=0.1?1:0},{opacity:1,duration:0.3,ease:'power2.out'},t); return; }
    var from = {scale:0.82,y:24,opacity:t<=0.1?1:ghost(e)};
    tl.fromTo(e,from,{scale:1,y:0,opacity:1,duration:0.3,ease:'back.out(1.6)',immediateRender:true},t);
  }
  function slide(e,t){ tl.fromTo(e,{x:ghost(e)?0:120,opacity:t<=0.1?1:ghost(e)},{x:0,opacity:1,duration:0.32,ease:'power3.out',immediateRender:true},t); }
  function stamp(e,t){ tl.fromTo(e,{scale:1.6,rotation:-8,opacity:t<=0.1?1:0},{scale:1,rotation:-4,opacity:1,duration:0.18,ease:'power4.in',immediateRender:true},t); }
  function countUp(e,from,to,t){
    var o={v:from}; tl.to(o,{v:to,duration:0.7,ease:'power2.out',onUpdate:function(){ e.textContent=Math.round(o.v); }},t);
    tl.fromTo(e.parentNode,{scale:1},{scale:1.12,duration:0.15,yoyo:true,repeat:1,transformOrigin:'50% 50%',immediateRender:false},t+0.7);
  }
  function draw(p,t){ var L = p.getTotalLength?p.getTotalLength():1000; p.style.strokeDasharray=L+' '+L; tl.fromTo(p,{strokeDashoffset:L,opacity:1},{strokeDashoffset:0,opacity:1,duration:0.35,ease:'power2.inOut',immediateRender:true},t); }
  function flow(p,t0,t1){ p.style.strokeDasharray='28 20'; tl.fromTo(p,{strokeDashoffset:0},{strokeDashoffset:-Math.round((t1-t0)*130),duration:Math.max(0.1,t1-t0),ease:'none',immediateRender:false},t0); }
  function pulse(e,t){
    if(e.ownerSVGElement){ tl.to(e,{opacity:0.25,duration:0.16,yoyo:true,repeat:3},t); return; }
    tl.to(e,{scale:1.09,duration:0.18,yoyo:true,repeat:1,ease:'power2.out'},t);
  }
  function shake(e,t){ tl.to(e,{x:'+=16',duration:0.06,yoyo:true,repeat:7,ease:'none'},t); }
  function used(c){ var g=parseFloat(getComputedStyle(c).rowGap)||0, h=0, wd=0, n=0, cr=c.getBoundingClientRect();
    Array.prototype.forEach.call(c.children,function(k){ var q=k.getBoundingClientRect(); h+=q.height; wd=Math.max(wd,q.width); n++; });
    var par=c.parentElement, ch=(par && par.classList.contains('body'))?par.clientHeight:cr.height;
    return {h:h+g*Math.max(0,n-1), w:wd, cw:cr.width, ch:ch}; }
  function fit(grow){
    Array.prototype.forEach.call(document.querySelectorAll('#content .col'),function(c){
      if(!c.children.length || getComputedStyle(c).flexDirection!=='column') return;
      var z=1, i, u=used(c);
      function set(v){ z=v; Array.prototype.forEach.call(c.children,function(k){ k.style.zoom=v; }); u=used(c); }
      if(grow){ for(i=0;i<8 && u.h*1.08<u.ch*0.86 && u.w*1.08<u.cw-10;i++) set(z*1.07); }
      for(i=0;i<16 && u.h>u.ch-24;i++){ if(i===0) c.style.gap='16px'; set(z*0.95); }
    });
  }
  /* 실물 사진 스티커: 3장을 겹쳐 두고 초당 6번 갈아 끼운다 */
  function stk(src){
    var g = el('div','stk'), s = SCENE.info[src].stem;
    for(var v=0;v<3;v++){ var im=add(g,'img','v'+v); im.src='assets/'+s+'_v'+v+'.png'; }
    return g;
  }
  var STEP = 'steps(4)';
  function photos(){
    var cam = document.getElementById('cam');
    if(SCENE.typo){ var ty=el('img','typo'); ty.src='assets/typo.png'; cam.insertBefore(ty,cam.firstChild); }
    if(SCENE.lineDots){ var ld=el('img','dots'); ld.src='assets/line_dots.png'; cam.insertBefore(ld,document.getElementById('content')); tl.fromTo(ld,{opacity:0},{opacity:0.85,duration:0.133,ease:STEP,immediateRender:true},Math.min(0.4,DUR/3)); }
    (SCENE.photos||[]).forEach(function(q){
      var big = q.big||q.dock, dock = q.dock, ar = SCENE.info[q.src].ar, h = big[2];
      var box = add(cam,'div','ph'); box.style.cssText='left:'+(big[0]-h*ar/2)+'px;top:'+(big[1]-h/2)+'px;width:'+(h*ar)+'px;height:'+h+'px';
      var inner = add(box,'div','phin'), turn = add(inner,'div','phin'); if(q.rot) turn.style.transform='rotate('+q.rot+'deg)';
      var cur = stk(q.src); turn.appendChild(cur);
      var t = q.at||0;
      if(t>0.05){ tl.set(box,{opacity:0},0); tl.fromTo(box,{opacity:0.3,scale:0.86},{opacity:1,scale:1,duration:0.133,ease:STEP,immediateRender:false},t); }
      (q.swap||[]).forEach(function(w){ var n=stk(w.src); turn.appendChild(n); tl.set(n,{opacity:0},0); tl.set(n,{opacity:1},w.at); tl.set(cur,{opacity:0},w.at); cur=n; });
      if(q.big){
        var go = t + (q.hold||0.8) + 0.133;
        if(go > DUR-0.2) go = Math.max(0,DUR-0.2);
        if(dock) tl.to(box,{x:dock[0]-big[0],y:dock[1]-big[1],scale:dock[2]/h,duration:0.133,ease:STEP},go);
        else tl.set(box,{opacity:0},go);
      }
      tl.fromTo(inner,{y:-1.5},{y:1.5,duration:0.5,ease:'steps(3)',yoyo:true,repeat:Math.max(0,Math.floor(DUR/0.5)-1),immediateRender:true},0);
      if(q.circle){
        var d = add(cam,'div','pen',"<svg width='1920' height='1080'><path d='"+q.circle.d+"' fill='none' stroke='"+(q.circle.color==='yellow'?'#f2d21f':'#e8503a')+"' stroke-width='7' stroke-linecap='round' stroke-linejoin='round'/></svg>");
        var path = d.querySelector('path'); tl.set(d,{opacity:0},0); tl.set(d,{opacity:1},q.circle.at); draw(path,q.circle.at);
      }
    });
    Array.prototype.forEach.call(document.querySelectorAll('.stk'),function(g,n){
      var ims = g.children, step = 5/30;
      for(var i=0; i*step<DUR-0.01; i++){ for(var v=0;v<3;v++) tl.set(ims[v],{opacity:(i+n)%3===v?1:0},i*step); }
    });
  }
  function run(scene, build){
    DUR = scene.dur; tl = gsap.timeline({paused:true});
    var root = document.getElementById('content');
    if(scene.typo){ root.style.top='350px'; root.style.height='530px'; }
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
        } else if(act==='off'){ tl.to(e,{opacity:0.18,duration:0.3},t); }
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
    for(var m=0;m<sp.length;m++){ tl.fromTo(sp[m],{rotation:0,svgOrigin:sp[m].getAttribute('data-origin')},{rotation:Math.round(DUR*300),duration:DUR,ease:'none'},0); }
    var sh = document.querySelector('.shift');
    if(sh){ var first=1e9; scene.beats.forEach(function(b){ var n=document.querySelector('.labels [data-el="'+b.el+'"]'); if(n) first=Math.min(first,b.at); });
      if(first<1e9 && first>0.5) tl.fromTo(sh,{x:370},{x:0,duration:0.35,ease:'power3.inOut',immediateRender:true},first-0.3); }
    if(!scene.real) tl.fromTo('#cam',{scale:1},{scale:1.035,duration:DUR,ease:'none'},0);
    if(scene.intro==='brush'){ gsap.set('#wipe',{display:'block'}); tl.fromTo('#wipe',{x:760},{x:2500,duration:0.34,ease:'power2.inOut',immediateRender:true},0); }
    else if(scene.intro==='slide' && !scene.real){ tl.fromTo('#content',{x:160},{x:0,duration:0.3,ease:'power3.out',immediateRender:true},0); }
    else { if(!scene.real) tl.fromTo('#content',{scale:1.05},{scale:1,duration:0.13,ease:'power2.out',immediateRender:true},0); tl.fromTo('#flash',{opacity:0.08},{opacity:0,duration:0.067,immediateRender:true},0); }
    tl.to({}, {duration:0.001}, Math.max(0,DUR-0.001));
    window.__timelines = window.__timelines || {}; window.__timelines[scene.id] = tl; tl.seek(0,false);
  }
  return {el:el, add:add, nl:nl, icon:icon, block:block, blocks:blocks, labels:labels, title:title, svg:svg, run:run,
          enter:enter, countUp:countUp, draw:draw, stamp:stamp, flow:flow};
})();
