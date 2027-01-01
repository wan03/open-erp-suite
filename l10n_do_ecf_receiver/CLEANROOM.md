# Clean-room record: l10n_do_ecf_receiver

- Spec: specs/l10n_do_ecf_receiver.md @ c35cf99f968cf3c1f14fa70cbad65f7fad33d753;
  revised @ f2edc2f08e5dc0c3e1e5bc1a101edf100e70c752 (issue #27, PR #36)
- Spec sources: specs/\_sources/l10n_do_ecf_receiver.md @
  c35cf99f968cf3c1f14fa70cbad65f7fad33d753 and f2edc2f08e5dc0c3e1e5bc1a101edf100e70c752
  (not read by the implementation sessions, as `standards/role-impl.md` requires)
- Spec session: 9f963bec-4fb8-4b18-befd-5d9e7a4afa33, 2026-11-24; revision:
  e06fa8a4-03f0-4740-ad16-3564b340307f, 2026-11-30
- Implementation session(s): 43707db6-b680-485a-8a01-4f72718d3567, 2026-11-28;
  edc5d62f-a011-4443-9a23-e3c7c2577250, 2026-11-30 (fixes of issue #31);
  ae108fc0-4783-468e-a5c2-bb395b22ec3d, 2026-11-30 (fixes of issue #99, which records
  two maintainer decisions on R40/R43 that the spec does not yet state);
  b383a006-f7f7-4cd3-b2ea-39bfe958c342, 2026-11-30 (issue #145: Spanish translations in
  `i18n/es.po`, written from the module's own strings and the DGII terms its spec cites;
  no Odoo translation or documentation was copied);
  26f43643-a0f1-4c32-9dae-9bca463952ee, 2026-12-31 (issue #256: a system administrator
  without accounting rights can save the settings; the R23 limits stay closed to them.
  Written from Community's `res.config.settings` in `base`, no spec change)
- Reused code: none copied. Signing, XML-DSig verification, XML parsing, DGII
  authentication and tokens, the directory lookup, the inbound authentication and
  approval services and the XSDs are called from this repository's `l10n_do_ecf`
  (LGPL-3). The 606 fields (fiscal number, modified fiscal number, expense type) are
  this repository's `l10n_do_dgii_formats` (LGPL-3), a dependency. The rate-limit log
  follows the pattern of Odoo Community's `auth_totp` (LGPL-3), as the spec suggests; no
  code was copied from it. Reading a chunked request body from the WSGI environ follows
  Community's `bus` websocket code, which reaches the environ the same way.
- Test-only dependency: `xmlsec` (MIT, bundles libxmlsec1, MIT), already used by
  `l10n_do_ecf`'s tests, verifies every signature the tests check and signs the
  suppliers' test documents.
- Encountered forbidden material: none
