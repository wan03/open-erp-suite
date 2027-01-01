# Clean-room record: payment_binance_merchant

- Spec: specs/payment_binance_pay.md @ df3b65622a7ecc2955213be2eaef5293b774faa1 (steps
  S1 and S2: R1-R76 and R120; acceptance tests 1-31 and 37; step S3: R80, R81 and
  acceptance test 32; spec issue #218)
- Spec sources: specs/\_sources/payment_binance_pay.md @
  df3b65622a7ecc2955213be2eaef5293b774faa1 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cc91b2f0-6a90-406d-a5cf-9d8f9cafb434, 2026-12-31
- Implementation session(s): 9ed3026f-3919-427f-9422-93a68e1e622a, 2026-12-31 (issue
  #231, steps S1 and S2); 08fede39-d2af-4645-aa31-1e999c5fb2e0, 2026-12-31 (issue #264,
  step S3)
- Reused code: none. The module extends Odoo Community 19.0 `payment` (LGPL-3) through
  its public hooks (`_get_specific_rendering_values`, `_apply_updates`,
  `_extract_amount_data`, `_refund`, `_send_refund_request`,
  `_get_supported_currencies`, `_compute_feature_support_fields`, `setup_provider` and
  `reset_payment_provider`), its payment logger and its test helpers (`PaymentCommon`).
  The structure of a redirect provider was learnt from Community's own providers; no
  code was copied from them. No code was taken from any other Binance Pay module.
- Own payment page (S3): the QR code is drawn by Community's `/report/barcode` route
  (`web`, LGPL-3), called by URL; the page uses Community's `portal.frontend_layout` and
  the `Interaction` class of `web`'s public framework. No code was copied.
- Signature vectors: Appendix B of the spec. The webhook signing key of the tests is
  made at test time.
- Images: our own, listed in `ATTRIBUTION.md`.
- Encountered forbidden material: none
