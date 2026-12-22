/* Cyber Range accounts: shared client for the missions site and the flag checker.
   Every page needs a range pass (cookie set by /api/login, /api/signup or /api/guest).
   Guests save progress only in this browser; signed-in players also save solves to /api. */
(function () {
  "use strict";
  const LS = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
    del(k) { try { localStorage.removeItem(k); } catch (e) {} }
  };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const RA = {
    get token() { return LS.get('range_token', ''); },
    get user() { return LS.get('range_user', ''); },
    signedIn() { return !!(this.token && this.user); },
    save(token, user) { LS.set('range_token', token); LS.set('range_user', user); },
    clear() { LS.del('range_token'); LS.del('range_user'); },
    async api(path, method, body) {
      const h = { 'Content-Type': 'application/json' };
      if (this.token) h.Authorization = 'Bearer ' + this.token;
      const r = await fetch('/api' + path, { method: method || 'GET', headers: h, body: body ? JSON.stringify(body) : undefined, credentials: 'same-origin', cache: 'no-store' });
      let j = {}; try { j = await r.json(); } catch (e) {}
      if (r.status === 401 && path !== '/login') this.clear();
      return { status: r.status, ...j };
    },
    async me() { if (!this.signedIn()) return null; try { const r = await this.api('/me'); return r.ok ? r : null; } catch (e) { return null; } },
    queue() { try { return JSON.parse(LS.get('range_queue', '[]')); } catch (e) { return []; } },
    setQueue(q) { LS.set('range_queue', JSON.stringify(q.slice(-200))); },
    async send(item) {
      try {
        const r = item.kind === 'flag' ? await this.api('/flag', 'POST', { station: item.station, answer: item.answer })
                                        : await this.api('/solve', 'POST', { id: item.id, answer: item.answer });
        return r.status === 200 || r.status === 400 || r.status === 404 || r.status === 401;  // done (or not retryable)
      } catch (e) { return false; }
    },
    async record(item) {                // fire-and-forget; keeps a retry queue if the network drops
      if (!this.signedIn()) return;
      const ok = await this.send(item);
      if (!ok) { const q = this.queue(); q.push(item); this.setQueue(q); }
      else this.flush();
    },
    async flush() {
      if (!this.signedIn()) return;
      const q = this.queue(); if (!q.length) return;
      const left = [];
      for (const it of q) { if (!(await this.send(it))) left.push(it); }
      this.setQueue(left);
    },
    async logout() { try { await this.api('/logout', 'POST'); } catch (e) {} this.clear(); },
    barHTML() {
      const es = LS.get('range_lang', 'en') === 'es';
      if (this.signedIn()) return es
        ? `<span class="acct">sesión de <b>${esc(this.user)}</b> · <a href="/account/leaderboard.html">posiciones</a> · <a href="/event/join/">evento</a> · <a href="#" data-logout>salir</a></span>`
        : `<span class="acct">signed in as <b>${esc(this.user)}</b> · <a href="/account/leaderboard.html">leaderboard</a> · <a href="/event/join/">event</a> · <a href="#" data-logout>logout</a></span>`;
      const nx = encodeURIComponent(location.pathname + location.hash);
      return es ? `<span class="acct">invitado · <a href="/account/?next=${nx}">inicia sesión para guardar tu puntaje</a></span>`
                : `<span class="acct">guest · <a href="/account/?next=${nx}">sign in to save your score</a></span>`;
    },
    wire(root) {
      (root || document).querySelectorAll('[data-logout]').forEach(a => a.onclick = async e => { e.preventDefault(); await RA.logout(); location.href = '/account/'; });
    }
  };
  window.RA = RA;

  /* Site traffic, counted on our own server (see /privacy/): a random id for this browser tab, the page, and the page before it.
     No cookies, nothing about the player, no IP stored. Browsers that ask not to be tracked send nothing. */
  (function () {
    if (navigator.doNotTrack === '1' || window.doNotTrack === '1' || navigator.globalPrivacyControl) return;
    const PUBLIC = /^\/(account|about|privacy|security|verify|teacher|standards|event\/join)(\/|$)/;
    const SS = { get(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } }, set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} } };
    let vid = SS.get('csl_v');
    if (!vid || !/^[a-z0-9]{16}$/.test(vid)) {
      const a = new Uint8Array(16); (window.crypto || {}).getRandomValues ? crypto.getRandomValues(a) : a.forEach((_, i) => { a[i] = Math.random() * 256; });
      vid = Array.from(a, b => 'abcdefghijklmnopqrstuvwxyz0123456789'[b % 36]).join(''); SS.set('csl_v', vid);
    }
    function here() {
      let p = location.pathname.toLowerCase().replace(/index\.html$/, '');
      if (p === '/missions/' && /^#[a-z0-9-]{1,40}$/.test(location.hash)) p += location.hash;   // which storyline is open
      return p;
    }
    function send() {
      const p = here(), f = SS.get('csl_p');
      if (p === f) return;
      SS.set('csl_p', p);
      const kind = RA.signedIn() ? 'account' : (PUBLIC.test(p) ? 'none' : 'guest');
      const lang = (document.documentElement.lang || LS.get('range_lang', 'en')).slice(0, 2);
      try { fetch('/api/v', { method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'omit', keepalive: true,
                              body: JSON.stringify({ v: vid, p, f: f || '', lang, kind }) }).catch(() => {}); } catch (e) {}
    }
    if (/^(station1|plant|sites|cyberchef|quiz)\./.test(location.hostname)) return;   // station sites count nothing
    send(); addEventListener('hashchange', send);
  })();
})();
