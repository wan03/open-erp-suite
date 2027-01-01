# Clean-room record: payroll_worked_days_fix

- Spec: specs/hr-payroll-survey.md §6 (rank H1), §1.3, §7 finding 1 and acceptance test
  7 @ 04521f41048ebaf29e869c824b430544570e072b, with the behaviour stated in issue #239
  (part 2). The survey's open questions take their defaults. The company of refunds
  comes from the text of issue #340 (question 2 of issue #331, about
  specs/payroll_payment_batch.md @ d6211f6c2c1ad725b7c85091c213d6461aabd557).
- Spec sources: specs/\_sources/hr-payroll-survey.md @
  acb3ae8ba6a63f661fff2d1f208f977f9ef4856b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: a0f46078-4041-40af-b2b1-107893821853, 2026-12-31 (the survey)
- Implementation session(s): d95f4f1a-19ad-4b6e-a8ed-0ebe4840ead1, 2026-12-31 (issue
  #239); 03620971-93c7-42f0-95d9-70e21805c17c, 2027-01-01 (issue #340: refunds in the
  payslip's company)
- Reused code: none copied. The module inherits OCA `payroll` 19.0.1.0.2.8 (LGPL-3, read
  from its released wheel) and Odoo Community 19.0 (LGPL-3). The OCA pull requests it
  stands in for (#345, #336, #330) were not read: their behaviour comes from the issue's
  text. For issue #340, OCA `payroll_account` 19.0 (LGPL-3, released wheel) was read to
  see how a refund's entry is made; nothing of it is copied.
- Licence: LGPL-3: every dependency (`payroll`, `hr_work_entry_holidays`) is LGPL-3.
- Encountered forbidden material: none
