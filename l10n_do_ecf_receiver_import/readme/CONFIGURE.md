In Accounting › Configuration › Settings, section "Supplier e-CF import" (accounting
managers):

1. Switch on e-CF issuing (`l10n_do_ecf`) with a usable signing certificate: DGII's
   status query uses the company's DGII login. The reception service of
   `l10n_do_ecf_receiver` does not need to be on.
2. Switch on "Import suppliers' e-CF from files and e-mail" and set the number of files
   accepted per day from e-mail (2,000 by default).
3. Open the legal settings and choose how to treat consumer invoices (type 32) and the
   exchange rate of documents in another currency. Until a choice is made, files that
   depend on it wait. DGII-rejected documents are preset to "do not create the bill".
4. To receive e-mails, give the purchase journal an e-mail alias.

Two system parameters limit the work done while the user waits for an upload:
`l10n_do_ecf_receiver_import.inline_files` (10 files) and
`l10n_do_ecf_receiver_import.inline_seconds` (60 seconds). The rest is done by the
scheduled action "e-CF imports: queued files, e-mail drafts, purge".
