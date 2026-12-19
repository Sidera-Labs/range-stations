// Shared progress + "Suggested next" for the home page, the skill map and the certificates page.
// Reads progress saved in this browser (missions: ms_progress, lessons: lesson_done, weekly: weekly_done) and,
// for signed-in players, adds what the server has. Nothing here is sent anywhere.
// Mission data: window.MISSIONS (missions/data/tracks.js) or the smaller window.RANGE_STATIONS (same shape).
// Optional career quiz result: localStorage "career_quiz" = JSON array of career ids, best match first.
(() => {
  'use strict';
  const LESSON = {1:'red',2:'blue',3:'forensics',4:'intel',5:'ot',6:'crypto',7:'malware',8:'cloud',9:'ai',10:'network',11:'appsec',12:'socialeng',13:'ir',14:'grc',15:'iam',16:'osint',17:'iot',18:'wireless',19:'gamesec',20:'law'};
  const ES = {
    1:['Equipo rojo','Pentester (pruebas de penetración)'], 2:['Analista SOC','Analista de operaciones de seguridad'],
    3:['Forense','Investigador forense digital'], 4:['Inteligencia de amenazas','Analista de inteligencia de amenazas'],
    5:['ICS / OT','Ingeniero de seguridad ICS / OT'], 6:['Criptografía','Criptógrafo / descifrador de códigos'],
    7:['Análisis de malware','Analista de malware'], 8:['Seguridad en la nube','Ingeniero de seguridad en la nube'],
    9:['Seguridad de IA','Especialista en seguridad de IA'], 10:['Seguridad de redes','Ingeniero de seguridad de redes'],
    11:['Seguridad de aplicaciones','Ingeniero de seguridad de aplicaciones'], 12:['Ingeniería social','Especialista en concientización y en ingeniería social'],
    13:['Respuesta a incidentes','Respondedor de incidentes'], 14:['GRC','Analista de gobernanza, riesgo y cumplimiento'],
    15:['Identidad y acceso','Ingeniero de gestión de identidad y acceso'], 16:['OSINT','Investigador OSINT'],
    17:['Seguridad IoT','Ingeniero de seguridad IoT y sistemas embebidos'], 18:['Inalámbrica y RF','Especialista en seguridad inalámbrica y RF'],
    19:['Seguridad de videojuegos','Ingeniero de seguridad y anti-trampas de videojuegos'], 20:['Derecho y delito cibernético','Investigador de delitos cibernéticos y abogado cibernético']
  };
  const T = {
    en: { kick:'Suggested next', lesson:n => `Read the station ${n} lesson`, lessonWhy:'You started this career. The 5-minute lesson makes the missions easier.',
          mission:'Next mission', missionWhy:(d,t) => `You've solved ${d} of ${t} missions here. Keep going toward the certificate.`,
          fresh:'Try a new career', freshQuiz:'It matched your career quiz.', freshPick:'A good first pick for new players.',
          quiz:'Take the career quiz', quizWhy:"14 quick questions match you with 3 of the 20 careers. It's the best place to start.",
          all:"You've finished every mission!", allWhy:'Try this week\'s challenge, or print your certificates.', go:'go', lessonBtn:'open the lesson',
          missionBtn:'play it', quizBtn:'take the quiz', weeklyBtn:'weekly challenge', certBtn:'certificates' },
    es: { kick:'Siguiente paso sugerido', lesson:n => `Lee la lección de la estación ${n}`, lessonWhy:'Ya empezaste esta carrera. La lección de 5 minutos hace más fáciles las misiones.',
          mission:'Siguiente misión', missionWhy:(d,t) => `Llevas ${d} de ${t} misiones aquí. Sigue hasta ganar el certificado.`,
          fresh:'Prueba una carrera nueva', freshQuiz:'Coincide con tu prueba de carreras.', freshPick:'Una buena primera opción para empezar.',
          quiz:'Haz la prueba de carreras', quizWhy:'14 preguntas rápidas te conectan con 3 de las 20 carreras. Es el mejor lugar para empezar.',
          all:'¡Terminaste todas las misiones!', allWhy:'Prueba el reto de la semana o imprime tus certificados.', go:'ir', lessonBtn:'abrir la lección',
          missionBtn:'jugar', quizBtn:'hacer la prueba', weeklyBtn:'reto semanal', certBtn:'certificados' }
  };
  const read = k => { try { const v = JSON.parse(localStorage.getItem(k) || '{}'); return v && typeof v === 'object' ? v : {}; } catch (e) { return {}; } };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;' }[c]));
  const data = () => window.MISSIONS || window.RANGE_STATIONS || { stations: [], tracks: [] };
  const lang = () => (document.documentElement.lang || 'en').slice(0, 2) === 'es' ? 'es' : 'en';

  async function progress() {
    const P = read('ms_progress'), L = read('lesson_done'), W = read('weekly_done');
    let signedIn = false;
    if (window.RA && RA.signedIn()) {
      try {
        const me = await RA.me();
        if (me && Array.isArray(me.missions)) { signedIn = true; me.missions.forEach(id => { if (/^wk-/.test(id)) W[id] = true; else P[id] = true; }); }
      } catch (e) {}
    }
    return { P, L, W, signedIn };
  }

  function stations(prog) {
    const D = data(), { P, L } = prog;
    return D.stations.map(s => {
      const tracks = D.tracks.filter(t => t.station === s.n), chs = [];
      tracks.forEach(t => t.challenges.forEach(c => chs.push({ id: c.id, level: c.level, title: c.title, track: t.id, trackName: t.name })));
      const solved = chs.filter(c => P[c.id]).length, lessonId = LESSON[s.n], les = L[lessonId];
      return { n: s.n, c: s.c, k: s.k, career: s.career, lesson: lessonId, lessonDone: !!les, lessonScore: les || null,
               tracks, challenges: chs, total: chs.length, solved, cert: chs.length > 0 && solved === chs.length, started: solved > 0 || !!les };
    });
  }

  function label(s, l) { return l === 'es' && ES[s.n] ? { k: ES[s.n][0], career: ES[s.n][1] } : { k: s.k, career: s.career }; }

  // Best next step: an unread lesson in a career you started -> the next unsolved mission there (beginner first)
  // -> a new career (career quiz match, else a good first pick) -> the career quiz -> the weekly challenge.
  function pick(list) {
    const open = list.filter(s => s.started && !s.cert).sort((a, b) => (b.solved / b.total) - (a.solved / a.total) || a.n - b.n);
    for (const s of open) if (!s.lessonDone) return { type: 'lesson', s };
    for (const s of open) {
      const left = s.challenges.filter(c => !c.done);
      const c = left.find(x => x.level === 'beginner') || left[0];
      if (c) return { type: 'mission', s, c };
    }
    let quiz = []; try { quiz = JSON.parse(localStorage.getItem('career_quiz') || '[]'); } catch (e) {}
    if (!Array.isArray(quiz)) quiz = [];
    const fromQuiz = quiz.map(id => list.find(s => s.lesson === id)).find(s => s && !s.started);
    if (fromQuiz) return { type: 'fresh', s: fromQuiz, quiz: true };
    if (!list.some(s => s.started)) return { type: 'quiz' };
    const first = list.find(s => !s.started && s.n <= 5) || list.find(s => !s.started);
    if (first) return { type: 'fresh', s: first, quiz: false };
    return { type: 'all' };
  }

  // Mark each challenge as done so pick() can see it.
  function withDone(list, P) { list.forEach(s => s.challenges.forEach(c => { c.done = !!P[c.id]; })); return list; }

  // root = path from the page to the hub root ('' , '../' or '../../'); lessons in Spanish live at lessons/<id>/es/.
  function cardHTML(p, root, l) {
    const t = T[l], es = l === 'es';
    const lessonURL = s => `${root}lessons/${s.lesson}/${es ? 'es/' : ''}`;
    let kick = t.kick, h = '', why = '', btns = '', c = '#2ef2ff';
    if (p.type === 'lesson') { const n = label(p.s, l); c = p.s.c; h = `${t.lesson(p.s.n)}: ${esc(n.career)}`; why = t.lessonWhy;
      btns = `<a class="btn solid" style="--c:${c}" href="${lessonURL(p.s)}">&gt; ${t.lessonBtn}</a>`; }
    else if (p.type === 'mission') { c = p.s.c; h = `${t.mission}: ${esc(p.c.title)}`; why = `${esc(p.c.trackName)} · ` + t.missionWhy(p.s.solved, p.s.total);
      btns = `<a class="btn solid" style="--c:${c}" href="${root}missions/#${encodeURIComponent(p.c.track)}">&gt; ${t.missionBtn}</a>`; }
    else if (p.type === 'fresh') { const n = label(p.s, l); c = p.s.c; h = `${t.fresh}: ${esc(n.career)}`; why = p.quiz ? t.freshQuiz : t.freshPick;
      btns = `<a class="btn solid" style="--c:${c}" href="${lessonURL(p.s)}">&gt; ${t.lessonBtn}</a><a class="btn" style="--c:${c}" href="${root}missions/#${encodeURIComponent(p.s.tracks[0] ? p.s.tracks[0].id : '')}">&gt; ${t.missionBtn}</a>`; }
    else if (p.type === 'quiz') { c = '#ffb020'; h = t.quiz; why = t.quizWhy;
      btns = `<a class="btn solid" style="--c:${c}" href="${root}careers/${es ? 'es/' : ''}">&gt; ${t.quizBtn}</a>`; }
    else { c = '#39ff88'; h = t.all; why = t.allWhy;
      btns = `<a class="btn solid" style="--c:${c}" href="${root}weekly/${es ? 'es/' : ''}">&gt; ${t.weeklyBtn}</a><a class="btn" style="--c:${c}" href="${root}certificate/${es ? 'es/' : ''}">&gt; ${t.certBtn}</a>`; }
    return `<div class="nextcard" style="--c:${c}"><div><div class="kick" style="color:${c}">${kick}</div><h3>${h}</h3><p>${why}</p></div><div class="btns">${btns}</div></div>`;
  }

  async function render(el, root) {
    if (!el) return null;
    const prog = await progress(), list = withDone(stations(prog), prog.P), p = pick(list);
    el.innerHTML = cardHTML(p, root || '', lang());
    return { prog, list, pick: p };
  }

  window.RangeNext = { LESSON, ES, T, read, esc, lang, data, progress, stations: prog => withDone(stations(prog), prog.P), label, pick, cardHTML, render };
})();
