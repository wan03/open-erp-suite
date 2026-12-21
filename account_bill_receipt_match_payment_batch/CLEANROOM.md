# Clean-room record: account_bill_receipt_match_payment_batch

- Spec: specs/account_bill_receipt_match.md @ 67cdc9bc772d18bb8a430d951c3cd3915813997b
  (section 10, R45-R50, acceptance test 20; packaging R43-R44)
- Spec sources: specs/\_sources/account_bill_receipt_match.md @
  67cdc9bc772d18bb8a430d951c3cd3915813997b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: fc14a61b-6f9f-406b-8cb2-5f253ce8ecb3, 2026-11-30
- Implementation session(s): 09b1c048-a8bb-4be5-8554-bc7270baf270, 2026-11-30
- Reused code: none copied. The module extends OCA `account_payment_batch_oca`
  19.0.2.2.0 (AGPL-3) by inheritance: `account.move.create_account_payment_line`,
  `account.payment.line.create._prepare_move_line_domain`,
  `account.payment.order.draft2open`, a constraint on `account.payment.line`, and the
  bill form view of that module.
- Licence: AGPL-3, because it depends on `account_payment_batch_oca` (AGPL-3), as
  `standards/licences.md` requires. The spec's R43 says LGPL-3; the issue (#134) says
  AGPL-3, which is what the manifest uses.
- Encountered forbidden material: none
