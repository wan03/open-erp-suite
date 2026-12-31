# Clean-room record: payment_btcpayserver_crypto_receipt

- Spec: specs/payment_crypto_treasury.md @ dd5012b304bbcb3e203bdefb57545d4d720eb0c8
  (module M6: R49, R50 of section E.4, R87 of section J, R5 and R89 of section K, the
  Data section, acceptance tests 17, 19, 20, 21 and 37; spec issue #219)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  dd5012b304bbcb3e203bdefb57545d4d720eb0c8 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): 7f8b8e00-cc01-409c-a503-9488d316dac7, 2026-12-31 (issue
  #291)
- Reused code: none copied. The module extends `payment_crypto_receipt` (its contract
  `_crypto_receipt_lines`), `account_crypto_ledger` (the hook `_crypto_source_rows`, in
  the format of `account_crypto_reconcile`) and the provider of `payment_btcpayserver`
  (its server address, store id and key) through inheritance, and Odoo Community 19.0
  (LGPL-3) views `payment.payment_provider_form` by way of `payment_crypto_receipt`. The
  Greenfield API paths and fields are those the spec names. The BTCPay payment method ids
  that the network test lists are those of `payment_btcpay_coins`' data file (this
  repository). `pyproject.toml` follows the other modules of this repository.
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpayserver`
  (`standards/licences.md`); its other dependencies are LGPL-3.
- Encountered forbidden material: none
