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

## Learning site features (Dec 2026)

- **Event mode** (admin dashboard → events): create an event with a name, a length and 0-8 teams and get a
  6-character join code. Players open `/event/join/` (open without a range pass) and join with their account,
  or pick a nickname for a quick-play account that is deleted a day after the event. Every event has its own
  scoreboard (`/event/board/?code=CODE`, made for a projector) and only counts solves while it is live.
  The admin can start, add 10 minutes, end or delete an event.
- **Hints cost points:** hint 1 -10%, hint 2 -25%, walkthrough -50% of that challenge's points (only before
  it's solved). Walkthroughs are still always available.
- **Class progress** (admin → class progress): where players are stuck, per event or overall. Totals only.
- **Recovery codes:** shown once at sign-up (and after each use) instead of email password resets.
  The admin can still reset a password.
- **Weekly challenge** (`/weekly/`, 150 points), **skill map** (`/map/`), **certificates** (`/certificate/`;
  the name is typed at print time and never stored), **toolbox** (`/tools/`, `/terminal/`).
- **Spanish:** the home page, lessons, career quiz, map, certificates, weekly challenge, missions
  (`hub/missions/data/tracks_es.js`), sign-in and event pages. Missions answers and practice sites stay English.
- **Backups:** the `backup` service copies the accounts database every night into the `apibackup` volume and
  keeps 14 copies. **Uptime:** `.github/workflows/uptime.yml` checks the site every 15 minutes; a failed run
  emails the repository owner.

## Domain: cyberstartline.com (behind Cloudflare)

Live at https://cyberstartline.com since Dec 2026. Cloudflare proxies every name; the API reads the visitor's address from
`CF-Connecting-IP` only when the request comes from a Cloudflare edge address. Old `*.2-24-65-48.sslip.io` links
forwarded to the new domain until 2 Jan 2027. `deploy/docker-compose.yml` is kept under the 8 KB Docker Manager limit, so its notes live in
`deploy/docker-compose.annotated.yml` (keep both in step).

The career quiz lives at https://quiz.cyberstartline.com (Docker Manager project `cyber-quiz`, routed by the small
`quiz-route` project, which also forwards the old `cyberquiz.2-24-65-48.sslip.io` address).

**Cloudflare-only origin (since 2 Jan 2027):** the range server's Hostinger firewall group `srv1638560-web-ssh`
allows ports 80 and 443 only from Cloudflare's IPv4 ranges (`deploy/cloudflare-ips-v4.txt`); SSH and ping stay open.
The old sslip addresses no longer work and a direct connection to 2.24.65.48 times out (checked from a GitHub runner).
To undo: set 80 and 443 back to source "any" in that group and sync. The uptime workflow
compares that file with Cloudflare's published list and fails if they drift: update the firewall rules and the file together.

## Public pages, classes, certificates, monthly events, traffic (Dec 2026)

- **Public pages (no sign-in):** `/about/`, `/privacy/`, `/security/` (bug reports + Bug hunter badge), `/verify/` (certificate codes),
  `/standards/` (NICE work roles + CSTA standards per career), `/teacher/` (a teacher's private class view; the key is after `#`),
  `/.well-known/security.txt`. Routed past the sign-in gate by the small `range-public` Docker Manager project (`deploy/public-route-compose.yml`).
- **Classes:** admin > classes makes a class code and a private teacher link (shown once; "new teacher link" replaces it).
  Students add the code on their account page. The teacher sees usernames and totals only.
- **Certificates:** a signed-in player who solves every mission of a career gets a code (`CSL-XXXX-XXXX`) on the printed certificate;
  anyone can check it at `/verify/`.
- **Accounts:** players can delete their own account (account page); deletion removes scores, classes and certificate codes.
- **Monthly live events:** `server/monthly.json` (date, time in Arizona time, minutes, storyline). The API creates each event
  when it comes up; it starts and ends on its own, and only that storyline's missions count. Home and About show the next one.
- **Operation Haboob:** second storyline for stations 6, 7, 9, 16, 19 (`scripts/missions/haboob.py`, Spanish in `haboob_es.py`).
- **Site traffic:** `acct.js` sends a cookieless page view to `/api/v` (random per-tab id, page, previous page, day, language,
  signed in / guest / none; no IP, no account; Do Not Track and GPC respected). Admin > traffic shows top pages, entry and exit
  pages, page-to-page moves and recent visit paths. Kept indefinitely (not linked to anyone).
- **Off-server backups:** `deploy/offsite-compose.yml` (Docker Manager project `range-offsite`) encrypts each nightly backup
  (AES-256, passphrase kept by the owner) and uploads it to the private R2 bucket `cyberstartline-backups`, which deletes copies
  after 30 days. Its key (Cloudflare token "range-offsite backups") only reaches files in that bucket. Restore: download a
  `.enc` file in the Cloudflare dashboard (R2 > cyberstartline-backups), then
  `openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in range-....db.enc -out range.db` and enter the passphrase.

## Event safety, mission report, survey, lesson packs (Dec 2026)
- **Name filter**: usernames and quick-play nicknames are checked against a word list, with number/symbol swaps (5h1t), repeated letters (fuuu) and short words as whole words only. A few ordinary words are allowed (peacock, Sussex). Lists are `BAD`, `ALLOW` and `SHORT` in `server/app.py`.
- **Hide a name during an event**: admin > events > "players (hide a name)" (`/api/admin/event?id=N`). Hiding takes the name off the projector within a few seconds; the player keeps playing. Names that fail the filter are listed first and flagged on the players page too.
- **Missions report** (`/api/admin/missions`): per-mission tried / solved / wrong / hints and per-career started / finished, kept as plain counts (`mstats`, `tstats`) that survive account deletion. Flags missions that look too hard or too easy.
- **Survey** (`/survey/`, behind the sign-in gate): two questions after an event, offered on the missions page and on the scoreboard when time is up. Stored without an account or IP; emails, phone numbers and links are removed from comments. Results: `/api/admin/survey`.
- **Lesson packs**: printable 45-minute plans per storyline at `/standards/plans/<storyline>/` (public), built by `site_public.py` from `plans_data.py`. No answers on them.

## Deploying a change

Push to GitHub, then run **Update** (not Restart) on the `range-stations` project in Hostinger's Docker Manager. Update
downloads the files first and starts the web servers after, so changes to `deploy/nginx/*.conf` take effect too; a plain
Restart reloads the servers while the files are still downloading, so they keep their old settings. Pages and scripts are
sent with `Cache-Control: no-cache`, so browsers pick up changes on the next visit.

## Moving to another domain

1. DNS: `@`, `www`, `station1`, `plant`, `cyberchef`, `sites`, `quiz` → the VPS.
2. `deploy/docker-compose.yml`: change every Traefik `Host(...)` rule; set the API's `PUBLIC_URL`,
   `COOKIE_DOMAIN` (the bare domain) and `GATE_HOSTS` (e.g. `(www\.|station1\.|plant\.|cyberchef\.|sites\.)?cyberstartline\.com`).
3. Change the CyberChef address in the mission generators (`cyberchef` in tracks.js) and the home page.
4. Set the GitHub repository variable `RANGE_URL` for the uptime check.
The missions page, account page and nginx forwarders work out the other addresses from the current domain.
