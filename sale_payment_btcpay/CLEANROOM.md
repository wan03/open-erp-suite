# Clean-room record: sale_payment_btcpay

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M4, section 11: R101 to R104; R58 for sale orders; acceptance tests 74 to 78)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 07aae86c-2062-46d1-8446-01e5bea40325, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 `sale` (LGPL-3) and
  `payment_btcpay_coins` (GPL-3) through inheritance, read in their source
  (`sale.order._has_to_be_paid`, `_action_cancel`, `CustomerPortal._get_payment_values`,
  `portal_order_page`, `portal_quote_accept`,
  `payment.transaction._check_amount_and_confirm_order`). The amount the portal asks for
  (`sale.order._btcpay_amount_to_pay`) restates in a few lines the rule of Community's
  `_get_payment_values`.
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpay_coins`
  (`standards/licences.md`).
- Encountered forbidden material: none
