# Clean-room record: automation_oca_goal

- Spec: specs/automation_oca_phase2.md @ 9c569e8bf02135fb9f7f240ea12284680967e75f
  (sections 1 and 2, R1 to R6 as they apply to this module; section A, R10 to R19;
  section B, R30 to R39; "Data" for `automation_oca_goal`; acceptance tests 1 to 9 of "A
  and B: goals"; spec issue #51, PR #194)
- Spec sources: specs/\_sources/automation_oca_phase2.md @
  9c569e8bf02135fb9f7f240ea12284680967e75f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 4809277a-9442-460e-ab47-8e3c08981001, 2026-12-29
- Implementation session(s): 6fa0baff-340b-40c6-8e87-be02036b3bfb, 2026-12-30 (issue
  #201)
- Reused code: none. The module extends OCA's `automation_oca` (AGPL-3, OCA/automation
  PR #58) and this repository's `automation_oca_mass_mailing` (AGPL-3) by model and view
  inheritance only: it overrides phase 1's batch and step run methods
  (`_run_batch_steps`, `_run_locked`), automation_oca's participant creation and its
  JSON export and import hooks, written from the spec. It uses Odoo Community (LGPL-3)
  through its public APIs: `res.currency._convert`, `ir.cron._commit_progress`,
  `odoo.tools.SQL`, `Domain`, savepoints and `web_read_group`. The Spanish terms follow
  those of `automation_oca_mass_mailing/i18n/es.po` where they overlap.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules
  (`automation_oca`, `automation_oca_mass_mailing`), as spec section 1 and question Q19
  say.
- Encountered forbidden material: none
