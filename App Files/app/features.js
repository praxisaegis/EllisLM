/* AI App add-on features: chat with files, presets, memory, search/export, side-by-side compare, code diffs.
   Loaded after ui.html's own script. Hooks into elements by id, so a redesigned ui.html keeps working
   as long as it keeps the ids: side, chats, top, comp, atts, attach, inp, setv, snav/sbody classes. */
(function () {
  const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)];
  const mk = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
  const E = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const jpost = (u, b) => fetch(u, { method: 'POST', body: JSON.stringify(b || {}) }).then(r => r.json());
  const ls = { get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const icon = p => `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
  const chatId = () => (S.chat && S.chat.id) || null;
  const ensureChat = () => { if (!S.chat) S.chat = { id: (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())).replace(/-/g, ''), mode: S.mode, title: 'New chat', messages: [] }; return S.chat.id; };

  /* ---------------- presets ---------------- */
  let presets = [{ name: 'Default', prompt: '' }];
  let preset = ls.get('preset', 'Default');
  const presetSel = mk('select', 'fx-preset'); presetSel.title = 'Preset for this chat';
  function drawPresets() {
    presetSel.innerHTML = presets.map(p => `<option>${E(p.name)}</option>`).join('');
    presetSel.value = presets.some(p => p.name === preset) ? preset : 'Default';
  }
  presetSel.onchange = () => { preset = presetSel.value; ls.set('preset', preset); if (chatId()) ls.set('preset:' + chatId(), preset); };
  async function loadPresets() { presets = await fetch('/api/presets').then(r => r.json()).catch(() => presets); drawPresets(); drawPresetEditor(); }

  // add the preset to every message send without touching ui.html's send()
  const realFetch = window.fetch.bind(window);
  window.fetch = function (url, opts) {
    if (url === '/api/send' && opts && opts.body) {
      try { const b = JSON.parse(opts.body); b.preset = presetSel.value || 'Default'; opts = { ...opts, body: JSON.stringify(b) }; if (b.chat_id) ls.set('preset:' + b.chat_id, b.preset); } catch (e) {}
    }
    return realFetch(url, opts);
  };

  /* ---------------- files (chat with files) ---------------- */
  const fileBar = mk('div', 'fx-files');
  // One native attach control in ui.html routes through addFiles.
  async function uploadFiles(files) {
    const id = ensureChat();
    for (const f of files) {
      const chip = mk('span', 'fx-chip busy', `${E(f.name)} <i>reading…</i>`); fileBar.append(chip);
      try {
        const r = await realFetch(`/api/files/upload?chat_id=${id}&name=${encodeURIComponent(f.name)}`, { method: 'POST', body: f }).then(r => r.json());
        if (r.error) { chip.className = 'fx-chip err'; chip.innerHTML = `${E(f.name)} <i>${E(r.error)}</i>`; setTimeout(() => chip.remove(), 6000); continue; }
      } catch (e) { chip.className = 'fx-chip err'; chip.innerHTML = `${E(f.name)} <i>failed</i>`; continue; }
      chip.remove();
    }
    drawFiles();
  }
  async function drawFiles() {
    fileBar.querySelectorAll('.fx-chip:not(.busy):not(.err)').forEach(c => c.remove());
    const id = chatId(); if (!id) return;
    const list = await fetch('/api/files?chat_id=' + id).then(r => r.json()).catch(() => []);
    for (const f of list) {
      const c = mk('span', 'fx-chip', `${icon('<path d="M14 3H6a2 2 0 00-2 2v14a2 2 0 002 2h12a2 2 0 002-2V9z"/><path d="M14 3v6h6"/>')}${E(f.name)} <i>${(f.chars / 1000).toFixed(0)}k chars</i><button title="Remove">✕</button>`);
      c.querySelector('button').onclick = async () => { await jpost('/api/files/remove', { chat_id: id, name: f.name }); drawFiles(); };
      fileBar.append(c);
    }
  }
  // drag/drop and paste: images keep going to ui.html, other files get uploaded as chat files
  const origAdd = window.addFiles;
  if (typeof origAdd === 'function') {
    window.addFiles = addFiles = function (files) {
      const all = [...files], imgs = all.filter(f => f.type.startsWith('image/')), docs = all.filter(f => !f.type.startsWith('image/'));
      if (imgs.length) origAdd(imgs);
      if (docs.length) uploadFiles(docs);
    };
  }

  /* ---------------- search + export ---------------- */
  const search = mk('input', 'fx-search'); search.placeholder = 'Search chats'; search.type = 'search';
  let st = null;
  search.oninput = () => {
    clearTimeout(st);
    st = setTimeout(async () => {
      const v = search.value.trim();
      if (!v) { loadChats(); return; }
      const res = await fetch('/api/search?q=' + encodeURIComponent(v)).then(r => r.json()).catch(() => []);
      const box = q('#chats'); box.innerHTML = '';
      if (!res.length) { box.append(mk('div', 'empty-side', 'No matches')); return; }
      for (const c of res) {
        const r = mk('div', 'ci fx-hit', `<span class="tag ${c.mode}">${c.mode.toUpperCase()}</span><span class="t">${E(c.title)}${c.snippet ? `<small>${E(c.snippet)}</small>` : ''}</span>`);
        r.onclick = () => openChat(c.id); box.append(r);
      }
    }, 200);
  };
  const exportBtn = mk('button', 'fx-topbtn', icon('<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>')); exportBtn.title = 'Export this chat (Markdown)';
  exportBtn.onclick = () => { if (!chatId() || !S.chat.messages || !S.chat.messages.length) return alert('Nothing to export yet.'); location.href = '/api/export/' + chatId(); };

  /* ---------------- side-by-side compare ---------------- */
  const cmpBtn = mk('button', 'fx-topbtn', icon('<rect x="3" y="4" width="8" height="16" rx="2"/><rect x="13" y="4" width="8" height="16" rx="2"/>')); cmpBtn.title = 'Compare two models side by side';
  const cmp = mk('div', 'fx-cmp', `<div class="fx-cmpbox">
    <div class="fx-cmphead"><b>Compare models</b><span>Same question to two models. They run one after the other so they don't fight over the GPU.</span><button class="fx-x">✕</button></div>
    <div class="fx-cols"><div class="fx-col"><select></select><div class="fx-out"></div><div class="fx-st"></div></div><div class="fx-col"><select></select><div class="fx-out"></div><div class="fx-st"></div></div></div>
    <div class="fx-cmpin"><textarea rows="2" placeholder="Ask both…"></textarea><button class="btn pri">RUN</button></div></div>`);
  document.body.append(cmp);
  const cols = [...cmp.querySelectorAll('.fx-col')], cmpTa = cmp.querySelector('textarea'), cmpRun = cmp.querySelector('.fx-cmpin button');
  cmp.querySelector('.fx-x').onclick = () => cmp.classList.remove('open');
  cmp.onclick = e => { if (e.target === cmp) cmp.classList.remove('open'); };
  cmpBtn.onclick = () => {
    cols.forEach((c, i) => {
      const s = c.querySelector('select'); const prev = ls.get('cmp' + i, null);
      s.innerHTML = S.models.map(m => `<option value="${E(m.name)}">${E((typeof label === 'function' ? label(m.name) + ' · ' : '') + short(m.name))}</option>`).join('');
      s.value = prev && S.models.some(m => m.name === prev) ? prev : (S.models[i] || {}).name;
      s.onchange = () => ls.set('cmp' + i, s.value);
    });
    cmp.classList.add('open'); cmpTa.focus();
  };
  cmpTa.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); cmpRun.click(); } };
  cmpRun.onclick = async () => {
    const text = cmpTa.value.trim(); if (!text || cmpRun.disabled) return;
    cmpRun.disabled = true;
    const txt = ['', ''];
    cols.forEach(c => { c.querySelector('.fx-out').innerHTML = ''; c.querySelector('.fx-st').textContent = 'Waiting…'; });
    const res = await realFetch('/api/compare', { method: 'POST', body: JSON.stringify({ text, models: cols.map(c => c.querySelector('select').value) }) });
    const rd = res.body.getReader(), dec = new TextDecoder(); let buf = '';
    for (;;) {
      const { value, done } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true });
      let i; while ((i = buf.indexOf('\n\n')) > -1) {
        const l = buf.slice(0, i); buf = buf.slice(i + 2); if (!l.startsWith('data: ')) continue;
        const ev = JSON.parse(l.slice(6)); if (ev.side == null) continue;
        const col = cols[ev.side], st = col.querySelector('.fx-st'), out = col.querySelector('.fx-out');
        if (ev.type === 'start') st.textContent = 'Loading model…';
        else if (ev.type === 'loaded') st.textContent = 'Writing…';
        else if (ev.type === 'token') { txt[ev.side] += ev.text; out.innerHTML = md(txt[ev.side]); out.scrollTop = 1e9; }
        else if (ev.type === 'stats') st.textContent = ev.tps + ' tok/s';
        else if (ev.type === 'error') st.textContent = 'Error: ' + ev.text;
      }
    }
    cmpRun.disabled = false;
  };

  /* ---------------- settings panes: memory + presets ---------------- */
  const nav = q('.snav'), body = q('.sbody');
  let memPane, prePane;
  if (nav && body) {
    const before = nav.querySelector('[data-p="perf"]');
    for (const [id, name] of [['memory', 'Memory'], ['presets', 'Presets']]) {
      const b = mk('button', null, name); b.dataset.p = id; b.onclick = () => showPane(id); nav.insertBefore(b, before);
    }
    memPane = mk('div', 'pane', `<h4>Memory</h4><p class="note" style="margin:0 0 10px">Short notes the AI keeps across chats (max ~300 words, so it barely uses context). It adds notes when you tell it something worth keeping. Edit or delete anything here.</p><div class="fx-mem"></div><div style="display:flex;gap:8px;margin-top:10px"><input type="text" class="fx-memin" placeholder="Add a note, e.g. I print at 0.30 mm layers"><button class="btn pri fx-memadd">Add</button></div><div class="note fx-memcount"></div>`);
    memPane.id = 'p-memory';
    prePane = mk('div', 'pane', `<h4>Presets</h4><p class="note" style="margin:0 0 10px">Saved instructions you can pick per chat from the box under the message bar.</p><div class="fx-pre"></div><button class="btn fx-preadd" style="margin-top:10px">New preset</button>`);
    prePane.id = 'p-presets';
    body.append(memPane, prePane);
    memPane.querySelector('.fx-memadd').onclick = async () => { const i = memPane.querySelector('.fx-memin'); if (!i.value.trim()) return; const m = await fetch('/api/memory').then(r => r.json()); m.push({ text: i.value.trim() }); await jpost('/api/memory', m); i.value = ''; drawMemory(); };
    memPane.querySelector('.fx-memin').onkeydown = e => { if (e.key === 'Enter') memPane.querySelector('.fx-memadd').click(); };
    prePane.querySelector('.fx-preadd').onclick = () => { presets.push({ name: 'New preset ' + presets.length, prompt: '' }); savePresets(); };
    q('#setBtn') && q('#setBtn').addEventListener('click', () => { drawMemory(); loadPresets(); });
  }
  async function drawMemory() {
    if (!memPane) return;
    const m = await fetch('/api/memory').then(r => r.json()).catch(() => []);
    const box = memPane.querySelector('.fx-mem'); box.innerHTML = m.length ? '' : '<p class="note">No notes yet.</p>';
    m.forEach((it, k) => {
      const r = mk('div', 'fx-memrow'); const inp = mk('input'); inp.type = 'text'; inp.value = it.text;
      inp.onchange = async () => { m[k].text = inp.value; await jpost('/api/memory', m); drawMemory(); };
      const x = mk('button', 'btn', 'Delete'); x.onclick = async () => { m.splice(k, 1); await jpost('/api/memory', m); drawMemory(); };
      r.append(inp, x); box.append(r);
    });
    const words = m.reduce((a, i) => a + i.text.split(/\s+/).length, 0);
    memPane.querySelector('.fx-memcount').textContent = `${words} / 300 words`;
  }
  async function savePresets() { presets = await jpost('/api/presets', presets); drawPresets(); drawPresetEditor(); }
  function drawPresetEditor() {
    if (!prePane) return;
    const box = prePane.querySelector('.fx-pre'); box.innerHTML = '';
    presets.forEach((p, k) => {
      const r = mk('div', 'fx-prerow');
      const n = mk('input'); n.type = 'text'; n.value = p.name; n.disabled = p.name === 'Default';
      const t = mk('textarea'); t.rows = 2; t.value = p.prompt; t.placeholder = p.name === 'Default' ? 'No extra instructions' : 'Instructions for the AI';
      t.disabled = p.name === 'Default';
      n.onchange = () => { presets[k].name = n.value; savePresets(); };
      t.onchange = () => { presets[k].prompt = t.value; savePresets(); };
      const x = mk('button', 'btn', 'Delete'); x.disabled = p.name === 'Default';
      x.onclick = () => { presets.splice(k, 1); savePresets(); };
      r.append(n, t, x); box.append(r);
    });
  }

  /* ---------------- code mode: color diffs in edit_file results ---------------- */
  new MutationObserver(() => {
    qa('details.tool').forEach(d => {
      if (d.dataset.fx) return;
      const tn = d.querySelector('.tn'), pre = d.querySelector('pre');
      if (!tn || !pre) return;
      d.dataset.fx = 1;
      if (tn.textContent === 'edit_file') {
        pre.innerHTML = pre.textContent.split('\n').map(l => `<span class="${l.startsWith('+') && !l.startsWith('+++') ? 'fx-add' : l.startsWith('-') && !l.startsWith('---') ? 'fx-del' : l.startsWith('@@') ? 'fx-hunk' : ''}">${E(l)}</span>`).join('\n');
        d.open = true;
      }
    });
  }).observe(document.body, { childList: true, subtree: true });

  /* ---------------- mount ---------------- */
  const chats = q('#chats'); if (chats) chats.parentNode.insertBefore(search, chats);
  const picker = q('#top .picker'); if (picker) { picker.parentNode.insertBefore(cmpBtn, picker); picker.parentNode.insertBefore(exportBtn, picker); }
  const box = q('#comp .box'); if (box) box.parentNode.insertBefore(fileBar, box);

  const opts = q('#comp .opts'); if (opts) { const w = mk('span', 'fx-presetwrap', 'PRESET'); w.append(presetSel); opts.insertBefore(w, opts.querySelector('.keys')); }

  // keep file chips and preset in sync when switching chats
  if (typeof openChat === 'function') {
    const o = openChat;
    window.openChat = openChat = async function (id) { await o(id); search.value && (search.value = ''); preset = ls.get('preset:' + id, 'Default'); drawPresets(); drawFiles(); };
  }
  if (typeof newChat === 'function') {
    const n = newChat;
    window.newChat = newChat = function () { n(); fileBar.innerHTML = ''; preset = ls.get('preset', 'Default'); drawPresets(); };
  }
  loadPresets();
  setTimeout(drawFiles, 1500);
})();
