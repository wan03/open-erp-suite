# Clean-room record: automation_oca_send_time

- Spec: specs/automation_oca_phase2.md @ 9c569e8bf02135fb9f7f240ea12284680967e75f
  (section D, R60 to R67; sections 1 and 2; "Data"; acceptance tests 21 to 28)
- Spec sources: specs/\_sources/automation_oca_phase2.md @
  9c569e8bf02135fb9f7f240ea12284680967e75f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 4809277a-9442-460e-ab47-8e3c08981001, 2026-12-29
- Implementation session(s): d0576b4a-a4ff-4f03-ade1-4a25cbe06290, 2026-12-30
- Reused code: none. The module extends OCA's `automation_oca` (AGPL-3) and this
  repository's `automation_oca_mass_mailing` (AGPL-3) by inheritance only. It calls
  their public and overridable methods (`_get_record_activity_scheduled_date`,
  `_create_record_activity_vals`, `_activate`, `_trigger_activities`, `_export_step`,
  `_create_step_vals`, and phase 1's `_run_locked`, `_run_batch_steps` and
  `action_run`), Community's `res.partner` time-zone list (`_tz_get`, LGPL-3) and the
  IANA time-zone database through `pytz`, which Community already requires. Day names
  come from `babel`, also a Community requirement.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules (spec
  section 1, Q19).
- Encountered forbidden material: none
