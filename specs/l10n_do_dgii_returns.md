---
module: l10n_do_dgii_returns
status: ready
spec_session: bb2c9624-da83-4f03-8d6d-46fc1cf78a92
date: 2026-11-30
---

# DGII monthly returns IT-1 (ITBIS) and IR-17 (other ISR withholdings), with the period's closing entries

## Purpose

Every Dominican ITBIS taxpayer files the ITBIS return (form **IT-1** with its **Anexo
A**) each month by the 20th of the following month, and every company that withheld
income tax (ISR) from suppliers, landlords, non-residents and others files the **IR-17**
(with its annex **R9C** for treaty rates) by the 10th. DGII's Oficina Virtual (OFV)
takes both as interactive forms: the accountant types the figures box by box. Since
2020, DGII no longer fills Anexo A for companies that invoice with e-CF, so those
companies must add up their own sales by fiscal-number type, payment method and income
type.

This module computes every IT-1, Anexo A, IR-17 and R9C box for a month from posted
journal entries, using exactly the same document, amount and withholding rules as
`l10n_do_dgii_formats` (606/607/609), so the return agrees with the formats that DGII
cross-checks it against. It shows where each figure comes from, lists what does not add
up before the return is filed, and, once filed, posts the period's **closing entry**: it
clears the period's ITBIS and withholding balances into the amounts payable to DGII (or
the credit carried forward) and sets the tax lock date. Users are the company's
accountants; the accounting manager marks a return as filed and posts its closing entry.

Requirements are numbered R1…R73. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. Spanish names in `code` style are DGII's names of forms,
sections and boxes and are kept so that users can match them with the OFV. The
implementation session cannot read DGII's forms, so Appendices A–D are the reference for
box numbers, formulas and rates.

### Terms used in this spec

| Term                   | Meaning                                                                                                                                                                          |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Return                 | One IT-1 (with Anexo A) or one IR-17 (with R9C) of one company for one period and version.                                                                                       |
| Period, P              | A calendar month, written `AAAAMM`, as in spec `l10n_do_dgii_formats`.                                                                                                           |
| Box                    | A numbered cell of a DGII form ("casilla"). "Anexo n" is box n of Anexo A, "IT-1 n" box n of the IT-1 form, "IR-17 n" and "R9C n" likewise.                                      |
| Column                 | Anexo A section IX splits boxes 45–56 into columns: local goods (`COMPRAS LOCALES`), services (`SERVICIOS`), imports (`IMPORTACIONES`) and total.                                |
| Layout                 | The version of a DGII form, chosen by the period (R3).                                                                                                                           |
| Formats spec, F-Rn     | `specs/l10n_do_dgii_formats.md` and its requirement Rn. This module depends on that module and reuses its computations.                                                          |
| Reported NCF, NCF type | As defined in the formats spec (F-R21 and its terms table).                                                                                                                      |
| Sales documents of P   | R19.                                                                                                                                                                             |
| Withholding date       | The date the formats spec gives a withholding (F-R36–F-R38): the settlement date for withholdings recorded on a document, the payment entry's date for withholdings on payments. |
| Late credit note       | A customer credit note issued more than 30 days after the document it credits (R21).                                                                                             |
| Ledger amount          | The sum of the company-currency balances of the journal items concerned, as booked.                                                                                              |
| Form amount            | The value DGII's form computes for a box from other boxes (for example 18 % of a base).                                                                                          |
| Tolerance              | R18.                                                                                                                                                                             |
| Finding                | A check result: error (blocks filing) or warning (does not), as in F-R55–F-R61.                                                                                                  |
| Closing entry          | The journal entry this module posts for a filed return (section I).                                                                                                              |

## Behaviour

### A. Scope, dependencies and layouts

- **R1.** The module works for companies whose country is the Dominican Republic and
  whose currency is DOP. Creating a return for another company is refused with a message
  naming the missing condition (same conditions as F-R1, F-R2).
- **R2.** The module depends on `l10n_do_dgii_formats` (and through it `l10n_do_ecf`,
  `l10n_do`, `account_debit_note`). It does not compute documents, periods, NCF,
  amounts, withholdings, withholding dates or payment splits on its own: it calls that
  module's rules F-R8 (period by accounting date), F-R21 (reported NCF), F-R26–F-R30
  (amounts in DOP, invoiced amount, tax categories and ITBIS treatment), F-R36–F-R38
  (settlement, withholdings and their dates), F-R43 (607 payment split) and F-R27's line
  selection (product lines). Where this spec says "as in the formats spec", the
  implementation reuses that module's code; it MUST NOT re-implement it differently (our
  design: one source of truth, so that IT-1 and IR-17 always agree with 606/607/609).
- **R3.** Two kinds of return: **IT-1** and **IR-17**. The layout is chosen by the
  period (from DGII's published forms, sources §1):

  | Kind  | Layout | Periods           | Form published by DGII                         |
  | ----- | ------ | ----------------- | ---------------------------------------------- |
  | IT-1  | `2020` | `202001` onwards  | IT-1 2020 with Anexo A (latest listed by DGII) |
  | IR-17 | `2025` | `202506`–`202606` | IR-17 2025 "Junio en adelante", with R9C       |
  | IR-17 | `2026` | `202607` onwards  | IR-17 2026 "Desde Julio 2026", with R9C        |

  Creating an IT-1 for a period before `202001`, or an IR-17 before `202506`, is refused
  with a message naming the first supported period (our design; Q10). Layouts are data
  in the code (Appendices A, B, D) so that a new DGII form adds a layout row (our
  design).

- **R4.** The module never contacts DGII. The user types the figures into the OFV (DGII
  takes IT-1 and IR-17 only as interactive forms; sources §1.3) and, optionally, records
  the OFV receipt number on the return (R9).

### B. Returns and their life cycle

- **R5.** A menu entry "DGII returns" under Accounting › Reporting lists returns. A
  return is identified by company, kind, period and version. Creating a second return
  with the same company, kind and period while one is not yet filed is refused.
- **R6.** **Compute** (states draft and computed) recomputes every computed box, its
  sources (R7) and all findings (section H) from current data, keeps the manual inputs
  (R8), and sets the state to computed. Computing reads only posted entries and writes
  nothing on journal entries (as F-R93).
- **R7.** The return view shows: company RNC, kind, period, layout, version, declaration
  type (`Normal` for version 1, `Rectificativa` from version 2; our design), due date
  (IT-1: the 20th of the month after P; IR-17: the 10th of the month after P; DGII
  instructions, sources §1.3; holidays not considered, our design), state, numbers of
  errors and warnings, and then every box of the layout in DGII's order, grouped by
  DGII's sections, with: box number, our English label, DGII's Spanish name (Appendix A,
  B, D), the quantity (Anexo A section II only), the amount (and, in Anexo A section IX,
  one amount per column), and the box's kind: computed, derived (a form formula over
  other boxes) or manual. A computed box with a non-zero amount opens the list of its
  **sources**: the documents or journal items that make it up, each with the amount it
  contributes (our design).
- **R8.** **Manual boxes** (listed per layout in Appendices A, B, D) are editable while
  the return is draft or computed. Changing one updates the derived boxes immediately
  and marks the return as needing Compute for findings (our design). Manual boxes
  default to 0. Manual liquidation boxes that reduce the amount payable (IT-1 28, 31,
  32, 61; IR-17 layout 2026 boxes 30 and 31 and their layout 2025 equivalents 27 and 28)
  each carry a **counterpart account** used by the closing entry (R63, R64).
  Previous-credit boxes (IT-1 29, IR-17 32) use the carried-forward accounts of R62
  instead.
- **R9.** **Mark as filed** (accounting manager; state computed; no errors) records who
  and when, and an optional OFV receipt number, and makes the return, its boxes, sources
  and findings read-only. State becomes filed.
- **R10.** **Post closing entry** (accounting manager; state filed; no closing entry
  yet) creates and posts the closing entry of section I. State becomes closed.
- **R11.** **New version** on a filed or closed return creates a draft return for the
  same company, kind and period with version + 1 and the previous version's manual boxes
  and manual entries copied. When computed, its view also lists every box whose amount
  or quantity differs from the previous version, with both values (our design).
- **R12.** Only draft and computed returns can be deleted. Filed and closed returns
  cannot be computed again or edited.
- **R13.** _Zero returns._ When every box of a computed IT-1 is 0, the view says that
  DGII takes an IT-1 without operations through the OFV option for zero returns
  ("Declaraciones en Cero"; DGII's IT-1 OFV guide). When every box of a computed IR-17
  is 0, the view says that DGII states the IR-17 applies only to companies that withheld
  or owe the complementary-benefits tax in the period (DGII's IR-17 guide). Mark as
  filed is allowed in both cases (our design).
- **R14.** **Print** produces a PDF with the header of R7 and every box with number,
  labels and amounts, in the layout's order (our design; not DGII's form design).
  **Export** produces a CSV file (UTF-8, comma-separated, header row) with the columns
  `section`, `box`, `column` (empty except Anexo A IX: `goods`, `services`, `imports`,
  `total`), `label_es`, `label_en`, `quantity` (empty except Anexo A II), `amount` (a
  dot and two decimals, no thousands separator). `section` is the form and DGII's
  section number: `ANEXO-II` … `ANEXO-IX`, `IT1-II`, `IT1-III`, `IT1-IV`, `IT1-V`,
  `IT1-A`, `IT1-B`, `IT1-C`, `IR17-II` … `IR17-VIII`, `R9C-II` (our design).

### C. Common rules

- **R15.** _Period and company._ A journal entry belongs to P when its accounting date
  (`date`) is in P (F-R8). Only posted entries of the return's company are read.
- **R16.** _Amounts_ are in DOP from company-currency balances (F-R26). Box amounts are
  shown positive; boxes that DGII subtracts (Anexo 4, 10) hold positive amounts and the
  formulas subtract them.
- **R17.** _Rounding._ Every amount is rounded half-up to 2 decimals (decimal
  arithmetic, not binary floats). A derived box is computed from the rounded values of
  the boxes it uses, exactly by the formula of Appendices A–D, then rounded once. A
  "rate × base" box (for example IT-1 16 = 18 % of IT-1 11) multiplies the rounded base
  by the exact rate and rounds the product once (our design; Q2). Exception: Anexo 55
  (R38).
- **R18.** _Tolerance_ for comparing a form amount with a ledger amount made of _n_ tax
  lines: the larger of 1.00 and 0.01 × _n_ (our design: per-document rounding of _n_
  lines can drift by up to half a cent each; Q13).
- **R19.** _Sales documents of P_: posted customer invoices and customer credit notes
  (`out_invoice`, `out_refund`; a customer debit note is an `out_invoice` with
  `debit_origin_id`) of the company in P that have a reported NCF (F-R21),
  **pre-electronic or e-NCF alike** and whatever their amount (unlike 607, which leaves
  out e-NCF and consumer invoices below the threshold, F-R5, F-R6, F-R49, F-R50). DGII's
  Anexo A counts all of them, including e-CF ("Factura electrónica (E-NCF)" in sections
  II–IV; sources §1.3). Customer documents of P without a reported NCF are not counted;
  each is listed in a warning (R57) (our design; Q17).
- **R20.** _NCF type → Anexo A section II box_ (DGII's Anexo A labels list the
  pre-electronic and electronic types of each box):

  | NCF type (pre-electronic / e-NCF) | Anexo box |
  | --------------------------------- | --------- |
  | 01 / 31 tax-credit invoice        | 1         |
  | 02 / 32 consumer invoice          | 2         |
  | 03 / 33 debit note                | 3         |
  | 04 / 34 credit note               | 4         |
  | 12 single-income record           | 5         |
  | 14 / 44 special tax regimes       | 6         |
  | 15 / 45 government                | 7         |
  | 16 / 46 exports                   | 8         |

  A sales document of P whose NCF type is not in this table (for example `11` or `41`,
  which are buyer-issued types) is an error on the return naming the document.

- **R21.** _Late credit note._ A customer credit note is late when its invoice date is
  more than 30 calendar days after the invoice date of the document it credits (Código
  Tributario Art. 338 as cited by DGII's IT-1 instructions; the same 30-day test as
  `IndicadorNotaCredito` in spec `l10n_do_ecf`). The credited document's date is taken,
  in this order: the invoice date of `reversed_entry_id`; the modified-document date
  that `l10n_do_ecf` keeps for the note; the invoice date of the posted customer
  document of the company whose reported NCF equals the note's reported modified NCF
  (F-R21). When none is found the note is treated as not late and gets a warning "date
  of credited document unknown" (our design; Q5).
- **R22.** _Withholdings made by the company in P_ (used by IT-1 section A and by
  IR-17): every withholding (tax category `itbis_withholding` or `isr_withholding`) that
  the formats spec attaches to a **vendor** document (`in_invoice`, `in_refund`,
  `in_receipt`) of the company, with or without a reported NCF, whose withholding date
  (F-R37) is in P, whatever the document's own period; plus every tax line of those
  categories on a posted entry of P that is neither an invoice, bill or receipt nor a
  payment entry reconciled with one (for example a miscellaneous entry paying
  dividends), dated by that entry's date. Each withholding has a **base** (the tax
  line's `tax_base_amount`, in DOP; for a payment withholding shared among documents
  (F-R37.2), the same share of it) and an **amount** (absolute value). Withholdings
  attached to customer documents are never in this set (our design).

### D. Tax attributes

All new fields on `account.tax`; presets for Community `l10n_do` taxes in Appendix C.

- **R23.** _IT-1 sales class_ (sale taxes of DGII category `itbis`): one of `18`, `16`,
  `9`, `8` (taxed at that rate), `exempt` (exempt local sales, Art. 343–344; Anexo-II
  box 4), `zero_rated` (exempt goods of Art. 343 ¶III–IV; IT-1 8), `construction_10`
  (ITBIS on 10 % of the price under Norma 07-07, Anexo 34). Default (our design): from
  the tax's percentage, 18 → `18`, 16 → `16`, 9 → `9`, 8 → `8`, 0 → `exempt`; otherwise
  empty. A sales document line whose ITBIS tax has no class is an error naming the tax.
- **R24.** _IT-1 purchase column_ (purchase taxes of category `itbis`): `goods`,
  `services` or `imports`. Default `goods` (our design).
- **R25.** _IT-1 purchase row_ (purchase taxes of category `itbis`): for taxes whose
  ITBIS treatment (F-R30) is "carried to cost", the non-deductible reason:
  `exempt_production` (Anexo 45), `fixed_assets` (Anexo 46) or `other` (Anexo 47,
  default); for taxes treated "deductible", the destination: `exported_goods` (Anexo
  49), `taxed_goods` (Anexo 50), `taxed_services` (Anexo 51) or empty, meaning the
  company's default destination (company setting, default `taxed_goods`; our design;
  Q18). Taxes treated "subject to proportionality" go to Anexo 53 and need no row.
- **R26.** _IT-1 withholding box_ (purchase taxes of category `itbis_withholding`): one
  of IT-1 39 (services of individuals), 40 (services of non-profit entities, Norma
  01-11), 42 (companies, Norma 07-09), 43 (companies, Norma 02-05 and 07-07), 44 / 45
  (taxpayers in the simplified regime RST, 18 % / 16 %), 47 / 48 (goods bought on a
  purchase receipt, Norma 05-19, 18 % / 16 %). A withholding of R22 whose tax has no box
  is an error naming the tax. Labels and the rates the form applies are in Appendix A.
- **R27.** _IR-17 concept_ (purchase taxes of category `isr_withholding`): one of the
  concepts of Appendix B (lines 1–24), or `treaty` with a **treaty country** (Spain or
  Canada) and a **treaty income type** (Appendix D, 1–16). Default (our design) from the
  tax's 606 ISR withholding type (F-R31): `01` → line 1, `02` → 2, `03` → 16, `07` → 12,
  `08` → 13, `09` → 21; types `04`, `05`, `06` and taxes without a type get no default.
  A withholding of R22 whose tax has no concept is an error naming the tax.
- **R28.** The attributes of R23–R27 are shown on the tax form in a "DGII returns" group
  only for taxes of the matching category and use, and are editable by the accounting
  manager (as F-R92).

### E. IT-1 Anexo A

Box numbers, DGII names and formulas: Appendix A.1.

- **R29.** _Section II (operations by NCF type)._ For each box 1–8, the quantity is the
  number of sales documents of P whose NCF type maps to it (R20), and the amount is the
  sum of their invoiced amounts (F-R27: product lines, untaxed, made positive). Credit
  notes (box 4) are all counted, late or not. Box 9 (other operations, positive) is the
  sum of the invoiced amounts of the **late** credit notes of P (quantity: their number)
  plus the manual positive entries (R30); DGII's instructions say to use box 9 for
  credit notes more than 30 days old that affect the period's operations, so that they
  do not reduce the period's taxable operations (our reading; Q5). Box 10 (other
  operations, negative) is the sum of the manual negative entries. Box 11 = 1 + 2 + 3 −
  4 + 5 + 6 + 7 + 8 + 9 − 10.
- **R30.** _Manual other operations._ While a return is draft or computed, the user may
  add entries with: description, sign (positive → box 9, negative → box 10), amount,
  quantity (default 1) and the IT-1 class they belong to (one of IT-1 2, 3, 4, 5, 8, 11,
  12, 13, 14, 15). A positive entry adds its amount to that IT-1 box; a negative entry
  subtracts it (R40). DGII's examples for box 9 are promotional samples at cost, stock
  shortages and goods taken for own use; for box 10, amounts on fiscal documents that
  are not ITBIS operations, such as a first-plate tax collected for the State (our
  words).
- **R31.** _Section III (by payment type, taxes included)._ Boxes 12–18 are the sums,
  over the invoices and debit notes among the sales documents of P (credit notes
  excluded; our design, Q9), of the seven columns of the 607 payment split computed as
  of the last day of P (F-R43): cash → 12, cheque/transfer/deposit → 13, card → 14, sale
  on credit → 15, gift certificates → 16 (always 0, F-R44), barter → 17, other → 18. Box
  19 = 12 + … + 18. DGII states box 19 need not equal box 11.
- **R32.** _Section IV (by income type, untaxed)._ Boxes 20–25 are the invoiced amounts
  of the sales documents of P by the document's income type (`l10n_do_ecf`
  `TipoIngresos`: 01 → 20, 02 → 21, 03 → 22, 04 → 23, 05 → 24, 06 → 25), invoices and
  debit notes added and all credit notes subtracted (our design; Q9). Manual other
  operations are not included (our design). Box 26 = 20 + … + 25. A box that would be
  negative is shown as computed with a warning (our design).
- **R33.** _Section V (computable payments: ITBIS withheld from the company)._
  - Box 29 and box 31: every ITBIS withholding (category `itbis_withholding`) that the
    formats spec attaches to a sales document of the company (on the document or on a
    reconciled payment, F-R37) and whose withholding date is in P, whatever the
    document's period and whether or not it has an NCF. Withholdings on documents whose
    NCF type is 15 or 45 (government) go to box 31 (withholdings by State entities); all
    others go to box 29 (Norma 02-05) (our design; Q8).
  - Boxes 27 (card acquirers, Norma 08-04), 28 (air-ticket sales, BSP-IATA) and 30
    (hotel packages): each is the balance (debit − credit) of the posted journal items
    of P on the account the company maps to that box in settings (R62); no account
    mapped → 0 (our design; Q8).
  - Box 32 (ITBIS perceived) is always 0: DGII states the field stays disabled until a
    perception regime exists.
  - Box 33 = 27 + 28 + 29 + 30 + 31 + 32.
- **R34.** _Sections VI (builders) and VII (commission agents)._ Each of boxes 34, 35,
  39, 40 has a "total invoiced" and an "amount subject to ITBIS"; box 36 has only the
  amount. Box 34's total invoiced is the sum of the invoiced amounts of product lines
  whose ITBIS tax has class `construction_10` on the sales documents of P (invoices and
  debit notes added, non-late credit notes subtracted) plus a manual addition; its
  amount is 10 % of its total invoiced (DGII: the form computes 10 %). Boxes 35, 36, 39
  and 40 are manual (our design; Q7). Box 37 total invoiced = 34 + 35, amount = 34 +
  35 + 36; box 38 = box 37 total invoiced − box 37 amount; box 41 total invoiced = 39 +
  40, amount = 39 + 40; box 42 = box 41 total invoiced − box 41 amount.
- **R35.** _Section VIII (informative)._ Box 43 = the invoiced amount of the late credit
  notes of P (R21). Box 44 = the sum of 606 field 10 (`Total Monto Facturado`) over the
  606 first-report rows of P (F-R38) whose NCF type is 14 or 44, credit notes subtracted
  (our reading of DGII's "comes from the 606"; Q15).
- **R36.** _Section IX sources (ITBIS paid)._
  1. For each vendor document that gives a **606 first-report row in P** (F-R4, F-R38),
     each of its tax lines whose tax has DGII category `itbis` and whose IT-1 purchase
     column is not `imports` contributes its ITBIS amount (positive for bills and
     receipts, negative for vendor credit notes) to the column of its tax (R24) and to
     the row of its tax: treatment "carried to cost" → its non-deductible reason (45, 46
     or 47); "deductible" → its destination (49, 50 or 51, or the company default);
     "subject to proportionality" → 53.
  2. Each tax line, on any posted entry of the company in P, whose tax has category
     `itbis` and IT-1 purchase column `imports` contributes its ledger amount (debit −
     credit) to the imports column of the row given by its treatment as above, whether
     or not the entry is in 606 (our design: DGII validates the imports column against
     customs payments, not against 606; Q3).
  3. ITBIS tax lines of purchase taxes on vendor documents of P without a reported NCF
     contribute nothing; R57 lists them.
- **R37.** _Section IX formulas_, per column (goods, services, imports) and for the
  total column (the sum of the three rounded columns): 48 = 45 + 46 + 47; 52 = 49 + 50 +
  51; 55 per R38; 56 = 52 + 55.
- **R38.** _Proportionality._ Box 54 (coefficient) uses IT-1 boxes: N = IT-1 2 + IT-1
  5 + IT-1 10, D = IT-1 1 (DGII's form formula; Q4). It is shown as a percentage rounded
  half-up to two decimals (N ÷ D × 100). Box 55 per column = box 53 of that column × N ÷
  D computed with the exact quotient and rounded once to cents, **not** with the rounded
  percentage: DGII's six worked examples in its IT-1 2020 instructions all give this
  result and not the one from the rounded percentage (sources §1.3; for example
  30,960.00 × 1,202,000 ÷ 2,002,000 = 18,588.37, while 30,960.00 × 60.04 % = 18,588.38).
  Box 54 is shown when box 53 total is non-zero, or when IT-1 9 and IT-1 10 are both
  non-zero (DGII: a taxpayer with both taxed and exempt income declares the coefficient
  even without proportional ITBIS); otherwise it is empty. When D is 0 and box 53 is
  not, the coefficient is 0.00, box 55 is 0 and a warning says so (our design).
- **R39.** _IT-1 class of a sales line._ Each product line of a sales document of P has
  exactly one tax of DGII category `itbis`; a line with none or with two is an error
  naming the document. Its IT-1 box is, in this order (our design, from the meaning of
  each box in DGII's instructions):

  1. class `exempt` or `zero_rated` on a document of NCF type 16 or 46 (exports): IT-1 2
     when the line's product is goods or combo or has no product, IT-1 3 when it is a
     service;
  2. class `exempt` on a document of NCF type 14 or 44 (sales to special regimes): IT-1
     5 (exempt by destination);
  3. class `18` on a document whose income type is `05` (sale of depreciable assets):
     IT-1 15;
  4. class `construction_10`: 10 % of the line's invoiced amount to IT-1 11 and the rest
     to Anexo VI (R34) and so to IT-1 6;
  5. otherwise the class's box: `18` → IT-1 11, `16` → 12, `9` → 13, `8` → 14, `exempt`
     → 4, `zero_rated` → 8.

  The line's invoiced amount (untaxed, DOP, F-R26/F-R27) is added for invoices and debit
  notes, subtracted for credit notes that are not late, and ignored for late credit
  notes (they stay in the operations through Anexo 9, R29).

- **R40.** _IT-1 section II._ IT-1 1 = Anexo 11. IT-1 2, 3, 4, 5, 8, 11, 12, 13, 14, 15
  are the sums of R39 for their box plus the manual entries of R30 of that class
  (positive added, negative subtracted). IT-1 6 = Anexo 38. IT-1 7 = Anexo 42. IT-1 9 =
  2 + … + 8. IT-1 10 = 1 − 9. DGII states that 11 + 12 + 13 + 14 + 15 must equal 10;
  when it does not, the return has an error giving both values (this can only happen
  through manual entries in Anexo VI–VII, R34).

### F. IT-1 form: liquidation and section A

Box numbers, names and formulas: Appendix A.2.

- **R41.** _Liquidation._ IT-1 16 = 18 % of 11, 17 = 16 % of 12, 18 = 9 % of 13, 19 = 8
  % of 14, 20 = 18 % of 15 (each rounded once, R17); 21 = 16 + … + 20; 22, 23, 24 =
  Anexo 56 in the goods, services and imports columns; 25 = 22 + 23 + 24; 26 = 21 − 25
  when positive, else 0; 27 = 25 − 21 when positive, else 0.
- **R42.** _Balances and payments._ IT-1 28 (authorised offsets and refunds), 31 (other
  payments on account) and 32 (authorised compensations and refunds) are manual. IT-1 29
  (previous credit) defaults to IT-1 34 of the latest version of the company's IT-1 for
  the month before P in state filed or closed; when there is none it is 0 and the return
  gets the warning "no filed IT-1 for the previous period: enter the previous credit if
  any". The user may override it; an override different from the default gets a warning
  showing both (our design; DGII checks this box against the taxpayer's account). IT-1
  30 = Anexo 33.
- **R43.** _Result._ Let X = 26 − 28 − 29 − 30 − 31 − 32. When 26 > 0: IT-1 33 = X if
  X > 0, else 0, and IT-1 34 = −X if X < 0, else 0. When 26 = 0: IT-1 33 = 0 and IT-1 34
  = 27 + 28 + 29 + 30 + 31 + 32 (DGII's instructions for boxes 33 and 34).
- **R44.** _Penalties._ IT-1 35 (surcharges), 36 (compensatory interest), 37
  (sanctions), 64, 65, 66 are manual and default to 0; the module does not compute
  surcharges or interest (our design; Q11). IT-1 38 = 33 + 35 + 36 + 37.
- **R45.** _Section A bases._ For each withholding of R22 with category
  `itbis_withholding`, its base is added to the IT-1 box of its tax (R26). IT-1 41 =
  39 + 40; 46 = 44 + 45; 49 = 47 + 48.
- **R46.** _Section A amounts._ IT-1 50 = 18 % of 41; 51 = 18 % of 42; 52 = 18 % × 30 %
  of 43 (one rounding of base × 0.054); 53 = 18 % of 44; 54 = 16 % of 45; 55 = 53 + 54;
  56 = 18 % of 47; 57 = 16 % of 48; 58 = 56 + 57; 59 = 0 (perception disabled); 60 = the
  sum of 50, 51, 52, 55, 58 and 59; 61 manual (payments on account); 62 = 60 − 61 when
  positive, else 0; 63 = 61 − 60 when positive, else 0; 67 = 62 + 64 + 65 + 66; 68 =
  38 + 67.
- **R47.** _Section A against the ledger._ For each of the groups {39, 40} → 50, {42} →
  51, {43} → 52, {44} → 53, {45} → 54, {47} → 56, {48} → 57, the form amount is compared
  with the sum of the amounts of the same withholdings. A difference above the tolerance
  (R18, _n_ = number of withholdings in the group) is an **error** on the form box
  naming both amounts and the rate the form applies (our design: the OFV computes the
  ITBIS from the base, so a withholding at another rate, for example the old 75 % on
  purchase receipts, would be declared wrong). A smaller difference is kept and booked
  by the closing entry (R63).

### G. IR-17 and R9C

Lines, rates and box numbers per layout: Appendix B; R9C: Appendix D.

- **R48.** _Lines._ For each IR-17 line of the layout, the taxable amount
  (`MONTO IMPONIBLE`) is the sum of the bases of the withholdings of R22 with category
  `isr_withholding` whose tax's concept (R27) is that line, and the tax is the base
  times the line's rate for the layout (Appendix B), rounded once. A withholding whose
  concept is not a line of the period's layout (for example line 22, royalties to
  non-residents, in a `202606` return) is an error naming the tax and the period.
- **R49.** _Lines against the ledger._ For each line, the form tax is compared with the
  sum of the withheld amounts. A difference above the tolerance (R18) is an **error** on
  the line naming the withheld amount, the form amount, the rate and the period (our
  design: the OFV computes the tax from the base at the form's rate; a tax at an older
  rate, such as 15 % in `202606` or 10 % in `202607` for fees, shows up here as in
  F-R96).
- **R50.** _R9C._ Withholdings of concept `treaty` are grouped by treaty country and
  treaty income type into R9C boxes 1–16 (Spain) and 18–33 (Canada). Each R9C box shows
  the taxable amount (sum of bases), the withheld amount (sum of amounts) and the rate
  as withheld ÷ taxable × 100, rounded half-up to two decimals (DGII's R9C leaves the
  rate to the taxpayer; our design; Q14). R9C 17 = 1 + … + 16, 34 = 18 + … + 33, 35 =
  17 + 34 (withheld amounts). The R9C appears on every IR-17 (DGII: the annex is
  mandatory even when empty).
- **R51.** _Totals and liquidation_ (layout 2026 numbering; layout 2025 in Appendix
  B.2): IR-17 25 = sum of the taxes of lines 1–24; 26 = R9C 35; 27 = 25 + 26; 28
  (complementary benefits): a manual taxable amount (the total of DGII's IR-9 annex,
  which the module does not build; Q12) and a tax of 27 % of it; 29 = 27 + tax of 28; 30
  (authorised offsets), 31 (payments on account) manual; 32 (previous credit) defaults
  to IR-17 34 of the latest filed or closed IR-17 of the month before P, else 0, and may
  be overridden (as R42, without the missing-return warning); 33 = 29 − 30 − 31 − 32
  when positive, else 0; 34 = 30 + 31 + 32 − 29 when positive, else 0; 35 and 36
  (surcharges, interest) manual; 37 = 33 + 35 + 36.

### H. Checks and consistency with 606, 607 and 609

- **R52.** Each finding has a severity, the box it concerns (or none), a message in the
  user's language and links to the documents or records to fix (as F-R55). Errors block
  Mark as filed (R9); warnings do not.
- **R53.** _Formats sent first._ DGII requires 606 and 607 to be sent before the IT-1.
  An IT-1 gets a warning for each of 606 and 607 of P that has no version in state sent
  in `l10n_do_dgii_formats`. An IR-17 gets the same warning for 606, and for 609 when P
  has bills of NCF type 17 or 47.
- **R54.** _Agreement with the formats as sent._ When the latest sent version of a
  formats report of P exists, the return compares its own figures with that report's
  rows and gives a warning per difference, listing the documents whose rows differ (our
  design: something changed after the formats were sent; DGII matches the return with
  them):
  1. Anexo 52 + 53 (goods + services) plus the ITBIS of import-column taxes on 606 rows
     of P versus the sum of 606 field 15 (credit notes subtracted);
  2. Anexo 48 (goods + services) versus the sum of 606 field 14;
  3. the ledger amount of the section-A withholdings that come from vendor documents
     with a reported NCF versus the sum of 606 field 12 over all 606 rows of P;
  4. the IR-17 withheld amounts that come from vendor documents with a reported NCF
     versus the sum of 606 field 18 plus 609 field 13 over all rows of P;
  5. for each pre-electronic NCF type, the quantity and amount of Anexo II versus the
     607 rows of that type (607 field 8), plus the consumer invoices below the threshold
     (F-R49).
- **R55.** _DGII's blocking checks, reproduced as errors_ (DGII's IT-1 instructions: the
  OFV refuses the return in these cases), computed against 606 as the formats module
  computes it now:
  1. Anexo 56 goods + services greater than the sum of 606 field 15 of P (credit notes
     subtracted, import-column ITBIS excluded);
  2. IT-1 60 smaller than the sum of 606 field 12 of P.
- **R56.** _ITBIS charged against the ledger._ The ledger amount of ITBIS charged is the
  sum, over the sales documents of P, of their tax lines of DGII category `itbis`
  (credit notes subtracted). It is compared with IT-1 21. The view lists the explained
  part: ITBIS on late credit notes (the module adds them back, R39), ITBIS of manual
  entries (rate of their class × amount), and the rounding of R17. If the unexplained
  remainder exceeds the tolerance (_n_ = number of tax lines), the return gets a warning
  with the amounts; the explained part alone gets a warning listing the late credit
  notes and manual entries (our design).
- **R57.** _Not counted._ Warnings list: customer documents of P without a reported NCF
  (R19); vendor documents of P without a reported NCF that carry ITBIS of purchase taxes
  whose column is not `imports` ("ITBIS not deductible this period: the document has no
  fiscal number"; DGII allows deducting at most the 606's ITBIS); tax lines of P of DGII
  category `itbis`, other than import-column taxes, on entries that are neither sales
  nor vendor documents (for example a manual entry on an ITBIS account) (our design).
- **R58.** _Norma General 02-26._ From 16 September 2026, companies do not withhold the
  ITBIS of Norma 02-05 and its amendments (which include Norma 07-09) from another
  company that is an authorised electronic issuer when the operation is invoiced with an
  e-CF; the rule applies to payments made from that date, even for earlier invoices
  (Norma General 02-26, DGII answer CA5432). An IT-1 withholding of R22 in box 42 or 43
  gets a warning naming the document and the Norma when: its withholding date is on or
  after 2026-09-16; the document's reported NCF is an e-NCF; the supplier's
  identification is 9 digits (RNC); and the supplier's "electronic issuer since" date
  (F-R69) is set and on or before the document's invoice date (our design to warn; the
  withholding was made and is still declared).
- **R59.** _IR-17 before IT-1._ DGII's IT-1 instructions say section-A withholdings
  should already be declared in the IR-17, and the OFV warns otherwise. An IT-1 whose
  box 60 is not 0 gets a warning when the company's IR-17 of P is not filed or closed.
- **R60.** _Other warnings:_ the period has not ended (today is on or before the last
  day of P); a box of Anexo IV would be negative (R32); the coefficient cannot be
  computed (R38); a previous-credit override (R42); for a new version, R11's differences
  are shown as information, not findings.
- **R61.** _Errors_ (summary): R1/R3 conditions, R20, R23, R26, R27, R39, R40, R47, R48,
  R49, R55.

### I. Closing entries

- **R62.** _Settings_ (company, accounting manager). Defaults are the `l10n_do` chart
  accounts named; none are created (our design):

  | Setting                                                 | Default                             |
  | ------------------------------------------------------- | ----------------------------------- |
  | Closing journal (type general)                          | the company's miscellaneous journal |
  | ITBIS payable account (IT-1 33)                         | none                                |
  | ITBIS withholdings payable account (IT-1 62)            | the ITBIS payable account           |
  | ITBIS credit carried forward account (IT-1 29, 34)      | `11080303`                          |
  | Non-admitted proportional ITBIS account (Anexo 53 − 55) | `51010500`                          |
  | Return differences account (ITBIS and ISR)              | none                                |
  | ISR withholdings payable account (IR-17 33)             | none                                |
  | ISR credit carried forward account (IR-17 32, 34)       | none                                |
  | Complementary-benefits tax expense account (IR-17 28)   | none                                |
  | Accounts for Anexo 27, 28 and 30                        | none                                |
  | Default deductible destination (R25)                    | taxed goods                         |

  Posting a closing entry that needs an unset account is refused with a message naming
  the setting.

- **R63.** _IT-1 closing entry_ (our design). Dated the last day of P, in the closing
  journal, reference `IT-1 AAAAMM v<version>`, with one line per account and purpose,
  each labelled with the boxes it settles. Its lines carry no taxes and no tax grids.

  1. _ITBIS charged:_ for each account, the opposite of the ledger balance of the
     sales-document tax lines of R56 on that account (so a credit balance on `21030102`
     becomes a debit).
  2. _ITBIS paid:_ for each account, the opposite of the ledger balance of the tax lines
     counted in Anexo IX rows 49–51 and 53 (R36). Tax lines treated "carried to cost"
     are not touched. Only tax lines whose distribution line has Community's "Tax
     Closing Entry" flag (`use_in_tax_closing`) are cleared; others are left and listed
     in a warning.
  3. _Non-admitted proportional ITBIS:_ debit of Anexo 53 − 55 (total column) on its
     account.
  4. _Withheld from the company:_ for each account, the opposite of the withheld amounts
     counted in boxes 29 and 31 (R33); credit of Anexo 27, 28, 30 on their mapped
     accounts.
  5. _Previous credit:_ credit of IT-1 29 on the carried-forward account.
  6. _Manual reductions:_ credit of IT-1 28, 31, 32 on their counterpart accounts (R8).
  7. _Result:_ credit of IT-1 33 on the ITBIS payable account; debit of IT-1 34 on the
     carried-forward account.
  8. _Withheld by the company:_ for each account, the opposite of the withheld amounts
     of the section-A withholdings of R22 (debits on the liability accounts); credit of
     IT-1 62 on the ITBIS withholdings payable account; credit of IT-1 61 on its
     counterpart account; debit of IT-1 63 on the counterpart account of 61.
  9. _Difference:_ whatever balances the entry goes to the return differences account,
     labelled with the explanation of R56 (late credit notes, manual entries, rounding).

  Penalties (35–37, 64–66) are not booked (our design: they are booked with the
  payment). Posting the entry also sets the company's tax lock date to the last day of P
  when it is empty or earlier (our design; Community 19.0 then moves later-dated taxed
  documents of P to the next open period, which the next return picks up by F-R8; Q6).

- **R64.** _IR-17 closing entry_ (our design). Dated the last day of P, reference
  `IR-17 AAAAMM v<version>`: for each account, the opposite of the withheld amounts of
  the ISR withholdings of R22 (lines 1–24 and R9C); debit of the tax of box 28 on the
  complementary-benefits expense account; credit of IR-17 32 (previous credit) on the
  ISR carried-forward account; credit of boxes 30 and 31 on their counterpart accounts;
  credit of IR-17 33 on the ISR withholdings payable account; debit of IR-17 34 on the
  ISR carried-forward account; the balance on the return differences account (layout
  2025: the equivalent boxes of Appendix B.2). It does not change any lock date.
- **R65.** Posting is refused when the closing date is on or before the company's global
  (fiscal year) lock date, with a message (our design).
- **R66.** _Rectification._ Posting the closing entry of version n + 1 first reverses
  the closing entry of the latest earlier version of the same return (Community's
  reversal, dated the same day as the original) and links both (our design).
- **R67.** The module does not pay DGII. The user pays the payable accounts with an
  ordinary payment (out of scope).

### J. Access, companies and data

- **R68.** Read access to returns: `account.group_account_readonly` and above. Create,
  compute, edit manual boxes and entries, print, export: `account.group_account_user`.
  Mark as filed, post closing entry, new version and the settings of R62:
  `account.group_account_manager` (as F-R90).
- **R69.** Record rules restrict returns, boxes, sources, entries and findings to the
  user's allowed companies.
- **R70.** The attributes of R23–R27 are set for Community `l10n_do` taxes by Appendix
  C, on install and when the `l10n_do` chart is loaded later, without overwriting values
  a user has set (as F-R29 presets).
- **R71.** All user-visible text is in English in the source, with a Spanish (`es`)
  translation; DGII's Spanish box names are shown as they are (R7).
- **R72.** Computing an IT-1 for a period with 5,000 sales documents and 5,000 vendor
  documents completes within the default worker time limits on the CI database, using
  the formats module's batch prefetching (our design, as F-R94).
- **R73.** The module adds no Python dependency.

## Data

All names are ours. New fields on existing models are prefixed `l10n_do_dgii_`.

**New models**

- _DGII return_ (`l10n_do_dgii.return`): company, kind (`it1` / `ir17`), period (char
  `AAAAMM`), layout (char, R3), version (integer from 1), declaration type (computed:
  normal / rectification), due date (computed), state (draft / computed / filed /
  closed), computed at, filed at, filed by, OFV receipt number (char), previous version
  (many2one), boxes (one2many), manual entries (one2many), findings (one2many), closing
  entry (many2one `account.move`), reversed closing entry (many2one), error and warning
  counts. Unique: company + kind + period + version.
- _Return box_ (`l10n_do_dgii.return.box`): return, code (for example `anexo_11`,
  `anexo_56_services`, `it1_33`, `ir17_25`, `r9c_35`), section, number, column (empty /
  goods / services / imports / total; Anexo IX only), sequence, kind (computed / derived
  / manual), quantity (integer, Anexo II only), amount (monetary), second amount
  (monetary: "amount subject to ITBIS" for Anexo VI–VII; tax for IR-17 lines and box 28;
  withheld for R9C), rate (float, IR-17 lines and R9C), counterpart account (many2one,
  manual reductions, R8), overridden (boolean, R42), sources (one2many).
- _Box source_ (`l10n_do_dgii.return.source`): box, journal entry, journal item
  (optional), amount contributed, base (optional). Used for drill-down (R7) and by the
  closing entry (R63, R64).
- _Manual other operation_ (`l10n_do_dgii.return.entry`): return, description, sign
  (positive / negative), class (one of IT-1 2, 3, 4, 5, 8, 11–15), amount, quantity.
- _Return finding_ (`l10n_do_dgii.return.finding`): return, box (optional), severity,
  message, related record reference.

**Extended Community models**

- `account.tax`: IT-1 sales class (R23), IT-1 purchase column (R24), IT-1 purchase row
  (R25: one selection holding both reasons and destinations), IT-1 withholding box
  (R26), IR-17 concept, treaty country, treaty income type (R27).
- `res.company` (+ settings): the settings of R62.

**Layouts** (Appendices A, B, D) are constants in the code, keyed by kind and first
period, with box numbers, names, formulas, manual flags and rates (our design).

**Dependencies (all LGPL-3, Odoo Community 19.0 or this repository):**
`l10n_do_dgii_formats` (brings `l10n_do_ecf`, `l10n_do`, `account_debit_note`,
`base_vat`), `account`. No OCA module is required.

**Shipped data:** the presets of Appendix C; nothing else.

## Acceptance tests

Common setup, all fictional (AGENTS.md rule 24): company "Ficticia SRL", country DO,
currency DOP, tax ID `199000001`, Community `l10n_do` chart loaded, `l10n_do_ecf` and
`l10n_do_dgii_formats` installed, e-CF issuing off (e-NCF are written on the moves
directly, as in formats test 12). Partners are created with Community's
`no_vat_validation` context key where `base_vat` would refuse the fictional numbers:

- suppliers "Suplidor Uno SRL" (`199000002`), "Suplidor Dos SRL" (`199000003`), "Ana
  Consultora" (cédula `00100000009`, individual), "Luis Plomero" (cédula `99900000002`,
  individual), "Agencia Aduanal Ficticia SRL" (`199000007`), "Banco Ibérico SA" (Spain,
  `vat` `ESA00000000`, company);
- customers "Cliente Dos SRL" (`199000004`), "Gobierno Ficticio" (`199000005`), "Zona
  Franca Cliente SRL" (`199000006`), "Consumidor Final" (no `vat`), "Foreign Buyer Inc."
  (United States, `vat` `US123456789`);
- journals Cash (cash), Bank (bank), Miscellaneous (general);
- products "Consulting" (service, expense type `02`), "Paper" (goods, category "Office",
  expense type `09`), "Rice" (goods), "Security service" (service, `02`), "Advertising"
  (service, `05`), "Office rent" (service, `03`), "Used truck" (goods), "Technical
  direction" (service), "Loan interest" (service, `07`);
- test taxes (fictional): "ITBIS withheld by customer 30 %" (sale, −5.4 %, DGII category
  `itbis_withholding`, account `11080301`); "ITBIS 18 % proportional" (purchase, 18 %,
  category `itbis`, treatment subject to proportionality, column services, account
  `11080104`); "ISR 10 % fees" (purchase, −10 %, category `isr_withholding`, ISR type
  `02`, account `21030301`); "ISR 10 % treaty Spain interest" (purchase, −10 %, category
  `isr_withholding`, concept `treaty`, country Spain, treaty income type 5, account
  `21030304`);
- test accounts: `21030510` "ITBIS payable (test)", `21030511` "ISR payable (test)"
  (liability, current), `61089900` "Return differences (test)" (expense), `61089901`
  "Complementary benefits tax (test)" (expense); settings: ITBIS payable `21030510`, ISR
  withholdings payable `21030511`, ISR carried forward `11080303`, return differences
  `61089900`, others default.

Unless stated, accounting date = invoice date, and each document's withholding taxes are
on the document itself; payments without a journal named are from Bank. "IT-1 for
202608" means: create the return, Compute, read the boxes. Boxes not listed are 0 (and
quantities 0). Each numbered test, and each case marked "alone", starts from the common
setup plus the data it names. Tests 1–23 are `TransactionCase`, test 24 is an `HttpCase`
tour. Tests do not mock today's date; the tests that use 202611 do not count warnings
(R60).

**Data set M (month 202608)**, used by tests 1–6:

- _Sales._ S1: invoice `B0100000101` to Cliente Dos, 2026-08-05, Consulting 100,000.00
  with `tax_18_sale` and "ITBIS withheld by customer 30 %" (total 112,600.00), income
  type 01, paid 112,600.00 from Bank on 2026-08-20. S2: invoice `E320000000001` to
  Consumidor Final, 2026-08-10, Paper 10,000.00 with `tax_18_sale` (11,800.00), paid
  from Cash the same day. S3: invoice `E310000000002` to Cliente Dos, 2026-08-12, Rice
  50,000.00 with `tax_0_sale`, unpaid. S4: invoice `E460000000001` to Foreign Buyer,
  2026-08-15, Paper 200,000.00 with `tax_0_sale`, paid from Bank on 2026-08-25. S5:
  credit note `B0400000011` created with Community's reversal from S1, dated 2026-08-25,
  Consulting 10,000.00 with `tax_18_sale` (11,800.00), not reconciled. S6: credit note
  `B0400000012` created with Community's reversal from invoice `B0100000050` (to Cliente
  Dos, 2026-06-10, Consulting 5,000.00 with `tax_18_sale`, posted in June), dated
  2026-08-26, Consulting 5,000.00 with `tax_18_sale` (5,900.00). All income type 01.
- _Purchases._ P1: bill `B0100000201` from Suplidor Uno, 2026-08-03, Paper 30,000.00
  with `tax_18_purch` (35,400.00), paid from Bank on 2026-08-10. P2: bill `B0100000031`
  from Ana Consultora, 2026-08-04, Consulting 20,000.00 with `tax_18_purch_serv`,
  `ret_100_tax_person`, `ret_15_income_person` (17,000.00), paid from Bank on
  2026-08-14. P3: bill `B0100000077` from Suplidor Dos, 2026-08-06, Security service
  10,000.00 with `tax_18_purch_serv` and `ret_100_tax_security` (10,000.00), paid from
  Bank on 2026-08-16. P4: bill `B0100000203` from Suplidor Uno, 2026-08-07, Advertising
  5,000.00 with `tax_18_serv_cost` (5,900.00), unpaid. P5: bill `B0100000078` from
  Suplidor Dos, 2026-08-08, Office rent 30,000.00 with "ITBIS 18 % proportional"
  (35,400.00), unpaid.
- _Other._ D1: miscellaneous entry dated 2026-08-28: debit 100,000.00 on `21020100`
  (dividends payable) with tax `ret_10_income_dividend` (which adds a credit of
  10,000.00 on `21030303`), credit 90,000.00 on the Bank journal's account.
- _Formats._ The 606 and 607 for 202608 are generated and marked as sent first (no
  errors).

1. **(R19–R21, R29, R31–R33, R35–R43, R45, R46, R56) IT-1 for 202608 from data set M.**
   Layout `2020`, due date 2026-09-20. Anexo A: box 1 quantity 2, 150,000.00; box 2
   quantity 1, 10,000.00; box 4 quantity 2, 15,000.00; box 8 quantity 1, 200,000.00; box
   9 quantity 1, 5,000.00 (S6 is late: 77 days); box 11 350,000.00; box 13 318,000.00
   (S1 118,000.00 including the 5,400.00 withheld, S4 200,000.00); box 12 11,800.00; box
   15 50,000.00; box 19 379,800.00; box 20 345,000.00; box 26 345,000.00; box 29
   5,400.00; box 33 5,400.00; box 43 5,000.00; IX: box 47 services 900.00; box 48
   services 900.00, total 900.00; box 50 goods 5,400.00, services 5,400.00, total
   10,800.00; box 52 the same; box 53 services 5,400.00, total 5,400.00; box 54 85.71;
   box 55 services 4,628.57, total 4,628.57; box 56 goods 5,400.00, services 10,028.57,
   total 15,428.57. IT-1: 1 350,000.00; 2 200,000.00; 4 50,000.00; 9 250,000.00; 10
   100,000.00; 11 100,000.00; 16 18,000.00; 21 18,000.00; 22 5,400.00; 23 10,028.57; 25
   15,428.57; 26 2,571.43; 30 5,400.00; 33 0.00; 34 2,828.57; 38 0.00; 39 20,000.00; 41
   20,000.00; 42 10,000.00; 50 3,600.00; 51 1,800.00; 60 5,400.00; 62 5,400.00; 67
   5,400.00; 68 5,400.00. No error. Exactly three warnings: no filed IT-1 for 202607
   (R42); IR-17 for 202608 not filed (R59); ITBIS charged in the ledger 17,100.00 versus
   IT-1 21 18,000.00, explained by late credit note `B0400000012` (900.00) (R56). Box 11
   of the IT-1 opens S1, S2, S5 with +100,000.00, +10,000.00, −10,000.00.
2. **(R22, R48, R50, R51) IR-17 for 202608 from data set M.** Layout `2026`, due date
   2026-09-10. Line 2 taxable 20,000.00, rate 15 %, tax 3,000.00; line 5 taxable
   100,000.00, rate 10 %, tax 10,000.00; 25 13,000.00; R9C 35 0.00; 26 0.00; 27
   13,000.00; 29 13,000.00; 33 13,000.00; 37 13,000.00. No error, no warning.
3. **(R9, R10, R62, R63) IT-1 closing for 202608.** Continuing test 1, as accounting
   manager: Mark as filed with receipt number `TEST-0001`, then Post closing entry. The
   posted entry is dated 2026-08-31, reference `IT-1 202608 v1`, with exactly these
   lines (debit / credit): `11080101` 0 / 5,400.00; `11080102` 0 / 5,400.00; `11080104`
   0 / 5,400.00; `11080301` 0 / 5,400.00; `11080303` 2,828.57 / 0; `21030102` 17,100.00
   / 0; `21030201` 1,800.00 / 0; `21030202` 3,600.00 / 0; `21030510` 0 / 5,400.00;
   `51010500` 771.43 / 0; `61089900` 900.00 / 0. Totals 27,000.00 / 27,000.00. The
   company's tax lock date is 2026-08-31; the return is closed. `51010500`'s 900.00 from
   P4 is not touched.
4. **(R64) IR-17 closing for 202608.** Continuing test 2: file, post closing. Lines:
   `21030301` 3,000.00 / 0; `21030303` 10,000.00 / 0; `21030511` 0 / 13,000.00. The tax
   lock date is not changed by this entry.
5. **(R42, R43, R63) Next month uses the credit.** After test 3: S7, invoice
   `B0100000102` to Cliente Dos, 2026-09-05, Consulting 20,000.00 with `tax_18_sale`,
   paid 23,600.00 from Bank on 2026-09-10. IT-1 for 202609: Anexo 1 quantity 1,
   20,000.00; Anexo 13 23,600.00; Anexo 20 20,000.00; IT-1 1, 10, 11 20,000.00; 16, 21
   3,600.00; 26 3,600.00; 29 2,828.57 (default, no warning about the previous period);
   33 771.43; 34 0.00; 38 771.43; 68 771.43. Closing entry dated 2026-09-30: `21030102`
   3,600.00 / 0; `11080303` 0 / 2,828.57; `21030510` 0 / 771.43.
6. **(R11, R30, R38, R66) Rectification.** After test 3, New version on IT-1 202608
   (version 2, type `Rectificativa`), add a manual positive entry "Goods taken for own
   use", class IT-1 11, 2,000.00. Compute: Anexo 9 quantity 2, 7,000.00; Anexo 11
   352,000.00; IT-1 1 352,000.00; 10 102,000.00; 11 102,000.00; 16 18,360.00; Anexo 54
   85.80; Anexo 55 services 4,632.95; Anexo 56 services 10,032.95, total 15,432.95; IT-1
   25 15,432.95; 26 2,927.05; 34 2,472.95. The differences list shows Anexo 9, 11, 54,
   55, 56 and IT-1 1, 10, 11, 16, 21, 23, 25, 26, 34. File and post: the version-1
   closing entry is reversed (dated 2026-08-31), and the new entry has `51010500` 767.05
   / 0, `11080303` 2,472.95 / 0, `61089900` 1,260.00 / 0, and the other lines as in
   test 3.
7. **(R21) Late credit notes.** S7 of test 5 is posted. Each case alone, in 202610, each
   note for Consulting 1,000.00 with `tax_18_sale` to Cliente Dos: (a) e-NCF
   `E340000000005`, 2026-10-20, no `reversed_entry_id`, `l10n_do_ecf` modified-document
   date 2026-09-01 → late (49 days): Anexo 4 quantity 1, 1,000.00; Anexo 9 quantity 1,
   1,000.00; Anexo 43 1,000.00; IT-1 11 0.00. (b) `B0400000020`, 2026-10-21, no reversal
   link, modified fiscal number `B0100000102` (S7, 2026-09-05) → late (46 days), same
   boxes as (a). (c) `B0400000021`, 2026-10-02, modified fiscal number `B0100000102` →
   not late (27 days): Anexo 4 1,000.00, Anexo 9 0.00, IT-1 11 −1,000.00. (d)
   `B0400000022`, 2026-10-22, modified fiscal number `B0100000999` (not in Odoo) → not
   late, as (c), plus the warning "date of credited document unknown".
8. **(R20, R32, R33, R34, R38, R39, R40) Classes and overrides.** In 202610 (only these
   documents): `B1400000001` to Zona Franca Cliente, Consulting 40,000.00 with
   `tax_0_sale`; `E460000000002` to Foreign Buyer, Consulting 60,000.00 with
   `tax_0_sale`; `B0100000104` to Cliente Dos, income type 05, Used truck 50,000.00 with
   `tax_18_sale`; `B0100000105` to Cliente Dos, Technical direction 100,000.00 with
   `tax_18_of_10`; `B1500000001` to Gobierno Ficticio, Consulting 10,000.00 with
   `tax_18_sale` and "ITBIS withheld by customer 30 %", paid 11,260.00 from Bank on
   2026-10-20. Anexo: 1 quantity 2, 150,000.00; 6 quantity 1, 40,000.00; 7 quantity 1,
   10,000.00; 8 quantity 1, 60,000.00; 11 260,000.00; 20 210,000.00; 24 50,000.00; 26
   260,000.00; 31 540.00; 33 540.00; 34 total invoiced 100,000.00, amount 10,000.00; 37
   100,000.00 / 10,000.00; 38 90,000.00; 54 42.31. IT-1: 1 260,000.00; 3 60,000.00; 5
   40,000.00; 6 90,000.00; 9 190,000.00; 10 70,000.00; 11 20,000.00; 15 50,000.00; 16
   3,600.00; 20 9,000.00; 21 12,600.00 (ledger 9,000.00 + 1,800.00 + 1,800.00, no R56
   warning); 30 540.00. Variant: a line with Consulting and no tax → error naming the
   document (R39). Variant: `B1100000001` on a customer invoice → error (R20).
9. **(R36, R57) Imports and missing fiscal numbers.** In 202610 (only these): bill from
   Agencia Aduanal, no fiscal number, 2026-10-12, Paper 100,000.00 with
   `tax_18_importation` → Anexo 50 imports 18,000.00, Anexo 56 imports 18,000.00, IT-1
   24 18,000.00, no R57 warning for it. Bill from Suplidor Uno, no fiscal number,
   2026-10-13, Paper 10,000.00 with `tax_18_purch` → not counted; warning "ITBIS not
   deductible this period" naming it. Customer invoice without fiscal number → warning
   naming it, not counted in Anexo II.
10. **(R38) DGII's proportionality example.** In 202611 (only these): `B0100000106` to
    Cliente Dos, Consulting 1,202,000.00 with `tax_18_sale`; `E310000000020` to Cliente
    Dos, Rice 800,000.00 with `tax_0_sale`; bill `B0100000300` from Suplidor Uno,
    Advertising 172,000.00 with "ITBIS 18 % proportional" (30,960.00). Anexo 53 services
    30,960.00; 54 60.04; 55 services 18,588.37 (not 18,588.38). The coefficient function
    alone: 3,240.00 × 225,000 ÷ 285,000 → 2,557.89; 621,000.00 × 30,453,821 ÷ 43,351,021
    → 436,248.61 (DGII's examples 2 and 3).
11. **(R26, R46, R47) Section A rates.** In 202610 (only these): bill `B0100000400` from
    Suplidor Uno, 2026-10-05, Consulting 50,000.00 with `tax_18_purch_serv` and
    `ret_30_tax_moral` (56,300.00), paid 2026-10-10 → IT-1 43 50,000.00, 52 2,700.00, no
    error. Bill `B1100000005` from Luis Plomero, 2026-10-06, Paper 10,000.00 with
    `tax_18_purch` and `ret_75_tax_nonformal` (10,450.00), paid 2026-10-10 → IT-1 47
    10,000.00, 56 1,800.00, error on 56 (withheld 1,350.00, form 1,800.00 at 18 %); with
    `ret_100_tax_nonformal` instead → no error. The rounding function: 52 for a base of
    12,345.67 → 666.67.
12. **(R58) Norma General 02-26.** Suplidor Dos has "electronic issuer since"
    2026-01-01. Bill `E310000000010`, 2026-09-10, Security service 10,000.00 with
    `tax_18_purch_serv` and `ret_100_tax_security`, paid 2026-09-20 → IT-1 202609 box 42
    10,000.00 and a warning naming the bill and Norma General 02-26. Paid on 2026-09-15
    instead → no warning. Fiscal number `B0100000079` instead, paid 2026-09-20 → no
    warning.
13. **(R43) Result formulas.** The function of R43: (26 = 0, 27 = 500.00, 29 = 100.00) →
    33 = 0.00, 34 = 600.00; (26 = 1,000.00, 30 = 400.00) → 33 = 600.00, 34 = 0.00; (26 =
    1,000.00, 30 = 1,500.00) → 33 = 0.00, 34 = 500.00.
14. **(R55) DGII's blocking checks.** The check function with Anexo 56 goods + services
    16,200.01 and 606 field 15 sum 16,200.00 → error; 16,200.00 → none. IT-1 60 5,399.99
    and 606 field 12 sum 5,400.00 → error; 5,400.00 → none.
15. **(R3, R48, R49, R51) IR-17 layout 2025 and old rates.** Bill `B0100000032` from Ana
    Consultora, 2026-06-10, Consulting 20,000.00 with "ISR 10 % fees" (18,000.00), paid
    2026-06-20. IR-17 for 202606: layout `2025`; line 2 taxable 20,000.00, rate 10 %,
    tax 2,000.00; 22 2,000.00; 24 2,000.00; 26 2,000.00; 30 2,000.00; 34 2,000.00
    (layout 2025 numbering, Appendix B.2). The same bill with `ret_15_income_person`
    (17,000.00 paid) → error on line 2: withheld 3,000.00, form 2,000.00 at 10 %
    for 202606.
16. **(R50) R9C.** Bill `B1700000002` from Banco Ibérico, 2026-08-12, Loan interest
    50,000.00 with "ISR 10 % treaty Spain interest" (45,000.00), paid 2026-08-20. IR-17
    for 202608 (only this): R9C 5 taxable 50,000.00, withheld 5,000.00, rate 10.00; R9C
    17 5,000.00; 34 0.00; 35 5,000.00; IR-17 25 0.00; 26 5,000.00; 27 5,000.00; 29
    5,000.00; 33 5,000.00.
17. **(R51, R64) Complementary benefits.** IR-17 for 202611 with no withholdings: set
    box 28 taxable 100,000.00 → tax 27,000.00; 29 27,000.00; 33 27,000.00. With the
    expense account setting `61089901`, the closing entry is `61089901` 27,000.00 / 0
    and `21030511` 0 / 27,000.00; without it, posting is refused naming the setting.
18. **(R53, R54) Agreement with sent formats.** After the 606 for 202608 is sent (data
    set M), reset P1 to draft, change Paper to 31,000.00 (ITBIS 5,580.00), post. IT-1
    for 202608: warning (R54.1) listing P1 with 16,200.00 sent and 16,380.00 now.
    Without any sent 607 for 202608 → warning (R53).
19. **(R5, R9, R12, R65, R68) Life cycle and access.** A second IT-1 for 202608 while
    the first is computed → refused. An accountant without manager rights cannot Mark as
    filed or Post closing entry (access error). A filed return refuses Compute, edits
    and Delete. A return with an error refuses Mark as filed. With the company's global
    lock date set to 2026-08-31, Post closing entry for the filed IT-1 202608 is refused
    (R65).
20. **(R70, Appendix C) Presets.** After loading the `l10n_do` chart: `tax_18_sale`
    class `18`; `tax_0_sale` `exempt`; `tax_18_of_10` `construction_10`;
    `tax_18_purch_serv` column services, destination empty; `tax_18_importation` column
    imports; `tax_18_property_cost` reason `other`; `ret_100_tax_person` box 39;
    `ret_100_tax_security` 42; `ret_30_tax_moral` 43; `ret_100_tax_nonformal` 47;
    `ret_15_income_rent` concept 1; `ret_10_income_dividend` 5;
    `ret_15_income_foreign_royalties_technology` 22; `ret_5_income_gov` no concept.
21. **(R23, R26, R27) Missing attributes.** A sale tax "ITBIS 12 % test" (12 %, category
    `itbis`) used on a sales document of P → error naming it. A withholding tax of
    category `itbis_withholding` with no box, and one of category `isr_withholding` with
    ISR type `05` and no concept, used in P → one error each.
22. **(R13) Zero returns.** IT-1 and IR-17 for 202611 with no data: all boxes 0; IT-1
    shows the zero-return message, IR-17 the not-due message; both can be filed.
23. **(R3, R14) Layout refusal and output.** Creating an IT-1 for 201912 or an IR-17 for
    202505 is refused naming the first supported period. Export of test 1's return gives
    a CSV with a line whose `section`, `box`, `column`, `quantity` and `amount` are
    `IT1-III`, `34`, empty, empty, `2828.57`, one with `ANEXO-IX`, `56`, `services`,
    empty, `10028.57`, and one with `ANEXO-II`, `1`, empty, `2`, `150000.00`; Print
    returns a PDF.
24. **(R5–R7) Tour: accountant checks an IT-1.** As an accountant: open Accounting ›
    Reporting › DGII returns, create IT-1 for 202608 (data set M), click Compute, see
    IT-1 34 2,828.57, open box 11's sources and see the three documents, open the
    warnings, click Print.

## Integrations

- DGII's IT-1 2020 form with Anexo A and its instructions, the IR-17 2025 and 2026 forms
  with their R9C annex, DGII's OFV filing guides, its guide on ISR and ITBIS
  withholdings, Normas Generales 02-26, 07-09 and 08-10, and Aviso 10-26. Every document
  used is listed with its hash in `specs/_sources/l10n_do_dgii_returns.md`.
- DGII's Oficina Virtual: manual typing only (R4). DGII publishes no file format or web
  service for IT-1 or IR-17 in the documents read.
- `l10n_do_dgii_formats` (this repository, spec `specs/l10n_do_dgii_formats.md`): the
  source of every document, amount and withholding rule (R2).

## Out of scope

- Computing surcharges, interest and sanctions (Ley 30-26 changed surcharges from 1 July
  2026; Aviso 10-26) (Q11).
- The IR-9 annex (complementary benefits) and the IR-3 (salaried employees' ISR):
  payroll. Box 28 of the IR-17 takes a typed amount (Q12).
- The hotel annex IT-H, the IT-1 of periods before 2020, IR-17 layouts before June 2025.
- ISR withheld _from_ the company by its customers (for example `ret_5_income_gov`): it
  belongs to the annual income-tax return, not to IT-1 or IR-17.
- Paying DGII, and DGII's account statement (previous credit is checked by DGII, not by
  this module).
- Stopping a withholding at bill time when Norma 02-26 applies: that belongs to the
  purchase flow (`l10n_do_dgii_formats` / `l10n_do_ecf_receiver`); this module only
  warns (R58).
- Filling or shipping DGII's Excel forms.

## Open questions

Each states the default this spec takes until the maintainer decides.

- **Q1. Module name.** `l10n_do_dgii_returns`, as the survey proposes
  (`specs/oca-replacements.md` §6). OCA has no Dominican localisation repository
  (checked 2026-11-30), and the name avoids the `l10n_<country>_reports` pattern
  (formats Q1). Default: keep it; the implementation PR adds it to
  `docs/module-names.md`.
- **Q2. OFV rounding.** DGII's forms compute "rate × base" boxes (IT-1 16–20, 50–57;
  IR-17 lines and box 28) but no document says how the OFV rounds them. Default: half-up
  to cents once per box (R17). Someone with OFV access could check one case with a half
  cent.
- **Q3. ITBIS on imports.** DGII checks the imports column against customs payments,
  not 606. Default (R36.2): every tax line of an import-column tax dated in P, with or
  without NCF. Alternative: only 606 rows.
- **Q4. Coefficient formula.** The IT-1 2020 form and its instructions give (IT-1 2 +
  5 + 10) ÷ IT-1 1. DGII's separate proportionality guide (written for the 2018 form)
  also counts zero-rated goods (Art. 343 ¶III–IV) as giving the right to deduct, and its
  examples leave out sales of used capital goods and occasional financial income
  (Reglamento 50-13). Default: the form's formula, because the OFV validates against it.
- **Q5. Late credit notes.** Default: dates are invoice dates; late notes count in Anexo
  4 and are added back in Anexo 9 (R29), following the IT-1 instructions' sentence on
  box 9; their ITBIS goes to the return differences account (R63.9). Is this the
  treatment the maintainer's accountant expects?
- **Q6. Closing entry and tax lock date.** Default: one entry per return, dated the last
  day of P, posted after filing; the IT-1's entry sets the tax lock date (R63).
  Alternatives: date the entry on the filing date; never touch the lock date.
- **Q7. Builders and commission agents.** Only `construction_10` lines (Norma 07-07, 10
  %) fill Anexo 34 automatically; boxes 35, 36, 39, 40 are typed. Is automatic support
  needed for administration contracts or commission sales?
- **Q8. Withholdings suffered (Anexo V).** Default: 29/31 from ITBIS withholdings on
  sales documents (31 for NCF types 15/45), 27/28/30 from mapped accounts. DGII's OFV
  has a "Norma 08-04" query for card withholdings that only the taxpayer can see.
- **Q9. Credit notes in Anexo III and IV.** DGII does not say. Default: III leaves
  credit notes out (607 gives them no payment columns); IV subtracts them.
- **Q10. Older layouts.** Default: IT-1 from `202001`, IR-17 from `202506`. Does the
  maintainer need rectifications of earlier IR-17 periods (layout 2023)?
- **Q11. Penalties.** Default: typed by the user. Should the module compute the
  surcharge (3 % per month from 1 July 2026, Ley 30-26 Art. 3 per Aviso 10-26) and the
  interest?
- **Q12. Complementary benefits (IR-9).** Default: box 28 takes a typed taxable amount.
- **Q13. Tolerance.** Default: max(1.00, 0.01 × lines) (R18). Differences above it are
  errors in section A and IR-17 (R47, R49) and warnings for ITBIS charged (R56).
- **Q14. R9C rate.** DGII's R9C has a rate column without a value. Default: the
  effective rate withheld ÷ taxable.
- **Q15. Anexo 44.** Default: 606 field 10 of first-report rows with NCF type 14/44.
- **Q16. Norma 02-26.** Default: warning only (R58). Should the formats module also flag
  such withholdings in 606?
- **Q17. Customer documents without NCF.** Default: not counted, warning (R19, R57).
  Alternative: add them to Anexo 9.
- **Q18. Deductible destination.** Rows 49–51 are informative (DGII validates only the
  column totals). Default company destination: taxed goods.
- **Q19. Form currency.** DGII lists IT-1 2020 as the latest IT-1 form (checked
  2026-11-30) and Ley 30-26 changed no ITBIS box in Aviso 10-26. If DGII publishes a new
  layout, a new Appendix A table is needed.
- **Q20. DGII's workbooks.** The IT-1 and IR-17 workbooks are free DGII tools; this spec
  takes only facts (box numbers, names, formulas, rates) from them and ships nothing
  from them. Confirm this is acceptable (as formats Q15).

## Appendix A. IT-1 2020 boxes

Kinds: **C** computed from entries, **D** derived by a form formula, **M** manual.
Spanish names are DGII's, shortened.

### A.1 Anexo A

| Box | DGII name (short)                                          | Kind  | Rule / formula                                   |
| --- | ---------------------------------------------------------- | ----- | ------------------------------------------------ |
| 1   | Comprobantes válido para crédito fiscal (01 y 31)          | C     | R29 (quantity and amount)                        |
| 2   | Comprobantes consumo (02 y 32)                             | C     | R29                                              |
| 3   | Comprobantes nota de débito (03 y 33)                      | C     | R29                                              |
| 4   | Comprobantes nota de crédito (04 y 34)                     | C     | R29, subtracted                                  |
| 5   | Comprobantes registro único de ingresos (12)               | C     | R29                                              |
| 6   | Comprobantes registro regímenes especiales (14 y 44)       | C     | R29                                              |
| 7   | Comprobantes gubernamentales (15 y 45)                     | C     | R29                                              |
| 8   | Comprobantes para exportaciones (16 y 46)                  | C     | R29                                              |
| 9   | Otras operaciones (positivas)                              | C + M | late credit notes + R30 positive                 |
| 10  | Otras operaciones (negativas)                              | M     | R30 negative                                     |
| 11  | Total operaciones                                          | D     | 1 + 2 + 3 − 4 + 5 + 6 + 7 + 8 + 9 − 10           |
| 12  | Efectivo                                                   | C     | R31                                              |
| 13  | Cheque / transferencia                                     | C     | R31                                              |
| 14  | Tarjeta débito / crédito                                   | C     | R31                                              |
| 15  | A crédito                                                  | C     | R31                                              |
| 16  | Bonos o certificados de regalo                             | C     | always 0                                         |
| 17  | Permutas                                                   | C     | R31                                              |
| 18  | Otras formas de venta                                      | C     | R31                                              |
| 19  | Total operaciones por tipo de venta                        | D     | 12 + … + 18                                      |
| 20  | Ingresos por operaciones (no financieros)                  | C     | R32, income type 01                              |
| 21  | Ingresos financieros                                       | C     | 02                                               |
| 22  | Ingresos extraordinarios                                   | C     | 03                                               |
| 23  | Ingresos por arrendamientos                                | C     | 04                                               |
| 24  | Ingresos por ventas de activos depreciables                | C     | 05                                               |
| 25  | Otros ingresos                                             | C     | 06                                               |
| 26  | Total por tipo de ingreso                                  | D     | 20 + … + 25                                      |
| 27  | Pagos computables por retenciones (Norma 08-04)            | C     | R33, mapped account                              |
| 28  | Pagos computables por ventas de pasajes aéreos (BSP-IATA)  | C     | R33, mapped account                              |
| 29  | Pagos computables por otras retenciones (Norma 02-05)      | C     | R33                                              |
| 30  | Pagos computables por paquetes de alojamiento y ocupación  | C     | R33, mapped account                              |
| 31  | Crédito por retención de entidades del Estado              | C     | R33                                              |
| 32  | Pagos computables por ITBIS percibido                      | C     | always 0                                         |
| 33  | Total pagos computables por retenciones/percepción         | D     | 27 + … + 32                                      |
| 34  | Dirección técnica (Norma 07-07 Art. 4)                     | C + M | total invoiced R34; amount = 10 % of it          |
| 35  | Contrato de administración (Norma 07-07 Art. 4 ¶I)         | M     | total invoiced and amount                        |
| 36  | Asesorías / honorarios                                     | M     | amount only                                      |
| 37  | Total operaciones constructoras                            | D     | total invoiced 34 + 35; amount 34 + 35 + 36      |
| 38  | No sujetas a ITBIS por servicios de construcción           | D     | 37 total invoiced − 37 amount                    |
| 39  | Ventas de bienes por comisión                              | M     | total invoiced and amount                        |
| 40  | Ventas de servicios en nombre de terceros                  | M     | total invoiced and amount                        |
| 41  | Total operaciones comisionistas                            | D     | 39 + 40 (both columns)                           |
| 42  | No sujetas a ITBIS por comisiones                          | D     | 41 total invoiced − 41 amount                    |
| 43  | Notas de crédito emitidas con más de 30 días (Art. 338 CT) | C     | R35                                              |
| 44  | Facturas en comprobantes para regímenes especiales (606)   | C     | R35                                              |
| 45  | No deducible: productores de bienes o servicios exentos    | C     | R36, per column                                  |
| 46  | No deducible: a incluir en activos (categoría I)           | C     | R36                                              |
| 47  | Otros ITBIS pagados no deducibles                          | C     | R36                                              |
| 48  | Total ITBIS no deducible                                   | D     | 45 + 46 + 47                                     |
| 49  | Deducible: producción o venta de bienes exportados         | C     | R36                                              |
| 50  | Deducible: producción o venta de bienes gravados           | C     | R36                                              |
| 51  | Deducible: prestación de servicios gravados                | C     | R36                                              |
| 52  | Total ITBIS deducible no sujeto a proporcionalidad         | D     | 49 + 50 + 51                                     |
| 53  | ITBIS sujeto a proporcionalidad                            | C     | R36                                              |
| 54  | Coeficiente de proporcionalidad                            | D     | (IT-1 2 + IT-1 5 + IT-1 10) ÷ IT-1 1 × 100 (R38) |
| 55  | ITBIS admitido por proporcionalidad                        | D     | 53 × coefficient, exact quotient (R38)           |
| 56  | Total ITBIS deducible                                      | D     | 52 + 55                                          |

Boxes 45–56 have the columns goods (`COMPRAS LOCALES`), services (`SERVICIOS`), imports
(`IMPORTACIONES`) and total; DGII's note says the goods and services columns come
from 606.

### A.2 IT-1 form

| Box | DGII name (short)                                              | Kind | Rule / formula              |
| --- | -------------------------------------------------------------- | ---- | --------------------------- |
| 1   | Total de operaciones del periodo                               | D    | Anexo 11                    |
| 2   | Exportaciones de bienes (Art. 342 CT)                          | C    | R39–R40                     |
| 3   | Exportaciones de servicios (Art. 344 CT)                       | C    | R39–R40                     |
| 4   | Ventas locales de bienes o servicios exentos (Art. 343, 344)   | C    | R39–R40                     |
| 5   | Ventas exentas por destino                                     | C    | R39–R40                     |
| 6   | No sujetas por servicios de construcción                       | D    | Anexo 38                    |
| 7   | No sujetas por comisiones                                      | D    | Anexo 42                    |
| 8   | Ventas locales de bienes exentos (Art. 343 ¶III–IV)            | C    | R39–R40                     |
| 9   | Total ingresos por operaciones no gravadas                     | D    | 2 + … + 8                   |
| 10  | Total ingresos por operaciones gravadas                        | D    | 1 − 9                       |
| 11  | Operaciones gravadas al 18 %                                   | C    | R39–R40                     |
| 12  | Operaciones gravadas al 16 %                                   | C    | R39–R40                     |
| 13  | Operaciones gravadas al 9 % (Ley 690-16)                       | C    | R39–R40                     |
| 14  | Operaciones gravadas al 8 % (Ley 690-16)                       | C    | R39–R40                     |
| 15  | Gravadas por ventas de activos depreciables (cat. 2 y 3)       | C    | R39–R40                     |
| 16  | ITBIS cobrado (18 % de 11)                                     | D    | 0.18 × 11                   |
| 17  | ITBIS cobrado (16 % de 12)                                     | D    | 0.16 × 12                   |
| 18  | ITBIS cobrado (9 % de 13)                                      | D    | 0.09 × 13                   |
| 19  | ITBIS cobrado (8 % de 14)                                      | D    | 0.08 × 14                   |
| 20  | ITBIS cobrado por ventas de activos depreciables (18 % de 15)  | D    | 0.18 × 15                   |
| 21  | Total ITBIS cobrado                                            | D    | 16 + … + 20                 |
| 22  | ITBIS pagado en compras locales                                | D    | Anexo 56 goods              |
| 23  | ITBIS pagado por servicios deducibles                          | D    | Anexo 56 services           |
| 24  | ITBIS pagado en importaciones                                  | D    | Anexo 56 imports            |
| 25  | Total ITBIS deducible                                          | D    | 22 + 23 + 24                |
| 26  | Impuesto a pagar                                               | D    | 21 − 25 if positive         |
| 27  | Saldo a favor                                                  | D    | 25 − 21 if positive         |
| 28  | Saldos compensables autorizados y/o reembolsos                 | M    | counterpart account         |
| 29  | Saldo a favor anterior                                         | C/M  | R42                         |
| 30  | Total pagos computables por retenciones                        | D    | Anexo 33                    |
| 31  | Otros pagos computables a cuenta                               | M    | counterpart account         |
| 32  | Compensaciones y/o reembolsos autorizados                      | M    | counterpart account         |
| 33  | Diferencia a pagar                                             | D    | R43                         |
| 34  | Nuevo saldo a favor                                            | D    | R43                         |
| 35  | Recargos                                                       | M    |                             |
| 36  | Interés indemnizatorio                                         | M    |                             |
| 37  | Sanciones                                                      | M    |                             |
| 38  | Total a pagar                                                  | D    | 33 + 35 + 36 + 37           |
| 39  | Servicios sujetos a retención personas físicas                 | C    | R45 (base)                  |
| 40  | Servicios sujetos a retención entidades no lucrativas (01-11)  | C    | R45                         |
| 41  | Total servicios personas físicas y entidades no lucrativas     | D    | 39 + 40                     |
| 42  | Servicios sujetos a retención sociedades (Norma 07-09)         | C    | R45                         |
| 43  | Servicios sujetos a retención sociedades (Normas 02-05, 07-07) | C    | R45                         |
| 44  | Bienes o servicios sujetos a retención a RST (18 %)            | C    | R45                         |
| 45  | Bienes o servicios sujetos a retención a RST (16 %)            | C    | R45                         |
| 46  | Total sujetos a retención a RST                                | D    | 44 + 45                     |
| 47  | Bienes sujetos a retención de comprobante de compras (18 %)    | C    | R45                         |
| 48  | Bienes sujetos a retención de comprobante de compras (16 %)    | C    | R45                         |
| 49  | Total bienes sujetos a retención comprobante de compras        | D    | 47 + 48                     |
| 50  | ITBIS por servicios de personas físicas y no lucrativas        | D    | 0.18 × 41                   |
| 51  | ITBIS por servicios sociedades (07-09)                         | D    | 0.18 × 42                   |
| 52  | ITBIS por servicios sociedades (02-05, 07-07)                  | D    | 0.18 × 0.30 × 43            |
| 53  | ITBIS retenido a RST (18 %)                                    | D    | 0.18 × 44                   |
| 54  | ITBIS retenido a RST (16 %)                                    | D    | 0.16 × 45                   |
| 55  | Total ITBIS retenido a RST                                     | D    | 53 + 54                     |
| 56  | ITBIS por bienes de comprobante de compras (18 %)              | D    | 0.18 × 47                   |
| 57  | ITBIS por bienes de comprobante de compras (16 %)              | D    | 0.16 × 48                   |
| 58  | Total por bienes de comprobante de compras                     | D    | 56 + 57                     |
| 59  | Total ITBIS percibido en venta                                 | C    | always 0                    |
| 60  | Impuesto a pagar (retenciones)                                 | D    | 50 + 51 + 52 + 55 + 58 + 59 |
| 61  | Pagos computables a cuenta                                     | M    | counterpart account         |
| 62  | Diferencia a pagar                                             | D    | 60 − 61 if positive         |
| 63  | Nuevo saldo a favor                                            | D    | 61 − 60 if positive         |
| 64  | Recargos                                                       | M    |                             |
| 65  | Interés indemnizatorio                                         | M    |                             |
| 66  | Sanciones                                                      | M    |                             |
| 67  | Total a pagar                                                  | D    | 62 + 64 + 65 + 66           |
| 68  | Total general                                                  | D    | 38 + 67                     |

DGII's IT-1 2020 instructions describe each formula above in words, and the workbook's
box labels state the same sums. DGII's own note: 11 + … + 15 must equal 10 (R40).

## Appendix B. IR-17 lines and rates

### B.1 Lines (both layouts)

Concept codes are ours (R27). "—" means the line is not on that layout.

| Line | Concept code             | DGII name (short)                                                                          | Rate 2025 | Rate 2026 |
| ---- | ------------------------ | ------------------------------------------------------------------------------------------ | --------- | --------- |
| 1    | `rent`                   | Alquileres                                                                                 | 10 %      | 15 %      |
| 2    | `fees`                   | Honorarios por servicios independientes                                                    | 10 %      | 15 %      |
| 3    | `prizes`                 | Premios (Ley 253-12)                                                                       | 25 %      | 25 %      |
| 4    | `property_transfer`      | Transferencia de título y propiedades                                                      | 2 %       | 2 %       |
| 5    | `dividends`              | Dividendos (Ley 253-12)                                                                    | 10 %      | 10 %      |
| 6    | `interest_nr_company`    | Intereses a personas jurídicas no residentes (Ley 253-12)                                  | 10 %      | 10 %      |
| 7    | `interest_nr_company_57` | Intereses a personas jurídicas no residentes (Ley 57-2007)                                 | 5 %       | 5 %       |
| 8    | `interest_nr_person`     | Intereses a personas físicas no residentes (Ley 253-12)                                    | 10 %      | 10 %      |
| 9    | `interest_nr_person_57`  | Intereses a personas físicas no residentes (Leyes 57-2007 y 253-12)                        | 5 %       | 5 %       |
| 10   | `remittances`            | Remesas al exterior (Ley 253-12)                                                           | 27 %      | 27 %      |
| 11   | `interest_nonfin_person` | Intereses pagados por entidades no financieras a personas físicas                          | 10 %      | 10 %      |
| 12   | `state_suppliers`        | Pagos a proveedores del Estado (Ley 253-12)                                                | 5 %       | 5 %       |
| 13   | `phone_games`            | Juegos telefónicos (Norma 08-2011)                                                         | 5 %       | 5 %       |
| 14   | `capital_gain`           | Ganancia de capital (Norma 07-2011)                                                        | 1 %       | 1 %       |
| 15   | `internet_games`         | Juegos vía internet (Ley 139-11 Art. 7)                                                    | 10 %      | 10 %      |
| 16   | `other_income`           | Otras rentas (Ley 11-92 Art. 309 lit. f)                                                   | 10 %      | 15 %      |
| 17   | `other_income_art70`     | Otras rentas (Decreto 139-98 Art. 70 lit. a y b)                                           | 2 %       | 3 %       |
| 18   | `other_withholdings`     | Otras retenciones (Norma 07-2007)                                                          | 2 %       | 3 %       |
| 19   | `interest_fin_company`   | Intereses de entidades financieras a personas jurídicas (Norma 13-2011)                    | 1 %       | 1 %       |
| 20   | `interest_fin_person`    | Intereses de entidades financieras a personas físicas (Ley 253-12)                         | 10 %      | 10 %      |
| 21   | `cattle`                 | Bienes de ganadería de carne bovina, proveedores informales (Norma 04-25)                  | 1 %       | 1 %       |
| 22   | `royalties_nr`           | Regalías o derechos a no residentes (Art. 305-1, Ley 30-26)                                | —         | 15 %      |
| 23   | `software_nr`            | Licencias de software, publicidad en línea, datos, a no residentes (Art. 305-2, Ley 30-26) | —         | 15 %      |
| 24   | `remittances_large`      | Remesas al exterior (mayores a 1,000 millones, Ley 30-26)                                  | —         | 30 %      |

Rates are those printed in DGII's workbooks next to each line (the form multiplies the
taxable amount by them). In the 2026 workbook, lines 16 and 18 are marked as modified by
Ley 30-26 and lines 22–24 cite it; the rates of lines 1, 2 and 17 changed without a
note.

### B.2 Totals and liquidation

| Meaning                                | Layout 2025 box | Layout 2026 box | Kind / formula (2026 numbering)   |
| -------------------------------------- | --------------- | --------------- | --------------------------------- |
| Total other withholdings (lines)       | 22              | 25              | D: sum of line taxes              |
| Treaty withholdings (from R9C 35)      | 23              | 26              | D                                 |
| Total other withholdings               | 24              | 27              | D: 25 + 26                        |
| Complementary benefits (taxable, 27 %) | 25              | 28              | M taxable; tax D = 0.27 × taxable |
| Tax to pay                             | 26              | 29              | D: 27 + tax of 28                 |
| Authorised offsets (other taxes)       | 27              | 30              | M (counterpart account)           |
| Payments on account                    | 28              | 31              | M (counterpart account)           |
| Previous credit                        | 29              | 32              | C/M (R51)                         |
| Difference to pay                      | 30              | 33              | D: 29 − 30 − 31 − 32 if positive  |
| New credit                             | 31              | 34              | D: 30 + 31 + 32 − 29 if positive  |
| Surcharges                             | 32              | 35              | M                                 |
| Compensatory interest                  | 33              | 36              | M                                 |
| Total to pay                           | 34              | 37              | D: 33 + 35 + 36                   |

## Appendix C. Presets for Community `l10n_do` taxes

By template id (`addons/l10n_do/data/template/account.tax-do.csv`). Presets are set only
where the template's name or account states the concept (our design, as formats Appendix
C).

| Template id                                                                 | Attribute                                                                    |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `tax_18_sale`                                                               | sales class `18`                                                             |
| `tax_0_sale`                                                                | sales class `exempt`                                                         |
| `tax_18_of_10`                                                              | sales class `construction_10`                                                |
| `tax_18_purch`, `tax_16_purch`, `tax_9_purch`, `tax_8_purch`, `tax_0_purch` | column goods                                                                 |
| `tax_18_purch_serv`, `tax_18_10_total_mount`                                | column services                                                              |
| `tax_18_importation`                                                        | column imports                                                               |
| `tax_18_property_cost`                                                      | column goods, reason `other` (Anexo 47)                                      |
| `tax_18_serv_cost`                                                          | column services, reason `other` (Anexo 47)                                   |
| `ret_100_tax_person`                                                        | withholding box 39                                                           |
| `ret_100_tax_nonprofit`                                                     | withholding box 40                                                           |
| `ret_100_tax_security`                                                      | withholding box 42                                                           |
| `ret_30_tax_moral`, `ret_30_tax_freelance`                                  | withholding box 43                                                           |
| `ret_75_tax_nonformal`, `ret_100_tax_nonformal`                             | withholding box 47                                                           |
| `ret_15_income_rent`                                                        | IR-17 concept `rent` (line 1)                                                |
| `ret_15_income_person`                                                      | `fees` (line 2)                                                              |
| `ret_2_income_transfer`                                                     | `property_transfer` (line 4)                                                 |
| `ret_10_income_dividend`                                                    | `dividends` (line 5)                                                         |
| `ret_27_income_remittance`                                                  | `remittances` (line 10)                                                      |
| `ret_3_income_article_70`                                                   | `other_income_art70` (line 17)                                               |
| `ret_3_income_person`                                                       | `other_withholdings` (line 18; its account is "Other Withholdings (N07-07)") |
| `ret_15_income_foreign_royalties_technology`                                | `royalties_nr` (line 22)                                                     |
| `ret_5_income_gov`                                                          | none (a sale tax: withheld from the company)                                 |

`ret_75_tax_nonformal` withholds 75 % of the ITBIS; Norma 05-19 and DGII's withholding
guide state 100 % for purchase receipts, so its use gives the R47 error (test 11). The
preset is kept so that the error explains the problem instead of a missing-box error
(our design).

## Appendix D. R9C (treaty withholdings)

Both IR-17 layouts carry the same R9C. Boxes 1–16 are Spain (`REINO DE ESPAÑA`), 18–33
Canada (`CANADÁ`), each with the same 16 income types, in this order: 1 real-estate
income, 2 business profits, 3 sea and air transport, 4 dividends, 5 interest, 6
royalties, 7 services, 8 capital gains, 9 dependent personal services, 10 independent
professional services, 11 directors, 12 artists and sportspeople, 13 pensions and
annuities, 14 government service, 15 students, 16 other income. Canada's box = 17 + the
income type. Box 17 = total Spain, 34 = total Canada, 35 = 17 + 34. Each box has the
taxable amount, a rate typed by the taxpayer, and the withholding = taxable × rate
(R50).
