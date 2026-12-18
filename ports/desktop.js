// The native frame handles move, resize and close. No VM on these targets.
(() => {
  const style = document.createElement('style');
  style.textContent = '#vmWatch,#vmTerm,[data-m="vm"],[data-p="vm"],#p-vm,.row:has([data-path="vm"]),#seg {display:none!important}';
  document.head.append(style);
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || link.hasAttribute('download') || link.protocol === 'blob:' || link.getAttribute('href').startsWith('#')) return;
    event.preventDefault();
    if (/^https?:$/.test(link.protocol)) window.open(link.href, '_blank', 'noopener');
  }, true);
  if (/Mac/.test(navigator.platform)) {
    const mic = document.getElementById('mic');
    if (mic) mic.title = 'Dictate (Cmd+D)';
    for (const node of document.querySelectorAll('small, kbd')) {
      if (!node.childElementCount && node.textContent.includes('Ctrl+D')) node.textContent = node.textContent.replace('Ctrl+D','Cmd+D');
    }
    document.addEventListener('keydown', event => {
      if (event.metaKey && !event.altKey && event.key.toLowerCase() === 'd') {
        event.preventDefault();
        toggleMic();
      }
    });
  }
})();
