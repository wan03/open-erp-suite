# Clean-room record: website_sale_contract_payment_link_demo_test

- Spec: specs/payment_btcpay_coins.md @ 7443556c986dce42f46202aa67056acecb770740
  (section 14, R132-R135; acceptance tests 99, 100 and 105; section 15 and question Q8
  name this test-only addon). It holds the tests of `website_sale_contract_payment_link`
  that need Community's wire transfer (`payment_custom`) and demo payment providers.
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  7443556c986dce42f46202aa67056acecb770740 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 022735fe-5ef3-43f9-8cf7-0eb2476ff43c, 2026-12-31 (issue
  #276)
- Reused code: none. The tests use Odoo Community's `payment_custom` and
  `payment_demo` (LGPL-3) through their public fields and methods, the shared test
  data of `website_sale_contract_demo_test`, and the tour helpers of `website_sale`
  (`@website_sale/js/tours/tour_utils`).
- Licence: AGPL-3, as `website_sale_contract_payment_link`, whose tests it holds.
- Encountered forbidden material: none
