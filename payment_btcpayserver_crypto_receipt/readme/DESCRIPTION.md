Connects the BTCPay Server payment provider to the crypto sub-ledger of
`account_crypto_ledger`.

- **Receipts.** When a BTCPay transaction is done, the module asks the store's BTCPay
  Server what was paid on the invoice: each settled payment, its crypto asset, its network
  (Bitcoin on-chain, Lightning, Monero, USDT on Tron, Ethereum, Polygon, BNB Smart Chain or
  Liquid), the rate of the invoice and the network-cost surcharge.
  `payment_crypto_receipt` books each payment as a receipt at the place mapped for its
  asset and network.
- **Reconciliation.** A statement of a place that a BTCPay provider uses gets its rows
  from BTCPay (_Obtener de la fuente_): the settled payments of the period and, for the
  on-chain Bitcoin wallet, its confirmed transactions and its confirmed balance.
- **Read only.** The module only reads invoices, payments and the wallet, with GET
  calls. It can use a key of its own that has nothing but the two read permissions.
- **The customer's payment never waits for it.** If BTCPay does not answer, the payment
  is booked as usual and the crypto receipt waits, with the reason, until it can be
  recorded.

The module installs by itself when the BTCPay provider and the crypto receipts are both
installed. Labels and messages ship in Spanish.
