/* Packet viewer for the practice capture in capture.js (window.CAPTURE). */
(function () {
  "use strict";
  const C = window.CAPTURE, P = C.packets;
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let shown = P.slice(), sel = null, conv = null;

  const convKey = p => {
    if (p.l4 === 'ICMP') return null;
    const a = `${p.src}:${p.sport}`, b = `${p.dst}:${p.dport}`;
    return p.l4 + ' ' + (a < b ? a + ' ' + b : b + ' ' + a);
  };

  function matches(p) {
    if (conv) return convKey(p) === conv;
    const ip = $('f-ip').value.trim(), port = $('f-port').value.trim(), pr = $('f-proto').value, tx = $('f-text').value.trim().toLowerCase();
    if (ip && !(p.src.includes(ip) || p.dst.includes(ip))) return false;
    if (port && !(String(p.sport) === port || String(p.dport) === port)) return false;
    if (pr) {
      if (pr === 'TCP' || pr === 'UDP' || pr === 'ICMP') { if (p.l4 !== pr) return false; }
      else if (p.proto !== pr) return false;
    }
    if (tx && !p.info.toLowerCase().includes(tx)) return false;
    return true;
  }

  function render() {
    shown = P.filter(matches);
    $('rows').innerHTML = shown.map(p => `<tr class="p-${esc(p.proto)}${sel === p.no ? ' sel' : ''}" data-no="${p.no}">
      <td class="no"><button type="button" aria-label="Open packet ${p.no}: ${esc(p.proto)} from ${esc(p.src)} to ${esc(p.dst)}">${p.no}</button></td>
      <td>${p.t.toFixed(4)}</td><td>${esc(p.src)}</td><td>${esc(p.dst)}</td><td class="pr">${esc(p.proto)}</td><td>${p.len}</td><td class="info">${esc(p.info)}</td></tr>`).join('');
    let msg = `Showing ${shown.length} of ${P.length} packets`;
    if (conv) msg += ` · one conversation only (press "clear filters" to see everything)`;
    $('count').textContent = msg;
  }

  function hexdump(hex, pl) {
    const bytes = hex.match(/../g) || [], out = [];
    for (let o = 0; o < bytes.length; o += 16) {
      const row = bytes.slice(o, o + 16);
      const hx = row.map((b, i) => (pl !== null && o + i >= pl) ? `<span class="pl">${b}</span>` : b);
      while (hx.length < 16) hx.push('  ');
      const asc = row.map((b, i) => {
        const v = parseInt(b, 16), ch = v >= 32 && v < 127 ? esc(String.fromCharCode(v)) : '.';
        return (pl !== null && o + i >= pl) ? `<span class="pl">${ch}</span>` : ch;
      }).join('');
      out.push(o.toString(16).padStart(4, '0') + '  ' + hx.slice(0, 8).join(' ') + '  ' + hx.slice(8).join(' ') + '  ' + asc);
    }
    return out.join('\n');
  }

  function select(no, focus) {
    sel = no;
    const p = P[no - 1];
    document.querySelectorAll('#rows tr').forEach(tr => tr.classList.toggle('sel', +tr.dataset.no === no));
    const k = convKey(p);
    $('detail').innerHTML = `<p class="small">Packet ${p.no} · ${p.len} bytes · ${p.t.toFixed(4)} s after the capture started</p>` +
      p.layers.map((L, i) => `<details class="layer" ${i >= 1 ? 'open' : ''}><summary>${esc(L.name)}</summary><dl>${L.fields.map(f => `<dt>${esc(f[0])}</dt><dd>${esc(f[1])}</dd>`).join('')}</dl></details>`).join('') +
      (k ? `<button type="button" class="solid" id="follow">follow conversation</button>` : '<p class="small">ICMP (ping) has no conversation to follow.</p>');
    $('hex').innerHTML = hexdump(p.hex, p.pl);
    if (k) $('follow').addEventListener('click', () => follow(p));
    if (focus) {
      const b = document.querySelector(`#rows tr[data-no="${no}"] button`);
      if (b) { b.focus(); b.scrollIntoView({ block: 'nearest' }); }
    }
  }

  function payloadText(p) {
    if (p.pl === null) return '';
    const bytes = (p.hex.slice(p.pl * 2).match(/../g) || []).map(b => parseInt(b, 16));
    const printable = bytes.filter(v => (v >= 32 && v < 127) || v === 10 || v === 13).length;
    if (bytes.length && printable / bytes.length > 0.85)
      return bytes.map(v => (v >= 32 && v < 127) || v === 10 ? String.fromCharCode(v) : (v === 13 ? '' : '.')).join('');
    const hx = bytes.slice(0, 48).map(v => v.toString(16).padStart(2, '0')).join(' ');
    return `[${bytes.length} bytes of binary data: ${hx}${bytes.length > 48 ? ' ...' : ''}]\n`;
  }

  function follow(p) {
    const k = convKey(p);
    const pk = P.filter(q => convKey(q) === k);
    const A = pk[0].src + ':' + pk[0].sport, B = pk[0].dst + ':' + pk[0].dport;
    const parts = pk.filter(q => q.pl !== null).map(q => {
      const who = (q.src + ':' + q.sport) === A ? 'a' : 'b';
      return `<span class="${who}">${esc(payloadText(q))}</span>`;
    });
    $('convlegend').innerHTML = `<span class="a">■ ${esc(A)} (started it)</span><span class="b">■ ${esc(B)}</span><span class="small">${pk.length} packets, ${parts.length} with data</span>`;
    $('convtext').innerHTML = parts.join('\n') || '<span class="small">No data was sent in this conversation (only the connection setup).</span>';
    $('conv').hidden = false;
    $('conv').dataset.key = k;
    $('convtext').focus();
    $('conv').scrollIntoView({ block: 'start' });
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('hosts').innerHTML = Object.entries(C.hosts).map(([ip, n]) => `<div><b>${esc(ip)}</b> ${esc(n)}</div>`).join('');
    ['f-ip', 'f-port', 'f-text'].forEach(id => $(id).addEventListener('input', () => { conv = null; render(); }));
    $('f-proto').addEventListener('change', () => { conv = null; render(); });
    $('filters').addEventListener('submit', e => e.preventDefault());
    $('f-clear').addEventListener('click', () => { ['f-ip', 'f-port', 'f-text'].forEach(id => $(id).value = ''); $('f-proto').value = ''; conv = null; render(); });
    $('rows').addEventListener('click', e => { const tr = e.target.closest('tr'); if (tr) select(+tr.dataset.no, false); });
    $('rows').addEventListener('keydown', e => {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      const i = shown.findIndex(p => p.no === sel); if (i < 0) return;
      const j = Math.max(0, Math.min(shown.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)));
      e.preventDefault(); select(shown[j].no, true);
    });
    $('conv-close').addEventListener('click', () => { $('conv').hidden = true; });
    $('conv-only').addEventListener('click', () => { conv = $('conv').dataset.key; render(); $('packets').focus(); });
    render();
  });
})();
