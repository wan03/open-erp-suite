# Clean-room record: mail_gateway_whatsapp_helpdesk

- Spec: specs/mail_gateway_whatsapp_helpdesk.md @
  a6b788787c2a535977c1035f1d33343fd4f3bc84 (section 12, step 2: R1–R5 without R5's legal
  check, R10–R15, R20–R27, R30–R34, R53 `create_contact` only, R60–R63; steps 3 to 6:
  R40–R46, R50–R57, R5, R70–R76)
- Spec sources: specs/\_sources/mail_gateway_whatsapp_helpdesk.md @
  a6b788787c2a535977c1035f1d33343fd4f3bc84 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 9465d44b-1c94-4550-8e95-df008bf96439, 2026-12-31
- Implementation session(s): e3396456-2473-4d7e-bdf5-5565a9a54ff7, 2026-12-31 (issue
  #274, step 2); 3615c387-e1e9-4f75-9e3e-d87035e722c8, 2026-12-31 (issue #286, steps 3
  to 6)
- Reused code: none copied. The module extends `mail_gateway_whatsapp_document` (this
  repository), OCA's `mail_gateway`, `mail_gateway_whatsapp` and `helpdesk_mgmt`
  (AGPL-3, odoo-addon-helpdesk_mgmt 19.0.1.5.2) by inheritance and overrides, and calls
  Odoo Community (LGPL-3) through its public methods.
- Licence: AGPL-3, because the module extends AGPL-3 OCA models (spec 1.1).
- Translation: the Spanish catalogue (`i18n/es.po`) is written in our own words from the
  module's exported terms and the texts of the spec.
- Encountered forbidden material: none
