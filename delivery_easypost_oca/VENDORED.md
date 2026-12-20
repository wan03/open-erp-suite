# Vendored from an open OCA pull request (not yet ported here)

- Source: OCA/delivery-carrier PR #1256, "[19.0][MIG] delivery_easypost_oca: Migration
  to 19.0", branch
  kalpeshgajera-uncannycs/delivery-carrier@19.0-mig-delivery_easypost_oca, commit
  `18944b559acb7973595772382abcbcd3881ee81b` (fetched 2026-11-30).
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim, marked `"installable": False`, then ported in place by issue
  #89 (survey P11): installable on 19.0, and four calls fixed for `easypost` 7.15.0 (see
  `CLEANROOM.md` and the git history of this folder).
- External Python dependency: `easypost==7.15.0`. Tests must mock EasyPost's API (no
  network).
