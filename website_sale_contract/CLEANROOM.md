# Clean-room record: website_sale_contract

- Spec: specs/contract_recurring_revenue.md @ dd6e3e2df2048d725d92b0f2521b83ce04ade731
  (section F, R39-R48, with R49 and R50 of section G; acceptance tests 30-37; spec issue
  #85, PR #120)
- Spec sources: specs/\_sources/contract_recurring_revenue.md @
  dd6e3e2df2048d725d92b0f2521b83ce04ade731 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218, 2026-11-30
- Implementation session(s): 6c80471e-49e9-4106-8c2c-2f97440ac575, 2026-12-29 (issue
  #192)
- Reused code: none. The module extends Odoo Community (LGPL-3) `website_sale`, `sale`
  and `payment` through their public hooks (`sale.order._verify_updated_quantity`,
  `_allow_express_checkout`, `_check_cart_is_ready_to_be_paid`,
  `_force_lines_to_invoice_policy_order`, `payment.provider._is_tokenization_required`
  and `_get_compatible_providers`,
  `payment.transaction._check_amount_and_confirm_order`, `_invoice_sale_orders` and
  `_post_process`, the `WebsiteSale._check_cart` controller method) and QWeb template
  inheritance. It extends OCA `product_contract` 19.0.2.0.1.1 and `contract`
  19.0.1.7.1.4 (AGPL-3, installed from PyPI) through their methods
  (`sale.order.action_create_contract`, `contract.contract._recurring_create_invoice`)
  only; no code was copied from them.
- Licence: AGPL-3, because the module depends on the AGPL-3 OCA contract modules
  (`standards/licences.md`), as the spec's module table says.
- Encountered forbidden material: none
