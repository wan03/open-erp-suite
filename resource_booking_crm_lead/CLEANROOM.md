# Clean-room record: resource_booking_crm_lead

- Spec: specs/website_resource_booking.md @ 832adf0a650fb7698f7c1549a42ca26359392e9b
  (section F, R67-R77 with R75a, with R81, R84, R85 and R86 for this module's fields and
  screens; acceptance tests 54-61 and the CRM part of 66; spec issue #43, PR #75)
- Spec sources: specs/\_sources/website_resource_booking.md @
  832adf0a650fb7698f7c1549a42ca26359392e9b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 69cb4e67-e208-4736-a22d-437ed4f0ceb6, 2026-11-30
- Implementation session(s): bacabd39-3be4-4fe7-a4a4-8dd0f4fa68fd, 2026-12-22 (issue
  #97)
- Reused code: none. The module extends OCA's `resource_booking` 19.0.1.0.2 (AGPL-3,
  installed from PyPI as `odoo-addon-resource_booking`) and our
  `resource_booking_question` by model and view inheritance only; no code was copied
  from them, nor from OCA/calendar PR #244. It uses Odoo Community (LGPL-3) through its
  public APIs: `utm.mixin`, `crm.lead`, `calendar.event.opportunity_id`,
  `mail.thread.message_post` and `_get_html_link`, and `odoo.tools.format_date`.
- Licence: AGPL-3, because the module depends on the AGPL-3 `resource_booking`
  (`standards/licences.md`); the spec's module table says LGPL-3.
- Encountered forbidden material: none
