// "My path": turns the career quiz result into a short plan and ticks steps off as they get done.
// The chosen careers stay in this browser (my_path); progress comes from assets/next.js. Nothing here is sent anywhere.
(async () => {
  'use strict';
  const RN = window.RangeNext, $ = id => document.getElementById(id); if (!RN || !window.MISSIONS) return;
  const l = RN.lang(), es = l === 'es', root = es ? '../../' : '../', X = es && window.MISSIONS_ES, esc = RN.esc;
  const T = es ? {
    basics: 'Lo básico', basicsP: 'Dos lecciones de cinco minutos: cómo funciona internet y por qué el permiso es la regla #1.', b1: 'internet', b2: 'permiso',
    lesson: n => `Lección: ${n}`, lessonP: 'Cinco minutos: qué hace este trabajo, con un ejemplo y una revisión rápida.', open: 'abrir la lección',
    first: 'Tus primeras misiones', firstP: s => `Las dos misiones de principiante de ${s}. Las pistas siempre están ahí.`, play: 'jugar',
    tool: n => `Practica con una herramienta: ${n}`, toolP: 'Pruébala unos minutos. Marca la casilla cuando la hayas usado.', toolB: 'abrir la herramienta', did: 'Ya la probé',
    adv: 'Termina la historia', advP: s => `Las dos misiones avanzadas de ${s}. Son más difíciles: toma notas de lo que vas encontrando.`,
    lab: 'Sube de nivel en el laboratorio', labP: 'Dos tareas reales del trabajo en el laboratorio de la carrera.',
    fix: 'Ahora arréglalo', fixP: 'Dos problemas que arreglas tú: cambias algo y ves si funciona.',
    cap: 'Reto final', capP: s => `${s}: un caso grande que combina varias carreras. Invita a un amigo si quieres.`,
    second: n => `Prueba tu segunda opción: ${n}`, secondP: 'Su lección y sus dos primeras misiones. Comparar dos carreras te ayuda a decidir.', secL: 'lección', secM: 'misiones',
    cert: 'Gana tu certificado', certP: (d, t) => `Resuelve todas las misiones de tu carrera. Llevas ${d} de ${t}.`, certB: 'ver mis certificados', left: 'misiones que faltan',
    now: 'estás aquí', done: 'hecho', sum: (d, t) => `${d} de ${t} pasos hechos`, all: '¡Terminaste tu camino! Haz tu portafolio para mostrarlo.', port: 'hacer mi portafolio',
    main: 'Tu carrera', other: 'Tu segunda opción', from: 'De tu prueba de carreras:', noquiz: 'Todavía no haces la prueba de carreras. Hazla (14 preguntas) o elige una carrera abajo.', quiz: 'hacer la prueba', retake: 'repetir la prueba'
  } : {
    basics: 'The basics', basicsP: 'Two five-minute lessons: how the internet works, and why permission is rule #1.', b1: 'internet', b2: 'permission',
    lesson: n => `Lesson: ${n}`, lessonP: 'Five minutes: what this job does, with an example and a quick check.', open: 'open the lesson',
    first: 'Your first missions', firstP: s => `The two beginner missions in ${s}. Hints are always there.`, play: 'play',
    tool: n => `Practice with a tool: ${n}`, toolP: 'Try it for a few minutes. Tick the box when you have used it.', toolB: 'open the tool', did: 'I tried it',
    adv: 'Finish the story', advP: s => `The two advanced missions in ${s}. They're harder: take notes on what you find.`,
    lab: 'Level up in the Career Lab', labP: 'Two real tasks from the job in this career\'s lab.',
    fix: 'Now fix it', fixP: 'Two problems that you fix yourself: change something and see if it works.',
    cap: 'Capstone', capP: s => `${s}: one big case that mixes several careers. Bring a friend if you like.`,
    second: n => `Try your second match: ${n}`, secondP: 'Its lesson and first two missions. Comparing two careers helps you decide.', secL: 'lesson', secM: 'missions',
    cert: 'Earn your certificate', certP: (d, t) => `Solve every mission in your career. You have ${d} of ${t}.`, certB: 'see my certificates', left: 'missions left',
    now: 'you are here', done: 'done', sum: (d, t) => `${d} of ${t} steps done`, all: 'You finished your path! Make your portfolio to show it off.', port: 'make my portfolio',
    main: 'Your career', other: 'Your second match', from: 'From your career quiz:', noquiz: 'You haven\'t taken the career quiz yet. Take it (14 questions), or just choose a career below.', quiz: 'take the quiz', retake: 'retake the quiz'
  };
  const TOOL = { red: 'passwords', blue: 'rules', forensics: 'terminal', intel: 'logs', ot: 'packets', crypto: 'passwords', malware: 'rules', cloud: 'logs', ai: 'rules', network: 'packets', appsec: 'logs', socialeng: 'passwords',
    ir: 'logs', grc: 'passwords', iam: 'passwords', osint: 'terminal', iot: 'packets', wireless: 'packets', gamesec: 'logs', law: 'logs' };
  const TN = es ? { passwords: 'laboratorio de contraseñas', rules: 'laboratorio de reglas de detección', terminal: 'terminal de Linux', logs: 'visor de registros', packets: 'visor de paquetes' }
                : { passwords: 'password lab', rules: 'detection-rule lab', terminal: 'Linux terminal', logs: 'log viewer', packets: 'packet viewer' };
  const toolURL = k => k === 'terminal' ? `${root}terminal/${es ? 'es/' : ''}` : `${root}tools/${k}/${es && (k === 'rules' || k === 'passwords') ? 'es/' : ''}`;
  const lessonURL = id => `${root}lessons/${id}/${es ? 'es/' : ''}`, mURL = id => `${root}missions/#${encodeURIComponent(id)}`;
  const story = t => (X && X.tracks[t.id] ? X.tracks[t.id].name : t.name).replace(/^(Capstone|Reto final): /, '');
  const get = k => { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }, put = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };

  const prog = await RN.progress(), list = RN.stations(prog), by = id => list.find(s => s.lesson === id);
  let quiz = get('career_quiz'); quiz = Array.isArray(quiz) ? quiz.filter(by) : [];
  let my = get('my_path') || {}; if (!by(my.a)) my.a = null; if (!by(my.b)) my.b = null;
  // A new quiz result replaces a path that came from an older one; a career picked by hand stays.
  if (quiz.length && (!my.a || (my.quiz && my.quiz !== quiz.join()))) my = { a: quiz[0], b: quiz[1], quiz: quiz.join() };

  function steps(a, b) {
    const D = window.MISSIONS, done = ids => ids.every(id => prog.P[id]), L = id => !!prog.L[id];
    const st = a.tracks.find(t => t.id !== 'lab-' + a.n && D.tracks.some(c => !c.station && c.name === 'Capstone: ' + t.name)) || a.tracks[0];
    const lab = a.tracks.find(t => t.id === 'lab-' + a.n), cap = D.tracks.find(c => !c.station && c.name === 'Capstone: ' + st.name);
    const ids = (t, lv) => t.challenges.filter(c => c.level === lv).map(c => c.id), an = RN.label(a, l).career, k = TOOL[a.lesson];
    const out = [
      { h: T.basics, p: T.basicsP, ok: L('f-internet') && L('f-permission'), b: [[T.b1, `${root}foundations/internet/${es ? 'es/' : ''}`], [T.b2, `${root}foundations/permission/${es ? 'es/' : ''}`]] },
      { h: T.lesson(an), p: T.lessonP, ok: L(a.lesson), b: [[T.open, lessonURL(a.lesson)]] },
      { h: T.first, p: T.firstP(story(st)), ok: done(ids(st, 'beginner')), b: [[T.play, mURL(st.id)]] },
      { h: T.tool(TN[k]), p: T.toolP, ok: !!(my.tools || {})[k], tool: k, b: [[T.toolB, toolURL(k)]] },
      { h: T.adv, p: T.advP(story(st)), ok: done(ids(st, 'advanced')), b: [[T.play, mURL(st.id)]] },
      { h: T.lab, p: T.labP, ok: done(ids(lab, 'intermediate')), b: [[T.play, mURL(lab.id)]] },
      { h: T.fix, p: T.fixP, ok: done(ids(lab, 'advanced')), b: [[T.play, mURL(lab.id)]] }];
    if (cap) out.push({ h: T.cap, p: T.capP(story(cap)), ok: done(cap.challenges.map(c => c.id)), b: [[T.play, mURL(cap.id)]] });
    if (b) { const t = b.tracks[0]; out.push({ h: T.second(RN.label(b, l).career), p: T.secondP, ok: L(b.lesson) && done(ids(t, 'beginner')), b: [[T.secL, lessonURL(b.lesson)], [T.secM, mURL(t.id)]] }); }
    const next = a.challenges.find(c => !c.done);
    out.push({ h: T.cert, p: T.certP(a.solved, a.total), ok: a.cert, b: next ? [[T.left, mURL(next.track)], [T.certB, `${root}certificate/${es ? 'es/' : ''}`]] : [[T.certB, `${root}certificate/${es ? 'es/' : ''}`]] });
    return out;
  }

  function draw() {
    const opts = sel => list.map(s => `<option value="${s.lesson}"${s.lesson === sel ? ' selected' : ''}>${esc(RN.label(s, l).career)}</option>`).join('');
    $('pick').innerHTML = (quiz.length ? `<p class="small" style="margin:0 0 8px">${T.from} ${quiz.map(id => `<button type="button" class="pickb" data-a="${id}" aria-pressed="${my.a === id}">${esc(RN.label(by(id), l).career)}</button>`).join(' ')} <a href="${root}careers/${es ? 'es/' : ''}">${T.retake}</a></p>`
      : `<p>${T.noquiz} <a class="btn solid" style="--c:#ffb020" href="${root}careers/${es ? 'es/' : ''}">&gt; ${T.quiz}</a></p>`) +
      `<div class="controls"><div><label for="pa">${T.main}</label><select id="pa"><option value="">...</option>${opts(my.a)}</select></div><div><label for="pb">${T.other}</label><select id="pb"><option value="">...</option>${opts(my.b)}</select></div></div>`;
    $('pa').onchange = e => choose(e.target.value, my.b); $('pb').onchange = e => choose(my.a, e.target.value);
    document.querySelectorAll('.pickb').forEach(b => b.onclick = () => { const a = b.dataset.a; choose(a, quiz.find(x => x !== a), true); const n = document.querySelector(`.pickb[data-a="${a}"]`); if (n) n.focus(); });
    const a = by(my.a), b = my.b !== my.a ? by(my.b) : null;
    if (!a) { $('sum').textContent = ''; $('plan').innerHTML = ''; return; }
    const S = steps(a, b), n = S.filter(s => s.ok).length, cur = S.findIndex(s => !s.ok);
    $('sum').textContent = T.sum(n, S.length);
    $('plan').style.setProperty('--c', a.c);
    $('plan').innerHTML = S.map((s, i) => `<li class="${s.ok ? 'ok' : i === cur ? 'cur' : ''}"${i === cur ? ' aria-current="step"' : ''}><span class="n" aria-hidden="true">${s.ok ? '&#10003;' : i + 1}</span><div><h3>${esc(s.h)} ${s.ok ? `<span class="tag">${T.done}</span>` : i === cur ? `<span class="tag now">${T.now}</span>` : ''}</h3><p>${esc(s.p)}</p>
<div class="btns">${s.b.map(([t, h], j) => `<a class="btn${i === cur && !j ? ' solid' : ''}" href="${h}">&gt; ${esc(t)}</a>`).join('')}${s.tool ? `<label class="tick"><input type="checkbox" data-tool="${s.tool}"${s.ok ? ' checked' : ''}> ${T.did}</label>` : ''}</div></div></li>`).join('') +
      (cur < 0 ? `<li class="cur"><span class="n" aria-hidden="true">&#9733;</span><div><h3>${T.all}</h3><div class="btns"><a class="btn solid" href="${root}portfolio/${es ? 'es/' : ''}">&gt; ${T.port}</a></div></div></li>` : '');
    document.querySelectorAll('[data-tool]').forEach(c => c.onchange = () => { my.tools = Object.assign({}, my.tools, { [c.dataset.tool]: c.checked }); put('my_path', my); draw(); const n = document.querySelector('[data-tool]'); if (n) n.focus(); });
  }
  function choose(a, b, fromQuiz) { my = { a: a || null, b: b || null, quiz: fromQuiz ? quiz.join() : '', tools: my.tools }; put('my_path', my); draw(); }
  if (my.a) put('my_path', my);
  const acct = $('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  draw();
})();
