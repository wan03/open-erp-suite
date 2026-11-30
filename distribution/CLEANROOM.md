# Clean-room record: distribution

- Spec: specs/distribution.md @ 4a26634a10aa5abf2438dadd601b4f4737379d05; the profile
  contents and checks R1-R5 and R9-R14 of specs/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af
- Spec sources: specs/\_sources/distribution.md @
  4a26634a10aa5abf2438dadd601b4f4737379d05 and specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 05c659cf-3615-4f64-abf6-4a9117a3404d (distribution), 2026-11-30;
  479fa475-c49d-4a6d-80b8-d79a7e902e7f (oca-replacements survey), 2026-11-30
- Implementation session(s): e4079a86-a336-4152-8613-c77feb61baef, 2026-11-30
- Reused code: none copied. `distribution/Dockerfile` uses the runtime package list, the
  wkhtmltopdf 0.12.6.1-3 jammy build with its sha1 values and the PostgreSQL apt key
  fingerprint that the spec (R31) took from Odoo's official 19.0 Dockerfile
  (odoo/docker, LGPL-3); the official Dockerfile itself was not read by this session.
  `suitectl` calls Odoo Community 19.0 (LGPL-3) only through its command line
  (`db init`, `db load`, `module install`, `shell`, `neutralize`, `server`) and its
  `/web/health` and `/websocket/health` routes, read in the Community source of the CI
  image (`odoo/cli/db.py`, `odoo/cli/module.py`, `odoo/cli/shell.py`,
  `odoo/service/db.py`, `addons/web/controllers/home.py`,
  `addons/bus/controllers/websocket.py`). It runs `click-odoo-update` from
  click-odoo-contrib 1.24 (LGPL-3), whose options and log line were read in its released
  wheel.
- OCA material: the released `odoo-addon-*` wheels of the catalogue, downloaded from
  PyPI on 2026-11-30, were read for each addon's licence, repository and dependencies
  (catalogue, R20) and scanned by `scripts/check-profiles` (oca-replacements R12, R13).
  No OCA code is copied into this repository.
- Encountered forbidden material: none
