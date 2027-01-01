# Clean-room record: pos_online_payment_btcpay_self_order_test

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4. The
  addon is a test-only module as section 15 describes; it holds acceptance test 83
  (R113) and the place `self_order` of R110 and R16, which need Community's
  `pos_online_payment_self_order`, a module `pos_online_payment_btcpay` does not depend
  on.
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 0ca19788-f838-402f-a3dd-5046511c27a4, 2026-12-31
- Reused code: none. The tests use Community's `pos_self_order` and
  `pos_online_payment_self_order` (LGPL-3) through their fields, routes and bus
  notifications, read in their source.
- Licence: GPL-3, because it depends on the GPL-3 `pos_online_payment_btcpay`
  (`standards/licences.md`).
- Encountered forbidden material: none
