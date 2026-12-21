# Clean-room record: account_bill_receipt_match

- Spec: specs/account_bill_receipt_match.md @ 67cdc9bc772d18bb8a430d951c3cd3915813997b
  (sections 1-9, R1-R44, acceptance tests 1-19, 21 and 22)
- Spec sources: specs/\_sources/account_bill_receipt_match.md @
  67cdc9bc772d18bb8a430d951c3cd3915813997b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: fc14a61b-6f9f-406b-8cb2-5f253ce8ecb3, 2026-11-30
- Implementation session(s): 09b1c048-a8bb-4be5-8554-bc7270baf270, 2026-11-30
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: `account.move.action_force_register_payment`,
  `account.move.line.action_register_payment`, `account.payment.register.default_get`,
  the vendor bill form, list and search views and the accounting settings view. It reads
  `purchase.order.line.qty_received` (`purchase_stock`) and `force_received` and
  `receipt_status` of OCA `purchase_reception_status` (AGPL-3) as a dependency.
- Licence: AGPL-3, because it depends on OCA `purchase_reception_status` (AGPL-3), as
  `standards/licences.md` requires. The spec's R43 says LGPL-3; the issue (#134) and
  `standards/licences.md` say AGPL-3, which is what the manifest uses.
- Encountered forbidden material: none
