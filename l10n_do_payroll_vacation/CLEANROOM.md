# Clean-room record: l10n_do_payroll_vacation

- Spec: specs/l10n_do_payroll_statutory_pay.md @
  a5a1b42a595832365973cd5f7e7daeb654b94f4e: steps V1 (R50-R53, R60, R61; tests D1,
  D7-D9) and V2 (R54-R59, R62; tests D2-D6), with decisions D18, D19 and D20 of Appendix
  A and the messages V-W1 to V-W4 and V-I1, as assigned by issue #344. The spec's open
  questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll_statutory_pay.md @
  5e8e67c0d7ecfae6cec96c8dd25a3bfdad91292e (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 644a9bb7-26d8-47af-ac9b-d9db23cf2bd2, 2027-01-01 (issue #312)
- Implementation session(s): 1f2b10b2-f774-4a3d-856f-2c765f2c1bcf, 2027-01-01 (issue
  #344); e9b9e8ac-9105-4627-af27-63ccd58bf13e, 2027-01-01 (issue #351: the vacation
  payout after T (R62), the account of `DO_VAC_NOD` (R83) and, for this module, step F1
  (R90-R92), from the spec @ 9a133ca420b008e6ea27765644c82e30d4b1f2d4)
- Reused code: none copied. The module inherits this repository's `l10n_do_payroll`
  (AGPL-3), OCA `payroll` 19.0 (LGPL-3) and Odoo Community 19.0 `hr_holidays` (LGPL-3).
  The vacation plan spreadsheet uses `xlsxwriter`, already required by Odoo Community.
- Licence: AGPL-3, as the spec says, because the module depends on the AGPL-3
  `l10n_do_payroll`.
- Encountered forbidden material: none
