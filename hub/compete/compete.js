// Competition prep: fills in "x/4" next to each practice item from the progress in this browser (or the account).
(async () => {
  'use strict';
  const RN = window.RangeNext; if (!RN || !window.MISSIONS) return;
  const acct = document.getElementById('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  const { P } = await RN.progress(), by = {}; window.MISSIONS.tracks.forEach(t => by[t.id] = t);
  document.querySelectorAll('.prep').forEach(box => {
    let d = 0, n = 0;
    box.querySelectorAll('[data-t]').forEach(a => {
      const ids = a.dataset.t.split(' ').flatMap(t => by[t].challenges.map(c => c.id)), k = ids.filter(i => P[i]).length; d += k; n += ids.length;
      const s = a.parentNode.querySelector('.ct'); s.textContent = `${k === ids.length ? '✓ ' : ''}${k}/${ids.length}`; s.classList.toggle('done', k === ids.length);
    });
    box.querySelector('.bar i').style.width = Math.round(100 * d / n) + '%'; box.querySelector('.tot').textContent = `${d}/${n}`;
  });
})();
