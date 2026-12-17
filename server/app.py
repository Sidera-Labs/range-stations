"""Cyber Range player accounts API.

Optional accounts for the youth cyber range: username + password only (no email,
no real names). Stores solved missions / event flags and serves a leaderboard.
Bot protection: proof-of-work challenge, honeypot field, per-IP rate limits.
Admin dashboard at /api/admin (set up once via a one-time link printed to the log).
"""
import hashlib, hmac, html, json, os, re, secrets, sqlite3, threading, time
from flask import Flask, request, jsonify, make_response, redirect, g

DB_PATH = os.environ.get('DB_PATH', '/data/range.db')
TRACKS_JS = os.environ.get('TRACKS_JS', '/site/hub/missions/data/tracks.js')
FLAGS_JSON = os.environ.get('FLAGS_JSON', '/site/hub/check/flags.json')
PUBLIC_URL = os.environ.get('PUBLIC_URL', 'https://range.2-24-65-48.sslip.io').rstrip('/')
POW_BITS = int(os.environ.get('POW_BITS', '16'))
SIGNUPS_PER_HOUR = int(os.environ.get('SIGNUPS_PER_HOUR', '5'))   # per IP; raise for event days (a classroom shares one IP)          # ~65k hashes on average: 1-3 s in a browser
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', '1') == '1'
TOKEN_DAYS = 30
GUEST_DAYS = 7
PASS_COOKIE = 'range_pass'                       # the "you may enter the range" pass: an account session or a guest pass
COOKIE_DOMAIN = os.environ.get('COOKIE_DOMAIN') or None   # e.g. 2-24-65-48.sslip.io, so the station sites see the pass too
GATE_HOSTS = re.compile(os.environ.get('GATE_HOSTS', r'(range|station1|plant|cyberchef|sites)\.2-24-65-48\.sslip\.io'))
POINTS = {'beginner': 100, 'advanced': 200}
FLAG_POINTS = 50

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024

# ---------------------------------------------------------------- database
SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT NOT NULL, uname TEXT NOT NULL UNIQUE,
  salt BLOB NOT NULL, pw BLOB NOT NULL, created INTEGER NOT NULL, last_login INTEGER, hidden INTEGER DEFAULT 0, admin_hidden INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tokens (h TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS solves (user_id INTEGER NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL, ts INTEGER NOT NULL,
  PRIMARY KEY (user_id, kind, item));
CREATE TABLE IF NOT EXISTS used_pow (salt TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS hits (k TEXT NOT NULL, ts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS hits_k ON hits (k, ts);
CREATE TABLE IF NOT EXISTS admin (id INTEGER PRIMARY KEY CHECK (id = 1), salt BLOB NOT NULL, pw BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS admin_sessions (h TEXT PRIMARY KEY, csrf TEXT NOT NULL, expires INTEGER NOT NULL);
'''
_lock = threading.Lock()
_board = {'t': 0, 'v': None}     # leaderboard cache (cleared whenever scores or visibility change)

def db():
    if 'db' not in g:
        c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA foreign_keys=ON')
        g.db = c
    return g.db

@app.teardown_appcontext
def _close(_):
    c = g.pop('db', None)
    if c: c.close()

def meta(k, default=None):
    r = db().execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
    return r['v'] if r else default

def set_meta(k, v): db().execute('INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)', (k, v))

def init():
    os.makedirs(os.path.dirname(DB_PATH) or '.', exist_ok=True)
    with app.app_context():
        c = db(); c.executescript(SCHEMA)
        if not meta('secret'): set_meta('secret', secrets.token_hex(32))
        if not c.execute('SELECT 1 FROM admin').fetchone():
            tok = meta('setup_token')
            if not tok: tok = secrets.token_urlsafe(24); set_meta('setup_token', tok)
            print(f'[range-api] No admin yet. One-time admin setup link: {PUBLIC_URL}/api/admin/setup?token={tok}', flush=True)

def secret(): return meta('secret').encode()
def now(): return int(time.time())
def sha(s): return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()

def pw_hash(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt, hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)

DUMMY = (b'\0' * 16, b'\0' * 32)

def pw_ok(pw, salt, stored): return hmac.compare_digest(hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32), stored)

# ---------------------------------------------------------------- answer data (reloaded when files change)
_data = {'tracks_mtime': None, 'challenges': {}, 'flags_mtime': None, 'flags': {}}

def norm(s):
    s = str(s).strip().lower()
    m = re.match(r'^range\s*\{(.*)\}$', s, re.S)
    if m: s = m.group(1)
    s = re.sub(r'[_\-]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()

def challenges():
    try:
        mt = os.path.getmtime(TRACKS_JS)
        if mt != _data['tracks_mtime']:
            raw = open(TRACKS_JS, encoding='utf-8').read()
            j = json.loads(raw.split('=', 1)[1].strip().rstrip(';'))
            _data['challenges'] = {c['id']: {'answers': set(c['answers']), 'level': c['level']} for t in j['tracks'] for c in t['challenges']}
            _data['tracks_mtime'] = mt
    except (OSError, ValueError, KeyError, IndexError):
        pass  # keep the last good copy (the file is replaced during redeploys)
    return _data['challenges']

def flags():
    try:
        mt = os.path.getmtime(FLAGS_JSON)
        if mt != _data['flags_mtime']:
            j = json.load(open(FLAGS_JSON, encoding='utf-8'))
            _data['flags'] = {int(k): [set(l['ans']) for l in v] for k, v in j.items()}
            _data['flags_mtime'] = mt
    except (OSError, ValueError, KeyError):
        pass
    return _data['flags']

# ---------------------------------------------------------------- helpers
def client_ip():
    xff = request.headers.get('X-Forwarded-For', '')
    parts = [p.strip() for p in xff.split(',') if p.strip()]
    return parts[-1] if parts else (request.remote_addr or '?')   # last hop = the address Traefik saw

def limited(key, limit, window):
    """True if `key` already has `limit` hits within `window` seconds."""
    t = now(); c = db()
    n = c.execute('SELECT COUNT(*) FROM hits WHERE k=? AND ts>?', (key, t - window)).fetchone()[0]
    return n >= limit

def hit(key):
    t = now(); c = db()
    c.execute('INSERT INTO hits (k, ts) VALUES (?, ?)', (key, t))
    if secrets.randbelow(50) == 0:
        c.execute('DELETE FROM hits WHERE ts<?', (t - 86400,)); c.execute('DELETE FROM used_pow WHERE expires<?', (t,))
        c.execute('DELETE FROM tokens WHERE expires<?', (t,)); c.execute('DELETE FROM admin_sessions WHERE expires<?', (t,))

def unhit(key):
    """Refund the newest hit for `key` (used after a successful login)."""
    db().execute('DELETE FROM hits WHERE rowid = (SELECT rowid FROM hits WHERE k=? ORDER BY ts DESC LIMIT 1)', (key,))

def take(limits):
    """Atomically check every (key, limit, window) and, if none is full, record a hit on each. Returns True if allowed."""
    with _lock:
        if any(limited(k, n, w) for k, n, w in limits): return False
        for k, _, _ in limits: hit(k)
        return True

def err(msg, code=400): return jsonify(ok=False, error=msg), code

def body():
    j = request.get_json(silent=True)
    return j if isinstance(j, dict) else {}

def current_user():
    a = request.headers.get('Authorization', '')
    if not a.startswith('Bearer '): return None
    r = db().execute('SELECT u.* FROM tokens t JOIN users u ON u.id=t.user_id WHERE t.h=? AND t.expires>?', (sha(a[7:].strip()), now())).fetchone()
    return r

@app.after_request
def _headers(resp):
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    resp.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
    resp.headers['Cross-Origin-Opener-Policy'] = 'same-origin'
    if resp.mimetype == 'text/html':
        resp.headers['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; script-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        resp.headers['X-Frame-Options'] = 'DENY'
    return resp

# ---------------------------------------------------------------- range pass (everything except the sign-in page needs one)
def guest_pass():
    body = f'g.{now() + GUEST_DAYS * 86400}'
    return body + '.' + hmac.new(secret(), (body + '|' + meta('guest_epoch', '0')).encode(), hashlib.sha256).hexdigest()

def pass_ok(v):
    if not v or len(v) > 200: return False
    if v.startswith('g.'):
        parts = v.split('.')
        if len(parts) != 3 or not parts[1].isdigit() or int(parts[1]) < now(): return False
        good = hmac.new(secret(), (f'g.{parts[1]}|' + meta('guest_epoch', '0')).encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(parts[2], good)
    return db().execute('SELECT 1 FROM tokens WHERE h=? AND expires>?', (sha(v), now())).fetchone() is not None

def set_pass(resp, value, days):
    resp.set_cookie(PASS_COOKIE, value, max_age=days * 86400, httponly=True, secure=COOKIE_SECURE, samesite='Lax', domain=COOKIE_DOMAIN, path='/')
    return resp

def clear_pass(resp):
    resp.delete_cookie(PASS_COOKIE, domain=COOKIE_DOMAIN, path='/', secure=COOKIE_SECURE, httponly=True, samesite='Lax')
    return resp

@app.get('/api/gate')
def gate():
    """Traefik forwardAuth check for every page of the range. 200 lets the request through; otherwise send the
    visitor to the sign-in page, remembering where they were going."""
    if pass_ok(request.cookies.get(PASS_COOKIE)): return ('', 204)
    if request.headers.get('X-Forwarded-Method', 'GET') not in ('GET', 'HEAD'): return err('Sign in first.', 401)
    host = request.headers.get('X-Forwarded-Host', '').split(':')[0].lower()
    uri = request.headers.get('X-Forwarded-Uri', '/')
    target = '/account/'
    if GATE_HOSTS.fullmatch(host) and uri.startswith('/') and not uri.startswith('//') and len(uri) < 1000:
        from urllib.parse import quote
        target += '?next=' + quote(f'https://{host}{uri}', safe='')
    return redirect(PUBLIC_URL + target, 302)

@app.post('/api/guest')
def guest():
    ip = client_ip()
    if not take([(f'guest:{ip}', 120, 600)]): return err('Too many requests. Wait a few minutes.', 429)
    return set_pass(jsonify(ok=True), guest_pass(), GUEST_DAYS)

@app.post('/api/session')
def session_from_token():
    """Turn a saved sign-in (from before the gate existed, or another tab) into a range pass."""
    a = request.headers.get('Authorization', '')
    if not current_user(): return err('Not signed in.', 401)
    return set_pass(jsonify(ok=True), a[7:].strip(), TOKEN_DAYS)

# ---------------------------------------------------------------- usernames
BAD = ['fuck', 'shit', 'bitch', 'cunt', 'dick', 'cock', 'pussy', 'nigg', 'fag', 'slut', 'whore', 'rape', 'nazi', 'hitler', 'porn', 'sex', 'penis', 'vagina', 'bastard', 'asshole', 'retard', 'kkk', 'kys']
RESERVED = {'admin', 'administrator', 'root', 'system', 'moderator', 'mod', 'staff', 'lead', 'support', 'range', 'guest', 'null', 'undefined', 'api', 'owner'}

def username_problem(u):
    if not re.fullmatch(r'[A-Za-z0-9_]{3,20}', u or ''): return 'Usernames are 3-20 letters, numbers or underscores.'
    low = u.lower(); squashed = low.replace('_', '')
    trans = squashed.translate(str.maketrans('013457@$', 'oieastas'))
    if low in RESERVED or squashed in RESERVED: return 'That username is reserved. Try another.'
    if any(b in squashed or b in trans for b in BAD): return 'Please pick a different username.'
    if re.search(r'\d{7,}', u): return "Usernames can't look like phone numbers."
    if re.search(r'(gmail|yahoo|hotmail|outlook|icloud)', low): return "Usernames can't look like email addresses."
    return None

COMMON_PW = set('''password password1 password12 password123 passw0rd 12345678 123456789 1234567890 0123456789 87654321 11111111 00000000
12341234 11223344 qwertyui qwerty12 qwerty123 qwertyuiop asdfghjk asdfasdf zxcvbnm1 abcdefgh abcd1234 abc12345 iloveyou iloveyou1
letmein1 welcome1 welcome123 sunshine princess superman batman12 monkey12 dragon12 football baseball basketball soccer12 minecraft
minecraft1 fortnite fortnite1 roblox12 roblox123 pokemon1 pokemon123 youtube1 gaming123 admin123 cyberrange hacker12 changeme
trustno1 starwars computer internet whatever'''.split())

def password_problem(pw, u):
    if not 8 <= len(pw) <= 128: return 'Passwords need at least 8 characters.'
    if pw.lower() == u.lower() or u.lower() in pw.lower(): return "Your password can't contain your username."
    if pw.lower() in COMMON_PW or len(set(pw)) < 4: return 'That password is too easy to guess. Try a short phrase, like three random words.'
    return None

# ---------------------------------------------------------------- proof of work
def pow_sig(salt, bits, expires): return hmac.new(secret(), f'{salt}|{bits}|{expires}'.encode(), hashlib.sha256).hexdigest()

def leading_zero_bits(hexdigest):
    n = 0
    for ch in hexdigest:
        v = int(ch, 16)
        if v == 0: n += 4; continue
        return n + (4 - v.bit_length())
    return n

@app.get('/api/challenge')
def challenge():
    ip = client_ip()
    if limited(f'chal:{ip}', 60, 600): return err('Too many requests. Wait a few minutes.', 429)
    hit(f'chal:{ip}')
    salt, expires = secrets.token_hex(12), now() + 600
    return jsonify(salt=salt, bits=POW_BITS, expires=expires, sig=pow_sig(salt, POW_BITS, expires))

def pow_ok(p):
    try:
        salt, bits, expires, sig, nonce = str(p['salt']), int(p['bits']), int(p['expires']), str(p['sig']), str(p['nonce'])
    except (KeyError, TypeError, ValueError):
        return False
    if bits < POW_BITS or expires < now() or len(nonce) > 20: return False
    if not hmac.compare_digest(sig, pow_sig(salt, bits, expires)): return False
    if leading_zero_bits(sha(salt + nonce)) < bits: return False
    try: db().execute('INSERT INTO used_pow (salt, expires) VALUES (?, ?)', (salt, expires))
    except sqlite3.IntegrityError: return False      # already used
    return True

# ---------------------------------------------------------------- auth
def issue_token(uid):
    tok = secrets.token_urlsafe(32)
    db().execute('INSERT INTO tokens (h, user_id, expires) VALUES (?, ?, ?)', (sha(tok), uid, now() + TOKEN_DAYS * 86400))
    db().execute('UPDATE users SET last_login=? WHERE id=?', (now(), uid))
    return tok

@app.post('/api/signup')
def signup():
    b = body(); ip = client_ip()
    if b.get('website'): return err('Sign-up failed.', 400)               # honeypot: humans never see this field
    if limited(f'signup:{ip}', SIGNUPS_PER_HOUR, 3600): return err('Too many new accounts from here. Try again in an hour.', 429)
    u, pw = str(b.get('username', '')).strip(), str(b.get('password', ''))
    prob = username_problem(u) or password_problem(pw, u)
    if prob: return err(prob)
    if not pow_ok(b.get('pow') or {}): return err('Human check failed. Please try again.', 400)
    salt, h = pw_hash(pw)
    with _lock:
        if limited(f'signup:{ip}', SIGNUPS_PER_HOUR, 3600): return err('Too many new accounts from here. Try again in an hour.', 429)
        try:
            cur = db().execute('INSERT INTO users (username, uname, salt, pw, created) VALUES (?, ?, ?, ?, ?)', (u, u.lower(), salt, h, now()))
        except sqlite3.IntegrityError:
            return err('That username is taken. Try another.', 409)
        hit(f'signup:{ip}')
    tok = issue_token(cur.lastrowid)
    return set_pass(jsonify(ok=True, token=tok, username=u), tok, TOKEN_DAYS)

@app.post('/api/login')
def login():
    b = body(); ip = client_ip()
    u, pw = str(b.get('username', '')).strip().lower(), str(b.get('password', ''))
    keys = [(f'login:{u}:{ip}', 10, 900), (f'loginip:{ip}', 40, 900), (f'loginacct:{u}', 100, 3600)]
    if not take(keys): return err('Too many tries. Wait 15 minutes and try again.', 429)
    r = db().execute('SELECT * FROM users WHERE uname=?', (u,)).fetchone()
    ok = pw_ok(pw[:128], r['salt'], r['pw']) if r else (pw_ok(pw[:128], DUMMY[0], DUMMY[1]) and False)   # same work either way
    if not ok: return err('Wrong username or password.', 401)
    for k, _, _ in keys: unhit(k)          # successful sign-ins don't count against the limits
    tok = issue_token(r['id'])
    return set_pass(jsonify(ok=True, token=tok, username=r['username']), tok, TOKEN_DAYS)

@app.post('/api/logout')
def logout():
    a = request.headers.get('Authorization', '')
    if a.startswith('Bearer '): db().execute('DELETE FROM tokens WHERE h=?', (sha(a[7:].strip()),))
    c = request.cookies.get(PASS_COOKIE)
    if c and not c.startswith('g.'): db().execute('DELETE FROM tokens WHERE h=?', (sha(c),))
    return clear_pass(jsonify(ok=True))

def score(uid):
    ch = challenges(); pts = 0; n = 0
    for r in db().execute('SELECT kind, item FROM solves WHERE user_id=?', (uid,)):
        if r['kind'] == 'm' and r['item'] in ch: pts += POINTS.get(ch[r['item']]['level'], 100); n += 1
        elif r['kind'] == 'f': pts += FLAG_POINTS; n += 1
    return pts, n

def me_json(u):
    rows = db().execute('SELECT kind, item FROM solves WHERE user_id=?', (u['id'],)).fetchall()
    pts, n = score(u['id'])
    return dict(ok=True, username=u['username'], hidden=bool(u['hidden']), points=pts, solved=n,
                missions=[r['item'] for r in rows if r['kind'] == 'm'], flags=[r['item'] for r in rows if r['kind'] == 'f'])

@app.get('/api/me')
def me():
    u = current_user()
    return jsonify(me_json(u)) if u else err('Not signed in.', 401)

@app.post('/api/me/hide')
def hide():
    u = current_user()
    if not u: return err('Not signed in.', 401)
    db().execute('UPDATE users SET hidden=? WHERE id=?', (1 if body().get('hidden') else 0, u['id'])); _board['v'] = None
    return jsonify(ok=True, hidden=bool(body().get('hidden')))

@app.post('/api/solve')
def solve():
    u = current_user()
    if not u: return err('Not signed in.', 401)
    if limited(f'solve:{u["id"]}', 120, 600): return err('Slow down a little.', 429)
    hit(f'solve:{u["id"]}')
    b = body(); cid = str(b.get('id', ''))
    c = challenges().get(cid)
    if not c: return err('Unknown challenge.', 404)
    if sha(norm(b.get('answer', ''))[:500]) not in c['answers']: return jsonify(ok=True, correct=False)
    db().execute('INSERT OR IGNORE INTO solves (user_id, kind, item, ts) VALUES (?, ?, ?, ?)', (u['id'], 'm', cid, now())); _board['v'] = None
    pts, n = score(u['id'])
    return jsonify(ok=True, correct=True, points=pts, solved=n)

@app.post('/api/flag')
def flag():
    u = current_user()
    if not u: return err('Not signed in.', 401)
    if limited(f'solve:{u["id"]}', 120, 600): return err('Slow down a little.', 429)
    hit(f'solve:{u["id"]}')
    b = body()
    try: st = int(b.get('station'))
    except (TypeError, ValueError): return err('Unknown station.', 404)
    levels = flags().get(st)
    if not levels: return err('Unknown station.', 404)
    h = sha(norm(b.get('answer', ''))[:500])
    idx = next((i for i, s in enumerate(levels) if h in s), None)
    if idx is None: return jsonify(ok=True, correct=False)
    item = f'{st}-{idx}'
    db().execute('INSERT OR IGNORE INTO solves (user_id, kind, item, ts) VALUES (?, ?, ?, ?)', (u['id'], 'f', item, now())); _board['v'] = None
    pts, n = score(u['id'])
    return jsonify(ok=True, correct=True, item=item, points=pts, solved=n)

@app.get('/api/leaderboard')
def leaderboard():
    if not (pass_ok(request.cookies.get(PASS_COOKIE)) or current_user()): return err('Sign in first.', 401)
    if _board['v'] is not None and time.time() - _board['t'] < 10: return jsonify(ok=True, top=_board['v'])
    rows = db().execute('SELECT id, username FROM users WHERE hidden=0 AND admin_hidden=0').fetchall()
    board = []
    for r in rows:
        pts, n = score(r['id'])
        if n: board.append(dict(username=r['username'], points=pts, solved=n))
    board.sort(key=lambda x: (-x['points'], -x['solved'], x['username'].lower()))
    _board.update(t=time.time(), v=board[:50])
    return jsonify(ok=True, top=board[:50])

@app.get('/api/health')
def health(): return jsonify(ok=True, challenges=len(challenges()), stations=len(flags()))

# ---------------------------------------------------------------- admin
PAGE = '''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#04070d;color:#e6f6ff;font:15px/1.5 Inter,system-ui,sans-serif}}main{{max-width:1000px;margin:0 auto;padding:20px 16px}}
h1{{font:700 30px "Chakra Petch",sans-serif;text-transform:uppercase;color:#2ef2ff;margin:6px 0 14px}}.top{{font:13px ui-monospace,Consolas,monospace;color:#2ef2ff;border-bottom:1px solid #12334a;padding-bottom:8px;display:flex;justify-content:space-between}}
.panel{{background:rgba(8,16,28,.92);border:1px solid #12334a;border-radius:12px;padding:16px;margin:14px 0}}input{{font:15px ui-monospace,monospace;color:#e6f6ff;background:#020409;border:1px solid #12334a;border-radius:8px;padding:8px}}
button{{font:13px ui-monospace,monospace;color:#04070d;background:#2ef2ff;border:0;border-radius:7px;padding:7px 11px;cursor:pointer}}button.d{{background:#ff4d5e}}button.g{{background:#1c3348;color:#e6f6ff}}
table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border-bottom:1px solid #12334a;padding:7px 6px;text-align:left;vertical-align:top}}th{{color:#2ef2ff;font:12px ui-monospace,monospace;text-transform:uppercase}}
form.i{{display:inline}}.ok{{color:#39ff88}}.no{{color:#ff4d5e}}.note{{color:#9fc3d6;font-size:13px}}code{{color:#39ff88}}a{{color:#39ff88}}</style></head><body><main>
<div class="top"><span>CYBER RANGE // ADMIN</span><span>{right}</span></div><h1>{title}</h1>{body}</main></body></html>'''

def page(title, body_html, right=''):
    r = make_response(PAGE.format(title=html.escape(title), body=body_html, right=right)); r.mimetype = 'text/html'; return r

def admin_session():
    c = request.cookies.get('range_admin')
    if not c: return None
    return db().execute('SELECT * FROM admin_sessions WHERE h=? AND expires>?', (sha(c), now())).fetchone()

def set_admin_cookie(resp, tok):
    resp.set_cookie('range_admin', tok, max_age=8 * 3600, httponly=True, secure=COOKIE_SECURE, samesite='Strict', path='/api/admin')
    return resp

def new_admin_session():
    tok, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(16)
    db().execute('INSERT INTO admin_sessions (h, csrf, expires) VALUES (?, ?, ?)', (sha(tok), csrf, now() + 8 * 3600))
    return tok

@app.route('/api/admin/setup', methods=['GET', 'POST'])
def admin_setup():
    if db().execute('SELECT 1 FROM admin').fetchone(): return page('Setup', '<div class="panel">Admin is already set up. <a href="/api/admin">Sign in</a>.</div>')
    tok = request.values.get('token', '')
    real = meta('setup_token')
    if not real or not hmac.compare_digest(tok, real): return page('Setup', '<div class="panel no">This setup link is invalid or already used.</div>')
    msg = ''
    if request.method == 'POST':
        p1, p2 = request.form.get('pw', ''), request.form.get('pw2', '')
        if len(p1) < 12: msg = '<p class="no">Use at least 12 characters.</p>'
        elif p1 != p2: msg = "<p class=\"no\">The passwords don't match.</p>"
        else:
            salt, h = pw_hash(p1)
            with _lock:
                if db().execute('SELECT 1 FROM admin').fetchone(): return redirect('/api/admin')
                db().execute('INSERT INTO admin (id, salt, pw) VALUES (1, ?, ?)', (salt, h))
                db().execute("DELETE FROM meta WHERE k='setup_token'")
            return set_admin_cookie(redirect('/api/admin'), new_admin_session())
    return page('Create admin password', f'''<div class="panel">{msg}<p>Choose the admin password for the range dashboard. This link works only once.</p>
<form method="post"><input type="hidden" name="token" value="{html.escape(tok)}"><p><input type="password" name="pw" placeholder="admin password (12+ characters)" autocomplete="new-password" required></p>
<p><input type="password" name="pw2" placeholder="type it again" autocomplete="new-password" required></p><button>save and sign in</button></form></div>''')

@app.route('/api/admin/login', methods=['GET', 'POST'])
def admin_login():
    a = db().execute('SELECT * FROM admin').fetchone()
    if not a: return page('Admin', '<div class="panel">Admin isn\'t set up yet. Use the one-time setup link from the server log.</div>')
    msg = ''
    if request.method == 'POST':
        ip = client_ip()
        keys = [(f'admin:{ip}', 8, 900), ('admin:all', 30, 3600)]
        if not take(keys): msg = '<p class="no">Too many tries. Wait 15 minutes.</p>'
        elif pw_ok(request.form.get('pw', '')[:256], a['salt'], a['pw']):
            for k, _, _ in keys: unhit(k)
            return set_admin_cookie(redirect('/api/admin'), new_admin_session())
        else: msg = '<p class="no">Wrong password.</p>'
    return page('Admin sign in', f'<div class="panel">{msg}<form method="post"><p><input type="password" name="pw" placeholder="admin password" autocomplete="current-password" required></p><button>sign in</button></form></div>')

@app.post('/api/admin/logout')
def admin_logout():
    s = admin_session()
    if s and hmac.compare_digest(request.form.get('csrf', ''), s['csrf']): db().execute('DELETE FROM admin_sessions WHERE h=?', (s['h'],))
    r = redirect('/api/admin/login'); r.delete_cookie('range_admin', path='/api/admin'); return r

@app.get('/api/admin')
def admin_home():
    s = admin_session()
    if not s: return redirect('/api/admin/login')
    note = request.args.get('note', '')
    rows = db().execute('SELECT * FROM users ORDER BY created DESC').fetchall()
    cs = html.escape(s['csrf'])
    def ts(t): return time.strftime('%Y-%m-%d %H:%M', time.gmtime(t)) + ' UTC' if t else '-'
    def btn(uid, action, label, cls='g', extra='', confirm=''):
        if confirm: extra += f'<label class="note"><input type="checkbox" name="sure" value="1" required> {html.escape(confirm)}</label> '
        return f'<form class="i" method="post" action="/api/admin/action"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="uid" value="{uid}"><input type="hidden" name="action" value="{action}">{extra}<button class="{cls}">{label}</button></form> '
    trs = []
    for r in rows:
        pts, n = score(r['id'])
        vis = 'hidden by admin' if r['admin_hidden'] else ('hidden by player' if r['hidden'] else 'on leaderboard')
        trs.append(f'''<tr><td><b>{html.escape(r["username"])}</b></td><td>{pts} pts<br><span class="note">{n} solved</span></td><td class="note">{ts(r["created"])}<br>last: {ts(r["last_login"])}</td><td class="note">{vis}</td>
<td>{btn(r["id"], "reset", "reset password")}{btn(r["id"], "togglehide", "unhide" if r["admin_hidden"] else "hide")}
{btn(r["id"], "rename", "rename", extra='<input name="newname" placeholder="new name" size="10">')}{btn(r["id"], "delete", "delete", "d", confirm="yes, delete")}</td></tr>''')
    body_html = (f'<div class="panel ok">{html.escape(note)}</div>' if note else '') + f'''<div class="panel"><p class="note">{len(rows)} accounts. Players only give a username and password. Passwords are stored as scrypt hashes, so nobody can read them, including you.
Reset gives a one-time temporary password to pass to the player.</p>
<table><tr><th>player</th><th>score</th><th>dates</th><th>leaderboard</th><th>actions</th></tr>{"".join(trs) or '<tr><td colspan=5 class="note">No accounts yet.</td></tr>'}</table></div>'''
    body_html += f'''<div class="panel"><p class="note">Guest passes last {GUEST_DAYS} days. To lock everyone out who is playing as a guest right now (for example after an event), end all guest passes. Players with accounts are not affected.</p>
<form method="post" action="/api/admin/guests"><input type="hidden" name="csrf" value="{cs}"><label class="note"><input type="checkbox" name="sure" value="1" required> yes, end them</label> <button class="d">end all guest passes</button></form></div>'''
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Player accounts', body_html, right)

@app.post('/api/admin/guests')
def admin_end_guests():
    s = admin_session()
    if not s: return redirect('/api/admin/login')
    if not hmac.compare_digest(request.form.get('csrf', ''), s['csrf']) or request.form.get('sure') != '1': return redirect('/api/admin')
    set_meta('guest_epoch', secrets.token_hex(8))
    return redirect('/api/admin?note=All%20guest%20passes%20ended.')

@app.post('/api/admin/action')
def admin_action():
    s = admin_session()
    if not s: return redirect('/api/admin/login')
    if not hmac.compare_digest(request.form.get('csrf', ''), s['csrf']): return page('Error', '<div class="panel no">Session check failed. Reload the dashboard and try again.</div>'), 403
    try: uid = int(request.form.get('uid', ''))
    except ValueError: return redirect('/api/admin')
    u = db().execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    if not u: return redirect('/api/admin')
    a = request.form.get('action'); name = u['username']; _board['v'] = None
    if a == 'reset':
        temp = '-'.join(secrets.token_hex(2) for _ in range(3))
        salt, h = pw_hash(temp)
        db().execute('UPDATE users SET salt=?, pw=? WHERE id=?', (salt, h, uid)); db().execute('DELETE FROM tokens WHERE user_id=?', (uid,))
        return page('Password reset', f'<div class="panel"><p>New temporary password for <b>{html.escape(name)}</b>:</p><p style="font:22px ui-monospace,monospace" class="ok">{temp}</p><p class="note">It is shown only once. The player is signed out everywhere.</p><a href="/api/admin">back to the dashboard</a></div>')
    if a == 'togglehide':
        db().execute('UPDATE users SET admin_hidden=1-admin_hidden WHERE id=?', (uid,)); note = f'Updated leaderboard visibility for {name}.'
    elif a == 'rename':
        nn = request.form.get('newname', '').strip(); prob = username_problem(nn)
        if prob: note = f'Rename failed: {prob}'
        else:
            try: db().execute('UPDATE users SET username=?, uname=? WHERE id=?', (nn, nn.lower(), uid)); note = f'Renamed {name} to {nn}.'
            except sqlite3.IntegrityError: note = 'Rename failed: that username is taken.'
    elif a == 'delete':
        if request.form.get('sure') != '1': return redirect('/api/admin?note=' + 'Tick the box to confirm a delete.')
        db().execute('DELETE FROM solves WHERE user_id=?', (uid,)); db().execute('DELETE FROM tokens WHERE user_id=?', (uid,)); db().execute('DELETE FROM users WHERE id=?', (uid,)); note = f'Deleted {name}.'
    else: note = 'Unknown action.'
    from urllib.parse import quote
    return redirect('/api/admin?note=' + quote(note))

init()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT', '8000')))
