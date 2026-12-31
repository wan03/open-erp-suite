Connects `account_crypto_conversion` to a Kraken spot account, so that the conversion
rules can sell received crypto assets there.

- **Markets**: reads Kraken's assets and pairs, finds the market of each crypto asset
  for each currency the account sells into, with its minimum quantity, steps, price
  decimals and status (_Actualizar mercados_).
- **Sales**: a sale is a limit order at the reference price less the largest deviation
  allowed, "immediate or cancel", with the fee taken in the currency received, and the
  conversion's client reference. In dry run Kraken only validates the order.
- **Following an order**: reads the order and its trades until it is final; an order
  whose answer was unclear is never sent again but looked up by its client reference.
- **Errors**: Kraken's error texts become the error codes of the conversion engine.
  Errors after which the order may exist are looked up, never resent; only errors that
  prove Kraken refused the order end the conversion.
- **Key check**: reads the key's permissions; a key that can withdraw or use Earn never
  trades.
- **Reconciliation**: reads the account's ledger for `account_crypto_reconcile`.
- **No path out**: the connector can call only thirteen Kraken endpoints, none of which
  moves funds out of the account.
