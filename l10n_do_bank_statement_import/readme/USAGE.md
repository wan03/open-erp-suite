**Adapting a template to your bank's file**

1. Open *Accounting > Configuration > Statement Sheet Mappings* and search for
   `Plantilla RD`.
2. Open the template that matches your file: *columnas Débito y Crédito* when money in
   and money out are in two columns, *monto con signo* when there is one signed amount
   column.
3. Use *Duplicate* and give the copy the bank's name. Edit the copy rather than the
   template, so the template stays available as a reference.
4. In the copy, replace each column name with the header written in your bank's file,
   letter for letter (capitals and accents included). Columns may be in any order, and
   columns the mapping does not name are ignored. If the file has lines before the
   header row (account number, period, …), raise *Header lines skip count* to include
   them; set *Footer lines skip count* for total lines at the end.
5. On the bank journal, set the copy as the default sheet mapping, so the import
   wizard proposes it every time.

**Debit and credit: which column goes where**

A bank statement is written from the bank's side: a *débito* takes money out of your
account and a *crédito* puts money in. OCA's mapping has a *Debit amount column*, whose
values become money in, and a *Credit amount column*, whose values become money out.
The template therefore puts the file's `Credito` column in the *Debit amount column*,
and the file's `Debito` column in the *Credit amount column*. This is on purpose; keep
it in your copy.

Example: the row `03/02/2026,Comision manejo de cuenta,COM-0001,150.00,,"11,030.00"` has
150.00 under `Debito`. It becomes a statement line of **-150.00**, and the balance after
it is 11,030.00. The sign written in the file does not matter: `150.00` and `-150.00`
under `Debito` both give -150.00.

**Known limitations**

These come from the OCA import modules or from Odoo Community, not from this module:

- **Negative amounts in parentheses** such as `(150.00)` are read as positive amounts.
  Use the debit/credit template, or a file with a minus sign.
- **Accents in CSV files.** The file's encoding is guessed, not taken from the mapping.
  A UTF-8 file without a byte-order mark that has only a few accented letters can come
  out with garbled descriptions (`DepÃ³sito`). The templates' column names have no
  accents, so the import itself still works.
- **CSV files saved as Windows-1252 / Latin-1** may be refused as an unsupported file
  when an accented letter appears near the top of the file. Save CSV files as "CSV
  UTF-8" in your spreadsheet program, or import the `.xlsx` file instead.
- **Importing the same file twice creates two statements.** The templates have no
  transaction id column, so already imported lines are not recognised. Check the
  journal's statements before importing again.
- **Empty cells in XLSX files** give the text `None` as description or reference, and a
  completely empty row between data rows makes the import fail. Delete empty rows
  before importing.
- **Files listed newest first.** The opening balance is taken from the first row of the
  earliest date. When a newest-first file has several rows on its earliest date, the
  opening and closing balances come out wrong. Sort such files oldest first before
  importing.
- **Old Excel 97–2003 files** (`.xls`) are not read. Save them as `.xlsx` or CSV.

**Bank-specific mappings**

None is shipped yet. None of the banks publishes a description of its statement file
that the project could use, and mappings are not built from guesses or customers' real
files. They will be added to this module as each bank's layout becomes documented.
