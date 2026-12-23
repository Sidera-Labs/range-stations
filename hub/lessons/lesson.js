// Lesson quick check: instant feedback per question; a finished check marks the lesson done in this browser.
// Works for the English lessons and the Spanish ones (<html lang="es">); both save to the same `lesson_done` key.
(() => {
  const form = document.getElementById('quiz'); if (!form) return;
  const es = document.documentElement.lang === 'es';
  const T = es
    ? { ok: 'Correcto.', no: 'No exactamente.', all: 'Buen trabajo. Ya estás listo para las misiones.', some: 'Revisa las respuestas de arriba y luego intenta las misiones.', of: 'correctas' }
    : { ok: 'Correct.', no: 'Not quite.', all: 'Nice work. You\'re ready for the missions.', some: 'Review the answers above, then give the missions a try.', of: 'correct' };
  const acct = document.getElementById('acct');
  if (acct && window.RA) {
    if (!es) acct.innerHTML = RA.barHTML();
    else {
      const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      acct.innerHTML = RA.signedIn()
        ? `<span class="acct">sesión de <b>${esc(RA.user)}</b> · <a href="/account/leaderboard.html">clasificación</a> · <a href="#" data-logout>salir</a></span>`
        : `<span class="acct">invitado · <a href="/account/?next=${encodeURIComponent(location.pathname)}">inicia sesión para guardar tu puntaje</a></span>`;
      if (RA.wire) RA.wire(acct);
    }
  }
  const qs = [...form.querySelectorAll('.q')], score = document.getElementById('score');
  form.addEventListener('change', e => {
    const q = e.target.closest('.q'); if (!q || q.classList.contains('answered')) return;
    const right = e.target.value === q.dataset.a;
    q.classList.add('answered', right ? 'right' : 'wrong');
    q.querySelector('.why b').textContent = right ? T.ok : T.no;
    q.querySelectorAll('input').forEach(i => { i.disabled = true; });
    q.querySelectorAll('label')[+q.dataset.a].style.borderColor = 'var(--gr)';
    if (!right) e.target.closest('label').style.borderColor = '#ff4d5e';
    const answered = qs.filter(x => x.classList.contains('answered')), ok = qs.filter(x => x.classList.contains('right')).length;
    if (answered.length === qs.length) {
      score.textContent = `> ${ok}/${qs.length} ${T.of}. ` + (ok === qs.length ? T.all : T.some);
      try {
        const L = JSON.parse(localStorage.getItem('lesson_done') || '{}');
        const prev = L[form.dataset.lesson];
        if (!prev || ok >= prev.score) L[form.dataset.lesson] = { score: ok, of: qs.length };
        localStorage.setItem('lesson_done', JSON.stringify(L));
        const id = form.dataset.lesson;
        if (!id.startsWith('f-')) {                 // a career lesson: its spaced review comes back in 3 days
          if (window.RA && RA.signedIn()) RA.api('/review/start', 'POST', { career: id }).catch(() => {});
          else { const R = JSON.parse(localStorage.getItem('review_v1') || '{}'); if (!R[id]) { R[id] = { stage: 0, due: Date.now() / 1000 + 3 * 86400 }; localStorage.setItem('review_v1', JSON.stringify(R)); } }
        } else if (window.RA && RA.signedIn() && ['internet', 'passwords', 'scams', 'privacy', 'deepfakes', 'apps', 'code', 'permission'].every(k => L['f-' + k])) {
          RA.api('/badge/claim', 'POST', { badge: 'found' }).catch(() => {});   // all eight foundations done
        }
      } catch (e) {}
    }
  });
})();
