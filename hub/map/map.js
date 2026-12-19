// Skill map: all 20 career stations with lesson, mission and certificate progress (from this browser, plus the
// server for signed-in players). Built as an ordered list so it reads well with a screen reader.
(async () => {
  'use strict';
  const RN = window.RangeNext, $ = id => document.getElementById(id);
  if (!RN || !window.MISSIONS) return;
  const l = RN.lang(), es = l === 'es', root = es ? '../../' : '../', sub = es ? 'es/' : '';
  const S = es ? {
    tiers: [['Empieza aquí', 'Las 5 estaciones del evento original. Un gran lugar para empezar.'],
            ['Desarrolla tus habilidades', 'Códigos, malware, la nube, IA, redes, apps, personas e incidentes.'],
            ['Especialízate', 'Reglas, identidad, investigaciones, dispositivos, señales, juegos y la ley.']],
    station: 'Estación', lessonDone: s => `lección hecha (${s.score}/${s.of})`, lessonNo: 'lección: sin empezar',
    ms: (d, t) => `misiones ${d}/${t}`, cert: 'certificado ganado', lesson: 'lección', missions: 'misiones', certBtn: 'certificado',
    sum: (a, b, c) => `${a}/20 lecciones · ${b} misiones resueltas · ${c}/20 certificados`
  } : {
    tiers: [['Start here', 'The 5 stations from the original event. A great place to begin.'],
            ['Build your skills', 'Codes, malware, the cloud, AI, networks, apps, people and incidents.'],
            ['Specialize', 'Rules, identity, investigations, devices, signals, games and the law.']],
    station: 'Station', lessonDone: s => `lesson done (${s.score}/${s.of})`, lessonNo: 'lesson: not started',
    ms: (d, t) => `missions ${d}/${t}`, cert: 'certificate earned', lesson: 'lesson', missions: 'missions', certBtn: 'certificate',
    sum: (a, b, c) => `${a}/20 lessons · ${b} missions solved · ${c}/20 certificates`
  };
  const TIERS = [[1, 5], [6, 13], [14, 20]];

  async function draw() {
    const prog = await RN.progress(), list = RN.stations(prog);
    $('next').innerHTML = RN.cardHTML(RN.pick(list), root, l);
    const lessons = list.filter(s => s.lessonDone).length, solved = list.reduce((a, s) => a + s.solved, 0), certs = list.filter(s => s.cert).length;
    $('sum').textContent = S.sum(lessons, solved, certs);
    $('map').innerHTML = TIERS.map(([a, b], i) => `<section class="tier" aria-labelledby="t${i}"><h2 id="t${i}"><span class="tn">${i + 1}</span>${S.tiers[i][0]}</h2><p class="note">${S.tiers[i][1]}</p>
<ol class="nodes" start="${a}">${list.filter(s => s.n >= a && s.n <= b).map(s => {
      const nm = RN.label(s, l), pct = s.total ? Math.round(100 * s.solved / s.total) : 0;
      const state = s.cert ? 'cert' : s.started ? 'prog' : 'new';
      return `<li class="node ${state}" style="--c:${s.c};--p:${pct}">
<div class="ring" aria-hidden="true"><span>${s.cert ? '&#9733;' : s.n}</span></div>
<div class="body"><div class="kick">${S.station} ${s.n} · ${RN.esc(nm.k)}</div>
<h3><a href="${root}lessons/${s.lesson}/${sub}">${RN.esc(nm.career)}</a></h3>
<p class="stat"><span class="${s.lessonDone ? 'done' : ''}">${s.lessonDone ? S.lessonDone(s.lessonScore) : S.lessonNo}</span> · <span class="${s.cert ? 'done' : ''}">${S.ms(s.solved, s.total)}</span>${s.cert ? ` · <span class="done">${S.cert}</span>` : ''}</p>
<div class="bar" aria-hidden="true"><i style="width:${pct}%"></i></div>
<div class="btns"><a class="btn" href="${root}lessons/${s.lesson}/${sub}">&gt; ${S.lesson}</a><a class="btn" href="${root}missions/#${encodeURIComponent(s.tracks[0] ? s.tracks[0].id : '')}">&gt; ${S.missions}</a><a class="btn${s.cert ? ' solid' : ''}" href="${root}certificate/${sub}#s${s.n}">&gt; ${S.certBtn}</a></div></div></li>`;
    }).join('')}</ol></section>`).join('');
  }
  const acct = $('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  await draw();
})();
