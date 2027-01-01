# Clean-room record: pos_online_payment_btcpay

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M6, section 13; acceptance tests 80-85 of section 15.10)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 0ca19788-f838-402f-a3dd-5046511c27a4, 2026-12-31;
  f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31 (issue #310: the maintainer's
  decisions on #290)
- Reused code: none copied. The module extends Odoo Community 19.0
  (`pos_online_payment`, `point_of_sale`, `payment`; LGPL-3) and `payment_btcpay_coins`
  (GPL-3) through inheritance, read in their source (`/pos/pay` routes,
  `_process_pos_online_payment`, `get_and_set_online_payments_data`,
  `pos.config._notify`, the online payment popup and the point of sale store). It reads,
  without depending on it, Community's `pos_online_payment_self_order` (the
  `ONLINE_PAYMENT_STATUS` notification) and `pos_self_order` (the field `source`). The
  tests reuse the common data and the fake BTCPay of `payment_btcpay_coins` and
  Community's point of sale tour helpers.
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpay_coins`
  (`standards/licences.md`).
- Encountered forbidden material: none
