# Clean-room record: website_sale_contract_payment_link

- Spec: specs/payment_btcpay_coins.md @ 7443556c986dce42f46202aa67056acecb770740
  (section 14, R132-R135; acceptance tests 99, 100 and 105 of sections 15.12 and 15.13;
  module M8; spec issue #216; implementation issue #276)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  7443556c986dce42f46202aa67056acecb770740 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 022735fe-5ef3-43f9-8cf7-0eb2476ff43c, 2026-12-31 (issue
  #276)
- Reused code: none. The module extends this repository's `website_sale_contract`
  (`product.template._website_contract_recurrence_lines`) and `contract_payment_link`
  (`charge_by_link`) by model inheritance only.
- Licence: AGPL-3, because the module depends on the AGPL-3 OCA contract modules
  (`standards/licences.md`), as the spec's module table says.
- Encountered forbidden material: none
