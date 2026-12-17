# Calendar connection notice on the HQ home page

Released 2026-12-17 01:33 Europe/Belgrade after explicit owner authorization.
Source: `2e240784`; web image: `sha256:2703a62f9e248bc1690bf3e05b005aa1bcd6aad52de4a69749e08e4d6b75ecc4`.

Four files were overlaid on the previously running web image: `connect_reminder.py`,
`home_page.py`, `texts_home.py`, `templates/overview/index.html`.
The effective runtime is the existing production base plus these files;
the remaining changes on branch `GarroV/calendar-deadline-1216` were not deployed.
No schema, environment, bot, walk, MCP or storage change.

The notice appears above home filters for HQ developers, admins and superadmins
without a calendar grant, or with `invalid_grant`/`secret_unreadable`.
A working grant removes it. Unknown DB state and transient Google errors do not
claim missing access. Partners and other roles are excluded.

Validation:17 targeted cases and164 translations/map/documentation cases;
Ruff and Mypy2; CFT on isolated MUSPELHEIM1440RU/390EN (screenshots in the private
calendar-deadline-1216 workbench). Production checks:healthy web, external login200,
4 source hashes, unchanged environment and all five peer container IDs.
No unfinished inspections were present immediately before activation.
An initial urllib-only Cloudflare403 caused rollback; the existing external edge
returned200 with curl, which was used for the repeated activation check.

Operational evidence and overrides on Contabo:
`/home/garva/.local/state/decimus/prepared/calendar-home-20261217/`:
`baseline.json`, `prepared.json`, `activated.json`, `images.override.json`,
`rollback.override.json`, `activation-compose.log`.
Use the recorded compose stack plus the rollback override to restore the base image;
respect the normal production authorization/window and recheck that no peer release
has superseded this runtime before rollback.

Personal Calendar consent was separately verified by refresh and read HTTP200.
There were no recent inspection candidates for that account; creation of an actual
deadline event remains unverified and is not claimed by this release.
