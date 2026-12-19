# Clean-room record: mail_gateway_whatsapp_document

- Spec: specs/mail_gateway_whatsapp_document.md @
  efa75e3a9b2af2cedcb70f02f62b73a0195e2e18 (phase 1, sections 3-11)
- Spec sources: specs/\_sources/mail_gateway_whatsapp_document.md @
  efa75e3a9b2af2cedcb70f02f62b73a0195e2e18 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: ca752cda-5392-43a6-9e0b-710a981c7cbf, 2026-11-30
- Implementation session(s): 0b9b6674-70fa-49f8-86c4-bddb95cc4fc6, 2026-11-30;
  9821fd7d-1884-413c-80dd-9b0bd4c4b66d, 2026-11-30 (issue #148, Spanish translation,
  written in our own words from the module's exported terms)
- Reused code: none copied. The module extends OCA's `mail_gateway` and
  `mail_gateway_whatsapp` (AGPL-3, odoo-addon-mail_gateway_whatsapp 19.0.1.0.1.1) by
  inheritance and overrides, and calls Odoo Community (LGPL-3) through its public
  methods. Some overrides replace an OCA method as a whole (webhook handling, incoming
  messages, sending) and follow its structure, written anew.
- Licence: AGPL-3, because the module extends and imports AGPL-3 OCA code (spec 1.2,
  question Q1).
- Encountered forbidden material: none
