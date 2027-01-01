# Clean-room record: l10n_do_payroll_overtime

- Spec: specs/l10n_do_payroll_statutory_pay.md @
  a5a1b42a595832365973cd5f7e7daeb654b94f4e: section C (R40-R48), R6, R10 to R13 for the
  overtime module, decisions D14-D17 of Appendix A, the overtime items of Appendix B and
  the texts of Appendix C, as assigned by issue #336 (steps O1 and O2), with acceptance
  tests C1-C13 and browser tour F2; then the same spec as changed on branch
  fleet/impl-347 (issue #347): R39, R40, R44, R47, R49, decision D26, tests C14-C19 and
  tour F4. The spec's open questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll_statutory_pay.md @
  5e8e67c0d7ecfae6cec96c8dd25a3bfdad91292e (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 644a9bb7-26d8-47af-ac9b-d9db23cf2bd2, 2027-01-01 (issue #312)
- Implementation session(s): 1ccc8ebd-b879-47f6-a71a-ff21634a7af8, 2027-01-01 (issue
  #336: O1 and O2), and acb5389e-ae64-4b75-b0b7-9b17b354f4f1, 2027-01-01 (issue #347:
  step O3, R39, R40, R44, R47, R49 and D26; this session also wrote the changes to the
  spec that the issue asked for, in its sections C, F, the acceptance tests C14 to C19
  and F4, Appendices A and C, and R42 of `specs/l10n_do_payroll.md`, from the issue, the
  spec itself and Odoo Community's source only, without reading any source of
  `specs/_sources/`; D26's options use only articles the spec already cited);
  e9b9e8ac-9105-4627-af27-63ccd58bf13e, 2027-01-01 (issue #351: for this module, step F1
  (R90-R92; tests A8, F2), from the spec @ 9a133ca420b008e6ea27765644c82e30d4b1f2d4)
- Reused code: none copied. The module extends this repository's `l10n_do_payroll`
  (AGPL-3: its payslip computation, figure and decision lookups, checks and test
  fixtures; the loader of R39's figures follows its `_l10n_do_load_figures`), OCA
  `payroll` 19.0 (LGPL-3) and Odoo Community 19.0 `hr_attendance` and `resource`
  (LGPL-3), read from their installed sources.
- Licence: AGPL-3, because it depends on `l10n_do_payroll` (AGPL-3).
- Encountered forbidden material: none
