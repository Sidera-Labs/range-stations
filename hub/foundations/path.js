// Foundations overview: tick the steps whose quick check is finished (lesson_done["f-<id>"]) and show the account bar.
(() => {
  let L = {}; try { L = JSON.parse(localStorage.getItem('lesson_done') || '{}') || {}; } catch (e) {}
  const ol = document.getElementById('fpath'); if (!ol) return;
  ol.querySelectorAll('li[data-f]').forEach(li => { const d = L[li.dataset.f]; if (d) { const s = li.querySelector('.st'); s.textContent = '✓ ' + ol.dataset.done + ' ' + d.score + '/' + d.of; s.classList.add('ok'); } });
  const acct = document.getElementById('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); if (RA.wire) RA.wire(acct); }
})();
