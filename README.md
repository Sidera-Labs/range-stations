# Operation Mesquite Springs: cyber range stations

Fictional, self-contained challenge files for a youth cyber range night (ages 12-18).
Everything here (the water company, people, IPs and hacker groups) is made up.

- `hub/`: landing page linking to every station, plus downloads for Stations 2-4
- `station1/`: the Mesquite Springs Water Co. practice website (Red Team station)
- `plant/`: the AquaControl water plant control-screen simulator (ICS/OT station)

Deployed on a Hostinger VPS with Docker Manager: a fetch container clones this repo
(and the CyberChef web app) into a volume served by nginx behind Traefik.
Answer keys are not in this repo.
