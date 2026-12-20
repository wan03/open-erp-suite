# Clean-room record: l10n_do_rnc_registry_dgii_formats

- Spec: specs/l10n_do_rnc_registry.md @ baa60dce894f1d741a106e2f6aa7c8ed3f074814
- Spec sources: specs/\_sources/l10n_do_rnc_registry.md @
  baa60dce894f1d741a106e2f6aa7c8ed3f074814 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: a4e13bca-a3ac-4bc0-a360-953f4c31563f, 2026-11-30
- Implementation session(s): 181ecf7f-035b-403c-9b91-d8fe566e6eb3, 2026-11-30 (issue
  #77)
- Reused code: none. Written from the spec, from Odoo Community 19.0 (LGPL-3:
  `base_vat`'s `check_vat_do`, `ir.cron`'s progress API, `account.move`) and from this
  repository's `l10n_do_dgii_formats` (LGPL-3), read for its report and finding models.
  The check-digit rules are written from the spec's R9 and R10; python-stdnum
  (LGPL-2.1+, already required by Community) is used only for its exception lists.
- Test data: fictional numbers and names of the spec's acceptance tests (R80), generated
  at test time; no record of DGII's list.
- Encountered forbidden material: none
