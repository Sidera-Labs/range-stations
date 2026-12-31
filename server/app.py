"""Cyber Range player accounts API.

Optional accounts for the youth cyber range: username + password only (no email,
no real names). Stores solved missions / event flags and serves a leaderboard.
Bot protection: proof-of-work challenge, honeypot field, per-IP rate limits.
Admin dashboard at /api/admin (set up once via a one-time link printed to the log).

Also: hints that cost points (hint 1 -10%, hint 2 -25%, walkthrough -50% of a challenge's points),
one-time recovery codes instead of email, the weekly challenge, and event mode: the admin creates an
event with a join code, optional teams and a timer; players join with their account or a quick-play
nickname (a temporary account deleted a day after the event); every event has its own scoreboard.
"""
import calendar, base64, hashlib, hmac, html, ipaddress, json, os, re, secrets, sqlite3, threading, time
from flask import Flask, request, jsonify, make_response, redirect, g

DB_PATH = os.environ.get('DB_PATH', '/data/range.db')
TRACKS_JS = os.environ.get('TRACKS_JS', '/site/hub/missions/data/tracks.js')
FLAGS_JSON = os.environ.get('FLAGS_JSON', '/site/hub/check/flags.json')
WEEKLY_JS = os.environ.get('WEEKLY_JS', '/site/hub/weekly/weekly.js')
PUBLIC_URL = os.environ.get('PUBLIC_URL', 'https://cyberstartline.com').rstrip('/')
POW_BITS = int(os.environ.get('POW_BITS', '16'))
SIGNUPS_PER_HOUR = int(os.environ.get('SIGNUPS_PER_HOUR', '5'))   # per IP; raise for event days (a classroom shares one IP)          # ~65k hashes on average: 1-3 s in a browser
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', '1') == '1'
TOKEN_DAYS = 30
GUEST_DAYS = 7
PASS_COOKIE = 'range_pass'                       # the "you may enter the range" pass: an account session or a guest pass
COOKIE_DOMAIN = os.environ.get('COOKIE_DOMAIN') or None   # e.g. cyberstartline.com, so the station sites see the pass too
GATE_HOSTS = re.compile(os.environ.get('GATE_HOSTS', r'((www|station1|plant|cyberchef|sites)\.)?cyberstartline\.com'))
# Cloudflare's edge addresses (GET https://api.cloudflare.com/client/v4/ips). A request that reaches us from one of these
# carries the visitor's real address in CF-Connecting-IP; from anywhere else that header is ignored (it could be forged).
CF_NETS = [ipaddress.ip_network(n) for n in os.environ.get('CF_IPS', '173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 '
    '141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 '
    '104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 '
    '2a06:98c0::/29 2c0f:f248::/32').split()]
POINTS = {'beginner': 100, 'intermediate': 150, 'advanced': 200, 'weekly': 150}
HINT_MULT = {0: 1.0, 1: 0.9, 2: 0.75, 3: 0.5}     # 1 = hint, 2 = stronger hint, 3 = walkthrough
TEAM_NAMES = ['Falcons', 'Wolves', 'Sharks', 'Foxes', 'Owls', 'Tigers', 'Ravens', 'Dragons']
CODE_ALPHA = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'      # no 0/O, 1/I/L
EVENT_MAX_PLAYERS = int(os.environ.get('EVENT_MAX_PLAYERS', '300'))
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
CREATE TABLE IF NOT EXISTS hint_uses (user_id INTEGER NOT NULL, item TEXT NOT NULL, level INTEGER NOT NULL, ts INTEGER NOT NULL, PRIMARY KEY (user_id, item));
CREATE TABLE IF NOT EXISTS tries (user_id INTEGER NOT NULL, item TEXT NOT NULL, wrong INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, item));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, teams INTEGER NOT NULL DEFAULT 0,
  minutes INTEGER NOT NULL, created INTEGER NOT NULL, starts INTEGER, ends INTEGER, closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS event_members (event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, team INTEGER, joined INTEGER NOT NULL, PRIMARY KEY (event_id, user_id));
CREATE TABLE IF NOT EXISTS event_solves (event_id INTEGER NOT NULL, user_id INTEGER NOT NULL, kind TEXT NOT NULL, item TEXT NOT NULL, pts INTEGER NOT NULL,
  ts INTEGER NOT NULL, PRIMARY KEY (event_id, user_id, kind, item));
CREATE TABLE IF NOT EXISTS classes (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, view_h TEXT NOT NULL,
  created INTEGER NOT NULL, closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS class_members (class_id INTEGER NOT NULL, user_id INTEGER NOT NULL, joined INTEGER NOT NULL, PRIMARY KEY (class_id, user_id));
CREATE TABLE IF NOT EXISTS pv_daily (day TEXT NOT NULL, path TEXT NOT NULL, views INTEGER NOT NULL, PRIMARY KEY (day, path));
CREATE TABLE IF NOT EXISTS pv_moves (day TEXT NOT NULL, src TEXT NOT NULL, dst TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, src, dst));
CREATE TABLE IF NOT EXISTS visits (vid TEXT PRIMARY KEY, day TEXT NOT NULL, steps TEXT NOT NULL, n INTEGER NOT NULL, lang TEXT, kind TEXT);
CREATE TABLE IF NOT EXISTS mstats (month TEXT NOT NULL, item TEXT NOT NULL, tried INTEGER NOT NULL DEFAULT 0, solved INTEGER NOT NULL DEFAULT 0,
  wrong INTEGER NOT NULL DEFAULT 0, h1 INTEGER NOT NULL DEFAULT 0, h2 INTEGER NOT NULL DEFAULT 0, h3 INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (month, item));
CREATE TABLE IF NOT EXISTS tstats (month TEXT NOT NULL, track TEXT NOT NULL, started INTEGER NOT NULL DEFAULT 0, finished INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (month, track));
CREATE TABLE IF NOT EXISTS mfeedback (month TEXT NOT NULL, item TEXT NOT NULL, "easy" INTEGER NOT NULL DEFAULT 0, "right" INTEGER NOT NULL DEFAULT 0,
  "hard" INTEGER NOT NULL DEFAULT 0, "confusing" INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (month, item));
CREATE TABLE IF NOT EXISTS reviews (user_id INTEGER NOT NULL, career TEXT NOT NULL, stage INTEGER NOT NULL DEFAULT 0, due INTEGER NOT NULL, PRIMARY KEY (user_id, career));
CREATE TABLE IF NOT EXISTS survey (id INTEGER PRIMARY KEY, day TEXT NOT NULL, event TEXT, learned TEXT NOT NULL, back TEXT NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS certs (code TEXT PRIMARY KEY, user_id INTEGER NOT NULL, station INTEGER NOT NULL, issued INTEGER NOT NULL,
  missions INTEGER NOT NULL, UNIQUE (user_id, station));
'''
MIGRATIONS = [('users', 'rec_salt', 'BLOB'), ('users', 'rec', 'BLOB'), ('users', 'event_only', 'INTEGER NOT NULL DEFAULT 0'),
              ('users', 'expires', 'INTEGER'), ('solves', 'hl', 'INTEGER NOT NULL DEFAULT 0'),
              ('users', 'badges', "TEXT NOT NULL DEFAULT ''"), ('events', 'tracks', "TEXT NOT NULL DEFAULT ''"),
              ('events', 'public', 'INTEGER NOT NULL DEFAULT 0'), ('events', 'sched', 'TEXT'), ('events', 'nostats', 'INTEGER NOT NULL DEFAULT 0')]
BADGES = {'bug': 'Bug hunter', 'found': 'Foundations', 'two': 'Two storylines', 'deep': 'Deep diver', 'fix': 'Fixer', 'memory': 'Memory keeper'}
ADMIN_BADGES = {'bug'}                 # given by the admin; the rest are earned automatically (found is claimed by the browser)
CAREER_OF = {1: 'red', 2: 'blue', 3: 'forensics', 4: 'intel', 5: 'ot', 6: 'crypto', 7: 'malware', 8: 'cloud', 9: 'ai', 10: 'network', 11: 'appsec',
             12: 'socialeng', 13: 'ir', 14: 'grc', 15: 'iam', 16: 'osint', 17: 'iot', 18: 'wireless', 19: 'gamesec', 20: 'law'}
REVIEW_DAYS = (3, 7, 21)               # a review comes back 3 days after starting a career, then 7, then 21

def earned_badges(uid, stored=''):
    """Badge ids for a player: the stored ones (admin + claimed) plus the depth badges worked out from progress."""
    out = [b for b in (stored or '').split(',') if b in BADGES]
    challenges(); done = {r['item'] for r in db().execute("SELECT item FROM solves WHERE user_id=? AND kind='m'", (uid,))}
    by_station = {}
    for t in _data['tracks']:
        if t['station']: by_station.setdefault(t['station'], []).append(t)     # station 0 = capstones, not a career
    two = deep = fix = False
    for st, ts in by_station.items():
        stories = {t['name'] for t in ts if not t['id'].startswith('lab-') and t['ids'] and set(t['ids']) <= done}
        if len(stories) >= 2: two = True
        ids = [i for t in ts for i in t['ids']]
        if ids and set(ids) <= done: deep = True
    fix = any(_data['missions'].get(i, {}).get('kind') == 'fix' for i in done)
    mem = db().execute('SELECT 1 FROM reviews WHERE user_id=? AND stage>=?', (uid, len(REVIEW_DAYS))).fetchone() is not None
    for b, ok in (('two', two), ('deep', deep), ('fix', fix), ('memory', mem)):
        if ok and b not in out: out.append(b)
    return out

def review_start(uid, career, when=None):
    if career not in CAREER_OF.values(): return
    db().execute('INSERT OR IGNORE INTO reviews (user_id, career, stage, due) VALUES (?, ?, 0, ?)', (uid, career, (when or now()) + REVIEW_DAYS[0] * 86400))      # awarded by the admin (players page)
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
        for table, col, typ in MIGRATIONS:
            if col not in [r['name'] for r in c.execute(f'PRAGMA table_info({table})')]:
                c.execute(f'ALTER TABLE {table} ADD COLUMN {col} {typ}')
        if not meta('secret'): set_meta('secret', secrets.token_hex(32))
        if not meta('mstats_backfill'): backfill_mstats(); set_meta('mstats_backfill', '1')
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
_data = {'tracks_mtime': None, 'weekly_mtime': None, 'missions': {}, 'weekly': {}, 'challenges': {}, 'flags_mtime': None, 'flags': {},
         'stations': {}, 'tracks': []}

def norm(s):
    s = str(s).strip().lower()
    m = re.match(r'^range\s*\{(.*)\}$', s, re.S)
    if m: s = m.group(1)
    s = re.sub(r'[_\-]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()

def _js_json(path):
    raw = open(path, encoding='utf-8').read()
    return json.loads(raw.split('=', 1)[1].strip().rstrip(';'))

def challenges():
    changed = False
    try:
        mt = os.path.getmtime(TRACKS_JS)
        if mt != _data['tracks_mtime']:
            j = _js_json(TRACKS_JS)
            _data['missions'] = {c['id']: {'answers': set(c['answers']), 'level': c['level'], 'title': re.sub(r'<[^>]+>', '', c.get('title', '')),
                                           'track': t['id'], 'station': t['station'], 'kind': c.get('kind', '')} for t in j['tracks'] for c in t['challenges']}
            _data['stations'] = {s['n']: s for s in j.get('stations', [])}
            _data['tracks'] = [{'id': t['id'], 'station': t['station'], 'name': t['name'], 'ids': [c['id'] for c in t['challenges']]} for t in j['tracks']]
            _data['tracks_mtime'] = mt; changed = True
    except (OSError, ValueError, KeyError, IndexError):
        pass  # keep the last good copy (the file is replaced during redeploys)
    try:
        mt = os.path.getmtime(WEEKLY_JS)
        if mt != _data['weekly_mtime']:
            j = _js_json(WEEKLY_JS)
            _data['weekly'] = {c['id']: {'answers': set(c['answers']), 'level': 'weekly', 'title': re.sub(r'<[^>]+>', '', c.get('title', '')),
                                         'track': 'weekly', 'station': 0} for c in j['challenges']}
            _data['weekly_mtime'] = mt; changed = True
    except (OSError, ValueError, KeyError, IndexError):
        pass
    if changed or not _data['challenges']:
        _data['challenges'] = {**_data['weekly'], **_data['missions']}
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
def from_cloudflare(addr):
    try: a = ipaddress.ip_address(addr)
    except ValueError: return False
    return any(a in n for n in CF_NETS)

def client_ip():
    xff = request.headers.get('X-Forwarded-For', '')
    parts = [p.strip() for p in xff.split(',') if p.strip()]
    peer = parts[-1] if parts else (request.remote_addr or '?')   # last hop = the address Traefik saw
    if from_cloudflare(peer):                                      # behind Cloudflare: use the visitor's address it passes on
        cf = request.headers.get('CF-Connecting-IP', '').strip()
        try: return str(ipaddress.ip_address(cf))
        except ValueError: pass
    return peer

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
        purge_quickplay(t)

def delete_user(uid):
    c = db()
    for tbl in ('solves', 'tokens', 'hint_uses', 'tries', 'event_members', 'event_solves', 'class_members', 'certs', 'reviews'):
        c.execute(f'DELETE FROM {tbl} WHERE user_id=?', (uid,))
    c.execute('DELETE FROM users WHERE id=?', (uid,))

def purge_quickplay(t=None):
    """Quick-play event accounts are temporary: delete them (and their scores) a day after their event."""
    t = t or now()
    for r in db().execute('SELECT id FROM users WHERE event_only=1 AND expires IS NOT NULL AND expires<?', (t,)).fetchall():
        delete_user(r['id'])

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
# Name filter. Names show on the projector scoreboard in front of a room of kids, so it errs on the side of blocking.
# Each name is checked several ways: as typed, with number/symbol swaps undone (5h1t), with repeats squashed (fuuuck)
# and with 1 read as both i and l. A few ordinary words that contain a blocked word are allowed first (peacock, Sussex).
BAD = ['fuck', 'phuck', 'shit', 'bitch', 'btch', 'biatch', 'cunt', 'dick', 'cock', 'pussy', 'nigg', 'nigga',
       'niga', 'fag', 'slut', 'whore', 'rape', 'rapist', 'nazi', 'hitler', 'heil', 'swastika', 'porn', 'sex', 'penis', 'vagina', 'bastard',
       'asshole', 'ashole', 'arsehole', 'retard', 'kkk', 'killyourself', 'killurself', 'kmsnow', 'twat', 'wank', 'prick', 'piss', 'bollock',
       'dildo', 'jizz', 'horny', 'milf', 'nude', 'naked', 'boob', 'tits', 'titties', 'hentai', 'molest', 'pedophile', 'paedo',
       'chink', 'spic', 'kike', 'wetback', 'beaner', 'tranny', 'gook', 'coon', 'raghead', 'towelhead', 'jihad', 'lynch',
       'suicide', 'cutmyself', 'skank', 'hoebag', 'douche', 'jackass', 'dumbass', 'smartass', 'badass', 'fatass', 'damnit',
       'goddamn', 'motherf', 'stfu', 'gtfo', 'lmfao', 'n1gg', 'f4g', 'sh1t', 'd1ck', 'cuck', 'incel']
ALLOW = ['peacock', 'cockatoo', 'cockatiel', 'cockpit', 'hancock', 'hitchcock', 'babcock', 'shuttlecock', 'woodcock', 'dickens',
         'dickinson', 'sussex', 'essex', 'middlesex', 'scunthorpe', 'shiitake', 'cocktail', 'spice', 'spicy', 'spick', 'raccoon', 'cocoon',
         'tycoon', 'coonhound', 'grape', 'drape', 'scrape', 'trapeze', 'therapist', 'skiing', 'assassin', 'passion', 'class', 'grass',
         'glass', 'brass', 'bass', 'mass', 'pass', 'sass', 'lass', 'kiss', 'swiss', 'mississippi', 'pissarro', 'titan', 'title', 'titus',
         'pussycat', 'puss', 'analyst', 'documents', 'cucumber', 'scuba', 'shitake', 'pistachio', 'nigeria', 'niger', 'snigger',
         'sexton', 'sextant', 'sextet', 'bobo', 'coachbob']
SHORT = {'fuk', 'fuq', 'fck', 'sht', 'kys', 'kms', 'wtf', 'ngr', 'xxx', 'thot', 'simp', 'isis', 'mofo', 'cum', 'ass', 'hoe', 'tit', 'fu'}   # whole words only
RESERVED = {'admin', 'administrator', 'root', 'system', 'moderator', 'mod', 'staff', 'lead', 'support', 'range', 'guest', 'null', 'undefined', 'api', 'owner'}
LEET = str.maketrans('0134578@$!|+9', 'oieastbasiitg')

def _squash(s): return re.sub(r'(.)\1+', r'\1', s)

def name_forms(name):
    """The spellings a name is checked in (lower case, underscores and allowed words removed)."""
    low = re.sub(r'[^a-z0-9@$!|+_]', '', str(name).lower())
    for w in ALLOW: low = low.replace(w, '')
    parts = [x for x in re.split(r'_+', low) if x]
    def tr(f):   # number/symbol swaps only inside parts that have letters: "007_175" stays a number
        return ''.join(f(x) if re.search(r'[a-z]', x) else x for x in parts)
    low = ''.join(parts)
    forms = {low, tr(lambda x: x.translate(LEET)), tr(lambda x: x.replace('1', 'l').translate(LEET)), tr(lambda x: x.replace('ph', 'f').translate(LEET))}
    forms |= {_squash(f) for f in forms}
    return forms

def name_is_rude(name):
    forms = name_forms(name)
    if any(b in f or (len(_squash(b)) >= 4 and _squash(b) in f) for f in forms for b in BAD): return True
    words = set()
    for part in re.split(r'[_\s]+|(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])|(?<=[a-z])(?=[A-Z])', str(name)):
        p = part.lower()
        if p.isdigit(): continue
        words |= {p, p.translate(LEET), _squash(p.translate(LEET))}
    return bool(words & SHORT)

def username_problem(u):
    if not re.fullmatch(r'[A-Za-z0-9_]{3,20}', u or ''): return 'Usernames are 3-20 letters, numbers or underscores.'
    low = u.lower(); squashed = low.replace('_', '')
    if low in RESERVED or squashed in RESERVED or squashed.translate(LEET) in RESERVED: return 'That username is reserved. Try another.'
    if name_is_rude(u): return 'Please pick a different username.'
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

# ---------------------------------------------------------------- recovery codes (instead of email)
def norm_rec(code): return re.sub(r'[^A-Z0-9]', '', str(code).upper())[:32]

def new_recovery(uid):
    code = '-'.join(''.join(secrets.choice(CODE_ALPHA) for _ in range(4)) for _ in range(4))
    salt, h = pw_hash(norm_rec(code))
    db().execute('UPDATE users SET rec_salt=?, rec=? WHERE id=?', (salt, h, uid))
    return code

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
    rec = new_recovery(cur.lastrowid)
    return set_pass(jsonify(ok=True, token=tok, username=u, recovery=rec), tok, TOKEN_DAYS)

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

@app.post('/api/recover')
def recover():
    """Forgot your password: username + recovery code + new password. The old code stops working; a new one is shown once."""
    b = body(); ip = client_ip()
    u, code, pw = str(b.get('username', '')).strip().lower(), norm_rec(b.get('code', '')), str(b.get('password', ''))
    keys = [(f'rec:{u}:{ip}', 6, 900), (f'recip:{ip}', 20, 900), (f'recacct:{u}', 30, 3600)]
    if not take(keys): return err('Too many tries. Wait 15 minutes and try again.', 429)
    r = db().execute('SELECT * FROM users WHERE uname=? AND event_only=0', (u,)).fetchone()
    ok = bool(r and r['rec'] and r['rec_salt'] and pw_ok(code, r['rec_salt'], r['rec']))
    if not ok:
        if not r or not r['rec']: pw_ok(code, DUMMY[0], DUMMY[1])          # same work either way
        return err("That username and recovery code don't match.", 401)
    prob = password_problem(pw, r['username'])
    if prob: return err(prob)
    for k, _, _ in keys: unhit(k)
    salt, h = pw_hash(pw)
    db().execute('UPDATE users SET salt=?, pw=? WHERE id=?', (salt, h, r['id'])); db().execute('DELETE FROM tokens WHERE user_id=?', (r['id'],))
    rec = new_recovery(r['id']); tok = issue_token(r['id'])
    return set_pass(jsonify(ok=True, token=tok, username=r['username'], recovery=rec), tok, TOKEN_DAYS)

@app.post('/api/me/recovery')
def my_recovery():
    """Make a new recovery code (needs the current password). Shown once."""
    u = current_user()
    if not u: return err('Not signed in.', 401)
    if u['event_only']: return err('Quick-play event players don\'t have recovery codes.', 400)
    if not take([(f'recnew:{u["id"]}', 10, 3600)]): return err('Too many tries. Wait a while and try again.', 429)
    if not pw_ok(str(body().get('password', ''))[:128], u['salt'], u['pw']): return err('Wrong password.', 401)
    return jsonify(ok=True, recovery=new_recovery(u['id']))

@app.post('/api/logout')
def logout():
    a = request.headers.get('Authorization', '')
    if a.startswith('Bearer '): db().execute('DELETE FROM tokens WHERE h=?', (sha(a[7:].strip()),))
    c = request.cookies.get(PASS_COOKIE)
    if c and not c.startswith('g.'): db().execute('DELETE FROM tokens WHERE h=?', (sha(c),))
    return clear_pass(jsonify(ok=True))

def worth(cid, hl=0):
    c = challenges().get(cid)
    return round(POINTS.get(c['level'], 100) * HINT_MULT.get(hl, 1.0)) if c else 0

def hint_level(uid, cid):
    r = db().execute('SELECT level FROM hint_uses WHERE user_id=? AND item=?', (uid, cid)).fetchone()
    return r['level'] if r else 0

def score(uid):
    ch = challenges(); pts = 0; n = 0
    for r in db().execute('SELECT kind, item, hl FROM solves WHERE user_id=?', (uid,)):
        if r['kind'] == 'm' and r['item'] in ch: pts += worth(r['item'], r['hl']); n += 1
        elif r['kind'] == 'f': pts += FLAG_POINTS; n += 1
    return pts, n

# ---------------------------------------------------------------- mission stats (counts only, never linked to a player)
# Kept separately from the player tables so the numbers survive when quick-play accounts are deleted after an event.
def month(): return time.strftime('%Y-%m', time.gmtime())

def _bump(item, **cols):
    sets = ', '.join(f'{k}={k}+?' for k in cols)
    db().execute(f'INSERT INTO mstats (month, item) VALUES (?, ?) ON CONFLICT(month, item) DO NOTHING', (month(), item))
    db().execute(f'UPDATE mstats SET {sets} WHERE month=? AND item=?', (*cols.values(), month(), item))

def _touched(uid, cid):
    c = db()
    return bool(c.execute('SELECT 1 FROM tries WHERE user_id=? AND item=?', (uid, cid)).fetchone() or
                c.execute('SELECT 1 FROM hint_uses WHERE user_id=? AND item=?', (uid, cid)).fetchone() or
                c.execute("SELECT 1 FROM solves WHERE user_id=? AND kind='m' AND item=?", (uid, cid)).fetchone())

def stats_on(uid):
    """False for players in a test event marked "stats": false, so test runs don't skew the missions report."""
    return not db().execute('SELECT 1 FROM event_members m JOIN events e ON e.id=m.event_id WHERE m.user_id=? AND e.nostats=1', (uid,)).fetchone()

def stat_touch(uid, cid):
    """Call before recording a player's first try, hint or solve on a mission."""
    if not stats_on(uid) or _touched(uid, cid): return
    _bump(cid, tried=1)
    tr = challenges().get(cid, {}).get('track')
    ids = next((t['ids'] for t in _data['tracks'] if t['id'] == tr), None)
    if ids and not any(_touched(uid, x) for x in ids if x != cid):
        db().execute('INSERT INTO tstats (month, track) VALUES (?, ?) ON CONFLICT(month, track) DO NOTHING', (month(), tr))
        db().execute('UPDATE tstats SET started=started+1 WHERE month=? AND track=?', (month(), tr))

def stat_finished(uid, cid):
    tr = challenges().get(cid, {}).get('track')
    ids = next((t['ids'] for t in _data['tracks'] if t['id'] == tr), None)
    if not ids: return
    done = {r['item'] for r in db().execute("SELECT item FROM solves WHERE user_id=? AND kind='m'", (uid,))}
    if set(ids) <= done:
        db().execute('INSERT INTO tstats (month, track) VALUES (?, ?) ON CONFLICT(month, track) DO NOTHING', (month(), tr))
        db().execute('UPDATE tstats SET finished=finished+1 WHERE month=? AND track=?', (month(), tr))

def backfill_mstats():
    """One time: start the counters from what is already in the database."""
    challenges(); c = db(); m = month(); users = {}
    for tbl, q in (('tries', 'SELECT user_id, item, wrong FROM tries'), ('hint_uses', 'SELECT user_id, item, level FROM hint_uses'),
                   ('solves', "SELECT user_id, item FROM solves WHERE kind='m'")):
        for r in c.execute(q):
            d = users.setdefault((r['user_id'], r['item']), dict(wrong=0, level=0, solved=0))
            if tbl == 'tries': d['wrong'] = r['wrong']
            elif tbl == 'hint_uses': d['level'] = r['level']
            else: d['solved'] = 1
    agg = {}
    for (uid, item), d in users.items():
        a = agg.setdefault(item, dict(tried=0, solved=0, wrong=0, h1=0, h2=0, h3=0))
        a['tried'] += 1; a['solved'] += d['solved']; a['wrong'] += d['wrong']
        for l in range(1, d['level'] + 1): a[f'h{l}'] += 1
    for item, a in agg.items():
        c.execute('INSERT OR REPLACE INTO mstats (month, item, tried, solved, wrong, h1, h2, h3) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                  (m, item, a['tried'], a['solved'], a['wrong'], a['h1'], a['h2'], a['h3']))
    by_user = {}
    for (uid, item) in users: by_user.setdefault(uid, set()).add(item)
    solved = {}
    for (uid, item), d in users.items():
        if d['solved']: solved.setdefault(uid, set()).add(item)
    for t in _data['tracks']:
        ids = set(t['ids']); st = sum(1 for u, its in by_user.items() if its & ids); fin = sum(1 for u, its in solved.items() if ids <= its)
        if st: c.execute('INSERT OR REPLACE INTO tstats (month, track, started, finished) VALUES (?, ?, ?, ?)', (m, t['id'], st, fin))

# ---------------------------------------------------------------- events
def event_state(e, t=None):
    t = t or now()
    if e['closed'] or (e['ends'] and t >= e['ends']): return 'ended'
    if not e['starts'] or t < e['starts']: return 'waiting'
    return 'live'

def team_names(e): return TEAM_NAMES[:e['teams']] if e['teams'] else []

def my_event(uid, live_only=False):
    """The event this player is in right now (live, or waiting to start)."""
    for e in db().execute('SELECT e.*, m.team FROM event_members m JOIN events e ON e.id=m.event_id WHERE m.user_id=? AND e.closed=0 ORDER BY m.joined DESC', (uid,)):
        st = event_state(e)
        if st == 'live' or (st == 'waiting' and not live_only): return e
    return None

def event_record(uid, kind, item, pts):
    e = my_event(uid, live_only=True)
    if e and e['tracks']:
        allowed = set(e['tracks'].split(','))
        if kind != 'm' or challenges().get(item, {}).get('track') not in allowed: return
    if e: db().execute('INSERT OR IGNORE INTO event_solves (event_id, user_id, kind, item, pts, ts) VALUES (?, ?, ?, ?, ?, ?)', (e['id'], uid, kind, item, pts, now())); _events_cache.clear()

def event_json(e, uid=None):
    t = now(); d = dict(code=e['code'], name=e['name'], state=event_state(e, t), starts=e['starts'], ends=e['ends'], minutes=e['minutes'], now=t,
                        teams=[dict(i=i, name=n) for i, n in enumerate(team_names(e))],
                        tracks=[x for x in (e['tracks'] or '').split(',') if x], storylines=storylines_of(e))
    if uid is not None:
        rows = db().execute('SELECT kind, item, pts FROM event_solves WHERE event_id=? AND user_id=?', (e['id'], uid)).fetchall()
        team = e['team'] if 'team' in e.keys() else None
        d.update(team=team, team_name=(team_names(e)[team] if team is not None and team < len(team_names(e)) else None),
                 solved=[r['item'] for r in rows if r['kind'] == 'm'], flags=[r['item'] for r in rows if r['kind'] == 'f'], points=sum(r['pts'] for r in rows))
    return d

def me_json(u):
    rows = db().execute('SELECT kind, item FROM solves WHERE user_id=?', (u['id'],)).fetchall()
    pts, n = score(u['id'])
    hints = {r['item']: r['level'] for r in db().execute('SELECT item, level FROM hint_uses WHERE user_id=?', (u['id'],))}
    e = my_event(u['id'])
    return dict(ok=True, username=u['username'], hidden=bool(u['hidden']), points=pts, solved=n, quickplay=bool(u['event_only']),
                has_recovery=bool(u['rec']), missions=[r['item'] for r in rows if r['kind'] == 'm'], flags=[r['item'] for r in rows if r['kind'] == 'f'],
                hints=hints, event=event_json(e, u['id']) if e else None,
                badges=[dict(id=b, name=BADGES[b]) for b in earned_badges(u['id'], u['badges'])],
                classes=[dict(code=r['code'], name=r['name']) for r in db().execute(
                    'SELECT c.code, c.name FROM class_members m JOIN classes c ON c.id=m.class_id WHERE m.user_id=? AND c.closed=0', (u['id'],))],
                certs={str(r['station']): r['code'] for r in db().execute('SELECT station, code FROM certs WHERE user_id=?', (u['id'],))})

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
    stat_touch(u['id'], cid)
    if sha(norm(b.get('answer', ''))[:500]) not in c['answers']:
        if stats_on(u['id']): _bump(cid, wrong=1)
        db().execute('INSERT INTO tries (user_id, item, wrong) VALUES (?, ?, 1) ON CONFLICT(user_id, item) DO UPDATE SET wrong=wrong+1', (u['id'], cid))
        return jsonify(ok=True, correct=False)
    hl = hint_level(u['id'], cid)
    cur = db().execute('INSERT OR IGNORE INTO solves (user_id, kind, item, ts, hl) VALUES (?, ?, ?, ?, ?)', (u['id'], 'm', cid, now(), hl)); _board['v'] = None
    if cur.rowcount and stats_on(u['id']): _bump(cid, solved=1); stat_finished(u['id'], cid)
    if cur.rowcount and not u['event_only']: review_start(u['id'], CAREER_OF.get(c['station']))
    event_record(u['id'], 'm', cid, worth(cid, hl))
    pts, n = score(u['id'])
    return jsonify(ok=True, correct=True, points=pts, solved=n, worth=worth(cid, hl))

@app.post('/api/hint')
def hint():
    """Opening a hint lowers what that challenge is worth (unless it's already solved). Highest level opened counts."""
    u = current_user()
    if not u: return err('Not signed in.', 401)
    if not take([(f'hint:{u["id"]}', 300, 600)]): return err('Slow down a little.', 429)
    b = body(); cid = str(b.get('id', ''))
    try: lvl = int(b.get('level'))
    except (TypeError, ValueError): return err('Unknown hint.', 400)
    if cid not in challenges() or lvl not in (1, 2, 3): return err('Unknown hint.', 404)
    stat_touch(u['id'], cid); old_lvl = hint_level(u['id'], cid)
    if lvl > old_lvl and stats_on(u['id']): _bump(cid, **{f'h{l}': 1 for l in range(old_lvl + 1, lvl + 1)})
    db().execute('INSERT INTO hint_uses (user_id, item, level, ts) VALUES (?, ?, ?, ?) ON CONFLICT(user_id, item) DO UPDATE SET level=MAX(level, excluded.level)',
                 (u['id'], cid, lvl, now()))
    return jsonify(ok=True, level=hint_level(u['id'], cid), worth=worth(cid, hint_level(u['id'], cid)))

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
    event_record(u['id'], 'f', item, FLAG_POINTS)
    pts, n = score(u['id'])
    return jsonify(ok=True, correct=True, item=item, points=pts, solved=n)

@app.get('/api/leaderboard')
def leaderboard():
    if not (pass_ok(request.cookies.get(PASS_COOKIE)) or current_user()): return err('Sign in first.', 401)
    if _board['v'] is not None and time.time() - _board['t'] < 10: return jsonify(ok=True, top=_board['v'])
    rows = db().execute('SELECT id, username, badges FROM users WHERE hidden=0 AND admin_hidden=0 AND event_only=0').fetchall()
    board = []
    for r in rows:
        pts, n = score(r['id'])
        if n: board.append(dict(username=r['username'], points=pts, solved=n, _id=r['id'], _b=r['badges']))
    board.sort(key=lambda x: (-x['points'], -x['solved'], x['username'].lower()))
    board = [dict(username=x['username'], points=x['points'], solved=x['solved'], badges=[BADGES[b] for b in earned_badges(x['_id'], x['_b'])]) for x in board[:50]]
    _board.update(t=time.time(), v=board[:50])
    return jsonify(ok=True, top=board[:50])

# ---------------------------------------------------------------- event mode
_events_cache = {}

def find_event(code):
    code = re.sub(r'[^A-Z0-9]', '', str(code or '').upper())[:12]
    return db().execute('SELECT * FROM events WHERE code=?', (code,)).fetchone() if code else None

def pick_team(e, wanted):
    names = team_names(e)
    if not names: return None
    try:
        w = int(wanted)
        if 0 <= w < len(names): return w
    except (TypeError, ValueError):
        pass
    counts = {i: 0 for i in range(len(names))}
    for r in db().execute('SELECT team, COUNT(*) n FROM event_members WHERE event_id=? GROUP BY team', (e['id'],)):
        if r['team'] in counts: counts[r['team']] = r['n']
    return min(counts, key=lambda i: (counts[i], i))      # fewest players

def add_member(e, uid, team):
    n = db().execute('SELECT COUNT(*) FROM event_members WHERE event_id=?', (e['id'],)).fetchone()[0]
    old = db().execute('SELECT team FROM event_members WHERE event_id=? AND user_id=?', (e['id'], uid)).fetchone()
    if old:
        if event_state(e) == 'waiting': db().execute('UPDATE event_members SET team=? WHERE event_id=? AND user_id=?', (team, e['id'], uid))
        return True
    if n >= EVENT_MAX_PLAYERS: return False
    db().execute('INSERT INTO event_members (event_id, user_id, team, joined) VALUES (?, ?, ?, ?)', (e['id'], uid, team, now())); _events_cache.clear()
    return True

@app.get('/api/event/info')
def event_info():
    ip = client_ip()
    if not take([(f'evinfo:{ip}', 120, 600)]): return err('Too many tries. Wait a few minutes.', 429)
    e = find_event(request.args.get('code'))
    if not e or event_state(e) == 'ended': return err("There's no open event with that code. Check it with your event leader.", 404)
    d = event_json(e)
    counts = {r['team']: r['n'] for r in db().execute('SELECT team, COUNT(*) n FROM event_members WHERE event_id=? GROUP BY team', (e['id'],))}
    for t in d['teams']: t['players'] = counts.get(t['i'], 0)
    return jsonify(ok=True, **d)

@app.post('/api/event/join')
def event_join():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if not take([(f'evjoin:{u["id"]}', 30, 600)]): return err('Too many tries. Wait a few minutes.', 429)
    b = body(); e = find_event(b.get('code'))
    if not e or event_state(e) == 'ended': return err("There's no open event with that code.", 404)
    if not add_member(e, u['id'], pick_team(e, b.get('team'))): return err('This event is full.', 409)
    return jsonify(me_json(u))

@app.post('/api/event/quick')
def event_quick():
    """Quick play for events: a nickname only, no password. The account is deleted a day after the event."""
    b = body(); ip = client_ip()
    if b.get('website'): return err('Join failed.', 400)
    if not take([(f'quick:{ip}', 300, 3600)]): return err('Too many players joined from here. Ask your event leader.', 429)
    e = find_event(b.get('code'))
    if not e or event_state(e) == 'ended': return err("There's no open event with that code. Check it with your event leader.", 404)
    nick = str(b.get('nickname', '')).strip()
    prob = username_problem(nick)
    if prob: return err(prob.replace('Usernames', 'Nicknames').replace('username', 'nickname'))
    expires = (e['ends'] or now() + e['minutes'] * 60 + 86400) + 86400
    salt, h = pw_hash(secrets.token_urlsafe(24))
    with _lock:
        try:
            cur = db().execute('INSERT INTO users (username, uname, salt, pw, created, hidden, event_only, expires) VALUES (?, ?, ?, ?, ?, 1, 1, ?)',
                               (nick, nick.lower(), salt, h, now(), expires))
        except sqlite3.IntegrityError:
            return err('That nickname is taken. Try another.', 409)
    uid = cur.lastrowid
    if not add_member(e, uid, pick_team(e, b.get('team'))):
        delete_user(uid); return err('This event is full.', 409)
    tok = secrets.token_urlsafe(32)
    db().execute('INSERT INTO tokens (h, user_id, expires) VALUES (?, ?, ?)', (sha(tok), uid, expires))
    days = max(1, (expires - now()) // 86400 + 1)
    return set_pass(jsonify(ok=True, token=tok, username=nick, quickplay=True), tok, days)

@app.post('/api/event/leave')
def event_leave():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    e = find_event(body().get('code'))
    if e:
        db().execute('DELETE FROM event_members WHERE event_id=? AND user_id=?', (e['id'], u['id']))
        db().execute('DELETE FROM event_solves WHERE event_id=? AND user_id=?', (e['id'], u['id'])); _events_cache.clear()
    return jsonify(ok=True)

def event_board(e):
    hit_ = _events_cache.get(e['id'])
    if hit_ and time.time() - hit_[0] < 3: return hit_[1]
    names = team_names(e)
    rows = db().execute('''SELECT u.username, u.hidden, u.event_only, u.admin_hidden, m.team, COALESCE(SUM(s.pts), 0) pts, COUNT(s.item) n, MAX(s.ts) last
        FROM event_members m JOIN users u ON u.id=m.user_id LEFT JOIN event_solves s ON s.event_id=m.event_id AND s.user_id=m.user_id
        WHERE m.event_id=? GROUP BY m.user_id''', (e['id'],)).fetchall()
    players, teams = [], [dict(name=n, points=0, players=0, solved=0) for n in names]
    for r in rows:
        if r['team'] is not None and r['team'] < len(teams):
            tm = teams[r['team']]; tm['points'] += r['pts']; tm['players'] += 1; tm['solved'] += r['n']
        if r['admin_hidden'] or (r['hidden'] and not r['event_only']): continue
        players.append(dict(username=r['username'], team=names[r['team']] if r['team'] is not None and r['team'] < len(names) else None,
                            points=r['pts'], solved=r['n'], last=r['last'] or 0))
    players.sort(key=lambda p: (-p['points'], p['last'] or 0, p['username'].lower()))     # ties: whoever got there first
    for p in players: p.pop('last')
    teams.sort(key=lambda t: (-t['points'], t['name']))
    d = dict(ok=True, **event_json(e), players=players[:100], team_board=teams, total_players=len(rows))
    _events_cache[e['id']] = (time.time(), d)
    return d

@app.get('/api/event/board')
def event_board_api():
    if not (pass_ok(request.cookies.get(PASS_COOKIE)) or current_user()): return err('Sign in first.', 401)
    e = find_event(request.args.get('code'))
    if not e: return err('No event with that code.', 404)
    d = dict(event_board(e)); d['now'] = now()
    return jsonify(d)

@app.get('/api/health')
def health(): return jsonify(ok=True, challenges=len(challenges()), stations=len(flags()))

# ---------------------------------------------------------------- admin
PAGE = '''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#04070d;color:#e6f6ff;font:15px/1.5 Inter,system-ui,sans-serif}}main{{max-width:1000px;margin:0 auto;padding:20px 16px}}
h1{{font:700 30px "Chakra Petch",sans-serif;text-transform:uppercase;color:#2ef2ff;margin:6px 0 14px}}.top{{font:13px ui-monospace,Consolas,monospace;color:#2ef2ff;border-bottom:1px solid #12334a;padding-bottom:8px;display:flex;justify-content:space-between}}
.panel{{background:rgba(8,16,28,.92);border:1px solid #12334a;border-radius:12px;padding:16px;margin:14px 0}}input{{font:15px ui-monospace,monospace;color:#e6f6ff;background:#020409;border:1px solid #12334a;border-radius:8px;padding:8px}}
button{{font:13px ui-monospace,monospace;color:#04070d;background:#2ef2ff;border:0;border-radius:7px;padding:7px 11px;cursor:pointer}}button.d{{background:#ff4d5e}}button.g{{background:#1c3348;color:#e6f6ff}}
table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border-bottom:1px solid #12334a;padding:7px 6px;text-align:left;vertical-align:top}}th{{color:#2ef2ff;font:12px ui-monospace,monospace;text-transform:uppercase}}
form.i{{display:inline}}.nav{{font:14px ui-monospace,monospace;margin:10px 0 0}}.big{{font:700 34px ui-monospace,monospace;color:#39ff88;letter-spacing:.12em}}select{{font:15px ui-monospace,monospace;color:#e6f6ff;background:#020409;border:1px solid #12334a;border-radius:8px;padding:8px}}.bar{{display:inline-block;height:10px;background:#2ef2ff;border-radius:3px;vertical-align:middle}}.bar.r{{background:#ff4d5e}}.ok{{color:#39ff88}}.no{{color:#ff4d5e}}.note{{color:#9fc3d6;font-size:13px}}code{{color:#39ff88}}a{{color:#39ff88}}</style></head><body><main>
<div class="top"><span>CYBER RANGE // ADMIN</span><span>{right}</span></div>{nav}<h1>{title}</h1>{body}</main></body></html>'''
NAV = '<p class="nav"><a href="/api/admin">players</a> · <a href="/api/admin/events">events</a> · <a href="/api/admin/classes">classes</a> · <a href="/api/admin/progress">class progress</a> · <a href="/api/admin/missions">missions report</a> · <a href="/api/admin/survey">survey</a> · <a href="/api/admin/traffic">traffic</a></p>'

def page(title, body_html, right='', nav=True):
    r = make_response(PAGE.format(title=html.escape(title), body=body_html, right=right, nav=NAV if nav else '')); r.mimetype = 'text/html'; return r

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
    if db().execute('SELECT 1 FROM admin').fetchone(): return page('Setup', '<div class="panel">Admin is already set up. <a href="/api/admin">Sign in</a>.</div>', nav=False)
    tok = request.values.get('token', '')
    real = meta('setup_token')
    if not real or not hmac.compare_digest(tok, real): return page('Setup', '<div class="panel no">This setup link is invalid or already used.</div>', nav=False)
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
<p><input type="password" name="pw2" placeholder="type it again" autocomplete="new-password" required></p><button>save and sign in</button></form></div>''', nav=False)

@app.route('/api/admin/login', methods=['GET', 'POST'])
def admin_login():
    a = db().execute('SELECT * FROM admin').fetchone()
    if not a: return page('Admin', '<div class="panel">Admin isn\'t set up yet. Use the one-time setup link from the server log.</div>', nav=False)
    msg = ''
    if request.method == 'POST':
        ip = client_ip()
        keys = [(f'admin:{ip}', 8, 900), ('admin:all', 30, 3600)]
        if not take(keys): msg = '<p class="no">Too many tries. Wait 15 minutes.</p>'
        elif pw_ok(request.form.get('pw', '')[:256], a['salt'], a['pw']):
            for k, _, _ in keys: unhit(k)
            return set_admin_cookie(redirect('/api/admin'), new_admin_session())
        else: msg = '<p class="no">Wrong password.</p>'
    return page('Admin sign in', f'<div class="panel">{msg}<form method="post"><p><input type="password" name="pw" placeholder="admin password" autocomplete="current-password" required></p><button>sign in</button></form></div>', nav=False)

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
    purge_quickplay()
    rows = db().execute('SELECT * FROM users WHERE event_only=0 ORDER BY created DESC').fetchall()
    nquick = db().execute('SELECT COUNT(*) FROM users WHERE event_only=1').fetchone()[0]
    cs = html.escape(s['csrf'])
    def ts(t): return time.strftime('%Y-%m-%d %H:%M', time.gmtime(t)) + ' UTC' if t else '-'
    def btn(uid, action, label, cls='g', extra='', confirm=''):
        if confirm: extra += f'<label class="note"><input type="checkbox" name="sure" value="1" required> {html.escape(confirm)}</label> '
        return f'<form class="i" method="post" action="/api/admin/action"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="uid" value="{uid}"><input type="hidden" name="action" value="{action}">{extra}<button class="{cls}">{label}</button></form> '
    trs = []
    for r in rows:
        pts, n = score(r['id'])
        vis = 'hidden by admin' if r['admin_hidden'] else ('hidden by player' if r['hidden'] else 'on leaderboard')
        flag_ = '<br><span class="no">fails the name filter</span>' if name_is_rude(r['username']) else ''
        trs.append(f'''<tr><td><b>{html.escape(r["username"])}</b>{flag_}</td><td>{pts} pts<br><span class="note">{n} solved</span></td><td class="note">{ts(r["created"])}<br>last: {ts(r["last_login"])}</td><td class="note">{vis}</td>
<td>{btn(r["id"], "reset", "reset password")}{btn(r["id"], "togglehide", "unhide" if r["admin_hidden"] else "hide")}
{btn(r["id"], "bug", "remove Bug hunter badge" if "bug" in (r["badges"] or "").split(",") else "give Bug hunter badge")}
{btn(r["id"], "rename", "rename", extra='<input name="newname" placeholder="new name" size="10">')}{btn(r["id"], "delete", "delete", "d", confirm="yes, delete")}</td></tr>''')
    body_html = (f'<div class="panel ok">{html.escape(note)}</div>' if note else '') + f'''<div class="panel"><p class="note">{len(rows)} accounts. Players only give a username and password. Passwords are stored as scrypt hashes, so nobody can read them, including you.
Reset gives a one-time temporary password to pass to the player. Players can also use the recovery code they got at sign-up.
{f"Not listed: {nquick} quick-play event players (deleted automatically a day after their event)." if nquick else ""}</p>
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
    elif a == 'bug':
        have = [b for b in (u['badges'] or '').split(',') if b]
        have = [b for b in have if b != 'bug'] if 'bug' in have else have + ['bug']
        db().execute('UPDATE users SET badges=? WHERE id=?', (','.join(have), uid))
        note = f'{"Gave" if "bug" in have else "Removed"} the Bug hunter badge {"to" if "bug" in have else "from"} {name}.'
    elif a == 'rename':
        nn = request.form.get('newname', '').strip(); prob = username_problem(nn)
        if prob: note = f'Rename failed: {prob}'
        else:
            try: db().execute('UPDATE users SET username=?, uname=? WHERE id=?', (nn, nn.lower(), uid)); note = f'Renamed {name} to {nn}.'
            except sqlite3.IntegrityError: note = 'Rename failed: that username is taken.'
    elif a == 'delete':
        if request.form.get('sure') != '1': return redirect('/api/admin?note=' + 'Tick the box to confirm a delete.')
        delete_user(uid); note = f'Deleted {name}.'
    else: note = 'Unknown action.'
    from urllib.parse import quote
    return redirect('/api/admin?note=' + quote(note))

# ---------------------------------------------------------------- admin: events
def csrf_ok(s_): return hmac.compare_digest(request.form.get('csrf', ''), s_['csrf'])

def fmt_left(e):
    st = event_state(e)
    if st == 'waiting': return ('starts ' + az_time(e['starts'])) if e['starts'] else 'waiting to start'
    if st == 'ended': return 'ended'
    m, sec = divmod(max(0, e['ends'] - now()), 60)
    return f'live · {m}:{sec:02d} left'

@app.get('/api/admin/events')
def admin_events():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    purge_quickplay(); sync_monthly(force=True)
    cs = html.escape(s_['csrf']); note = request.args.get('note', '')
    def act(eid, action, label, cls='g', extra='', confirm=''):
        if confirm: extra += f'<label class="note"><input type="checkbox" name="sure" value="1" required> {html.escape(confirm)}</label> '
        return (f'<form class="i" method="post" action="/api/admin/events"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="eid" value="{eid}">'
                f'<input type="hidden" name="action" value="{action}">{extra}<button class="{cls}">{label}</button></form> ')
    trs = []
    for e in db().execute('SELECT * FROM events ORDER BY created DESC LIMIT 50').fetchall():
        n = db().execute('SELECT COUNT(*) FROM event_members WHERE event_id=?', (e['id'],)).fetchone()[0]
        st = event_state(e); code = html.escape(e['code'])
        board = f'{PUBLIC_URL}/event/board/?code={code}'; join = f'{PUBLIC_URL}/event/join/?code={code}'
        btns = ''
        if st == 'waiting': btns += act(e['id'], 'start', 'start now')
        if st == 'live': btns += act(e['id'], 'extend', '+10 min') + act(e['id'], 'end', 'end now', 'd', confirm='yes, end it')
        btns += act(e['id'], 'delete', 'delete', 'd', confirm='yes, delete')
        sl = ', '.join(storylines_of(e)) or 'every mission'; pub = ' · <b class="ok">monthly (on the home page)</b>' if e['public'] else ''
        trs.append(f'''<tr><td><b>{html.escape(e["name"])}</b><br><span class="big">{code}</span></td><td class="note">{fmt_left(e)}<br>{e["minutes"]} min · {e["teams"] or "no"} teams · {n} players<br>{html.escape(sl)}{pub}</td>
<td class="note"><a href="{board}" target="_blank" rel="noopener">projector scoreboard</a><br><a href="{join}" target="_blank" rel="noopener">join page</a><br><a href="/api/admin/event?id={e["id"]}">players (hide a name)</a><br><a href="/api/admin/progress?event={e["id"]}">where players get stuck</a></td><td>{btns}</td></tr>''')
    body_html = (f'<div class="panel ok">{html.escape(note)}</div>' if note else '') + f'''<div class="panel"><p class="note">Create an event, then show players the code (or the join page link).
Players with accounts join with their account; anyone else picks a nickname for a quick-play account that is deleted a day after the event.
Every event has its own scoreboard: solves only count while the event is live. Hints still cost points (hint 1 -10%, hint 2 -25%, walkthrough -50%).</p>
<form method="post" action="/api/admin/events"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="action" value="create">
<p><label class="note">event name <input name="name" maxlength="60" placeholder="Youth cyber night" required></label></p>
<p><label class="note">length (minutes) <input name="minutes" type="number" min="5" max="600" value="90" required></label>
<label class="note">teams <select name="teams"><option value="0">no teams</option>{"".join(f'<option value="{i}">{i} teams</option>' for i in range(2, len(TEAM_NAMES) + 1))}</select></label></p>
<p><label class="note">missions that count <select name="storyline"><option value="">every mission</option>{"".join(f'<option>{html.escape(n)}</option>' for n in storyline_names())}</select></label></p>
<p><label class="note"><input type="checkbox" name="startnow" value="1"> start the timer now</label> <span class="note">(or start it later from the list)</span></p><button>create event</button></form></div>
<div class="panel"><table><tr><th>event / join code</th><th>status</th><th>links</th><th>actions</th></tr>{"".join(trs) or '<tr><td colspan=4 class="note">No events yet.</td></tr>'}</table>
<p class="note">Tip: after an event, also end all guest passes on the players page. Raise SIGNUPS_PER_HOUR in the server settings if many players make accounts from one network.</p></div>'''
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Events', body_html, right)

@app.post('/api/admin/events')
def admin_events_action():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    if not csrf_ok(s_): return page('Error', '<div class="panel no">Session check failed. Reload the page and try again.</div>'), 403
    from urllib.parse import quote
    a = request.form.get('action'); t = now()
    if a == 'create':
        name = re.sub(r'\s+', ' ', request.form.get('name', '')).strip()[:60] or 'Cyber range event'
        try: minutes = max(5, min(600, int(request.form.get('minutes', '90'))))
        except ValueError: minutes = 90
        try: teams = int(request.form.get('teams', '0'))
        except ValueError: teams = 0
        teams = teams if 2 <= teams <= len(TEAM_NAMES) else 0
        for _ in range(20):
            code = ''.join(secrets.choice(CODE_ALPHA) for _ in range(6))
            try:
                db().execute('INSERT INTO events (code, name, teams, minutes, created, tracks) VALUES (?, ?, ?, ?, ?, ?)',
                             (code, name, teams, minutes, t, tracks_for(request.form.get('storyline', '')))); break
            except sqlite3.IntegrityError: continue
        if request.form.get('startnow') == '1':
            db().execute('UPDATE events SET starts=?, ends=? WHERE code=?', (t, t + minutes * 60, code))
            db().execute('UPDATE users SET expires=? WHERE event_only=1 AND id IN (SELECT user_id FROM event_members WHERE event_id=(SELECT id FROM events WHERE code=?))', (t + minutes * 60 + 86400, code))
        return redirect('/api/admin/events?note=' + quote(f'Created {name}. Join code: {code}'))
    try: eid = int(request.form.get('eid', ''))
    except ValueError: return redirect('/api/admin/events')
    e = db().execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone()
    if not e: return redirect('/api/admin/events')
    st = event_state(e); note = 'Nothing changed.'
    if a == 'start' and st == 'waiting':
        db().execute('UPDATE events SET starts=?, ends=? WHERE id=?', (t, t + e['minutes'] * 60, eid)); note = f'{e["name"]} started.'
        db().execute('UPDATE users SET expires=? WHERE event_only=1 AND id IN (SELECT user_id FROM event_members WHERE event_id=?)', (t + e['minutes'] * 60 + 86400, eid))
    elif a == 'extend' and st == 'live':
        db().execute('UPDATE events SET ends=ends+600, minutes=minutes+10 WHERE id=?', (eid,)); note = f'Added 10 minutes to {e["name"]}.'
        db().execute('UPDATE users SET expires=expires+600 WHERE event_only=1 AND id IN (SELECT user_id FROM event_members WHERE event_id=?)', (eid,))
    elif a == 'end' and st == 'live':
        if request.form.get('sure') != '1': return redirect('/api/admin/events?note=' + quote('Tick the box to confirm.'))
        db().execute('UPDATE events SET ends=? WHERE id=?', (t, eid)); note = f'{e["name"]} ended. Quick-play players are deleted in a day.'
        db().execute('UPDATE users SET expires=? WHERE event_only=1 AND id IN (SELECT user_id FROM event_members WHERE event_id=?)', (t + 86400, eid))
    elif a == 'delete':
        if request.form.get('sure') != '1': return redirect('/api/admin/events?note=' + quote('Tick the box to confirm a delete.'))
        for r in db().execute('SELECT u.id FROM users u JOIN event_members m ON m.user_id=u.id WHERE m.event_id=? AND u.event_only=1', (eid,)).fetchall(): delete_user(r['id'])
        db().execute('DELETE FROM event_solves WHERE event_id=?', (eid,)); db().execute('DELETE FROM event_members WHERE event_id=?', (eid,))
        db().execute('DELETE FROM events WHERE id=?', (eid,)); note = f'Deleted {e["name"]} and its quick-play players.'
    _events_cache.clear()
    return redirect('/api/admin/events?note=' + quote(note))

# ---------------------------------------------------------------- admin: one event's players (hide a name from the projector)
@app.get('/api/admin/event')
def admin_event_players():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    try: e = db().execute('SELECT * FROM events WHERE id=?', (int(request.args.get('id', '')),)).fetchone()
    except ValueError: e = None
    if not e: return redirect('/api/admin/events')
    cs = html.escape(s_['csrf']); note = request.args.get('note', '')
    rows = db().execute('''SELECT u.id, u.username, u.event_only, u.hidden, u.admin_hidden, COALESCE(SUM(s.pts), 0) pts, COUNT(s.item) n
        FROM event_members m JOIN users u ON u.id=m.user_id LEFT JOIN event_solves s ON s.event_id=m.event_id AND s.user_id=m.user_id
        WHERE m.event_id=? GROUP BY u.id ORDER BY pts DESC, u.username''', (e['id'],)).fetchall()
    def act(uid, action, label, cls='g', extra=''):
        return (f'<form class="i" method="post" action="/api/admin/event"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="eid" value="{e["id"]}">'
                f'<input type="hidden" name="uid" value="{uid}"><input type="hidden" name="action" value="{action}">{extra}<button class="{cls}">{label}</button></form> ')
    trs = []
    for r in sorted(rows, key=lambda r: (not name_is_rude(r['username']), -r['pts'])):
        shown = not (r['admin_hidden'] or (r['hidden'] and not r['event_only']))
        trs.append(f'''<tr><td><b>{html.escape(r["username"])}</b>{'<br><span class="no">fails the name filter</span>' if name_is_rude(r["username"]) else ''}</td>
<td class="note">{"quick play" if r["event_only"] else "account"}</td><td>{r["pts"]} pts <span class="note">({r["n"]} solved)</span></td>
<td class="{"ok" if shown else "no"}">{"on the scoreboard" if shown else "hidden"}</td>
<td>{act(r["id"], "togglehide", "show again" if r["admin_hidden"] else "hide from scoreboard", "g" if r["admin_hidden"] else "d")}{act(r["id"], "rename", "rename", extra='<input name="newname" placeholder="new name" size="10">')}</td></tr>''')
    body_html = (f'<div class="panel ok">{html.escape(note)}</div>' if note else '') + f'''<div class="panel"><p class="note"><b>{html.escape(e["name"])}</b> ({html.escape(e["code"])}), {fmt_left(e)}, {len(rows)} players.
Hiding a name takes it off the projector scoreboard within a few seconds. The player keeps playing and keeps their points; their team still gets the points.
Names that fail the name filter are listed first. <a href="/api/admin/events">back to events</a></p>
<table><tr><th>player</th><th>kind</th><th>points</th><th>scoreboard</th><th>actions</th></tr>{"".join(trs) or '<tr><td colspan=5 class="note">Nobody has joined yet.</td></tr>'}</table></div>'''
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Event players', body_html, right)

@app.post('/api/admin/event')
def admin_event_players_action():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    if not csrf_ok(s_): return page('Error', '<div class="panel no">Session check failed. Reload the page and try again.</div>'), 403
    from urllib.parse import quote
    try: eid = int(request.form.get('eid', '')); uid = int(request.form.get('uid', ''))
    except ValueError: return redirect('/api/admin/events')
    u = db().execute('SELECT u.* FROM users u JOIN event_members m ON m.user_id=u.id WHERE m.event_id=? AND u.id=?', (eid, uid)).fetchone()
    if not u: return redirect(f'/api/admin/event?id={eid}')
    a = request.form.get('action'); note = 'Nothing changed.'
    if a == 'togglehide':
        db().execute('UPDATE users SET admin_hidden=1-admin_hidden WHERE id=?', (uid,))
        note = f'{"Showing" if u["admin_hidden"] else "Hid"} {u["username"]} {"on" if u["admin_hidden"] else "from"} the scoreboard.'
    elif a == 'rename':
        nn = request.form.get('newname', '').strip(); prob = username_problem(nn)
        if prob: note = f'Rename failed: {prob}'
        else:
            try: db().execute('UPDATE users SET username=?, uname=? WHERE id=?', (nn, nn.lower(), uid)); note = f'Renamed {u["username"]} to {nn}.'
            except sqlite3.IntegrityError: note = 'Rename failed: that name is taken.'
    _events_cache.clear(); _board['v'] = None
    return redirect(f'/api/admin/event?id={eid}&note=' + quote(note))

# ---------------------------------------------------------------- admin: class progress (totals only)
@app.get('/api/admin/progress')
def admin_progress():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    ch = challenges(); c = db()
    ev = None
    try: ev = c.execute('SELECT * FROM events WHERE id=?', (int(request.args.get('event', '')),)).fetchone()
    except ValueError: pass
    if ev:
        users_sql = 'SELECT user_id FROM event_members WHERE event_id=?'; uargs = (ev['id'],)
        solved = {r['item']: r['n'] for r in c.execute('SELECT item, COUNT(*) n FROM event_solves WHERE event_id=? AND kind=\'m\' GROUP BY item', (ev['id'],))}
        nusers = c.execute('SELECT COUNT(*) FROM event_members WHERE event_id=?', (ev['id'],)).fetchone()[0]
        scope = f'event <b>{html.escape(ev["name"])}</b> ({html.escape(ev["code"])}), {nusers} players'
    else:
        users_sql = 'SELECT id FROM users WHERE event_only=0'; uargs = ()
        solved = {r['item']: r['n'] for r in c.execute(f'SELECT item, COUNT(*) n FROM solves WHERE kind=\'m\' AND user_id IN ({users_sql}) GROUP BY item', uargs)}
        nusers = c.execute('SELECT COUNT(*) FROM users WHERE event_only=0').fetchone()[0]
        scope = f'all {nusers} account players'
    wrong = {r['item']: (r['w'], r['n']) for r in c.execute(f'SELECT item, SUM(wrong) w, COUNT(*) n FROM tries WHERE user_id IN ({users_sql}) GROUP BY item', uargs)}
    hints = {}
    for r in c.execute(f'SELECT item, level, COUNT(*) n FROM hint_uses WHERE user_id IN ({users_sql}) GROUP BY item, level', uargs):
        hints.setdefault(r['item'], {})[r['level']] = r['n']
    tried = {r['item']: r['n'] for r in c.execute(f'''SELECT item, COUNT(DISTINCT user_id) n FROM (SELECT user_id, item FROM tries UNION SELECT user_id, item FROM hint_uses
        UNION SELECT user_id, item FROM solves WHERE kind='m') WHERE user_id IN ({users_sql}) GROUP BY item''', uargs)}
    rows = []
    for cid, info in ch.items():
        t_ = tried.get(cid, 0)
        if not t_: continue
        sv = min(solved.get(cid, 0), t_); w, wn = wrong.get(cid, (0, 0)); h = hints.get(cid, {})
        st_ = _data['stations'].get(info['station'], {}).get('k', 'Weekly' if info['track'] == 'weekly' else '?')
        rows.append(dict(cid=cid, title=info['title'], station=st_, track=info['track'], level=info['level'], tried=t_, solved=sv, stuck=t_ - sv,
                         wrong=w, h1=h.get(1, 0), h2=h.get(2, 0), h3=h.get(3, 0)))
    def tr(r):
        pct = round(100 * r['solved'] / r['tried']) if r['tried'] else 0
        return (f'<tr><td>{html.escape(r["title"])}<br><span class="note">{html.escape(r["station"])} · {html.escape(r["track"])} · {r["level"]}</span></td>'
                f'<td>{r["solved"]}/{r["tried"]}<br><span class="bar" style="width:{pct * 0.8:.0f}px"></span> <span class="note">{pct}%</span></td>'
                f'<td><b class="{"no" if r["stuck"] else "ok"}">{r["stuck"]}</b></td><td class="note">{r["wrong"]}</td><td class="note">{r["h1"]} / {r["h2"]} / {r["h3"]}</td></tr>')
    head = '<tr><th>challenge</th><th>solved / tried</th><th>stuck</th><th>wrong answers</th><th>hint 1 / hint 2 / walkthrough</th></tr>'
    stuck = sorted([r for r in rows if r['stuck']], key=lambda r: (-r['stuck'], -r['wrong']))[:15]
    by = sorted(rows, key=lambda r: (r['station'], r['track'], r['level'], r['title']))
    evs = c.execute('SELECT id, name, code FROM events ORDER BY created DESC LIMIT 20').fetchall()
    pick = '<form method="get" action="/api/admin/progress"><select name="event"><option value="">all account players</option>' + ''.join(
        f'<option value="{e["id"]}"{" selected" if ev and ev["id"] == e["id"] else ""}>{html.escape(e["name"])} ({html.escape(e["code"])})</option>' for e in evs) + '</select> <button class="g">show</button></form>'
    body_html = f'''<div class="panel">{pick}<p class="note">Showing {scope}. Totals only: no player names. "Stuck" = players who tried a challenge (wrong answer or a hint) but haven't solved it.
Quick-play event players are counted in their event only.</p></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Where players are stuck</h2><table>{head}{"".join(map(tr, stuck)) or '<tr><td colspan=5 class="note">Nobody is stuck right now.</td></tr>'}</table></div>
<div class="panel"><details><summary style="cursor:pointer;color:#2ef2ff">every challenge someone tried ({len(by)})</summary><table>{head}{"".join(map(tr, by))}</table></details></div>'''
    cs = html.escape(s_['csrf'])
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Class progress', body_html, right)

# ---------------------------------------------------------------- Cloudflare Access in front of /api/admin
# Cloudflare Access asks for an emailed one-time code before /api/admin loads. The server checks Access's signed token too,
# so the admin pages stay closed even to requests that skip Cloudflare. Off when ACCESS_AUD is empty (tests, local dev).
ACCESS_AUD = os.environ.get('ACCESS_AUD', '').strip()
ACCESS_TEAM = os.environ.get('ACCESS_TEAM', 'cyberstartline.cloudflareaccess.com').strip()
ACCESS_EMAILS = {e.strip().lower() for e in os.environ.get('ACCESS_EMAILS', 'richins.b.michael@gmail.com').split(',') if e.strip()}
_jwks = {'t': 0, 'keys': {}}

def _b64u(x): return base64.urlsafe_b64decode(x + '=' * (-len(x) % 4))

def access_keys(force=False):
    if force or time.time() - _jwks['t'] > 3600 or not _jwks['keys']:
        import urllib.request
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
        with urllib.request.urlopen(f'https://{ACCESS_TEAM}/cdn-cgi/access/certs', timeout=10) as r: doc = json.load(r)
        keys = {}
        for k in doc.get('keys', []):
            if k.get('kty') == 'RSA':
                keys[k['kid']] = RSAPublicNumbers(int.from_bytes(_b64u(k['e']), 'big'), int.from_bytes(_b64u(k['n']), 'big')).public_key()
        _jwks.update(t=time.time(), keys=keys)
    return _jwks['keys']

def access_ok(tok):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    try:
        h64, p64, s64 = tok.split('.')
        head, claims = json.loads(_b64u(h64)), json.loads(_b64u(p64))
        if head.get('alg') != 'RS256': return False
        keys = access_keys()
        if head.get('kid') not in keys: keys = access_keys(force=True)
        keys[head['kid']].verify(_b64u(s64), f'{h64}.{p64}'.encode(), padding.PKCS1v15(), hashes.SHA256())
    except Exception:
        return False
    aud = claims.get('aud'); aud = aud if isinstance(aud, list) else [aud]
    return (ACCESS_AUD in aud and claims.get('iss') == f'https://{ACCESS_TEAM}' and claims.get('exp', 0) > time.time() - 30
            and str(claims.get('email', '')).lower() in ACCESS_EMAILS)

@app.before_request
def access_gate():
    if ACCESS_AUD and request.path.startswith('/api/admin'):
        tok = request.headers.get('Cf-Access-Jwt-Assertion', '')
        if not tok or not access_ok(tok):
            return ('Admin pages need the Cloudflare Access sign-in. Open https://cyberstartline.com/api/admin', 403, {'Content-Type': 'text/plain; charset=utf-8'})

# ---------------------------------------------------------------- account deletion (by the player)
@app.post('/api/me/delete')
def delete_me():
    u = current_user()
    if not u: return err('Not signed in.', 401)
    if not take([(f'del:{u["id"]}', 10, 3600)]): return err('Too many tries. Wait a while.', 429)
    if not u['event_only'] and not pw_ok(str(body().get('password', ''))[:256], u['salt'], u['pw']): return err('Wrong password.', 403)
    delete_user(u['id']); _board['v'] = None; _events_cache.clear()
    return clear_pass(jsonify(ok=True))

# ---------------------------------------------------------------- storylines (for events)
def storyline_names():
    challenges(); seen = []
    for t in _data['tracks']:
        if t['name'] not in seen and not t['name'].startswith('Capstone: '): seen.append(t['name'])   # capstones come with their storyline
    return seen

def tracks_for(storyline):
    challenges()
    return ','.join(t['id'] for t in _data['tracks'] if t['name'] in (storyline, 'Capstone: ' + storyline)) if storyline else ''   # the storyline plus its capstone

def storylines_of(e):
    challenges(); ids = set((e['tracks'] or '').split(','))
    out = []
    for t in _data['tracks']:
        if t['id'] in ids and t['name'] not in out and not t['name'].startswith('Capstone: '): out.append(t['name'])
    return out

# ---------------------------------------------------------------- monthly live events (server/monthly.json)
AZ = 7 * 3600          # Arizona: UTC-7 all year (no daylight saving)
MONTHLY_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'monthly.json')
_monthly = {'t': 0}

def az_time(t): return time.strftime('%a %b %d, %I:%M %p', time.gmtime(t - AZ)).replace(' 0', ' ') + ' Arizona time'

def sync_monthly(force=False):
    """Create any scheduled monthly event that doesn't exist yet. Each one starts and ends on its own at its planned time."""
    if not force and time.time() - _monthly['t'] < 60: return
    _monthly['t'] = time.time()
    try: plan = json.load(open(MONTHLY_JSON, encoding='utf-8'))
    except (OSError, ValueError): return
    for p in plan:
        try:
            key = str(p.get('key') or p['date']); hh, mm = map(int, str(p.get('time', '10:00')).split(':'))
            y, mo, d = map(int, str(p['date']).split('-'))
            start = calendar.timegm((y, mo, d, hh, mm, 0)) + AZ; minutes = int(p.get('minutes', 120))
        except (KeyError, ValueError, TypeError): continue
        if start + minutes * 60 < now(): continue
        name = str(p.get('name') or 'Monthly live event')[:60]; tr = tracks_for(str(p.get('storyline', '')))
        old = db().execute('SELECT tracks, starts FROM events WHERE sched=?', (key,)).fetchone()
        if old:                                             # already scheduled: follow a storyline change, but only before it starts
            if old['starts'] > now() and (old['tracks'] or '') != tr: db().execute('UPDATE events SET tracks=? WHERE sched=?', (tr, key))
            continue
        pub = 0 if p.get('public') is False else 1          # "public": false = a private run (rehearsal); not on the home page
        nost = 1 if p.get('stats') is False else 0         # "stats": false = a test run kept out of the missions report
        want = re.sub(r'[^A-Z0-9]', '', str(p.get('code', '')).upper())[:8]
        for _ in range(20):
            code = want if want and not db().execute('SELECT 1 FROM events WHERE code=?', (want,)).fetchone() else ''.join(secrets.choice(CODE_ALPHA) for _ in range(6))
            try:
                db().execute('INSERT INTO events (code, name, teams, minutes, created, starts, ends, tracks, public, sched, nostats) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                             (code, name, int(p.get('teams', 0) or 0), minutes, now(), start, start + minutes * 60, tr, pub, key, nost)); break
            except sqlite3.IntegrityError: continue

@app.get('/api/event/next')
def event_next():
    """The next (or current) public monthly event, for the home page and the About page. No sign-in needed."""
    sync_monthly()
    e = db().execute('SELECT * FROM events WHERE public=1 AND closed=0 AND ends>? ORDER BY starts LIMIT 1', (now(),)).fetchone()
    if not e: return jsonify(ok=True, event=None)
    return jsonify(ok=True, event=dict(code=e['code'], name=e['name'], state=event_state(e), starts=e['starts'], ends=e['ends'],
                                       when=az_time(e['starts']), storylines=storylines_of(e), now=now(), cal=calendar_links(e, cal_lang())))

def cal_lang(): return 'es' if request.args.get('lang') == 'es' else 'en'

def calendar_text(e, lang):
    """(title, details, address) of a public event for someone's calendar. No player data."""
    url = f'{PUBLIC_URL}/event/join/?code={e["code"]}'; story = ', '.join(storylines_of(e))
    if lang == 'es': lines = ['Evento gratis en línea.', story and f'Historia: {story}', f'Código para unirte: {e["code"]}', f'Únete aquí: {url}']
    else: lines = ['Free online event.', story and f'Storyline: {story}', f'Join code: {e["code"]}', f'Join here: {url}']
    return f'Cyber Start Line: {e["name"]}', '\n'.join(x for x in lines if x), url

def cal_stamp(t): return time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(t))

def calendar_links(e, lang):
    """Links for the "add to calendar" buttons: a calendar file (Apple, Outlook, most others) and Google Calendar."""
    from urllib.parse import urlencode
    title, details, url = calendar_text(e, lang)
    return dict(ics=f'/api/event/calendar.ics?code={e["code"]}' + ('&lang=es' if lang == 'es' else ''),
                google='https://calendar.google.com/calendar/render?' + urlencode(dict(action='TEMPLATE', text=title, dates=f'{cal_stamp(e["starts"])}/{cal_stamp(e["ends"])}', details=details, location=url)))

def ics_line(name, value, esc=True):
    """One iCalendar line (RFC 5545): special characters escaped, folded so no line is over 75 bytes."""
    if esc: value = value.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\r', '').replace('\n', '\\n')
    out, cur = [], ''
    for ch in f'{name}:{value}':
        if len((cur + ch).encode()) > 74: out.append(cur); cur = ' '
        cur += ch
    return '\r\n'.join(out + [cur]) + '\r\n'

@app.get('/api/event/calendar.ics')
def event_calendar():
    """A public event as a calendar file. Private events are not served, so a code can't be checked here."""
    code = re.sub(r'[^A-Z0-9]', '', str(request.args.get('code') or '').upper())[:12]
    e = db().execute('SELECT * FROM events WHERE code=? AND public=1 AND closed=0 AND ends>?', (code, now())).fetchone()
    if not e: return err("That event isn't on the calendar.", 404)
    title, details, url = calendar_text(e, cal_lang())
    body_ = ''.join([ics_line('BEGIN', 'VCALENDAR'), ics_line('VERSION', '2.0'), ics_line('PRODID', '-//Cyber Start Line//Events//EN'), ics_line('METHOD', 'PUBLISH'), ics_line('BEGIN', 'VEVENT'),
        ics_line('UID', f'{e["code"]}@cyberstartline.com'), ics_line('DTSTAMP', cal_stamp(now())), ics_line('DTSTART', cal_stamp(e['starts'])), ics_line('DTEND', cal_stamp(e['ends'])),
        ics_line('SUMMARY', title), ics_line('DESCRIPTION', details), ics_line('LOCATION', url), ics_line('URL', url, False), ics_line('END', 'VEVENT'), ics_line('END', 'VCALENDAR')])
    return app.response_class(body_, content_type='text/calendar; charset=utf-8', headers={'Content-Disposition': 'inline; filename="cyber-start-line-event.ics"'})

# ---------------------------------------------------------------- classes (teachers and clubs)
CLASS_MAX = 5

def find_class(code):
    code = re.sub(r'[^A-Z0-9]', '', str(code or '').upper())[:12]
    return db().execute('SELECT * FROM classes WHERE code=? AND closed=0', (code,)).fetchone() if code else None

@app.get('/api/class/info')
def class_info():
    if not take([(f'clinfo:{client_ip()}', 60, 600)]): return err('Too many tries. Wait a few minutes.', 429)
    c = find_class(request.args.get('code'))
    return jsonify(ok=True, name=c['name'], code=c['code']) if c else err("There's no class with that code. Check it with your teacher.", 404)

@app.post('/api/class/join')
def class_join():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if u['event_only']: return err('Quick-play event players can\'t join a class. Make an account first.', 403)
    if not take([(f'cljoin:{u["id"]}', 20, 600)]): return err('Too many tries. Wait a few minutes.', 429)
    c = find_class(body().get('code'))
    if not c: return err("There's no class with that code. Check it with your teacher.", 404)
    n = db().execute('SELECT COUNT(*) FROM class_members WHERE user_id=?', (u['id'],)).fetchone()[0]
    if n >= CLASS_MAX: return err(f'You can be in up to {CLASS_MAX} classes. Leave one first.', 409)
    db().execute('INSERT OR IGNORE INTO class_members (class_id, user_id, joined) VALUES (?, ?, ?)', (c['id'], u['id'], now()))
    return jsonify(me_json(u))

@app.post('/api/class/leave')
def class_leave():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    code = re.sub(r'[^A-Z0-9]', '', str(body().get('code', '')).upper())[:12]
    db().execute('DELETE FROM class_members WHERE user_id=? AND class_id=(SELECT id FROM classes WHERE code=?)', (u['id'], code))
    return jsonify(me_json(u))

@app.post('/api/class/view')
def class_view():
    """Teacher view: each student's username and totals. The private teacher link carries the key (in the part after #)."""
    if not take([(f'clview:{client_ip()}', 60, 600)]): return err('Too many tries. Wait a few minutes.', 429)
    key = str(body().get('key', ''))[:100]
    c = db().execute('SELECT * FROM classes WHERE view_h=? AND closed=0', (sha(key),)).fetchone() if key else None
    if not c: return err('This teacher link is not valid. Ask the site admin for a new one.', 404)
    ch = challenges(); st = {}
    for cid, info in ch.items():
        if info['track'] != 'weekly': st.setdefault(info['station'], set()).add(cid)
    out = []
    for r in db().execute('SELECT u.id, u.username, u.last_login, m.joined FROM class_members m JOIN users u ON u.id=m.user_id WHERE m.class_id=?', (c['id'],)):
        done = {x['item'] for x in db().execute("SELECT item FROM solves WHERE user_id=? AND kind='m'", (r['id'],))}
        pts, n = score(r['id'])
        hints = db().execute('SELECT COUNT(*) FROM hint_uses WHERE user_id=?', (r['id'],)).fetchone()[0]
        out.append(dict(username=r['username'], points=pts, missions=len(done & set(ch)), hints=hints,
                        careers=sum(1 for s in st.values() if done & s), certificates=sum(1 for s in st.values() if s and s <= done),
                        last=time.strftime('%Y-%m-%d', time.gmtime(r['last_login'])) if r['last_login'] else None,
                        joined=time.strftime('%Y-%m-%d', time.gmtime(r['joined']))))
    out.sort(key=lambda x: (-x['points'], x['username'].lower()))
    return jsonify(ok=True, name=c['name'], code=c['code'], students=out, missions_total=sum(len(s) for s in st.values()), careers_total=len(st))

@app.get('/api/admin/classes')
def admin_classes():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    cs = html.escape(s_['csrf']); note = request.args.get('note', '')
    def act(cid, action, label, cls='g', confirm=''):
        extra = f'<label class="note"><input type="checkbox" name="sure" value="1" required> {html.escape(confirm)}</label> ' if confirm else ''
        return (f'<form class="i" method="post" action="/api/admin/classes"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="cid" value="{cid}">'
                f'<input type="hidden" name="action" value="{action}">{extra}<button class="{cls}">{label}</button></form> ')
    trs = []
    for c in db().execute('SELECT * FROM classes WHERE closed=0 ORDER BY created DESC').fetchall():
        n = db().execute('SELECT COUNT(*) FROM class_members WHERE class_id=?', (c['id'],)).fetchone()[0]
        trs.append(f'<tr><td><b>{html.escape(c["name"])}</b><br><span class="big">{html.escape(c["code"])}</span></td><td class="note">{n} students<br>made {time.strftime("%Y-%m-%d", time.gmtime(c["created"]))}</td>'
                   f'<td>{act(c["id"], "newlink", "new teacher link")}{act(c["id"], "delete", "delete class", "d", "yes, delete (students keep their accounts)")}</td></tr>')
    body_html = (f'<div class="panel ok">{html.escape(note)}</div>' if note else '') + f'''<div class="panel"><p class="note">A class lasts until you delete it (a semester, a club year).
Students join with the class code on their account page (they need an account, not quick play). The teacher gets a private link that shows each student's
username, missions solved, points, careers tried and certificates. Nothing else: no answers, no passwords. The teacher link is shown only once; make a new one if it's lost
(the old one stops working).</p>
<form method="post" action="/api/admin/classes"><input type="hidden" name="csrf" value="{cs}"><input type="hidden" name="action" value="create">
<label class="note">class name <input name="name" maxlength="60" placeholder="Desert Vista cyber club" required></label> <button>create class</button></form></div>
<div class="panel"><table><tr><th>class / code</th><th>students</th><th>actions</th></tr>{"".join(trs) or '<tr><td colspan=3 class="note">No classes yet.</td></tr>'}</table></div>'''
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Classes', body_html, right)

def teacher_link_panel(c, key):
    link = f'{PUBLIC_URL}/teacher/#{key}'
    return (f'<div class="panel ok"><p>Class <b>{html.escape(c["name"])}</b>. Students join with code <span class="big">{html.escape(c["code"])}</span></p>'
            f'<p>Private teacher link (shown only this once; copy it now):</p><p><code style="font-size:15px;word-break:break-all">{html.escape(link)}</code></p>'
            f'<p class="note">Students add the code on their account page: {html.escape(PUBLIC_URL)}/account/</p><a href="/api/admin/classes">back to classes</a></div>')

@app.post('/api/admin/classes')
def admin_classes_action():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    if not csrf_ok(s_): return page('Error', '<div class="panel no">Session check failed. Reload the page and try again.</div>'), 403
    from urllib.parse import quote
    a = request.form.get('action')
    if a == 'create':
        name = re.sub(r'\s+', ' ', request.form.get('name', '')).strip()[:60] or 'Class'
        key = secrets.token_urlsafe(24)
        for _ in range(20):
            code = ''.join(secrets.choice(CODE_ALPHA) for _ in range(6))
            try: db().execute('INSERT INTO classes (code, name, view_h, created) VALUES (?, ?, ?, ?)', (code, name, sha(key), now())); break
            except sqlite3.IntegrityError: continue
        return page('Class created', teacher_link_panel(find_class(code), key))
    try: cid = int(request.form.get('cid', ''))
    except ValueError: return redirect('/api/admin/classes')
    c = db().execute('SELECT * FROM classes WHERE id=?', (cid,)).fetchone()
    if not c: return redirect('/api/admin/classes')
    if a == 'newlink':
        key = secrets.token_urlsafe(24); db().execute('UPDATE classes SET view_h=? WHERE id=?', (sha(key), cid))
        return page('New teacher link', teacher_link_panel(c, key))
    if a == 'delete':
        if request.form.get('sure') != '1': return redirect('/api/admin/classes?note=' + quote('Tick the box to confirm a delete.'))
        db().execute('DELETE FROM class_members WHERE class_id=?', (cid,)); db().execute('DELETE FROM classes WHERE id=?', (cid,))
        return redirect('/api/admin/classes?note=' + quote(f'Deleted {c["name"]}.'))
    return redirect('/api/admin/classes')

# ---------------------------------------------------------------- certificates anyone can check
def cert_code():
    return 'CSL-' + ''.join(secrets.choice(CODE_ALPHA) for _ in range(4)) + '-' + ''.join(secrets.choice(CODE_ALPHA) for _ in range(4))

@app.post('/api/cert/issue')
def cert_issue():
    """A player who has solved every mission of a career gets a certificate code (the same one every time)."""
    u = current_user()
    if not u: return err('Sign in with an account to get a certificate code.', 401)
    if u['event_only']: return err('Quick-play event players can\'t get certificate codes. Make an account to keep your progress.', 403)
    if not take([(f'cert:{u["id"]}', 60, 600)]): return err('Slow down a little.', 429)
    try: st = int(body().get('station'))
    except (TypeError, ValueError): return err('Unknown career.', 404)
    ch = challenges(); need = {cid for cid, i in ch.items() if i['station'] == st and i['track'] != 'weekly'}
    if not need: return err('Unknown career.', 404)
    old = db().execute('SELECT code FROM certs WHERE user_id=? AND station=?', (u['id'], st)).fetchone()
    if old: return jsonify(ok=True, code=old['code'])
    done = {r['item'] for r in db().execute("SELECT item FROM solves WHERE user_id=? AND kind='m'", (u['id'],))}
    left = len(need - done)
    if left: return err(f'Solve the last {left} mission{"s" if left != 1 else ""} of this career first.', 409)
    with _lock:
        for _ in range(20):
            code = cert_code()
            try: db().execute('INSERT INTO certs (code, user_id, station, issued, missions) VALUES (?, ?, ?, ?, ?)', (code, u['id'], st, now(), len(need))); break
            except sqlite3.IntegrityError:
                old = db().execute('SELECT code FROM certs WHERE user_id=? AND station=?', (u['id'], st)).fetchone()
                if old: return jsonify(ok=True, code=old['code'])
    return jsonify(ok=True, code=code)

@app.get('/api/cert/verify')
def cert_verify():
    """Public check of a certificate code (for a school, club or employer). Shows the username, career and date only."""
    if not take([(f'verify:{client_ip()}', 60, 600)]): return err('Too many checks. Wait a few minutes.', 429)
    raw = re.sub(r'[^A-Z0-9]', '', str(request.args.get('code', '')).upper())
    if raw.startswith('CSL'): raw = raw[3:]
    code = f'CSL-{raw[:4]}-{raw[4:8]}' if len(raw) == 8 else ''
    r = db().execute('SELECT c.*, u.username FROM certs c JOIN users u ON u.id=c.user_id WHERE c.code=?', (code,)).fetchone() if code else None
    if not r: return jsonify(ok=True, valid=False)
    challenges(); s = _data['stations'].get(r['station'], {})
    return jsonify(ok=True, valid=True, code=r['code'], username=r['username'], station=r['station'], career=s.get('career', ''), field=s.get('k', ''),
                   missions=r['missions'], issued=time.strftime('%Y-%m-%d', time.gmtime(r['issued'])))


# ---------------------------------------------------------------- site traffic (first-party, no cookies, no IPs, no accounts)
# Each browser tab gets a random visit id (sessionStorage); the page sends {v, p, f, lang, kind} as it loads.
# Stored: daily page counts, daily page-to-page moves, and each visit's ordered list of pages with its day only (no times).
# Nothing links a visit to an account or an IP address. Browsers with Do Not Track / Global Privacy Control send nothing.
PV_PATH = re.compile(r'^/[a-z0-9/_\-.]{0,100}(#[a-z0-9\-]{1,40})?$')
VISIT_MAX = 60

def clean_path(p):
    p = str(p or '')[:140].lower()
    p = re.sub(r'index\.html(?=$|#)', '', p)
    return p if PV_PATH.fullmatch(p) else None

@app.post('/api/v')
def page_view():
    if not take([(f'pv:{client_ip()}', 600, 3600)]): return ('', 204)
    b = body(); vid = str(b.get('v', ''))
    if not re.fullmatch(r'[a-z0-9]{16}', vid): return ('', 204)
    p = clean_path(b.get('p')); f = clean_path(b.get('f')) if b.get('f') else None
    if not p: return ('', 204)
    day = time.strftime('%Y-%m-%d', time.gmtime()); lang = 'es' if b.get('lang') == 'es' else 'en'
    kind = b.get('kind') if b.get('kind') in ('account', 'guest', 'none') else 'none'
    c = db()
    c.execute('INSERT INTO pv_daily (day, path, views) VALUES (?, ?, 1) ON CONFLICT(day, path) DO UPDATE SET views=views+1', (day, p))
    r = c.execute('SELECT steps, n FROM visits WHERE vid=?', (vid,)).fetchone()
    if r is None:
        c.execute('INSERT OR IGNORE INTO visits (vid, day, steps, n, lang, kind) VALUES (?, ?, ?, 1, ?, ?)', (vid, day, p, lang, kind))
    elif r['n'] < VISIT_MAX:
        last = r['steps'].rsplit(' ', 1)[-1]
        if last != p:
            c.execute("UPDATE visits SET steps=steps || ' ' || ?, n=n+1, kind=CASE WHEN ?='account' THEN 'account' ELSE kind END WHERE vid=?", (p, kind, vid))
            c.execute('INSERT INTO pv_moves (day, src, dst, n) VALUES (?, ?, ?, 1) ON CONFLICT(day, src, dst) DO UPDATE SET n=n+1', (day, last, p))
    return ('', 204)

@app.get('/api/admin/traffic')
def admin_traffic():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    try: days = max(1, min(3650, int(request.args.get('days', '30'))))
    except ValueError: days = 30
    since = time.strftime('%Y-%m-%d', time.gmtime(now() - (days - 1) * 86400)); c = db()
    daily = c.execute('SELECT day, SUM(views) v FROM pv_daily WHERE day>=? GROUP BY day ORDER BY day', (since,)).fetchall()
    vdaily = {r['day']: r['n'] for r in c.execute('SELECT day, COUNT(*) n FROM visits WHERE day>=? GROUP BY day', (since,))}
    pages = c.execute('SELECT path, SUM(views) v FROM pv_daily WHERE day>=? GROUP BY path ORDER BY v DESC LIMIT 40', (since,)).fetchall()
    moves = c.execute('SELECT src, dst, SUM(n) n FROM pv_moves WHERE day>=? GROUP BY src, dst ORDER BY n DESC LIMIT 40', (since,)).fetchall()
    vis = c.execute('SELECT steps, n, lang, kind FROM visits WHERE day>=?', (since,)).fetchall()
    entry, exit_, kinds, langs, lengths = {}, {}, {}, {}, []
    for v in vis:
        st = v['steps'].split(' '); entry[st[0]] = entry.get(st[0], 0) + 1; exit_[st[-1]] = exit_.get(st[-1], 0) + 1
        kinds[v['kind']] = kinds.get(v['kind'], 0) + 1; langs[v['lang']] = langs.get(v['lang'], 0) + 1; lengths.append(v['n'])
    views_by = {r['path']: r['v'] for r in pages}
    recent = c.execute('SELECT day, steps, kind, lang FROM visits WHERE day>=? AND n>1 ORDER BY rowid DESC LIMIT 25', (since,)).fetchall()
    E_ = html.escape; tot_v = sum(r['v'] for r in daily); nvis = len(vis)
    def bars(rows, key, val, maxv=None, fmt=lambda r: ''):
        mx = maxv or max([r[val] for r in rows] + [1])
        return ''.join(f'<tr><td>{E_(str(r[key]))}</td><td><span class="bar" style="width:{max(2, 260 * r[val] / mx):.0f}px"></span> {r[val]}{fmt(r)}</td></tr>' for r in rows)
    def top(d, n=15): return [dict(k=k, v=v) for k, v in sorted(d.items(), key=lambda x: -x[1])[:n]]
    pick = ' · '.join(f'<a href="/api/admin/traffic?days={d}">{"all time" if d == 3650 else f"{d} days"}</a>' for d in (1, 7, 30, 90, 365, 3650))
    med = sorted(lengths)[len(lengths) // 2] if lengths else 0
    one = sum(1 for x in lengths if x == 1)
    body_html = f'''<div class="panel"><p class="note">{pick}</p><p>Last {"all time" if days == 3650 else f"{days} days"}: <b>{tot_v}</b> page views in <b>{nvis}</b> visits.
Median visit: {med} pages. One-page visits: {round(100 * one / nvis) if nvis else 0}%.
Visitors: {", ".join(f"{E_(k)} {v}" for k, v in sorted(kinds.items())) or "-"}. Language: {", ".join(f"{E_(k)} {v}" for k, v in sorted(langs.items())) or "-"}.</p>
<p class="note">Counted on this server only: no cookies, no IP addresses, no accounts. A visit is one browser tab. Browsers that ask not to be tracked aren't counted.
"account" / "guest" / "none" = signed in, playing as a guest, or not signed in (yet) during the visit.</p></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Page views per day</h2><table>{"".join(f'<tr><td>{E_(r["day"])}</td><td><span class="bar" style="width:{max(2, 260 * r["v"] / max([x["v"] for x in daily] + [1])):.0f}px"></span> {r["v"]} <span class="note">({vdaily.get(r["day"], 0)} visits)</span></td></tr>' for r in daily) or '<tr><td class="note">No visits yet.</td></tr>'}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Top pages</h2><table>{bars([dict(k=r["path"], v=r["v"]) for r in pages], "k", "v")}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Where visits start</h2><table>{bars(top(entry), "k", "v")}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Where visits end</h2><p class="note">Share = visits that ended here out of all views of the page.</p><table>{bars(top(exit_), "k", "v", fmt=lambda r: f' <span class="note">({round(100 * r["v"] / max(1, views_by.get(r["k"], r["v"])))}% of its views)</span>')}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Most common moves (page &rarr; next page)</h2><table>{"".join(f'<tr><td>{E_(r["src"])} &rarr; {E_(r["dst"])}</td><td><span class="bar" style="width:{max(2, 260 * r["n"] / max([x["n"] for x in moves] + [1])):.0f}px"></span> {r["n"]}</td></tr>' for r in moves)}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Recent visit paths</h2><table>{"".join(f'<tr><td class="note">{E_(r["day"])}<br>{E_(r["kind"])} · {E_(r["lang"] or "")}</td><td>{" &rarr; ".join(E_(x) for x in r["steps"].split(" "))}</td></tr>' for r in recent) or '<tr><td class="note">No multi-page visits yet.</td></tr>'}</table></div>'''
    cs = html.escape(s_['csrf'])
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Site traffic', body_html, right)

# ---------------------------------------------------------------- admin: missions report (where players get stuck, from the lasting counters)
@app.get('/api/admin/missions')
def admin_missions():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    try: months = max(1, min(60, int(request.args.get('months', '3'))))
    except ValueError: months = 3
    t = time.gmtime(); y, m = t.tm_year, t.tm_mon
    yy, mm = y, m - months + 1
    while mm < 1: mm += 12; yy -= 1
    since = f'{yy}-{mm:02d}'
    ch = challenges(); c = db()
    agg = {}
    for r in c.execute('SELECT item, SUM(tried) tried, SUM(solved) solved, SUM(wrong) wrong, SUM(h1) h1, SUM(h2) h2, SUM(h3) h3 FROM mstats WHERE month>=? GROUP BY item', (since,)):
        if r['item'] in ch and r['tried']: agg[r['item']] = dict(r)
    tagg = {r['track']: dict(r) for r in c.execute('SELECT track, SUM(started) started, SUM(finished) finished FROM tstats WHERE month>=? GROUP BY track', (since,))}
    fb = {}
    for r in c.execute('SELECT item, SUM("easy") easy, SUM("right") ok, SUM("hard") hard, SUM("confusing") conf FROM mfeedback WHERE month>=? GROUP BY item', (since,)):
        if r['item'] in ch: fb[r['item']] = dict(r); fb[r['item']]['n'] = r['easy'] + r['ok'] + r['hard'] + r['conf']
    names = {t_['id']: t_ for t_ in _data['tracks']}
    def said(cid):
        f = fb.get(cid)
        return f'{f["easy"]} / {f["ok"]} / {f["hard"]} / {f["conf"]}' if f else '-'
    def flag(a):
        if a['tried'] < 5: return '<span class="note">too few players to judge</span>'
        rate = a['solved'] / a['tried']; hint = a['h1'] / a['tried']
        if rate < 0.4: return '<b class="no">looks too hard</b>'
        if rate >= 0.95 and hint < 0.1: return '<b class="ok">maybe too easy</b>'
        if a['h3'] / a['tried'] > 0.5: return '<b class="no">most players need the walkthrough</b>'
        return ''
    def mrow(cid, a):
        info = ch[cid]; pct = round(100 * a['solved'] / a['tried']); st_ = _data['stations'].get(info['station'], {}).get('k', 'Weekly' if info['track'] == 'weekly' else '?')
        return (f'<tr><td>{html.escape(info["title"])}<br><span class="note">{html.escape(st_)} · {html.escape(names.get(info["track"], {}).get("name", info["track"]))} · {info["level"]}</span></td>'
                f'<td>{a["solved"]}/{a["tried"]}<br><span class="bar" style="width:{pct * 0.8:.0f}px"></span> <span class="note">{pct}%</span></td>'
                f'<td class="note">{a["wrong"]}</td><td class="note">{a["h1"]} / {a["h2"]} / {a["h3"]}</td><td class="note">{said(cid)}</td><td>{flag(a)}</td></tr>')
    head = '<tr><th>mission</th><th>solved / tried</th><th>wrong answers</th><th>hint 1 / hint 2 / walkthrough</th><th>players said: too easy / just right / too hard / confusing</th><th>note</th></tr>'
    hard = sorted(agg.items(), key=lambda kv: (kv[1]['solved'] / kv[1]['tried'], -kv[1]['tried']))
    hard = [kv for kv in hard if kv[1]['tried'] >= 3 and kv[1]['solved'] < kv[1]['tried']][:12]
    # storylines: per career track, started vs finished, and the mission where most players stop
    groups = {}
    for tid, t_ in names.items():
        ta = tagg.get(tid)
        if not ta or not ta['started']: continue
        stop = None; worst = -1
        for cid in t_['ids']:
            a = agg.get(cid)
            if a and a['tried'] - a['solved'] > worst: worst = a['tried'] - a['solved']; stop = cid
        groups.setdefault(t_['name'], []).append((t_, ta, stop, worst))
    srows = ''
    for gname in sorted(groups):
        for t_, ta, stop, worst in sorted(groups[gname], key=lambda x: x[0]['station']):
            pct = round(100 * ta['finished'] / ta['started']) if ta['started'] else 0
            st_ = _data['stations'].get(t_['station'], {}).get('k', '?')
            srows += (f'<tr><td><b>{html.escape(gname)}</b><br><span class="note">{html.escape(st_)}</span></td><td>{ta["started"]}</td><td>{ta["finished"]} <span class="note">({pct}%)</span></td>'
                      f'<td class="note">{html.escape(ch[stop]["title"]) + f" ({worst} stopped)" if stop and worst > 0 else "-"}</td></tr>')
    top = sorted(fb.items(), key=lambda kv: (-(kv[1]['conf'] + kv[1]['hard']), -kv[1]['n']))[:25]
    frows = ''.join(f'<tr><td>{html.escape(ch[k]["title"])}<br><span class="note">{html.escape(names.get(ch[k]["track"], {}).get("name", ch[k]["track"]))} · {ch[k]["level"]} · {html.escape(k)}</span></td><td>{f["easy"]}</td><td>{f["ok"]}</td><td>{f["hard"]}</td><td>{f["conf"]}</td></tr>' for k, f in top)
    pick = ''.join(f'<option value="{n}"{" selected" if n == months else ""}>last {n} months</option>' for n in (1, 3, 6, 12, 60))
    body_html = f'''<div class="panel"><form method="get" action="/api/admin/missions"><select name="months">{pick}</select> <button class="g">show</button></form>
<p class="note">Counts only, from {since} on: no player names, and nothing that links back to a player. Every player is counted, including quick-play event players, and the
counts stay after their accounts are deleted. "Tried" = players who answered, opened a hint or solved. Judge a mission only once 5 or more players have tried it.
For one event or the account players' current progress, use <a href="/api/admin/progress">class progress</a>.</p></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Hardest missions</h2><table>{head}{"".join(mrow(k, a) for k, a in hard) or '<tr><td colspan=6 class="note">No data yet.</td></tr>'}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">What players said</h2><p class="note">From the "How was this?" buttons. Anonymous: only these totals are kept. Sorted by the most "confusing" and "too hard" answers.</p>
<table><tr><th>mission</th><th>too easy</th><th>just right</th><th>too hard</th><th>confusing</th></tr>{frows or '<tr><td colspan=5 class="note">No answers yet.</td></tr>'}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Storylines: who starts and who finishes</h2>
<table><tr><th>storyline / career</th><th>started</th><th>finished every mission</th><th>where most players stop</th></tr>{srows or '<tr><td colspan=4 class="note">No data yet.</td></tr>'}</table></div>
<div class="panel"><details><summary style="cursor:pointer;color:#2ef2ff">every mission someone tried ({len(agg)})</summary><table>{head}{"".join(mrow(k, agg[k]) for k in sorted(agg, key=lambda k: (ch[k]['station'], ch[k]['track'], ch[k]['level'])))}</table></details></div>'''
    cs = html.escape(s_['csrf'])
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Missions report', body_html, right)

# ---------------------------------------------------------------- spaced review (accounts; guests keep theirs in the browser)
@app.get('/api/review')
def review_list():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if u['event_only']: return err('Reviews and badges need a full account.', 403)
    t = now()
    rows = db().execute('SELECT career, stage, due FROM reviews WHERE user_id=? ORDER BY due', (u['id'],)).fetchall()
    return jsonify(ok=True, now=t, items=[dict(career=r['career'], stage=r['stage'], due=r['due'], ready=r['stage'] < len(REVIEW_DAYS) and r['due'] <= t,
                                               done=r['stage'] >= len(REVIEW_DAYS)) for r in rows])

@app.post('/api/review/start')
def review_start_api():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if u['event_only']: return err('Reviews and badges need a full account.', 403)
    career = str(body().get('career', ''))
    if career not in CAREER_OF.values(): return err('Unknown career.', 404)
    review_start(u['id'], career)
    return jsonify(ok=True)

@app.post('/api/review/done')
def review_done():
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if u['event_only']: return err('Reviews and badges need a full account.', 403)
    b = body(); career = str(b.get('career', ''))
    try: right, of = int(b.get('right', 0)), int(b.get('of', 0))
    except (TypeError, ValueError): return err('Bad score.')
    r = db().execute('SELECT stage, due FROM reviews WHERE user_id=? AND career=?', (u['id'], career)).fetchone()
    if not r: return err('No review for that career yet.', 404)
    if r['stage'] >= len(REVIEW_DAYS) or r['due'] > now(): return err('That review is not due yet.', 409)
    if of <= 0 or right < 0 or right > of: return err('Bad score.')
    if right * 3 >= of * 2:                                   # 2 of 3 or better: move on to the next, longer gap
        st = r['stage'] + 1
        due = now() + (REVIEW_DAYS[st] * 86400 if st < len(REVIEW_DAYS) else 0)
    else:                                                      # try again tomorrow
        st, due = r['stage'], now() + 86400
    db().execute('UPDATE reviews SET stage=?, due=? WHERE user_id=? AND career=?', (st, due, u['id'], career))
    return jsonify(ok=True, stage=st, due=due, done=st >= len(REVIEW_DAYS))

@app.post('/api/badge/claim')
def badge_claim():
    """The browser claims the Foundations badge once all eight foundations checks are finished (practice, so trusted)."""
    u = current_user()
    if not u: return err('Sign in first.', 401)
    if u['event_only']: return err('Reviews and badges need a full account.', 403)
    if body().get('badge') != 'found': return err('Unknown badge.', 404)
    have = [x for x in (u['badges'] or '').split(',') if x]
    if 'found' not in have: have.append('found'); db().execute('UPDATE users SET badges=? WHERE id=?', (','.join(have), u['id']))
    return jsonify(ok=True)

# ---------------------------------------------------------------- post-event survey (anonymous: no account, no IP stored)
SURVEY_LEARNED = ['codes', 'phishing', 'malware', 'ai', 'osint', 'web', 'logs', 'games', 'careers', 'other']
SURVEY_BACK = ['yes', 'maybe', 'no']
_SCRUB = [(re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), '[removed]'), (re.compile(r'(\+?\d[\d\s().-]{6,}\d)'), '[removed]'),
          (re.compile(r'https?://\S+|www\.\S+', re.I), '[link removed]')]

@app.post('/api/survey')
def survey_submit():
    if not (pass_ok(request.cookies.get(PASS_COOKIE)) or current_user()): return err('Sign in first.', 401)
    if not take([(f'survey:{client_ip()}', 60, 3600)]): return err('Thanks! We already have a lot of answers from here.', 429)
    b = body()
    learned = [x for x in (b.get('learned') or []) if x in SURVEY_LEARNED][:10] if isinstance(b.get('learned'), list) else []
    back = str(b.get('back', ''))
    if back not in SURVEY_BACK: return err('Pick an answer for "Would you come back?"')
    note = re.sub(r'\s+', ' ', str(b.get('note', ''))).strip()[:200]
    for rx, rep in _SCRUB: note = rx.sub(rep, note)
    e = find_event(b.get('event'))
    db().execute('INSERT INTO survey (day, event, learned, back, note) VALUES (?, ?, ?, ?, ?)',
                 (time.strftime('%Y-%m-%d', time.gmtime()), e['code'] if e else None, ','.join(learned), back, note or None))
    return jsonify(ok=True)

FEEDBACK = ('easy', 'right', 'hard', 'confusing')

@app.post('/api/feedback')
def feedback():
    """"How was this?" on a mission: adds one to a monthly total. Nothing about who tapped is stored."""
    u = current_user()
    if not (u or pass_ok(request.cookies.get(PASS_COOKIE))): return err('Sign in first.', 401)
    b = body(); cid, v = str(b.get('id', '')), str(b.get('v', ''))
    if cid not in challenges() or v not in FEEDBACK: return err('Unknown answer.')
    if not take([(f'fb:{client_ip()}', 300, 3600)]): return err('Too many answers from here. Try again later.', 429)
    if u and not stats_on(u['id']): return jsonify(ok=True)
    db().execute(f'INSERT INTO mfeedback (month, item, "{v}") VALUES (?, ?, 1) ON CONFLICT(month, item) DO UPDATE SET "{v}"="{v}"+1', (time.strftime('%Y-%m', time.gmtime()), cid))
    return jsonify(ok=True)

@app.get('/api/admin/survey')
def admin_survey():
    s_ = admin_session()
    if not s_: return redirect('/api/admin/login')
    c = db(); code = re.sub(r'[^A-Z0-9]', '', request.args.get('event', '').upper())[:12]
    where, args = ('WHERE event=?', (code,)) if code else ('', ())
    rows = c.execute(f'SELECT * FROM survey {where} ORDER BY id DESC', args).fetchall()
    n = len(rows)
    labels = dict(codes='codes and ciphers', phishing='spotting phishing and scams', malware='how malware works', ai='AI safety', osint='finding clues online (OSINT)',
                  web='website security', logs='reading logs and evidence', games='game security', careers='cyber careers', other='something else')
    cnt = {k: 0 for k in SURVEY_LEARNED}; back = {k: 0 for k in SURVEY_BACK}
    for r in rows:
        for x in (r['learned'] or '').split(','):
            if x in cnt: cnt[x] += 1
        back[r['back']] = back.get(r['back'], 0) + 1
    def bar(k, v): pct = round(100 * v / n) if n else 0; return f'<tr><td>{html.escape(k)}</td><td>{v} <span class="bar" style="width:{pct * 2:.0f}px"></span> <span class="note">{pct}%</span></td></tr>'
    evs = [r['event'] for r in c.execute('SELECT DISTINCT event FROM survey WHERE event IS NOT NULL ORDER BY event')]
    evname = {r['code']: r['name'] for r in c.execute('SELECT code, name FROM events')}
    pick = '<form method="get" action="/api/admin/survey"><select name="event"><option value="">all answers</option>' + ''.join(
        f'<option value="{html.escape(e)}"{" selected" if e == code else ""}>{html.escape(evname.get(e, e))} ({html.escape(e)})</option>' for e in evs) + '</select> <button class="g">show</button></form>'
    notes = ''.join(f'<tr><td class="note">{r["day"]}</td><td>{html.escape(r["note"])}</td></tr>' for r in rows if r['note'])
    flagged = sum(1 for r in rows if r['note'] and name_is_rude(r['note']))
    body_html = f'''<div class="panel">{pick}<p class="note">{n} answers. The survey is anonymous: it isn't linked to an account and no IP address is stored.
Emails, phone numbers and links are removed from comments before they're saved.</p></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Would you come back?</h2><table>{"".join(bar(k, v) for k, v in back.items())}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">What did you learn?</h2><table>{"".join(bar(labels[k], v) for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]))}</table></div>
<div class="panel"><h2 style="margin:0 0 8px;font:700 20px sans-serif">Comments</h2>{f'<p class="note no">{flagged} comment(s) contain words the name filter blocks.</p>' if flagged else ''}
<table>{notes or '<tr><td class="note">No comments yet.</td></tr>'}</table></div>'''
    cs = html.escape(s_['csrf'])
    right = f'<form class="i" method="post" action="/api/admin/logout"><input type="hidden" name="csrf" value="{cs}"><button class="g">sign out</button></form>'
    return page('Survey answers', body_html, right)

init()

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(os.environ.get('PORT', '8000')))
