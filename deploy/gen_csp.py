"""Lock every page down to its own scripts.

Writes a <meta http-equiv="Content-Security-Policy"> into each page's <head> that allows only the exact
inline scripts on that page (by hash) plus script files from the same site, and no inline event handlers.
It lives in the page (not an nginx header) because the server's shared Traefik header rule replaces any
Content-Security-Policy header the range sends; browsers enforce both policies together.

Run after changing or rebuilding any page:   python3 deploy/gen_csp.py
Only one folder:                            python3 deploy/gen_csp.py hub/terminal
Check that every page is current:           python3 deploy/gen_csp.py --check
A page that runs WebAssembly (the in-browser Linux) opts in with <meta name="csp-wasm" content="1">.
"""
import base64, hashlib, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIRS = [ROOT / 'hub', ROOT / 'station1', ROOT / 'plant']
SKIP = ('hub/missions/files/',)                     # data files, served as downloads
SCRIPT = re.compile(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', re.S | re.I)
META = re.compile(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n?', re.I)
HEAD = re.compile(r'(<head[^>]*>)', re.I)

WASM = re.compile(r'<meta name="csp-wasm" content="1">', re.I)

def build(html):
    clean = META.sub('', html)
    extra = " 'wasm-unsafe-eval'" if WASM.search(clean) else ''
    hashes = sorted({"'sha256-" + base64.b64encode(hashlib.sha256(b.encode('utf-8')).digest()).decode() + "'" for b in SCRIPT.findall(clean)})
    meta = ('<meta http-equiv="Content-Security-Policy" content="script-src ' + ' '.join(["'self'"] + hashes) + extra +
            "; script-src-attr 'none'; object-src 'none'; base-uri 'self'\">")
    m = re.search(r'<meta charset[^>]*>', clean, re.I) or HEAD.search(clean)
    if not m: return None
    return clean[:m.end()] + meta + clean[m.end():]

only = [a.strip('/') + '/' for a in sys.argv[1:] if not a.startswith('--')]
stale, n = [], 0
for d in DIRS:
    for f in sorted(d.rglob('*.html')):
        rel = f.relative_to(ROOT).as_posix()
        if rel.startswith(SKIP): continue
        if only and not any(rel.startswith(o) or rel + '/' == o for o in only): continue
        old = f.read_text(encoding='utf-8'); new = build(old)
        if new is None: stale.append(rel + ' (no <head>)'); continue
        n += 1
        if new != old:
            if '--check' in sys.argv: stale.append(rel)
            else: f.write_text(new, encoding='utf-8')
if stale: sys.exit('pages need python3 deploy/gen_csp.py: ' + ', '.join(stale))
print(f'{n} pages locked to their own scripts')
