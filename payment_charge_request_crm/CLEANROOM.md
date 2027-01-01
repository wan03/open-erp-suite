# Clean-room record: payment_charge_request_crm

- Spec: specs/payment_charge_request.md @ a72b195d42c05c244b4cd723e84a843079a0e317 (step
  3 of section 0.5: section I (R90, R91, R92) with R1.4, R3, R4 and R6 for
  opportunities, R71 and R76 on the opportunity; acceptance tests 6, 63, 64, 65 and 91)
- Spec sources: specs/\_sources/payment_charge_request.md @
  a72b195d42c05c244b4cd723e84a843079a0e317 (not read by the implementation session)
- Spec session: c3dce7f1-a243-40f6-b35a-700c74820cc7, 2026-12-31
- Implementation session(s): 1b0e8bf8-793a-4667-93f3-546db11621f2, 2026-12-31;
  79c0d594-cd7e-4480-b6f7-342e118ba497, 2026-12-31 (concept of the order chosen, #270)
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3),
  `payment_charge_request` and `payment_charge_request_sale` by inheritance and calls
  Community's APIs: `crm.lead` (`_handle_partner_assignment`, `action_set_won`,
  `won_status`, `order_ids` of `sale_crm`) and `crm.stage`.
- Licence: LGPL-3; dependencies `payment_charge_request_sale` (LGPL-3, this repository)
  and `sale_crm` (Odoo Community, LGPL-3).
- Encountered forbidden material: none
