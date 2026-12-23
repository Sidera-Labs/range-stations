/* Linux practice computer: boots a tiny Alpine Linux (kernel + BusyBox) inside v86 and connects its serial
   console to an xterm.js terminal. Nothing is sent anywhere; reloading the page starts fresh. */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const ES = document.documentElement.lang === 'es', BASE = ES ? '../vm/' : 'vm/';
  window.V86_YIELD_WORKER = BASE + 'yield-worker.js';
  const M = ES ? { load: 'Cargando el emulador...', loadErr: 'No se pudieron cargar los archivos del emulador. Revisa tu conexión y vuelve a cargar la página.',
      wasm: 'Este navegador no puede ejecutar WebAssembly, así que la computadora de práctica no puede arrancar aquí.',
      off: 'La computadora de práctica está apagada en este servidor por ahora. Prueba las otras herramientas y vuelve pronto.',
      start: 'Starting the Gila Flats file server (gf-files)...\r\n', dl: p => `Descargando la computadora... ${p}%`, dlErr: 'Falló una descarga. Revisa tu conexión y presiona reiniciar.',
      boot: 'Arrancando Linux... (unos 10 a 30 segundos)', ready: 'Lista. Haz clic en la pantalla negra y escribe un comando, o usa la caja de abajo.', restarting: 'Reiniciando...', rterm: 'Restarting gf-files...\r\n' }
    : { load: 'Loading the emulator...', loadErr: 'Could not load the emulator files. Check your connection and reload the page.',
      wasm: 'This browser can\'t run WebAssembly, so the practice computer can\'t start here.',
      off: 'The practice computer is switched off on this server right now. Try the packet and log tools in the toolbox, and check back soon.',
      start: 'Starting the Gila Flats file server (gf-files)...\r\n', dl: p => `Downloading the computer... ${p}%`, dlErr: 'A download failed. Check your connection and press restart.',
      boot: 'Booting Linux... (about 10-30 seconds)', ready: 'Ready. Click the black screen and type a command, or use the box below.', restarting: 'Restarting...', rterm: 'Restarting gf-files...\r\n' };
  const status = (msg, err) => { const s = $('status'); s.textContent = msg; s.classList.toggle('err', !!err); };
  let emu = null, term = null, ready = false, outBuf = [], flushing = false, seen = '';

  function load(src) {
    return new Promise((res, rej) => {
      if (document.querySelector(`script[data-src="${src}"]`)) return res();
      const s = document.createElement('script'); s.src = src; s.dataset.src = src;
      s.onload = res; s.onerror = () => rej(new Error('could not load ' + src));
      document.body.appendChild(s);
    });
  }

  function fontSize() { return $('bigtext').checked ? 18 : (window.innerWidth < 600 ? 12 : 15); }

  function size() {
    // how many columns fit in the box at the chosen font size
    const fs = fontSize(), c = document.createElement('canvas').getContext('2d');
    c.font = `${fs}px ui-monospace, Consolas, "DejaVu Sans Mono", monospace`;
    const cw = c.measureText('M').width || fs * 0.6;
    const w = $('screen').parentElement.clientWidth - 24;
    return { cols: Math.max(40, Math.min(120, Math.floor(w / cw))), rows: window.innerWidth < 600 ? 20 : 24 };
  }

  function flush() {
    flushing = false;
    if (!outBuf.length) return;
    const chunk = new Uint8Array(outBuf); outBuf = [];
    term.write(chunk);
  }

  async function start() {
    $('start').disabled = true;
    try {
      status(M.load);
      await load(BASE + 'xterm.js'); await load(BASE + 'libv86.js');
    } catch (e) { status(M.loadErr, true); $('start').disabled = false; return; }
    if (typeof WebAssembly !== 'object') { status(M.wasm, true); return; }
    try { new WebAssembly.Module(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0])); }      // an empty module: fails if the site's security policy blocks WebAssembly
    catch (e) { status(M.off, true); $('start').disabled = false; return; }

    const { cols, rows } = size();
    makeTerm(cols, rows);
    boot(cols, rows);
  }

  function makeTerm(cols, rows) {
    term = new Terminal({
      cols, rows, fontSize: fontSize(), cursorBlink: true, scrollback: 2000, convertEol: false,
      fontFamily: 'ui-monospace, Consolas, "DejaVu Sans Mono", monospace',
      theme: { background: '#01040a', foreground: '#e6f6ff', cursor: '#39ff88', selectionBackground: '#1d4a66', blue: '#5ab4ff', brightBlue: '#7cc8ff' },
      screenReaderMode: $('srmode').checked
    });
    term.open($('screen'));
    term.write(M.start);
    term.onData(d => { if (emu) emu.serial0_send(d); });
  }

  function boot(cols, rows) {
    ready = false; seen = ''; outBuf = [];
    const prog = $('prog'); prog.hidden = false; prog.value = 0;
    emu = new V86({
      wasm_path: BASE + 'v86.wasm',
      memory_size: 96 * 1024 * 1024,
      vga_memory_size: 2 * 1024 * 1024,
      bios: { url: BASE + 'seabios.bin' },
      vga_bios: { url: BASE + 'vgabios.bin' },
      bzimage: { url: BASE + 'bzimage.bin' },
      initrd: { url: BASE + 'rootfs.cpio.gz' },
      cmdline: `console=ttyS0 quiet loglevel=0 rdinit=/init tsc=reliable mitigations=off nowatchdog random.trust_cpu=on term_cols=${cols} term_rows=${rows}`,
      autostart: true,
      disable_keyboard: true,
      disable_mouse: true,
      disable_speaker: true
    });
    emu.add_listener('download-progress', e => {
      if (e.total) {
        const pct = Math.round(100 * (e.file_index + e.loaded / e.total) / e.file_count);
        prog.value = pct; status(M.dl(pct));
      }
    });
    emu.add_listener('download-error', () => status(M.dlErr, true));
    emu.add_listener('emulator-ready', () => { prog.hidden = true; status(M.boot); });
    emu.add_listener('serial0-output-byte', b => {
      outBuf.push(b);
      if (!flushing) { flushing = true; requestAnimationFrame(flush); }
      if (!ready) {
        seen = (seen + String.fromCharCode(b)).slice(-40);
        if (seen.includes('analyst@gf-files')) {
          ready = true;
          status(M.ready);
          ['cmdform', 'keys', 'opts', 'howto'].forEach(id => $(id).hidden = false);
          $('restart').disabled = false;
          term.focus();
        }
      }
    });
  }

  function send(s) { if (emu && ready) emu.serial0_send(s); }

  function restart() {
    if (!emu) return;
    $('restart').disabled = true;
    status(M.restarting);
    const old = emu; emu = null;
    try { old.destroy(); } catch (e) { /* already stopped */ }
    term.reset();
    term.write(M.rterm);
    boot(term.cols, term.rows);
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('start').addEventListener('click', start);
    $('restart').addEventListener('click', restart);
    $('cmdform').addEventListener('submit', e => {
      e.preventDefault();
      const v = $('cmd').value;
      send(v + '\r');
      $('cmd').value = '';
    });
    const keys = { tab: '\t', up: '\x1b[A', down: '\x1b[B', q: 'q', ctrlc: '\x03', clear: '\x0c' };
    $('keys').addEventListener('click', e => {
      const k = e.target.closest('button'); if (!k) return;
      send(keys[k.dataset.k]);
      if (k.dataset.k === 'tab' || k.dataset.k === 'up' || k.dataset.k === 'down') $('cmd').focus();
    });
    $('srmode').addEventListener('change', () => { if (term) term.options.screenReaderMode = $('srmode').checked; });
    $('bigtext').addEventListener('change', () => { if (term) term.options.fontSize = fontSize(); });
  });
})();
