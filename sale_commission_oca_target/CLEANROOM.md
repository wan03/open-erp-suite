# Clean-room record: sale_commission_oca_target

- Spec: specs/sale_commission_oca_target.md @ 517239024b6c7aa8cd97137662d85861815d2258
  (R1–R40, acceptance tests 1–23)
- Spec sources: specs/\_sources/sale_commission_oca_target.md @
  517239024b6c7aa8cd97137662d85861815d2258 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: b4c62b33-7c1e-46d6-b8e0-d7369db97b69, 2026-11-30
- Implementation session(s): 943fce4f-17e7-44b9-85c5-780fb5497cb0, 2026-11-30
- Reused code: none copied. The module extends OCA/commission 19.0 (AGPL-3) by
  inheritance: `commission.settlement` (`settlement_type`, `_compute_can_edit`),
  `commission.settlement.line` (the `_compute_date`, `_compute_commission_id` and
  `_compute_settled_amount` hooks) and the `commission.make.settle` wizard
  (`settlement_type`, `action_settle`), from `commission_oca` 19.0.2.1.1 and
  `account_commission_oca` 19.0.1.0.2. The search for an open settlement to reuse
  follows the rule of `commission.make.settle._get_settlement`, written anew. Odoo
  Community 19.0 (LGPL-3) is used through its public models only (`account.move.line`,
  `sale.order.line`, `uom.uom._compute_quantity`, `crm.team`).
- Licence: AGPL-3, because the dependency `sale_commission_oca` is AGPL-3
  (`standards/licences.md`).
- Encountered forbidden material: none
