# Clean-room record: sale_sign_oca_workflow

- Spec: specs/sign_oca_workflow.md @ 820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7
  (implementation phase I6: requirements R122 to R128, and R115 to R121 of the generic
  part as they apply to quotations; acceptance tests 63 to 68)
- Spec sources: specs/\_sources/sign_oca_workflow.md @
  820c240e36a3e9ed82e0fe4c289e9cf3098bdfa7 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 6ecebdb2-2e02-4882-9f0c-c7c0bc4f13f4, 2026-12-31
- Spec amendment (#311): the text of R123 records the decisions the maintainer wrote in
  issue #311. The implementation session wrote it from that issue only; no source was
  read.
- Implementation session(s): f594e6bd-3fa8-481c-a0d7-01c7dbf6b18e, 2026-12-31;
  a66fba8f-16a1-4c88-8e01-02b389b3a111, 2026-12-31 (follow-up #311)
- Reused code: none copied. The module extends Odoo Community's `sale` (LGPL-3) and our
  `sign_oca_workflow` (AGPL-3) by inheritance only, and calls their methods (the
  quotation report, `_has_to_be_signed`, `_has_to_be_paid`, `_validate_order`).
- Licence: AGPL-3, because the module depends on and extends `sign_oca_workflow`
  (AGPL-3), which extends OCA's `sign_oca` (AGPL-3).
- Encountered forbidden material: none
