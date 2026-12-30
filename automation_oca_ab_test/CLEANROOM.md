# Clean-room record: automation_oca_ab_test

- Spec: specs/automation_oca_phase2.md @ 9c569e8bf02135fb9f7f240ea12284680967e75f
  (sections 1 and 2, R1 to R6 as they apply to this module; section C, R40 to R58;
  "Data" for `automation_oca_ab_test`; acceptance tests 10 to 20 of "C: A/B tests";
  spec issue #51, PR #194)
- Spec sources: specs/\_sources/automation_oca_phase2.md @
  9c569e8bf02135fb9f7f240ea12284680967e75f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 4809277a-9442-460e-ab47-8e3c08981001, 2026-12-29
- Implementation session(s): 7b91cf2b-fb74-42f3-82ef-4997201c2236, 2026-12-30 (issue
  #204)
- Reused code: none. The module extends OCA's `automation_oca` (AGPL-3, OCA/automation
  PR #58) and this repository's `automation_oca_mass_mailing` and `automation_oca_goal`
  (AGPL-3) by model and view inheritance only: it overrides automation_oca's email and
  SMS run methods and step job, phase 1's grouped rendering (`_queue_group_mails`), SMS
  composer values and link shortening of a group (`_shorten_links_together`), and the
  JSON export and import hooks, written from the spec. It uses Odoo Community (LGPL-3)
  through its public APIs: `mail.compose.message`, `mailing.mailing`
  (`_get_link_tracker_values`), `ir.cron._trigger`, savepoints, `odoo.tools.SQL` and
  `_read_group`. The Spanish terms follow those of `automation_oca_mass_mailing` and
  `automation_oca_goal` where they overlap.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules
  (`automation_oca`, `automation_oca_mass_mailing`, `automation_oca_goal`), as spec
  section 1 and question Q19 say.
- Encountered forbidden material: none
