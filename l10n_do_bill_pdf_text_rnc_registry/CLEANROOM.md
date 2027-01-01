# Clean-room record: l10n_do_bill_pdf_text_rnc_registry

- Spec: specs/l10n_do_bill_pdf_text.md @ c182767e70cbd896f0ed96a1122caa44a312c36f (spec
  issue #301; this module is its `l10n_do_bill_pdf_text_rnc_registry`, step I7: R30)
- Spec sources: specs/\_sources/l10n_do_bill_pdf_text.md @
  c182767e70cbd896f0ed96a1122caa44a312c36f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cca190df-090d-431d-8c75-9f150429c6d4, 2026-12-31
- Implementation session: 1e554525-449b-4453-a2a2-3d9d0402c6fe, 2027-01-01 (issue #337)
- Reused code: none copied. The module extends this repository's
  `l10n_do_bill_pdf_text` and calls `l10n_do_rnc_registry`'s lookup (R12), both LGPL-3,
  by inheritance and through their methods.
- Spanish translations (`i18n/es.po`): the spec's texts tables and the implementer's
  own translations; no Odoo translation or documentation was copied.
- Test data: the spec's fictional numbers and names (appendix B), generated at test
  time; no record of DGII's list.
- Encountered forbidden material: none
