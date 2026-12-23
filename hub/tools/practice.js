/* Practice exercises for the terminal, packet viewer and log viewer.
   Answers are checked in the browser against SHA-256 hashes of the normalized answer
   (same rules as the range API). Practice only: no points. Progress stays in this browser. */
(function () {
  "use strict";
  const KEY = 'practice_done_v1';
  const ES = document.documentElement.lang === 'es';
  const S = ES ? { reset: 'borrar mi progreso', solved: '✓ resuelto', hint: 'Pista', ans: n => `Respuesta al ejercicio ${n}`, ph: 'tu respuesta', check: 'revisar',
    count: (n, t) => `${n} de ${t} resueltos` + (n === t ? ' · ¡todo listo, buen trabajo!' : ''), empty: 'Escribe una respuesta primero.', ok: '¡Correcto!',
    no: 'Todavía no. Revisa cómo lo escribiste o abre la pista.', lvl: { beginner: 'principiante', intermediate: 'intermedio' } }
    : { reset: 'reset my progress', solved: '✓ solved', hint: 'Hint', ans: n => `Answer to exercise ${n}`, ph: 'your answer', check: 'check',
    count: (n, t) => `${n} of ${t} solved` + (n === t ? ' · all done, nice work!' : ''), empty: 'Type an answer first.', ok: 'Correct!',
    no: 'Not quite. Check the spelling, or open the hint.', lvl: { beginner: 'beginner', intermediate: 'intermediate' } };
  const g = (it, k) => (ES && it[k + '_es']) || it[k];
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function norm(s) {
    s = String(s).trim().toLowerCase();
    const m = s.match(/^range\s*\{([\s\S]*)\}$/);
    if (m) s = m[1];
    return s.replace(/[_\-]+/g, ' ').replace(/\s+/g, ' ').trim();
  }

  // small SHA-256 for browsers without crypto.subtle (plain http)
  function sha256js(str) {
    const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
      0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
      0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
      0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
    const b = new TextEncoder().encode(str), l = b.length, n = ((l + 9 + 63) >> 6) << 6, m = new Uint8Array(n);
    m.set(b); m[l] = 0x80; const dv = new DataView(m.buffer); dv.setUint32(n - 4, l * 8);
    let h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const w = new Uint32Array(64), r = (x, y) => (x >>> y) | (x << (32 - y));
    for (let o = 0; o < n; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
      for (let i = 16; i < 64; i++) {
        const s0 = r(w[i - 15], 7) ^ r(w[i - 15], 18) ^ (w[i - 15] >>> 3), s1 = r(w[i - 2], 17) ^ r(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      let [a, bb, c, d, e, f, g, hh] = h;
      for (let i = 0; i < 64; i++) {
        const t1 = (hh + (r(e, 6) ^ r(e, 11) ^ r(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        const t2 = ((r(a, 2) ^ r(a, 13) ^ r(a, 22)) + ((a & bb) ^ (a & c) ^ (bb & c))) | 0;
        hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = bb; bb = a; a = (t1 + t2) | 0;
      }
      h = h.map((v, i) => (v + [a, bb, c, d, e, f, g, hh][i]) | 0);
    }
    return h.map(v => (v >>> 0).toString(16).padStart(8, '0')).join('');
  }

  async function sha256(str) {
    if (window.crypto && crypto.subtle) {
      try {
        const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(str));
        return Array.from(new Uint8Array(d)).map(x => x.toString(16).padStart(2, '0')).join('');
      } catch (e) { /* fall through */ }
    }
    return sha256js(str);
  }

  function load() { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } }
  function save(d) { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {} }

  function render() {
    const P = window.PRACTICE, root = document.getElementById('practice');
    if (!P || !root) return;
    const done = load();
    const items = P.items;
    const ids = items.map(it => P.key + ':' + it.id);
    root.innerHTML = `<div class="bar"><p class="count" id="pcount" aria-live="polite"></p><button type="button" id="preset">${S.reset}</button></div>` +
      items.map((it, i) => `<article class="pex" id="ex-${esc(it.id)}">
        <h3><span class="num">${i + 1}.</span>${esc(g(it, 'title'))}<span class="lvl ${esc(it.level)}">${esc(S.lvl[it.level] || it.level)}</span><span class="tick" hidden>${S.solved}</span></h3>
        <p>${g(it, 'task')}</p>
        <details><summary>${S.hint}</summary><p>${g(it, 'hint')}</p></details>
        <form data-i="${i}" novalidate><label class="sr" for="ans-${esc(it.id)}">${S.ans(i + 1)}</label>
          <input id="ans-${esc(it.id)}" name="a" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${S.ph}">
          <button type="submit">${S.check}</button></form>
        <p class="res" role="status"></p></article>`).join('');
    const paint = () => {
      const d = load(); let n = 0;
      items.forEach((it, i) => {
        const ok = !!d[ids[i]]; if (ok) n++;
        const el = document.getElementById('ex-' + it.id);
        el.classList.toggle('done', ok); el.querySelector('.tick').hidden = !ok;
      });
      document.getElementById('pcount').textContent = S.count(n, items.length);
    };
    root.querySelectorAll('form').forEach(f => f.addEventListener('submit', async ev => {
      ev.preventDefault();
      const i = +f.dataset.i, it = items[i], out = f.parentElement.querySelector('.res');
      const v = f.elements.a.value;
      if (!v.trim()) { out.className = 'res no'; out.textContent = S.empty; return; }
      const h = await sha256(norm(v));
      if (it.answers.includes(h)) {
        const d = load(); d[ids[i]] = 1; save(d);
        out.className = 'res ok'; out.textContent = S.ok;
      } else {
        out.className = 'res no'; out.textContent = S.no;
      }
      paint();
    }));
    document.getElementById('preset').addEventListener('click', () => {
      const d = load(); ids.forEach(k => delete d[k]); save(d);
      root.querySelectorAll('.res').forEach(r => { r.textContent = ''; r.className = 'res'; });
      paint();
    });
    paint();
  }

  function acct() {
    const el = document.getElementById('acct');
    if (el && window.RA) { el.innerHTML = window.RA.barHTML(); window.RA.wire(el); }
  }

  window.Practice = { norm, sha256, sha256js, esc };
  document.addEventListener('DOMContentLoaded', () => { render(); acct(); });
})();
