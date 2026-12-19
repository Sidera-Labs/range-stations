/* Log viewer for the practice logs in logs.js (window.LOGDATA). */
(function () {
  "use strict";
  const E = window.LOGDATA.events;
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const BUCKET = 10, NB = 18;          // 10-minute bars from 00:00 to 03:00
  let zoom = null;

  const minute = e => +e.t.slice(11, 13) * 60 + +e.t.slice(14, 16);

  function base(e, ignoreTime) {
    const q = $('q').value.trim().toLowerCase(), src = $('src').value;
    const lv = [...document.querySelectorAll('input[name=lv]:checked')].map(x => x.value);
    if (src && e.src !== src) return false;
    if (!lv.includes(e.level)) return false;
    if (q && !(e.msg.toLowerCase().includes(q) || e.host.toLowerCase().includes(q))) return false;
    if (!ignoreTime) {
      const m = minute(e), f = $('from').value, t = $('to').value;
      if (f && m < +f.slice(0, 2) * 60 + +f.slice(3, 5)) return false;
      if (t && m > +t.slice(0, 2) * 60 + +t.slice(3, 5)) return false;
    }
    return true;
  }

  function mark(text, q) {
    if (!q) return esc(text);
    const re = new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'ig');
    let out = '', last = 0, m;
    while ((m = re.exec(text))) { out += esc(text.slice(last, m.index)) + '<mark>' + esc(m[0]) + '</mark>'; last = m.index + m[0].length; if (!m[0].length) break; }
    return out + esc(text.slice(last));
  }

  function render() {
    const q = $('q').value.trim();
    const rows = E.filter(e => base(e, false));
    $('rows').innerHTML = rows.map(e => `<tr><td class="t">${esc(e.t.slice(11, 19))}</td><td class="s">${esc(e.src)}</td><td class="l lv-${esc(e.level)}">${esc(e.level)}</td><td class="h">${esc(e.host)}</td><td class="m">${mark(e.msg, q)}</td></tr>`).join('') ||
      '<tr><td colspan="5">No events match. Try clearing a filter.</td></tr>';
    $('count').textContent = `Showing ${rows.length} of ${E.length} events`;
    // timeline uses every filter except the time range, so you can see where to zoom
    const counts = Array(NB).fill(0), hot = Array(NB).fill(false);
    E.filter(e => base(e, true)).forEach(e => {
      const b = Math.min(NB - 1, Math.floor(minute(e) / BUCKET));
      counts[b]++; if (e.level === 'ERROR' || e.level === 'CRITICAL') hot[b] = true;
    });
    const max = Math.max(1, ...counts);
    $('bars').innerHTML = counts.map((n, i) => {
      const a = i * BUCKET, b = a + BUCKET;
      const lab = `${fmt(a)} to ${fmt(b)}: ${n} event${n === 1 ? '' : 's'}${hot[i] ? ', includes errors' : ''}`;
      return `<button type="button" data-b="${i}" class="${hot[i] ? 'hot' : ''}${zoom === i ? ' on' : ''}" style="height:${n ? Math.max(4, Math.round(100 * n / max)) : 1}%" aria-label="${lab}" aria-pressed="${zoom === i}" title="${lab}"></button>`;
    }).join('');
  }

  const fmt = m => String(Math.floor(m / 60) % 24).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');

  document.addEventListener('DOMContentLoaded', () => {
    [...new Set(E.map(e => e.src))].sort().forEach(s => { const o = document.createElement('option'); o.value = o.textContent = s; $('src').appendChild(o); });
    $('filters').addEventListener('input', () => { if (document.activeElement && (document.activeElement.id === 'from' || document.activeElement.id === 'to')) zoom = null; render(); });
    $('filters').addEventListener('change', render);
    $('filters').addEventListener('submit', e => e.preventDefault());
    $('clear').addEventListener('click', () => {
      $('q').value = ''; $('src').value = ''; $('from').value = ''; $('to').value = ''; zoom = null;
      document.querySelectorAll('input[name=lv]').forEach(x => x.checked = true); render();
    });
    $('bars').addEventListener('click', e => {
      const b = e.target.closest('button'); if (!b) return;
      const i = +b.dataset.b;
      if (zoom === i) { zoom = null; $('from').value = ''; $('to').value = ''; }
      else { zoom = i; $('from').value = fmt(i * BUCKET); $('to').value = fmt(i * BUCKET + BUCKET - 1); }
      render();
      const nb = document.querySelector(`#bars button[data-b="${i}"]`); if (nb) nb.focus();
    });
    render();
  });
})();
