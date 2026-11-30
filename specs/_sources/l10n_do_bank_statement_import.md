# Sources: l10n_do_bank_statement_import

Spec: `specs/l10n_do_bank_statement_import.md`. Spec session
`66312ef7-5f01-48f0-9cbe-66ccbd7b6730`, 2026-11-30 (issue #82, survey item P4).

Every source was read on 2026-11-30 (UTC). Hashes are sha256 of the bytes fetched, or of
the file in the checkout or the CI image named. HTML pages carry dynamic content, so
their hashes may not reproduce. They are recorded for completeness. "What was taken" is
one line on what the spec relies on. Nothing was copied into the spec verbatim except:

- OCA field names, selection values, XML ids and one OCA error text (R22), which the
  implementation must match;
- the names of the banks' online-banking menus that third-party guides mention, quoted
  in Q1–Q3 so the maintainer can judge them.

**Clean-room notes.** No Odoo Enterprise source, instance or third-party proprietary
module was searched for, opened or used. Some search results listed pages on
`apps.odoo.com` (third-party statement-import modules). None was opened. No bank's
online banking was logged in to, and no real customer file was used. Two bank sites
answered automated requests with bot protection (§3). That protection was **not**
circumvented. Those sites are recorded as unreadable.

## 1. OCA source (allowed source §1.3)

Repository `https://github.com/OCA/bank-statement-import`, branch `19.0`, commit
`813d49470afcd0422672d9a818ef73e3ae232dfc` (2026-11-26), shallow clone into a scratch
directory outside this repository.

| File (path in the repository)                                                              | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `account_statement_import_sheet_file/__manifest__.py`                                      | —                                                                  | Version 19.0.2.0.3, AGPL-3, depends on `account_statement_import_file` (R2).                                                                                                                                                                                                                                                                                                              |
| `account_statement_import_sheet_file/models/account_statement_import_sheet_mapping.py`     | `50d40046903996f1d58a70197c6e622dfd98b870ea866000f4d9aaf294541383` | Mapping fields, selections and defaults; `amount_type` values and their constraint; separators; no company field (R5, R7).                                                                                                                                                                                                                                                                |
| `account_statement_import_sheet_file/wizard/account_statement_import_sheet_parser.py`      | `b782febec79792aa0200bdce38995dcaaec6bc59cfb11a78c151da0e638a989d` | Parser choice by MIME type; header lookup by name (`header.index`); CSV encoding by `chardet` (mapping encoding unused); stable sort by date; opening/closing balance from the balance column; debit/credit arithmetic with `abs`; number cleaning; `payment_ref` fallback `N/A`; `unique_import_id` only from a transaction-id column; statement name (R9, R12–R19, R21, R22, R24, R27). |
| `account_statement_import_sheet_file/wizard/account_statement_import.py`                   | `dbabf41f8edcacabbd1ed980c9356cf991def5d3e2d49e372c39340eef86f509` | Default mapping from the journal; "Bad file/mapping" wrapping and the test context key `account_statement_import_sheet_file_test` (R11, R22, R40).                                                                                                                                                                                                                                        |
| `account_statement_import_sheet_file/models/account_journal.py`                            | `178fdd780bcd12b67aa35824c3dba10eb1271f259750a36f934f66cc25734c8c` | `default_sheet_mapping_id` on journals (R11).                                                                                                                                                                                                                                                                                                                                             |
| `account_statement_import_sheet_file/views/account_statement_import_sheet_mapping.xml`     | `ead268bfc54fde6b8509b62ffaa9d960d6912a05e7b499667603c709ef5c49b2` | Action `action_statement_import_sheet_report_mappings` and its menu under the accounting configuration (acceptance test 12).                                                                                                                                                                                                                                                              |
| `account_statement_import_sheet_file/demo/map_data_demo.xml`                               | `9f3ff809c855305f696ff488e08e94640b762013f159aa57dfb954e89eac4c9d` | How a mapping is declared as XML data (R3, R7). No values taken.                                                                                                                                                                                                                                                                                                                          |
| `account_statement_import_sheet_file/tests/test_account_statement_import_sheet_file.py`    | `46006542be4a7a70d8f7756b90db968604cc136f67709e4d8b04d1c4267791bb` | How OCA's tests build the journal (suspense account) and run the wizard with `journal_id` in context (R38).                                                                                                                                                                                                                                                                               |
| `account_statement_import_sheet_file/tests/fixtures/debit_credit_amount.csv`               | `cbe56805c17fed66946619e63aa4ae0afec49422921d16eca8a5a9087e3d026b` | With the test above: confirms that `amount_debit_column` values become positive and `amount_credit_column` values negative (R8 item 3, R16).                                                                                                                                                                                                                                              |
| `account_statement_import_sheet_file_xlsx/wizard/account_statement_import_sheet_parser.py` | `07ef700fe1fd86c14c4ddd572c53190bfd3f26e87b09454f71f25d0257e2bb5f` | Active sheet only; header row; date cells formatted with the mapping's format; every cell turned into text, so empty cells read `None` (R20, R26).                                                                                                                                                                                                                                        |
| `account_statement_import_sheet_file_xls/__manifest__.py`                                  | `a1a342da306be0a2df93894d4e6d39a520e67a8e7a48fa668dfa443c43b9dbe5` | The `.xls` reader exists, is AGPL-3 and needs `xlrd` (R28, Q8).                                                                                                                                                                                                                                                                                                                           |
| `account_statement_import_sheet_file_xls/wizard/account_statement_import_sheet_parser.py`  | `6b6f7b6c77b42364e93d9cce017d67fe9d9e8c70260b748cea47a0a81e3632d7` | It reads `application/vnd.ms-excel` files (Q8).                                                                                                                                                                                                                                                                                                                                           |
| `account_statement_import_file/wizard/account_statement_import.py`                         | `2793fed689ecfee3ab073a58415e051f37658eb54054825747772d7e61fff49c` | Journal and currency matching; a file without transactions creates no statement and ends in an error; duplicate filtering by `unique_import_id`; sequence numbering of lines (R12, R13, R23, R24).                                                                                                                                                                                        |
| `account_statement_import_base/models/account_journal.py`                                  | `924e531687c7314fb24f0c59f5cfccbaf65be4db1817998d132ceaa1a4470ca0` | How `unique_import_id` is prefixed with the journal (R24).                                                                                                                                                                                                                                                                                                                                |

**Pinned releases.** PyPI JSON API, read 2026-11-30:

| Distribution                                          | Version      | Wheel sha256                                                       |
| ----------------------------------------------------- | ------------ | ------------------------------------------------------------------ |
| `odoo-addon-account-statement-import-sheet-file`      | 19.0.2.0.3.4 | `ffd16ebefdd1d7775cdf043c471fa04e048fc075df7df37bc7457da4bec642d4` |
| `odoo-addon-account-statement-import-sheet-file-xlsx` | 19.0.2.0.0.3 | `67f4479ffac1a7867883479ee8aaaf9196d3d25e51e2b391632a4c77d264700c` |
| `odoo-addon-account-statement-import-sheet-file-xls`  | 19.0.2.0.0.2 | (not downloaded; version only, Q8)                                 |

The two wheels were unpacked and compared with the git commit above: the code, views,
data and tests are identical. Only translations, the README and packaging files were
excluded from the comparison. The facts of §1 therefore hold for the pinned versions.

## 2. Odoo Community source (allowed source §1.3)

Odoo 19.0 as installed in the OCA CI image `ghcr.io/oca/oca-ci/py3.10-odoo19.0` at
`/opt/odoo`.

| File                                                   | sha256                                                             | What was taken                                                                                                                                                                                           |
| ------------------------------------------------------ | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `odoo/tools/mimetypes.py`                              | `3d8ec4d010467e65b01402966240022e9f32e51827a713d4a158815b5913499a` | Without `libmagic`, data counts as `text/plain` only if its first 1024 bytes decode as UTF-8 and hold no control characters other than tab, CR and LF. Otherwise it is `application/octet-stream` (R25). |
| `addons/account/models/account_bank_statement_line.py` | —                                                                  | Default order `internal_index desc` (newest first) and `sequence`, which is why acceptance test 2 sorts by `sequence` explicitly.                                                                        |
| `addons/account/models/account_bank_statement.py`      | —                                                                  | The statement `date` is computed from its lines, so the tests do not check it (R13).                                                                                                                     |

Environment facts (measured in the same image): the `python-magic` 0.4.24 package is
installed, but the `libmagic` system library is not, so Community uses its fallback
detector. `chardet` is 4.0.0, `openpyxl` 3.0.9 and `xlrd` 1.2.0.

## 3. The banks' public material (allowed: banks' public publications; third-party descriptions used only as leads)

Pages were fetched with `curl` sending a desktop-browser `User-Agent`, or with the
session's fetch tool. No form was submitted and no login was used.

### 3.1 Banco de Reservas (Banreservas)

| Source                                                                                                                               | sha256                                                             | What was taken                                                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| <https://www.banreservas.com/> and `/robots.txt`                                                                                     | —                                                                  | HTTP 403 "Access Denied" from the site's CDN for every request, including the robots file. Nothing readable (R30, Q1, Q4).                                         |
| <https://banreservas.com/articulos/leer-estados-de-cuenta-y-detectar-cargos-indebidos/>                                              | —                                                                  | HTTP 403 for the session's fetch tool. A search engine summarised it as a consumer article on reading statements. Not used.                                        |
| <https://ec-tek-srl.helpscoutdocs.com/article/77-descargar-datos-desde-el-banreservas> (third party, EC-TEK SRL, updated 2022-08-18) | `b9b5d3e839cc55c0a6ff4a5fa6f8bdd463d4933182844d48f94585b1775e7c3c` | Four steps: in online banking, open the account inquiry, then choose the CSV export. No columns, separators or formats are given. Used only for R30's status line. |

### 3.2 Banco Popular Dominicano

| Source                                                                                          | sha256                                                             | What was taken                                                                                                                                                                                                   |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://popularenlinea.com/empresarial/paginas/pagos-y-recaudos/extracto-bancario.aspx>        | `907dc7a2ecfe1b151847103e7812b507fcec001d7abff2f97fadf63adfe2a47a` | HTTP 403 with a bot-challenge page (the hash is of that page). The service's existence and purpose come only from a search-result summary: a daily movement file for reconciliation. Used only in Q2, as a lead. |
| <https://popularenlinea.com/empresarial/paginas/servicios/ib-empresarial.aspx>                  | `185be25e89e5f3f8fbf8ec187fbb126619ec8d02248ff6a1f4d002fa080cce5b` | HTTP 403, bot challenge. A search summary says the page links a user manual. The manual was not reachable.                                                                                                       |
| <https://popularenlinea.com/empresarial/paginas/servicios/internet-banking-empresarial.aspx>    | `e721a9b9e1cff161b1e0eae6226842a06f06d34dc95378d43e38ec2d7a2292b9` | HTTP 403, bot challenge.                                                                                                                                                                                         |
| <https://popularenlinea.com/empresarial/paginas/app/pdf/Instructivo_App_Negocios_Popular_4.pdf> | —                                                                  | HTTP 403. Not read.                                                                                                                                                                                              |

### 3.3 Banco BHD

| Source                                                                                                                                                                          | sha256                                                                                                                                 | What was taken                                                                                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://bhd.com.do/robots.txt>                                                                                                                                                 | —                                                                                                                                      | No path is disallowed.                                                                                                                                                                                    |
| <https://bhd.com.do/sitemap.xml>                                                                                                                                                | `93f4c1ad413f88e4fd82549c698e11e70bebbc3f23643dfd33358c16ddfc19d7`                                                                     | 1,391 URLs. Only two match statement, export, manual or help keywords: the two FAQ pages below.                                                                                                           |
| <https://bhd.com.do/homepage-personal/faqs> and <https://bhd.com.do/homepage-personal/proteccion-al-usuario/preguntas-y-respuestas>                                             | `6a38f42bce01523e662e50aac9afd6706b304db04524380f486b3c87f7634a1e`, `5fa25a61e9a35ec60ed5420659b79b34e6448467c27cb4145dc5ab0931e57242` | Neither mentions exporting movements, file formats or statement downloads. Nothing was taken.                                                                                                             |
| <https://bhd.com.do/homepage-empresarial>                                                                                                                                       | `26af724b5716246163a8d8fa1a2970dc87160fffb7b9ebe6acc7799a66b192fb`                                                                     | The business site names "Internet Banking Empresarial". Its text and linked PDFs (industry brochures) say nothing about exports.                                                                          |
| <https://static.bhd.com.do/Manual_Operativo_Cuentas_Pasivas_Asistido_Canales_Digitales_Sucursales_21931_11_DIC_23_18953571b6.pdf> (BHD account operating manual, December 2023) | `bdf9fda73b943e5f247ab21e418f007f718cfda39b3c4a9ca8928e62e724934c`                                                                     | Clause 54: current-account statements are issued monthly, sent by e-mail and downloadable in Internet Banking; savings movements can be viewed in the electronic channels. No file format is given (R30). |

### 3.4 Covering all three banks

| Source                                                                                                                                                   | sha256                                                             | What was taken                                                                                                                                                                                                                                                   |
| -------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://parval.com.do/wp-content/uploads/2024/05/06-2023-Guia-de-Moviemiento-de-Bancos.pdf> (Parval Puesto de Bolsa, "Guía Movimiento de Bancos", 2023) | `b3440fee67f6764fdd94f644ad9fc00b92ec1a184809151a58816cfc1891b686` | Text extracted with `pypdf`. For BHD and Popular, movements are printed to PDF. For Banreservas, the account inquiry offers a PDF export. No CSV or Excel columns are described. The screenshots were not examined, because they may show real customer screens. |

### 3.5 Searches run (no result used beyond the rows above)

Web searches on 2026-11-30, in Spanish and English, looked for:

- each bank's CSV or Excel export and its columns;
- each bank's business-banking user manuals;
- open-source importers or parsers for these banks: GitHub, beancount, hledger, Firefly
  III, and Odoo `l10n_do` modules.

None found a public description of a statement-export layout, or an open-source parser
that names these banks.

**Results seen but deliberately not opened or used:**

- a Scribd document that appears to be a real customer's Banco Popular statement
  (personal data);
- a public institution's transparency CSV of its own bank-book ledger, and a similar
  PDF. Both hold real data, and both are the institutions' accounting books, not bank
  exports;
- third-party "PDF to CSV" converter sites;
- `apps.odoo.com` module pages.

## 4. Measurements (scratch, not committed)

Short scripts were run with the CI image's Python (`/opt/odoo-venv/bin/python -I`), from
a scratch directory outside the repository, on the fictional fixtures of the spec only:

1. `chardet.detect` on fixtures with 0, 1 and 2 accented letters, in UTF-8, UTF-8 with
   BOM and Windows-1252. The results:
   - UTF-8 with BOM is detected as `UTF-8-SIG` with confidence 1.0;
   - Windows-1252 is detected as `ISO-8859-1`;
   - UTF-8 without BOM holding one accented letter in three lines is detected as
     `ISO-8859-1`, which garbles the accents (R21).
2. Community `guess_mimetype` on the same data gives `text/plain` for ASCII, UTF-8 and
   UTF-8 with BOM, and `application/octet-stream` for Windows-1252 with an accent in the
   first 1024 bytes. A 21-row Windows-1252 file whose first accent is at byte 1661 is
   accepted and decoded correctly (R25).
3. OCA's parser methods (sheet-file and XLSX parsers, unchanged), called outside a
   database with stand-in mapping objects, on fixtures A, B and C. Also on the variants
   of acceptance tests 4, 5, 6, 8, 9 and 11. The line amounts, labels, references and
   balances obtained are those stated in the acceptance tests. The wrong header gives
   `ValueError: 'Fecha' is not in list`, and the header-only file gives no lines. These
   runs check the arithmetic of the tests. They do not replace the module's own tests in
   a database.

## 5. General knowledge (allowed source §1.6)

- Bank statements show movements from the bank's side: a debit reduces the customer's
  balance and a credit increases it (R8 item 3).
- Dominican amounts are usually written with a comma for thousands and a dot for
  decimals, and dates day/month/year (R8 item 1).
- The fictional RNC `199000005` and its check digit come from
  `specs/l10n_do_rnc_registry.md` R9 (R37).
