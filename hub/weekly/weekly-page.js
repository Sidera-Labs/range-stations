// Weekly challenge: one new mini-puzzle every Monday (cycles through the list), plus an archive of past weeks.
// Answers are checked in the browser against SHA-256 hashes; signed-in players also send the solve to the
// server for points. Solves are remembered in this browser under "weekly_done".
(() => {
  'use strict';
  const W = window.WEEKLY, ES = window.WEEKLY_ES || null, $ = id => document.getElementById(id);
  if (!W || !W.challenges || !W.challenges.length) return;
  const es = !!ES && (document.documentElement.lang || '').startsWith('es');
  const S = es ? {
    week: n => `Semana ${n}`, thisWeek: 'Reto de esta semana', next: d => d === 1 ? 'Nuevo reto mañana.' : `Nuevo reto en ${d} días (cada lunes).`,
    first: d => `La semana 1 empieza el ${d}. Puedes probar este reto desde ya.`, answer: 'Tu respuesta', check: 'revisar',
    hint: 'Ver una pista', why: 'Por qué importa', solved: 'Resuelto', ok: '¡Correcto! Buen trabajo.', okPts: '¡Correcto! +150 puntos en tu cuenta.',
    okGuest: '¡Correcto! Inicia sesión la próxima vez para ganar puntos.', bad: 'Todavía no. Inténtalo de nuevo o abre la pista.', empty: 'Escribe una respuesta primero.',
    archive: 'Semanas anteriores', none: 'Aún no hay semanas anteriores. ¡Vuelve el próximo lunes!', count: (d, t) => `${d} de ${t} retos semanales resueltos`
  } : {
    week: n => `Week ${n}`, thisWeek: "This week's challenge", next: d => d === 1 ? 'New challenge tomorrow.' : `New challenge in ${d} days (every Monday).`,
    first: d => `Week 1 starts ${d}. You can try this one already.`, answer: 'Your answer', check: 'check',
    hint: 'Show a hint', why: 'Why it matters', solved: 'Solved', ok: 'Correct! Nice work.', okPts: 'Correct! +150 points on your account.',
    okGuest: 'Correct! Sign in next time to earn points for it.', bad: 'Not yet. Try again, or open the hint.', empty: 'Type an answer first.',
    archive: 'Past weeks', none: 'No past weeks yet. Come back next Monday!', count: (d, t) => `${d} of ${t} weekly challenges solved`
  };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;' }[c]));
  const norm = s => { s = String(s).trim().toLowerCase(); const m = s.match(/^range\s*\{(.*)\}$/s); if (m) s = m[1]; return s.replace(/[_\-]+/g, ' ').replace(/\s+/g, ' ').trim(); };
  async function sha(s) { const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join(''); }
  let done = {}; try { done = JSON.parse(localStorage.getItem('weekly_done') || '{}') || {}; } catch (e) {}
  const save = () => { try { localStorage.setItem('weekly_done', JSON.stringify(done)); } catch (e) {} };

  // Which week is it? Week 1 begins on W.start (a Monday, local time).
  const [y, mo, d] = W.start.split('-').map(Number), start = new Date(y, mo - 1, d), today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((today - start) / 86400000), n = W.challenges.length;
  const week = days < 0 ? 0 : Math.floor(days / 7);            // 0-based week number since the start
  const cur = week % n, released = Math.min(week + 1, n);
  const nextIn = days < 0 ? -days : 7 - (days % 7);
  const text = c => (es && ES[c.id]) ? Object.assign({}, c, ES[c.id]) : c;

  function card(c, num) {
    const t = text(c), isDone = !!done[c.id];
    return `<article class="wk${isDone ? ' solved' : ''}" id="${c.id}" aria-labelledby="h-${c.id}">
<div class="wkh"><span class="kick">${esc(S.week(num))}</span>${isDone ? `<span class="okmark">&#10003; ${S.solved}</span>` : ''}</div>
<h3 id="h-${c.id}">${esc(t.title)}</h3><div class="task">${t.task}</div>
<details class="hint"><summary>${S.hint}</summary><p>${t.hint}</p></details>
<form class="ans" data-id="${c.id}" novalidate><label for="a-${c.id}">${S.answer}</label>
<div class="row"><input id="a-${c.id}" name="a" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="200"><button type="submit">${S.check}</button></div>
<p class="msg" role="status" aria-live="polite"></p></form>
<div class="why"${isDone ? '' : ' hidden'}><b>${S.why}:</b> ${t.why}</div></article>`;
  }

  function weekNumOf(idx) {           // the most recent week number (1-based) in which challenge idx was released
    let w = week; while (w >= 0 && w % n !== idx) w--; return w + 1;
  }

  function render() {
    const c = W.challenges[cur];
    const fmt = start.toLocaleDateString(es ? 'es' : 'en', { weekday: 'long', month: 'long', day: 'numeric' });
    $('wkcur').innerHTML = `<p class="when">${days < 0 ? S.first(fmt) : S.next(nextIn)}</p>` + card(c, week + 1);
    const past = [];
    for (let k = 1; k < released; k++) past.push((cur - k + n) % n);
    $('wkpast').innerHTML = past.length ? past.map(i => `<details class="past"><summary>${esc(S.week(weekNumOf(i)))}: ${esc(text(W.challenges[i]).title)}${done[W.challenges[i].id] ? ' <span class="okmark">&#10003;</span>' : ''}</summary>${card(W.challenges[i], weekNumOf(i))}</details>`).join('')
                                        : `<p class="note">${S.none}</p>`;
    const got = W.challenges.filter(x => done[x.id]).length;
    $('wkcount').textContent = S.count(got, n);
    document.querySelectorAll('form.ans').forEach(f => f.addEventListener('submit', check));
  }

  async function check(e) {
    e.preventDefault();
    const f = e.currentTarget, id = f.dataset.id, inp = f.querySelector('input'), msg = f.querySelector('.msg');
    const c = W.challenges.find(x => x.id === id); if (!c) return;
    if (!inp.value.trim()) { msg.className = 'msg bad'; msg.textContent = S.empty; inp.focus(); return; }
    const h = await sha(norm(inp.value).slice(0, 500));
    if (!c.answers.includes(h)) { msg.className = 'msg bad'; msg.textContent = S.bad; return; }
    done[id] = true; save();
    const signed = !!(window.RA && RA.signedIn());
    if (signed) RA.record({ id, answer: inp.value });
    msg.className = 'msg ok'; msg.textContent = signed ? S.okPts : S.okGuest;
    const art = f.closest('.wk'); art.classList.add('solved'); art.querySelector('.why').hidden = false;
    const got = W.challenges.filter(x => done[x.id]).length; $('wkcount').textContent = S.count(got, n);
  }

  async function sync() {           // signed in: show weekly challenges solved on any device
    if (!(window.RA && RA.signedIn())) return;
    try {
      const me = await RA.me(); if (!me || !Array.isArray(me.missions)) return;
      let changed = false;
      me.missions.forEach(id => { if (/^wk-/.test(id) && !done[id]) { done[id] = true; changed = true; } });
      if (changed) { save(); render(); }
    } catch (e) {}
  }
  const acct = $('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  render(); sync();
})();
