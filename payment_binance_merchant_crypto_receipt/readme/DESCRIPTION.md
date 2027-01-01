Connects the Binance Pay payment provider (`payment_binance_merchant`) to the crypto
sub-ledger of `account_crypto_ledger`.

- **Receipts.** When a Binance Pay transaction is done, the module asks Binance Pay for
  the order (the order query): the crypto asset and amount the business is credited in,
  the commission Binance keeps, and when it was paid. `payment_crypto_receipt` books a
  receipt of the amount less the commission at the place mapped for the asset, and the
  commission as an expense. The price is the one the provider used to turn the
  document's amount into the order's amount. An order in money (a currency of the books)
  is not a crypto receipt.
- **Reconciliation.** A statement of a place that a Binance Pay provider uses gets one
  row per paid Binance Pay transaction of the period from Binance Pay (_Obtener de la
  fuente_). Refunds and the balance come by importing a file.
- **The customer's payment never waits for it.** If Binance Pay does not answer, the
  payment is booked as usual and the crypto receipt waits, with the reason, until it can
  be recorded.

The module installs by itself when the Binance Pay provider and the crypto receipts are
both installed. Labels and messages ship in Spanish.
