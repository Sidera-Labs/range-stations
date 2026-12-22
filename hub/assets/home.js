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
  // The next monthly live event (from the server's schedule), shown above "Suggested next".
  (async () => {
    const el = document.getElementById('monthly'); if (!el) return;
    try {
      const j = await (await fetch('/api/event/next', { credentials: 'omit' })).json(); const e = j && j.event; if (!e) return;
      const x = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      const when = e.state === 'live' ? (es ? '¡En vivo ahora!' : 'Live right now!') : x(e.when).replace('Arizona time', es ? 'hora de Arizona' : 'Arizona time');
      el.innerHTML = `<div class="nextcard" style="--c:#ffb020"><div><div class="kick" style="color:#ffb020">${es ? 'Evento mensual en vivo' : 'Monthly live event'}</div>` +
        `<h3>${x(e.name)}</h3><p>${when}${e.storylines.length ? ' · ' + x(e.storylines.join(', ')) : ''} · ${es ? 'código' : 'code'} <b>${x(e.code)}</b></p></div>` +
        `<div class="btns"><a class="btn solid" style="--c:#ffb020" href="/event/join/?code=${encodeURIComponent(e.code)}">&gt; ${es ? 'unirme' : 'join'}</a></div></div>`;
      el.hidden = false;
    } catch (err) {}
  })();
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
