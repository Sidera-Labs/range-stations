/* Detection-rule lab: a tiny rule language checked against made-up log events, in the browser.
   Practice only, no points. Progress is kept in this browser (same store as the other practice tools). */
(function () {
  "use strict";
  const ES = document.documentElement.lang === 'es';
  const KEY = 'practice_done_v1';
  const T = ES ? {
    run: 'probar la regla', reset: 'borrar mi progreso', count: (n, t) => `${n} de ${t} resueltos` + (n === t ? ' · ¡todo listo, buen trabajo!' : ''),
    caught: (c, t) => `Atrapaste ${c} de ${t} ataques`, fa: n => n === 1 ? '1 falsa alarma' : `${n} falsas alarmas`, perfect: '¡Regla perfecta! Atrapa todo y no da falsas alarmas.',
    keep: 'Sigue ajustando: las filas rojas son ataques que se escaparon, las amarillas son falsas alarmas.', empty: 'Escribe una regla primero.',
    hint: 'Pista', events: 'eventos', solved: '✓ resuelto', lvl: { beginner: 'principiante', intermediate: 'intermedio' }, missed: 'se escapó', alarm: 'falsa alarma', ok: 'atrapado',
    errField: (f, list) => `No hay un campo llamado "${f}". Los campos aquí son: ${list}.`, errNum: f => `"${f}" no es un número aquí, así que no se puede usar con > o <.`,
    errEnd: 'La regla terminó antes de tiempo. ¿Falta un valor?', errTok: w => `No entendí "${w}".`, errParen: 'Falta cerrar un paréntesis.', errCount: 'Después de | escribe: contar por CAMPO > NÚMERO',
    rule: 'Tu regla', matched: n => `${n} eventos coinciden`
  } : {
    run: 'run the rule', reset: 'reset my progress', count: (n, t) => `${n} of ${t} solved` + (n === t ? ' · all done, nice work!' : ''),
    caught: (c, t) => `Caught ${c} of ${t} attacks`, fa: n => n === 1 ? '1 false alarm' : `${n} false alarms`, perfect: 'Perfect rule! It catches everything with no false alarms.',
    keep: 'Keep tuning: red rows are attacks that slipped through, yellow rows are false alarms.', empty: 'Type a rule first.',
    hint: 'Hint', events: 'events', solved: '✓ solved', lvl: { beginner: 'beginner', intermediate: 'intermediate' }, missed: 'missed', alarm: 'false alarm', ok: 'caught',
    errField: (f, list) => `There's no field called "${f}". Fields here: ${list}.`, errNum: f => `"${f}" isn't a number here, so it can't be used with > or <.`,
    errEnd: 'The rule ended too soon. Is a value missing?', errTok: w => `I didn't understand "${w}".`, errParen: 'A parenthesis is not closed.', errCount: 'After | write: count by FIELD > NUMBER',
    rule: 'Your rule', matched: n => `${n} events match`
  };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const KW = { and: 'AND', y: 'AND', or: 'OR', o: 'OR', not: 'NOT', no: 'NOT', contains: 'contains', contiene: 'contains', startswith: 'startswith', empieza: 'startswith',
    endswith: 'endswith', termina: 'endswith', count: 'count', contar: 'count', by: 'by', por: 'by' };

  function tokens(src) {
    const out = []; let i = 0;
    while (i < src.length) {
      const c = src[i];
      if (/\s/.test(c)) { i++; continue; }
      if ('()|'.includes(c)) { out.push({ t: c }); i++; continue; }
      const two = src.slice(i, i + 2);
      if (['>=', '<=', '!='].includes(two)) { out.push({ t: 'op', v: two }); i += 2; continue; }
      if ('=<>'.includes(c)) { out.push({ t: 'op', v: c }); i++; continue; }
      if (c === '"' || c === "'") {
        const j = src.indexOf(c, i + 1); if (j < 0) throw new Error(T.errEnd);
        out.push({ t: 'str', v: src.slice(i + 1, j) }); i = j + 1; continue;
      }
      let j = i; while (j < src.length && !/[\s()|=<>!]/.test(src[j])) j++;
      if (j === i) { j = i + 1; }
      out.push({ t: 'word', v: src.slice(i, j) }); i = j;
    }
    return out;
  }

  function parse(src, fields) {
    const tk = tokens(src); let p = 0;
    const peek = () => tk[p], kw = x => x && x.t === 'word' ? KW[x.v.toLowerCase()] : undefined;
    const field = () => {
      const x = tk[p++]; if (!x) throw new Error(T.errEnd);
      if (x.t !== 'word' && x.t !== 'str') throw new Error(T.errTok(x.v || x.t));
      const f = x.v.toLowerCase(); if (!fields.includes(f)) throw new Error(T.errField(x.v, fields.join(', ')));
      return f;
    };
    function atom() {
      const x = peek(); if (!x) throw new Error(T.errEnd);
      if (x.t === '(') { p++; const e = orE(); if (!peek() || peek().t !== ')') throw new Error(T.errParen); p++; return e; }
      if (kw(x) === 'NOT') { p++; const e = atom(); return { not: e }; }
      const f = field(); const o = tk[p++]; if (!o) throw new Error(T.errEnd);
      let op;
      if (o.t === 'op') op = o.v; else if (['contains', 'startswith', 'endswith'].includes(kw(o))) op = kw(o); else throw new Error(T.errTok(o.v || o.t));
      const v = tk[p++]; if (!v || (v.t !== 'word' && v.t !== 'str')) throw new Error(T.errEnd);
      return { f, op, v: v.v };
    }
    function andE() { let e = atom(); while (kw(peek()) === 'AND') { p++; e = { and: [e, atom()] }; } return e; }
    function orE() { let e = andE(); while (kw(peek()) === 'OR') { p++; e = { or: [e, andE()] }; } return e; }
    const expr = orE(); let count = null;
    if (peek() && peek().t === '|') {
      p++;
      if (kw(tk[p]) !== 'count' || kw(tk[p + 1]) !== 'by') throw new Error(T.errCount);
      p += 2; const f = field(); const o = tk[p++], n = tk[p++];
      if (!o || o.t !== 'op' || !['>', '>='].includes(o.v) || !n || !/^\d+$/.test(n.v)) throw new Error(T.errCount);
      count = { f, op: o.v, n: +n.v };
    }
    if (p < tk.length) { const x = tk[p]; throw new Error(x.t === ')' ? T.errTok(')') : T.errTok(x.v || x.t)); }
    return { expr, count };
  }

  function test(e, ev) {
    if (e.and) return test(e.and[0], ev) && test(e.and[1], ev);
    if (e.or) return test(e.or[0], ev) || test(e.or[1], ev);
    if (e.not) return !test(e.not, ev);
    const raw = ev[e.f], a = String(raw).toLowerCase(), b = String(e.v).toLowerCase();
    const num = x => (x !== '' && !isNaN(+x)) ? +x : null;
    switch (e.op) {
      case '=': return (num(raw) !== null && num(e.v) !== null) ? num(raw) === num(e.v) : a === b;
      case '!=': return (num(raw) !== null && num(e.v) !== null) ? num(raw) !== num(e.v) : a !== b;
      case 'contains': return a.includes(b);
      case 'startswith': return a.startsWith(b);
      case 'endswith': return a.endsWith(b);
      default: {
        const x = num(raw), y = num(e.v); if (x === null || y === null) throw new Error(T.errNum(e.f));
        return e.op === '>' ? x > y : e.op === '<' ? x < y : e.op === '>=' ? x >= y : x <= y;
      }
    }
  }

  function run(rule, data, fields) {
    const r = parse(rule, fields);
    let hits = data.map(ev => test(r.expr, ev));
    if (r.count) {
      const n = {}; data.forEach((ev, i) => { if (hits[i]) n[String(ev[r.count.f]).toLowerCase()] = (n[String(ev[r.count.f]).toLowerCase()] || 0) + 1; });
      hits = hits.map((h, i) => h && (r.count.op === '>' ? n[String(data[i][r.count.f]).toLowerCase()] > r.count.n : n[String(data[i][r.count.f]).toLowerCase()] >= r.count.n));
    }
    return hits;
  }

  const load = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } };
  const save = d => { try { localStorage.setItem(KEY, JSON.stringify(d)); } catch (e) {} };

  function render() {
    const L = window.RULELAB, root = document.getElementById('practice'); if (!L || !root) return;
    const g = (it, k) => (ES && it[k + '_es']) || it[k];
    root.innerHTML = `<div class="bar"><p class="count" id="pcount" aria-live="polite"></p><button type="button" id="preset">${T.reset}</button></div>` + L.items.map((it, i) => `
<article class="pex" id="ex-${it.id}"><h3><span class="num">${i + 1}.</span>${esc(g(it, 'title'))}<span class="lvl ${it.level}">${T.lvl[it.level]}</span><span class="tick" hidden>${T.solved}</span></h3>
<p>${g(it, 'task')}</p><details><summary>${T.hint}</summary><p>${g(it, 'hint')}</p></details>
<div class="tablewrap" tabindex="0" role="region" aria-label="${esc(g(it, 'title'))}"><table><caption class="sr">${esc(g(it, 'title'))}: ${it.data.length} ${T.events}</caption><thead><tr>${it.fields.map(f => `<th scope="col">${f}</th>`).join('')}<th scope="col"><span class="sr">result</span></th></tr></thead>
<tbody>${it.data.map((ev, j) => `<tr data-j="${j}">${it.fields.map(f => `<td>${esc(ev[f])}</td>`).join('')}<td class="flag"></td></tr>`).join('')}</tbody></table></div>
<form data-i="${i}" novalidate><label for="rule-${it.id}">${T.rule}</label><textarea id="rule-${it.id}" rows="2" spellcheck="false" autocapitalize="off" autocomplete="off">${esc(it.starter || '')}</textarea>
<button type="submit" class="solid">${T.run}</button></form><p class="res" role="status" aria-live="polite"></p></article>`).join('');
    const paint = () => {
      const d = load(); let n = 0;
      L.items.forEach(it => { const ok = !!d['rule:' + it.id]; if (ok) n++; const el = document.getElementById('ex-' + it.id); el.classList.toggle('done', ok); el.querySelector('.tick').hidden = !ok; });
      document.getElementById('pcount').textContent = T.count(n, L.items.length);
    };
    root.querySelectorAll('form').forEach(f => f.addEventListener('submit', ev => {
      ev.preventDefault();
      const it = L.items[+f.dataset.i], art = f.parentElement, out = art.querySelector('.res'), rule = f.querySelector('textarea').value.trim();
      art.querySelectorAll('tbody tr').forEach(tr => { tr.className = ''; tr.querySelector('.flag').textContent = ''; });
      if (!rule) { out.className = 'res no'; out.textContent = T.empty; return; }
      let hits;
      try { hits = run(rule, it.data, it.fields); } catch (e) { out.className = 'res no'; out.textContent = e.message; return; }
      let caught = 0, total = 0, fa = 0;
      it.data.forEach((evt, j) => {
        const tr = art.querySelector(`tr[data-j="${j}"]`), cell = tr.querySelector('.flag');
        if (evt.bad) { total++; if (hits[j]) { caught++; tr.className = 'hit'; cell.textContent = '✓ ' + T.ok; } else { tr.className = 'miss'; cell.textContent = '✗ ' + T.missed; } }
        else if (hits[j]) { fa++; tr.className = 'fa'; cell.textContent = '⚠ ' + T.alarm; }
      });
      const perfect = caught === total && fa === 0;
      out.className = 'res ' + (perfect ? 'ok' : 'no');
      out.textContent = `${T.matched(hits.filter(Boolean).length)} · ${T.caught(caught, total)} · ${T.fa(fa)}. ` + (perfect ? T.perfect : T.keep);
      if (perfect) { const d = load(); d['rule:' + it.id] = 1; save(d); }
      paint();
    }));
    document.getElementById('preset').addEventListener('click', () => { const d = load(); L.items.forEach(it => delete d['rule:' + it.id]); save(d); paint(); });
    paint();
  }
  window.RuleLab = { parse, run, tokens };
  document.addEventListener('DOMContentLoaded', () => {
    render();
    const el = document.getElementById('acct'); if (el && window.RA) { el.innerHTML = window.RA.barHTML(); window.RA.wire(el); }
  });
})();
