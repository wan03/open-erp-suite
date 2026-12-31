# Clean-room record: payment_btcpay_coins

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M1)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): an earlier session cut off before it could record its id
  (tests and base hooks saved in the `[WIP]` commit of issue #254), 2026-12-31;
  edf994ab-cae8-489d-a4c0-a9e972f21150, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 (`payment`,
  `account_payment`; LGPL-3) and `payment_btcpayserver` (GPL-3) through inheritance.
  The Spanish of the generic chatter and activity fields that `mail.thread` adds to the
  review model ("Followers", "Activities"...) is taken from Odoo Community's own `mail`
  and `base` translations (LGPL-3).
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpayserver`
  (`standards/licences.md`).
- Encountered forbidden material: none
