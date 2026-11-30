# Sources: l10n_do_mis_reports

Spec: `specs/l10n_do_mis_reports.md`. Spec session
`b3927959-210e-4bae-9f8c-842145d1e8e6`, 2026-11-30 (issue #80).

Every source below was read on 2026-11-30 (UTC). Hashes are sha256 of the bytes fetched:
for PDFs, ZIPs and workbooks, the file as served; for the file inside a ZIP, the
extracted file; for git files, the file at the stated commit; for local Odoo files, the
file in the CI image (`/opt/odoo`, Odoo Community 19.0,
`version_info = (19, 0, 0, FINAL, 0, '')`). HTML pages embed dynamic content, so their
hashes will not reproduce; they are recorded for completeness. "What was taken" is one
line on what the spec relies on.

Nothing was copied into the spec verbatim except: DGII's box numbers and box names from
the IR-2 annexes A-1 and B-1 (the accountant transcribes them, so the report must show
them as DGII writes them), the account codes and Spanish account and group names of
Community's `l10n_do` chart (data the mapping must match), and the names of MIS Builder
expression modes and fields (the implementation must use them). The NIIF line labels are
the usual Spanish accounting terms, written by us; no sentence of the IFRS Foundation's
material was copied.

**How DGII's site was fetched.** As in `specs/_sources/l10n_do_dgii_formats.md`:
`dgii.gov.do` answers HTTP 403 to `curl`'s default user agent, so pages and files were
fetched with `curl` sending a desktop-browser `User-Agent`. No login, form or cookie was
used; every file is linked from DGII's public pages.

**How the files were read.** PDFs were converted to text with `pypdf`; DGII's `.xls`
workbook was opened as data with `xlrd` 2.0.2 (sheet names and cell values only; no
macro was run or extracted). The tools were installed in a scratch directory outside the
repository and are not dependencies of anything. Downloads were kept in scratch
directories outside the repository and are not committed.

**What was not used.** No Odoo documentation page was needed: the behaviour specified
here is built on MIS Builder (OCA) and Community's chart, both read as source. No Odoo
Enterprise source, Enterprise or Odoo Online database, or proprietary module was opened,
searched for or used. No forbidden material was encountered.

## 1. Odoo Community 19.0 source (allowed source §1.3)

Local files in the CI image under `/opt/odoo/addons/`.

| File                                           | sha256                                                             | What was taken                                                                                                                                                                                                     |
| ---------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `l10n_do/data/template/account.account-do.csv` | `c0681d54d839ea81a4d80c4c9e87e5fd3111bb2d69d093ff3b00e17ee0d61035` | The 284 accounts of the Dominican chart: 8-digit codes, account types, English and Spanish names. Every 8-digit selector in the spec's appendices was checked against this file.                                   |
| `l10n_do/data/template/account.group-do.csv`   | `32af27de18dacd91b50044dff7efdf66c7d4e87901037426984056e34a1ac20a` | The chart's groups by code prefix (1, 11, 1101, 110101 …) and their Spanish names; the prefix structure the statements follow. Noted that group `610101` (social security) also prefixes account 61010100 (wages). |
| `l10n_do/models/template_do.py`                | `5da7e765570a41e63e7953635f9976b859d7a4cbe064488711a6e0b01951e185` | Bank and cash accounts are created under prefixes `110102` and `110101`, the transfer account is `11010100`, the current-year-earnings and exchange-difference accounts used by the company.                       |
| `l10n_do/__manifest__.py`                      | `8f6a57150ecfbacaa3739800dfd17d5a51ec4bce8cf505d389e0da95bb7ded97` | The chart's coding structure (1 digit = statement class, 2 = grouping, 4 = ledger account, 6 = sub-account, 8 = posting account) and that it is meant to be NIIF- and DGII-aligned.                                |
| `account/models/account_account.py`            | `2746f793ad3d1930e196a6bb656274117248dcc7778a0cdb7cdc974775baa1f6` | The account types; `include_initial_balance` is false for income and expense types and for `equity_unaffected`; `code` is searched through `code_store` with the operator passed through; `tag_ids`.               |
| `account/models/company.py`                    | `e323ffc1e548922e4f23633e5a5b891f1912a36f5b30d46b09a0ae1e20240c5a` | Fiscal year end per company (`fiscalyear_last_day`, `fiscalyear_last_month`), `compute_fiscalyear_dates`, `chart_template`.                                                                                        |
| `account/models/account_account_tag.py`        | `af14dac341a895d564fa799b5d695dfeaf53a9319363eea1805a188e3f5a3fbb` | Account tags: name, applicability (`accounts`), country, active.                                                                                                                                                   |
| `/opt/odoo/odoo/orm/domains.py`                | `53c3a7e6ba035fc69d14aa54e5ac97b29a0b8a943837dd659457a841ff9cd233` | The `not =like` operator exists, so a "prefix but not these longer prefixes" account selection can be written as a domain.                                                                                         |

## 2. OCA source (allowed source §1.3)

### 2.1 `OCA/mis-builder`, branch 19.0, commit `e8e7e927c2c5553cf10a60129293cc6b9a7c5fc8` (2026-11-20)

| File                                        | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mis_builder/models/aep.py`                 | `eae180ededa3275a8e47ac69ca7756d340ca7532058a6d9e0d115d5039b87643` | Accounting expression syntax (`bal`, `crd`, `deb`, `pbal`, `nbal` with modes `p`, `i`, `e`, `u`); account selectors as code lists with `%` or as domains (with `ref` available); move-line domain filter; `e`/`i` reset P&L-type accounts at the fiscal year start of the column's start date; `u` sums P&L-type accounts before that fiscal year. |
| `mis_builder/models/mis_report.py`          | `303b4e65985707a1633f6a9d27b6afe35ff9abccfb3374b5ed5e72a33ef40271` | Template and KPI fields: name, description (translatable), expression, type, comparison method, accumulation method, style, style expression, "details by account", sequence; KPIs may refer to other KPIs by name.                                                                                                                                |
| `mis_builder/models/mis_report_instance.py` | `8f2a539d45dacf2741112d90594cc42e1f9806aa33b71241684d43d3dedf4032` | Instance and column fields (fixed dates, relative periods, comparison mode, target moves, company, temporary instances, no-details option). Relative "year" periods and "year to date" are calendar-year based, so fixed dates are needed for other fiscal years.                                                                                  |
| `mis_builder/models/mis_report_style.py`    | `60e08d0fa7bdf7bb72f62d001d615df85060bb577c7fda0c3de11be8f7f171db` | Style options: font weight, indent level, rounding, hide when empty, hide always.                                                                                                                                                                                                                                                                  |
| `mis_builder/__manifest__.py`               | `759ad18bc0ead5040b6d3401653f025708dca9c525b7cf928fa41ed0aa03ffe5` | Version 19.0.1.2.2, AGPL-3, depends on `account`, `board`, `report_xlsx`, `date_range`.                                                                                                                                                                                                                                                            |
| `mis_builder/readme/USAGE.md`               | `9aa09b10557406ec48198c7019d730b0e3bc654d35e8eaae21c69fb43b33ba3d` | Templates are period-independent rows; instances bind them to periods (columns); preview, PDF and Excel export come with MIS Builder.                                                                                                                                                                                                              |

### 2.2 `OCA/account-financial-reporting`, branch 19.0, commit `cb29a0138464ee2d0fb5cce410059b72b94a9e7d` (2026-11-21)

| File                                          | sha256                                                             | What was taken                                                                                                                              |
| --------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `mis_builder_cash_flow/__manifest__.py`       | `d63fb3931210669f4ef067c35d8c02b3a5e8108d07293d9cddcf613ae94bcaba` | AGPL-3, depends on `mis_builder`.                                                                                                           |
| `mis_builder_cash_flow/readme/DESCRIPTION.md` | `14932643eb117419244c7b2e668436557e77a99e0f11e2d4f72aac736bf77810` | It is a cash-flow **forecast** (by due date, plus manual forecast lines), not a statement of cash flows; so the spec does not depend on it. |
| `mis_builder_cash_flow/readme/USAGE.md`       | `dabc1e6b3faeae85f0e57e307b90f00a60e4c8a4b66ca8c732d0795c5c2970aa` | Same conclusion (forecast lines, cash-flow plans).                                                                                          |

### 2.3 `OCA/account-financial-reporting` PR #1485 (`mis_template_financial_report`), head `42e60cf5ff879ff8c884a1ea1758531acff815d7` (2026-03-16)

| File                                                    | sha256                                                             | What was taken                                                                                                                                                                                   |
| ------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `mis_template_financial_report/readme/DESCRIPTION.md`   | `6cec97d08b67ef38d2f36f8d8f951bbe976b7d197b93ba16445d90e290489ac4` | Generic P&L and balance-sheet templates, not merged for 19.0; the spec does not depend on it (Out of scope).                                                                                     |
| `mis_template_financial_report/data/mis_report_kpi.xml` | `56ce81cf3ff1d988f7a60041c6e35f7afb946928da13fac443cadfcb342822aa` | Confirms the approach of selecting accounts with domains in MIS expressions, and that unallocated earnings must be added to equity for a balance sheet to balance. No KPI or wording was reused. |

### 2.4 `OCA/l10n-belgium`, branch 16.0, commit `7d743d8acabe2a6c4eb59157db18d5b661e37b29`

| File                                  | sha256                                                             | What was taken                                                                                                                               |
| ------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `l10n_be_mis_reports/__manifest__.py` | `1f79841a1253dea72b8ecc51b1eb3fea78d811620979fc5a8d32f211c97aeab5` | OCA's naming pattern `l10n_<cc>_mis_reports` for country statement templates on MIS Builder (depends on `mis_builder` and the chart module). |

`https://github.com/OCA/l10n-dominican-republic` answered 404 on 2026-11-30: there is no
OCA Dominican repository, so the module name does not clash with an OCA module.

## 3. DGII public documents (allowed source §1.4)

### 3.1 Index pages

| Page                                                                                                   | sha256                                                             | What was taken                                                     |
| ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
| <https://dgii.gov.do/herramientas/formularios/formularioDeclaraciones/Paginas/ISR.aspx>                | `358ac4b14a78e819d2b82b84ccfc269858ba873d68ed936f817a022fff7558d5` | The current IR-2 workbook is `IR-2-2026.zip` (Personas Jurídicas). |
| <https://dgii.gov.do/publicacionesOficiales/bibliotecaVirtual/contribuyentes/isr/Paginas/default.aspx> | `2ba0ed88d96f2d24b055c85075bf3bd6c511010e1a8749b4d9dad43cc1338780` | Links to the IR-2 instruction PDFs (§3.3).                         |

### 3.2 IR-2 workbook

URL:
`https://dgii.gov.do/herramientas/formularios/formularioDeclaraciones/ISR/Personas%20Jur%C3%ADdicas/IR-2-2026.zip`

| File                                    | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                    |
| --------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `IR-2-2026.zip` (as served)             | `005ab9a080ce9909360509a02d6bee3489a16edb0d1665327d1e5be758085ab0` | —                                                                                                                                                                                                                                                                                                                                                                                 |
| `IR-2, Vers. 2026.xls` (inside the ZIP) | `bdd5c0f44092d76789ed9abcfddf3ab540ce4ddaef1b2ec1ffb40d46a96252a9` | Sheet list (annexes A-1, A-2, A-3, B-1 … B-4, D, D-1, D-2, E, G, H-1, H-2, J). Sheet "A-1" (Balance general, version 2026, manufacturing/commerce/agriculture/hotels): every box number and name, sections 1–11. Sheet "B-1" (Estado de resultados, version 2026): every box number and name, sections 1–15 (box 11.3 is absent in this version). Appendices B and C of the spec. |

### 3.3 Instructions

URLs under
`https://dgii.gov.do/publicacionesOficiales/bibliotecaVirtual/contribuyentes/isr/ISR%20Persona%20Jurdica/`.

| File                                        | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `9-Instructivo-IR-2-y-ANEXOS.pdf`           | `14cc7bcaf6000d5fcf9ee9a87acde3eb559c404c24a561aba5ab27ca9d640add` | A-1: what goes in each box (closing balances at fiscal year end; fixed assets at acquisition cost by tax category I/II/III; category II = cars, light trucks, office furniture and equipment, computers; accumulated depreciation and provisions in section 5); the total rules (1 = 1.1…1.12, …, 6 = 1+2+3+4+5, 11 = 7+8+9+10); leasehold improvements belong in 4.3 (D-2 note, box 24). B-1: what each box holds; 1 = 1.1…1.5 with 1.3 and 1.4 marked "(-)"; 4 = 1+2+3; 14 = 4−5−…−13; 15 = 5…14; box 5 comes from annex D box 39. |
| `7-InstructivoUsoFormularioIR-2EnExcel.pdf` | `6099d443e16ffa5addff36a313d503392c7733dec0368500a2d20b4d1ca70ded` | Fiscal year ends allowed (31 Dec, 31 Mar, 30 Jun, 30 Sep) and the 120-day filing deadline; the annex set depends on the economic sector (A-1/B-1 for manufacturing, commerce, agriculture, hotels); IR-2 is filed in the Oficina Virtual.                                                                                                                                                                                                                                                                                            |
| `6-IR-2-2018.pdf`                           | `93fbe47ceca70df0a9938a78ee181e28b92ac8468c3bebdbc1e2980bfd3252ab` | Fetched; not used (superseded by the 2026 workbook).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |

## 4. NIIF para PYMES (IFRS for SMEs) and its adoption in the DR (allowed sources §1.4 and §1.6)

The IFRS for SMEs Accounting Standard is a published standard; the IFRS Foundation's
free educational modules restate its requirements. They were read for the **structure**
of the statements only (which statements, which minimum lines, current/non-current
split, indirect method). No sentence or example was copied.

| Source                                                                                                                    | sha256                                                             | What was taken                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://www.ifrs.org/content/dam/ifrs/publications/jurisdictions/pdf-profiles/dominican-republic-ifrs-profile.pdf>       | `6f43e96ec7d1bd7094f4e78a37c5ab273224aef8d24e1734450f469d9b1c33c3` | The DR requires the IFRS for SMEs for unlisted medium-sized and large entities (Ley 488-08 classes) from 2014; full IFRS for listed entities.                                                       |
| <https://icpard.org/wp-content/uploads/2022/01/9-RESOLUCION-ADOPCION-E-IMPLEMENTACION-NIIF-PARA-PYMES-ACTA-2010-004.pdf>  | `49e2e66649c74e3c475e32f5f9b935efe07501cf41e7430467ec8c95309557c6` | ICPARD Resolución 002, Acta 2010-004: NIIF para PYMES adopted from 1 January 2014 under Art. 31 of Ley 479-08; later amendments apply 6 months after their official Spanish translation.            |
| <https://icpard.org/wp-content/uploads/2022/01/10-RESOLUCION-CONFIRMACION-IMPLEMENTACION-DE-LAS-NIIFS-ACTA-22-2014.pdf>   | `3265a1e3d219f97e7167155545f93d5ef05533e49438e0a5888c717cd5153508` | ICPARD Resolución 20-03-2014: confirms application of the NIIF para PYMES per its Section 1.                                                                                                        |
| <https://www.ifrs.org/content/dam/ifrs/supporting-implementation/smes/module-03.pdf> (2015 edition, module 3)             | `6953bf5d2b5f5b63b8edd1281191f01b0b3bebf44db9b79068ed23280b74daae` | Section 3: a complete set of statements, comparative amounts for the preceding period (3.14), consistency.                                                                                          |
| <https://www.ifrs.org/content/dam/ifrs/supporting-implementation/smes/module-04.pdf> (2015 edition, module 4)             | `9e1f163a66cb87cc28b175244346c147c8ea7487ad337d34994697b83946f6ca` | Section 4: minimum line items of the statement of financial position (4.2), extra lines and subtotals when relevant (4.3), current/non-current classification (4.4–4.8).                            |
| <https://www.ifrs.org/content/dam/ifrs/supporting-implementation/smes/module-05.pdf> (2015 edition, module 5)             | `23589549543835df6cf428e381d8cf0cfd861210bb64fb1204b72a35169ea35e` | Section 5: income statement content (5.5 minimum lines: revenue, finance costs, tax expense, profit or loss) and analysis of expenses by nature or by function (5.11).                              |
| <https://www.ifrs.org/content/dam/ifrs/supporting-implementation/smes/2025-modules/module-7.pdf> (2025 edition, module 7) | `d8be4fabd302faf0a1f28164cfce72d4ac06c6a53ef16b448183b75f1d1093fd` | Section 7: operating, investing and financing activities; indirect method (profit adjusted for non-cash items and changes in working capital, 7.7–7.8); reconciliation of opening and closing cash. |

The 2025-edition modules 3, 4 and 5 answered 404 at the URL pattern of module 7; the
2015 edition was used for Sections 3–5, whose line structure the third edition
(February 2025) does not change for this purpose (it adds a requirement to disaggregate
lines when relevant). Recorded so the maintainer can judge it.
