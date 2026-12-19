# Clean-room record: currency_rate_update_bcrd

- Spec: specs/currency_rate_update_bcrd.md @ f6823257e32ff3c68114d03d9d2b772de884a9c7
  (R1-R60, acceptance tests 1-17; spec issue #83, PR #115)
- Spec sources: specs/\_sources/currency_rate_update_bcrd.md @
  f6823257e32ff3c68114d03d9d2b772de884a9c7 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: fedafafc-c145-4abc-96dc-4a146137f0cc, 2026-11-30
- Implementation session(s): 8a98d9ca-813f-41b7-9fd6-167391850858, 2026-11-30 (issue
  #144)
- Reused code: none. The module extends OCA's `currency_rate_update` 19.0.1.0.1.12
  (AGPL-3, installed from PyPI as `odoo-addon-currency_rate_update`) by model and view
  inheritance, as OCA's own ECB provider does; no code was copied from it. It reads
  workbooks with `openpyxl` and downloads with `requests` (both Odoo Community
  requirements).
- Licence: AGPL-3, because `currency_rate_update` is AGPL-3 (`standards/licences.md`).
- Data: no BCRD workbook, rate or sample is shipped. Test workbooks are generated at
  test time with fictional values (`tests/common.py`).
- Encountered forbidden material: none
