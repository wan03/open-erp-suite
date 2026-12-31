Sells crypto assets that the company receives, on an exchange account, by rules the
business sets, and books each sale in the crypto ledger of `account_crypto_ledger`.

- **Exchange accounts**: one record per account at an exchange, with its API key and
  secret (only treasury administrators can read them; they are never shown, exported,
  logged or written in the chatter, but they are not encrypted in the database), its
  places and money journals, and the limits that bound every sale: largest and smallest
  sale, largest total per day, largest price deviation from the reference price, quote
  validity and attempts. A permission check reads what the key may do; a key that can
  withdraw, or whose withdrawal permission cannot be read and nobody has vouched for,
  never trades.
- **Conversion rules**: per crypto asset, what share of each receipt to sell, into which
  currency or other crypto asset, and when (on each receipt, above an amount, or on a
  schedule), with a minimum balance to keep. A queue keeps the exact quantity still to
  sell.
- **Conversions**: each sale keeps its quote, the reference price, the order reference
  at the exchange, every fill, the fees by asset and the movement it posted. A
  conversion is sent at most once: the client reference is saved before the order goes
  out, an unclear answer is never resent but looked up, and only one conversion per rule
  can be open at a time.
- **Safety switches**: nothing is sold unless every switch is on: real conversions for
  the company, the asset set to convert, the rule active, the exchange account active
  and out of dry run, a passed permission check of the day and every limit set.
- **Two-person rule**: changes to protected settings (keys, limits, switches, rules,
  policy confirmation) wait for another crypto treasury administrator to approve them.
- **Simulator**: a connector that answers like an exchange without any network, to try
  the whole flow and to test it.

Kraken and other exchanges come as separate connector modules.
