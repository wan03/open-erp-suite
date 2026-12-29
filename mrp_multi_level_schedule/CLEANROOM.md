# Clean-room record: mrp_multi_level_schedule

- Spec: specs/mrp_multi_level_schedule.md @ 48ecb62e8318eaafcfe0fe2dc88708bcb547c5a2
  (R1-R29 and acceptance tests 1-35; spec issue #90, PR #122)
- Spec sources: specs/\_sources/mrp_multi_level_schedule.md @
  48ecb62e8318eaafcfe0fe2dc88708bcb547c5a2 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 790c1605-a3fd-437d-8bab-4d90ce82a3d9, 2026-11-30
- Implementation session(s): a5fabb55-6781-461e-92a6-f2b70ecd081e, 2026-12-29 (issue
  #193)
- Reused code: none. The module extends OCA's `mrp_multi_level` 19.0.1.0.5.4,
  `mrp_multi_level_estimate` 19.0.1.0.0.2 and `stock_demand_estimate` 19.0.1.1.1 (all
  LGPL-3, installed from PyPI) by inheritance only:
  `mrp.multi.level.run_mrp_multi_level`, `mrp.inventory.procure.make_procurement`, and
  the `stock.demand.estimate` ORM methods. It uses Odoo Community (LGPL-3) through its
  public APIs (`mrp.bom._bom_find`, `_read_group`, the OWL web client, `formatFloat`,
  `parseFloat`, `formatDateTime`). It does not depend on the AGPL-3
  `web_widget_x2many_2d_matrix` or `stock_demand_estimate_matrix` (spec 0.3, Q2
  default).
- Licence: LGPL-3, as the spec's module table says.
- Encountered forbidden material: none
