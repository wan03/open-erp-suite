# Clean-room record: l10n_do_payroll_termination

- Spec: specs/l10n_do_payroll_statutory_pay.md @
  a5a1b42a595832365973cd5f7e7daeb654b94f4e: step T1 (R70, R71, R72, R77, R79, and the
  work certificate of R81; tests E12, E15 and the certificate part of E16, with the
  access of R90 and test A8, the Spanish texts of R91 and Appendix C, and the part of
  tour F3 up to the confirmation), as assigned by issue #345. Then @
  9a133ca420b008e6ea27765644c82e30d4b1f2d4: step T2 (R73-R76, R78, R80-R82; tests
  E1-E11, E13, E14, E16) and, for this module, step F1 (R83, R90-R92; tests A8, E17,
  F3), as assigned by issue #351. The spec's open questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll_statutory_pay.md @
  5e8e67c0d7ecfae6cec96c8dd25a3bfdad91292e (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 644a9bb7-26d8-47af-ac9b-d9db23cf2bd2, 2027-01-01 (issue #312)
- Implementation session(s): 1a549bd9-50b5-4186-83cc-b0719cb38cc5, 2027-01-01 (issue
  #345: step T1); e9b9e8ac-9105-4627-af27-63ccd58bf13e, 2027-01-01 (issue #351: steps T2
  and F1)
- Reused code: none copied. The module inherits this repository's `l10n_do_payroll`,
  `l10n_do_payroll_christmas` and `l10n_do_payroll_vacation` (AGPL-3), OCA `payroll` and
  `payroll_account` 19.0 (LGPL-3) and Odoo Community 19.0 (`mail`, `hr_holidays`,
  `account`, `web`; LGPL-3), and its tests use those modules' test fixtures.
- Licence: AGPL-3, because it depends on `l10n_do_payroll` (AGPL-3), as the spec says.
- Encountered forbidden material: none
