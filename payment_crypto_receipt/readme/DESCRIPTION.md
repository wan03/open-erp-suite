Records in the crypto sub-ledger of `account_crypto_ledger` what a customer paid in
crypto assets through a payment provider.

Community books such a payment as money in the document's currency. With this module,
once the provider's transaction is done and Community has posted and reconciled its
payment, each coin payment the provider reports becomes a receipt movement: a lot at the
place mapped for the asset and network, its cost at the processor's price, and one
journal entry that clears the payment's outstanding line.

- **Several payments** for one transaction (partial payments, several networks or
  assets) give one receipt and one lot each, in a single entry.
- **Processor fees** kept before crediting the business are an expense, never held.
- **Network-cost surcharges** paid by the customer are income; anything else paid in
  excess is an outstanding credit of the customer; a shortfall of one cent per payment
  is a rounding difference. A larger shortfall waits.
- **Refunds** a provider makes in crypto assets clear the refund payment the same way,
  with their gain or loss.
- **The customer's payment never depends on the crypto side.** When the receipt cannot
  be recorded (no place for the asset, no accounting policy, amounts that do not agree,
  a locked period, the processor not answering), the payment stays as Community made it,
  the transaction is flagged with the reason, the treasury managers get an activity, and
  a job retries every hour. A provider payment is never recorded twice.

The module defines what a provider module returns for each transaction; the modules for
BTCPay Server and Binance Pay are separate. Labels and messages ship in Spanish.
