(() => {
  const boost = document.querySelector('#boostSetting').closest('.row');
  const row = document.createElement('div');
  row.className = 'row';
  row.innerHTML = `<label for="keepOnClose">Keep models loaded after closing<small role="status"></small></label>
    <select id="keepOnClose" aria-label="Keep models loaded after closing" disabled>
      <option value="off">Never</option>
      <option value="15m">15 minutes</option>
      <option value="1h">1 hour</option>
      <option value="session">Until shutdown</option>
    </select>`;
  boost.after(row);
  const select = row.querySelector('select'), status = row.querySelector('small');
  let saved = 'off';
  async function sync(write) {
    select.disabled = true;
    status.textContent = '';
    try {
      const r = await fetch('/api/retention', write
        ? {method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({choice:select.value})}
        : {cache:'no-store'});
      if (!r.ok) throw Error();
      const {choice} = await r.json();
      if (![...select.options].some(o => o.value === choice)) throw Error();
      saved = choice;
    } catch {
      status.textContent = write ? 'Couldn’t save. Try again.' : 'Couldn’t read this setting.';
    } finally {
      select.value = saved;
      select.disabled = false;
    }
  }
  select.onchange = () => sync(true);
  sync(false);
})();
