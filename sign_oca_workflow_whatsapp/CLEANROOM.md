# Clean-room record: sign_oca_workflow_whatsapp

- Spec: specs/sign_oca_workflow.md @ 820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7
  (implementation phase I5: section N, the WhatsApp parts of R37, R49, R50 and R80, and
  acceptance tests 71 to 75)
- Spec sources: specs/\_sources/sign_oca_workflow.md @
  820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 6ecebdb2-2e02-4882-9f0c-c7c0bc4f13f4, 2026-12-31
- Spec amendment (#311): the text of R50, R133, R140 records the decisions the
  maintainer wrote in issue #311. The implementation session wrote it from that issue
  only; no source was read.
- Implementation session(s): b6ed62e9-fbc2-4f9e-918e-9ee5d45f2b29, 2026-12-31;
  a66fba8f-16a1-4c88-8e01-02b389b3a111, 2026-12-31 (follow-up #311)
- Reused code: none copied. The module extends this repository's `sign_oca_workflow` and
  `mail_gateway_whatsapp_document` (AGPL-3) and OCA's `mail_gateway_whatsapp` (AGPL-3)
  by inheritance and calls their methods (`_whatsapp_post`, `_whatsapp_error`,
  `_whatsapp_block_reason`, `_whatsapp_receive_status`). It uses Odoo Community's
  `_phone_format` (`phone_validation`, LGPL-3). The tests reuse the fake Meta of
  `mail_gateway_whatsapp_document`'s tests by import.
- Licence: AGPL-3, because the module depends on and extends AGPL-3 modules.
- Encountered forbidden material: none
