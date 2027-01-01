# Clean-room record: payment_charge_request_sale

- Spec: specs/payment_charge_request.md @ a72b195d42c05c244b4cd723e84a843079a0e317 (step
  2 of section 0.5: section J (R95, R96) with R1.3, R3, R5.2, R7.1, R8, R46, R57.2,
  R57.3, R58, R59, R61, R62, R64, R74 and R87 for orders, R53's Sales menu; acceptance
  tests 5, 39, 40, 41, 52 (order part) and 92)
- Spec sources: specs/\_sources/payment_charge_request.md @
  a72b195d42c05c244b4cd723e84a843079a0e317 (not read by the implementation session)
- Spec session: c3dce7f1-a243-40f6-b35a-700c74820cc7, 2026-12-31
- Implementation session(s): 1b0e8bf8-793a-4667-93f3-546db11621f2, 2026-12-31;
  7674d01d-72a2-46f5-9044-500aee59ad0f, 2026-12-31 (R57.2's invoices in the customer's
  language, else the company's, as the maintainer decided in issue #308)
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) and
  `payment_charge_request` by inheritance and calls Community's APIs: `sale.order`
  (`amount_paid`, `is_expired`, `require_payment`, `_get_prepayment_required_amount`,
  `_create_invoices`), `payment.transaction` (`sale_order_ids`, `_invoice_sale_orders`,
  `_post_process`) and the `sale.automatic_invoice` setting.
- Licence: LGPL-3; dependencies `payment_charge_request` (LGPL-3, this repository) and
  `sale` (Odoo Community, LGPL-3).
- Encountered forbidden material: none
