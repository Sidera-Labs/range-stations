/* Passwords and hashing lab: strength checker, hasher with salt, and a wordlist "crack" demo on a made-up leak.
   Everything runs in this browser; nothing typed here is sent anywhere. */
(function () {
  "use strict";
  const ES = document.documentElement.lang === 'es';
  const $ = id => document.getElementById(id);
  const T = ES ? {
    len: 'largo', chars: 'caracteres', kinds: n => n === 1 ? '1 tipo' : `${n} tipos`, common: 'Está en la lista de contraseñas más comunes: se adivina al instante.',
    pattern: { year: 'Termina con un año: los atacantes prueban años primero.', seq: 'Tiene una secuencia de teclado o números (como qwerty o 1234).', repeat: 'Repite el mismo carácter muchas veces.', word: 'Contiene una palabra muy común (como password o admin).', season: 'Usa una estación o un mes con un número: es un patrón muy usado.' },
    online: 'Adivinando en el sitio web (10 intentos por segundo)', offline: 'Con una copia robada y un hash rápido (10 mil millones por segundo)', slow: 'Con un hash lento como bcrypt (10 mil por segundo)',
    levels: ['muy débil', 'débil', 'regular', 'fuerte', 'muy fuerte'], instant: 'al instante', sec: 'segundos', min: 'minutos', hr: 'horas', day: 'días', yr: 'años', ever: 'más que la edad del universo',
    found: (u, p) => `${u}: descifrada → "${p}"`, notfound: u => `${u}: no está en la lista`, tried: n => `Se probaron ${n} contraseñas comunes.`, bits: 'bits'
  } : {
    len: 'length', chars: 'characters', kinds: n => n === 1 ? '1 kind' : `${n} kinds`, common: "It's on the list of most common passwords: it would be guessed instantly.",
    pattern: { year: 'It ends with a year: attackers try years first.', seq: 'It has a keyboard or number run (like qwerty or 1234).', repeat: 'It repeats the same character many times.', word: 'It contains a very common word (like password or admin).', season: 'It uses a season or month plus a number: a very common pattern.' },
    online: 'Guessing on the website (10 tries a second)', offline: 'With a stolen copy and a fast hash (10 billion a second)', slow: 'With a slow hash like bcrypt (10,000 a second)',
    levels: ['very weak', 'weak', 'fair', 'strong', 'very strong'], instant: 'instantly', sec: 'seconds', min: 'minutes', hr: 'hours', day: 'days', yr: 'years', ever: 'longer than the age of the universe',
    found: (u, p) => `${u}: cracked → "${p}"`, notfound: u => `${u}: not on the list`, tried: n => `Tried ${n} common passwords.`, bits: 'bits'
  };
  const L = window.PWLAB;
  async function sha(s) { return window.Practice.sha256(s); }

  function human(sec) {
    if (sec < 1) return T.instant;
    const u = [[31557600, T.yr], [86400, T.day], [3600, T.hr], [60, T.min], [1, T.sec]];
    if (sec > 31557600 * 1.4e10) return T.ever;
    for (const [s, n] of u) if (sec >= s) { const v = sec / s; return (v >= 1e6 ? v.toExponential(1).replace('e+', ' × 10^') : Math.round(v).toLocaleString(ES ? 'es' : 'en')) + ' ' + n; }
    return T.instant;
  }

  function strength(pw) {
    const low = pw.toLowerCase(), notes = [];
    let pool = 0; const kinds = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^a-zA-Z0-9 ]/, / /].filter(r => r.test(pw));
    if (/[a-z]/.test(pw)) pool += 26; if (/[A-Z]/.test(pw)) pool += 26; if (/[0-9]/.test(pw)) pool += 10; if (/[^a-zA-Z0-9 ]/.test(pw)) pool += 33; if (/ /.test(pw)) pool += 1;
    let bits = pw.length ? pw.length * Math.log2(Math.max(pool, 2)) : 0;
    const base = low.replace(/[0-9!@#$%^&*.?]+$/, '').replace(/^[0-9]+/, '');
    if (L.common.includes(low) || L.common.includes(base)) { notes.push(T.common); bits = Math.min(bits, 10); }
    if (/(19|20)\d\d[!.?]*$/.test(pw)) { notes.push(T.pattern.year); bits -= 10; }
    if (/(qwert|asdf|zxcv|1234|2345|3456|4567|5678|6789|abcd)/.test(low)) { notes.push(T.pattern.seq); bits -= 12; }
    if (/(.)\1{2,}/.test(pw)) { notes.push(T.pattern.repeat); bits -= 8; }
    if (/(password|admin|letmein|welcome|login|contrase)/.test(low)) { notes.push(T.pattern.word); bits -= 15; }
    if (/(spring|summer|fall|autumn|winter|verano|invierno|january|june|july|december|enero|junio|julio|diciembre)\d/.test(low)) { notes.push(T.pattern.season); bits -= 15; }
    bits = Math.max(0, Math.round(bits));
    const level = bits < 28 ? 0 : bits < 40 ? 1 : bits < 60 ? 2 : bits < 80 ? 3 : 4;
    return { bits, level, notes, kinds: kinds.length, len: pw.length };
  }

  function meter() {
    const pw = $('pw').value, s = strength(pw), g = Math.pow(2, s.bits) / 2;
    $('pwout').innerHTML = !pw ? '' : `<p class="lvl${s.level}"><b>${T.levels[s.level]}</b> · ${s.len} ${T.chars} · ${T.kinds(s.kinds)} · ~${s.bits} ${T.bits}</p>
<div class="gauge"><span style="width:${(s.level + 1) * 20}%" class="lvl${s.level}"></span></div>
<ul>${s.notes.map(n => `<li>${n}</li>`).join('')}</ul>
<table class="times"><tr><td>${T.online}</td><td>${human(g / 10)}</td></tr><tr><td>${T.slow}</td><td>${human(g / 1e4)}</td></tr><tr><td>${T.offline}</td><td>${human(g / 1e10)}</td></tr></table>`;
  }

  async function hasher() {
    const t = $('htext').value, salt = $('hsalt').value;
    $('hout').textContent = await sha(salt + t);
  }

  async function crack() {
    const out = [], hashes = {};
    for (const w of L.wordlist) hashes[await sha(w)] = w;
    for (const u of L.leak) out.push(hashes[u.hash] ? `<li class="cr">${T.found(u.user, hashes[u.hash])}</li>` : `<li>${T.notfound(u.user)}</li>`);
    $('crackout').innerHTML = `<p class="small">${T.tried(L.wordlist.length)}</p><ul>${out.join('')}</ul>`;
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('pw').addEventListener('input', meter);
    $('show').addEventListener('change', () => { $('pw').type = $('show').checked ? 'text' : 'password'; });
    $('htext').addEventListener('input', hasher); $('hsalt').addEventListener('input', hasher); hasher();
    $('leak').innerHTML = L.leak.map(u => `<tr><td>${u.user}</td><td><code>${u.hash}</code></td></tr>`).join('');
    $('words').textContent = L.wordlist.join(', ');
    $('crack').addEventListener('click', crack);
  });
  window.PwLab = { strength };
})();
