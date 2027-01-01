# Clean-room record: payment_btcpay_refund_setup_test

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4. The
  addon is a test-only module as section 15 and question Q8 describe; it holds the test
  that R73 (the refund basis chosen in `payment_btcpay_setup`) and R80, R84 and R85 (the
  refunds of `payment_btcpay_refund`) agree when both modules are installed, as the
  maintainer answered on issue #288 (question 4).
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31
- Reused code: none. The tests use the test helpers of `payment_btcpay_refund` and
  `payment_btcpay_setup`.
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpay_refund`
  (`standards/licences.md`).
- Encountered forbidden material: none
