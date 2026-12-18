/* Context meter, "almost full" banner, compact in place, and the move-to-a-new-chat handoff. Server side: context.py */
(function () {
  const q = s => document.querySelector(s);
  const mk = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
  const keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const id = () => (S.chat && S.chat.id) || null;
  let working = false;

  document.head.append(mk('style', null, `
  #ctxRead{color:var(--dim);font-variant-numeric:tabular-nums;white-space:nowrap}
  #ctxRead.hi{color:var(--warn,#f2c94c)}
  .ctx-note{margin:14px auto;max-width:720px;background:var(--panel2);border:1px solid var(--line2);border-radius:12px;padding:12px 14px;display:flex;align-items:center;gap:10px}
  .ctx-note span{flex:1;font-size:13px;color:var(--text)}
  .ctx-note button{border:1px solid var(--line2);background:var(--panel3);border-radius:8px;padding:6px 14px;font:600 12px var(--body);color:var(--text);cursor:pointer}
  .ctx-note button:hover{border-color:var(--amber)}
  .ctx-note button.yes{background:var(--amber);border-color:var(--amber);color:#1b1512}
  .ctx-link{display:block;margin:12px auto;background:none;border:0;color:var(--dim);font:13px var(--body);cursor:pointer}
  .ctx-link:hover{color:var(--amber)}
  #sAsk{width:160px;accent-color:var(--amber)}`));

  /* ---------------- meter ---------------- */
  const meter = mk('span'); meter.id = 'ctxRead';
  const tps = q('#tps'); if (tps) tps.before(meter);
  function draw(u) {
    if (!u || !u.tokens) { meter.textContent = ''; return; }
    meter.textContent = 'context: ' + u.pct + '%';
    meter.title = u.tokens.toLocaleString() + ' of ' + u.limit.toLocaleString() + ' tokens';
    meter.classList.toggle('hi', u.ask);
  }
  const get = cid => fetch('/api/context?chat_id=' + encodeURIComponent(cid)).then(r => r.json()).catch(() => null);
  async function refresh() {
    const cid = id(); if (!cid) { draw(null); return null; }
    const u = await get(cid);
    if (cid !== id() || !u || u.error) return null;
    draw(u); return u;
  }

  /* ---------------- banner and links ---------------- */
  function link(text, target) { const b = mk('button', 'ctx-link', text); b.onclick = () => { if (!S.busy) openChat(target); }; return b; }
  function links(u) {
    const box = q('#msgs'); if (!box) return;
    box.querySelectorAll('.ctx-link').forEach(x => x.remove());
    if (u.cont_prev) box.prepend(link('← Continued from ' + u.cont_prev.title, u.cont_prev.id));
    if (u.cont_next) box.append(link('Continued in ' + u.cont_next.title + ' →', u.cont_next.id));
  }
  function marks(u) {
    const box = q('#msgs'); if (!box) return;
    links(u);
    if (u.compact && S.chat.messages && typeof S.chat.messages[0] === 'object') {
      const before = S.chat.messages.slice(0, u.compact.upto).filter(m => m.role === 'user' && !m.auto).length;
      const users = box.querySelectorAll('.msg.user'), note = mk('div', 'swnote ctx-cut', 'Older messages above are summarized for the model');
      if (users[before]) users[before].before(note); else box.append(note);
    }
  }
  const dismissed = {};
  function banner(u) {
    q('.ctx-note')?.remove();
    if (!u.ask || u.running || S.busy || working || dismissed[id() + ':' + u.compactions]) return;
    const n = mk('div', 'ctx-note');
    n.append(mk('span', null, 'This chat has been summarized ' + u.compactions + ' times, so details are slipping. ' +
      (u.strong ? 'I strongly recommend' : 'I recommend') + ' moving to a new chat. It will be filed in a folder with this one.'));
    const yes = mk('button', 'yes', 'Move to new chat'), no = mk('button', null, 'Keep going');
    yes.title = 'The model writes a handoff and continues in a new chat in the same folder'; no.title = 'Stay here';
    yes.onclick = () => act('handoff', n); no.onclick = () => { dismissed[id() + ':' + u.compactions] = 1; n.remove(); };
    n.append(yes, no); q('#msgs').append(n); toBottom(true);
  }
  async function act(what, n) {
    if (S.busy || working) return;
    const cid = id(); working = true; busy(true);
    n.querySelectorAll('button').forEach(b => b.remove());
    const label = n.querySelector('span'), verb = what === 'handoff' ? 'Writing the handoff' : 'Summarizing older messages';
    label.textContent = verb + '…';
    let result = null, error = null, part = '';
    try {
      const r = await fetch('/api/' + what, { method: 'POST', body: JSON.stringify({ chat_id: cid }) });
      const rd = r.body.getReader(), dec = new TextDecoder(); let buf = '';
      for (;;) {
        const { value, done } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true });
        let i; while ((i = buf.indexOf('\n\n')) > -1) {
          const l = buf.slice(0, i); buf = buf.slice(i + 2); if (!l.startsWith('data: ')) continue;
          const ev = JSON.parse(l.slice(6));
          if (ev.type === 'result') result = ev; else if (ev.type === 'error') error = ev.text;
          else if (ev.parts) part = ' (part ' + ev.part + ' of ' + ev.parts + ')';
          if (ev.type === 'progress') label.textContent = verb + part + '…' + (ev.chars ? ' ' + Math.round(ev.chars / 5) + ' words' : '');
        }
      }
    } catch (e) { error = e.message; }
    busy(false); working = false;
    if (!result) {
      label.textContent = (error || 'It stopped early.') + ' Nothing in this chat changed.';
      const again = mk('button', null, 'Try again'); again.onclick = async () => { const u = await refresh(); if (u) banner(u); }; n.append(again);
      return;
    }
    if (what === 'handoff') { keep('preset:' + result.id, result.preset || 'Default'); if (result.tools) keep('tg:' + result.id, result.tools); await openChat(result.id); }
    else await openChat(cid);
  }

  /* ---------------- hooks ---------------- */
  const open0 = openChat, new0 = newChat;
  window.openChat = openChat = async function (cid) {
    await open0(cid);
    if (id() !== cid) return;
    const u = await refresh(); if (!u || S.busy) return;
    marks(u);
    if (u.handoff_text) {                       // a fresh handoff chat: send its first message, keep whatever was being typed
      const inp = q('#inp'), draft = inp.value, atts = S.atts; S.atts = [];
      inp.value = u.handoff_text; const p = send();
      if (inp.value === u.handoff_text) inp.value = '';
      inp.value = draft; S.atts = atts; drawAtts(); grow(); await p; return;
    }
    banner(u);
  };
  window.newChat = newChat = function () { new0(); draw(null); };
  let timer = null;
  window.addEventListener('generation', () => {
    clearInterval(timer); timer = null;
    if (S.busy) { q('.ctx-note') && !working && q('.ctx-note').remove(); timer = setInterval(refresh, 4000); }
    else if (!working) setTimeout(async () => { if (S.busy) return; const u = await refresh(); if (u && !S.busy) { links(u); banner(u); } }, 150);
  });

  /* ---------------- settings slider ---------------- */
  const row = q('#sCtx') && q('#sCtx').closest('.row');
  if (row) {
    const r = mk('div', 'row'), l = mk('label', null, 'Summarize older messages at'); l.htmlFor = 'sAsk';
    const w = mk('div'), s = mk('input'), out = mk('span'); w.style.cssText = 'display:flex;align-items:center;gap:10px';
    Object.assign(s, { type: 'range', id: 'sAsk', min: 50, max: 95, step: 5, value: 80 });
    const show = () => { out.textContent = s.value + '% full'; };
    s.oninput = show; s.onchange = async () => { await saveCfg('ctx_ask_pct', +s.value); refresh(); };
    window.addEventListener('settingsready', () => { s.value = S.cfg.ctx_ask_pct || 80; show(); });
    show(); w.append(s, out); r.append(l, w); row.after(r);
    q('#sCtx').addEventListener('change', () => setTimeout(refresh, 400));
  }
})();
