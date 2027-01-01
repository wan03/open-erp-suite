# Clean-room record: payment_btcpay_setup

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M2, sections 8 and 10)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 9895a128-c88e-4495-bda5-50c8f14dfb22, 2026-12-31;
  f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31 (issue #310: a test that passes with
  a website installed)
- Reused code: none copied. The module extends Odoo Community 19.0 (`payment`; LGPL-3),
  `payment_btcpayserver` (GPL-3) and `payment_btcpay_coins` (GPL-3) through inheritance,
  and its tests reuse the fake BTCPay of `payment_btcpay_coins`' tests.
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpayserver`
  (`standards/licences.md`).
- Encountered forbidden material: none
