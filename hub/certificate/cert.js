// Certificates: finish every mission in a career station to print a certificate for it.
// The name typed for printing stays on this page only. It is never saved, put in the address or sent anywhere.
(async () => {
  'use strict';
  const RN = window.RangeNext, $ = id => document.getElementById(id);
  if (!RN || !window.MISSIONS) return;
  const l = RN.lang(), es = l === 'es', root = es ? '../../' : '../';
  const S = es ? {
    station: 'Estación', earned: 'Certificado ganado', print: 'imprimir certificado', left: (d, t) => `${d} de ${t} misiones. Te faltan ${t - d}.`,
    what: 'Lo que falta', play: 'jugar', back: '< todos los certificados', title: 'Certificado de finalización', certifies: 'Se certifica que',
    completed: 'completó todas las misiones de la carrera de', missions: (t, b, a) => `${t} misiones · ${b} principiante · ${a} avanzado`,
    blank: 'tu nombre aquí', sum: (c) => `${c} de 20 certificados ganados`, locale: 'es',
    code: c => `Código del certificado: ${c} · verifícalo en cyberstartline.com/verify`, guest: 'Inicia sesión con una cuenta para que tu certificado tenga un código que otros puedan verificar.'
  } : {
    station: 'Station', earned: 'Certificate earned', print: 'print certificate', left: (d, t) => `${d} of ${t} missions. ${t - d} to go.`,
    what: "What's left", play: 'play', back: '< all certificates', title: 'Certificate of completion', certifies: 'This certifies that',
    completed: 'completed every mission in the career path', missions: (t, b, a) => `${t} missions · ${b} beginner · ${a} advanced`,
    blank: 'your name here', sum: (c) => `${c} of 20 certificates earned`, locale: 'en',
    code: c => `Certificate code: ${c} · check it at cyberstartline.com/verify`, guest: 'Sign in with an account so your certificate gets a code others can check.'
  };
  let list = [];

  function listView() {
    $('view').hidden = true; $('list').hidden = false;
    $('sum').textContent = S.sum(list.filter(s => s.cert).length);
    $('list').innerHTML = list.map(s => {
      const nm = RN.label(s, l);
      if (s.cert) return `<li class="cc earned" style="--c:${s.c}" id="s${s.n}"><div class="kick">${S.station} ${s.n} · ${RN.esc(nm.k)}</div><h3>${RN.esc(nm.career)}</h3>
<p class="done">&#9733; ${S.earned}</p><button type="button" class="btn solid" data-n="${s.n}">&gt; ${S.print}</button></li>`;
      const left = s.challenges.filter(c => !c.done), byTrack = {};
      left.forEach(c => { (byTrack[c.track] = byTrack[c.track] || { name: c.trackName, items: [] }).items.push(c); });
      return `<li class="cc locked" style="--c:${s.c}" id="s${s.n}"><div class="kick">${S.station} ${s.n} · ${RN.esc(nm.k)}</div><h3>${RN.esc(nm.career)}</h3>
<p class="stat">${S.left(s.solved, s.total)}</p><div class="bar" aria-hidden="true"><i style="width:${s.total ? Math.round(100 * s.solved / s.total) : 0}%"></i></div>
<details><summary>${S.what}</summary>${Object.entries(byTrack).map(([tid, t]) => `<p class="tr"><a href="${root}missions/#${encodeURIComponent(tid)}">${RN.esc(t.name)}</a> &gt; ${S.play}</p><ul>${t.items.map(c => `<li><span class="lv ${c.level}">${es ? ({ beginner: 'principiante', intermediate: 'intermedio', advanced: 'avanzado' }[c.level] || c.level) : c.level}</span> ${RN.esc(c.title)}</li>`).join('')}</ul>`).join('')}</details></li>`;
    }).join('');
    document.querySelectorAll('#list button[data-n]').forEach(b => b.addEventListener('click', () => { location.hash = 's' + b.dataset.n + '-print'; }));
  }

  function certView(s) {
    const nm = RN.label(s, l), b = s.challenges.filter(c => c.level === 'beginner').length;
    $('list').hidden = true; $('view').hidden = false;
    const date = new Date().toLocaleDateString(S.locale, { year: 'numeric', month: 'long', day: 'numeric' });
    $('cert').style.setProperty('--c', s.c);
    $('c-title').textContent = S.title; $('c-certifies').textContent = S.certifies; $('c-completed').textContent = S.completed;
    $('c-career').textContent = nm.career; $('c-station').textContent = `${S.station} ${s.n} · ${nm.k}`;
    $('c-missions').textContent = S.missions(s.total, b, s.total - b); $('c-date').textContent = date;
    const name = $('name'), out = $('c-name');
    const show = () => { const v = name.value.trim(); out.textContent = v || S.blank; out.classList.toggle('empty', !v); };
    name.value = ''; show();
    name.oninput = show;
    name.focus();
    const cc = $('c-code'); cc.hidden = true; cc.textContent = ''; cc.classList.remove('noprint');
    if (window.RA && RA.signedIn()) {
      RA.api('/cert/issue', 'POST', { station: s.n }).then(r => { if (r && r.ok) { cc.textContent = S.code(r.code); cc.hidden = false; } }).catch(() => {});
    } else { cc.textContent = S.guest; cc.hidden = false; cc.classList.add('noprint'); }
  }

  function route() {
    const m = location.hash.match(/^#s(\d+)(-print)?$/), s = m && list.find(x => x.n === +m[1]);
    if (s && m[2] && s.cert) { certView(s); return; }
    listView();
    if (s) { const el = $('s' + s.n); if (el) { el.scrollIntoView({ block: 'center' }); el.classList.add('focus'); const d = el.querySelector('details'); if (d) d.open = true; } }
  }

  $('printbtn').addEventListener('click', () => window.print());
  $('backbtn').addEventListener('click', () => { $('name').value = ''; location.hash = ''; });
  window.addEventListener('hashchange', route);
  window.addEventListener('pagehide', () => { $('name').value = ''; });    // the name never outlives the page
  const acct = $('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  const prog = await RN.progress(); list = RN.stations(prog);
  route();
})();
