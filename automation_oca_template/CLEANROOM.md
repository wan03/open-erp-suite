# Clean-room record: automation_oca_template

- Spec: specs/automation_oca_phase2.md @ 9c569e8bf02135fb9f7f240ea12284680967e75f
  (sections 1 and 2, R1 to R6 as they apply to this module; section E, R70 to R78;
  "Data" for `automation_oca_template`; acceptance tests 29 to 34 of "E: campaign
  templates"; spec issue #51, PR #194)
- Spec sources: specs/\_sources/automation_oca_phase2.md @
  9c569e8bf02135fb9f7f240ea12284680967e75f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 4809277a-9442-460e-ab47-8e3c08981001, 2026-12-29
- Implementation session(s): b5058314-6d16-4e30-8a74-8fc1d5054dbe, 2026-12-30 (issue
  #205)
- Reused code: none. The module extends OCA's `automation_oca` (AGPL-3, OCA/automation
  PR #58) by model and view inheritance only, and uses its JSON export and import
  (`_export_configuration`, `_create_document_from_data`) as extended by this
  repository's `automation_oca_mass_mailing`, `automation_oca_goal`,
  `automation_oca_ab_test` and `automation_oca_send_time` (AGPL-3), written from the
  spec. It uses Odoo Community (LGPL-3) through its public APIs: `ir.model.data`,
  `ir.module.module`, the kanban view's `on_create` and `action` attributes, and code
  translations (`odoo.tools.translate`). The texts of the built-in templates are ours.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules
  (`automation_oca`, `automation_oca_ab_test`, `automation_oca_send_time`), as spec
  section 1 and question Q19 say.
- Encountered forbidden material: none
