// Learning home: each career's lesson and mission progress (saved in this browser; synced for signed-in players),
// plus the "Suggested next" card (assets/next.js). Works on the English home (/) and the Spanish one (/es/).
(() => {
  const es = (document.documentElement.lang || '').startsWith('es');
  const S = es ? { ms: (d, t) => `misiones ${d}/${t}`, done: s => `lección hecha (${s.score}/${s.of})`, no: 'lección: sin empezar' }
               : { ms: (d, t) => `missions ${d}/${t}`, done: s => `lesson done (${s.score}/${s.of})`, no: 'lesson: not started' };
  async function render() {
    let prog;
    if (window.RangeNext) {
      const r = await RangeNext.render(document.getElementById('next'), es ? '../' : '');
      prog = r && r.prog;
      // When "Suggested next" is already the career quiz, hide the fixed quiz box so the page doesn't show it twice.
      const box = document.querySelector('.box.start');
      if (box) box.style.display = r && r.pick && r.pick.type === 'quiz' ? 'none' : '';
    }
    if (!prog) {
      const read = k => { try { return JSON.parse(localStorage.getItem(k) || '{}') || {}; } catch (e) { return {}; } };
      prog = { P: read('ms_progress'), L: read('lesson_done') };
    }
    const P = prog.P, L = prog.L;
    document.querySelectorAll('.career').forEach(card => {
      const ids = card.dataset.ids.split(' ').filter(Boolean), done = ids.filter(id => P[id]).length;
      const les = L[card.dataset.lesson];
      card.querySelector('.ms').textContent = S.ms(done, ids.length);
      card.querySelector('.ms').classList.toggle('done', done && done === ids.length);
      const ls = card.querySelector('.ls');
      ls.textContent = les ? S.done(les) : S.no;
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
  if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  render();
})();
