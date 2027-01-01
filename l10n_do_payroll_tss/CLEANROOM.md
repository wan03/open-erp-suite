# Clean-room record: l10n_do_payroll_tss

- Spec: specs/l10n_do_payroll_filings.md @ 8bb25084dfe9986bcf184a7800a21d32b3770bf4
  (survey H4), as assigned by issue #332 (steps F1, F2, F3 and F5); the spec's open
  questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll_filings.md @
  d7412e3e125bc73229a4042188ea050c9a4b02b9 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: a0e0b41e-7b57-4603-86ba-6eea65ddca9a, 2027-01-01 (issue #313)
- Implementation session(s): 03a9303f-ce1b-4388-ab80-99878f430e69, 2027-01-01 (issue
  #332: F1 the skeleton, F2 filed documents and the file writer, F3 AM and AR, F5 RT);
  411bf493-705e-444b-811d-d3f4c7fbb1e6, 2027-01-01 (issue #350: F4 NV)
- Test fixtures: `tests/files/B1_AM_032026.txt`, `B2_AM_032026.txt`, `B3_NV_042026.txt`
  and `B4_RT_032026.txt` are the example files of the spec's Appendix B, written byte
  for byte from it (CR LF, windows-1252) and checked against the SHA-256 values the spec
  gives. All people, companies and numbers in the tests are made up.
- Reused code: none copied. The module builds on this repository's `l10n_do_payroll`
  (AGPL-3), OCA `payroll` 19.0 (LGPL-3) and Odoo Community 19.0 (LGPL-3).
- Licence: AGPL-3, because `l10n_do_payroll` is AGPL-3 (spec R1 and Q6).
- Encountered forbidden material: none
