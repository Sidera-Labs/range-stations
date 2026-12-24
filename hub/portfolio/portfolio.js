// Portfolio: a one-page summary of real progress, to print or copy into an application.
// The name and school typed here stay on this page only. They are never saved, put in the address or sent anywhere.
(async () => {
  'use strict';
  const RN = window.RangeNext, $ = id => document.getElementById(id); if (!RN || !window.MISSIONS) return;
  const l = RN.lang(), es = l === 'es', X = es && window.MISSIONS_ES, esc = RN.esc, root = es ? '../../' : '../';
  // [after 2 solved missions, after the Career Lab]
  const SK = es ? {
    1: ['encontrar puntos débiles en sitios web de práctica, con permiso', 'trabajar dentro de un alcance escrito y comprobar que los arreglos funcionan'], 2: ['leer registros de seguridad para detectar ataques', 'escribir y ajustar reglas de detección'],
    3: ['recuperar pistas de archivos, fotos y registros', 'identificar archivos por su firma y cuidar la cadena de custodia'], 4: ['conectar indicadores para reconocer a un grupo de atacantes', 'relacionar ataques con MITRE ATT&CK y crear listas de bloqueo seguras'],
    5: ['entender cómo se protegen los controles de plantas de agua y energía', 'corregir alarmas y reglas de firewall para equipos industriales'], 6: ['descifrar códigos y reconocer cifrado y codificación', 'guardar contraseñas y claves de forma segura en el código'],
    7: ['analizar el comportamiento de malware con muestras inofensivas de texto', 'escribir reglas YARA que detectan variantes'], 8: ['encontrar errores de configuración en la nube', 'aplicar el mínimo privilegio en políticas y firewalls de la nube'],
    9: ['probar chatbots contra la inyección de instrucciones', 'quitar secretos de las instrucciones de una IA'], 10: ['leer tráfico de red y encontrar lo que no pertenece', 'ordenar y probar reglas de firewall'],
    11: ['encontrar fallas en aplicaciones web de práctica', 'arreglar código contra la inyección SQL y el XSS'], 12: ['reconocer phishing y otros engaños', 'diseñar procesos que detienen estafas de pago y visitantes falsos'],
    13: ['armar la línea de tiempo de un ataque', 'ordenar los pasos de respuesta y encontrar la causa raíz'], 14: ['medir riesgos y revisar reglas de seguridad', 'poner al día una política de contraseñas según un estándar'],
    15: ['revisar quién tiene acceso a qué', 'dar solo los permisos necesarios y diseñar una recuperación de cuentas segura'], 16: ['investigar con información pública de forma ética', 'quitar datos de ubicación de fotos y perfiles'],
    17: ['encontrar riesgos en aparatos inteligentes', 'configurar un broker de mensajes para que solo entren aparatos conocidos'], 18: ['reconocer riesgos en redes Wi-Fi y señales de radio', 'asegurar la conexión Bluetooth de un aparato'],
    19: ['detectar trampas en datos de videojuegos', 'mover decisiones del juego al servidor para detener trampas'], 20: ['distinguir pruebas autorizadas de delitos informáticos', 'aplicar reglas de permiso y privacidad de niños (COPPA)']
  } : {
    1: ['finding weak spots in practice websites, with permission', 'working inside a written scope and proving that fixes work'], 2: ['reading security logs to spot attacks', 'writing and tuning detection rules'],
    3: ['recovering clues from files, photos and logs', 'identifying files by signature and protecting the chain of custody'], 4: ['connecting indicators to recognize an attacker group', 'mapping attacks to MITRE ATT&CK and building safe blocklists'],
    5: ['understanding how water and power plant controls are protected', 'correcting alarms and firewall rules for industrial equipment'], 6: ['breaking codes and telling encryption from encoding', 'storing passwords and keys safely in code'],
    7: ['analyzing how malware behaves, using harmless text samples', 'writing YARA rules that catch variants'], 8: ['finding cloud configuration mistakes', 'applying least privilege in cloud policies and firewalls'],
    9: ['testing chatbots for prompt injection', 'removing secrets from AI system prompts'], 10: ['reading network traffic and finding what doesn\'t belong', 'ordering and testing firewall rules'],
    11: ['finding flaws in practice web apps', 'fixing code against SQL injection and cross-site scripting'], 12: ['recognizing phishing and other tricks', 'designing processes that stop payment scams and fake visitors'],
    13: ['building the timeline of an attack', 'ordering response steps and finding the root cause'], 14: ['measuring risk and reviewing security rules', 'updating a password policy to meet a standard'],
    15: ['reviewing who has access to what', 'granting only needed permissions and designing safe account recovery'], 16: ['investigating with public information, ethically', 'removing location data from photos and profiles'],
    17: ['finding risks in smart devices', 'configuring a message broker so only known devices connect'], 18: ['recognizing risks in Wi-Fi and radio signals', 'securing how a Bluetooth device pairs'],
    19: ['spotting cheating in game data', 'moving game decisions to the server to stop cheats'], 20: ['telling authorized testing from computer crime', 'applying permission rules and children\'s privacy law (COPPA)']
  };
  const T = es ? { ms: ['misión resuelta', 'misiones resueltas'], ca: ['carrera practicada', 'carreras practicadas'], ce: ['certificado', 'certificados'], cp: ['reto final', 'retos finales'], wk: ['reto semanal', 'retos semanales'], le: ['lección', 'lecciones'], of: (a, b) => `${a} de ${b} misiones`, cert: 'Certificado ganado', code: c => `código ${c}`,
      empty: 'Tu portafolio está vacío por ahora. Resuelve al menos dos misiones de una carrera y vuelve.', go: 'ir a mi camino', copy: 'copiar', copied: '¡copiado!', blank: 'tu nombre aquí', badge: 'Insignias', caps: 'Retos finales resueltos', and: ' y ',
      noskill: 'Resuelve al menos dos misiones de una carrera para agregar habilidades aquí.', 
      short: (m, c, k) => `Practiqué ciberseguridad por mi cuenta: ${m} retos prácticos en ${c} ${c === 1 ? 'área' : 'áreas'}${k ? ` y ${k} ${k === 1 ? 'certificado' : 'certificados'}` : ''} (Cyber Start Line).`,
      b1: (m, c) => `Resolví ${m} retos prácticos de ciberseguridad en ${c} ${c === 1 ? 'área profesional' : 'áreas profesionales'} en Cyber Start Line, un campo de práctica en línea.`,
      b2: s => `Practiqué ${s}.`, b3: (k, v) => `Gané ${k} ${k === 1 ? 'certificado' : 'certificados'} por terminar todas las misiones de una carrera${v ? '; los códigos se pueden verificar en cyberstartline.com/verify' : ''}.`, b4: n => `Resolví ${n} ${n === 1 ? 'caso final' : 'casos finales'} que ${n === 1 ? 'combina' : 'combinan'} evidencia de varias áreas de seguridad.` }
    : { ms: ['mission solved', 'missions solved'], ca: ['career practiced', 'careers practiced'], ce: ['certificate', 'certificates'], cp: ['capstone', 'capstones'], wk: ['weekly challenge', 'weekly challenges'], le: ['lesson', 'lessons'], of: (a, b) => `${a} of ${b} missions`, cert: 'Certificate earned', code: c => `code ${c}`,
      empty: 'Your portfolio is empty for now. Solve at least two missions in one career, then come back.', go: 'go to my path', copy: 'copy', copied: 'copied!', blank: 'your name here', badge: 'Badges', caps: 'Capstones solved', and: ' and ',
      noskill: 'Solve at least two missions in a career to add skills here.',
      short: (m, c, k) => `Self-taught cybersecurity practice: ${m} hands-on challenges in ${c} ${c === 1 ? 'area' : 'areas'}${k ? ` and ${k} ${k === 1 ? 'certificate' : 'certificates'}` : ''} (Cyber Start Line).`,
      b1: (m, c) => `Solved ${m} hands-on cybersecurity challenges in ${c} career ${c === 1 ? 'area' : 'areas'} on Cyber Start Line, an online practice range.`,
      b2: s => `Practiced ${s}.`, b3: (k, v) => `Earned ${k} ${k === 1 ? 'certificate' : 'certificates'} for finishing every mission in a career${v ? '; the codes can be checked at cyberstartline.com/verify' : ''}.`, b4: n => `Solved ${n} capstone ${n === 1 ? 'case' : 'cases'} combining evidence from several security fields.` };
  const BADGE = es ? { bug: 'Cazador de errores', found: 'Fundamentos', two: 'Dos historias', deep: 'A fondo', fix: 'Reparador', memory: 'Buena memoria' } : {};

  const acct = $('acct'); if (acct && window.RA) { acct.innerHTML = RA.barHTML(); RA.wire(acct); }
  const prog = await RN.progress(), list = RN.stations(prog); let me = null; try { me = window.RA && RA.signedIn() ? await RA.me() : null; } catch (e) {}
  const D = window.MISSIONS, all = list.reduce((n, s) => n + s.solved, 0), caps = D.tracks.filter(t => !t.station && t.challenges.every(c => prog.P[c.id]));
  const rows = list.filter(s => s.solved >= 2).sort((a, b) => b.solved - a.solved || a.n - b.n), total = all + caps.length, nCar = list.filter(s => s.solved).length;
  if (!rows.length) { $('empty').innerHTML = `<p>${T.empty}</p><a class="btn solid" href="${root}path/${es ? 'es/' : ''}">&gt; ${T.go}</a>`; $('empty').hidden = false; return; }
  $('tool').hidden = false;
  const on = {}; rows.forEach((s, i) => on[s.n] = i < 6);      // six careers fit on one page; more can be added
  const lab = s => s.challenges.filter(c => c.track === 'lab-' + s.n).every(c => c.done);
  const skills = s => [SK[s.n][0]].concat(lab(s) ? [SK[s.n][1]] : []);
  const join = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + T.and + a[a.length - 1];
  const nCert = list.filter(s => s.cert).length, nWk = Object.keys(prog.W).filter(k => prog.W[k]).length, nLes = list.filter(s => s.lessonDone).length;

  $('choose').innerHTML = $('choose').querySelector('legend').outerHTML + rows.map(s => `<label class="tick"><input type="checkbox" data-n="${s.n}"${on[s.n] ? ' checked' : ''}> ${esc(RN.label(s, l).career)} (${s.solved})</label>`).join('');
  $('choose').onchange = e => { on[e.target.dataset.n] = e.target.checked; draw(); };
  function draw() {
    const pick = rows.filter(s => on[s.n]);
    $('p-date').textContent = new Date().toLocaleDateString(es ? 'es' : 'en', { year: 'numeric', month: 'long', day: 'numeric' });
    $('p-nums').innerHTML = [[total, T.ms], [nCar, T.ca], [nLes, T.le], [nCert, T.ce], [caps.length, T.cp], [nWk, T.wk]].filter(x => x[0]).map(([n, t]) => `<div><b>${n}</b>${t[n === 1 ? 0 : 1]}</div>`).join('');
    $('p-careers').innerHTML = pick.map(s => { const code = me && me.certs && me.certs[s.n]; return `<li><h4>${esc(RN.label(s, l).career)} <small>${T.of(s.solved, s.total)}</small></h4><ul>${skills(s).map(x => `<li>${esc(x[0].toUpperCase() + x.slice(1))}</li>`).join('')}</ul>${s.cert ? `<p class="c">&#9733; ${T.cert}${code ? ` · ${T.code(esc(code))}` : ''}</p>` : ''}</li>`; }).join('') || `<li>${T.noskill}</li>`;
    const bs = (me && me.badges || []).map(b => BADGE[b.id] || b.name), cn = caps.map(t => (X && X.tracks[t.id] ? X.tracks[t.id].name : t.name).replace(/^(Capstone|Reto final): /, ''));
    $('p-extra').innerHTML = (cn.length ? `<p><b>${T.caps}:</b> ${cn.map(esc).join(', ')}</p>` : '') + (bs.length ? `<p><b>${T.badge}:</b> ${bs.map(esc).join(', ')}</p>` : '');
    const top = pick.slice(0, 3), best = join(top.map(s => skills(s)[skills(s).length - 1]));
    const txt = { short: T.short(total, nCar, nCert), long: [T.b1(total, nCar), best && T.b2(best), nCert && T.b3(nCert, me && Object.keys(me.certs || {}).length >= nCert), caps.length && T.b4(caps.length)].filter(Boolean).map(x => '- ' + x).join('\n') };
    $('t-short').textContent = txt.short; $('t-long').textContent = txt.long; $('t-count').textContent = `${txt.short.length} ${es ? 'caracteres' : 'characters'}`;
  }
  document.querySelectorAll('[data-copy]').forEach(b => b.onclick = async () => { try { await navigator.clipboard.writeText($(b.dataset.copy).textContent); b.textContent = T.copied; setTimeout(() => b.textContent = T.copy, 1500); } catch (e) { const r = document.createRange(); r.selectNodeContents($(b.dataset.copy)); getSelection().removeAllRanges(); getSelection().addRange(r); } });
  const nm = $('name'), sc = $('school');
  const show = () => { const v = nm.value.trim(), w = sc.value.trim(); $('p-name').textContent = v || T.blank; $('p-name').classList.toggle('empty', !v); $('p-school').textContent = w; };
  nm.value = sc.value = ''; nm.oninput = sc.oninput = show; show();
  $('printbtn').onclick = () => window.print();
  window.addEventListener('pagehide', () => { nm.value = sc.value = ''; show(); });    // names never outlive the page
  draw();
})();
