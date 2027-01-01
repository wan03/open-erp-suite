Compares what a source reports for a crypto place (a BTCPay Server store, a Binance Pay
balance, an exchange account, or any file a source exports) with the movements of the
crypto sub-ledger of `account_crypto_ledger`, and records how each difference was
resolved.

- **Statements**: one per place, source and period (from, to, in UTC), with the lines
  the source reports, the balance it gives at the end (optional) and a state (draft,
  reconciled).
- **Getting lines**: from a source that a connector or provider module plugs into the
  place (hook `account.crypto.place._crypto_source_rows`), or by importing a CSV file
  with a saved column template (delimiter, decimal mark, date format, time zone, column
  names and a map of kind values). A row already imported for the place is skipped, also
  when it has no reference; a malformed row is refused with its row number and the
  reason, never guessed (a quantity with more decimals than the crypto asset has, a
  number written with the other decimal mark, a time that does not exist in the time
  zone…).
- **Matching**: first by reference (the fills of one exchange order as a group), then by
  amount and time (exactly one movement with the same signed quantity within 48 hours,
  proposed to a person), otherwise the line is missing in the books. A reference found
  on several movements is never matched by itself: a person chooses. Movements of the
  period that the source does not report are listed apart. Money rows are totalled per
  currency and compared with the money journal.
- **Actions**: confirm or reject a proposal, explain a line with a note, create the
  missing movement with the ledger's wizards (prefilled from the line), or correct a
  movement whose quantity differs (it is cancelled and posted again in one step, when
  the ledger allows the cancellation).
- **Closing**: a statement is marked as reconciled only when every line is matched or
  explained, every movement missing in the source has a note and every balance
  difference is zero or explained. Matched movements then show the statement.

Reconciling never changes a posted movement or a journal entry by itself.
