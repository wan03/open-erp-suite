**Configuring**

- Taxes carry the attributes the returns need, under the DGII fields of the tax form:
  the IT-1 sales class of sale ITBIS, the column and row of purchase ITBIS in Anexo A
  section IX, the IT-1 box of ITBIS withholdings, and the IR-17 line of ISR
  withholdings (or a treaty country and income type for the R9C annex). The `l10n_do`
  taxes come preset. Only accounting managers change them.
- _Settings › Invoicing › DGII returns IT-1 and IR-17_ holds the journal and accounts of
  the closing entries and the default destination of deductible ITBIS.

**Filing a month**

1. Send the 606 and 607 (and 609 when needed) of the month with `l10n_do_dgii_formats`.
2. Go to _Accounting › Reporting › DGII returns_, create a return (IT-1 or IR-17) for
   the period (`AAAAMM`) and click _Compute_.
3. Read the boxes by form and section; the list button of a box opens the documents
   or journal items that make it up. Type the manual boxes (for example payments on
   account) and, for the IT-1, the manual other operations of Anexo boxes 9 and 10.
4. Fix the errors listed under _Findings_ and compute again. _Print_ gives a PDF and
   _Export_ a CSV file with every box.
5. Type the figures in DGII's Oficina Virtual. An accounting manager then clicks _Mark
   as filed_ (with the OFV receipt number) and _Post closing entry_.
6. To rectify a filed month, click _New version_: the new version lists the boxes that
   changed, and its closing entry reverses the previous one.
