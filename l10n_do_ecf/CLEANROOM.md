# Clean-room record: l10n_do_ecf

- Spec: specs/l10n_do_ecf.md @ 495d09b67ecf596212e415579afdc7e306c6b048 (R70a: RNC match
  only with a trusted CA chain, maintainer decision of 2026-11-26), @
  17bfaa89962c0257eda581c7737f38d293d25345 (R70a and R70b, maintainer decision of
  2026-11-25); the rest as at 09374db1439a54c64a7d3f06b710a762043b88ab
- Spec sources: specs/\_sources/l10n_do_ecf.md @
  09374db1439a54c64a7d3f06b710a762043b88ab (not read by the implementation sessions, as
  `standards/role-impl.md` requires)
- Spec session: 88ed2b2c-cb9d-4748-947c-51374164f92b, 2026-11-23
- Implementation session(s): 5486d9bf-796d-488e-a257-d0a6d8a8b7cb, 2026-11-24;
  75545eec-5b86-4eec-b2da-de85bd091345, 2026-11-26 (fixes of issue #11: signatures,
  R70a/R70b, sending after commit, transport errors, MontoTotal);
  b24400b4-8be1-4ff4-b481-7895edfaa059, 2026-11-28 (issue #18: trusted CA roots for
  R70a)
- Reused code: none. The signing approach (lxml C14N plus the `certificate` module's
  `_sign`) follows the pattern of Odoo Community's `l10n_es_edi_facturae/xml_utils.py`,
  and the chart-template presets and post-init hook follow `l10n_es_edi_verifactu` (both
  LGPL-3); no code was copied from them.
- Third-party files: DGII's e-CF XSDs in `data/xsd/dgii/` (unmodified) and
  `data/xsd/patched/` (three minimal fixes), copied from `specs/l10n_do_ecf/xsd/`; see
  `data/xsd/README.md`. `data/xsd/SHA256SUMS-dgii` lists their hashes.
- Certification-path checks (R70a) use OpenSSL through pyOpenSSL (Apache-2.0), which is
  already an Odoo 19.0 requirement; no code was copied from it.
- Test-only dependency: `xmlsec` (MIT, bundles libxmlsec1, MIT) verifies and makes XML
  signatures in the tests; production code does not import it.
- Encountered forbidden material: none
