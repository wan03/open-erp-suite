# Clean-room record: l10n_do_payroll_payment

- Spec: specs/payroll_payment_batch.md @ d6211f6c2c1ad725b7c85091c213d6461aabd557:
  implementation steps 6 and 9 for this module (section G, R45-R53, with R8 for
  `l10n_do_payroll`'s entry per pay run and R74, R75; acceptance tests 21-28), as
  assigned by issue #342. The spec's open questions take their defaults; question 5 of
  issue #330 (the Labour Code sentence of P-W1 moves here) as the issue answers it.
- Spec sources: specs/\_sources/payroll_payment_batch.md @
  d6211f6c2c1ad725b7c85091c213d6461aabd557 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: aafb1fd5-730d-40ab-aec7-0149ef4ba83f, 2027-01-01 (issue #314)
- Implementation session(s): 29959c1d-3e2b-4115-88dc-5c89eb70f857, 2027-01-01 (issue
  #342: steps 5, 6 and 9)
- Reused code: none copied. The module extends by inheritance this repository's
  `payroll_payment_batch`, `l10n_do_payroll` and `l10n_do_bank_payment_file` (AGPL-3),
  OCA `account_payment_batch_oca` 19.0.2.2.0.3 (AGPL-3; the payment order's `draft2open`
  and `open2generated` through those modules) and Odoo Community 19.0 (LGPL-3;
  `hr.employee`, `res.company`, `res.config.settings`). The expected bank files of the
  tests are acceptance tests 24 and 25 of the spec, transcribed.
- Licence: AGPL-3, because the module depends on AGPL-3 modules (spec R2, Q9;
  `standards/licences.md`).
- Encountered forbidden material: none
