# Clean-room record: sign_oca_workflow

- Spec: specs/sign_oca_workflow.md @ 820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7
  (implementation phases I1 to I4: sections A to M without the WhatsApp bridge, the
  quotation and the contract modules; the Data section and acceptance tests 1 to 62)
- Spec sources: specs/\_sources/sign_oca_workflow.md @
  820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 6ecebdb2-2e02-4882-9f0c-c7c0bc4f13f4, 2026-12-31
- Spec amendment (#311): the text of R45, R50, R78 records the decisions the maintainer
  wrote in issue #311. The implementation session wrote it from that issue only; no
  source was read.
- Implementation session(s): 57cafba8-18c3-4468-a19d-ce0baa2437a2, 2026-12-31;
  a66fba8f-16a1-4c88-8e01-02b389b3a111, 2026-12-31 (follow-up #311)
- Reused code: none copied. The module extends OCA's `sign_oca` (AGPL-3) by inheritance
  only: its models, its portal controller and its signer page (patched, not copied). It
  calls Odoo Community's `mail`, `portal` and `web` (LGPL-3) through their methods, and
  uses `reportlab` and Odoo's PDF tools (`odoo.tools.pdf`), which Odoo Community already
  ships, to draw the signature pages.
- Licence: AGPL-3, because the module depends on and extends `sign_oca` (AGPL-3).
- Encountered forbidden material: none
