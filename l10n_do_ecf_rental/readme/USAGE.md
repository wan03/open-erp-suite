Charge invoices and deposit invoices are posted as any other invoice and get their e-CF
from `l10n_do_ecf`.

To settle a deposit backed by a fiscal document, open the deposit and click _Settle
deposit_. When the settlement date is more than 30 days after the deposit invoice and
that invoice carries ITBIS, the wizard warns that the credit note does not return the
ITBIS, shows the amount, and the difference borne by the company. On confirmation the
credit note (e-CF 34) is made without the ITBIS, the difference is posted to the account
of settlement differences, and the customer is refunded everything not applied.
