# Clean-room record: payment_binance_merchant_crypto_receipt

- Spec: specs/payment_crypto_treasury.md @ dd5012b304bbcb3e203bdefb57545d4d720eb0c8
  (module M7, named after the Binance Pay provider module `payment_binance_merchant`
  (open question Q8): R51 of section E.5, R88 of section J, R5 and R89 of section K, the
  Data section, acceptance test 18; spec issue #219)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  dd5012b304bbcb3e203bdefb57545d4d720eb0c8 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): 7f8b8e00-cc01-409c-a503-9488d316dac7, 2026-12-31 (issue
  #291)
- Reused code: none copied. The module extends `payment_crypto_receipt` (its contract
  `_crypto_receipt_lines`), `account_crypto_ledger` (the hook `_crypto_source_rows`, in
  the format of `account_crypto_reconcile`) and `payment_binance_merchant` (its signed
  call `_binance_post`, its error messages and its order fields) through inheritance.
  `pyproject.toml` follows the other modules of this repository.
- Licence: LGPL-3; dependencies `payment_binance_merchant`, `payment_crypto_receipt` and
  `account_crypto_reconcile` (LGPL-3, this repository).
- Encountered forbidden material: none
