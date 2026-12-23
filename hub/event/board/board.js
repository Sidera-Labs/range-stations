/* Projector scoreboard for one event: refreshes every 5 seconds; the timer ticks every second. */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const code = (new URLSearchParams(location.search).get('code') || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  let data = null, skew = 0;

  $('fs').addEventListener('click', () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen && document.documentElement.requestFullscreen(); });
  if (!code) { $('pick').hidden = false; $('pick').addEventListener('submit', e => { e.preventDefault(); location.search = '?code=' + encodeURIComponent($('code').value.trim().toUpperCase()); }); return; }

  function tick() {
    if (!data) return;
    const el = $('timer'), t = Date.now() / 1000 + skew;
    el.className = 'timer';
    if (data.state === 'waiting') { el.textContent = fmt(data.minutes * 60); $('state').textContent = 'waiting to start'; return; }
    const left = Math.max(0, Math.round(data.ends - t));
    el.textContent = fmt(left);
    const over = data.state === 'ended' || left === 0;
    $('survey').hidden = !over; if (over) $('surl').textContent = location.host + '/survey/';
    if (over) { el.classList.add('over'); $('state').textContent = 'time is up'; }
    else { if (left <= 300) el.classList.add('low'); $('state').textContent = 'time left'; }
  }
  function fmt(s) { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(x).padStart(2, '0'); }

  async function load() {
    try {
      const r = await fetch('/api/event/board?code=' + encodeURIComponent(code), { cache: 'no-store', credentials: 'same-origin' });
      const j = await r.json();
      if (!j.ok) { $('msg').textContent = j.error || 'Event not found.'; return; }
      $('msg').textContent = ''; data = j; skew = j.now - Date.now() / 1000;
      $('board').hidden = false;
      $('name').textContent = j.name; $('evcode').textContent = j.code;
      $('url').textContent = location.host + '/event/join/';
      const top = j.players.slice(0, 15);
      $('rows').innerHTML = top.length ? top.map((p, i) => `<tr class="${i === 0 && p.points ? 'top1' : ''}"><td class="r">${i + 1}</td><td>${esc(p.username)}</td><td class="note">${esc(p.team || '')}</td><td class="p">${p.points}</td></tr>`).join('')
        : '<tr><td colspan="4" class="note">Waiting for the first players to join...</td></tr>';
      $('count').textContent = `${j.total_players} player${j.total_players === 1 ? '' : 's'} joined` + (j.players.length > 15 ? ' · showing the top 15' : '');
      const teams = j.team_board || [];
      $('teams').hidden = !teams.length; $('cols').classList.toggle('solo', !teams.length);
      const max = Math.max(1, ...teams.map(t => t.points));
      $('teamrows').innerHTML = teams.map(t => `<div class="team"><div class="nm"><span>${esc(t.name)} <span class="note">(${t.players})</span></span><b>${t.points}</b></div><div class="bar"><i style="width:${Math.round(100 * t.points / max)}%"></i></div></div>`).join('');
      tick();
    } catch (e) { $('msg').textContent = 'Reconnecting...'; }
  }
  load(); setInterval(load, 5000); setInterval(tick, 1000);
})();
