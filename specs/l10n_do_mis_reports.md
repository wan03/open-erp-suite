---
module: l10n_do_mis_reports
status: ready
spec_session: b3927959-210e-4bae-9f8c-842145d1e8e6
date: 2026-11-30
---

# Dominican financial statements and IR-2 annexes A-1/B-1 on MIS Builder

## Purpose

Dominican companies must prepare annual financial statements under the NIIF para PYMES
(IFRS for SMEs), which ICPARD made the accounting framework for unlisted medium and
large entities from 2014, and must copy their balance sheet and income statement into
annexes A-1 and B-1 of DGII's annual income-tax return (IR-2). Odoo Community 19.0 with
its Dominican chart (`l10n_do`) has no such statements, and the generic OCA templates
are not released for 19.0. This module ships five ready-made report templates for OCA's
MIS Builder, built on the codes of the `l10n_do` chart: a classified statement of
financial position, an income statement by nature, a statement of cash flows (indirect
method), and working papers that reproduce IR-2 annexes A-1 and B-1 box by box. A small
wizard opens any of them for a company and a date, with the comparative column the NIIF
requires. Users are the company's accountants and its external auditor or tax adviser.

Requirements are numbered R1…R58. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. Spanish names in `code` style or in Appendices B and C are
DGII's box names or `l10n_do` account names and are kept because accountants transcribe
them. Appendices A–C are the complete line-to-account mapping; the implementation
session cannot read DGII's documents, so the appendices are the reference.

### Terms used in this spec

| Term                     | Meaning                                                                                                                                                                                                    |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Template                 | A MIS Builder report template (`mis.report`): rows (KPIs) without dates.                                                                                                                                   |
| Line                     | One row of a template. Each line has an **ID** (e.g. `BS-A1`, `A1-1.1`) used by this spec and its tests.                                                                                                   |
| Leaf line                | A line computed from accounts. Other lines are **total lines**, computed from other lines.                                                                                                                 |
| Selector                 | An account-code prefix written in a mapping table (e.g. `1103`, `11030201`). It matches every account whose code starts with it, including the 8-digit account itself.                                     |
| Longest-match rule       | Within one template, an account belongs to the leaf line holding the **longest** selector that matches its code (R8).                                                                                      |
| Outside accounts         | Accounts whose code does not start with `1`, `2`, `3`, `4`, `5`, `6` or `7` (e.g. a user account `99000001`).                                                                                              |
| PL accounts              | Accounts whose code starts with `4`, `5`, `6` or `7`, except those starting with `7101` (the chart's current-year-earnings account 71010100 is of type `equity_unaffected` and is treated as equity, R10). |
| Fiscal year (FY)         | The company's fiscal year as set in Community (`fiscalyear_last_day`/`fiscalyear_last_month`). DGII allows year ends on 31 Dec, 31 Mar, 30 Jun and 30 Sep.                                                 |
| Closing balance `B(S,d)` | Sum of debit − credit of posted lines on accounts S dated on or before d, since the first entry. In MIS terms: `bale[S] + balu[S]` with the column starting on the FY start of d.                          |
| Year-to-date `Y(S,d)`    | Same sum over lines dated from the FY start of d to d (MIS `bale[S]` on PL-type accounts, or `balp[S]` over that range).                                                                                   |
| Prior-years `U(S,d)`     | Same sum over lines dated before the FY start of d (MIS `balu[S]`). For PL accounts, `B = Y + U`.                                                                                                          |
| Movement `M(S,f,t)`      | Same sum over lines dated from f to t (MIS `balp[S]`).                                                                                                                                                     |
| Closing journal          | A general journal flagged as holding year-end closing entries (R13). Its lines are left out of the income statement, the cash-flow statement and annex B-1.                                                |
| Wizard                   | The "Dominican financial statements" dialog (section F).                                                                                                                                                   |

## Behaviour

### A. Module, dependencies and scope

- **R1.** Module `l10n_do_mis_reports` (OCA naming `l10n_<cc>_mis_reports`), licence
  AGPL-3 (because it depends on AGPL-3 `mis_builder`; `standards/licences.md`), depends
  on `mis_builder` (OCA/mis-builder) and Community `l10n_do`. It does not depend on
  `mis_builder_cash_flow` (a forecast tool, not a statement of cash flows) nor on the
  unreleased `mis_template_financial_report`.
- **R2.** Installing the module creates, as data, five templates shared by all companies
  (MIS templates have no company):

  | Key  | Template name (source, English)                               | Spanish translation                                                   | Appendix |
  | ---- | ------------------------------------------------------------- | --------------------------------------------------------------------- | -------- |
  | `BS` | DO – Statement of financial position (NIIF for SMEs)          | RD – Estado de situación financiera (NIIF para PYMES)                 | A.1      |
  | `PL` | DO – Income statement by nature (NIIF for SMEs)               | RD – Estado de resultados por naturaleza (NIIF para PYMES)            | A.2      |
  | `CF` | DO – Statement of cash flows, indirect method (NIIF for SMEs) | RD – Estado de flujos de efectivo, método indirecto (NIIF para PYMES) | A.3      |
  | `A1` | DO – IR-2 annex A-1, balance sheet (working paper)            | RD – IR-2 Anexo A-1, Balance general (papel de trabajo)               | B        |
  | `B1` | DO – IR-2 annex B-1, income statement (working paper)         | RD – IR-2 Anexo B-1, Estado de resultados (papel de trabajo)          | C        |

- **R3.** The templates are ordinary MIS templates: they appear in MIS Builder's
  template list, can be opened from any MIS report instance, previewed, exported to PDF
  and Excel, and duplicated by a user who wants a variant. The module adds no report
  engine of its own; every amount is computed by MIS Builder's accounting expressions
  and KPI arithmetic, with no Python code per line (our design).
- **R4.** The templates are meaningful only for companies using the `l10n_do` chart
  (`res.company.chart_template == 'do'`); the wizard (R40) offers only those companies.
  Nothing changes for other companies.
- **R5.** The A-1 and B-1 working papers follow the 2026 version of DGII's IR-2
  workbook, sector "Manufactura, Comercio, Agropecuaria, Hoteles y Afines". The annexes
  for banks and financial entities (A-2, B-2), insurers (A-3, B-3) and the other B
  variants are out of scope.

### B. Mapping rules (common to all templates)

- **R6.** Every leaf line selects accounts by **code prefix** using the tables of the
  appendices, never by account id or XML id, so that accounts a company adds under the
  chart's structure (e.g. a second bank account `11010202`, a sub-account `61020801`)
  are picked up without editing the templates (our design; the `l10n_do` manifest
  describes the code levels as the classification).
- **R7.** Account codes are compared as text, from the first character; a selector
  `1103` matches `1103`, `11030201` and `110302019`, not `21103`.
- **R8.** _Longest-match rule._ Within one template, each account belongs to at most one
  leaf line: the line whose selector is the longest one matching the account's code. A
  selector written as "(residual)" in the appendices is an ordinary prefix that loses to
  every longer selector of the same template. Example (template `BS`): account 11030201
  matches `1103` (`BS-A3`) and `11` (`BS-A7`); it belongs to `BS-A3` only. The
  implementation expresses this as account domains of the form "code starts with P and
  does not start with any longer selector of this template that itself starts with P"
  (Community supports the `not =like` operator), so that MIS's "details by account"
  lists the right accounts under each line.
- **R9.** _Completeness._ In `BS`, `A1` and `CF`, every account of the company belongs
  to exactly one line (outside accounts included, R11; cash accounts in `CF` are the
  cash line, R27). In `PL` and `B1`, every PL account belongs to exactly one leaf line,
  and no other account appears. A test checks this on a fresh `l10n_do` company (R58).
- **R10.** _Current-year earnings account._ The chart's account 71010100 (type
  `equity_unaffected`, does not carry its balance into the next fiscal year) and any
  account under `7101` are treated as part of retained earnings in `BS` and `A1`, as an
  equity movement in `CF`, and are not part of `PL` or `B1` (our design).
- **R11.** _Outside accounts._ `BS` shows their closing balance on a dedicated asset
  line (`BS-A13`), so the statement still balances; `CF` shows their movement on
  `CF-X1`; `A1` shows them below DGII's boxes on a line that is not a DGII box (`A1-X1`)
  and reports the resulting difference (`A1-X2`), because DGII's own totals must not be
  altered. They never appear in `PL` or `B1` (our design).
- **R12.** Balance-sheet amounts (`BS`, `A1`) are closing balances `B(S, column end)`,
  i.e. they include every posted entry since the first one, whatever the account type,
  so that an account whose type does not carry forward still shows its full balance (our
  design; this also keeps the statement balanced if a company gives a class-1–3 account
  an income or expense type).
- **R13.** _Closing journals._ The module adds to journals a yes/no setting "Year-end
  closing journal" (Spanish "Diario de cierre del ejercicio"), default no, editable only
  on journals of type General (other types: the setting is hidden and a constraint
  refuses it). Posted lines of entries in such journals are excluded from every amount
  of `PL`, `CF` and `B1`, and are included in `BS` and `A1` (our design: accountants who
  post a closing entry that empties the income and expense accounts into 33020100 still
  get a full income statement, and the balance sheet still shows the year's result).
- **R14.** Only posted entries count. Instances opened by the wizard use MIS's "posted
  entries" target (R44); drafts and cancelled entries never appear.
- **R15.** Amounts are in the company currency, as MIS Builder computes them for a
  single company. Display rounding is 2 decimals in all five templates (our design).

### C. Statement of financial position (`BS`, Appendix A.1)

- **R16.** The template presents, in this order: current assets, non-current assets, the
  outside-accounts line, total assets; current liabilities, non-current liabilities,
  total liabilities; equity, total equity; total liabilities and equity; and a check
  line. The lines and selectors are those of Appendix A.1. The line set covers the
  minimum items of NIIF para PYMES Section 4 that the `l10n_do` chart can hold, with the
  current/non-current split of Section 4 (sources §4).
- **R17.** Asset lines show `B(S, d)` (debit positive). Liability and equity lines show
  `−B(S, d)` (credit positive). Contra-accounts therefore reduce their line (e.g. the
  allowance `1104` reduces `BS-A3`; accumulated depreciation `1202` reduces `BS-A8`).
- **R18.** _Equity results lines (our design)._
  - `BS-E5` Retained earnings = `−( B(3301 ∪ 7101, d) + U(PL accounts, d) )`.
  - `BS-E6` Profit (loss) for the year = `−( B(3302, d) + Y(PL accounts, d) )`, where
    `Y` here includes closing journals (R13).

  So, with no closing entries, `BS-E6` equals the income statement's result for the
  fiscal year to date (`PL-R8`) for the same company and end date, and every earlier
  year's result is in `BS-E5`. With a closing entry that moves the year's result to
  33020100 and a later transfer from 33020100 to 33010100, both lines remain right.

- **R19.** `BS-T1` Total assets = sum of the asset lines; `BS-T3` Total liabilities;
  `BS-T5` Total equity; `BS-T6` Total liabilities and equity = `BS-T3 + BS-T5`; `BS-CHK`
  Difference = `BS-T1 − BS-T6`. `BS-CHK` is 0.00 whenever posted entries are balanced,
  which Community enforces; it is shown in bold red when not zero (MIS style expression)
  and is there to reveal a mapping error.
- **R20.** Leaf lines have "details by account" on (each account under its line, with
  its own amount); the wizard's "Show account details" option turns it off for the whole
  instance (R43). Leaf lines that are empty in every column are hidden; total lines and
  `BS-CHK` are always shown (our design).

### D. Income statement (`PL`, Appendix A.2)

- **R21.** The template presents revenue, cost of sales, gross profit, operating
  expenses analysed by nature following the chart's groups 6101–6106, operating result,
  finance income and costs, other income and expenses, result before income tax, income
  tax, and result for the period (NIIF para PYMES 5.5 minimum lines, and 5.11 analysis
  by nature; cost of sales is shown separately because the chart keeps it in its own
  class).
- **R22.** Revenue and other income lines show `−M(S, from, to)` (credit positive);
  expense lines show `M(S, from, to)` (debit positive). Returns and discounts (`PL-I2`)
  show `−M`, so they are negative in a normal year. Closing journals excluded.
- **R23.** Total lines: `PL-I3 = PL-I1 + PL-I2`; `PL-GP = PL-I3 − PL-C1`;
  `PL-GT = PL-G1 + … + PL-G7`; `PL-OP = PL-GP − PL-GT`;
  `PL-R7 = PL-OP + PL-F1 − PL-F2 + PL-O1 − PL-O2`; `PL-R8 = PL-R7 − PL-T1`.
- **R24.** `PL-R8` equals `−M(PL accounts, from, to)` excluding closing journals; a test
  asserts it (R58).
- **R25.** Same display rules as R20.

### E. Statement of cash flows (`CF`, Appendix A.3)

- **R26.** The template uses the indirect method of NIIF para PYMES Section 7: result
  for the period, adjusted for depreciation and for changes in working-capital accounts,
  then investing and financing activities, then the opening and closing cash. Every line
  is derived from movements of accounts over the column's dates (`M`, closing journals
  excluded); a cash inflow is positive (our design: the statement is computed from the
  ledger, so it needs no per-transaction classification).
- **R27.** Cash and cash equivalents are the accounts under `1101` (the chart's group
  "Efectivo y Equivalentes de Efectivo": cash `110101…`, banks `110102…`, short-term
  deposits `110103…`, and the transfer account 11010100). They appear only in `CF-C0`
  (opening cash = `B(1101, from − 1 day)`, MIS `bali[1101%]`) and `CF-C1` (closing cash
  = `B(1101, to)`).
- **R28.** Each flow line shows `−M(S, from, to)` for its selectors, except `CF-O1`,
  which equals `PL-R8` computed over the same dates (`−M(PL accounts)`).
- **R29.** Totals: `CF-OT` = sum of operating lines; `CF-IT` = sum of investing lines;
  `CF-FT` = sum of financing lines; `CF-NET = CF-OT + CF-IT + CF-FT + CF-X1`;
  `CF-CHK = CF-C0 + CF-NET − CF-C1`. Because every non-cash account is in exactly one
  line (R9) and entries balance, `CF-CHK` is 0.00, unless a closing journal (R13) holds
  cash lines; it is shown in bold red when not zero.
- **R30.** Details by account and hiding as R20.

### F. IR-2 working papers (`A1`, Appendix B; `B1`, Appendix C)

- **R31.** `A1` and `B1` show DGII's box numbers and box names exactly as in DGII's 2026
  workbook (in Spanish, in all languages; they are not translated), in DGII's order,
  with DGII's section totals. Every DGII box of the annex is shown, including boxes that
  the `l10n_do` chart does not feed (they show as empty), because the accountant
  transcribes the whole annex (our design: no hiding in `A1` and `B1`).
- **R32.** `A1` amounts are closing balances at the column end (R12). Sections 1–4
  (assets) show `B` (debit positive). Section 5 (accumulated depreciation and
  provisions) shows `B` too, so its boxes are negative for normal credit balances, and
  DGII's rule "6 = 1 + 2 + 3 + 4 + 5" holds as written. Sections 7–10 show `−B` (credit
  positive). See open question Q1 on the sign DGII expects in section 5.
- **R33.** `A1` totals, as DGII defines them: `1 = 1.1 + … + 1.12`; `2 = 2.1 + … + 2.7`;
  `3 = 3.1 + 3.2 + 3.3`; `4 = 4.1 + 4.2 + 4.3`; `5 = 5.1 + … + 5.7`;
  `6 = 1 + 2 + 3 + 4 + 5`; `7 = 7.1 + … + 7.6`; `8 = 8.1 + … + 8.8`; `9` is a leaf box;
  `10 = 10.1 + … + 10.6`; `11 = 7 + 8 + 9 + 10`. Then two lines that are not DGII boxes:
  `A1-X1` "Outside accounts (not in the annex)" = `B(outside accounts)`, and `A1-X2`
  "Difference (6 − 11)" = `6 − 11`, which equals `−A1-X1` (0.00 when there are no
  outside accounts) and is shown in bold red when not zero.
- **R34.** `A1` box 10.4 (prior years' results) and 10.5 (current year's result) follow
  R18 exactly: `10.4 = −(B(3301 ∪ 7101) + U(PL))`, `10.5 = −(B(3302) + Y(PL))`.
- **R35.** `B1` amounts are movements over the column's dates, closing journals
  excluded. Section I boxes (income) show `−M` (credit positive); boxes 1.3 and 1.4,
  marked "(-)" by DGII, therefore show negative amounts for returns and discounts, and
  DGII's rule "1 = 1.1 + … + 1.5" holds as written (Q1). Section II boxes (costs and
  expenses) show `M` (debit positive).
- **R36.** `B1` totals, as DGII defines them: `1 = 1.1 + … + 1.5`; `2 = 2.1 + … + 2.6`;
  `3 = 3.1 + … + 3.5`; `4 = 1 + 2 + 3`; `5` is a leaf box; `6 = 6.1 + … + 6.7`;
  `7 = 7.1 + … + 7.8`; `8 = 8.1 + … + 8.4`; `9 = 9.1 + … + 9.9`; `10 = 10.1 + … + 10.8`;
  `11 = 11.1 + 11.2 + 11.4`; `12 = 12.1 + … + 12.10`; `13 = 13.1 + … + 13.8`;
  `14 = 4 − 5 − 6 − 7 − 8 − 9 − 10 − 11 − 12 − 13`; `15 = 5 + 6 + … + 14` (which equals
  box 4). Below them, three lines that are not DGII boxes: `B1-X1` "Income tax expense
  (not in annex B-1)" = `M(7102)`; `B1-X2` "Net result" = `14 − B1-X1`, which equals
  `A1` box 10.5 for a full fiscal year with no entries in 33020100; `B1-X3` "Check (4 −
  15)" = `4 − 15`, always 0.00.
- **R37.** _Box 5 (cost of sales)._ DGII fills B-1 box 5 from annex D box 39 (an
  inventory-based computation). The working paper shows the accounting cost of sales,
  `M(5)`, and the line's tooltip/description says so (our design; Q11).
- **R38.** _Box overrides by tag (our design)._ The module creates one account tag
  (applicability "accounts", country Dominican Republic) per leaf box of A-1 and B-1,
  named `IR-2 A-1 <box>` / `IR-2 B-1 <box>` (e.g. `IR-2 B-1 8.1`), and a new text field
  on account tags, "IR-2 box", holding `A-1 <box>` or `B-1 <box>`. An account that
  carries a tag of an annex goes to that box of that annex, whatever its code, and is
  removed from every prefix selection of that annex. Accounts without such a tag follow
  the appendix. This lets an accountant send, for example, a new account `61020801`
  "rent paid to individuals" to box 8.1 without editing the template. Tags do not affect
  `BS`, `PL` or `CF`. Boxes 10.4 and 10.5 of A-1 accept tags too: a tagged account's
  closing balance (`−B`) is added to the computed amount.
- **R39.** An account may carry at most one A-1 box tag and at most one B-1 box tag;
  saving an account with two tags of the same annex is refused with a message naming the
  account and both boxes (our design).

### G. Wizard "Dominican financial statements"

- **R40.** A menu entry "Dominican financial statements" (Spanish "Estados financieros
  RD") under Accounting › Reporting, next to MIS Builder's "MIS Reporting" menu, opens a
  dialog for users who may read MIS report instances. Fields:

  | Field                | Values and default                                                                            |
  | -------------------- | --------------------------------------------------------------------------------------------- |
  | Company              | Companies of the user with chart `do`; default the current company if it qualifies.           |
  | Statement            | `BS`, `PL`, `CF`, `A1`, `B1` (names as R2); default `BS`.                                     |
  | End date             | Default: the last day of the company's most recent fiscal year that ended on or before today. |
  | Comparative column   | Yes/no; default yes; hidden and ignored for `A1` and `B1`.                                    |
  | Show account details | Yes/no; default no.                                                                           |

  The dialog refuses to open when the user has no company with chart `do`, with a
  message saying that the reports need the Dominican chart of accounts.

- **R41.** "Show" creates a **temporary** MIS report instance (MIS deletes temporary
  instances itself) for the chosen company and template, with MIS comparison mode on and
  fixed-date columns, then opens MIS's preview of it, from which the user prints the PDF
  or exports Excel with MIS's own buttons (our design: fixed dates because MIS's
  relative "year" periods follow the calendar year, and DGII allows other year ends).
- **R42.** Columns (our design; NIIF para PYMES 3.14 requires the prior period's
  comparative amounts):

  | Template   | Column 1                                                                          | Column 2 (when "Comparative column" is yes)                    |
  | ---------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------- |
  | `BS`       | label `Al DD/MM/AAAA` of the end date; from = FY start of end date; to = end date | same with end date − 1 year (29 Feb → 28 Feb)                  |
  | `PL`, `CF` | label `Del DD/MM/AAAA al DD/MM/AAAA`; from = FY start of end date; to = end date  | from = FY start of (end date − 1 year); to = end date − 1 year |
  | `A1`, `B1` | label `Año fiscal DD/MM/AAAA – DD/MM/AAAA`; from = FY start; to = end date        | none                                                           |

  For `A1` and `B1` the end date must be the last day of a fiscal year of the company;
  otherwise "Show" is refused with a message giving the nearest earlier fiscal year end.
  Labels use DD/MM/AAAA (our design; the Dominican date order).

- **R43.** The instance's name is
  `<template name> — <company name> — RNC <company tax ID> — <end date DD/MM/AAAA>`;
  when the company has no tax ID, the `RNC …` part is left out. "Show account details" =
  no sets MIS's "disable account details expansion" on the instance.
- **R44.** The instance uses posted entries only, the chosen company only (no
  multi-company), and the company currency.
- **R45.** The wizard does not modify the templates, the accounts or any entry.

### H. Languages and texts

- **R46.** Template names, line labels of `BS`, `PL` and `CF`, the wizard and the
  journal setting are in English in the source with a Spanish (`es`) translation file;
  Appendix A gives both. `A1` and `B1` box labels are DGII's Spanish names, as in
  Appendices B and C, and are not translated (R31); their non-DGII lines (`A1-X1`,
  `A1-X2`, `B1-X1` … `B1-X3`) are translated normally.
- **R47.** Each KPI's technical name is its line ID in lower case with `-`, `.` and
  spaces replaced by `_`, e.g. `BS-A1` → `bs_a1`, `A1-1.10` → `a1_1_10`, `B1-12.10` →
  `b1_12_10`, `B1-X1` → `b1_x1`; total boxes of A1/B1 use their box number, e.g. `A1-6`
  → `a1_6`.

### I. Styles and KPI settings

- **R48.** The module ships its own MIS styles (our design): "section heading" (bold, no
  value), "leaf" (normal, indent 1), "subtotal" (bold, indent 0), "total" (bold, font
  size large), "check" (italic; style expression switches to bold red when the value is
  not zero, R19/R29/R33/R36), and a "detail" style (indent 2, font size small) for
  accounts under "details by account". All styles use rounding 2 and factor 1 (MIS's
  "Factor" field scales values; it is never changed).
- **R49.** KPI settings: type Numeric; comparison method Difference for amount lines and
  None for check lines; accumulation method None for every `BS` and `A1` line (balances)
  and Sum for every `PL`, `CF` and `B1` line (movements), except `CF-C0` and `CF-C1`
  (balances, None).
- **R50.** Section heading rows (e.g. "Current assets", "I. ACTIVOS") are KPIs with an
  empty value (MIS string type with an empty expression, or a style that hides the
  value), so the printed layout shows the headings of Appendices A–C.

### J. Tests

- **R51.** Tests use `TransactionCase` (models, templates, wizard) and one `HttpCase`
  tour (wizard to preview), per `standards/testing.md`. Test companies are created with
  Community's `l10n_do` chart template, so the selectors are checked against the real
  chart.
- **R52.** Test data is the fictional data of the acceptance tests; RNCs are in the
  `199…` range; no real company's data.

### K. Data integrity and robustness

- **R53.** Every 8-digit selector of Appendices A–C exists in Community 19.0's `l10n_do`
  chart; a test checks the list (guards against typing errors).
- **R54.** Uninstalling the module removes its templates, styles, tags, the "IR-2 box"
  field and the journal setting; it never touches accounts, journals' other fields or
  entries.
- **R55.** The templates work for a company whose chart was loaded before the module was
  installed and for one loaded after (they depend on codes only).
- **R56.** Computing any template for one company and one column issues MIS's grouped
  queries only (one per expression mode and move-line filter), so its cost does not grow
  with the number of lines of the template beyond MIS's own behaviour (our design).
- **R57.** The module creates no menu, view or record for companies other than through
  the wizard (R4); the journal setting is shown on all general journals but has effect
  only in these templates.
- **R58.** Tests assert, on a fresh company with the `l10n_do` chart and one bank and
  one cash journal: (a) R9 completeness for each template, using MIS's own resolution of
  each leaf line's accounts; (b) R24; (c) R53.

## Data

The module stores almost nothing of its own; it is mostly MIS Builder data.

- **Templates** (`mis.report`, 5 records), their **KPIs** (`mis.report.kpi`, one per
  line of Appendices A–C, including headings and totals) and **styles**
  (`mis.report.style`, R48). Data records, updatable on module upgrade (`noupdate` off),
  so corrections ship with new versions; users who want their own variant duplicate a
  template (R3).
- **Account tags** (`account.account.tag`, one per leaf box of A-1 and B-1, R38), with a
  new field on `account.account.tag`: **IR-2 box** (text, e.g. `B-1 8.1`; empty on all
  other tags). Assigned to accounts by users through Community's existing tags field on
  accounts. A constraint on `account.account` enforces R39.
- **Journal setting** on `account.journal`: **Year-end closing journal** (yes/no,
  default no, General journals only; R13).
- **Wizard** (transient): company, statement, end date, comparative column, show account
  details (R40). It creates temporary `mis.report.instance` records with their
  `mis.report.instance.period` columns (R41–R44).

## Acceptance tests

### Fixture DO-1 (used by tests 1–14)

Company **"Comercial Ficticia del Caribe, SRL"**, tax ID (RNC) `199000005`, country
Dominican Republic, currency DOP, chart `l10n_do`, fiscal year ending 31 December. A
bank journal "Banco" whose account Community creates under prefix `110102` (called
**Bank** below; its exact code, e.g. `11010201`, does not matter as long as it starts
with `1101`). A general journal "Operaciones varias" holds every entry below; all are
posted unless stated. Amounts in DOP.

| Ref | Date       | Debit                                   | Credit                                  |
| --- | ---------- | --------------------------------------- | --------------------------------------- |
| J1  | 2025-01-02 | Bank 1,000,000.00                       | 31010300 1,000,000.00                   |
| J2  | 2025-01-10 | 12010201 200,000.00                     | Bank 200,000.00                         |
| J3  | 2025-02-01 | 11050100 400,000.00; 11080101 72,000.00 | 21010200 472,000.00                     |
| J4  | 2025-03-15 | 11030201 590,000.00                     | 41010100 500,000.00; 21030102 90,000.00 |
| J5  | 2025-03-15 | 51010100 300,000.00                     | 11050100 300,000.00                     |
| J6  | 2025-06-30 | 61010100 100,000.00                     | Bank 100,000.00                         |
| J7  | 2025-12-31 | 61040200 20,000.00                      | 12020200 20,000.00                      |
| J8  | 2025-12-31 | 71020200 21,600.00                      | 21030501 21,600.00                      |
| K1  | 2026-01-20 | 11050100 150,000.00; 11080101 27,000.00 | 21010200 177,000.00                     |
| K2  | 2026-02-10 | Bank 590,000.00                         | 11030201 590,000.00                     |
| K3  | 2026-03-01 | 21010200 472,000.00                     | Bank 472,000.00                         |
| K4  | 2026-04-15 | 11030201 150,000.00                     | 41020200 150,000.00                     |
| K5  | 2026-04-28 | 21030501 21,600.00                      | Bank 21,600.00                          |
| K6  | 2026-05-05 | 11030201 236,000.00                     | 41010100 200,000.00; 21030102 36,000.00 |
| K7  | 2026-05-05 | 51010100 120,000.00                     | 11050100 120,000.00                     |
| K8  | 2026-05-20 | 41030100 10,000.00; 21030102 1,800.00   | 11030201 11,800.00                      |
| K9  | 2026-05-20 | 11050100 6,000.00                       | 51010100 6,000.00                       |
| K10 | 2026-06-30 | 61010100 120,000.00                     | Bank 120,000.00                         |
| K11 | 2026-07-01 | Bank 300,000.00                         | 22010100 300,000.00                     |
| K12 | 2026-09-30 | 61070300 15,000.00                      | Bank 15,000.00                          |
| K13 | 2026-12-31 | 61040200 40,000.00                      | 12020200 40,000.00                      |
| K14 | 2026-12-31 | 71020200 13,770.00                      | 21030501 13,770.00                      |
| D1  | 2026-12-15 | 61020100 9,999.00 (**left in draft**)   | Bank 9,999.00                           |

A second company **"Otra Empresa Ficticia, SRL"**, RNC `199000013`, same chart, has one
posted entry on 2026-03-01: its bank 50,000.00 / 31010300 50,000.00. It must never
appear in company 1's reports.

"Empty" below means MIS shows no amount (no posted line for the line's accounts).
Amounts not listed for a leaf line are empty.

### Statement of financial position (section C)

1. (R2, R12, R14, R16–R20, R40–R44) Wizard: company 1, `BS`, end date 2026-12-31,
   comparative yes, details no. Expected instance name
   `DO – Statement of financial position (NIIF for SMEs) — Comercial Ficticia del Caribe, SRL — RNC 199000005 — 31/12/2026`
   (Spanish UI: the translated template name); two columns `Al 31/12/2026` (2026-01-01 →
   2026-12-31) and `Al 31/12/2025` (2025-01-01 → 2025-12-31); target "posted";
   temporary; account details disabled. Values:

   | Line                                       | Al 31/12/2026 | Al 31/12/2025 |
   | ------------------------------------------ | ------------- | ------------- |
   | `BS-A1` Cash and cash equivalents          | 961,400.00    | 700,000.00    |
   | `BS-A3` Trade and other receivables, net   | 374,200.00    | 590,000.00    |
   | `BS-A4` Inventories, net                   | 136,000.00    | 100,000.00    |
   | `BS-A5` Tax credits and prepaid taxes      | 99,000.00     | 72,000.00     |
   | `BS-T0` Total current assets               | 1,570,600.00  | 1,462,000.00  |
   | `BS-A8` Property, plant and equipment, net | 140,000.00    | 180,000.00    |
   | `BS-T00` Total non-current assets          | 140,000.00    | 180,000.00    |
   | `BS-T1` Total assets                       | 1,710,600.00  | 1,642,000.00  |
   | `BS-L2` Trade and other payables           | 177,000.00    | 472,000.00    |
   | `BS-L4` Taxes and withholdings payable     | 137,970.00    | 111,600.00    |
   | `BS-T2` Total current liabilities          | 314,970.00    | 583,600.00    |
   | `BS-L7` Long-term borrowings               | 300,000.00    | empty         |
   | `BS-T22` Total non-current liabilities     | 300,000.00    | 0.00 or empty |
   | `BS-T3` Total liabilities                  | 614,970.00    | 583,600.00    |
   | `BS-E1` Share capital                      | 1,000,000.00  | 1,000,000.00  |
   | `BS-E5` Retained earnings                  | 58,400.00     | empty         |
   | `BS-E6` Profit (loss) for the year         | 37,230.00     | 58,400.00     |
   | `BS-T5` Total equity                       | 1,095,630.00  | 1,058,400.00  |
   | `BS-T6` Total liabilities and equity       | 1,710,600.00  | 1,642,000.00  |
   | `BS-CHK` Difference                        | 0.00          | 0.00          |

   The draft D1 changes nothing. Company 2's entry changes nothing. Lines empty in both
   columns (e.g. `BS-A2`, `BS-A6`) are not displayed; `BS-CHK` is displayed.

2. (R20, R43) Same as test 1 with "Show account details" yes: under `BS-A1` the bank
   account appears with 961,400.00 / 700,000.00; under `BS-A8` account 12010201 shows
   200,000.00 / 200,000.00 and account 12020200 shows −60,000.00 / −20,000.00.

3. (R17, R8) Same as test 1, company 1 plus a posted entry 2026-12-31: 61080300 5,000.00
   / 11040100 5,000.00 (bad-debt allowance). `BS-A3` at 31/12/2026 = 369,200.00
   (11030201 374,200.00 and 11040100 −5,000.00 both under `BS-A3`, not under `BS-A7`);
   `BS-E6` = 32,230.00; `BS-CHK` = 0.00.

### Income statement (section D)

4. (R21–R25, R13) Wizard: company 1, `PL`, end date 2026-12-31, comparative yes. Columns
   `Del 01/01/2026 al 31/12/2026` and `Del 01/01/2025 al 31/12/2025`.

   | Line                                  | 2026       | 2025       |
   | ------------------------------------- | ---------- | ---------- |
   | `PL-I1` Sales of goods and services   | 350,000.00 | 500,000.00 |
   | `PL-I2` Sales returns and discounts   | −10,000.00 | empty      |
   | `PL-I3` Revenue, net                  | 340,000.00 | 500,000.00 |
   | `PL-C1` Cost of sales                 | 114,000.00 | 300,000.00 |
   | `PL-GP` Gross profit                  | 226,000.00 | 200,000.00 |
   | `PL-G1` Personnel expenses            | 120,000.00 | 100,000.00 |
   | `PL-G4` Depreciation and amortisation | 40,000.00  | 20,000.00  |
   | `PL-GT` Total operating expenses      | 160,000.00 | 120,000.00 |
   | `PL-OP` Operating result              | 66,000.00  | 80,000.00  |
   | `PL-F2` Finance costs                 | 15,000.00  | empty      |
   | `PL-R7` Result before income tax      | 51,000.00  | 80,000.00  |
   | `PL-T1` Income tax                    | 13,770.00  | 21,600.00  |
   | `PL-R8` Result for the period         | 37,230.00  | 58,400.00  |

   `PL-R8` (2026) equals `BS-E6` of test 1 (R18) and `−M(PL accounts)` (R24).

5. (R22) Wizard `PL`, end date 2026-06-30, comparative no: one column
   `Del 01/01/2026 al 30/06/2026`; `PL-I1` 350,000.00; `PL-I2` −10,000.00; `PL-C1`
   114,000.00; `PL-G1` 120,000.00; `PL-G4` empty; `PL-F2` empty; `PL-T1` empty; `PL-R8`
   106,000.00.

### Statement of cash flows (section E)

6. (R26–R30) Wizard: company 1, `CF`, end date 2026-12-31, comparative yes.

   | Line                                                          | 2026          | 2025         |
   | ------------------------------------------------------------- | ------------- | ------------ |
   | `CF-O1` Result for the period                                 | 37,230.00     | 58,400.00    |
   | `CF-O2` Depreciation, amortisation and impairment             | 40,000.00     | 20,000.00    |
   | `CF-O3` (Increase) decrease in receivables                    | 215,800.00    | −590,000.00  |
   | `CF-O4` (Increase) decrease in inventories                    | −36,000.00    | −100,000.00  |
   | `CF-O5` (Increase) decrease in tax credits and prepayments    | −27,000.00    | −72,000.00   |
   | `CF-O7` Increase (decrease) in trade and other payables       | −295,000.00   | 472,000.00   |
   | `CF-O9` Increase (decrease) in taxes and withholdings payable | 26,370.00     | 111,600.00   |
   | `CF-OT` Net cash from operating activities                    | −38,600.00    | −100,000.00  |
   | `CF-I1` Property, plant and equipment                         | empty         | −200,000.00  |
   | `CF-IT` Net cash from investing activities                    | 0.00 or empty | −200,000.00  |
   | `CF-F1` Borrowings, net                                       | 300,000.00    | empty        |
   | `CF-F2` Capital contributions and other equity movements      | empty         | 1,000,000.00 |
   | `CF-FT` Net cash from financing activities                    | 300,000.00    | 1,000,000.00 |
   | `CF-NET` Net increase (decrease) in cash                      | 261,400.00    | 700,000.00   |
   | `CF-C0` Cash at the beginning of the period                   | 700,000.00    | empty        |
   | `CF-C1` Cash at the end of the period                         | 961,400.00    | 700,000.00   |
   | `CF-CHK` Difference                                           | 0.00          | 0.00         |

### IR-2 annexes (section F)

7. (R31–R34) Wizard: company 1, `A1`, end date 2026-12-31. One column
   `Año fiscal 01/01/2026 – 31/12/2026`. Every A-1 box of Appendix B is listed in DGII's
   order, empty boxes included. Values: 1.1 = 961,400.00; 1.2 = 374,200.00; 1.5 =
   136,000.00; 1.11 = 99,000.00; **1 = 1,570,600.00**; 2.3 = 200,000.00; **2 =
   200,000.00**; 5.3 = −60,000.00; **5 = −60,000.00**; **6 = 1,710,600.00**; 7.2 =
   177,000.00; 7.3 = 137,970.00; **7 = 314,970.00**; 8.2 = 300,000.00; **8 =
   300,000.00**; 10.1 = 1,000,000.00; 10.4 = 58,400.00; 10.5 = 37,230.00; **10 =
   1,095,630.00**; **11 = 1,710,600.00**; `A1-X1` empty; `A1-X2` = 0.00. The comparative
   option is not offered.

8. (R35–R37) Wizard: company 1, `B1`, end date 2026-12-31. Values: 1.1 = 200,000.00; 1.2
   = 150,000.00; 1.3 = −10,000.00; **1 = 340,000.00**; **2** and **3** empty or 0.00;
   **4 = 340,000.00**; **5 = 114,000.00**; 6.1 = 120,000.00; **6 = 120,000.00**; 9.2 =
   40,000.00; **9 = 40,000.00**; 12.1 = 15,000.00; **12 = 15,000.00**; **14 =
   51,000.00**; **15 = 340,000.00**; `B1-X1` = 13,770.00; `B1-X2` = 37,230.00 (= A-1 box
   10.5 of test 7); `B1-X3` = 0.00.

9. (R42) Wizard: company 1, `B1`, end date 2026-11-30: "Show" is refused; the message
   gives 31/12/2025 as the nearest earlier fiscal year end. Same for `A1`.

10. (R38, R39) Company 1: add tag `IR-2 B-1 8.2` to account 61020800 and post
    2026-08-01: 61020800 30,000.00 / Bank 30,000.00. `B1` for FY 2026: 8.2 = 30,000.00,
    8.3 empty, **8 = 30,000.00**, **14 = 21,000.00**. `PL` 2026: `PL-G2` = 30,000.00
    (tags do not affect `PL`). Then adding tag `IR-2 B-1 8.1` to the same account is
    refused with a message naming 61020800, `B-1 8.1` and `B-1 8.2`. Adding tag
    `IR-2 A-1 4.1` to it is accepted.

### Closing entries, outside accounts, other fiscal years (sections B, C, E)

11. (R13, R18, R24, R29, R34) Company 1: create general journal "Cierre" with "Year-end
    closing journal" = yes and post in it, 2026-12-31: debit 41010100 200,000.00,
    41020200 150,000.00; credit 41030100 10,000.00, 51010100 114,000.00, 61010100
    120,000.00, 61040200 40,000.00, 61070300 15,000.00, 71020200 13,770.00, 33020100
    37,230.00. Results for end date 2026-12-31: `PL` 2026 identical to test 4; `BS`
    identical to test 1 (`BS-E6` = 37,230.00, now from 33020100); `CF` identical to test
    6; `B1` identical to test 8; `A1` 10.5 = 37,230.00. Then set the journal's flag to
    no: `PL-R8` (2026) is empty or 0.00 and `PL-I1` is empty or 0.00, while `BS-E6`
    stays 37,230.00 and `BS-CHK` 0.00.

12. (R18) Continue test 11 (flag yes) and post, 2027-01-02, in "Operaciones varias":
    33020100 37,230.00 / 33010100 37,230.00. `BS` at 31/01/2027 (comparative no):
    `BS-E5` = 95,630.00; `BS-E6` = 0.00 (33020100 has lines that net to zero, and no PL
    line is dated in January 2027); `BS-T5` = 1,095,630.00; `BS-CHK` = 0.00.

13. (R11, R9) Company 1: create account `99000001` "Cuenta de prueba fuera del
    catálogo", type Current Assets, and post 2026-06-01: 99000001 5,000.00 / Bank
    5,000.00. End date 2026-12-31: `BS-A1` = 956,400.00, `BS-A13` = 5,000.00, `BS-T1` =
    1,710,600.00, `BS-CHK` = 0.00; `CF` 2026: `CF-X1` = −5,000.00, `CF-NET` =
    256,400.00, `CF-C1` = 956,400.00, `CF-CHK` = 0.00; `PL` unchanged from test 4; `A1`:
    1.1 = 956,400.00, **1 = 1,565,600.00**, **6 = 1,705,600.00**, **11 = 1,710,600.00**,
    `A1-X1` = 5,000.00, `A1-X2` = −5,000.00.

14. (R13) Create a sale journal and try to set "Year-end closing journal" = yes on it:
    refused (the setting is not shown on the form; writing it raises a validation
    error).

### Fixture DO-2 and other tests

15. (R18, R41, R42) Company **"Agrícola Ficticia, SRL"**, RNC `199000021`, chart
    `l10n_do`, fiscal year ending 30 June. Posted entries: 2026-01-05 Bank 100,000.00 /
    31010300 100,000.00; 2026-06-15 61010100 10,000.00 / Bank 10,000.00; 2026-07-15
    61010100 4,000.00 / Bank 4,000.00.
    - `BS`, end date 2026-07-31, comparative no: column `Al 31/07/2026`, from
      2026-07-01; `BS-A1` = 86,000.00; `BS-E1` = 100,000.00; `BS-E5` = −10,000.00;
      `BS-E6` = −4,000.00; `BS-T5` = 86,000.00; `BS-CHK` = 0.00.
    - `PL`, end date 2026-07-31, comparative yes: columns `Del 01/07/2026 al 31/07/2026`
      (`PL-G1` 4,000.00, `PL-R8` −4,000.00) and `Del 01/07/2025 al 31/07/2025` (all
      empty).
    - `B1`, end date 2026-06-30: column `Año fiscal 01/07/2025 – 30/06/2026`; 6.1 =
      10,000.00; **14 = −10,000.00**. With end date 2026-07-31: refused (R42).
    - Wizard default end date on 2026-11-30 for this company: 2026-06-30 (R40).

16. (R4, R40) A company with Community's generic chart (not `do`) is not offered in the
    wizard's company field; a user whose only company has another chart gets the "needs
    the Dominican chart of accounts" message when opening the wizard.

17. (R9, R53, R58) Fresh company with chart `l10n_do`, one bank and one cash journal:
    - for each of `BS`, `A1` and `CF`, every account of the company is selected by
      exactly one leaf line (`CF`: every account under `1101` by no flow line, every
      other account by exactly one);
    - for `PL` and `B1`, every PL account is selected by exactly one leaf line, and no
      other account by any;
    - the 8-digit selectors of Appendices A–C all exist in the chart;
    - in particular 61010100 is in `B1-6.1` (not `B1-6.4`), 11010100 is in `BS-A1`,
      71010100 is in `BS-E5`, `A1-10.4` and `CF-F2`, and in no line of `PL` or `B1`.

18. (R46, R47) With Spanish (`es_DO` or `es`) active: `BS` template name reads "RD –
    Estado de situación financiera (NIIF para PYMES)", `BS-A1` reads "Efectivo y
    equivalentes de efectivo"; `A1` box 1.1 reads "Cajas y bancos" in both English and
    Spanish. KPI technical names: `bs_a1`, `a1_1_10`, `b1_12_10`, `a1_6`, `b1_x1` exist.

19. (R3) From the instance of test 1, MIS's Excel export produces a workbook whose rows
    include "Total assets" (or its Spanish label) with 1,710,600.00 and 1,642,000.00,
    and MIS's PDF export renders without error.

20. (R54) Uninstall the module on a database holding test 10's tag: the tags, the "IR-2
    box" field, the five templates and the journal setting are gone; account 61020800
    and every entry are unchanged.

21. (R40, R41, tour) HttpCase tour as an accounting user of company 1 (fixture DO-1):
    Accounting › Reporting › Dominican financial statements; choose "DO – Statement of
    financial position (NIIF for SMEs)", end date 31/12/2026, comparative yes; click
    "Show"; the MIS preview opens and the row "Total assets" shows 1,710,600.00 in the
    first column and 1,642,000.00 in the second.

## Integrations

- **OCA MIS Builder** (`mis_builder` 19.0.1.2.x, OCA/mis-builder): templates, KPIs,
  styles, instances, preview, PDF and Excel export. Expression modes used: `bale`,
  `bali`, `balp`, `balu`, account selectors as domains on `account.account` with `ref`
  (for tags), and a move-line filter excluding closing journals (R13). No change to MIS
  Builder itself.
- **Community `l10n_do`** chart of accounts (codes, groups, bank/cash prefixes).
- **DGII IR-2** (2026 workbook, annexes A-1 and B-1): the working papers reproduce the
  boxes for transcription; nothing is sent to DGII. The IR-2 is filed by the taxpayer in
  DGII's Oficina Virtual.
- **NIIF para PYMES** (IFRS for SMEs, adopted by ICPARD Resolución 002, Acta 2010-004):
  structure of the three statements.
- **Distribution**: the module belongs with the `do-accounting` profile, which already
  pins `mis_builder` (`specs/distribution.md`). Adding it to the profile is a separate
  change (Q10).

## Out of scope

- Statement of changes in equity and statement of comprehensive income (other
  comprehensive income); notes to the financial statements (Q7).
- IR-2 annexes other than A-1 and B-1 (A-2, A-3, B-2 … B-4, D, D-1, D-2, E, G, H-1, H-2,
  J), the tax adjustments that turn B-1's accounting result into taxable income, and any
  export in DGII's file format or upload to the Oficina Virtual (Q8).
- Consolidation across companies or branches, multi-currency presentation, and analytic
  filters beyond what MIS Builder offers natively on an instance (they keep working but
  are not specified or tested here).
- Budgets (`mis_builder_budget`) and cash-flow forecasts (`mis_builder_cash_flow`).
- Generic (non-Dominican) templates; `mis_template_financial_report` (PR #1485) once
  released can coexist.
- NIIF lines the `l10n_do` chart has no accounts for (biological assets, investment
  property at fair value, investments in associates and joint ventures by the equity
  method, non-controlling interests): companies that add such accounts see them in the
  residual lines (`BS-A12`, `BS-L11`, `BS-E4`) and may duplicate the template.
- A year-end closing wizard; the module only lets closing entries coexist with the
  statements (R13).

## Open questions

Each question has a default the implementation follows unless the maintainer answers
otherwise.

- **Q1. Sign of contra boxes in A-1 and B-1.** DGII's instructions say box 6 "sums"
  boxes 1 to 5 and box 1 of B-1 "sums" 1.1 to 1.5, while section 5 of A-1 (accumulated
  depreciation, provisions) and boxes 1.3–1.4 of B-1 (returns, discounts, marked "(-)")
  are contra amounts; elsewhere (annex D-2 notes) DGII writes "2.1 + 2.2 − 5.1". Does
  DGII expect these boxes typed as negative or as positive numbers? _Default: negative,
  so DGII's sum rules hold as written (R32, R35)._
- **Q2. Customer advances (`2203`).** The chart files "Anticipos o Garantías de
  Clientes" and "Depósitos por Identificar" under non-current liabilities (22); NIIF
  para PYMES 4.7 normally makes them current, and A-1 puts "Cobros anticipados" (7.5) in
  short-term creditors. _Default: current liabilities in `BS` (`BS-L9` is listed among
  current lines) and box 7.5 in `A1`._
- **Q3. Account 61040600.** Its name in Community's chart repeats 61040300's ("Gastos
  por Depreciación de Mobiliario y Equipos"), but it sits where the chart's pattern puts
  facilities (cf. 12020600 "Depreciación Acum. de Instalaciones"). _Default: B-1 box 9.3
  (category 3), not 9.2._ A Community fix to the name is a separate upstream matter.
- **Q4. Account 71020100 "Gastos por Impuestos".** It sits with 71020200 "Gastos por
  ISR" in group 7102. Is it income tax (below B-1 box 14) or other taxes (a B-1 expense
  box)? _Default: income tax, with 71020200 (`PL-T1`, `B1-X1`)._
- **Q5. Closing-journal flag (R13).** Keep it, or require that companies never post
  closing entries in Odoo? _Default: keep it._
- **Q6. Box tags (R38–R39).** Keep the per-box account tags for re-routing accounts in
  A-1/B-1? _Default: keep._
- **Q7. Statement of changes in equity.** _Default: a later issue, as another template
  in this module._
- **Q8. Other IR-2 annexes and sectors.** _Default: not planned; open an issue when a
  customer in banking, insurance or another B-variant sector needs them._
- **Q9. Results split when 33020100 keeps old balances.** If a company closes a year
  into 33020100 and never transfers it to 33010100, `BS-E6`/A-1 10.5 also include that
  older amount (totals stay right). _Default: accept and document it in the module's
  USAGE; no detection._
- **Q10. Distribution profile.** _Default: add `l10n_do_mis_reports` to the
  `do-accounting` profile in a separate PR after the module is merged._
- **Q11. B-1 box 5.** DGII derives it from annex D's inventory computation; we show the
  accounting cost of sales (R37). _Default: as specified; the accountant reconciles with
  annex D by hand._

---

## Appendix A. NIIF statements: lines and selectors

Columns: **ID**; **English label** (source); **Spanish label** (translation);
**Selectors** (prefixes, longest match within the template, R8) or **Formula**. "(h)"
marks a heading row (no value). Leaf lines are those with selectors.

### A.1 Statement of financial position (`BS`)

Sign: asset lines `B(S, d)`; liability and equity lines `−B(S, d)` (R17).

| ID       | English label                                    | Spanish label                                        | Selectors / formula                                        |
| -------- | ------------------------------------------------ | ---------------------------------------------------- | ---------------------------------------------------------- |
| `BS-HA`  | Assets (h)                                       | Activos (h)                                          | —                                                          |
| `BS-HA1` | Current assets (h)                               | Activos corrientes (h)                               | —                                                          |
| `BS-A1`  | Cash and cash equivalents                        | Efectivo y equivalentes de efectivo                  | `1101`                                                     |
| `BS-A2`  | Short-term investments                           | Inversiones a corto plazo                            | `1102`, `1109`                                             |
| `BS-A3`  | Trade and other receivables, net                 | Cuentas por cobrar comerciales y otras, neto         | `1103`, `1104`                                             |
| `BS-A4`  | Inventories, net                                 | Inventarios, neto                                    | `1105`, `1106`, `1107`                                     |
| `BS-A5`  | Tax credits and prepaid taxes                    | Créditos fiscales e impuestos pagados por anticipado | `1108`, `11100400`, `11100600`                             |
| `BS-A6`  | Prepayments                                      | Pagos anticipados                                    | `1110`                                                     |
| `BS-A7`  | Other current assets                             | Otros activos corrientes                             | `11` (residual)                                            |
| `BS-T0`  | Total current assets                             | Total activos corrientes                             | `BS-A1 + … + BS-A7`                                        |
| `BS-HA2` | Non-current assets (h)                           | Activos no corrientes (h)                            | —                                                          |
| `BS-A8`  | Property, plant and equipment, net               | Propiedad, planta y equipo, neto                     | `1201`, `1202`, `1203`, `1205`, `1206`, `1207`, `13`       |
| `BS-A9`  | Intangible assets                                | Activos intangibles                                  | `1204`                                                     |
| `BS-A10` | Long-term investments                            | Inversiones a largo plazo                            | `1208`                                                     |
| `BS-A11` | Deferred tax assets                              | Activos por impuesto diferido                        | `12090100`                                                 |
| `BS-A12` | Other non-current assets                         | Otros activos no corrientes                          | `1` (residual)                                             |
| `BS-T00` | Total non-current assets                         | Total activos no corrientes                          | `BS-A8 + … + BS-A12`                                       |
| `BS-A13` | Balances in accounts outside the chart's classes | Saldos en cuentas fuera de las clases del catálogo   | outside accounts (R11)                                     |
| `BS-T1`  | Total assets                                     | Total activos                                        | `BS-T0 + BS-T00 + BS-A13`                                  |
| `BS-HL`  | Liabilities (h)                                  | Pasivos (h)                                          | —                                                          |
| `BS-HL1` | Current liabilities (h)                          | Pasivos corrientes (h)                               | —                                                          |
| `BS-L1`  | Short-term borrowings and credit cards           | Préstamos a corto plazo y tarjetas de crédito        | `21010100`, `2105`                                         |
| `BS-L2`  | Trade and other payables                         | Cuentas por pagar comerciales y otras                | `2101`, `21020100`, `21021200`                             |
| `BS-L3`  | Employee benefits payable                        | Beneficios a empleados por pagar                     | `2102`                                                     |
| `BS-L4`  | Taxes and withholdings payable                   | Impuestos y retenciones por pagar                    | `2103`                                                     |
| `BS-L5`  | Short-term provisions                            | Provisiones a corto plazo                            | `2104`                                                     |
| `BS-L9`  | Customer advances and unidentified deposits      | Anticipos de clientes y depósitos por identificar    | `2203` (current, Q2)                                       |
| `BS-L6`  | Other current liabilities                        | Otros pasivos corrientes                             | `21` (residual)                                            |
| `BS-T2`  | Total current liabilities                        | Total pasivos corrientes                             | `BS-L1 + … + BS-L6 + BS-L9`                                |
| `BS-HL2` | Non-current liabilities (h)                      | Pasivos no corrientes (h)                            | —                                                          |
| `BS-L7`  | Long-term borrowings                             | Préstamos a largo plazo                              | `2201`                                                     |
| `BS-L8`  | Long-term employee benefits                      | Beneficios a empleados a largo plazo                 | `2202`                                                     |
| `BS-L10` | Long-term provisions                             | Provisiones a largo plazo                            | `2204`                                                     |
| `BS-L11` | Other non-current liabilities                    | Otros pasivos no corrientes                          | `2` (residual)                                             |
| `BS-T22` | Total non-current liabilities                    | Total pasivos no corrientes                          | `BS-L7 + BS-L8 + BS-L10 + BS-L11`                          |
| `BS-T3`  | Total liabilities                                | Total pasivos                                        | `BS-T2 + BS-T22`                                           |
| `BS-HE`  | Equity (h)                                       | Patrimonio (h)                                       | —                                                          |
| `BS-E1`  | Share capital                                    | Capital social                                       | `3101`                                                     |
| `BS-E2`  | Revaluation surplus                              | Superávit por revaluación                            | `3102`                                                     |
| `BS-E3`  | Legal reserve                                    | Reserva legal                                        | `3201`                                                     |
| `BS-E4`  | Other reserves and equity items                  | Otras reservas y partidas de patrimonio              | `3` (residual)                                             |
| `BS-E5`  | Retained earnings                                | Resultados acumulados                                | `3301`, `7101`, plus `U(PL accounts)` (R18)                |
| `BS-E6`  | Profit (loss) for the year                       | Resultado del ejercicio                              | `3302`, plus `Y(PL accounts)` incl. closing journals (R18) |
| `BS-T5`  | Total equity                                     | Total patrimonio                                     | `BS-E1 + … + BS-E6`                                        |
| `BS-T6`  | Total liabilities and equity                     | Total pasivos y patrimonio                           | `BS-T3 + BS-T5`                                            |
| `BS-CHK` | Difference (assets − liabilities and equity)     | Diferencia (activos − pasivos y patrimonio)          | `BS-T1 − BS-T6` (R19)                                      |

Notes. 13 (construction in progress) is part of property, plant and equipment. The
selector `11` (residual) of `BS-A7` loses to every 4-digit selector of the current-asset
lines, so it holds only accounts a company adds under unused groups (e.g. `1111…`). In
`BS-E5`/`BS-E6`, PL accounts are matched by their own rule (Terms), not by the
longest-match rule, and accounts under `7101` are in `BS-E5` only.

### A.2 Income statement (`PL`)

Universe: PL accounts only (R9). Sign: income lines `−M`, expense lines `M` (R22),
closing journals excluded.

| ID      | English label                             | Spanish label                              | Selectors / formula                     |
| ------- | ----------------------------------------- | ------------------------------------------ | --------------------------------------- |
| `PL-I1` | Sales of goods and services               | Ventas de bienes y servicios               | `41` (residual)                         |
| `PL-I2` | Sales returns and discounts               | Devoluciones y descuentos sobre ventas     | `4103`, `4104`                          |
| `PL-I3` | Revenue, net                              | Ingresos de actividades ordinarias, netos  | `PL-I1 + PL-I2`                         |
| `PL-C1` | Cost of sales                             | Costo de ventas                            | `5`                                     |
| `PL-GP` | Gross profit                              | Utilidad bruta                             | `PL-I3 − PL-C1`                         |
| `PL-HG` | Operating expenses (h)                    | Gastos de operación (h)                    | —                                       |
| `PL-G1` | Personnel expenses                        | Gastos de personal                         | `6101`                                  |
| `PL-G2` | General and administrative expenses       | Gastos generales y de administración       | `6102`                                  |
| `PL-G3` | Professional fees and contracted services | Honorarios y servicios contratados         | `6103`                                  |
| `PL-G4` | Depreciation and amortisation             | Depreciación y amortización                | `6104`                                  |
| `PL-G5` | Repairs and maintenance                   | Reparaciones y mantenimiento               | `6105`                                  |
| `PL-G6` | Representation, advertising and promotion | Representación, publicidad y promoción     | `6106`                                  |
| `PL-G7` | Other operating expenses                  | Otros gastos de operación                  | `6` (residual)                          |
| `PL-GT` | Total operating expenses                  | Total gastos de operación                  | `PL-G1 + … + PL-G7`                     |
| `PL-OP` | Operating result                          | Resultado de operación                     | `PL-GP − PL-GT`                         |
| `PL-F1` | Finance income                            | Ingresos financieros                       | `4201`, `4203`                          |
| `PL-F2` | Finance costs                             | Costos financieros                         | `6107`                                  |
| `PL-O1` | Other income                              | Otros ingresos                             | `4` (residual)                          |
| `PL-O2` | Other expenses                            | Otros gastos                               | `6108`, `7` (residual)                  |
| `PL-R7` | Result before income tax                  | Resultado antes de impuesto sobre la renta | `PL-OP + PL-F1 − PL-F2 + PL-O1 − PL-O2` |
| `PL-T1` | Income tax                                | Impuesto sobre la renta                    | `7102` (Q4)                             |
| `PL-R8` | Result for the period                     | Resultado del período                      | `PL-R7 − PL-T1`                         |

Notes. `PL-O1` holds 4202 (sales of assets), 4204 (exchange gains, recoveries, cash
surpluses, early-payment gains) and any other class-4 account outside 41/4201/4203.
`PL-O2` holds 6108 (extraordinary expenses) and any class-7 account other than 7101
and 7102. Exchange losses (61070800) are in `PL-F2` with the other financial expenses.

### A.3 Statement of cash flows (`CF`)

Sign: flow lines `−M(S, from, to)`, closing journals excluded (R28). Cash: `1101` (R27).

| ID       | English label                                            | Spanish label                                                  | Selectors / formula             |
| -------- | -------------------------------------------------------- | -------------------------------------------------------------- | ------------------------------- |
| `CF-HO`  | Operating activities (h)                                 | Actividades de operación (h)                                   | —                               |
| `CF-O1`  | Result for the period                                    | Resultado del período                                          | `−M(PL accounts)` (= `PL-R8`)   |
| `CF-O2`  | Depreciation, amortisation and impairment                | Depreciación, amortización y deterioro                         | `1202`, `1203`, `1206`, `1207`  |
| `CF-O3`  | (Increase) decrease in receivables                       | (Aumento) disminución en cuentas por cobrar                    | `1103`, `1104`                  |
| `CF-O4`  | (Increase) decrease in inventories                       | (Aumento) disminución en inventarios                           | `1105`, `1106`, `1107`          |
| `CF-O5`  | (Increase) decrease in tax credits and prepayments       | (Aumento) disminución en créditos fiscales y pagos anticipados | `1108`, `1110`                  |
| `CF-O6`  | (Increase) decrease in other current assets              | (Aumento) disminución en otros activos corrientes              | `11` (residual)                 |
| `CF-O7`  | Increase (decrease) in trade and other payables          | Aumento (disminución) en cuentas por pagar comerciales y otras | `2101`, `21021200`              |
| `CF-O8`  | Increase (decrease) in employee benefits payable         | Aumento (disminución) en beneficios a empleados                | `2102`, `2202`                  |
| `CF-O9`  | Increase (decrease) in taxes and withholdings payable    | Aumento (disminución) en impuestos y retenciones por pagar     | `2103`                          |
| `CF-O10` | Increase (decrease) in provisions                        | Aumento (disminución) en provisiones                           | `2104`, `2204`                  |
| `CF-O11` | Increase (decrease) in customer advances                 | Aumento (disminución) en anticipos de clientes                 | `2203`                          |
| `CF-O12` | Increase (decrease) in other liabilities                 | Aumento (disminución) en otros pasivos                         | `21` (residual), `2` (residual) |
| `CF-OT`  | Net cash from operating activities                       | Efectivo neto de actividades de operación                      | `CF-O1 + … + CF-O12`            |
| `CF-HI`  | Investing activities (h)                                 | Actividades de inversión (h)                                   | —                               |
| `CF-I1`  | Property, plant and equipment                            | Propiedad, planta y equipo                                     | `1201`, `1205`, `13`            |
| `CF-I2`  | Intangible assets                                        | Activos intangibles                                            | `1204`                          |
| `CF-I3`  | Investments                                              | Inversiones                                                    | `1102`, `1109`, `1208`          |
| `CF-I4`  | Other non-current assets                                 | Otros activos no corrientes                                    | `1` (residual)                  |
| `CF-IT`  | Net cash from investing activities                       | Efectivo neto de actividades de inversión                      | `CF-I1 + … + CF-I4`             |
| `CF-HF`  | Financing activities (h)                                 | Actividades de financiamiento (h)                              | —                               |
| `CF-F1`  | Borrowings, net                                          | Préstamos obtenidos (pagados), neto                            | `21010100`, `2105`, `2201`      |
| `CF-F2`  | Capital contributions and other equity movements         | Aportes de capital y otros movimientos de patrimonio           | `3` (residual), `7101`          |
| `CF-F3`  | Dividends and distributions of results                   | Dividendos y distribuciones de resultados                      | `3301`, `3302`, `21020100`      |
| `CF-FT`  | Net cash from financing activities                       | Efectivo neto de actividades de financiamiento                 | `CF-F1 + CF-F2 + CF-F3`         |
| `CF-X1`  | Movements in accounts outside the chart's classes        | Movimientos en cuentas fuera de las clases del catálogo        | outside accounts (R11)          |
| `CF-NET` | Net increase (decrease) in cash and cash equivalents     | Aumento (disminución) neto del efectivo y equivalentes         | `CF-OT + CF-IT + CF-FT + CF-X1` |
| `CF-C0`  | Cash and cash equivalents at the beginning of the period | Efectivo y equivalentes al inicio del período                  | `B(1101, from − 1 day)`         |
| `CF-C1`  | Cash and cash equivalents at the end of the period       | Efectivo y equivalentes al final del período                   | `B(1101, to)`                   |
| `CF-CHK` | Difference                                               | Diferencia                                                     | `CF-C0 + CF-NET − CF-C1` (R29)  |

Notes. The cash pseudo-line `1101` takes part in the longest-match rule, so no flow line
selects cash accounts (e.g. `CF-O6`'s `11` loses to `1101`). `CF-O2` uses the change in
accumulated depreciation and impairment rather than the expense, so disposals and
impairments land in the same line as the charge (our design). Dividends declared (debit
3301, credit 21020100) net to zero in `CF-F3` until paid.

## Appendix B. IR-2 annex A-1 (`A1`): boxes and selectors

Box names are DGII's (2026 workbook, sheet "A-1"), shown in sentence case. Sign: boxes
1.1–5.7 `B(S, d)`; boxes 7.1–10.6 `−B(S, d)` (R32). "—" = no `l10n_do` account feeds the
box; it is shown empty unless a tagged account feeds it (R38). Line IDs are `A1-<box>`.

| Box     | DGII box name                                                                  | Selectors / formula                                     |
| ------- | ------------------------------------------------------------------------------ | ------------------------------------------------------- |
| I       | Activos (heading)                                                              | —                                                       |
| 1       | Activos corrientes                                                             | `1.1 + … + 1.12`                                        |
| 1.1     | Cajas y bancos                                                                 | `1101`                                                  |
| 1.2     | Cuentas por cobrar a clientes                                                  | `11030101`, `11030201`, `11030210`                      |
| 1.3     | Cuentas por cobrar a relacionados                                              | `11030203`, `11030204`                                  |
| 1.4     | Otras cuentas por cobrar                                                       | `1103` (residual)                                       |
| 1.5     | Inventario de mercancías o productos terminados                                | `11050100`                                              |
| 1.6     | Inventario de materia prima                                                    | `11050200`                                              |
| 1.7     | Inventario de productos en proceso                                             | —                                                       |
| 1.8     | Otros inventarios                                                              | `1105` (residual)                                       |
| 1.9     | Mercancías en tránsito                                                         | `11050300`                                              |
| 1.10    | Gastos pagados por adelantado                                                  | `1110` (residual)                                       |
| 1.11    | Otros activos corrientes                                                       | `1108`, `11100600`, `11` (residual)                     |
| 1.12    | Dividendos a cuenta entregados en el ejercicio                                 | —                                                       |
| 2       | Activos fijos                                                                  | `2.1 + … + 2.7`                                         |
| 2.1     | Edificaciones (categoría I)                                                    | `12010102`, `12010103`, `12050100`                      |
| 2.2     | Edificaciones de explotaciones agropecuarias (categoría I)                     | —                                                       |
| 2.3     | Automóviles y equipos (categoría 2)                                            | `12010201`, `12010202`                                  |
| 2.4     | Otros activos fijos depreciables (categoría 3)                                 | `1201` (residual), `1205` (residual)                    |
| 2.5     | Otros activos fijos no depreciables (incluye terrenos urbanos)                 | `12010101`, `13`                                        |
| 2.6     | Otros activos fijos no depreciables (incluye terrenos rurales)                 | —                                                       |
| 2.7     | Revaluación de activos                                                         | —                                                       |
| 3       | Inversiones                                                                    | `3.1 + 3.2 + 3.3`                                       |
| 3.1     | Depósitos                                                                      | `11090200`, `11090400`                                  |
| 3.2     | Acciones                                                                       | `11020100`, `11090100`, `12080100`                      |
| 3.3     | Otras inversiones                                                              | `1102` (residual), `1109` (residual), `1208` (residual) |
| 4       | Otros activos                                                                  | `4.1 + 4.2 + 4.3`                                       |
| 4.1     | Otros activos no amortizables                                                  | `1` (residual)                                          |
| 4.2     | Impuesto sobre la renta diferido o anticipado                                  | `12090100`, `12090300`, `11100400`                      |
| 4.3     | Otros activos amortizables                                                     | `1204`, `12090200`, `12010104`                          |
| 5       | Provisiones para riesgos y gastos                                              | `5.1 + … + 5.7`                                         |
| 5.1     | Depreciación acumulada activos fijos (categoría I)                             | `12020100`, `12060100`                                  |
| 5.2     | Depreciación acumulada activos fijos edificaciones agropecuarias (categoría I) | —                                                       |
| 5.3     | Depreciación acumulada activos fijos (categoría 2)                             | `12020200`, `12020300`                                  |
| 5.4     | Depreciación acumulada activos fijos (categoría 3)                             | `1202` (residual), `1206` (residual)                    |
| 5.5     | Para cuentas incobrables                                                       | `1104`                                                  |
| 5.6     | Provisión de inventario                                                        | `1106`, `1107`                                          |
| 5.7     | Otras provisiones                                                              | `1203`, `1207`                                          |
| 6       | Total activos                                                                  | `1 + 2 + 3 + 4 + 5`                                     |
| II      | Pasivos y patrimonio (heading)                                                 | —                                                       |
| 7       | Acreedores a corto plazo                                                       | `7.1 + … + 7.6`                                         |
| 7.1     | Préstamos                                                                      | `21010100`, `2105`                                      |
| 7.2     | Cuentas por pagar                                                              | `21010200`, `21010300`, `21021200`                      |
| 7.3     | Impuestos por pagar                                                            | `2103`                                                  |
| 7.4     | Otras cuentas por pagar                                                        | `21` (residual)                                         |
| 7.5     | Cobros anticipados                                                             | `2203` (Q2)                                             |
| 7.6     | Aportes para futura capitalización                                             | —                                                       |
| 8       | Acreedores a largo plazo                                                       | `8.1 + … + 8.8`                                         |
| 8.1     | Préstamos hipotecarios                                                         | `22010200`                                              |
| 8.2     | Préstamos comerciales con instituciones financieras locales                    | `2201` (residual)                                       |
| 8.3     | Préstamos comerciales con instituciones financieras del exterior               | —                                                       |
| 8.4     | Préstamos con entidades relacionadas locales                                   | —                                                       |
| 8.5     | Préstamos con entidades relacionadas del exterior                              | —                                                       |
| 8.6     | Préstamos con entidades acogidas a regímenes especiales                        | —                                                       |
| 8.7     | Préstamos con organismos internacionales                                       | —                                                       |
| 8.8     | Préstamos con accionistas                                                      | `22012300`                                              |
| 9       | Otros pasivos                                                                  | `2` (residual)                                          |
| 10      | Patrimonio                                                                     | `10.1 + … + 10.6`                                       |
| 10.1    | Capital suscrito y pagado                                                      | `3101`                                                  |
| 10.2    | Reserva legal                                                                  | `3201`                                                  |
| 10.3    | Superávit revaluación de activos                                               | `3102`                                                  |
| 10.4    | Beneficios (pérdidas) de ejercicios anteriores                                 | `3301`, `7101`, plus `U(PL accounts)` (R34)             |
| 10.5    | Beneficio (pérdida) del ejercicio actual                                       | `3302`, plus `Y(PL accounts)` (R34)                     |
| 10.6    | Otras reservas                                                                 | `3` (residual)                                          |
| 11      | Total pasivos y patrimonio                                                     | `7 + 8 + 9 + 10`                                        |
| `A1-X1` | Outside accounts (not in the annex) — not a DGII box                           | outside accounts (R11, R33)                             |
| `A1-X2` | Difference (6 − 11) — not a DGII box                                           | `6 − 11`                                                |

Notes. Fixed-asset boxes follow DGII's tax categories (instructions, box 10 note of D-2:
category 2 = cars, light trucks, office furniture and equipment, computers; category 3 =
other depreciable assets). 12010104 (improvements to leased premises) goes to 4.3 as the
instructions direct. 13 (construction in progress) is non-depreciable until finished:
2.5. 1110 (residual) in 1.10 excludes 11100400 (ISR advances, 4.2) and 11100600 (asset
tax advances, 1.11) by the longest-match rule. 2201 (residual) in 8.2 holds 22010100 and
any other long-term loan account the company adds, except 22010200 and 22012300.

## Appendix C. IR-2 annex B-1 (`B1`): boxes and selectors

Box names are DGII's (2026 workbook, sheet "B-1"), shown in sentence case; box 11.3 does
not exist in the 2026 version. Sign: section I boxes `−M`, section II boxes `M` (R35);
closing journals excluded. Universe: PL accounts. Line IDs are `B1-<box>`.

| Box     | DGII box name                                                                                                 | Selectors / formula                                                                            |
| ------- | ------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| I       | Ingresos (heading)                                                                                            | —                                                                                              |
| 1       | Ingresos de operaciones netos                                                                                 | `1.1 + … + 1.5`                                                                                |
| 1.1     | Ingresos ventas locales                                                                                       | `4101` (residual), `4102` (residual)                                                           |
| 1.2     | Ingresos exportaciones                                                                                        | `41010200`, `41020200`                                                                         |
| 1.3     | Devoluciones s/venta (-)                                                                                      | `4103`                                                                                         |
| 1.4     | Descuento s/venta (-)                                                                                         | `4104`                                                                                         |
| 1.5     | Otros ingresos                                                                                                | `41` (residual)                                                                                |
| 2       | Ingresos financieros                                                                                          | `2.1 + … + 2.6`                                                                                |
| 2.1     | Intereses percibidos por inversiones financieras en instituciones reguladas por las autoridades monetarias    | `42010100`, `42010200`                                                                         |
| 2.2     | Intereses percibidos por inversiones financieras de instituciones no reguladas por las autoridades monetarias | —                                                                                              |
| 2.3     | Por dividendos                                                                                                | `4203`                                                                                         |
| 2.4     | Intereses por préstamos con entidades relacionadas                                                            | —                                                                                              |
| 2.5     | Intereses por préstamos con entidades no relacionadas                                                         | `42010300`                                                                                     |
| 2.6     | Otros ingresos financieros                                                                                    | `4201` (residual)                                                                              |
| 3       | Ingresos extraordinarios                                                                                      | `3.1 + … + 3.5`                                                                                |
| 3.1     | Por ventas de activos depreciables                                                                            | `4202`                                                                                         |
| 3.2     | Por ventas de bienes de capital                                                                               | —                                                                                              |
| 3.3     | Por diferencias positivas cambiarias                                                                          | `42040100`                                                                                     |
| 3.4     | Ingresos correspondientes a otros ejercicios                                                                  | —                                                                                              |
| 3.5     | Otros ingresos extraordinarios                                                                                | `4` (residual)                                                                                 |
| 4       | Total                                                                                                         | `1 + 2 + 3`                                                                                    |
| II      | Costos y gastos de operaciones (heading)                                                                      | —                                                                                              |
| 5       | Costo de venta                                                                                                | `5` (R37)                                                                                      |
| 6       | Gastos de personal                                                                                            | `6.1 + … + 6.7`                                                                                |
| 6.1     | Sueldos y salarios                                                                                            | `61010100`, `61010200`, `61010400`, `61010500`, `61010600`, `61010800`, `61011200`, `61011300` |
| 6.2     | Retribuciones complementarias                                                                                 | `61010300`                                                                                     |
| 6.3     | Seguros                                                                                                       | `61010202`, `61010203`, `61010204`                                                             |
| 6.4     | Aportación seguridad social                                                                                   | `61010102`, `61010103`, `61010104`, `61010201`                                                 |
| 6.5     | Aporte INFOTEP                                                                                                | `61010205`                                                                                     |
| 6.6     | Otros gastos de personal                                                                                      | `6101` (residual)                                                                              |
| 6.7     | ITBIS pagado en proporcionalidad                                                                              | —                                                                                              |
| 7       | Gastos por trabajos, suministros y servicios                                                                  | `7.1 + … + 7.8`                                                                                |
| 7.1     | Honorarios por servicios profesionales (personas físicas)                                                     | `610301` (residual)                                                                            |
| 7.2     | Honorarios por servicios profesionales (personas morales)                                                     | `610302` (residual)                                                                            |
| 7.3     | Honorarios por servicios del exterior (Ley No. 392-07)                                                        | —                                                                                              |
| 7.4     | Honorarios por servicios del exterior (personas físicas y morales)                                            | `610303`                                                                                       |
| 7.5     | Seguridad, mensajería, transportes y otros servicios (personas físicas)                                       | `61030108`, `61030109`, `61030110`                                                             |
| 7.6     | Seguridad, mensajería, transportes y otros servicios (personas morales)                                       | `61030208`, `61030209`, `61030210`, `61021200`, `61021300`                                     |
| 7.7     | Otros gastos por trabajos, suministros y servicios                                                            | `6102` (residual), `6103` (residual)                                                           |
| 7.8     | ITBIS pagado en proporcionalidad                                                                              | —                                                                                              |
| 8       | Arrendamientos                                                                                                | `8.1 + … + 8.4`                                                                                |
| 8.1     | De inmuebles (a personas físicas)                                                                             | —                                                                                              |
| 8.2     | De inmuebles (a personas morales)                                                                             | —                                                                                              |
| 8.3     | Otros arrendamientos                                                                                          | `61020800`                                                                                     |
| 8.4     | ITBIS pagado en proporcionalidad                                                                              | —                                                                                              |
| 9       | Gastos de activos fijos                                                                                       | `9.1 + … + 9.9`                                                                                |
| 9.1     | Depreciación de activos fijos (categoría 1)                                                                   | `61040100`                                                                                     |
| 9.2     | Depreciación de activos fijos (categoría 2)                                                                   | `61040200`, `61040300`                                                                         |
| 9.3     | Depreciación de activos fijos (categoría 3)                                                                   | `6104` (residual) (Q3)                                                                         |
| 9.4     | Reparaciones de activos fijos (categoría 1)                                                                   | `61050100`                                                                                     |
| 9.5     | Reparaciones de activos fijos (categoría 2 y 3)                                                               | `6105` (residual)                                                                              |
| 9.6     | Mantenimiento de los activos fijos                                                                            | `61030104`, `61030105`, `61030106`, `61030204`, `61030205`, `61030206`                         |
| 9.7     | Amortización bienes intangibles                                                                               | —                                                                                              |
| 9.8     | Amortización mejoras en propiedades arrendadas                                                                | —                                                                                              |
| 9.9     | ITBIS pagado en proporcionalidad                                                                              | —                                                                                              |
| 10      | Gastos de representación                                                                                      | `10.1 + … + 10.8`                                                                              |
| 10.1    | Relaciones públicas                                                                                           | `61060100`                                                                                     |
| 10.2    | Publicidad                                                                                                    | `61060200`                                                                                     |
| 10.3    | Viajes                                                                                                        | `61060300`, `61021500`                                                                         |
| 10.4    | Donaciones                                                                                                    | `61060400`                                                                                     |
| 10.5    | Donaciones a Proindustria (Ley No. 392-07)                                                                    | `61060500`                                                                                     |
| 10.6    | Otros gastos de representación                                                                                | `6106` (residual)                                                                              |
| 10.7    | Promociones                                                                                                   | `61060600`                                                                                     |
| 10.8    | ITBIS pagado en proporcionalidad                                                                              | —                                                                                              |
| 11      | Otras deducciones admitidas                                                                                   | `11.1 + 11.2 + 11.4`                                                                           |
| 11.1    | Primas de seguros                                                                                             | `61020600`, `61021100`                                                                         |
| 11.2    | Cuotas y otras contribuciones                                                                                 | `61021400`                                                                                     |
| 11.4    | Destrucción de inventario autorizado por DGII                                                                 | —                                                                                              |
| 12      | Gastos financieros                                                                                            | `12.1 + … + 12.10`                                                                             |
| 12.1    | Por préstamos con instituciones financieras locales                                                           | `61070100`, `61070300`                                                                         |
| 12.2    | Por préstamos con entidades del exterior                                                                      | —                                                                                              |
| 12.3    | Por préstamos con entidades relacionadas locales                                                              | —                                                                                              |
| 12.4    | Por préstamos con entidades relacionadas del exterior                                                         | —                                                                                              |
| 12.5    | Por préstamos con personas físicas                                                                            | —                                                                                              |
| 12.6    | Por préstamos con personas físicas relacionadas locales                                                       | —                                                                                              |
| 12.7    | Por préstamos con personas físicas relacionadas en el exterior                                                | —                                                                                              |
| 12.8    | Por retención de impuesto a la emisión de cheques y pagos por transferencias electrónicas (.0020)             | `61070200`                                                                                     |
| 12.9    | Por préstamos con entidades acogidas a regímenes especiales                                                   | —                                                                                              |
| 12.10   | Otros gastos financieros                                                                                      | `6107` (residual)                                                                              |
| 13      | Gastos extraordinarios                                                                                        | `13.1 + … + 13.8`                                                                              |
| 13.1    | Por pérdidas en ventas de activos depreciables                                                                | `61080200`                                                                                     |
| 13.2    | Por pérdidas en ventas de bienes de capital                                                                   | —                                                                                              |
| 13.3    | Pérdidas por cuentas incobrables                                                                              | `61080300`                                                                                     |
| 13.4    | Provisión cuentas incobrables                                                                                 | —                                                                                              |
| 13.5    | Por diferencias negativas cambiarias                                                                          | `61070800`                                                                                     |
| 13.6    | Otros gastos extraordinarios                                                                                  | `6` (residual), `7` (residual)                                                                 |
| 13.7    | Provisión de inventario                                                                                       | —                                                                                              |
| 13.8    | Otras provisiones                                                                                             | —                                                                                              |
| 14      | Beneficio (pérdida) del ejerc. antes de imp. sobre la renta                                                   | `4 − 5 − 6 − 7 − 8 − 9 − 10 − 11 − 12 − 13`                                                    |
| 15      | Total                                                                                                         | `5 + 6 + … + 14`                                                                               |
| `B1-X1` | Income tax expense (not in annex B-1) — not a DGII box                                                        | `7102` (Q4)                                                                                    |
| `B1-X2` | Net result — not a DGII box                                                                                   | `14 − B1-X1`                                                                                   |
| `B1-X3` | Check (4 − 15) — not a DGII box                                                                               | `4 − 15`                                                                                       |

Notes. Group `610101` ("Aportes a la Seguridad Social") also prefixes 61010100 (wages),
so box 6.4 lists its four accounts one by one rather than using `610101`; 61010100 goes
to 6.1. 61070800 (exchange losses) sits in group 6107 but goes to 13.5 by its longer
selector. `7` (residual) in 13.6 covers class-7 accounts other than 7101 (not a PL
account) and 7102 (`B1-X1`). DGII's box 12.8 label says ".0020" while the chart's
account 61070200 says 0.15%; the box takes the account whatever the rate.
