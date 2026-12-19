# Clean-room record: l10n_do_mis_reports

- Spec: specs/l10n_do_mis_reports.md @ 156fb04a94afd1ccb1937d72878c7f25e1831b20
- Spec sources: specs/\_sources/l10n_do_mis_reports.md @
  156fb04a94afd1ccb1937d72878c7f25e1831b20 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: b3927959-210e-4bae-9f8c-842145d1e8e6, 2026-11-30
- Implementation session(s): b54abf58-1009-45d5-8243-fa5af61e40f0, 2026-11-30
- Reused code: none copied. The templates are data for OCA's `mis_builder` (AGPL-3,
  odoo-addon-mis_builder 19.0.1.2.2.3), built with its documented accounting expressions
  (`bale`, `bali`, `balp`, `balu`, account domains, move-line filters) and previewed and
  exported with its own actions. The models extend Odoo Community (LGPL-3)
  `account.journal`, `account.account` and `account.account.tag` by inheritance. The
  account codes are those of Community's `l10n_do` chart (LGPL-3), as listed in the
  spec's appendices.
- Third-party data: DGII's IR-2 box numbers and names of annexes A-1 and B-1, as
  restated in the spec's Appendices B and C; NIIF para PYMES line structure as restated
  in Appendix A.
- Generated files: `data/*.xml` and `i18n/es.po` are written by
  `tools/l10n_do_mis_reports/generate_templates.py` and `build_es_po.py` from tables
  that restate the spec's appendices.
- Licence: AGPL-3, because the module depends on AGPL-3 `mis_builder`
  (`standards/licences.md`).
- Encountered forbidden material: none
