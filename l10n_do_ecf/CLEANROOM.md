# Clean-room record: l10n_do_ecf

- Spec: specs/l10n_do_ecf.md @ f783f0b73674ec2adcc4bc9823dd1a8ab63676ae (R104-R114 and
  acceptance tests 31-40: global discounts and surcharges, spec issue #47, PR #59; Q28
  as settled 2026-11-30), @ 772c7c2e2830bc741ba266d1329db1622a798488 (R70a.9: the
  buyer's RNC in organizationIdentifier or a bare serialNumber, maintainer decision of
  2026-11-30), @ 117e32eafb2dff1463ad09eed071439cbbcbfb78 (R70a.1-R70a.6, R70a.8:
  per-company roots, signing and receipt times, key usage, maintainer decisions of
  2026-11-28/29); @ 495d09b67ecf596212e415579afdc7e306c6b048 (R70a: RNC match only with
  a trusted CA chain, maintainer decision of 2026-11-26), @
  17bfaa89962c0257eda581c7737f38d293d25345 (R70a and R70b, maintainer decision of
  2026-11-25); the rest as at 09374db1439a54c64a7d3f06b710a762043b88ab
- Spec sources: specs/\_sources/l10n_do_ecf.md @
  09374db1439a54c64a7d3f06b710a762043b88ab (not read by the implementation sessions, as
  `standards/role-impl.md` requires)
- Spec session: 88ed2b2c-cb9d-4748-947c-51374164f92b, 2026-11-23; section D1 (R104-R114)
  was written for spec issue #47 and merged in PR #59, whose session id the merge commit
  does not record
- Implementation session(s): 5486d9bf-796d-488e-a257-d0a6d8a8b7cb, 2026-11-24;
  75545eec-5b86-4eec-b2da-de85bd091345, 2026-11-26 (fixes of issue #11: signatures,
  R70a/R70b, sending after commit, transport errors, MontoTotal);
  b24400b4-8be1-4ff4-b481-7895edfaa059, 2026-11-28 (issue #18: trusted CA roots for
  R70a); 0f3a3f5a-4511-4400-96da-bc6cec7ccd30, 2026-11-30 (issue #30: R70a revised,
  R70a.9); 06753713-c926-4a5e-af2e-c72cb0a9d7bd, 2026-11-30 (issue #66: global discounts
  and surcharges, R104-R114)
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
