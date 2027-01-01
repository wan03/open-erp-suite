# Clean-room record: payroll_portal

- Spec: specs/payroll_payment_batch.md @ d6211f6c2c1ad725b7c85091c213d6461aabd557:
  implementation steps 7 and 8 (sections H and I, R54-R73, with R74 and R75 for this
  module; acceptance tests 29-40 and the browser side of test 42), as assigned by issue
  #331. The spec's open questions take their defaults.
- Spec sources: specs/\_sources/payroll_payment_batch.md @
  d6211f6c2c1ad725b7c85091c213d6461aabd557 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: aafb1fd5-730d-40ab-aec7-0149ef4ba83f, 2027-01-01 (issue #314)
- Implementation session(s): 0d4a092c-d9a1-4634-9723-b565c47d4e73, 2027-01-01 (issue
  #331: steps 7 and 8); 03620971-93c7-42f0-95d9-70e21805c17c, 2027-01-01 (issue #340:
  refunds in their payslip's company, through `payroll_worked_days_fix`, and the Spanish
  texts for the employee in «usted», as the issue asks, where Appendix A of the spec
  writes P-M1, P-M2 and P-N1 with «tú»)
- Reused code: none copied. The module inherits OCA `payroll` 19.0 (LGPL-3, read from
  its released wheel) and Odoo Community 19.0 `portal`, `hr` and `mail` (LGPL-3); its
  portal pages call Community's portal templates and helpers.
- Licence: LGPL-3, as the spec's R1 says. Every dependency is LGPL-3 (including
  `payroll_worked_days_fix`, of this repository).
- Encountered forbidden material: none
