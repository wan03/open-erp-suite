---
module: l10n_do_bank_statement_import
status: ready
spec_session: 66312ef7-5f01-48f0-9cbe-66ccbd7b6730
date: 2026-11-30
---

# Dominican bank statement sheet mappings

## Purpose

Dominican companies get their bank movements out of online banking as spreadsheet or CSV
files and reconcile them in the suite. OCA's `account_statement_import_sheet_file` (with
`account_statement_import_sheet_file_xlsx`) imports such files, but only once someone
has described the file's layout in a **sheet mapping**: which column holds the date, the
amounts, the balance, and how dates and numbers are written. Survey item P4
(`specs/oca-replacements.md`, A6) asks for a data-only module that ships ready-made
mappings for the statement exports of Banreservas, Banco Popular Dominicano and Banco
BHD. The users are the accountants who import statements, and the person who sets up the
bank journals.

**What this version covers.** The issue allows only public format descriptions, or
fictional sample files built from them. As of 2026-11-30, **none of the three banks
publishes a description of its statement export that this session could find or read**
(section E and sources §3). This spec therefore defines:

1. the module, its dependencies and its tests;
2. two **Dominican templates** (our design): mappings that use Dominican date and number
   conventions and the bank-side sign convention. A user copies one and renames its
   columns to match the bank's file;
3. the rule and the checklist for adding a bank's own mapping later, through an
   amendment to this spec, once a permitted source describes that bank's layout (Q1–Q4).

Requirements are numbered R1…R40. "(our design)" marks behaviour that no allowed source
prescribes and that this spec chose. "(OCA)" marks behaviour that comes from the OCA
modules this module depends on, read in their 19.0 source (sources §1). This module does
not change that behaviour. The spec states it because the acceptance tests depend on it.
"(measured)" marks a fact measured on 2026-11-30 by running Community or OCA code on the
fictional files of this spec (sources §4).

### Terms used in this spec

| Term              | Meaning                                                                                                                                                                                                         |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Mapping           | One record of OCA's model `account.statement.import.sheet.mapping`. It describes one file layout.                                                                                                               |
| Template          | One of the two mappings this module ships (section B). Its column names are our design and match no particular bank.                                                                                            |
| Bank mapping      | A mapping named after one bank whose layout comes from a permitted source (section E). This version ships none.                                                                                                 |
| Bank-side signs   | The bank's point of view, as printed on bank statements: a **débito** takes money out of the customer's account and a **crédito** puts money in.                                                                |
| Book-side signs   | The company's books and the suite's statement lines: money **in** is a positive statement-line amount, money **out** is negative.                                                                               |
| OCA field names   | OCA's mapping fields `amount_debit_column` ("Debit amount column") and `amount_credit_column` ("Credit amount column"). OCA makes values in the first **positive** and values in the second **negative** (R16). |
| Import            | Running OCA's import wizard (`account.statement.import`) on a bank journal with a file and a mapping.                                                                                                           |
| Fixture A, B, C … | The fictional files of the acceptance tests, given byte for byte in "Acceptance tests".                                                                                                                         |

## Behaviour

### A. Module and dependencies

- **R1.** The module's technical name is `l10n_do_bank_statement_import`. Its manifest
  has version `19.0.1.0.0`, `license` `"LGPL-3"`, `author`
  `"open-erp-suite contributors"`, `development_status` `"Alpha"` (our design: it rises
  to Beta when the first bank mapping ships), `category` `"Accounting/Localizations"`,
  and `website` set to the repository URL.
- **R2.** It depends on `account_statement_import_sheet_file` and
  `account_statement_import_sheet_file_xlsx` and on nothing else. These are the OCA
  modules pinned in the `do-accounting` profile (survey §5.1, releases 19.0.2.0.3.4 and
  19.0.2.0.0.3). Both are AGPL-3. This module depends on them as modules and copies no
  code from them, so it stays LGPL-3 (`standards/licences.md`). It does **not** depend
  on `l10n_do` (our design: the mappings are useful to any company that banks in the
  Dominican Republic, whatever chart it uses).
- **R3.** The module is **data only**. It has no Python models, wizards, controllers,
  JavaScript or views, and it adds no Python or system dependency. Its `__init__.py` is
  empty. Its only data file is `data/account_statement_import_sheet_mapping.xml`.
- **R4.** The mappings are loaded with `noupdate="1"` (our design). A user's edits to a
  shipped template survive module updates. USAGE nevertheless tells users to duplicate a
  template before editing it (R33).
- **R5.** Mappings are global. OCA's mapping model has no company field, so every
  company of the database sees the same mappings (OCA).
- **R6.** The implementer adds a row for the module to `docs/module-names.md`
  (`standards/naming.md` rule 5): "Sheet-import mappings (templates now, bank layouts
  later) for Dominican bank statement files." If
  `distribution/profiles/do-accounting.toml` exists when the module is implemented, the
  module is added to that profile and to the catalogue as the distribution spec says. If
  it does not exist yet, nothing is added.

### B. The two Dominican templates (our design)

- **R7.** The module ships exactly two mappings, with these XML ids and values. Every
  OCA field not listed keeps OCA's default or stays empty.

  | OCA field                 | `mapping_do_debit_credit`                 | `mapping_do_signed_amount`      |
  | ------------------------- | ----------------------------------------- | ------------------------------- |
  | `name`                    | `Plantilla RD: columnas Débito y Crédito` | `Plantilla RD: monto con signo` |
  | `delimiter`               | `comma`                                   | `comma`                         |
  | `quotechar`               | `"`                                       | `"`                             |
  | `file_encoding`           | `utf-8`                                   | `utf-8`                         |
  | `float_thousands_sep`     | `comma`                                   | `comma`                         |
  | `float_decimal_sep`       | `dot`                                     | `dot`                           |
  | `timestamp_format`        | `%d/%m/%Y`                                | `%d/%m/%Y`                      |
  | `no_header`               | false                                     | false                           |
  | `header_lines_skip_count` | `1`                                       | `1`                             |
  | `footer_lines_skip_count` | `0`                                       | `0`                             |
  | `skip_empty_lines`        | true                                      | true                            |
  | `offset_column`           | `0`                                       | `0`                             |
  | `timestamp_column`        | `Fecha`                                   | `Fecha`                         |
  | `description_column`      | `Descripcion`                             | `Descripcion`                   |
  | `reference_column`        | `Referencia`                              | `Referencia`                    |
  | `amount_type`             | `distinct_credit_debit`                   | `simple_value`                  |
  | `amount_column`           | empty                                     | `Monto`                         |
  | `amount_debit_column`     | `Credito`                                 | empty                           |
  | `amount_credit_column`    | `Debito`                                  | empty                           |
  | `balance_column`          | `Balance`                                 | `Balance`                       |
  | `amount_inverse_sign`     | false                                     | false                           |

- **R8.** _Why these values (our design):_
  1. Dates are day/month/year with a four-digit year, and amounts use a comma for
     thousands and a dot for decimals (`1,180.00`). These are the usual Dominican
     conventions (general knowledge).
  2. Column names have **no accents**. OCA guesses the encoding of a CSV file and does
     not use the mapping's encoding (R21). A guess that goes wrong changes accented
     header names, the header then no longer matches, and the import fails. Plain-ASCII
     header names avoid that failure.
  3. The debit/credit template follows **bank-side signs**, because the template stands
     for files from a bank. The file's `Debito` column (money out) is put in OCA's
     `amount_credit_column`, and its `Credito` column (money in) in OCA's
     `amount_debit_column`. This crossing is deliberate. It is the most likely mistake
     when a user builds a mapping by hand from OCA's field labels, which is a reason to
     ship it ready-made.
  4. Both templates read a `Balance` column, so an import sets the statement's opening
     and closing balances (R19). A sign mistake then shows up as a difference between
     the computed and the real closing balance.
- **R9.** The **debit/credit template** reads files whose header row is exactly
  `Fecha,Descripcion,Referencia,Debito,Credito,Balance`. Columns may come in any order
  and extra columns are ignored, because OCA finds columns by header name (OCA).
- **R10.** The **signed-amount template** reads files whose header row holds `Fecha`,
  `Descripcion`, `Referencia`, `Monto` and `Balance`, in any order. A positive `Monto`
  is money in and a negative `Monto` is money out.

### C. Importing with a template

All of section C is OCA behaviour, measured on the fixtures. The acceptance tests check
it because the templates' values are chosen to produce it.

- **R11.** _Where:_ the user imports from a bank journal's import action (OCA
  `account_statement_import_file`), chooses a sheet mapping in the wizard's "Sheet
  mapping" field, and uploads the file. If the journal has a default sheet mapping (OCA
  field `default_sheet_mapping_id` on `account.journal`), the wizard opens with it
  already selected (OCA).
- **R12.** _Currency:_ every line is imported in the journal's currency, or in the
  company's currency when the journal has none (OCA). The templates have no currency
  column, so no line is dropped for being in another currency.
- **R13.** _One statement per file:_ an import creates one bank statement on the
  journal. It holds one line per data row, sorted by date. The sort is stable, so rows
  with the same date keep their order in the file. Lines are created in that order with
  `sequence` 1, 2, 3 … (OCA). The statement's date is left to Community, which computes
  it from the lines. The tests do not check it. Its name is
  `<journal code>: <file name>` (OCA).
- **R14.** _Line values:_ each line's date is the row's `Fecha`, its label
  (`payment_ref`) is the row's `Descripcion`, and its reference (`ref`) is the row's
  `Referencia`. An empty `Descripcion` in a CSV file gives the label `N/A` (OCA).
- **R15.** _Numbers:_ before an amount is read, every character other than digits, `+`,
  `-`, comma and dot is removed, then the commas, which are thousands separators here,
  are removed. So `1,180.00`, `RD$1,180.00` and `RD$ 1,180.00` all read as 1180.00. A
  cell with no digit at all reads as 0. Parentheses are dropped, so `(150.00)` reads as
  **+150.00**. The templates do not handle negative amounts written in parentheses (OCA;
  listed in USAGE, R33).
- **R16.** _Amounts with the debit/credit template:_ let _c_ be the value read from
  `Credito` and _d_ the value read from `Debito`.
  - If both cells are non-empty, the line amount is |_c_| − |_d_|.
  - If only `Credito` has a value, the amount is |_c_|. If only `Debito` has a value,
    the amount is −|_d_|.

  The sign written in the file does not matter: a `Debito` of `150.00` and a `Debito` of
  `-150.00` both give −150.00 (OCA, measured).

- **R17.** _Amounts with the signed-amount template:_ the amount is `Monto` as written,
  with its sign (OCA).
- **R18.** _Empty rows:_ CSV rows whose cells are all empty, and blank lines, are
  skipped (OCA `skip_empty_lines`).
- **R19.** _Balances:_ the statement's opening balance is the `Balance` of its first
  line (after the sort of R13) minus that line's amount. Its real closing balance
  (`balance_end_real`) is the `Balance` of its last line (OCA). When the file is
  consistent and the signs are right, the computed closing balance (`balance_end`)
  equals the real closing balance.
- **R20.** _XLSX:_ the same mapping reads `.xlsx` files (OCA
  `account_statement_import_sheet_file_xlsx`). The parser is chosen from the file's
  content, not its name. Only the workbook's active sheet is read. The header is row 1.
  Date cells are accepted, and so are text cells written `dd/mm/yyyy`. Number cells are
  accepted, and so are text cells written as in R15 (measured).
- **R21.** _Encoding of CSV files:_ OCA ignores the mapping's `file_encoding` for CSV
  and decodes with the encoding that the `chardet` library guesses (OCA). Measured with
  `chardet` 4.0.0:
  - a file in UTF-8 **with a byte-order mark** is always decoded correctly;
  - a file in UTF-8 without a byte-order mark that holds only one or two accented
    letters may be guessed as ISO-8859-1, and its accents then come out wrong
    (`DepÃ³sito`).

  Header matching is not affected, because the template headers are plain ASCII (R8).

- **R22.** _Missing column:_ if the file's header row lacks a column that the mapping
  names, the import stops with an error. No statement is created. The error text
  includes the missing column name (OCA: "Bad file/mapping: 'Fecha' is not in list").
- **R23.** _No data rows:_ a file with a header row and no data rows creates no
  statement, and the wizard stops with OCA's error for files that bring nothing new
  (OCA).
- **R24.** _Re-importing:_ the templates have no transaction-id column, so OCA cannot
  recognise lines it has already imported. Importing the same file twice creates two
  statements (OCA). USAGE warns about this (R33). Using `Referencia` as the transaction
  id was rejected (our design): banks may repeat a reference on several lines, such as a
  transfer and its fee, and OCA would then silently drop the later ones.

### D. Inherited limitations (documented, not fixed here)

These come from OCA or Community, not from this module. The module stays data-only (R3),
so it cannot fix them. USAGE lists them (R33), and Q7 and Q10 propose fixes upstream.

- **R25.** _Windows-1252 / Latin-1 CSV files:_ Community's `guess_mimetype` classifies a
  file as text only when its first 1024 bytes decode as UTF-8, unless the system library
  `libmagic` is installed (Community `odoo/tools/mimetypes.py`). Without `libmagic`, a
  CSV saved in Windows-1252 with an accented letter in its first 1024 bytes is not
  recognised as CSV, and OCA refuses it ("Unsupported sheet type"). The same file with
  its first accented letter after byte 1024 imports correctly, and its accents are
  decoded correctly as ISO-8859-1 (measured, in the OCA CI image, which has the
  `python-magic` package but not `libmagic`). The advice in USAGE is to save CSV files
  as UTF-8 ("CSV UTF-8" in spreadsheet programs) or to import the `.xlsx` file.
- **R26.** _XLSX empty cells:_ OCA's XLSX reader turns an empty cell into the text
  `None`. An empty `Referencia` cell therefore gives the reference `None`, and an empty
  `Descripcion` gives the label `None`. An empty amount cell reads as 0, which is the
  intended result. A completely empty row **between** data rows makes the import fail,
  because its date reads as `None` (OCA, measured).
- **R27.** _Row order and the opening balance:_ R19 assumes the rows of the first date
  are oldest first. With a file listed newest first and several rows on its earliest
  date, the opening balance comes out wrong by the amounts of the other rows of that
  date, and so does the real closing balance for the latest date (OCA). A bank mapping
  for a newest-first export must say how it handles this (E-checklist item 9).
- **R28.** _Legacy `.xls` files_ (Excel 97–2003) are not read. OCA's
  `account_statement_import_sheet_file_xls` reads them, but it is not pinned in the
  suite (Q8).

### E. Bank mappings

- **R29.** This version ships **no bank mapping**. No mapping that the module ships has
  a name containing `Banreservas`, `Reservas`, `Popular` or `BHD`.
- **R30.** _What was looked for, and found (sources §3):_

  | Bank                            | Public description of the statement export                                                                                                                                                                                                                            | Status   |
  | ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
  | Banco de Reservas (Banreservas) | None found. `banreservas.com` refuses automated requests ("Access Denied"). A third-party help article (EC-TEK, 2022) says the account inquiry offers a CSV export. A broker's guide (Parval, 2023) shows a PDF export. Neither gives columns, separators or formats. | Open: Q1 |
  | Banco Popular Dominicano        | None found. `popularenlinea.com` serves a bot challenge to automated requests, including the business-banking and "Extracto Bancario" pages and the user manual. Parval's guide shows only printing to PDF.                                                           | Open: Q2 |
  | Banco BHD                       | None found. `bhd.com.do` is readable. Its business pages and its public account operating manual (December 2023) say statements are e-mailed monthly and can be downloaded in Internet Banking, but give no file format. Parval's guide shows only printing to PDF.   | Open: Q3 |

- **R31.** _How a bank mapping is added later:_ a spec session amends this spec, in a PR
  that the maintainer approves. The amendment adds a subsection E.n for the bank,
  answering every item of the checklist below from a permitted source (Q4) recorded in
  `specs/_sources/l10n_do_bank_statement_import.md`. It also adds fictional fixtures and
  acceptance tests for that bank. Then an implementation session adds the mapping record
  (XML id `mapping_do_<bank>`, for example `mapping_do_banreservas_csv`) and its tests.
  No bank mapping is added from memory, from a real customer file, or from a guess.
- **R32.** _Checklist for a bank layout_ (each item gets a value and its source):
  1. channel and product: personal or business online banking, the menu path, and the
     account types covered;
  2. file type: CSV/TXT, XLSX or XLS, and whether the "Excel" download is really an XLSX
     file (an HTML or XLS file would need other handling);
  3. encoding and byte-order mark, for CSV;
  4. delimiter and text qualifier;
  5. lines before the header: how many, and what they contain (account number, holder,
     period);
  6. exact header text of each column, including accents and capitals;
  7. date format, and whether the time of day is included;
  8. number format: thousands and decimal separators, currency symbol, and how negative
     numbers are written (minus sign, parentheses, a separate D/C column);
  9. sign convention (bank-side or book-side), and the row order (oldest or newest
     first);
  10. lines after the data (totals, closing balance), and how many there are;
  11. whether a running balance column exists, and whether it is filled on every row;
  12. whether a unique transaction id column exists, and whether it is safe to use for
      duplicate detection (R24);
  13. how USD and EUR accounts differ, if they do.

### F. Documentation and tests

- **R33.** `readme/` holds `DESCRIPTION.md`, `USAGE.md` and `CONTRIBUTORS.md`, in our
  own words. USAGE explains:
  1. how to duplicate a template, rename its columns to the bank file's headers, and set
     the copy as the journal's default sheet mapping;
  2. the sign convention of R8 item 3, with one worked row;
  3. the limitations of R15 (parentheses), R21 (accents in UTF-8 without a BOM), R24
     (re-import), R25 (save CSV as UTF-8), R26 (XLSX empty cells), R27 (newest-first
     files) and R28 (`.xls`);
  4. that no bank-specific mapping ships yet, and why.
- **R34.** The module has a `CLEANROOM.md` as `standards/clean-room.md` §5 requires. It
  names this spec and its sources file, the spec session
  `66312ef7-5f01-48f0-9cbe-66ccbd7b6730`, and the implementation session.
- **R35.** Tests are `TransactionCase` tests for acceptance tests 1–11 and one
  `HttpCase` tour for acceptance test 12. Each test cites the R-numbers it covers
  (`standards/testing.md`).
- **R36.** Every test file is built **in the test code**: CSV fixtures as Python byte
  strings, and the XLSX fixture with `openpyxl` (already required by the OCA XLSX
  module). No binary or sample file is committed, so no `ATTRIBUTION.md` row is needed
  (our design). If the implementer commits fixture files instead, each gets an
  `ATTRIBUTION.md` row as `standards/licences.md` requires.
- **R37.** Fixtures use only fictional data: the parties "Cliente Ficticio SRL" and
  "Suplidor Ficticio SRL", the RNC `199000005` (a fictional number that passes the check
  digit, see `specs/l10n_do_rnc_registry.md` R9), and made-up references. No real bank
  file, account number or customer data is used anywhere.
- **R38.** The tests run on a bank journal created by the test:
  - name `Banco Ficticio DOP`, code `BFIC`, type `bank`;
  - currency `base.DOP`, activated by the test;
  - a suspense account, as the OCA tests do;
  - no bank account number.

  Each import runs with `journal_id` in the context, as OCA's own tests do.

- **R39.** Tests assert amounts with two decimals (`assertAlmostEqual(..., places=2)` or
  `float_compare` with the currency's rounding).
- **R40.** The tests import with the context key
  `account_statement_import_sheet_file_test` **only** in acceptance test 8 (R22). There
  the key makes OCA re-raise the parser's original error, so the test can check the
  missing column's name. Every other test runs without the key, as a user would.

## Data

The module adds no model and no field. It adds two records of OCA's
`account.statement.import.sheet.mapping` (R7). Imports create Community
`account.bank.statement` and `account.bank.statement.line` records through OCA's wizard.
Journals reference a mapping through OCA's `account.journal` `default_sheet_mapping_id`.

## Acceptance tests

Fixture byte strings: lines end with CR LF (`\r\n`), the last line too, and the files
are UTF-8 without a byte-order mark unless the test says otherwise. "Template A" is
`mapping_do_debit_credit` and "template B" is `mapping_do_signed_amount`. Each test
starts on the journal of R38 with no statement.

**Fixture A** (`plantilla_debito_credito.csv`):

```text
Fecha,Descripcion,Referencia,Debito,Credito,Balance
02/02/2026,Deposito Cliente Ficticio SRL,DEP-0001,,"1,180.00","11,180.00"
03/02/2026,Comision manejo de cuenta,COM-0001,150.00,,"11,030.00"
05/02/2026,Transferencia a Suplidor Ficticio SRL RNC 199000005,TRF-0002,"2,500.00",,"8,530.00"
05/02/2026,Deposito cheque 000123,DEP-0003,,"12,345.67","20,875.67"
```

**Fixture B** (`plantilla_monto.csv`):

```text
Fecha,Descripcion,Referencia,Monto,Balance
10/02/2026,Deposito Cliente Ficticio SRL,DEP-0010,"RD$1,180.00","1,180.00"
11/02/2026,Comision bancaria,COM-0011,-150.00,"1,030.00"
```

**Fixture C** (`acentos.csv`, UTF-8 **with** byte-order mark `EF BB BF`):

```text
Fecha,Descripcion,Referencia,Debito,Credito,Balance
02/02/2026,Depósito Cliente Ficticio SRL,DEP-0001,,"1,180.00","11,180.00"
03/02/2026,Comisión por manejo de cuenta,COM-0001,150.00,,"11,030.00"
```

1. (R1, R2, R3, R5, R7, R29) _Install._ After installing the module, the records
   `l10n_do_bank_statement_import.mapping_do_debit_credit` and
   `l10n_do_bank_statement_import.mapping_do_signed_amount` exist. Every field listed in
   R7 has exactly the value in R7's table. The module's data contains no other mapping
   (search mappings by the module's `ir.model.data` entries: exactly 2). No mapping with
   a name matching `Banreservas`, `Reservas`, `Popular` or `BHD` (case-insensitive)
   belongs to the module.
2. (R9, R11, R13, R14, R15, R16, R19) _Debit/credit CSV._ Import fixture A with template
   A. Result: one statement on `BFIC`, named `BFIC: plantilla_debito_credito.csv`, with
   4 lines. Their `sequence` values are 1–4 (OCA numbers lines in creation order).
   Sorted by `sequence`, the lines are as follows. Community's default order for
   statement lines is newest first, so the test must sort explicitly.

   | #   | Date       | Label (`payment_ref`)                               | `ref`    | Amount   |
   | --- | ---------- | --------------------------------------------------- | -------- | -------- |
   | 1   | 2026-02-02 | Deposito Cliente Ficticio SRL                       | DEP-0001 | 1180.00  |
   | 2   | 2026-02-03 | Comision manejo de cuenta                           | COM-0001 | -150.00  |
   | 3   | 2026-02-05 | Transferencia a Suplidor Ficticio SRL RNC 199000005 | TRF-0002 | -2500.00 |
   | 4   | 2026-02-05 | Deposito cheque 000123                              | DEP-0003 | 12345.67 |

   `balance_start` = 10000.00, `balance_end_real` = 20875.67, `balance_end` = 20875.67,
   and the sum of line amounts = 10875.67.

3. (R10, R15, R17, R19) _Signed-amount CSV._ Import fixture B with template B. Result:
   one statement with 2 lines of amounts 1180.00 (label `Deposito Cliente Ficticio SRL`,
   ref `DEP-0010`) and -150.00 (label `Comision bancaria`, ref `COM-0011`), total
   1030.00, `balance_start` = 0.00, `balance_end_real` = 1030.00, `balance_end` =
   1030.00.
4. (R16) _Minus sign in the Debito column._ Fixture A with the third field of rows 2 and
   3 changed to `-150.00` and `"-2,500.00"`, imported with template A, gives exactly the
   lines and balances of test 2.
5. (R18) _Blank lines._ Fixture A with an empty line (just `\r\n`) inserted after the
   header and another between rows 2 and 3, imported with template A, gives exactly the
   lines and balances of test 2.
6. (R20) _XLSX._ Build with `openpyxl` a workbook whose active sheet has row 1 = the six
   header names of fixture A, and rows 2–5 = fixture A's rows, with these cell types:
   - `Fecha` as date cells (`datetime(2026, 2, 2)` and so on);
   - `Descripcion` and `Referencia` as text;
   - `Debito`, `Credito` and `Balance` as number cells (`1180.0`, `11180.0` …);
   - the empty amount cells left empty.

   Import it as `plantilla_debito_credito.xlsx` with template A. Result: the same 4
   lines (dates, labels, refs, amounts) and the same balances as test 2.

7. (R21) _Accents, UTF-8 with BOM._ Import fixture C with template A. Result: 2 lines
   with labels `Depósito Cliente Ficticio SRL` and `Comisión por manejo de cuenta`,
   amounts 1180.00 and -150.00, `balance_start` = 10000.00 and `balance_end_real` =
   11030.00.
8. (R22, R40) _Wrong header._ Fixture A with its header's first field changed from
   `Fecha` to `Fecha Transaccion`, imported with template A. The import raises an error
   whose text contains `Fecha`. With the test context key of R40 it is the parser's
   `ValueError`. Without it, it is a `UserError`. Check both variants. No statement is
   created on `BFIC`.
9. (R23) _Header only._ A file holding only fixture A's header line, imported with
   template A, raises `UserError`, and no statement is created on `BFIC`.
10. (R11) _Default mapping._ Set `BFIC`'s `default_sheet_mapping_id` to template A. An
    import wizard created with `journal_id` = `BFIC` in its context has
    `sheet_mapping_id` = template A. Importing fixture A through it, without setting the
    mapping by hand, gives the result of test 2.
11. (R9, R31, R33 item 1) _Adapting a copy._ Duplicate template A. In the copy, set:
    - `name` = `Copia de prueba`;
    - `timestamp_column` = `Fecha Valor`;
    - `description_column` = `Concepto`;
    - `reference_column` = `Documento`;
    - `amount_credit_column` = `Retiros`;
    - `amount_debit_column` = `Depositos`;
    - `balance_column` = `Saldo`.

    Import this file with the copy:

    ```text
    Saldo,Fecha Valor,Documento,Concepto,Retiros,Depositos
    "5,000.00",01/03/2026,DEP-0100,Deposito Cliente Ficticio SRL,,"5,000.00"
    "4,750.00",02/03/2026,COM-0101,Comision transferencia,250.00,
    ```

    Result: 2 lines of 5000.00 and -250.00, `balance_start` = 0.00 and
    `balance_end_real` = 4750.00. Template A itself is unchanged: its `timestamp_column`
    is still `Fecha`.

12. (R7, R11) _Tour: the accountant finds the templates._ Logged in as a user with the
    accounting administrator rights, the tour:
    1. opens OCA's "Statement Sheet Mappings" list (action
       `account_statement_import_sheet_file.action_statement_import_sheet_report_mappings`);
    2. searches `Plantilla RD` and sees exactly two rows,
       `Plantilla RD: columnas Débito y Crédito` and `Plantilla RD: monto con signo`;
    3. opens the first row;
    4. sees `%d/%m/%Y` in the timestamp format field, `Credito` in the debit amount
       column field and `Debito` in the credit amount column field.

## Integrations

None. The module talks to no bank or service. Online bank feeds for Dominican banks
remain out of scope until a bank documents a public API (survey A7, Q4 there).

## Out of scope

- Any bank-specific mapping until a permitted source describes the layout (R29–R32).
- Code changes to OCA's or Community's import behaviour (R25–R28). These are proposed
  upstream in Q7 and Q10.
- PDF statements. They are the format third-party guides show most often for these
  banks, but extracting tables from a PDF is not sheet import.
- Online bank feeds, and payment files for the banks (survey P8, a separate spec).
- Setting a default mapping on journals automatically, and creating bank journals.
- Reconciliation rules for typical Dominican bank charges (for example the 0.15 % tax on
  electronic transfers and cheques). These could be a later reconciliation-model data
  module, but no source was gathered for them here.

## Open questions

Each has a default that the implementation follows if nobody answers.

- **Q1. Banreservas layout.** No public description of Banreservas' CSV or Excel export
  was found, and its site refuses automated requests. Can the maintainer supply a
  permitted source (Q4) for the export of Banreservas' personal and/or business online
  banking? _Default: Banreservas has no mapping. The templates are the way to import its
  files until an amendment adds one (R31)._
- **Q2. Banco Popular layout.** As Q1. In addition, Popular advertises an "Extracto
  Bancario" service for business customers, a daily file of account movements for
  reconciliation. This session saw it only as a search-result summary, because the page
  serves a bot challenge. If that service has a published layout (for example a fixed
  layout or SWIFT MT940), it may be a better target than the online-banking export.
  _Default: as Q1._
- **Q3. BHD layout.** As Q1. BHD's site is readable, but nothing on it describes an
  export format. _Default: as Q1._
- **Q4. What counts as a permitted source for a bank layout.** The issue allows "public
  format descriptions or fictional sample files built from them". Two more kinds of
  source would unblock Q1–Q3:
  - (a) a saved copy of a public bank page that blocks automated access, which the
    maintainer attaches to the issue;
  - (b) a layout description that a customer or the maintainer writes from their own
    export: the header line copied exactly and the formats described, with every data
    value invented.

  Are (a) and (b) permitted? _Default: (a) yes, recorded in the sources file with its
  sha256 and who provided it. (b) only with the maintainer's written approval on the
  issue, recorded as the source, and never a real file committed._

- **Q5. Ship the templates now?** This version holds only the two templates. That is
  useful, because it sets the conventions and the sign crossing, but it is less than P4
  asked for. _Default: implement it now and add banks by amendment._
- **Q6. Template names in Spanish.** OCA's mapping name is a plain text field, not
  translatable, so one language has to be chosen. _Default: Spanish, as in R7, because
  the module is for Dominican companies._
- **Q7. Windows-1252 CSV files (R25).** Dominican users may well save CSV files from
  Excel in Windows-1252. Without `libmagic`, such files are refused when an accented
  letter appears in the first 1024 bytes. Options:
  - (a) report it to OCA `bank-statement-import`, so that the parser uses the chosen
    mapping's encoding when one is chosen;
  - (b) install `libmagic1` in the suite image (distribution spec). This session could
    not test it, because the CI image lacks the library;
  - (c) add code to this module, which would end its data-only status.

  _Default: (a), plus the USAGE advice of R25. (b) is left to the distribution spec's
  owner._

- **Q8. Legacy `.xls` files.** Some bank portals' "Excel" downloads may be `.xls`. Add
  `account_statement_import_sheet_file_xls` (released 19.0.2.0.0.2, AGPL-3, needs
  `xlrd`) to the pins and depend on it? _Default: no, until a bank layout (R32 item 2)
  shows an `.xls` export._
- **Q9. Development status.** _Default: `Alpha` while only templates ship; `Beta` with
  the first bank mapping._
- **Q10. XLSX empty cells read as `None` (R26).** _Default: report to OCA
  `bank-statement-import` as an upstream issue. It does not block this module._
