// Learning home: show each career's lesson and mission progress (saved in this browser; synced for signed-in players).
(() => {
  const read = k => { try { return JSON.parse(localStorage.getItem(k) || '{}'); } catch (e) { return {}; } };
  async function render() {
    const P = read('ms_progress'), L = read('lesson_done');
    if (window.RA && RA.signedIn()) {                    // signed in: count missions solved on any device
      try { const me = await RA.me(); if (me && me.missions) me.missions.forEach(id => { P[id] = true; }); } catch (e) {}
    }
    document.querySelectorAll('.career').forEach(card => {
      const ids = card.dataset.ids.split(' ').filter(Boolean), done = ids.filter(id => P[id]).length;
      const les = L[card.dataset.lesson];
      card.querySelector('.ms').textContent = `missions ${done}/${ids.length}`;
      card.querySelector('.ms').classList.toggle('done', done && done === ids.length);
      const ls = card.querySelector('.ls');
      ls.textContent = les ? `lesson done (${les.score}/${les.of})` : 'lesson: not started';
      ls.classList.toggle('done', !!les);
      card.querySelector('.bar i').style.width = (ids.length ? Math.round(100 * done / ids.length) : 0) + '%';
      card.dataset.state = done || les ? 'progress' : 'new';
    });
  }
  document.querySelectorAll('.filters button').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('.filters button').forEach(x => x.setAttribute('aria-pressed', x === b));
    const f = b.dataset.f;
    document.querySelectorAll('.career').forEach(card => {
      const show = f === 'all' || (f === 'start' && +card.dataset.n <= 5) || card.dataset.state === f;
      card.hidden = !show;
    });
  }));
  const acct = document.getElementById('acct');
  if (acct && window.RA) acct.innerHTML = RA.barHTML();
  render();
})();
