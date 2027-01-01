1. Under _Accounting ‣ Configuration ‣ Crypto assets ‣ Column templates_, describe the
   CSV file a source exports: delimiter, decimal mark, date format (Python `strptime`
   codes, `%z` when the file gives the offset from UTC), the time zone of its times, the
   column names and, when the file has a kind column, which value means which kind.
2. Under _Accounting ‣ Crypto assets ‣ Source reconciliation_, create a statement:
   place, source, period, and the balance the source reports at the end if you have it.
3. Click _Import file_ (or _Get from the source_ when a connector module serves the
   place). The message on the statement says how many lines were added, skipped or
   refused, and why.
4. Review the lines: _Confirm_ or _Reject_ proposals, _Create movement_ for what is
   missing in the books, _Correct_ a movement whose quantity differs, or _Explain_ the
   line. Write a note on each movement in the _Missing in the source_ tab, and on any
   balance difference.
5. Click _Mark as reconciled_.

Only crypto treasury managers change statements; crypto accountants read them.
