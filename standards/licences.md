# Licences

Our modules are **LGPL-3**, the same as Odoo Community, unless they depend on an AGPL-3
module: then they are **AGPL-3** (see below). The texts are `LICENSE`/`COPYING` (LGPL-3)
and `LICENSE-AGPL-3`.

## Allowed dependencies and reused code

| Licence                                             | Depend on it                | Copy code from it                                     |
| --------------------------------------------------- | --------------------------- | ----------------------------------------------------- |
| LGPL-3 (Odoo Community, some OCA)                   | yes                         | yes; keep the headers                                 |
| AGPL-3 (most OCA)                                   | yes, as a module dependency | only if the module becomes AGPL-3, and the PR says so |
| MIT, BSD-2/3, Apache-2.0, ISC, 0BSD, PSF            | yes                         | yes; keep the notice in `NOTICE`                      |
| MPL-2.0                                             | yes                         | not without the maintainer's OK                       |
| GPL-2.0-only                                        | no                          | no                                                    |
| Proprietary, OEEL-1, "source available", no licence | no                          | no                                                    |

A dependency not in this table needs a PR to this file first.

**A module that depends on an AGPL-3 module, directly or through its dependency chain,
is itself AGPL-3** (in `__manifest__.py` and the file headers). CI runs
`manifestoo check-licenses`, which fails an LGPL-3 module with an AGPL-3 dependency.
Most OCA modules are AGPL-3. Check the licence of each dependency before choosing the
module's licence (learned on PR #102, 2026-11-30).

## Assets

Every icon, image, font or sample file is either our own work or comes from its original
source under a licence above. Each one gets a row in `ATTRIBUTION.md` (path, source with
version, licence, and how it was made) in the same PR that adds it.
