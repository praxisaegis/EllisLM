/* AI App session extras: per-chat tool toggles, an Open-browser button, and resume-after-crash. */
(function () {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const mk = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const ls = { get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const jpost = (u, b) => fetch(u, { method: 'POST', body: JSON.stringify(b || {}) });
  const St = () => { try { return (typeof S !== 'undefined') ? S : null; } catch (e) { return null; } };
  const openC = () => { try { return (typeof openChat === 'function') ? openChat : null; } catch (e) { return null; } };

  const css = `
  #toolsBtn{display:inline-flex;align-items:center;gap:5px;background:none;border:0;color:var(--dim);font:12px var(--body);border-radius:7px;padding:4px 7px;cursor:pointer}
  #toolsBtn:hover{color:var(--amber);background:var(--panel3)}
  #toolsBtn b{font-weight:600;color:var(--amber)}
  #toolsPop{position:fixed;z-index:60;display:none;width:240px;background:var(--panel2);border:1px solid var(--line2);border-radius:10px;padding:8px;box-shadow:0 14px 40px #0008}
  #toolsPop.open{display:block}
  #toolsPop .tg-h{font:600 11px var(--disp);letter-spacing:.1em;text-transform:uppercase;color:var(--faint);padding:2px 6px 6px}
  #toolsPop label{display:flex;align-items:center;gap:8px;padding:6px;border-radius:7px;font-size:13px;cursor:pointer}
  #toolsPop label:hover{background:var(--panel3)}
  #toolsPop .core{color:var(--faint);font-size:12px;padding:6px;border-top:1px solid var(--line);margin-top:4px}
  .resume-note{margin:14px auto;max-width:720px;background:#2a2413;border:1px solid #6b5520;border-radius:12px;padding:12px 14px;display:flex;align-items:center;gap:12px}
  .resume-note span{flex:1;font-size:13px;color:var(--text)}
  .resume-note b{color:var(--warn,#f2c94c)}
  .resume-note button{border:1px solid var(--line2);background:var(--panel2);border-radius:8px;padding:6px 14px;font:600 12px var(--disp);letter-spacing:.05em;color:var(--text);cursor:pointer}
  .resume-note .go{background:var(--amber);color:#2a1c06;border-color:var(--amber)}`;
  document.head.append(mk('style', null, css));

  /* ---------------- tool groups ---------------- */
  let GROUPS = [];                       // [{id,label,default}]
  let TG = null;                         // current enabled optional-group ids (array)
  const defaults = () => GROUPS.filter(g => g.default).map(g => g.id);
  const keyFor = () => { const s = St(); return 'tg:' + ((s && s.chat && s.chat.id) || 'new'); };

  const btn = mk('button', null, 'Tools'); btn.id = 'toolsBtn'; btn.type = 'button'; btn.title = 'Which tools this chat can use';
  const pop = mk('div'); pop.id = 'toolsPop'; document.body.append(pop);

  function loadTG() { const s = St(), t = s && s.chat && s.chat.tools; TG = ls.get(keyFor(), null) || (t === 'all' ? GROUPS.map(g => g.id) : Array.isArray(t) ? t : defaults()); drawBtn(); }
  function saveTG() { ls.set(keyFor(), TG); drawBtn(); }
  function drawBtn() { btn.innerHTML = 'Tools <b>' + (TG ? TG.length : 0) + '</b>'; }
  function drawPop() {
    pop.innerHTML = '<div class="tg-h">Tools this chat can use</div>';
    for (const g of GROUPS) {
      const on = TG.includes(g.id);
      const l = mk('label', null, `<input type="checkbox" ${on ? 'checked' : ''}><span>${E(g.label)}</span>`);
      l.querySelector('input').onchange = e => { TG = e.target.checked ? [...new Set([...TG, g.id])] : TG.filter(x => x !== g.id); saveTG(); };
      pop.append(l);
    }
    pop.append(mk('div', 'core', 'Always on: shell, files, web search, screenshots, skills. A skill also switches its own tools on automatically.'));
  }
  btn.onclick = e => {
    e.stopPropagation(); drawPop();
    const r = btn.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - 248)) + 'px'; pop.style.bottom = (innerHeight - r.top + 8) + 'px';
    pop.classList.toggle('open');
  };
  document.addEventListener('click', e => { if (!pop.contains(e.target) && e.target !== btn) pop.classList.remove('open'); });

  // put the Tools button in the composer, before Send
  const send = q('#send');
  if (send) send.parentNode.insertBefore(btn, send);

  // add `tools` to every /api/send body (wraps whatever features.js already wrapped)
  const prevFetch = window.fetch;
  window.fetch = function (url, opts) {
    if (url === '/api/send' && opts && opts.body && TG) {
      try { const b = JSON.parse(opts.body); if (!('tools' in b)) { b.tools = TG; opts = { ...opts, body: JSON.stringify(b) }; } } catch (e) {}
    }
    return prevFetch(url, opts);
  };

  fetch('/api/tool_groups').then(r => r.json()).then(g => { GROUPS = g; loadTG(); }).catch(() => { GROUPS = []; });

  fetch('/api/status').then(r => r.json()).then(s => { for (const k in s.paths || {}) { const b = q('[data-path="' + k + '"]'); if (b) b.textContent = s.paths[k]; } }).catch(() => {});

  /* ---------------- "turn on <tools>?" offer ---------------- */
  document.head.append(mk('style', null, `.offer{margin:10px auto;max-width:720px;display:flex;align-items:center;gap:10px;font-size:13px;color:var(--dim)}
  .offer span{flex:1}.offer button{border:1px solid var(--line2);background:var(--panel2);border-radius:8px;padding:5px 12px;font:12px var(--body);color:var(--text);cursor:pointer}
  .offer .go{background:var(--amber);color:#2a1c06;border-color:var(--amber)}`));
  window.addEventListener('ellis-suggest', e => {
    const d = e.detail, msgs = q('#msgs'); if (!msgs || !TG || TG.includes(d.group)) return;
    const bar = mk('div', 'offer', '<span>This looks like it needs <b>' + E(d.label) + '</b>. Turn it on for this chat?</span>');
    const yes = mk('button', 'go', 'Turn on'), no = mk('button', null, 'Not now');
    yes.onclick = () => { TG = [...new Set([...TG, d.group])]; saveTG(); bar.firstChild.innerHTML = E(d.label) + ' is on. Ask again.'; yes.remove(); no.remove(); setTimeout(() => bar.remove(), 4000); };
    no.onclick = () => bar.remove();
    bar.append(yes, no); msgs.append(bar); if (typeof toBottom === 'function') toBottom(true);
  });

  /* ---------------- open browser button ---------------- */
  const foot = q('#side .foot');
  if (foot) {
    const bb = mk('button', 'fb', '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></svg>Browser');
    bb.id = 'openBrowser'; bb.title = "Open the AI's browser window (you can sign into sites there, then close it yourself)";
    bb.onclick = async () => {
      bb.disabled = true; const t = bb.lastChild; const old = t.textContent; t.textContent = 'Opening…';
      try { const r = await jpost('/api/browser/open').then(r => r.json()); if (r.error) alert('Browser error: ' + r.error); }
      catch (e) { alert('Could not open the browser.'); }
      t.textContent = old; bb.disabled = false;
    };
    foot.insertBefore(bb, foot.querySelector('#setBtn'));
  }

  /* ---------------- new chat greeting: logo + one short line ---------------- */
  document.head.append(mk('style', null, `
  #welcome{padding-bottom:20px}
  .hello{display:flex;align-items:center;justify-content:center;gap:13px;color:var(--text)}
  .hello svg{width:42px;height:42px;color:var(--amber);flex:none}
  .hello path{stroke-dasharray:1;animation:helloDraw 1.1s cubic-bezier(.5,0,.2,1) backwards}
  .hello path:nth-child(2){animation-delay:.12s}.hello path:nth-child(3){animation-delay:.24s}.hello path:nth-child(n+4){animation-delay:.36s}
  #welcome .hello h2{font:30px/1.2 var(--disp);letter-spacing:0;margin:0}
  :root[data-scheme=contour] #welcome .hello h2{font-family:Cambria,Georgia,serif}
  .still .hello path{animation:none}
  @keyframes helloDraw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
  @media(max-width:560px){#welcome .hello h2{font-size:23px}.hello svg{width:32px;height:32px}}`));
  const HELLO = {
    late: ['Still up?', 'One more thing, then bed.', 'Night shift.'],
    morning: ['Morning.', 'Coffee first?', 'Early start.'],
    day: ['What are we building?', 'What broke?', 'Got an idea?', 'Back at it.'],
    evening: ['Evening.', 'What are we building?', 'Got an idea?', 'One more project?']
  };
  let lastHello = '';
  function hello() {
    const h = new Date().getHours(), set = HELLO[h < 5 ? 'late' : h < 11 ? 'morning' : h < 18 ? 'day' : 'evening'].filter(x => x !== lastHello);
    return lastHello = set[Math.floor(Math.random() * set.length)];
  }
  try {
    welcome = window.welcome = function () {
      const w = mk('div'), row = mk('div', 'hello'), mark = q('.brand .mark svg'); w.id = 'welcome';
      if (mark) { const m = mark.cloneNode(true); m.querySelectorAll('path').forEach(p => p.setAttribute('pathLength', 1)); row.append(m); }
      row.append(mk('h2', null, hello())); w.append(row); q('#msgs').replaceChildren(w);
    };
    if (q('#welcome')) welcome();
  } catch (e) {}

  /* ---------------- resume after a crash/restart ---------------- */
  function showResume() {
    const s = St();
    if (!s || !s.chat || !s.chat.incomplete) return;
    const msgs = q('#msgs'); if (!msgs || msgs.querySelector('.resume-note')) return;
    const bar = mk('div', 'resume-note', '<span><b>This chat was cut off.</b> The model was stopped when the app closed.</span>');
    const go = mk('button', 'go', 'Continue'); const no = mk('button', null, 'Dismiss');
    go.onclick = () => { bar.remove(); continueTurn(); };
    no.onclick = () => bar.remove();
    bar.append(go, no); msgs.append(bar); if (typeof toBottom === 'function') toBottom(true);
  }
  async function continueTurn() {
    const s = St();
    if (!s || !s.chat || s.busy) return;
    const id = s.chat.id;
    if (typeof busy === 'function') busy(true);
    const note = mk('div', 'swnote', 'Continuing where you left off…'); q('#msgs') && q('#msgs').append(note);
    try {
      const res = await prevFetch('/api/send', { method: 'POST', body: JSON.stringify({ chat_id: id, resume: true, tools: TG }) });
      const rd = res.body.getReader(); for (; ;) { const { done } = await rd.read(); if (done) break; }   // let it run server-side
    } catch (e) {}
    if (typeof busy === 'function') busy(false);
    const s2 = St(); const oc = openC(); if (s2 && s2.chat && s2.chat.id === id && oc) oc(id);   // reload the finished turn
  }
  // hook chat open to show the banner
  const oc0 = openC();
  if (oc0) {
    try { openChat = async function (id) { await oc0(id); if (GROUPS.length) loadTG(); setTimeout(showResume, 60); }; window.openChat = openChat; } catch (e) {}
  }
  let tries = 0; const poll = setInterval(() => { if (++tries > 8) return clearInterval(poll); const s = St(); if (s && s.chat) { clearInterval(poll); showResume(); } }, 400);
})();
