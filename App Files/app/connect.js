/* AI App: Settings panes for Connections (Google), Vault (write-only secrets) and Scheduled tasks. */
(function () {
  const q = s => document.querySelector(s);
  const mk = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
  const E = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const jget = u => fetch(u).then(r => r.json());
  const jpost = (u, b) => fetch(u, { method: 'POST', body: typeof b === 'string' ? b : JSON.stringify(b || {}) }).then(r => r.json());
  const nav = q('.snav'), body = q('.sbody');
  if (!nav || !body) return;
  const LEVELS = [['always', 'Always ask'], ['writes', 'Ask for sends & deletes'], ['never', 'Never ask']];
  const levelSel = (val, on) => { const s = mk('select'); s.innerHTML = LEVELS.map(([v, l]) => `<option value="${v}">${l}</option>`).join(''); s.value = val || 'writes'; s.onchange = () => on(s.value); return s; };

  const style = mk('style', null, `
    .cx-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto auto auto;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}
    .cx-row b{font-weight:600}.cx-row small{display:block;color:var(--faint);font-size:12px}
    .cx-row select,.cx-add input,.cx-add select,.cx-json{background:var(--bg);border:1px solid var(--line2);border-radius:8px;padding:6px 9px;color:var(--text);font:13px var(--body);outline:0}
    .cx-add{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}
    .cx-add .full{grid-column:1/-1}
    .cx-json{width:100%;min-height:90px;font:12px var(--mono);resize:vertical}
    .cx-steps{margin:8px 0 0 18px;padding:0;font-size:13px;line-height:1.7;color:var(--dim)}
    .cx-steps code{font:12px var(--mono);background:var(--panel2);padding:1px 4px;border-radius:4px}
    .cx-ok{color:var(--ok)}.cx-bad{color:var(--err)}
    .cx-chk{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--dim);white-space:nowrap}`);
  document.head.append(style);

  const before = nav.querySelector('[data-p="perf"]') || null;
  const pane = (id, label, html) => {
    const b = mk('button', null, label); b.dataset.p = id; b.onclick = () => { showPane(id); draw[id](); }; nav.insertBefore(b, before);
    const p = mk('div', 'pane', html); p.id = 'p-' + id; body.append(p); return p;
  };

  /* ---------------- Connections (Google) ---------------- */
  const conn = pane('connections', 'Connections', `<h4>Connections</h4>
    <div class="row"><label>Google<small>Gmail, Docs, Sheets, Drive</small></label><div><span class="cx-gstat">checking…</span></div></div>
    <div class="row"><label>Permission level<small>When the AI must ask you first.</small></label><div class="cx-glevel"></div></div>
    <div class="cx-gsetup"></div>`);
  async function drawConn() {
    const s = await jget('/api/google/status').catch(() => ({}));
    const st = conn.querySelector('.cx-gstat'); st.innerHTML = '';
    if (s.connected) {
      st.innerHTML = '<span class="cx-ok">Connected</span> ';
      const re = mk('button', 'btn', 'Reconnect'); re.onclick = connect; st.append(re);
    } else if (s.client) {
      const b = mk('button', 'btn pri', 'Connect Google'); b.onclick = connect; st.append(b);
    } else st.innerHTML = '<span class="cx-bad">One-time setup needed (below)</span>';
    const lv = conn.querySelector('.cx-glevel'); lv.innerHTML = '';
    if (s.connected) lv.append(levelSel(s.level, v => jpost('/api/vault/set', { name: 'GOOGLE', level: v })));
    else lv.innerHTML = '<span class="note">Available after connecting.</span>';
    const su = conn.querySelector('.cx-gsetup');
    su.innerHTML = s.client ? '<p class="note">Google app ID is set up. Click Connect: your browser opens, pick your account, press Continue, done.</p>' : `
      <p class="note" style="margin-top:14px"><b>One-time setup (~10 min).</b> Google needs your own app ID before the Connect button works (Claude and Codex ship with theirs).</p>
      <ol class="cx-steps">
        <li>Go to <code>console.cloud.google.com</code>, create a project (any name, e.g. "AI App").</li>
        <li>APIs &amp; Services &gt; Library: enable <b>Gmail API</b>, <b>Google Docs API</b>, <b>Google Sheets API</b>, <b>Google Drive API</b>.</li>
        <li>OAuth consent screen (Google Auth Platform): External, app name "AI App", your email. Under <b>Audience</b>, add yourself as a test user, then click <b>Publish app</b> (otherwise sign-ins expire every 7 days). Skip verification.</li>
        <li>Clients &gt; Create client &gt; type <b>Desktop app</b> &gt; Create &gt; <b>Download JSON</b>.</li>
        <li>Open that file, copy everything, paste it below, Save. Then click Connect (Google will say "unverified app": Advanced &gt; Continue, it's your own app).</li>
      </ol>
      <textarea class="cx-json" placeholder='{"installed":{"client_id":"…","client_secret":"…",…}}'></textarea>
      <div style="margin-top:8px"><button class="btn pri cx-save">Save app ID</button> <span class="note cx-msg"></span></div>`;
    const sv = su.querySelector('.cx-save');
    if (sv) sv.onclick = async () => {
      const r = await jpost('/api/google/client', su.querySelector('.cx-json').value.trim()).catch(e => ({ error: e.message }));
      su.querySelector('.cx-msg').textContent = r.error || 'Saved.'; if (!r.error) drawConn();
    };
  }
  async function connect(e) {
    const b = e.target; b.disabled = true; b.textContent = 'Waiting for browser…';
    const r = await jpost('/api/google/connect').catch(err => ({ error: err.message }));
    b.disabled = false; if (r.error) alert(r.error); drawConn();
  }

  /* ---------------- Vault ---------------- */
  const vault = pane('vault', 'Vault', `<h4>Vault</h4>
    <p class="note" style="margin:0 0 10px">Passwords, API keys and tokens. Encrypted with your Windows account and <b>write-only</b>: nothing (not you, not the AI) can view a value here. The AI uses them by name, e.g. <code>{{secret:DISCORD_BOT}}</code>, and they're scrubbed from anything it reads back.</p>
    <div class="cx-list"></div>
    <div class="cx-add">
      <input class="cx-n" placeholder="Name (e.g. DISCORD_BOT)">
      <input class="cx-v" type="password" placeholder="Value (hidden)" autocomplete="new-password">
      <input class="cx-note full" placeholder="Note for the AI (e.g. token for my music bot)">
      <div class="cx-lv"></div>
      <label class="cx-chk"><input type="checkbox" class="cx-sh"> Allow in commands (less safe)</label>
      <div class="full"><button class="btn pri cx-addb">Save secret</button> <span class="note cx-vmsg"></span></div>
    </div>`);
  let newLevel = 'writes';
  vault.querySelector('.cx-lv').append(levelSel('writes', v => newLevel = v));
  vault.querySelector('.cx-addb').onclick = async () => {
    const n = vault.querySelector('.cx-n'), v = vault.querySelector('.cx-v'), note = vault.querySelector('.cx-note');
    if (!n.value.trim() || !v.value) { vault.querySelector('.cx-vmsg').textContent = 'Name and value are required.'; return; }
    const r = await jpost('/api/vault/set', { name: n.value.trim(), value: v.value, level: newLevel, shell: vault.querySelector('.cx-sh').checked, note: note.value });
    v.value = ''; vault.querySelector('.cx-vmsg').textContent = r.error || 'Saved.';
    if (!r.error) { n.value = ''; note.value = ''; drawVault(); }
  };
  async function drawVault() {
    const list = vault.querySelector('.cx-list'); list.innerHTML = '';
    const items = await jget('/api/vault').catch(() => []);
    if (!items.length) { list.append(mk('p', 'note', 'No secrets yet.')); return; }
    for (const it of items) {
      const r = mk('div', 'cx-row', `<div><b>${E(it.name)}</b><small>${E(it.note || (it.kind === 'connection' ? 'connection' : '••••••••'))}</small></div>`);
      r.append(levelSel(it.level, v => jpost('/api/vault/set', { name: it.name, level: v })));
      const sh = mk('label', 'cx-chk', `<input type="checkbox" ${it.shell ? 'checked' : ''}> Commands`);
      sh.querySelector('input').onchange = e => jpost('/api/vault/set', { name: it.name, shell: e.target.checked });
      const rp = mk('button', 'btn', 'Replace');
      rp.onclick = async () => { const v = prompt(`New value for ${it.name} (it won't be shown again):`); if (v) { await jpost('/api/vault/set', { name: it.name, value: v }); drawVault(); } };
      const del = mk('button', 'btn', 'Delete');
      del.onclick = async () => { if (confirm(`Delete ${it.name}?`)) { await jpost('/api/vault/delete', { name: it.name }); drawVault(); } };
      r.append(it.kind === 'connection' ? mk('span') : sh, it.kind === 'connection' ? mk('span') : rp, del);
      list.append(r);
    }
  }

  /* ---------------- Scheduled tasks ---------------- */
  const sched = pane('scheduled', 'Scheduled', `<h4>Scheduled tasks</h4>
    <p class="note" style="margin:0 0 10px">Tasks the AI scheduled (ask it: "every morning at 8, check my unread email and summarize"). They run while the app is open, can't get approvals, and pop a notification when done. Results appear as [Scheduled] chats.</p>
    <div class="cx-tasks"></div>`);
  async function drawSched() {
    const box = sched.querySelector('.cx-tasks'); box.innerHTML = '';
    const ts = await jget('/api/tasks').catch(() => []);
    if (!ts.length) { box.append(mk('p', 'note', 'No scheduled tasks yet.')); return; }
    for (const t of ts) {
      const r = mk('div', 'cx-row', `<div><b>${E(t.name)}</b><small>${E(t.when)} · next ${E(t.next || '—')} · last ${E(t.last || 'never')} · ${E((t.mode || 'pc').toUpperCase())}</small></div>`);
      const en = mk('label', 'cx-chk', `<input type="checkbox" ${t.enabled ? 'checked' : ''}> On`);
      en.querySelector('input').onchange = async e => { await jpost('/api/tasks/toggle', { id: t.id, enabled: e.target.checked }); drawSched(); };
      const run = mk('button', 'btn', 'Run now'); run.onclick = async () => { await jpost('/api/tasks/run', { id: t.id }); run.textContent = 'Started'; };
      const view = mk('button', 'btn', 'Prompt'); view.onclick = () => alert(t.prompt);
      const del = mk('button', 'btn', 'Delete'); del.onclick = async () => { if (confirm(`Delete "${t.name}"?`)) { await jpost('/api/tasks/delete', { id: t.id }); drawSched(); } };
      r.append(en, view, run, del); box.append(r);
    }
  }

  const draw = { connections: drawConn, vault: drawVault, scheduled: drawSched };
})();
