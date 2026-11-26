This module builds the monthly data files that Dominican taxpayers send to DGII
(Dirección General de Impuestos Internos) from the posted accounting of Odoo Community:

- **606**: purchases of goods and services, with the ITBIS and ISR the company withheld;
- **607**: sales, with the withholdings made by customers;
- **608**: pre-electronic fiscal numbers (NCF) the company voided;
- **609**: payments for services abroad.

For each company, format and month it keeps a period report. Generating the report
computes every row from posted invoices, bills, credit and debit notes and their
payments, checks each row and the report as a whole, and shows every problem on screen
with a link to the record to fix. When nothing blocks the file, the pipe-delimited text
file is built in DGII's layout and attached to the report, ready to be uploaded in
DGII's Oficina Virtual. A report marked as sent is locked; corrections go into a new
version, which lists what changed.

It works with `l10n_do_ecf`: documents numbered with an e-NCF are reported in 606 with
that number and are listed apart from 607, because DGII receives them as e-CF.
