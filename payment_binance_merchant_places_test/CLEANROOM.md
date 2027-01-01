# Clean-room record: payment_binance_merchant_places_test

- Spec: specs/payment_binance_pay.md @ df3b65622a7ecc2955213be2eaef5293b774faa1 (step
  S4: R100, R101 and R102; acceptance tests 33 and 34; spec issue #218). The addon holds
  no feature: it holds the tests of `payment_binance_merchant` at every place that takes
  online payments.
- Spec sources: specs/\_sources/payment_binance_pay.md @
  df3b65622a7ecc2955213be2eaef5293b774faa1 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cc91b2f0-6a90-406d-a5cf-9d8f9cafb434, 2026-12-31
- Implementation session(s): 08fede39-d2af-4645-aa31-1e999c5fb2e0, 2026-12-31 (issue
  #264, step S4)
- Reused code: none. The tests use Odoo Community 19.0 (`payment`, `account_payment`,
  `sale`, `website_sale`, `website_event_sale`, `website_payment`, `pos_online_payment`,
  `pos_online_payment_self_order`; LGPL-3) through their routes, public methods and test
  helpers, the fake Binance and helpers of `payment_binance_merchant`'s tests, and the
  test fixtures of `website_sale_contract`, `contract_payment_token` and `l10n_do_ecf`
  (certificate maker). No code was copied.
- Licence: AGPL-3, because the addon depends on `website_sale_contract` and
  `contract_payment_token` (AGPL-3) to check R101.
- Encountered forbidden material: none
