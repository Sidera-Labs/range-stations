/* Event join page: find an event by code, then join with your account or a quick-play nickname. */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const T = {
    en: {}, // English text is in the page itself
    es: {
      skip: 'Saltar al contenido', crumb: 'CYBER START LINE // UNIRSE A UN EVENTO', home: '< inicio', h1: 'Únete a un <span>evento</span>',
      step1: '1. Código del evento', codelabel: 'escribe el código que te muestra tu líder del evento', find: 'buscar evento',
      teamlabel: 'elige un equipo', signedas: 'Iniciaste sesión como', joinacct: 'unirme con mi cuenta',
      acctnote: 'Tu cuenta guarda todo lo que resuelves. El evento tiene su propio marcador.',
      quickh: 'Juego rápido', q1: 'Solo elige un apodo. Sin contraseña, sin correo.', q2: '<b>No uses tu nombre real.</b> Que sea amigable.',
      q3: 'Los apodos y puntajes de juego rápido se borran un día después del evento.', nicklabel: 'apodo (3-20 letras, números o _)',
      quickgo: 'unirme al evento', haveacct: '¿Tienes una cuenta y quieres guardar tu puntaje?', signin: 'Inicia sesión primero',
      any: 'cualquier equipo (el que tenga menos jugadores)', players: 'jugadores', waiting: 'Esperando a que empiece. Puedes unirte ahora.',
      live: 'En vivo: quedan {m} minutos.', looking: 'buscando...', joining: 'uniéndote...', joined: '¡Listo! Vamos a las misiones...',
      net: 'No se puede conectar con el servidor. Intenta de nuevo en un minuto.', needcode: 'Escribe el código del evento.',
      nickrule: 'Los apodos tienen de 3 a 20 letras, números o _.'
    }
  };
  const EN = { any: 'any team (the one with the fewest players)', players: 'players', waiting: "Waiting to start. You can join now.",
    live: 'Live: {m} minutes left.', looking: 'looking...', joining: 'joining...', joined: "You're in! Taking you to the missions...",
    net: "Can't reach the server. Try again in a minute.", needcode: 'Type the event code.', nickrule: 'Nicknames are 3-20 letters, numbers or _.' };
  let lang = 'en'; try { lang = localStorage.getItem('range_lang') === 'es' ? 'es' : 'en'; } catch (e) {}
  const t = k => (lang === 'es' && T.es[k]) || EN[k] || k;
  function applyLang() {
    document.documentElement.lang = lang;
    document.querySelectorAll('[data-t]').forEach(el => {
      if (!el.dataset.en) el.dataset.en = el.innerHTML;
      el.innerHTML = lang === 'es' && T.es[el.dataset.t] ? T.es[el.dataset.t] : el.dataset.en;
    });
    $('lang').textContent = lang === 'es' ? 'English' : 'Español'; $('lang').lang = lang === 'es' ? 'en' : 'es';
    if (ev) showEvent(ev);
  }
  $('lang').addEventListener('click', e => { e.preventDefault(); lang = lang === 'es' ? 'en' : 'es'; try { localStorage.setItem('range_lang', lang); } catch (x) {} applyLang(); });

  function msg(id, cls, text) { const m = $(id); m.className = 'msg ' + cls; m.textContent = text; }
  let ev = null;
  const params = new URLSearchParams(location.search);

  function showEvent(e) {
    ev = e;
    $('p-event').hidden = false;
    $('ev-name').textContent = e.name;
    $('ev-state').textContent = e.state === 'live' ? t('live').replace('{m}', Math.max(0, Math.round((e.ends - e.now) / 60))) : t('waiting');
    const sel = $('team'), keep = sel.value;
    $('teamwrap').hidden = !e.teams.length;
    sel.innerHTML = `<option value="">${esc(t('any'))}</option>` + e.teams.map(x => `<option value="${x.i}">${esc(x.name)} (${x.players} ${esc(t('players'))})</option>`).join('');
    if (keep) sel.value = keep;
    const back = '/event/join/?code=' + encodeURIComponent(e.code);
    $('signinlink').href = '/account/?next=' + encodeURIComponent(back);
    if (window.RA && RA.signedIn()) { $('who').textContent = RA.user; $('as-acct').hidden = false; $('as-quick').hidden = true; }
    else { $('as-acct').hidden = true; $('as-quick').hidden = false; }
  }
  async function find(code) {
    code = String(code || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!code) return msg('m-code', 'no', t('needcode'));
    msg('m-code', 'wa', t('looking'));
    try {
      const r = await fetch('/api/event/info?code=' + encodeURIComponent(code), { cache: 'no-store', credentials: 'same-origin' });
      const j = await r.json();
      if (!j.ok) { $('p-event').hidden = true; return msg('m-code', 'no', j.error || 'Not found.'); }
      msg('m-code', 'ok', ''); showEvent(j);
      history.replaceState(null, '', '?code=' + code);
    } catch (e) { msg('m-code', 'no', t('net')); }
  }
  $('f-code').addEventListener('submit', e => { e.preventDefault(); find($('code').value); });

  $('joinacct').addEventListener('click', async () => {
    msg('m-join', 'wa', t('joining'));
    try {
      const r = await RA.api('/event/join', 'POST', { code: ev.code, team: $('team').value });
      if (r.status === 401) { showEvent(ev); return msg('m-join', 'no', r.error || 'Sign in again.'); }
      if (!r.ok) return msg('m-join', 'no', r.error || 'Try again.');
      try { await RA.api('/session', 'POST'); } catch (e) {}
      msg('m-join', 'ok', t('joined')); setTimeout(() => location.href = '/missions/', 700);
    } catch (e) { msg('m-join', 'no', t('net')); }
  });
  $('as-quick').addEventListener('submit', async e => {
    e.preventDefault();
    const nick = $('nick').value.trim();
    if (!/^[A-Za-z0-9_]{3,20}$/.test(nick)) return msg('m-join', 'no', t('nickrule'));
    $('quickbtn').disabled = true; msg('m-join', 'wa', t('joining'));
    try {
      const r = await fetch('/api/event/quick', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin', cache: 'no-store',
        body: JSON.stringify({ code: ev.code, nickname: nick, team: $('team').value, website: $('website').value }) });
      const j = await r.json();
      if (!j.ok) { $('quickbtn').disabled = false; return msg('m-join', 'no', j.error || 'Try again.'); }
      RA.save(j.token, j.username);
      msg('m-join', 'ok', t('joined')); setTimeout(() => location.href = '/missions/', 700);
    } catch (err) { $('quickbtn').disabled = false; msg('m-join', 'no', t('net')); }
  });

  applyLang();
  if (params.get('code')) { $('code').value = params.get('code').toUpperCase(); find(params.get('code')); }
})();
