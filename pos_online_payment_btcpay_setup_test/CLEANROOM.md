# Clean-room record: pos_online_payment_btcpay_setup_test

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4. The
  addon is a test-only module as section 15 and question Q8 describe; it holds the tests
  of R117 (the point of sale pay page shows the notice of R72), which need
  `payment_btcpay_setup`, a module `pos_online_payment_btcpay` does not depend on, as
  the maintainer asked on issue #290.
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31
- Reused code: none. The tests use the test helpers of `pos_online_payment_btcpay` and
  `payment_btcpay_setup`, and Community's `pos_online_payment` (LGPL-3) through its
  routes.
- Licence: GPL-3, because it depends on the GPL-3 `pos_online_payment_btcpay`
  (`standards/licences.md`).
- Encountered forbidden material: none
