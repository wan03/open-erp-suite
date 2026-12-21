Ready-made sheet mappings for importing Dominican bank statement files with OCA's
`account_statement_import_sheet_file` (CSV and TXT) and
`account_statement_import_sheet_file_xlsx` (XLSX).

The module only adds data: two **templates** that follow the way Dominican bank files
are usually written. Dates are day/month/year (`02/02/2026`), amounts have a comma
between thousands and a dot before the decimals (`1,180.00`), and debits and credits are
seen from the bank's side.

- `Plantilla RD: columnas Débito y Crédito` is for files with separate `Debito` (money
  out) and `Credito` (money in) columns.
- `Plantilla RD: monto con signo` is for files with a single `Monto` column that is
  negative for money out.

Both templates also read `Fecha`, `Descripcion`, `Referencia` and `Balance`. Since they
read the running balance, every import fills in the opening and closing balances of the
statement.

The column names are generic. To import a particular bank's file, copy a template and
rename its columns to the headers of that file (see Usage).

No bank-specific mapping is included yet. Mappings for Banreservas, Banco Popular
Dominicano and Banco BHD will be added once each bank's export layout is described by a
source the project is allowed to use.
