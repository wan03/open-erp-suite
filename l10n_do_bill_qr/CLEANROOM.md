# Clean-room record: l10n_do_bill_qr

- Spec: specs/l10n_do_bill_pdf_text.md @ c182767e70cbd896f0ed96a1122caa44a312c36f (spec
  issue #301; this module is its `l10n_do_bill_qr`, step I5: R1, R31, R32)
- Spec sources: specs/\_sources/l10n_do_bill_pdf_text.md @
  c182767e70cbd896f0ed96a1122caa44a312c36f (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cca190df-090d-431d-8c75-9f150429c6d4, 2026-12-31
- Implementation session: b6ef571d-200c-4269-a9c0-09d79d8f97d7, 2027-01-01 (issue #319)
- Reused code: none. The finder calls `pypdf` (BSD-3-Clause), `zxing-cpp`
  (Apache-2.0), Pillow (MIT-CMU, with Odoo Community) and, when installed, `pypdfium2`
  through their public interfaces; nothing was copied from them. The DGII address rules
  come from the spec (R32) and from this repository's issuer spec (R84, R89, R42).
- Test-only tools: the fixtures are made at test time by `tests/fixtures/make_fixtures.py`
  with `reportlab`, `qrcode` and Pillow, which come with Odoo Community. All data are
  fictional.
- Encountered forbidden material: none
