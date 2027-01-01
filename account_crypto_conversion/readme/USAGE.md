Conversions run by themselves: a scheduled action looks at the rules every five minutes
and right after a receipt of an asset set to convert. **Run now** (_Ejecutar ahora_) on a
rule runs it at once.

- _Crypto assets ‣ Conversions_ (_Conversiones_) lists every sale with its state: quote,
  sent, partly filled, filled, failed, cancelled, waiting for funds, daily limit reached
  or price moved. The form shows the fills, the fees, the movement posted in the crypto
  ledger and the log entries of the sale.
- A conversion whose answer from the exchange was unclear stays sent; the next run asks
  the exchange for it by its client reference and never sends it again.
- An order at the exchange that no conversion knows appears on the exchange account as
  an unknown order; review it at the exchange, then click **Mark unknown orders as
  reviewed**.
- Every call to the exchange, every check and every change request is in the crypto log,
  without keys.
- _Crypto assets ‣ Change requests_ lists the changes that wait for approval. The person
  who asked cannot approve; requests expire after seven days.
