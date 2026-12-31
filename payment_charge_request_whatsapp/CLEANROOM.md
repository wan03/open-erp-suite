# Clean-room record: payment_charge_request_whatsapp

- Spec: specs/payment_charge_request.md @ a72b195d42c05c244b4cd723e84a843079a0e317 (step
  4 of section 0.5: section K, R97 to R99a; the Data and Screens entries of step 4; the
  settings table of R100 for who may change them; acceptance tests 66 and 67), with the
  requirements of specs/mail_gateway_whatsapp_document.md it refers to (WA R10 to R16,
  R20 to R22, R26, R32 to R34, R41, R42 and section 10.1)
- Spec sources: specs/\_sources/payment_charge_request.md @
  a72b195d42c05c244b4cd723e84a843079a0e317 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: c3dce7f1-a243-40f6-b35a-700c74820cc7, 2026-12-31
- Implementation session(s): 6c9090f7-8e74-4e07-b48a-22654680c02e, 2026-12-31
- Reused code: none copied. The module extends this repository's
  `payment_charge_request` (LGPL-3) and `mail_gateway_whatsapp_document` (AGPL-3) by
  inheritance, and calls OCA's `mail_gateway` and `mail_gateway_whatsapp` (AGPL-3) and
  Odoo Community's `mail` and `phone_validation` (LGPL-3) through their methods. The
  tests reuse the fake Meta of `mail_gateway_whatsapp_document`'s tests and the common
  data of `payment_charge_request`'s tests.
- Licence: AGPL-3, because the module depends on AGPL-3 modules
  (`mail_gateway_whatsapp_document`, OCA's `mail_gateway_whatsapp`), as the spec says
  (section 0.5, Q12).
- Encountered forbidden material: none
