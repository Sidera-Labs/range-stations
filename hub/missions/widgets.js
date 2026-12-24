/* Hands-on mission widgets: a file editor with tests, a detection-rule writer, a sorting board and a small practice shell.
   Everything runs in this browser on made-up data: the "shell" is a simulation, not a real computer.
   Used by missions/index.html:  Object.assign(W, MissionWidgets({esc, reveal, lang})). */
window.MissionWidgets = function (h) {
  "use strict";
  const esc = h.esc, ES = h.lang === 'es';
  const T = ES ? {
    run: 'probar mis cambios', reset: 'empezar de nuevo', edit: 'Editor', results: 'Resultados', pass: 'BIEN', fail: 'FALTA', left: (a, b) => `${a} de ${b} pruebas pasan.`,
    rule: 'Tu regla', runrule: 'probar la regla', caught: (a, b) => `Atrapaste ${a} de ${b} ataques.`, alarms: n => n === 1 ? '1 falsa alarma.' : `${n} falsas alarmas.`,
    legend: 'Verde = atrapado, rojo = se escapó, amarillo = falsa alarma.', st: { ok: 'atrapado', miss: 'se escapó', fa: 'falsa alarma' }, result: 'resultado', events: 'eventos', noload: 'No se pudo cargar el motor de reglas. Recarga la página.',
    pick: 'escoge...', check: 'revisar', again: n => n === 1 ? '1 todavía no está bien.' : `${n} todavía no están bien.`, look: 'Revísalo otra vez.',
    cmd: 'comando', go: 'ejecutar', hello: 'Terminal de práctica (simulada). Escribe help para ver los comandos.', nofile: f => `${f}: no existe ese archivo`, nocmd: c => `${c}: comando no encontrado. Escribe help.`,
    help: 'ls                lista los archivos\ncat ARCHIVO       muestra un archivo\nhead -n 5 ARCHIVO primeras líneas (tail: últimas)\ngrep TEXTO ARCHIVO  solo las líneas con ese texto (-i sin distinguir mayúsculas, -v las que no lo tienen, -c cuenta)\nsort, uniq -c, wc -l   ordenar, contar repetidas, contar líneas\nfile ARCHIVO      qué tipo de archivo es en realidad\nxxd ARCHIVO       los bytes en hex\nexiftool FOTO     datos ocultos de una foto\nclear             limpia la pantalla\nUne comandos con |   por ejemplo: grep FAIL log.txt | wc -l',
    usage: c => `${c}: falta el nombre del archivo`, gone: '1 archivo de imagen actualizado', open: 'abrir en una terminal', hide: 'cerrar la terminal', quote: 'falta cerrar una comilla'
  } : {
    run: 'test my changes', reset: 'start over', edit: 'Editor', results: 'Results', pass: 'PASS', fail: 'NOT YET', left: (a, b) => `${a} of ${b} tests pass.`,
    rule: 'Your rule', runrule: 'run the rule', caught: (a, b) => `Caught ${a} of ${b} attacks.`, alarms: n => n === 1 ? '1 false alarm.' : `${n} false alarms.`,
    legend: 'Green = caught, red = missed, yellow = false alarm.', st: { ok: 'caught', miss: 'missed', fa: 'false alarm' }, result: 'result', events: 'events', noload: "Couldn't load the rule engine. Reload the page.",
    pick: 'choose...', check: 'check', again: n => n === 1 ? '1 is not right yet.' : `${n} are not right yet.`, look: 'Look again.',
    cmd: 'command', go: 'run', hello: 'Practice terminal (simulated). Type help to see the commands.', nofile: f => `${f}: no such file`, nocmd: c => `${c}: command not found. Type help.`,
    help: 'ls                list the files\ncat FILE          show a file\nhead -n 5 FILE    first lines (tail: last lines)\ngrep TEXT FILE    only lines with that text (-i ignore case, -v lines without it, -c count)\nsort, uniq -c, wc -l   sort, count repeats, count lines\nfile FILE         what kind of file it really is\nxxd FILE          the bytes in hex\nexiftool PHOTO    hidden details of a photo\nclear             clear the screen\nJoin commands with |   for example: grep FAIL log.txt | wc -l',
    usage: c => `${c}: needs a file name`, gone: '1 image files updated', open: 'open in a terminal', hide: 'close the terminal', quote: 'a quote is not closed'
  };

  /* ---------- editor: change the text until every test passes ---------- */
  const strip = s => s.replace(/\r/g, '').split('\n').filter(l => !/^\s*(#|\/\/)/.test(l)).join('\n');   // commented-out lines don't count
  const ipn = s => s.split('.').reduce((a, x) => a * 256 + (+x), 0);
  const isIp = s => /^\d{1,3}(\.\d{1,3}){3}$/.test(s);
  function inNet(rule, ip) {
    if (/^any$/i.test(rule)) return true; if (rule.toLowerCase() === ip.toLowerCase()) return true;
    const m = /^(\d{1,3}(?:\.\d{1,3}){3})\/(\d{1,2})$/.exec(rule); if (!m || !isIp(ip) || +m[2] > 32) return false;
    const size = Math.pow(2, 32 - m[2]); return Math.floor(ipn(m[1]) / size) === Math.floor(ipn(ip) / size);
  }
  function firewall(text, p) {          // first matching line wins; nothing matches = DENY
    for (const l of strip(text).split('\n')) {
      const m = /^\s*(?:\S+\s+)?(ALLOW|DENY)\s+(\S+)\s+(\S+)\s+(\S+)/i.exec(l); if (!m) continue;
      if (inNet(m[2], p.from) && inNet(m[3], p.to) && (/^any$/i.test(m[4]) || m[4] === String(p.port))) return m[1].toUpperCase();
    }
    return 'DENY';
  }
  function yara(text, have, total) {     // condition: all/any/N of them, or $a and ($b or $c)
    const m = /condition\s*:\s*([\s\S]*?)(\}|$)/i.exec(strip(text)); if (!m) return null;
    const tk = m[1].match(/\$\w+|\(|\)|\w+/g) || []; let i = 0;
    const atom = () => {
      const x = (tk[i++] || '').toLowerCase();
      if (x === '(') { const v = or(); if (tk[i++] !== ')') throw 0; return v; }
      if (x === 'not') return !atom();
      if (x[0] === '$') return have.includes(x);
      if (/^(all|any|\d+)$/.test(x) && (tk[i] || '').toLowerCase() === 'of' && (tk[i + 1] || '').toLowerCase() === 'them') { i += 2; return have.length >= (x === 'all' ? total : x === 'any' ? 1 : +x); }
      throw 0;
    };
    const and = () => { let v = atom(); while ((tk[i] || '').toLowerCase() === 'and') { i++; const r = atom(); v = v && r; } return v; };
    const or = () => { let v = and(); while ((tk[i] || '').toLowerCase() === 'or') { i++; const r = and(); v = v || r; } return v; };
    try { const v = or(); return i === tk.length ? v : null; } catch (e) { return null; }
  }
  const wild = (pat, v) => new RegExp('^' + String(pat).replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*').replace(/\?/g, '.') + '$', 'i').test(v);
  const list = x => x === undefined ? [] : Array.isArray(x) ? x : [x];
  function policy(text, act, res) {      // cloud policy: allowed when an Allow statement matches and no Deny does
    let d; try { d = JSON.parse(text); } catch (e) { return null; }
    const hit = eff => list(d.Statement).some(s => s && s.Effect === eff && list(s.Action).some(a => wild(a, act)) && list(s.Resource).some(r => wild(r, res)));
    return hit('Allow') && !hit('Deny');
  }
  function passes(t, text) {
    const s = strip(text), fl = t.f === undefined ? 'im' : t.f;
    switch (t.k) {
      case 're': return (t.has || []).every(r => new RegExp(r, fl).test(s)) && !(t.not || []).some(r => new RegExp(r, fl).test(s));
      case 'conf': { let d = 0; return s.split('\n').every(l => { l = l.trim(); for (const c of l) { if (c === '{') d++; if (c === '}') d--; if (d < 0) return false; } return !l || /[;{}]$/.test(l); }) && d === 0; }
      case 'fw': return firewall(text, t) === t.want;
      case 'yara': return yara(text, t.have, t.total) === t.want;
      case 'block': return s.split('\n').some(l => { const x = l.trim().split(/\s+/)[0]; return x && (inNet(x, t.addr) || wild(x, t.addr)); }) === t.want;
      case 'num': { const m = new RegExp('^\\s*' + t.key + '\\s*[=:]\\s*(\\d+)\\s*%?\\s*$', 'im').exec(s); return !!m && (t.min === undefined || +m[1] >= t.min) && (t.max === undefined || +m[1] <= t.max); }
      case 'policy': return policy(text, t.act, t.res) === t.want;
      case 'perm': { try { return list(JSON.parse(text)[t.path]).some(x => wild(x, t.act)) === t.want; } catch (e) { return false; } }
    }
    return false;
  }
  const W = {};
  W.editor = (c, box) => {
    const w = c.widget, id = 'ed-' + c.id, rows = Math.min(20, w.src.split('\n').length + 1);
    box.innerHTML = `<h4>${esc(w.title)}</h4>${w.prompt ? `<p>${w.prompt}</p>` : ''}<label class="wlab" for="${id}">${T.edit}</label>
<textarea id="${id}" class="wedit" rows="${rows}" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" wrap="off"></textarea>
<div class="files"><button class="fbtn" id="er-${c.id}">${T.run}</button><button class="fbtn site" id="ez-${c.id}">${T.reset}</button></div><div class="wres" id="eo-${c.id}" role="status" aria-live="polite"></div>`;
    const ta = box.querySelector('textarea'), out = box.querySelector('.wres'); ta.value = w.src;
    box.querySelector(`#ez-${c.id}`).onclick = () => { ta.value = w.src; out.innerHTML = ''; ta.focus(); };
    box.querySelector(`#er-${c.id}`).onclick = () => {
      const r = w.tests.map(t => passes(t, ta.value)), n = r.filter(Boolean).length;
      out.innerHTML = `<p class="progress">${T.left(n, r.length)}</p><ul class="wtests">${w.tests.map((t, i) => `<li class="${r[i] ? 'ok' : 'no'}"><b>${r[i] ? T.pass : T.fail}</b> <span>${esc(t.label)}: ${esc(r[i] ? t.ok : t.bad)}</span></li>`).join('')}</ul>`;
      if (n === r.length) h.reveal(box, w.code, w.doneText);
    };
  };

  /* ---------- rule: write a detection rule and run it on the events (same language as the Toolbox rule lab) ---------- */
  let engine = null;
  const loadEngine = () => engine || (engine = new Promise((ok, no) => {
    if (window.RuleLab) return ok(window.RuleLab);
    const s = document.createElement('script'); s.src = '../tools/rules/rules.js'; s.onload = () => window.RuleLab ? ok(window.RuleLab) : no(); s.onerror = no; document.head.appendChild(s);
  }));
  W.rule = (c, box) => {
    const w = c.widget, f = w.fields, id = 'ru-' + c.id;
    box.innerHTML = `<h4>${esc(w.title)}</h4>${w.prompt ? `<p>${w.prompt}</p>` : ''}
<p class="progress">${w.events.length} ${T.events}. ${T.legend}</p><div class="wtbl" tabindex="0" role="region" aria-label="${esc(w.title)}"><table class="csv"><thead><tr><th scope="col">${T.result}</th>${f.map(x => `<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${w.events.map((e, i) => `<tr data-r="${i}"><td></td>${f.map(x => `<td>${esc(e[x])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
<label class="wlab" for="${id}">${T.rule}</label><div class="ans" style="margin-top:0"><input id="${id}" autocomplete="off" autocapitalize="off" spellcheck="false"><button id="rb-${c.id}">${T.runrule}</button></div><div class="wres" role="status" aria-live="polite"></div>`;
    const inp = box.querySelector('input'), out = box.querySelector('.wres'); inp.value = w.start || '';
    const go = async () => {
      let lab; try { lab = await loadEngine(); } catch (e) { out.innerHTML = `<p class="no">${T.noload}</p>`; return; }
      let hit; try { hit = lab.run(inp.value, w.events, f); } catch (e) { out.innerHTML = `<p class="no">${esc(e.message)}</p>`; return; }
      let good = 0, bad = 0, fa = 0;
      w.events.forEach((e, i) => {
        const s = e.bad ? (hit[i] ? 'ok' : 'miss') : (hit[i] ? 'fa' : ''); if (e.bad) { bad++; if (hit[i]) good++; } else if (hit[i]) fa++;
        const tr = box.querySelector(`tr[data-r="${i}"]`); tr.className = s ? 'r-' + s : ''; tr.firstElementChild.textContent = s ? T.st[s] : '';
      });
      out.innerHTML = `<p class="${good === bad && !fa ? 'ok' : 'wa'}">${T.caught(good, bad)} ${T.alarms(fa)}</p>`;
      if (good === bad && !fa) h.reveal(box, w.code, w.doneText);
    };
    box.querySelector('button').onclick = go; inp.onkeydown = e => { if (e.key === 'Enter') go(); };
  };

  /* ---------- sort: put every item in the right group ---------- */
  W.sort = (c, box) => {
    const w = c.widget;
    box.innerHTML = `<h4>${esc(w.title)}</h4>${w.prompt ? `<p>${w.prompt}</p>` : ''}${w.items.map(i => `<div class="wsort"><label for="so-${c.id}-${i.id}">${i.label}</label><select id="so-${c.id}-${i.id}" data-s="${i.id}"><option value="">${T.pick}</option>${w.bins.map(b => `<option value="${b.id}">${esc(b.label)}</option>`).join('')}</select><p class="wa" hidden></p></div>`).join('')}
<div class="files"><button class="fbtn" id="sb-${c.id}">${T.check}</button></div><div class="wres" role="status" aria-live="polite"></div>`;
    box.querySelector(`#sb-${c.id}`).onclick = () => {
      let bad = 0;
      w.items.forEach(i => { const s = box.querySelector(`[data-s="${i.id}"]`), p = s.parentNode.querySelector('p'), ok = s.value === i.bin; if (!ok) bad++; p.hidden = ok || !s.value; p.textContent = ok || !s.value ? '' : `${T.look} ${i.why}`; });
      box.querySelector('.wres').innerHTML = bad ? `<p class="no">${T.again(bad)}</p>` : '';
      if (!bad) h.reveal(box, w.code, w.doneText);
    };
  };

  /* ---------- a small simulated shell ---------- */
  const SIG = [['ffd8ff', 'JPEG image data'], ['89504e47', 'PNG image data'], ['25504446', 'PDF document'], ['504b0304', 'Zip archive data'], ['4d5a', 'PE32 executable (Windows program)'], ['47494638', 'GIF image data']];
  const hexOf = f => f.hex ? f.hex.replace(/\s/g, '').toLowerCase() : Array.from(new TextEncoder().encode((f.text || '').slice(0, 512))).map(b => b.toString(16).padStart(2, '0')).join('');
  function split(line) {
    const out = [[]]; let cur = '', q = '', any = false;
    const push = () => { if (cur !== '' || any) out[out.length - 1].push(cur); cur = ''; any = false; };
    for (const ch of line) {
      if (q) { if (ch === q) q = ''; else cur += ch; }
      else if (ch === '"' || ch === "'") { q = ch; any = true; }
      else if (ch === '|') { push(); out.push([]); }
      else if (/\s/.test(ch)) push(); else cur += ch;
    }
    if (q) throw new Error(T.quote); push(); return out;
  }
  function exec(argv, input, fs) {
    const cmd = argv[0], flags = argv.slice(1).filter(a => /^-/.test(a)), rest = argv.slice(1).filter(a => !/^-/.test(a)), has = x => flags.some(f => !f.startsWith('--') && f.includes(x));
    const read = names => names.length ? names.map(n => { const f = fs[n.replace(/^\.\//, '')]; if (!f) throw new Error(`${cmd}: ` + T.nofile(n)); return f.text !== undefined ? f.text : '[binary]'; }).join('') : input === null ? (() => { throw new Error(T.usage(cmd)); })() : input;
    const one = () => { if (!rest.length) throw new Error(T.usage(cmd)); const f = fs[rest[rest.length - 1].replace(/^\.\//, '')]; if (!f) throw new Error(`${cmd}: ` + T.nofile(rest[rest.length - 1])); return f; };
    const L = s => { const a = s.replace(/\r/g, '').split('\n'); if (a[a.length - 1] === '') a.pop(); return a; };
    switch (cmd) {
      case 'help': case 'man': return T.help;
      case 'ls': return Object.keys(fs).sort().map(n => has('l') ? `-rw-r--r-- 1 analyst analyst ${String(hexOf(fs[n]).length / 2 | 0).padStart(6)} ${n}` : n).join('\n');
      case 'cat': return read(rest);
      case 'head': case 'tail': {
        let n = 10; const a = argv.slice(1), k = a.indexOf('-n'); let names = rest;
        if (k >= 0) { n = +a[k + 1]; names = a.filter((x, i) => i !== k && i !== k + 1); } else { const m = flags.find(f => /^-\d+$/.test(f)); if (m) n = +m.slice(1); }
        const l = L(read(names)); return (cmd === 'head' ? l.slice(0, n) : l.slice(-n)).join('\n');
      }
      case 'grep': {
        if (!rest.length) throw new Error(T.usage('grep')); const p = has('i') ? rest[0].toLowerCase() : rest[0];
        const r = L(read(rest.slice(1))).map((x, i) => [x, i + 1]).filter(([x]) => (has('i') ? x.toLowerCase() : x).includes(p) !== has('v'));
        return has('c') ? String(r.length) : r.map(([x, i]) => has('n') ? `${i}:${x}` : x).join('\n');
      }
      case 'sort': { const l = L(read(rest)); if (has('n')) l.sort((a, b) => parseFloat(a) - parseFloat(b)); else l.sort(); if (has('r')) l.reverse(); return (has('u') ? l.filter((x, i) => x !== l[i - 1]) : l).join('\n'); }
      case 'uniq': { const o = []; L(read(rest)).forEach(x => { const z = o[o.length - 1]; if (z && z[1] === x) z[0]++; else o.push([1, x]); }); return o.map(([n, x]) => has('c') ? `${String(n).padStart(7)} ${x}` : x).join('\n'); }
      case 'wc': { const s = read(rest), l = L(s).length; return has('l') ? String(l) : `${l} ${s.split(/\s+/).filter(Boolean).length} ${s.length}`; }
      case 'file': { const f = one(), x = hexOf(f), m = f.hex && SIG.find(s => x.startsWith(s[0])); return `${rest[rest.length - 1]}: ${m ? m[1] : f.hex ? 'data' : 'ASCII text'}`; }
      case 'xxd': { const x = hexOf(one()), o = []; for (let i = 0; i < x.length && i < 512; i += 32) { const s = x.slice(i, i + 32), b = s.match(/../g) || []; o.push(`${(i / 2).toString(16).padStart(8, '0')}: ${(s.match(/.{1,4}/g) || []).join(' ').padEnd(39)}  ${b.map(z => { const n = parseInt(z, 16); return n > 31 && n < 127 ? String.fromCharCode(n) : '.'; }).join('')}`); } return o.join('\n'); }
      case 'exiftool': {
        const f = one(); const wipe = flags.find(x => /=$/.test(x));
        if (wipe) { const k = wipe.replace(/^-+/, '').replace(/=$/, '').toLowerCase(); Object.keys(f.exif || {}).forEach(e => { const n = e.toLowerCase().replace(/\s/g, ''); if (k === 'all' || (/^gps(:all|\*|:\*)?$/.test(k) && n.startsWith('gps')) || k === n) delete f.exif[e]; }); return '    ' + T.gone; }
        return Object.keys(f.exif || {}).map(k => `${k.padEnd(20)}: ${f.exif[k]}`).join('\n') || `${'File Name'.padEnd(20)}: ${rest[rest.length - 1]}`;
      }
      default: throw new Error(T.nocmd(cmd));
    }
  }
  function shell(box, id, fs, onRun) {
    box.innerHTML = `<div class="wterm" id="to-${id}" role="log" tabindex="0" aria-label="${T.cmd}">${esc(T.hello)}\n</div><div class="ans" style="margin-top:6px"><input id="ti-${id}" aria-label="${T.cmd}" placeholder="ls" autocomplete="off" autocapitalize="off" spellcheck="false"><button id="tb-${id}">${T.go}</button></div>`;
    const out = box.querySelector('.wterm'), inp = box.querySelector('input'), hist = []; let hp = 0;
    const go = () => {
      const line = inp.value.trim(); if (!line) return; hist.push(line); hp = hist.length; inp.value = '';
      if (line === 'clear') { out.textContent = ''; return; }
      let r; try { r = null; for (const a of split(line)) { if (!a.length) throw new Error(T.nocmd('|')); r = exec(a, r, fs); } } catch (e) { r = e.message; }
      if (r && r.length > 20000) r = r.slice(0, 20000) + '\n...';
      out.appendChild(document.createTextNode(`$ ${line}\n${r ? r.replace(/\n$/, '') + '\n' : ''}`)); out.scrollTop = out.scrollHeight; if (onRun) onRun(fs);
    };
    box.querySelector('button').onclick = go;
    inp.onkeydown = e => { if (e.key === 'Enter') go(); else if (e.key === 'ArrowUp' && hp > 0) { inp.value = hist[--hp]; e.preventDefault(); } else if (e.key === 'ArrowDown') { hp = Math.min(hist.length, hp + 1); inp.value = hist[hp] || ''; e.preventDefault(); } };
    return inp;
  }
  W.shell = (c, box) => {
    const w = c.widget, fs = JSON.parse(JSON.stringify(w.files)); Object.values(fs).forEach(f => { if (f.txt !== undefined) f.text = f.txt; });
    box.innerHTML = `<h4>${esc(w.title)}</h4>${w.prompt ? `<p>${w.prompt}</p>` : ''}<div></div>`;
    shell(box.lastElementChild, c.id, fs, f => { if (w.goal && w.goal.k === 'nogps' && !Object.keys(f[w.goal.file].exif).some(k => /^gps/i.test(k)) && Object.keys(f[w.goal.file].exif).length >= (w.goal.keep || 0)) h.reveal(box, w.code, w.doneText); });
  };
  /* any mission with text files: the same files inside the practice shell */
  const TEXT = /\.(txt|csv|log|json|html?|js|py|conf|md|xml|yml|eml)$/i;
  W._terminal = {
    can: files => files.some(f => f.name && TEXT.test(f.name)), open: T.open, hide: T.hide,
    start: async (files, box, id) => {
      const fs = {}; await Promise.all(files.filter(f => f.name && TEXT.test(f.name)).map(async f => { try { const r = await fetch(f.path); if (r.ok) fs[f.name] = { text: await r.text() }; } catch (e) {} }));
      return shell(box, 't-' + id, fs);
    }
  };
  W._test = { firewall, policy, yara, passes, exec, split };
  return W;
};
