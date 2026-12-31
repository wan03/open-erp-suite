# Clean-room record: account_crypto_conversion_kraken

- Spec: specs/payment_crypto_treasury.md @ ba8cd8e0cc5bc60f225559554ff5427b8262c8fe
  (module M4: section H.5, R68-R74, with F.2, F.3, R55-R60, R65, R66, R82, R89 and
  acceptance tests 39-47)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  ba8cd8e0cc5bc60f225559554ff5427b8262c8fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): b2b4e8e9-8713-4f1d-8fb8-0839141c1050, 2026-12-31
- Reused code: none copied. The module extends `account_crypto_conversion` and
  `account_crypto_ledger` of this repository through their documented extension points.
  The signature uses Python's standard `hmac`, `hashlib` and `base64`; requests go
  through `account_crypto_conversion`'s `_crypto_http_request`. Kraken's request and
  answer shapes, error strings, permission names and the signature test vector come from
  the spec only. `pyproject.toml` follows the other modules of this repository.
- Licence: LGPL-3; the only dependency is `account_crypto_conversion` (LGPL-3).
- Encountered forbidden material: none
