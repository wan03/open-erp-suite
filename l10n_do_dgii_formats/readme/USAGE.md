**Recording fiscal numbers**

1. On a vendor bill, type the NCF or e-NCF printed on the supplier's document in _Fiscal
   number (NCF)_. Dashes and spaces are removed and letters upper-cased.
2. On a credit or debit note created from its origin, _Modified fiscal number_ is filled
   with the origin's number; correct it if needed.
3. On a sale that is not issued as e-CF (a pre-printed form, for example), type its
   pre-electronic NCF in _Fiscal number (NCF)_.
4. The _DGII_ tab of a bill holds the 606 expense type (proposed from the products,
   their categories, the accounts or the supplier), an optional payment-method override,
   and the 609 service type and detail. A cancelled sale shows the 608 void date and
   void reason there.

**Configuring**

- Taxes have a _DGII category_ (and, for ITBIS, a treatment; for ISR withholdings, a
  withholding type). The `l10n_do` taxes come preset.
- Cash, bank and card journals have a _DGII payment method_.
- The 606 and 607 date a payment by the journal entry that settles the document. So that
  a payment is booked when it is registered, the module sets the company's _Outstanding
  Receipts_ or _Outstanding Payments_ account on each payment method of the bank and
  cash journals that has no outstanding account. It does this when the module is
  installed or upgraded, and when a journal or a payment method line is created. Payment
  methods for OCA payment orders are not changed. Leaving the account empty matters once
  OCA's `account_payment_batch_oca` is installed: payments of that method are then
  booked only when a bank statement line is matched with them, and until then the bills
  they pay show no payment date or withholdings in the 606.
- Products, product categories, accounts and suppliers may carry a default expense type.
  Suppliers abroad may carry a default 609 service type and detail, and a related-party
  flag. These defaults are for accounting managers.
- _Settings › Invoicing › DGII formats_ holds the consumer-invoice threshold for 607.

**Filing a month**

1. Go to _Accounting › Reporting › DGII formats_ and create a report: format and period
   (`AAAAMM`).
2. Click _Generate_. The _Problems_ tab lists every error and warning with a link to the
   record to fix; the _Rows_ button opens the rows with DGII's field names as columns,
   with filters for errors, warnings and withholding rows. _Totals_ shows the column
   sums and, for 606 and 607, a comparison with the tax lines of the ledger. For 607,
   _Consumer summary_ gives the figures DGII asks for at upload time and _e-CF sales_
   the electronic sales left out of the file.
3. Fix the errors and generate again. When no error is left, the file is attached:
   download it and upload it in DGII's Oficina Virtual.
4. An accounting manager clicks _Mark as sent_. To rectify a sent month, click _New
   version_, generate, and check the _Differences_ tab.
5. For 608, add the voided numbers that never became a document in Odoo under _Manual
   entries_.
