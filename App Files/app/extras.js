/* Desktop controls, motion, menus and performance. */
(function () {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const mk = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
  const ls = { get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const root = document.documentElement;
  const still = () => root.classList.contains('still');

  /* ================= 1. custom top bar (desktop window) ================= */
  const DRAG = 'pywebview-drag-region';
  function desktop() {
    if (!window.pywebview?.api?.toggle_max) return;
    if (root.classList.contains('desktop')) return;
    root.classList.add('desktop');
    const api = window.pywebview.api;
    const bars = [q('#top'), q('#ttl'), q('#side .brand'), q('#side .brand b')].filter(Boolean);
    const wc = mk('div', 'wc',
      `<button class="wc-min" title="Minimize"><svg viewBox="0 0 12 12"><path d="M2 6h8"/></svg></button>` +
      `<button class="wc-max" title="Maximize"><svg viewBox="0 0 12 12"><rect x="2" y="2" width="8" height="8" rx="1"/></svg></button>` +
      `<button class="wc-close" title="Close"><svg viewBox="0 0 12 12"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7"/></svg></button>`);
    q('#top').append(wc);
    const maxIcon = m => wc.querySelector('.wc-max').innerHTML = m
      ? '<svg viewBox="0 0 12 12"><rect x="2" y="3.5" width="6.5" height="6.5" rx="1"/><path d="M4 3.5V2h6v6H8.5"/></svg>'
      : '<svg viewBox="0 0 12 12"><rect x="2" y="2" width="8" height="8" rx="1"/></svg>';
    // Full screen: the top bar can't be dragged and the edges can't be resized
    const state = m => { maxIcon(m); root.classList.toggle('maxed', m); bars.forEach(e => e.classList.toggle(DRAG, !m)); };
    const sync = async () => state(await api.is_max());
    sync(); window.addEventListener('resize', sync);
    wc.querySelector('.wc-min').onclick = () => api.minimize();
    wc.querySelector('.wc-max').onclick = async () => state(await api.toggle_max());
    wc.querySelector('.wc-close').onclick = () => api.close();
    q('#top').addEventListener('dblclick', async e => { if (bars.includes(e.target)) state(await api.toggle_max()); });
    // resize from the right edge, bottom edge and corner
    for (const side of ['r', 'b', 'rb']) {
      const g = mk('div', 'rz rz-' + side); document.body.append(g);
      g.onpointerdown = async e => {
        e.preventDefault(); g.setPointerCapture(e.pointerId);
        const [w0, h0] = await api.size(); const x0 = e.screenX, y0 = e.screenY; let pend = null;
        g.onpointermove = m => {
          const w = side.includes('r') ? w0 + m.screenX - x0 : w0, h = side.includes('b') ? h0 + m.screenY - y0 : h0;
          if (!pend) pend = requestAnimationFrame(() => { api.resize(w, h); pend = null; });
        };
        g.onpointerup = () => { g.onpointermove = null; };
      };
    }
  }
  if (window.pywebview && window.pywebview.api) desktop(); else window.addEventListener('pywebviewready', desktop);

  /* ================= 2. composer: one compact row, toggles underneath, Ctrl+D ================= */
  const readout = q('#comp .readout'), opts = q('#comp .opts');
  if (readout) {
    const left = mk('div', 'rd-left');
    [q('#swThink'), q('#swSpeak')].forEach(e => e && left.append(e));
    readout.prepend(left);
    const movePreset = () => { const p = q('.fx-presetwrap'); if (p && p.parentNode !== left) left.append(p); };
    movePreset(); setTimeout(movePreset, 300);
  }
  root.classList.add('compact-comp');
  const mic = q('#mic'); if (mic) mic.title = 'Dictate (Ctrl+D)';
  document.addEventListener('keydown', e => {
    if (e.ctrlKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd') { e.preventDefault(); e.stopPropagation(); if(e.repeat||q('#setv.open,.fx-cmp.open'))return; if (typeof toggleMic === 'function') toggleMic(); }
  }, true);

// Physical pixels up to a UHD frame, in landscape or portrait.
  const cv=mk('canvas');cv.id='waves';cv.setAttribute('aria-hidden','true');q('#main').prepend(cv);
  const ctx=cv.getContext('2d'),tau=2*Math.PI,{sin,cos}=Math;
  let W,H,t=0,last=0,raf=0,ink,steps,waveSteps;
  const paused=()=>document.hidden||still()||root.dataset.art==='off'||root.dataset.backdrop==='off';
  /* A pool of closed parametric curves. Each fills X,Y (about -1..1) for angle z; d spreads the lines apart, a slowly drifts the shape. */
  let X=0,Y=0;
  const K=[
    (z,d,a)=>{X=sin(3*z+d+a*.4);Y=.78*sin(2*z+.25*sin(a)+d*.23)},                                   // lissajous 3:2
    (z,d,a)=>{const r=.57+.39*cos(5*z+d+a*.65);X=r*cos(z);Y=r*sin(z)},                               // wavy ring
    (z,d,a)=>{X=.72*cos(z)+.32*cos(6*z+d+a);Y=.72*sin(z)-.32*sin(6*z+d+a)},                          // spirograph
    (z,d,a)=>{X=sin(5*z+d);Y=sin(4*z+a*.3)},                                                         // lissajous 5:4
    (z,d,a)=>{X=sin(2*z+d);Y=.9*sin(3*z+a*.35)},                                                     // lissajous 2:3
    (z,d,a)=>{const r=cos(3*z+d*.5+a*.3);X=r*cos(z);Y=r*sin(z)},                                     // three-petal rose
    (z,d,a)=>{const r=cos(4*z+d*.5+a*.3);X=r*cos(z);Y=r*sin(z)},                                     // eight-petal rose
    (z,d,a)=>{const r=.45+.5*cos(z+d*.4+a*.2);X=r*cos(z)*1.1;Y=r*sin(z)},                            // limacon
    (z,d,a)=>{X=.78*cos(z)-.22*cos(3*z+d+a*.4);Y=.78*sin(z)-.22*sin(3*z+d+a*.4)},                   // epicycloid
    (z,d,a)=>{X=(sin(z)+2*sin(2*z+d*.6))/3;Y=(cos(z)-2*cos(2*z+d*.6))/3*1.2},                       // trefoil
    (z,d,a)=>{const m=2+cos(3*z+d*.4+a*.2);X=cos(2*z)*m/3;Y=sin(2*z)*m/3},                           // torus knot
    (z,d,a)=>{X=.62*cos(z)+.26*cos(7*z+d)+.12*cos(13*z+a);Y=.62*sin(z)+.26*sin(7*z+d)-.12*sin(13*z+a)}, // fourier loop
    (z,d,a)=>{const r=.72+.26*cos(8*z+d+a*.5);X=r*cos(z);Y=r*sin(z)},                                // flower ring
    (z,d,a)=>{const q=1+sin(z)*sin(z);X=cos(z+d*.1)/q*1.05;Y=sin(z)*cos(z)/q*1.7*cos(a*.2)},         // figure eight
    (z,d,a)=>{X=sin(7*z+d);Y=sin(6*z+.2+a*.2)},                                                      // lissajous 7:6
    (z,d,a)=>{const c=cos(z),s=sin(z);X=c*c*c*.9+.1*cos(5*z+d);Y=s*s*s*.9+.1*sin(5*z+d)},            // soft astroid
    (z,d,a)=>{X=.7*sin(z)+.3*sin(5*z+d+a);Y=.7*cos(z)+.3*cos(4*z+d)},                                // wobbling circle
    (z,d,a)=>{const r=.5+.45*cos(3*z+d*.5);X=r*cos(2*z+a*.3);Y=r*sin(2*z+a*.3)}                      // looped rose
  ];
  const choose=(n,not)=>{const o=[...not];while(o.length<not.length+n){const k=Math.floor(Math.random()*K.length);if(!o.includes(k))o.push(k)}return o.slice(not.length)};
  /* Three curves per scene. Every ~30 s the scene fades into the next one, in a different order each launch. */
  const SCENE=30,FADE=7;
  let cur=choose(3,[]),nxt=choose(3,cur),sceneAt=0,flip=Math.random()*6;
  function scene(){
    const e=t-sceneAt;
    if(e>=SCENE+FADE){cur=nxt;nxt=choose(3,cur);sceneAt=t;flip=Math.random()*6;return 0}
    if(e<SCENE)return 0;
    const f=(e-SCENE)/FADE;return f*f*(3-2*f)
  }
  function curve(cx,cy,size,phase,kind,n,weight){
    if(weight<=0)return;
    const fn=K[kind],a=phase+t*.115,cosA=cos(a*.34),sinA=sin(a*.34);
    const limit=.76+.23*sin(a*1.7);
    for(let j=0;j<n;j++){
      let u=j/(n-1),d=u*.63+.4*sin(a);
      ctx.beginPath();
      for(let i=0;i<=steps;i++){
        const z=tau*(i/steps*limit+.048*t)+phase;
        fn(z,d,a);
        const k=size*(.91+u*.12+.045*sin(a*2));
        ctx.lineTo(cx+k*(X*cosA-Y*sinA),cy+k*(X*sinA+Y*cosA))
      }
      ctx.globalAlpha=weight*(j===0?1:.3+.28*sin(u*3.14));ctx.stroke()
    }
  }
  function drawScene(kinds,gainN,r,welcome,off){
    if(gainN<=0)return;
    curve(W*.98,H*.24,r,1.1+off,kinds[0],7,.116*gainN);
    curve(W*.07,H*.84,r*1.12,2.8+off,kinds[1],8,.112*gainN);
    curve(W*.51,H*(welcome?.32:.62),r*(welcome?.64:.78),.85+off,kinds[2],6,(welcome?.18:.048)*gainN)
  }
  function render(){
    ctx.clearRect(0,0,W,H);ctx.lineWidth=1.05;ctx.strokeStyle=ink;ctx.fillStyle=ink;
    const gain=root.dataset.backdrop==='strong'?1.65:1;
    if(root.dataset.art==='waves'){
      for(let j=0;j<4;j++){
        const base=H*(.48+.06*j),ph=t*(j%2?.36:-.25)+j;
        for(let i=0;i<9;i++){
          ctx.beginPath();
          for(let k=0;k<=waveSteps;k++){
            const x=k/waveSteps,p=ph+x*tau*(.6+j*.25);
            ctx.lineTo(x*W,base+H*(.115*sin(p)+.036*sin(2*p+.13*t)+i*.01*(1+cos(p*.7+t*.19))))
          }
          ctx.globalAlpha=(i===0?.16:.047)*gain;ctx.stroke()
        }
      }
    }else if(root.dataset.art!=='off'){
      const r=Math.min(W*.33,H*.4),welcome=!!q('#welcome'),f=scene();
      drawScene(cur,gain*(1-f),r,welcome,0);
      drawScene(nxt,gain*f,r,welcome,flip)
    }
    ctx.globalAlpha=1;
  }
  function tick(now){
    raf=0;if(paused())return;
    if(!last||now-last>=33){if(last)t+=Math.min(now-last,80)/1000;last=now;render()}
    raf=requestAnimationFrame(tick)
  }
  function resume(){
    cancelAnimationFrame(raf);raf=0;last=0;
    if(!paused())raf=requestAnimationFrame(tick)
  }
  function update(){
    const rect=cv.getBoundingClientRect();
    W=rect.width;H=rect.height;
    if(!W||!H)return;
    const scale=Math.min(window.devicePixelRatio||1,Math.sqrt(3840*2160/(W*H)));
    const width=Math.round(W*scale),height=Math.round(H*scale);
    if(cv.width!==width)cv.width=width;
    if(cv.height!==height)cv.height=height;
    ctx.setTransform(width/W,0,0,height/H,0,0);
    ctx.lineJoin='round';
    steps=Math.max(360,Math.ceil(21*Math.sqrt(Math.min(width*.33,height*.4))));
    waveSteps=Math.max(120,Math.ceil(width/10));
    ink=getComputedStyle(cv).color;render();resume()
  }
  new ResizeObserver(update).observe(cv);
  function trackDpi(){
    matchMedia('(resolution: '+window.devicePixelRatio+'dppx)').addEventListener('change',()=>{trackDpi();update()},{once:true});
  }
  trackDpi();
  document.addEventListener('visibilitychange',resume);
  addEventListener('themechange',update);
  new MutationObserver(()=>{if(still()&&!document.hidden)render()}).observe(q('#msgs'),{childList:true});
  update();

// Keep the select as the form value so dynamically populated options and add-on callbacks still work.
  const menu=mk('div','choices');menu.hidden=true;menu.setAttribute('role','listbox');menu.id='choiceList';
  document.body.append(menu);
  const controls=new Map();
  let current=null,index=-1,letters='',typeTimer;
  function sync(s){
    const b=controls.get(s);if(!b)return;
    const value=s.selectedOptions[0]?.textContent||'—';
    if(b.firstChild.textContent!==value)b.firstChild.textContent=value;
    b.title=value;b.disabled=s.disabled||!s.options.length;
    b.setAttribute('aria-label', (s.getAttribute('aria-label')||s.closest('.row')?.querySelector('label')?.textContent||s.title||'Select')+' · '+value)
  }
  function closeMenu(focus=false){
    if(!current)return;
    const b=controls.get(current);b.setAttribute('aria-expanded','false');b.removeAttribute('aria-activedescendant');
    current=null;menu.hidden=true;letters='';if(focus)b.focus({preventScroll:true})
  }
  function highlight(i){
    if(!current)return;
    const b=menu.querySelector('[data-i="'+i+'"]');if(!b)return;
    menu.querySelector('.active')?.classList.remove('active');index=i;b.classList.add('active');
    controls.get(current).setAttribute('aria-activedescendant',b.id);b.scrollIntoView({block:'nearest'})
  }
  function pick(i){
    const s=current;if(!s||s.options[i]?.disabled)return;
    const prev=s.selectedIndex;closeMenu(true);s.selectedIndex=i;
    if(i!==prev){s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}))}sync(s)
  }
  function openMenu(s){
    const same=current===s;closeMenu();if(same)return;current=s;
    const btn=controls.get(s),r=btn.getBoundingClientRect();
    btn.setAttribute('aria-expanded','true');menu.replaceChildren();
    let group;
    for(const o of s.options){
      if(o.hidden)continue;
      if(o.parentElement.tagName==='OPTGROUP'&&group!==o.parentElement){
        group=o.parentElement;const h=mk('div','choice-heading');h.textContent=group.label;menu.append(h)
      }
      const row=mk('div','choice-item');row.textContent=o.textContent;row.dataset.i=o.index;row.id='choice-'+o.index;
      row.setAttribute('role','option');row.setAttribute('aria-selected',String(o.selected));
      if(o.disabled)row.setAttribute('aria-disabled','true');
      row.onclick=()=>pick(o.index);menu.append(row)
    }
    menu.hidden=false;const down=innerHeight-r.bottom-11,up=r.top-11,above=down<Math.min(258,menu.scrollHeight)&&up>down;
    const width=Math.min(innerWidth-20,Math.max(r.width,s.classList.contains('fx-preset')?162:222));
    Object.assign(menu.style,{width:width+'px',left:Math.max(10,Math.min(r.left,innerWidth-width-10))+'px',
      maxHeight:Math.min(312,above?up:down)+'px',top:above?'auto':(r.bottom+5)+'px',bottom:above?(innerHeight-r.top+5)+'px':'auto'});
    highlight(Math.max(0,s.selectedIndex))
  }
  function enhance(s){
    if(controls.has(s))return;
    const b=mk('button','choice-btn','<span></span><i></i>');b.type='button';b.setAttribute('role','combobox');
    b.setAttribute('aria-controls',menu.id);b.setAttribute('aria-expanded','false');b.setAttribute('aria-haspopup','listbox');
    controls.set(s,b);s.after(b);s.hidden=true;
    s.addEventListener('change',()=>sync(s));
    new MutationObserver(()=>{sync(s);if(current===s)closeMenu()}).observe(s,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','selected']});
    b.onclick=()=>openMenu(s);b.onkeydown=e=>{
      if(['ArrowUp','ArrowDown','Home','End'].includes(e.key)){
        e.preventDefault();if(current!==s)openMenu(s);
        const n=s.options.length;
        highlight(e.key==='Home'?0:e.key==='End'?n-1:(index+(e.key==='ArrowDown'?1:n-1))%n)
      }else if(current===s&&['Enter',' '].includes(e.key)){e.preventDefault();pick(index)}
      else if(e.key==='Tab')closeMenu();
      else if(e.key.length===1&&e.key!==' '&&!e.ctrlKey&&!e.altKey){
        e.preventDefault();if(current!==s)openMenu(s);letters+=e.key.toLowerCase();clearTimeout(typeTimer);
        typeTimer=setTimeout(()=>letters='',700);const o=[...s.options].find(o=>o.text.toLowerCase().startsWith(letters));if(o)highlight(o.index)
      }
    };sync(s)
  }
  const refresh=()=>qa('select').forEach(s=>{enhance(s);sync(s)});
  // The preset hook in ui.html mounts after this script.
  document.addEventListener('DOMContentLoaded',refresh);
  addEventListener('themechange',refresh);addEventListener('settingsready',refresh);
  document.addEventListener('pointerdown',e=>{if(current&&!menu.contains(e.target)&&!controls.get(current).contains(e.target))closeMenu()},true);
  document.addEventListener('keydown',e=>{if(current&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();closeMenu(true)}},true);
  document.addEventListener('scroll',e=>{if(e.target!==menu)closeMenu()},true);
  window.addEventListener('resize',()=>closeMenu());window.addEventListener('blur',()=>closeMenu());

  /* ================= 5. live GPU / CPU / RAM in the sidebar ================= */
  const foot = q('#side .foot');
  if (foot) {
    const sys = mk('button', 'sysw', `<span class="sys-k">GPU</span><span class="sys-bar"><i></i></span><span class="sys-v">--%</span><span class="sys-t">--°C</span>`);
    sys.title = 'GPU use and temperature. Click for CPU and memory.';
    const pop = mk('div', 'syspop', `
      <div class="sp-row"><b>GPU</b><span class="sp-bar"><i data-k="gpu"></i></span><span data-v="gpu">--</span></div>
      <div class="sp-sub"><span data-v="temp">--</span> · VRAM <span data-v="vram">--</span></div>
      <div class="sp-row"><b>CPU</b><span class="sp-bar"><i data-k="cpu"></i></span><span data-v="cpu">--</span></div>
      <div class="sp-row"><b>RAM</b><span class="sp-bar"><i data-k="ram"></i></span><span data-v="ram">--</span></div>
      <button class="sp-free" title="Unload the AI model from memory (next message reloads it)">Free GPU</button>`);
    const row=mk('div','systemrow');
    const boost=mk('button','sw boost','<i></i>Boost');
    boost.id='boostQuick';boost.setAttribute('role','switch');
    boost.onclick=()=>toggleBoost();
    row.append(sys,boost);foot.prepend(row);document.body.append(pop);
    pop.querySelector('.sp-free').onclick = async e => { const b = e.target; b.textContent = 'Freeing…'; await fetch('/api/unload', { method: 'POST', body: '{}' }); b.textContent = 'Freed'; setTimeout(() => b.textContent = 'Free GPU', 1500); };
    sys.onclick = e => {
      e.stopPropagation(); const r = sys.getBoundingClientRect();
      pop.style.left = r.left + 'px'; pop.style.bottom = (innerHeight - r.top + 6) + 'px'; pop.classList.toggle('open');
    };
    document.addEventListener('click', e => { if (!pop.contains(e.target)) pop.classList.remove('open'); });
    const hot = t => t >= 80 ? 'hot' : t >= 70 ? 'warm' : '';
    async function tick() {
      if (document.hidden) return;
      let s; try { s = await fetch('/api/sys').then(r => r.json()); } catch (e) { return; }
      if (s.gpu == null && s.cpu == null) return;
      const set = (k, v) => pop.querySelectorAll(`[data-v="${k}"]`).forEach(x => x.textContent = v);
      const bar = (k, pct) => { const i = pop.querySelector(`[data-k="${k}"]`); if (i) i.style.width = Math.max(0, Math.min(100, pct)) + '%'; };
      if (s.gpu != null) {
        sys.querySelector('.sys-v').textContent = Math.round(s.gpu) + '%';
        sys.querySelector('.sys-bar i').style.width = s.gpu + '%';
        const t = sys.querySelector('.sys-t'); t.textContent = Math.round(s.temp) + '°C'; t.className = 'sys-t ' + hot(s.temp);
        set('gpu', Math.round(s.gpu) + '%'); bar('gpu', s.gpu); set('temp', Math.round(s.temp) + '°C');
        set('vram', s.vram_used.toFixed(1) + ' / ' + s.vram_total.toFixed(0) + ' GB');
      }
      if (s.cpu != null) { set('cpu', Math.round(s.cpu) + '%'); bar('cpu', s.cpu); }
      if (s.ram_used != null) { set('ram', s.ram_used.toFixed(1) + ' / ' + s.ram_total.toFixed(0) + ' GB'); bar('ram', s.ram_used / s.ram_total * 100); }
    }
    tick(); setInterval(tick, 2000);
  }
})();

/* ================= model state: Loaded / Loading / Unloaded ================= */
(function () {
  const pick = document.querySelector('.picker');
  if (!pick) return;
  const el = document.createElement('span');
  el.id = 'mstate';
  pick.insertAdjacentElement('afterend', el);
  let last = '';
  async function tick() {
    if (document.hidden) return;
    try {
      const r = await fetch('/api/loaded').then(r => r.json());
      const m = (typeof S !== 'undefined' && S.model) || '';
      const st = !m ? '' : r.loading.includes(m) ? 'loading' : r.loaded.includes(m) ? 'loaded' : 'unloaded';
      if (st === last) return;
      last = st;
      el.className = st;
      el.textContent = st ? st[0].toUpperCase() + st.slice(1) : '';
    } catch (e) { }
  }
  tick(); setInterval(tick, 2000);
})();

/* ================= startup cover: hides the first seconds of loading ================= */
(function () {
  const b = document.getElementById('boot');
  if (!b) return;
  const t0 = performance.now();
  const ready = () => {
    try { return S.models && S.models.length && document.querySelector('#mbtn .n').textContent !== 'loading…'; } catch (e) { return false; }
  };
  const iv = setInterval(() => {
    const e = performance.now() - t0;
    if ((ready() && e > 900) || e > 15000) {
      clearInterval(iv);
      requestAnimationFrame(() => requestAnimationFrame(() => { b.classList.add('off'); setTimeout(() => b.remove(), 600); }));
    }
  }, 150);
})();
