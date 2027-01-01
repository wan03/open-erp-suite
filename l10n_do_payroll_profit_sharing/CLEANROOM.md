# Clean-room record: l10n_do_payroll_profit_sharing

- Spec: specs/l10n_do_payroll_filings.md @ 8bb25084dfe9986bcf184a7800a21d32b3770bf4
  (survey H10), as assigned by issues #332 (step F1: the skeleton) and #349 (steps F6,
  F7 and F8); the spec's open questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll_filings.md @
  d7412e3e125bc73229a4042188ea050c9a4b02b9 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: a0e0b41e-7b57-4603-86ba-6eea65ddca9a, 2027-01-01 (issue #313)
- Implementation session(s): 03a9303f-ce1b-4388-ab80-99878f430e69, 2027-01-01 (issue
  #332: F1, the skeleton); de0b049a-50a9-4f7f-8791-8274275ac67f, 2027-01-01 (issue #349:
  F6 the profit sharing run, F7 payments through the payroll, F8 the BO file)
- Test fixtures: `tests/files/B5_BO_042027.txt` is the example file of the spec's
  Appendix B.5, written byte for byte from it (CR LF, windows-1252) and checked against
  the SHA-256 value the spec gives. All people, companies and numbers in the tests are
  made up.
- Reused code: none copied. The module builds on this repository's `l10n_do_payroll`
  (AGPL-3), OCA `payroll` 19.0 (LGPL-3) and Odoo Community 19.0 (LGPL-3).
- Licence: AGPL-3, because `l10n_do_payroll` is AGPL-3 (spec R1 and Q6).
- Encountered forbidden material: none
