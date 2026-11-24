# Clean-room record: l10n_do_ecf

- Spec: specs/l10n_do_ecf.md @ 09374db1439a54c64a7d3f06b710a762043b88ab
- Spec sources: specs/\_sources/l10n_do_ecf.md @
  09374db1439a54c64a7d3f06b710a762043b88ab (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 88ed2b2c-cb9d-4748-947c-51374164f92b, 2026-11-23
- Implementation session(s): 5486d9bf-796d-488e-a257-d0a6d8a8b7cb, 2026-11-24
- Reused code: none. The signing approach (lxml C14N plus the `certificate` module's
  `_sign`) follows the pattern of Odoo Community's `l10n_es_edi_facturae/xml_utils.py`,
  and the chart-template presets and post-init hook follow `l10n_es_edi_verifactu` (both
  LGPL-3); no code was copied from them.
- Third-party files: DGII's e-CF XSDs in `data/xsd/dgii/` (unmodified) and
  `data/xsd/patched/` (three minimal fixes), copied from `specs/l10n_do_ecf/xsd/`; see
  `data/xsd/README.md`. `data/xsd/SHA256SUMS-dgii` lists their hashes.
- Encountered forbidden material: none
