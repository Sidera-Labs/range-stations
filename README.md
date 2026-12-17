# Operation Mesquite Springs: cyber range stations

Fictional, self-contained challenge files for a youth cyber range night (ages 12-18).
Everything here (the water company, people, IPs and hacker groups) is made up.

- `hub/`: landing page linking to every station, plus downloads for Stations 2-4
- `station1/`: the Mesquite Springs Water Co. practice website (Red Team station)
- `plant/`: the AquaControl water plant control-screen simulator (ICS/OT station)

Deployed on a Hostinger VPS with Docker Manager: a fetch container clones this repo
(and the CyberChef web app) into a volume served by nginx behind Traefik.
Answer keys are not in this repo.

## Security (Dec 2026)

- **Sign-in gate:** every page and station site needs a range pass (an account sign-in or the
  "play as guest" button on `/account/`). Traefik asks `/api/gate` (forwardAuth) before serving anything.
- **Web servers:** nginx runs as an unprivileged user on a read-only file system, GET/HEAD only,
  no dot-files, no version banner (`deploy/nginx/*.conf`).
- **Script allow-lists:** each page carries a `<meta>` Content-Security-Policy that lets only its own
  inline scripts run (by hash). After changing any page, run `python3 deploy/gen_csp.py`
  (check: `python3 deploy/gen_csp.py --check`). It's in the page because the server's shared Traefik
  header rule replaces CSP headers sent by the range.
- **Practice websites** for the missions are served from their own address (`sites.`), so a
  deliberately weak page can never reach a player's sign-in.
- **API:** scrypt password hashes, proof-of-work sign-up, attempt limits per network and per account,
  hash-pinned dependencies (`server/requirements.txt`), no scripts on admin pages.
