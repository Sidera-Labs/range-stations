// Spaced review: a career comes back for a 3-question check 3 days after you start it, then 7 days later, then 21.
// Signed-in players save on the server; guests save in this browser (localStorage "review_v1").
(() => {
  const ES = document.documentElement.lang === 'es', DAYS = [3, 7, 21], KEY = 'review_v1', root = document.getElementById('review');
  const D = window.REVIEW[ES ? 'es' : 'en'];
  const T = ES ? { ready: n => n === 1 ? '1 repaso listo' : `${n} repasos listos`, none: 'No hay repasos listos ahora. Vuelve en unos días.', start: 'Termina una lección o resuelve una misión de una carrera y su repaso aparecerá aquí en 3 días.',
      stage: s => `repaso ${s + 1} de 3`, go: 'empezar', next: d => `siguiente: ${d}`, done: '✓ dominada', check: 'revisar', ok: 'Correcto.', no: 'No exactamente.',
      pass: 'Bien hecho. Esta carrera volverá más adelante para que no se te olvide.', fail: 'Repasa las explicaciones. Esta carrera volverá mañana.', back: 'volver a la lista', upcoming: 'Próximos', mastered: 'Dominadas',
      days: n => n <= 0 ? 'hoy' : n === 1 ? 'mañana' : `en ${n} días`, guest: 'Estás como invitado: tus repasos se guardan solo en este navegador. Inicia sesión para guardarlos en tu cuenta.' }
    : { ready: n => n === 1 ? '1 review ready' : `${n} reviews ready`, none: 'No reviews are ready right now. Come back in a few days.', start: 'Finish a lesson or solve a mission in any career, and its review will show up here in 3 days.',
      stage: s => `review ${s + 1} of 3`, go: 'start', next: d => `next: ${d}`, done: '✓ mastered', check: 'check', ok: 'Correct.', no: 'Not quite.',
      pass: 'Nice work. This career will come back later so it sticks.', fail: 'Read the explanations. This career will come back tomorrow.', back: 'back to the list', upcoming: 'Coming up', mastered: 'Mastered',
      days: n => n <= 0 ? 'today' : n === 1 ? 'tomorrow' : `in ${n} days`, guest: "You're a guest: your reviews are saved only in this browser. Sign in to keep them in your account." };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const signed = () => window.RA && RA.signedIn();
  const local = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } };
  const saveLocal = d => { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {} };
  async function list() {
    const t = Date.now() / 1000;
    if (signed()) { try { const r = await RA.api('/review'); if (r && r.ok) return r.items; } catch (e) {} }
    const L = local(); return Object.keys(L).map(c => ({ career: c, stage: L[c].stage, due: L[c].due, ready: L[c].stage < 3 && L[c].due <= t, done: L[c].stage >= 3 }));
  }
  async function finish(career, right, of) {
    if (signed()) { try { await RA.api('/review/done', 'POST', { career, right, of }); return; } catch (e) {} }
    const L = local(), r = L[career]; if (!r) return; const t = Date.now() / 1000;
    if (right * 3 >= of * 2) { r.stage += 1; r.due = t + (r.stage < 3 ? DAYS[r.stage] * 86400 : 0); } else r.due = t + 86400;
    saveLocal(L);
  }
  function pick(career, stage) {
    const c = D[career]; if (stage === 0) return c.review.slice(0, 3);
    if (stage === 1) return c.lesson.slice().sort(() => Math.random() - .5).slice(0, 3);
    return c.review.concat(c.lesson).sort(() => Math.random() - .5).slice(0, 3);
  }
  async function show() {
    const items = (await list()).filter(x => D[x.career]), t = Date.now() / 1000;
    const ready = items.filter(x => x.ready), up = items.filter(x => !x.ready && !x.done).sort((a, b) => a.due - b.due), done = items.filter(x => x.done);
    const card = x => `<li style="--c:${D[x.career].color}"><b>${esc(D[x.career].title)}</b><span class="small">${x.done ? T.done : T.stage(x.stage)}</span>` +
      (x.ready ? `<button class="btn solid" data-c="${x.career}" data-s="${x.stage}">${T.go}</button>` : x.done ? '' : `<span class="small">${T.next(T.days(Math.ceil((x.due - t) / 86400)))}</span>`) + '</li>';
    root.innerHTML = (signed() ? '' : `<p class="small">${T.guest}</p>`) + `<h2>${ready.length ? T.ready(ready.length) : T.none}</h2>` +
      (ready.length ? `<ul class="rl">${ready.map(card).join('')}</ul>` : `<p>${T.start}</p>`) +
      (up.length ? `<h2>${T.upcoming}</h2><ul class="rl">${up.map(card).join('')}</ul>` : '') + (done.length ? `<h2>${T.mastered}</h2><ul class="rl">${done.map(card).join('')}</ul>` : '');
    root.querySelectorAll('button[data-c]').forEach(b => b.addEventListener('click', () => quiz(b.dataset.c, +b.dataset.s)));
  }
  function quiz(career, stage) {
    const qs = pick(career, stage);
    root.innerHTML = `<h2>${esc(D[career].title)} · ${T.stage(stage)}</h2><form id="rq">` + qs.map((q, n) => `<fieldset class="q" data-a="${q.a}"><p>${n + 1}. ${q.q}</p>` +
      q.o.map((o, k) => `<label><input type="radio" name="q${n}" value="${k}">${o}</label>`).join('') + `<div class="why"><b></b> ${q.w}</div></fieldset>`).join('') +
      `</form><p id="rs" role="status" aria-live="polite"></p><p><button class="btn" id="back" type="button">${T.back}</button></p>`;
    const f = document.getElementById('rq'), all = [...f.querySelectorAll('.q')];
    f.addEventListener('change', async e => {
      const q = e.target.closest('.q'); if (!q || q.classList.contains('answered')) return;
      const right = e.target.value === q.dataset.a; q.classList.add('answered', right ? 'right' : 'wrong');
      q.querySelector('.why b').textContent = right ? T.ok : T.no; q.querySelectorAll('input').forEach(i => { i.disabled = true; });
      q.querySelectorAll('label')[+q.dataset.a].style.borderColor = 'var(--gr)'; if (!right) e.target.closest('label').style.borderColor = '#ff4d5e';
      if (all.every(x => x.classList.contains('answered'))) {
        const ok = all.filter(x => x.classList.contains('right')).length;
        await finish(career, ok, all.length);
        document.getElementById('rs').textContent = `> ${ok}/${all.length}. ` + (ok * 3 >= all.length * 2 ? T.pass : T.fail);
      }
    });
    document.getElementById('back').addEventListener('click', show);
  }
  window.ReviewStart = function (career) {     // used by the lesson pages
    if (!D[career]) return;
    if (signed()) { RA.api('/review/start', 'POST', { career }).catch(() => {}); return; }
    const L = local(); if (!L[career]) { L[career] = { stage: 0, due: Date.now() / 1000 + DAYS[0] * 86400 }; saveLocal(L); }
  };
  window.ReviewReady = async () => (await list()).filter(x => x.ready && D[x.career]).length;
  if (root) {
    const acct = document.getElementById('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); if (RA.wire) RA.wire(acct); }
    show();
  }
})();
