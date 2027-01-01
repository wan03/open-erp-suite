# Clean-room record: contract_payment_link

- Spec: specs/payment_btcpay_coins.md @ 7443556c986dce42f46202aa67056acecb770740
  (section 14, R120-R131; acceptance tests 91-98 of section 15.12; module M7; spec issue
  #216; implementation issue #247)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  7443556c986dce42f46202aa67056acecb770740 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): cedcc64e-3cec-440b-ba67-b0d900b15f24, 2026-12-31 (issue
  #247)
- Reused code: none. The module extends this repository's `contract_payment_token` and
  OCA `contract` 19.0.1.7.1.4 (AGPL-3, installed from PyPI) by model, view and template
  inheritance only. It uses Odoo Community (LGPL-3) through its public APIs:
  `account.move` (`_get_portal_payment_link`, `_has_to_be_paid`, `get_portal_url`),
  `account.move.send._generate_and_send_invoices`, `payment.transaction._update_state`,
  `mail.thread.message_post_with_source`.
- Licence: AGPL-3, because the module depends on the AGPL-3 OCA contract modules
  (`standards/licences.md`), as the spec's module table says.
- Encountered forbidden material: none
