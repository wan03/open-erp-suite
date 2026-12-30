# Clean-room record: automation_oca_whatsapp

- Spec: specs/automation_oca_phase2.md @ 9c569e8bf02135fb9f7f240ea12284680967e75f
  (section F, R80 to R98; sections 1 and 2, the Data of `automation_oca_whatsapp` and
  acceptance tests 35 to 48), with the requirements of
  specs/mail_gateway_whatsapp_document.md it refers to (WA R9 to R13, R20, R26, R27,
  R32 to R35, R41, R50 to R56, R62, sections 3.3 and 10.1)
- Spec sources: specs/\_sources/automation_oca_phase2.md @
  9c569e8bf02135fb9f7f240ea12284680967e75f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 4809277a-9442-460e-ab47-8e3c08981001, 2026-12-29
- Implementation session(s): dcd1ab59-6ef7-4285-a15e-0b51eacf4b63, 2026-12-30
- Reused code: none copied. The module extends OCA's `automation_oca` (AGPL-3) and
  this repository's `automation_oca_mass_mailing` and `mail_gateway_whatsapp_document`
  (AGPL-3) by inheritance only, and calls Odoo Community's `mass_mailing`,
  `mass_mailing_sms`, `utm`, `crm`, `mail` and `phone_validation` (LGPL-3) and OCA's
  `mail_gateway` and `mail_gateway_whatsapp` (AGPL-3) through their methods. The send
  job uses Community's `ir.cron` methods `_trigger` and `_commit_progress`. The tests
  reuse the fake Meta and common data of `mail_gateway_whatsapp_document`'s tests.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules (spec
  section 1, Q19).
- Encountered forbidden material: none
