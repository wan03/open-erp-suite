# Clean-room record: website_sale_contract_demo_test

- Spec: specs/contract_recurring_revenue.md @ dd6e3e2df2048d725d92b0f2521b83ce04ade731
  (section F, acceptance tests 31-33 and 35-37, and the payment parts of R42-R48). The
  addon holds the tests of `website_sale_contract` that need Community's demo and wire
  transfer payment providers.
- Spec sources: specs/\_sources/contract_recurring_revenue.md @
  dd6e3e2df2048d725d92b0f2521b83ce04ade731 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218, 2026-11-30
- Implementation session(s): 6c80471e-49e9-4106-8c2c-2f97440ac575, 2026-12-29 (issue
  #192)
- Reused code: none. The tests use Odoo Community's `payment_demo` and `payment_custom`
  (LGPL-3) through their public fields and methods, Community's test helpers and the
  tour helpers of `website_sale` (`@website_sale/js/tours/tour_utils`).
- Licence: AGPL-3, as `website_sale_contract`, whose tests it holds.
- Encountered forbidden material: none
