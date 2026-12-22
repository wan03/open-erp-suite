# Clean-room record: voip_oca_crm

- Spec: specs/voip_oca_crm.md @ 812f83cea530947f7ae24dc4df4b86c37514b831 (phase 1:
  R1-R40, acceptance tests 1-30 and 40)
- Spec sources: specs/\_sources/voip_oca_crm.md @
  812f83cea530947f7ae24dc4df4b86c37514b831 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 54802866-3c7d-473f-a7f3-9b3de813e5c2, 2026-11-30
- Implementation session(s): e9ff29e5-3371-4a92-99e8-9d6477b1b8c7, 2026-11-30
  - 3ec733d0-5c9b-43d2-8cf3-30e6f8fc550d, 2026-12-22: issue #112 (R9 also finds records
    whose stored number has no E.164 form, such as a lead with no country), against
    specs/voip_oca_crm.md @ b9a475f0da2c424acec33666849813cc4ab6c44a. The issue asks for
    the rule to be added to R9 as well; an implementation session may not write the spec
    (AGENTS.md 12), so the proposed wording is a question on #112 and the code carries a
    TODO naming it.
- Reused code: none. The module extends OCA's `voip_oca` 19.0.1.0.2 (AGPL-3, from PyPI)
  by inheritance and patches only, and calls Odoo Community's `mail`,
  `phone_validation`, `crm` (LGPL-3) through their public methods. No code was copied
  from `voip_oca`, `base_phone` or `asterisk_click2dial`; the JavaScript patches of
  `voip_oca`'s widget were written for this module against the SIP.js API.
- Licence: AGPL-3, because it depends on the AGPL-3 `voip_oca` (manifestoo's licence
  check; `standards/licences.md`). It uses `voip_oca` as a module dependency only
  (`standards/licences.md`).
- Encountered forbidden material: none
