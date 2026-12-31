# Clean-room record: l10n_do_payroll

- Spec: specs/l10n_do_payroll.md @ 267fe3a8ad6d2d0473c9fc95c5363f1432b5ea28: items I1 to
  I4 (sections A to E and the parts of F, G and I those items name, Appendices A, B and
  D), as assigned by issue #253; items I5 to I7 (sections G and H, R69-R81 of section I,
  decisions D1-D4 and D10), as assigned by issue #282; each with its acceptance tests.
  The spec's open questions take their defaults.
- Spec sources: specs/\_sources/l10n_do_payroll.md @
  267fe3a8ad6d2d0473c9fc95c5363f1432b5ea28 (not read by the implementation sessions, as
  `standards/role-impl.md` requires)
- Spec session: 576bf6c0-7a7e-4f6d-983b-ea32d323cb31, 2026-12-31 (issue #240)
- Implementation session(s): an earlier session of issue #253 that stopped before
  recording its id (I1 and I2, commits dcce0ea to 74ad00b), and
  6d351494-7a4a-472f-bed5-e17e408c7c86, 2026-12-31 (issue #253: review of I1 and I2, I3,
  I4, Spanish texts and tours), and fe269619-4dd2-4866-b880-08bbad2c2be6, 2026-12-31
  (issue #282: I5, I6 and I7)
- Reused code: none copied. The module inherits OCA `payroll` and `payroll_account` 19.0
  (LGPL-3, read from their released wheels), this repository's `base_time_parameter`,
  `payroll_rule_time_parameter` and `payroll_worked_days_fix` (LGPL-3), and Odoo
  Community 19.0 (LGPL-3). Cédula check digits use `python-stdnum` (LGPL-2.1+), already
  required by Odoo Community.
- Licence: AGPL-3, as issue #253 asks (the spec said LGPL-3; the issue overrides it).
  Every dependency is LGPL-3, which an AGPL-3 module may use.
- Encountered forbidden material: none
