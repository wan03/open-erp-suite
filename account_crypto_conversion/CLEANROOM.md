# Clean-room record: account_crypto_conversion

- Spec: specs/payment_crypto_treasury.md @ ba8cd8e0cc5bc60f225559554ff5427b8262c8fe
  (module M3: sections F and G with the simulator, acceptance tests 23-36 and journey
  Tour C)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  ba8cd8e0cc5bc60f225559554ff5427b8262c8fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): 832157d8-f86b-4802-88fa-9d99d6a24214, 2026-12-31;
  4664aef0-e7d7-445c-a7cb-a9f54f285510, 2026-12-31 (issue #292)
- Issue #292 (2026-12-31), follow-up of #283, question 3: what the engine does after a
  final refusal of the exchange (a refused key or permission stops the account; a
  refused order holds its queue; insufficient funds keep their own state). The behaviour
  comes from the maintainer's answer in the issue; the spec is unchanged.
- Reused code: none copied. The module extends `account_crypto_ledger` of this
  repository through its documented extension points and Odoo Community 19.0 (LGPL-3) by
  inheritance (`res.company`, `mail.thread`, `mail.activity.mixin`, `ir.cron`). Sealing
  of keys uses Python's standard `hmac` and `hashlib`. `pyproject.toml` follows the
  other modules of this repository.
- Licence: LGPL-3; the only dependency is `account_crypto_ledger` (LGPL-3).
- Encountered forbidden material: none
