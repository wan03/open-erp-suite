# Clean-room record: website_sale_payment_btcpay

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M9: R101 and R16 for shop orders, R14 for the shop's payment step, R41 on the shop's
  confirmation page; acceptance tests 79 and 102)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 07aae86c-2062-46d1-8446-01e5bea40325, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 `website_sale`
  (LGPL-3) and `sale_payment_btcpay` (GPL-3) through inheritance, read in their source
  (`WebsiteSale._get_shop_payment_values`, the template
  `website_sale.payment_confirmation_status`, the routes `/shop/cart/add`,
  `/shop/payment`, `/shop/payment/transaction/<id>`, `/shop/payment/validate` and
  `/shop/confirmation`).
- Licence: GPL-3, because it depends on the GPL-3 `sale_payment_btcpay`
  (`standards/licences.md`).
- Encountered forbidden material: none
