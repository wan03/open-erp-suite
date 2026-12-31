# Clean-room record: website_sale_resource_booking_payment_hold

- Spec: specs/payment_btcpay_coins.md @ 7443556c986dce42f46202aa67056acecb770740
  (module M5: section 1, section 12 R105-R109, acceptance tests 86-90 of section
  15.11; spec issue #216)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  7443556c986dce42f46202aa67056acecb770740 (not read by the implementation session,
  as `standards/role-impl.md` requires)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): fad9a88e-11c4-4fba-abcd-a541b0741c13, 2026-12-31 (issue
  #248)
- Reused code: none. The module extends `website_sale_resource_booking` (this
  repository, AGPL-3), OCA's `sale_resource_booking` and `resource_booking` (AGPL-3)
  and Odoo Community's `payment` and `sale` (LGPL-3) by model and view inheritance
  only. Its tests reuse the shop test helpers of `website_sale_resource_booking` by
  import.
- Licence: AGPL-3, because it depends on AGPL-3 modules (`standards/licences.md`).
- Encountered forbidden material: none
