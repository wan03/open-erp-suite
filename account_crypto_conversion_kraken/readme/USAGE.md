Once the exchange account is set up (see _Configure_), the conversion engine of
`account_crypto_conversion` uses Kraken by itself; there is nothing more to do day to
day.

- On the exchange account, **Update markets** (_Actualizar mercados_) shows, for each
  place, the Kraken asset, the market for each money journal's currency, the minimums
  and whether the market is online. A conversion rule whose market is not online says
  _Kraken no ofrece BTC/USD para esta cuenta._ and sells nothing.
- In dry run, each conversion is validated by Kraken without being placed, and ends
  _Simulada_.
- Live, each conversion sends one limit order. Its fills, fees and the movement in the
  crypto ledger appear on the conversion once Kraken closes the order. If Kraken does
  not answer clearly, the conversion stays _Enviada_ and the next runs look for the
  order by its client reference; after ten minutes without finding it, the conversion
  fails and the quantity goes back to the queue.
- When Kraken answers that the key is invalid or that a permission is denied, the
  account goes back to dry run and nothing more is sent to Kraken until **Check
  permissions** passes. When Kraken refuses an order as too small or as malformed, the
  same queue is not sent again until it grows, the rule changes or Kraken's market
  changes, or someone presses **Retry** on the rule.
- After Kraken limits the number of calls, the connector makes no private call for that
  account for five minutes.
- Every call to Kraken is in the crypto log, without the key, the signature or the
  nonce.
