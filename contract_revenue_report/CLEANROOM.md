# Clean-room record: contract_revenue_report

- Spec: specs/contract_recurring_revenue.md @ 4e1be49c808dd84792d96e6afa76ee51a195e0fe
  (section A, R1-R13; section B, R14-R17; section G, R49-R50 for this module's rows,
  summary and settings; acceptance tests 1-9; spec issue #85, PR #120)
- Spec sources: specs/\_sources/contract_recurring_revenue.md @
  4e1be49c808dd84792d96e6afa76ee51a195e0fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218, 2026-11-30
- Implementation session(s): db3bcb47-b289-4cc5-b03f-85a7c8f2ea4f, 2026-12-29 (issue
  #190); 26f43643-a0f1-4c32-9dae-9bca463952ee, 2026-12-31 (issue #256: tests only, a
  system administrator without accounting rights saves the settings)
- Reused code: none. The module extends OCA's `contract` 19.0.1.7.1.4 (AGPL-3, installed
  from PyPI as `odoo-addon-contract`) by model and view inheritance only, and reads its
  stored line MRR (`contract.line.monthly_recurring`); no code was copied from it, from
  OCA `contract_payment_auto` or from OCA PRs #118 and #1586. It uses Odoo Community
  (LGPL-3) through its public APIs: `res.currency._convert`, `odoo.tools.date_utils`,
  `odoo.tools.SQL` and `drop_view_if_exists`.
- Licence: AGPL-3, because the module depends on the AGPL-3 `contract`
  (`standards/licences.md`), as the spec's module table says.
- Encountered forbidden material: none
