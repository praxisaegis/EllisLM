(() => {
  const q=s=>document.querySelector(s), el=(tag,cls)=>Object.assign(document.createElement(tag),{className:cls});
  const paths={
    site:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20',
    plus:'M5 12h14M12 5v14', x:'M6 6l12 12M18 6 6 18', full:'M14 4h6v6M20 4l-7 7M10 20H4v-6m0 6 7-7',
    shrink:'M20 4l-6 6m0-6v6h6M4 20l6-6M4 14h6v6', back:'M20 12H4m7-7-7 7 7 7', forward:'M4 12h16m-7 7 7-7-7-7',
    refresh:'M20 10a8 8 0 1 0-1 7M20 4v6h-6', external:'M14 3h7v7M21 3 11 13M9 5H4v15h15v-5',
    more:'M4 12h.1M12 12h.1M20 12h.1'
  };
  const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="'+(k==='more'?4:1.7)+'"><path d="'+paths[k]+'"/></svg>';
  const panel=el('aside','bp');panel.hidden=true;panel.setAttribute('aria-label','Browser');
  panel.innerHTML='<div class="bp-grip" role="separator" tabindex="0" aria-label="Browser width" aria-orientation="vertical"></div>'+
    '<div class="bp-strip"><div class="bp-tabs"></div></div><div class="bp-bar"></div>'+
    '<div class="bp-view"><div class="bp-empty">'+icon('site')+'<strong>Browse with EllisLM</strong><span>Type a URL or ask the AI to open a site. It can read, click, and type.</span></div></div>'+
    '<div class="bp-menu" hidden><button>Copy link</button><button>Clear browsing data</button><button>Close panel</button></div>';
  document.body.append(panel);
  const strip=q('.bp-strip'), tabs=q('.bp-tabs'), bar=q('.bp-bar'), view=q('.bp-view'), empty=q('.bp-empty'), menu=q('.bp-menu'), grip=q('.bp-grip');
  const toggle=q('#openBrowser'), fallback=toggle.onclick;
  let model={tabs:[]},active,expanded=false,drag=false,last='',seq=Date.now(),width=Number(localStorage.getItem('browserWidth'))||0, timer;
  const api=()=>window.pywebview?.api?.browser;
  const button=(parent,name,key,fn)=>{
    const b=el('button','bp-'+key);b.title=name;b.setAttribute('aria-label',name);
    b.innerHTML=icon(key);b.onclick=fn;parent.append(b);return b
  };
  const notice=window.ellisNotice=text=>{
    clearTimeout(timer);hint.textContent=text;hint.hidden=false;timer=setTimeout(()=>hint.hidden=true,3600)
  };
  async function call(op,arg=null){
    try{
      const r=await api()(op,arg);
      if(r?.error)notice(r.error);
      return !!r?.ok
    }catch(e){if(op!=='layout')notice('Browser unavailable');return false}
  }
  function renderSize(){
    const top=q('#top').getBoundingClientRect().bottom;
    const space=q('#main').clientWidth;
    const full=expanded||space<680;
    let n=full?innerWidth:Math.min(space-360,Math.max(320,width||Math.round(space*.5)));
    expand.hidden=space<680;
    panel.style.top=top+'px';panel.style.width=n+'px';
    grip.hidden=full;
    document.body.style.setProperty('--bp',(!model.open||full?0:n)+'px');
    document.body.classList.toggle('bp-open',!!model.open);
    document.body.classList.toggle('bp-narrow',!!model.open&&space-n<550);
    expand.innerHTML=icon(full?'shrink':'full');
    expand.title=full?'Restore chat':'Expand browser';
    expand.setAttribute('aria-label',expand.title);
    layout()
  }
  function layout(){
    if(!api())return;
    const hidden=panel.hidden||drag||!menu.hidden||!active?.url||active.error||document.hidden||
      q('#setv.open,.fx-cmp.open,#mlist.open,.choices:not([hidden]),#toolsPop.open,.syspop.open,.drawer,dialog[open],#drop[style*="grid"]');
    const r=view.getBoundingClientRect();
    const rect=hidden?null:[r.x/innerWidth,r.y/innerHeight,r.width/innerWidth,r.height/innerHeight];
    const key=JSON.stringify(rect);if(key===last)return;
    last=key;call('layout',{seq:++seq,rect})
  }
  button(strip,'New tab','plus',()=>call('new'));
  const hint=el('span','bp-notice');hint.hidden=true;hint.role='status';strip.append(hint);
  const stopAI=el('button','bp-stop');stopAI.textContent='Stop';stopAI.hidden=true;strip.append(stopAI);
  stopAI.onclick=()=>{call('stopAI');if(S.busy)stop()};
  const expand=button(strip,'Expand browser','full',()=>{expanded=!expanded;renderSize()});
  tabs.addEventListener('wheel',e=>{if(e.deltaY){e.preventDefault();tabs.scrollLeft+=e.deltaY}},{passive:false});
  button(strip,'Close panel','x',()=>call('close'));
  const back=button(bar,'Back','back',()=>call('back')),forward=button(bar,'Forward','forward',()=>call('forward'));
  const reload=button(bar,'Reload','refresh',()=>call(active?.busy?'stop':'refresh'));
  const address=el('input','bp-url');address.type='text';address.placeholder='Type a URL or search';address.spellcheck=false;
  address.setAttribute('aria-label','Web address or search');bar.append(address);
  const external=button(bar,'Open in default browser','external',()=>call('external'));
  button(bar,'Browser menu','more',()=>{menu.hidden=!menu.hidden;layout()});
  function submit(){
    const text=address.value.trim();if(!text)return;
    let url=text;
    if(!/^https?:\/\//i.test(text)){
      if(/^(localhost|[\w.-]+\.[\w-]+|\[[\da-f:]+\])(:\d+)?([/?#]\S*)?$/i.test(text))url='https://'+text;
      else if(/^[a-z][a-z\d+.-]*:/i.test(text))return notice('Only HTTP and HTTPS addresses can open here.');
      else url='https://duckduckgo.com/?q='+encodeURIComponent(text)
    }
    try{url=new URL(url).href}catch{return notice('Invalid address')}
    address.blur();call('go',url)
  }
  address.onfocus=()=>address.select();
  address.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();submit()}if(e.key==='Escape'){address.value=active?.url||'';address.blur()}};
  menu.onclick=async e=>{
    const i=[...menu.children].indexOf(e.target);if(i<0)return;
    if(i===0){try{await navigator.clipboard.writeText(active.url);notice('Link copied')}catch{notice('Couldn’t copy link')}}
    if(i===1&&confirm('Clear browser cookies, history and cached files? All browser tabs will close and sites will sign out.')){
      if(await call('clear'))notice('Browsing data cleared')
    }
    if(i===2)call('close');
    menu.hidden=true;layout()
  };
  document.addEventListener('pointerdown',e=>{if(!menu.hidden&&!menu.contains(e.target)&&!e.target.closest('.bp-more')){menu.hidden=true;layout()}},true);
  document.addEventListener('keydown',e=>{
    if(panel.hidden)return;
    if(e.key==='Escape'&&!menu.hidden){menu.hidden=true;layout()}
    if(e.ctrlKey&&e.key.toLowerCase()==='l'){e.preventDefault();address.focus();address.select()}
  });
  grip.onpointerdown=e=>{drag=true;grip.setPointerCapture(e.pointerId);layout()};
  grip.onpointermove=e=>{if(drag){width=innerWidth-e.clientX;renderSize()}};
  grip.onlostpointercapture=()=>{drag=false;localStorage.setItem('browserWidth',panel.offsetWidth);layout()};
  grip.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){width=panel.offsetWidth+(e.key==='ArrowLeft'?24:-24);renderSize();localStorage.setItem('browserWidth',panel.offsetWidth)}};
  window.ellisTabs=data=>{
    const focus=!model.open||data.active!==model.active;
    model=data;active=data.tabs.find(t=>t.id===data.active);
    panel.hidden=!data.open;toggle.setAttribute('aria-pressed',String(!!data.open));
    localStorage.setItem('browserOpen',data.open?'1':'0');
    if(!data.open){expanded=false;menu.hidden=true;renderSize();return}
    tabs.replaceChildren();
    for(const t of data.tabs){
      const row=el('div','bp-tab');row.classList.toggle('chosen',t===active);
      const pick=button(row,t.title||t.url||'New tab','site',()=>call('select',t.id));
      if(t.icon?.startsWith('data:image/png;base64,')){
        const img=new Image();img.src=t.icon;pick.replaceChildren(img)
      }
      const label=el('span','');label.textContent=pick.title;pick.append(label);
      if(t.id===data.job){row.classList.add('guided');pick.title='AI · '+pick.title}
      button(row,'Close tab','x',()=>call('remove',t.id));tabs.append(row)
    }
    tabs.querySelector('.chosen')?.scrollIntoView({block:'nearest',inline:'nearest'});
    stopAI.hidden=!data.job;
    if(focus||document.activeElement!==address)address.value=active?.url||'';
    back.disabled=!active?.back;forward.disabled=!active?.forward;
    external.disabled=menu.firstChild.disabled=!active?.url;
    reload.disabled=!active?.url;reload.innerHTML=icon(active?.busy?'x':'refresh');
    reload.title=active?.busy?'Stop loading':'Reload';reload.setAttribute('aria-label',reload.title);
    empty.hidden=!!active?.url&&!active?.error;
    empty.querySelector('strong').textContent=active?.error?'Page unavailable':'Browse with EllisLM';
    empty.querySelector('span').textContent=active?.error||'Type a URL or ask the AI to open a site. It can read, click, and type.';
    renderSize();
    if(focus&&!active?.url&&!data.job){address.focus();address.select()}
    if(data.failed)notice('Browser unavailable. Use Browser again to open Edge.')
  };
  toggle.title='Toggle browser';
  toggle.onclick=async()=>{if(!api()||model.failed)return fallback();hideDrawer();if(!await call(model.open?'close':'open'))fallback()};
  document.addEventListener('click',e=>{
    const link=e.target.closest('#msgs a[href],.fx-out a[href]');
    if(!link||!api()||model.failed)return;
    e.preventDefault();call('link',link.href)
  },true);
  const watch=new MutationObserver(()=>{if(!panel.hidden)layout()});
  for(const node of [document.body,q('#setv'),q('.fx-cmp'),q('#mlist'),q('#toolsPop'),q('.choices'),q('.syspop'),q('#drop')])
    if(node)watch.observe(node,{attributes:true,attributeFilter:['class','hidden','style']});
  const resize=new ResizeObserver(()=>{if(!panel.hidden)renderSize()});
  resize.observe(q('#main'));resize.observe(q('#top'));
  window.addEventListener('resize',()=>{if(!panel.hidden)renderSize()});
  document.addEventListener('visibilitychange',layout);
  function restore(){if(api()&&localStorage.getItem('browserOpen')==='1')call('open')}
  if(api())restore();else window.addEventListener('pywebviewready',restore,{once:true})
})();


document.addEventListener('click',e=>{
  if(document.body.classList.contains('bp-open')&&innerWidth>860&&innerWidth<=990&&e.target.closest('#unfold,#fold')){
    e.stopPropagation();document.body.classList.toggle('drawer')
  }
},true);

