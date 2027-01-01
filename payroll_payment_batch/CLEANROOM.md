# Clean-room record: payroll_payment_batch

- Spec: specs/payroll_payment_batch.md @ d6211f6c2c1ad725b7c85091c213d6461aabd557:
  implementation steps 1 to 4 (R1-R19, R20-R27, R28-R36, R37-R44 and R42, with
  acceptance tests 1-20), as assigned by issue #330. The spec's open questions take
  their defaults.
- Spec sources: specs/\_sources/payroll_payment_batch.md @
  d6211f6c2c1ad725b7c85091c213d6461aabd557 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: aafb1fd5-730d-40ab-aec7-0149ef4ba83f, 2027-01-01 (issue #314)
- Implementation session(s): 1a9f7e6d-a01f-4868-aee0-63c31a984ce4, 2027-01-01 (issue
  #330: steps 1 to 4); 29959c1d-3e2b-4115-88dc-5c89eb70f857, 2027-01-01 (issue #342: the
  answers to #330's questions; P-W1 no longer names the Dominican Labour Code, which
  `l10n_do_payroll_payment` adds)
- Reused code: none copied. The module extends by inheritance OCA `payroll` and
  `payroll_account` 19.0 (LGPL-3; `hr.payslip._prepare_credit_line`,
  `action_payslip_done`, `refund_sheet`, `action_payslip_cancel`), OCA
  `account_payment_batch_oca` 19.0.2.2.0.3 (AGPL-3; the payment order's steps
  `draft2open`, `open2generated`, `generated2uploaded`, `action_cancel`, `cancel2draft`,
  the payment line, the "create lines from journal items" wizard's domain and the
  outbound orders action), and Odoo Community 19.0 (LGPL-3;
  `account.payment.register._create_payments`, `account.partial.reconcile`,
  `res.partner.bank`, `mail.template`).
- Licence: AGPL-3, because the module depends on AGPL-3 `account_payment_batch_oca`
  (spec R2, Q9; `standards/licences.md`).
- Encountered forbidden material: none
