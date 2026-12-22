# Clean-room record: l10n_do_ecf

- Spec: specs/l10n_do_ecf_revocation.md @ ec9832d9d1a800c5552b1d50e7804f5d3619ba16
  (RV1-RV27, TV1-TV22: CRL revocation checks for trusted ACECF/ARECF signers, as revised
  in #44 with the maintainer decisions of 2026-11-30 on QV2, QV3 and QV4; QV5
  implemented at its default); specs/l10n_do_ecf.md @
  772c7c2e2830bc741ba266d1329db1622a798488 (R70a.9: the buyer's RNC in
  organizationIdentifier or a bare serialNumber, maintainer decision of 2026-11-30), @
  117e32eafb2dff1463ad09eed071439cbbcbfb78 (R70a.1-R70a.6, R70a.8: per-company roots,
  signing and receipt times, key usage, maintainer decisions of 2026-11-28/29); @
  495d09b67ecf596212e415579afdc7e306c6b048 (R70a: RNC match only with a trusted CA
  chain, maintainer decision of 2026-11-26), @ 17bfaa89962c0257eda581c7737f38d293d25345
  (R70a and R70b, maintainer decision of 2026-11-25); the rest as at
  09374db1439a54c64a7d3f06b710a762043b88ab
- Spec sources: specs/\_sources/l10n_do_ecf_revocation.md @
  ec9832d9d1a800c5552b1d50e7804f5d3619ba16 and specs/\_sources/l10n_do_ecf.md @
  09374db1439a54c64a7d3f06b710a762043b88ab (neither read by the implementation sessions,
  as `standards/role-impl.md` requires)
- Spec session: 88ed2b2c-cb9d-4748-947c-51374164f92b, 2026-11-23; revocation spec:
  4e798943-986a-498b-a619-e48225e5c6fe, 2026-11-30, revised by
  c3a42eb5-15f3-4aa8-ab60-e1fc6b606228, 2026-11-30
- Spec: specs/l10n_do_ecf.md @ 3b3f416816ffb2723d8a8b24fc246212fd2526fb (R115-R130,
  acceptance tests 41-49 and the related changes to R8-R12, R36, R67, R80: notes on
  types 41, 43 and 47 and CodigoModificacion 5, spec issue #50, PR #93; Q32-Q37 at their
  defaults), read as at d1c169cf1e6eaa21d67f91edc6ce53b9922c5fdf
- Spec: specs/l10n_do_ecf.md @ 08666cfd61f4da8e9bb26b7dba45510e86bb8d44 (R70a.5:
  extendedKeyUsage rule, R70a.9: single hyphens in the RNC, acceptance test 30.7 cases
  L12-L15; our design of 2026-11-30, issue #68; written by the maintainer)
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
- Spec: specs/l10n_do_ecf.md @ c9c7c481013ba14b64ada97ba1b236f5f6cfb737 (section D3,
  R131-R138: down-payment deductions, spec issue #162 merged in b2be2c6; section D4,
  R139-R145: the company's down-payment settings, spec #181 with the maintainer's
  decisions on issue #177 for Q38-Q41; R75 and the Data section as changed there;
  acceptance tests 51-60; Q42 at its decided default)
- Spec sources: specs/\_sources/l10n_do_ecf.md @
  c9c7c481013ba14b64ada97ba1b236f5f6cfb737 (not read by the implementation session)
- Spec session: 88ed2b2c-cb9d-4748-947c-51374164f92b, 2026-11-23; section D1 (R104-R114)
  was written for spec issue #47 and merged in PR #59, and section D2 (R115-R130) for
  spec issue #50 and merged in PR #93; neither merge commit records its session id.
  Section D3 (R131-R138) was merged for spec issue #162 and section D4 (R139-R145) in
  #181; their merge commits do not record a session id either. This implementation
  session wrote none of them.
- Implementation session(s): 5486d9bf-796d-488e-a257-d0a6d8a8b7cb, 2026-11-24;
  75545eec-5b86-4eec-b2da-de85bd091345, 2026-11-26 (fixes of issue #11: signatures,
  R70a/R70b, sending after commit, transport errors, MontoTotal);
  b24400b4-8be1-4ff4-b481-7895edfaa059, 2026-11-28 (issue #18: trusted CA roots for
  R70a); 0f3a3f5a-4511-4400-96da-bc6cec7ccd30, 2026-11-30 (issue #30: R70a revised,
  R70a.9); 610969ce-9164-4bf8-bb32-3ae8a2488d41, 2026-11-30 (issue #52: CRL revocation
  checks) R70a.9); 06753713-c926-4a5e-af2e-c72cb0a9d7bd, 2026-11-30 (issue #66: global
  discounts and surcharges, R104-R114); 13df37b7-f837-4bfd-80a5-d31ba2f29eca, 2026-11-30
  (issue #98: notes on 41, 43 and 47 and code 5, R115-R130);
  c2ddfb56-1445-4d6b-9a4c-1d9bd16e19af, 2026-11-30 (issue #68: R70a.5 extendedKeyUsage);
  198692eb-ce0e-456d-8a7b-43df33256c79, 2026-11-30 (issue #124: who gets the e-CF
  activities when the company has no accounting manager; the fallback order is the
  issue's, not the spec's); b383a006-f7f7-4cd3-b2ea-39bfe958c342, 2026-11-30 (issue
  #145: Spanish translations in `i18n/es.po`, written from the module's own strings and
  the DGII terms its spec cites; no Odoo translation or documentation was copied);
  f187cc1f-5c97-4b09-989b-a4ecdbc40393, 2026-11-30 (issue #159: e-mails checked against
  DGII's XSD pattern, R25);
  711e9058-5587-415f-9420-25ea660f3a1e, 2026-12-22 (issue #184: down payments, R131-R145;
  the Community down-payment flow was read in the `sale` module's source, LGPL-3,
  nothing copied)
- Reused code: none. The signing approach (lxml C14N plus the `certificate` module's
  `_sign`) follows the pattern of Odoo Community's `l10n_es_edi_facturae/xml_utils.py`,
  and the chart-template presets and post-init hook follow `l10n_es_edi_verifactu` (both
  LGPL-3); no code was copied from them.
- Third-party files: DGII's e-CF XSDs in `data/xsd/dgii/` (unmodified) and
  `data/xsd/patched/` (three minimal fixes), copied from `specs/l10n_do_ecf/xsd/`; see
  `data/xsd/README.md`. `data/xsd/SHA256SUMS-dgii` lists their hashes.
- Certification-path checks (R70a) use OpenSSL through pyOpenSSL (Apache-2.0), which is
  already an Odoo 19.0 requirement; no code was copied from it.
- CRL parsing and signature checks (revocation RV26) use the `cryptography` package
  (Apache-2.0/BSD), already an Odoo 19.0 requirement; no code was copied from it. CRLs
  are fetched with `requests` (Apache-2.0), also already required.
- Test-only dependency: `xmlsec` (MIT, bundles libxmlsec1, MIT) verifies and makes XML
  signatures in the tests; production code does not import it.
- Encountered forbidden material: none
