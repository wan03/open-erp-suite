# Licences

Our modules are **LGPL-3**, the same as Odoo Community.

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

## Assets

Every icon, image, font or sample file is either our own work or comes from its original
source under a licence above. Each one gets a row in `ATTRIBUTION.md` (path, source with
version, licence, and how it was made) in the same PR that adds it.
