# Clean-room record: payment_charge_request

- Spec: specs/payment_charge_request.md @ a72b195d42c05c244b4cd723e84a843079a0e317 (step
  1 of section 0.5: sections A-H, L and M, Data, Screens; acceptance tests 1-4, 7, 10,
  11, 20-26, 30-38, 45-47, 50-52, 55-59, 90-93)
- Spec sources: specs/\_sources/payment_charge_request.md @
  a72b195d42c05c244b4cd723e84a843079a0e317 (not read by the implementation session)
- Spec session: c3dce7f1-a243-40f6-b35a-700c74820cc7, 2026-12-31
- Implementation session(s): 7e80dbc7-a05b-4fbe-87a2-4cbd5450a97c, 2026-12-31;
  79c0d594-cd7e-4480-b6f7-342e118ba497, 2026-12-31 (section E in the users' language,
  since replaced); 7674d01d-72a2-46f5-9044-500aee59ad0f, 2026-12-31 (section E's
  invoices in the customer's language, else the company's, as the maintainer decided in
  issue #308; Hotel Brisa's RNC of the spec's common data changed to 199000082 at the
  issue's request)
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance and calls its APIs: `payment.transaction` (`_update_state`,
  `_post_process`, `_create_child_transaction`, `_refund`), the controller
  `PaymentPortal._create_transaction` and the `payment.form` template,
  `payment.provider._get_compatible_providers`,
  `payment.method._get_compatible_payment_methods`, `payment.refund.wizard`,
  `account.tax` base-line helpers for the down-payment invoice,
  `ir.actions.report.barcode` for the QR code, `mail.compose.message`, and the
  `CopyClipboardCharField` field widget.
- Licence: LGPL-3; every dependency (`account_payment`, `sales_team`, `portal`, `mail`)
  is Odoo Community LGPL-3.
- Encountered forbidden material: none
