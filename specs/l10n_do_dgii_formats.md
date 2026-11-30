---
module: l10n_do_dgii_formats
status: ready
spec_session:
  "0a084dbc-9b1e-459d-b13d-99e80c705c6f (R1–R95, 2026-11-24);
  52265172-ee57-4a3c-9418-848d608faa5c (section O, R96–R101, issue #25, 2026-11-30);
  d6b17f10-c7fb-4718-9839-37c1a03161b2 (section P, R102–R103, issue #50, 2026-11-30)"
date: 2026-11-30
---

# DGII data-sending formats 606, 607, 608 and 609 from accounting data

## Purpose

Every Dominican taxpayer that files income tax (ISR) or ITBIS must send DGII (Dirección
General de Impuestos Internos) a monthly detail of its operations, by the 15th of the
following month, in DGII's "formatos de envío de datos" (Norma General 07-2018, amended
by 10-2018): **606** (purchases of goods and services, with the withholdings the company
made), **607** (sales, with the withholdings its customers made), **608** (fiscal
numbers the company voided) and **609** (payments for services abroad). DGII's own route
is an Excel macro workbook that produces a pipe-delimited text file, which the taxpayer
checks with DGII's pre-validation program and uploads in DGII's Oficina Virtual (OFV).
This module builds those text files directly from posted invoices, bills, credit notes
and payments in Odoo Community 19.0, shows every row and every problem on screen before
export, and keeps what was sent. Users are the company's accountants; the accounting
manager marks a period as sent.

Requirements are numbered R1…R101. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. "(from DGII's pre-validator)" marks behaviour measured by
the maintainer with DGII's pre-validation program (section O). Spanish names in `code`
style are DGII's names for fields and codes and are kept because the implementation must
match them. Appendix A is the field-by-field format reference; the implementation
session cannot read DGII's documents, so Appendix A is the reference for everything the
requirements do not restate.

### Terms used in this spec

| Term               | Meaning                                                                                                                                                                                       |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| NCF                | _Número de Comprobante Fiscal_. Here it means any of: an 11-character pre-electronic number (series `B`), a 19-character legacy number (series `A`, `P`, `Q`), or a 13-character e-NCF (`E`). |
| e-NCF              | The 13-character number of an electronic fiscal document, `E` + 2-digit type + 10 digits (see spec `l10n_do_ecf`).                                                                            |
| NCF type           | The two digits that give the kind of document: characters 2–3 of an 11- or 13-character NCF, characters 10–11 of a 19-character NCF. Appendix B.1 lists them.                                 |
| Period             | A calendar month, written `AAAAMM` (year, month), e.g. `202603`.                                                                                                                              |
| Row                | One detail line of a format file. In 606/607/609, one row per document per period; see R14–R18.                                                                                               |
| Reported NCF       | The NCF a row carries for a document (R21).                                                                                                                                                   |
| Withholding        | Tax the payer keeps back from a payment and pays to DGII: ITBIS withheld or ISR withheld.                                                                                                     |
| Settlement date    | The date a document became fully paid (R36).                                                                                                                                                  |
| Check view         | The on-screen period report with its rows, totals and problems (section I).                                                                                                                   |
| Error / warning    | A validation result. Errors block the file; warnings do not (R60).                                                                                                                            |
| Pre-electronic NCF | An NCF of series `B` (or legacy `A`/`P`/`Q`): a fiscal number not issued as e-CF.                                                                                                             |
| DGII's tool        | The Excel workbooks "Herramienta de Envío Formato 606/607/608/609" that DGII publishes, and their macros, which generate the text files (sources §1).                                         |

## Behaviour

### A. Scope and activation

- **R1.** The module works for companies whose country is the Dominican Republic and
  whose currency is DOP. The DGII menu (R45) lists only those companies; creating a
  period report for any other company is refused with a message naming the missing
  condition. Nothing else in Odoo changes for other companies (our design).
- **R2.** The company's own RNC (9 digits) or cédula (11 digits) is its tax ID (`vat`),
  read with every non-digit character removed (dashes, spaces). Creating a period report
  for a company whose tax ID does not become 9 or 11 digits is refused.
- **R3.** The module depends on `l10n_do_ecf` (spec `specs/l10n_do_ecf.md`) for the
  e-NCF of electronic documents, the e-CF type of a move, the income type of a sale
  (`TipoIngresos`) and the tax attributes of that spec's R77, and on Community
  `l10n_do`, `account_debit_note` and `base_vat`. It works whether or not e-CF issuing
  is switched on for the company.

### B. Which documents are reported, and in which period

- **R4.** _606 documents:_ posted moves of the company of type vendor bill, vendor
  credit note or purchase receipt (`in_invoice`, `in_refund`, `in_receipt`; a vendor
  debit note is an `in_invoice` with `debit_origin_id`) that have a reported NCF (R21)
  whose NCF type is accepted by 606 (Appendix B.2). This includes, per DGII's 606
  instructions (February 2026), e-CF received from electronic suppliers and the
  company's own buyer-issued documents of types 41/11 (purchases from non-registered
  persons), 43/13 (minor expenses) and 47/17 (payments abroad). The company's own notes
  on those documents are not rows: they adjust the modified document's row (R102).
- **R5.** _607 documents:_ posted moves of the company of type customer invoice or
  customer credit note (`out_invoice`, `out_refund`; a customer debit note is an
  `out_invoice` with `debit_origin_id`) whose reported NCF is a **pre-electronic** NCF
  accepted by 607 (Appendix B.2). Documents numbered with an e-NCF are never written in
  607: DGII receives them as e-CF and its 607 tool refuses 13-character numbers (DGII
  help answers of 2023–2025, sources §2). They are listed separately (R50).
- **R6.** _607 consumer invoices:_ a document whose NCF type is `02` (consumer invoice)
  is written in 607 only when its invoiced amount (607 field 8, R27) is at least the
  company's consumer threshold (R89, default 250,000.00; Norma 10-2018). Below the
  threshold it is counted in the consumer summary (R49) instead. A credit or debit note
  (types `03`, `04`) that modifies a type-`02` NCF is always written in 607, whatever
  its amount; its buyer identification is optional when its invoiced amount is below the
  threshold (DGII's 607 tool, `ValidarIdentificacion`).
- **R7.** _608 documents:_ section L. _609 documents:_ section M.
- **R8.** The **period of a document** is the month of its accounting date (`date`); the
  row's document date (`Fecha Comprobante`) is its invoice date (`invoice_date`). A bill
  dated 28 February and booked on 3 March is therefore first reported in `202603` with
  document date `20260228` (our design: it keeps the ITBIS credit in the period where
  the accounts take it; DGII's tool accepts document dates before the period).
- **R9.** Draft and cancelled moves are never written in 606, 607 or 609. Moves of other
  companies are never read.
- **R10.** A document that falls under R4 or R5 except that it has **no** reported NCF
  is not written; it appears in the check view's problems list with the warning "no
  fiscal number" (R70), so the accountant can decide (our design).

### C. Counterparty identification

- **R11.** A partner's identification is its `vat` with every non-digit character
  removed when the partner's country is the Dominican Republic or empty; 9 digits give
  identification type `1` (RNC), 11 digits give type `2` (cédula). Any other length is
  an error on the row (R57).
- **R12.** _606:_ the identification is the supplier's (R11), except that rows whose NCF
  type is `13` (minor expenses) or `17` (payments abroad), whether `B`, legacy or `E`
  series, carry the **company's own** RNC/cédula and its type (DGII's 606 instructions
  and help answer CA4294; DGII's tool enforces it for type 13). A row of NCF type `11`
  (purchase from a non-registered person) whose supplier identification is not 11 digits
  gets a warning (DGII's validation alert "NCF de Compras").
- **R13.** _607:_ the identification is the customer's. Type `1` or `2` follow R11. A
  customer whose country is not the Dominican Republic is written with type `3`
  (passport or foreign tax ID) and its `vat` with spaces removed; if that value is
  longer than 11 characters the row gets a warning (Norma 07-2018 gives length 11;
  DGII's tool does not check type 3). Identification is required on every 607 row except
  the notes described in R6. Rows whose NCF type is `12` (single-income record) must
  carry the company's own RNC/cédula (DGII's tool).

### D. Fiscal numbers on documents

- **R14.** The module adds to journal entries a **fiscal number** field (our name; DGII
  calls it NCF) and a **modified fiscal number** field. On vendor documents the user
  types there the number printed on the supplier's document (an e-NCF, a `B` NCF or a
  legacy NCF). On customer documents that `l10n_do_ecf` does not number, the user types
  the pre-electronic NCF (for example a sale invoiced on a pre-printed form, or before
  the company became an electronic issuer) (our design; see Q2).
- **R15.** On save, both fields are normalised: surrounding spaces removed, every space
  and dash inside removed, letters upper-cased (DGII help answer CA3839: the initial
  letter must be upper case). The normalised value must match the union pattern of
  Appendix B.3; otherwise saving is refused with a message naming the field and showing
  the expected shapes.
- **R16.** The fiscal-number field is read-only and hidden on moves that `l10n_do_ecf`
  numbers (moves with an e-CF type and an e-NCF), because the e-NCF is their number.
- **R17.** Posting a vendor document is refused when another posted vendor document of
  the same company has the same normalised fiscal number and the same supplier
  identification (R11) (duplicate NCF; DGII's tool rejects a repeated NCF for the same
  RNC, and DGII's validation alerts "NCF ya se encuentra reportado"). Posting a customer
  document is refused when another posted customer document of the same company has the
  same pre-electronic NCF.
- **R18.** The modified fiscal number is required on posting a vendor credit note
  (`in_refund`) and a vendor debit note, and on a customer credit or debit note that has
  a pre-electronic NCF. When the note is created from its origin in Odoo
  (`reversed_entry_id`, or `debit_origin_id` from `account_debit_note`), the field is
  filled with the origin's reported NCF (R21) and stays editable while the note is a
  draft.
- **R19.** The NCF type of a note must be a note type: `03` or `04` for `B` and legacy
  series, `33` or `34` for `E` series. A credit note (`in_refund`/`out_refund`) whose
  fiscal number has another type, or a non-note document whose fiscal number has a note
  type, gets a row error (R62).
- **R20.** The fiscal number is searchable in journal-entry, invoice and bill lists and
  available there as an optional column (our design). Odoo's own `name` is not changed.
- **R21.** The **reported NCF** of a move is, in this order: the e-NCF assigned by
  `l10n_do_ecf` (spec `l10n_do_ecf` R16), if any; otherwise the fiscal-number field of
  R14. The **reported modified NCF** is, in this order: the modified-NCF reference that
  `l10n_do_ecf` keeps for its notes (spec `l10n_do_ecf` R11), if any; otherwise the
  modified-fiscal-number field of R14.

### E. Classification: expense type (606) and income type (607)

- **R22.** _Expense type_ (`Tipo Bienes y Servicios Comprados`, codes `01`–`11`,
  Appendix B.4) is one value per vendor document, because 606 has one row per NCF. It is
  stored on the move.
- **R23.** Products, product categories, accounts and partners may each carry a default
  expense type. While a vendor document is a draft, its expense type is computed again
  whenever its lines or partner change (our design):
  1. each product line (`display_type` `product`) gets a type from its product, else
     from its product's category or the nearest parent category that has one, else from
     the line's account;
  2. the document takes the type whose lines have the largest sum of absolute untaxed
     amounts; on a tie, the lowest code;
  3. if no line has a type, the document takes the partner's default (commercial
     partner);
  4. otherwise it stays empty.
- **R24.** The user may change the expense type of a vendor document in any state,
  including after posting, because it changes no journal item (our design). Once posted,
  the value is never recomputed automatically. A 606 row without an expense type is an
  error.
- **R25.** _Income type_ (`Tipo de Ingreso`, codes 1–6, Appendix B.5) of a 607 row is
  the move's income type kept by `l10n_do_ecf` (its `TipoIngresos`, `01`–`06`, default
  `01`), written in the file as one digit, without the leading zero (DGII's 607 tool
  writes character 2 of the code and its validator requires length 1).

### F. Amounts

- **R26.** All amounts are in DOP, taken from the company-currency balance (`balance`)
  of the move's journal items, so a document in another currency is reported at the rate
  used when it was posted (our design; DGII's formats have no currency field). Each
  amount is made positive for the document's direction: for vendor bills and customer
  credit notes, the sum of debits minus credits; for customer invoices and vendor credit
  notes, the opposite. Credit and debit notes are therefore reported with positive
  amounts, as DGII's tools require (every amount must be ≥ 0).
- **R27.** _Invoiced amount_ (606 fields 8–10, 607 field 8, 609 field 10) is the sum of
  the document's product lines (`display_type` `product`), untaxed. For 606 it is split:
  lines whose product type is Service go to `Monto Facturado en Servicios`; lines whose
  product type is Goods or Combo go to `Monto Facturado en Bienes`; lines without a
  product go to services (our design). `Total Monto Facturado` = services + goods. A
  negative split (for example a discount line larger than the rest) is a row error.
- **R28.** Every tax has a **DGII category** (our design): `itbis`, `itbis_withholding`,
  `isr_withholding`, `isc` (selective consumption tax), `legal_tip`, `other` (other
  taxes and fees). A tax amount line (`tax_line_id` set) adds its amount (R26 sign rule;
  for withholdings, the absolute value) to the field of its tax's category:

  | Category            | 606 field                          | 607 field                         |
  | ------------------- | ---------------------------------- | --------------------------------- |
  | `itbis`             | 11 `ITBIS Facturado`               | 9 `ITBIS Facturado`               |
  | `itbis_withholding` | 12 `ITBIS Retenido` (R37)          | 10 `ITBIS Retenido por Terceros`  |
  | `isr_withholding`   | 18 `Monto Retención Renta`         | 12 `Retención Renta por Terceros` |
  | `isc`               | 20 `Impuesto Selectivo al Consumo` | 14 same                           |
  | `other`             | 21 `Otros Impuestos/Tasas`         | 15 `Otros Impuestos o Tasas`      |
  | `legal_tip`         | 22 `Monto Propina Legal`           | 16 `Monto Propina Legal`          |

- **R29.** The DGII category of a tax defaults (our design) from `l10n_do`'s tax
  template (Appendix C) when the tax comes from it; otherwise from the attributes
  `l10n_do_ecf` gives taxes: withholding kind ITBIS → `itbis_withholding`, ISR →
  `isr_withholding`; additional-tax code `001` → `legal_tip`; `003`, `004`, `006`–`039`
  → `isc`; `002`, `005` → `other`; a billing indicator `1`–`4` → `itbis`; else empty.
  The user may change it. A reported document with a tax amount line whose tax has no
  category is a row error naming the tax.
- **R30.** Taxes of category `itbis` also have an **ITBIS treatment** (our design):
  deductible (default), carried to cost, or subject to proportionality. 606 field 14
  `ITBIS llevado al Costo` is the ITBIS of taxes treated "carried to cost"; field 13
  `ITBIS sujeto a Proporcionalidad (Art. 349)` is the ITBIS of taxes treated "subject to
  proportionality"; field 15 `ITBIS por Adelantar` = field 11 − field 14 (Norma 07-2018;
  DGII's tool computes it the same way). The `l10n_do` taxes "ITBIS carried at cost"
  (`tax_18_property_cost`, `tax_18_serv_cost`) default to "carried to cost".
- **R31.** Taxes of category `isr_withholding` have an **ISR withholding type** (606
  field 17, codes `01`–`09`, Appendix B.6). A 606 row whose field 18 is written takes
  the type of its ISR withholding tax; if that row's document has ISR withholding taxes
  of two different types, or one without a type, the row has an error. Rows that do not
  write field 18 (for example type-17 rows, R40) are not checked, and field 17 stays
  empty on them, except for the `E45` rows of R101. Presets are in Appendix C (our
  design: only where the template's name states the concept). The ISR amount of a row is
  also checked against its type's limit (section O, R96–R101).
- **R32.** Perception fields (606 fields 16 and 19, 607 fields 11 and 13) are always
  written empty: DGII states they stay disabled until a perception regime exists.
- **R33.** _Document total check:_ for each reported document, invoiced amount + ITBIS +
  ISC + other + legal tip − withholdings recorded on the document itself must equal the
  document's total in DOP (`amount_total_signed`, made positive) within 0.01; otherwise
  the row has the error "amounts by kind do not add up to the document total" with both
  values (our design; this is the "mismatched totals" check).
- **R34.** Amounts are rounded half-up to 2 decimals. In the file they are written with
  a dot and exactly two decimals and no thousands separator (`15000.00`). A value whose
  text is longer than 12 characters (that is, 1,000,000,000.00 or more) is a row error
  (Norma 07-2018 gives 12 positions; DGII's 607 validator checks length ≤ 12).
- **R35.** Zero amounts: these fields are always written, as `0.00` when zero: 606
  fields 10 and 15 (DGII's tool computes them) and 11; 607 fields 8 (the tool requires
  it) and 9; 609 fields 10, 12 and 13. Every other amount field is written empty when
  zero (our design, matching what DGII's tool writes for an untouched cell, so that
  DGII's rule "when a withholding is filled, the payment date must be filled" never
  fires on a zero).

### G. Payment, withholding dates and documents paid in a later period

- **R36.** _Settlement date_ of a document, as of a date D: if the document's receivable
  or payable lines have no residual left counting only reconciliations whose
  `account.partial.reconcile.max_date` ≤ D, it is the latest of those `max_date` values,
  but never earlier than the document's invoice date (an advance paid before the invoice
  counts as paid on the invoice date); otherwise there is none (our design).
- **R37.** _Withholdings of a document and their date._ A withholding belongs to a
  document in one of two ways:
  1. **on the document**: tax lines of category `itbis_withholding`/`isr_withholding` on
     the move itself (how `l10n_do`'s withholding taxes work). They are taken as made on
     the settlement date (R36); while the document is not settled they are not reported
     (our design: DGII requires the payment date whenever a withholding is reported);
  2. **on a payment**: tax lines of those categories on a payment's journal entry (for
     example from Community's `l10n_account_withholding_tax`, withholding at payment
     time) whose receivable/payable line is reconciled with the document. Each such tax
     line is shared among the documents that payment entry is reconciled with, in
     proportion to the reconciled amounts (`account.partial.reconcile.amount`); its date
     is the payment entry's date.
- **R38.** For a period P, a reported document D produces:
  - a **first-report row** in P when D's accounting date is in P. Its withholding fields
    contain the withholdings dated on or before the last day of P; its payment or
    withholding date (606 field 7 `Fecha Pago`, 607 field 7 `Fecha de Retención`, 609
    field 11) is the latest of those dates; for 606 rows without withholdings, field 7
    is the settlement date as of the last day of P, if any, else empty, except on vendor
    credit notes (`in_refund`), where it stays empty (our design: a credit note is not
    paid);
  - a **withholding row** in P when D's accounting date is before P and D has
    withholdings dated in P. It repeats D's first-report values (same NCF, same
    `Fecha Comprobante`, same amounts and classification), with the withholding fields
    holding **only the withholdings dated in P** and the date field the latest of them
    (DGII's 606 instructions: an NCF sent a second time because it was paid later keeps
    its original document date; our design: withholdings appear once, in the period they
    were made, so DGII's withholding totals are not doubled; see Q4).
  - nothing else. A document paid in a later period without withholdings is not reported
    again (our design).
- **R39.** In 606, when a row carries an ITBIS or ISR withholding, field 7 must be
  filled (DGII's 606 instructions); in 607, field 7 must be filled when field 10 or 12
  is (DGII's 607 instructions). R38 guarantees it; a row that breaks it anyway is an
  error. DGII's tool rejects a 606 row with ITBIS withheld and an empty field 7 with "Si
  tiene ITBIS Retenido debe Especificar la Fecha de Pago" (measured 2026-11-30 with
  DGII's pre-validator, PR #38 comment 7269108491).
- **R40.** 606 rows of NCF type `17` (payments abroad) never carry ITBIS withheld, ITBIS
  subject to proportionality, ITBIS carried to cost, ISC, other taxes, legal tip or ISR
  withheld: those fields are written empty, and any non-zero amount the document has for
  them is reported in 609 instead (ISR) or shown as a warning (DGII's 606 instructions,
  "Remisión de NCF especiales"; help answer CA4294).

### H. Payment method

- **R41.** Each cash, bank and credit-card journal has a **DGII payment method** (our
  design): cash, cheque/transfer/deposit, card, barter, or other. Defaults: journal type
  `cash` → cash, `bank` → cheque/transfer/deposit, `credit` → card.
- **R42.** _606 `Forma de Pago` (codes `01`–`07`, Appendix B.7)_ of a row in period P is
  computed from the document's reconciliations with `max_date` ≤ last day of P:
  - each counterpart that is a payment entry in a journal adds that journal's method
    (cash → `01`, cheque/transfer/deposit → `02`, card → `03`, barter → `05`, other →
    `02`);
  - each counterpart that is another invoice, bill or credit note adds `06` (credit
    notes);
  - other counterparts (miscellaneous entries) add nothing;
  - a residual left at the end of P adds `04` (purchase on credit).

  One distinct code → that code; several → `07` (mixed); none → `04` with a warning. The
  user may set a **payment method override** on the vendor document, which then wins
  (our design).

- **R43.** _607 payment columns (fields 17–23)_ split the document's gross amount G =
  invoiced amount + ITBIS + ISC + other + legal tip (taxes included, as DGII's 607
  instructions require) among cash, cheque/transfer/deposit, card, sale on credit, gift
  certificates, barter and other, as of the last day of P (our design):
  1. each reconciled payment entry adds its reconciled amount (company currency) to its
     journal's method (cash, cheque/transfer/deposit, card, barter; other → "other");
  2. each reconciled credit note or other entry adds its amount to "other";
  3. withholdings on the document (R37.1) are added to the method that received the
     largest amount in steps 1–2, or to "sale on credit" when nothing was reconciled;
  4. "sale on credit" receives G minus everything allocated above, so the seven columns
     always add up to G.

  The column sum must equal G (DGII's 607 instructions); at least one column must be
  non-zero, except on credit notes (NCF type `04`), whose seven columns are all written
  empty (DGII's 607 tool exempts type 04).

- **R44.** 607 field 21 (gift certificates) is always written empty; gift certificates
  are out of scope (Q12).

### I. Period reports and the check view

- **R45.** A menu entry "DGII formats" under Accounting › Reporting lists period
  reports. A period report is identified by company, format (`606`, `607`, `608`,
  `609`), period and version (R53). Creating a second report with the same company,
  format and period while one is not yet sent is refused.
- **R46.** **Generate** (allowed in states draft and generated) recomputes all rows from
  the current data (sections B–H, L, M), runs every validation (section J), stores the
  rows and their messages, and, when no row or report-level check has an error, builds
  the TXT file (section K) and attaches it. State becomes generated. Generating again
  replaces rows and file.
- **R47.** The check view shows, for the report: company RNC, format, period, state,
  number of rows, number of errors and warnings, and the generated file with a download
  button. Rows are listed in file order with every format field in its own column (DGII
  field names as column labels in Spanish, English as tooltips), a severity marker, the
  messages, the row kind (first report / withholding row / manual), and a link that
  opens the source document. Filters: errors, warnings, withholding rows.
- **R48.** The check view's totals tab shows, for every amount column, the sum over rows
  (credit notes subtracted; our design), and, for 606 and 607, a **ledger comparison**
  (our design): for each DGII tax category, the sum from first-report rows versus the
  sum of all posted tax lines of that category in the company's journals with an
  accounting date in the period (including documents not reported). A difference is a
  report-level warning listing the documents that explain it (documents with tax lines
  of that category that produced no row).
- **R49.** A 607 report also shows the **consumer summary** that DGII's OFV asks for
  when the file is uploaded ("Resumen General de Facturas de Consumo"): the number of
  type-`02` documents of the period below the threshold, and their invoiced amount,
  ITBIS, other taxes, legal tip and total, with the same totals for all type-`02`
  documents (DGII's 607 instructions; Norma 07-2018 Art. 4 ¶I). The exact OFV fields are
  not public (Q7).
- **R50.** A 607 report also lists, apart from the rows, the e-CF sales of the period
  that R5 leaves out, with totals by e-CF type (count, invoiced amount, ITBIS), because
  DGII's ITBIS return needs those figures entered by hand for electronic sales (DGII
  help answer of May 2025) (our design to show them).
- **R51.** **Mark as sent** (accounting manager, state generated, no errors) records who
  and when, and makes the report and its rows read-only. The attached file is kept
  unchanged.
- **R52.** A sent report cannot be regenerated or deleted.
- **R53.** **New version** on a sent report creates a draft report for the same company,
  format and period with version + 1 (a rectification). When generated, its check view
  also shows the differences with the previous sent version: rows added, rows removed,
  and rows whose file text changed (our design).
- **R54.** "Already reported" check: a 606 first-report row whose supplier
  identification and NCF already appear in a row of a sent 606 report of an earlier
  period gets a warning naming that period (DGII alert "NCF ya se encuentra reportado").
  Withholding rows (R38) are exempt.

### J. Validations

- **R55.** Validation runs on Generate (R46) over every row and over the report. Each
  finding has a severity, the field it concerns, a message in the user's language, and a
  link to the document or record to fix.
- **R56.** _Report-level errors:_ the company conditions of R1–R2; more rows than DGII's
  tool accepts (606: 10,000 and 607: 65,000, from the tools' constants; 608: 5,000, the
  rows the 608 sheet provides; 609: 10,000, our design; see Q9); a row whose text cannot
  be encoded in Windows-1252 (R80).
- **R57.** _Identification errors (all formats with an identification):_ missing
  identification where R12/R13 require one; wrong length for its type; non-digits for
  types 1 and 2; cédula `00000000000` (DGII's 607 tool); type 13/17 rows (606) and type
  12 rows (607) not carrying the company's own number.
- **R58.** _Identification warning:_ a 9- or 11-digit identification that fails
  Community `base_vat`'s check for the Dominican Republic (`check_vat_do`) gets a
  warning, not an error (DGII's tools have the check-digit test switched off).
- **R59.** _NCF errors:_ missing reported NCF on a row; reported NCF or modified NCF not
  matching the format's pattern (Appendix B.3); NCF type not accepted by the format
  (Appendix B.2); note-type mismatch (R19); missing modified NCF on a note; the same
  identification + NCF twice in one file (DGII's 606 tool "NCF repetido"; for 607 and
  608, the same NCF twice).
- **R60.** Errors stop the file from being built; warnings do not.
- **R61.** _Classification errors:_ no expense type (606); no income type (607); no ISR
  withholding type when ISR is withheld, or two types (R31); no service type or detail,
  or a detail that does not belong to the type (609, R87); services from an individual
  paid without ISR (606, R100); the conditions of ISR type 09 (606, R99).
- **R62.** _Amount errors:_ negative value in any amount field; value longer than 12
  characters (R34); document total mismatch (R33); ITBIS carried to cost or subject to
  proportionality greater than ITBIS invoiced (606; our design); 607 invoiced amount
  smaller than ITBIS invoiced (DGII's 607 tool); 607 payment columns not adding up to G
  (R43); unclassified tax (R29); ISR withheld above its type's limit, or ISR without a
  base (606, R96–R98).
- **R63.** _Date errors:_ a document date after the last day of the period; a
  withholding without its date (R39); a date not a real calendar date.
- **R64.** _Note warnings (606):_ a credit or debit note whose modified NCF is not
  reported in this report, in an earlier sent 606 report, or among the company's posted
  vendor documents of earlier periods gets a warning (DGII alert "NCF afectado por la
  Nota de Crédito no ha sido remitido").
- **R65.** _Supplier-status warnings:_ none. DGII's alerts about inactive, blocked or
  unregistered suppliers and unauthorised NCF need DGII's registry and are out of scope
  (Q8).
- **R66.** _607 warnings:_ foreign identification longer than 11 characters (R13).
- **R67.** _606 warnings:_ type-11 supplier without cédula (R12); type-17 row with
  amounts in fields DGII says not to fill (R40); payment method undetermined (R42).
- **R68.** _Ledger warnings:_ R48.
- **R69.** _Received e-CF warning (606):_ a row with a `B` NCF whose document date is on
  or after the day the company recorded the supplier as an electronic issuer gets a
  warning, when that information exists (our design: a field on the partner, "electronic
  issuer since", empty by default; DGII alert "Emisor debe emitir una secuencia
  electrónica válida").
- **R70.** _Not reported:_ R10's documents without fiscal number are listed as warnings
  on the report, not as rows.

### K. Output files

- **R71.** The file is plain text, encoded Windows-1252, with lines separated by CR LF
  and **no** line break after the last line (DGII's tool writes with VBA `Print #`,
  which ends each line with CR LF, and omits it after the last detail line; `Print #`
  writes the Windows "ANSI" code page, Windows-1252 for Spanish, so the encoding is our
  design following it).
- **R72.** The first line is the header: format code, company RNC/cédula (digits only),
  period `AAAAMM`, and the number of detail rows, separated by `|`
  (`606|131000001|202603|2`). No other header fields (DGII's tools write exactly these
  four for periods from 2015 on).
- **R73.** Each following line is one row: its fields in the order of Appendix A,
  separated by `|`, with no padding, no quotes and no `|` at the end. Empty fields are
  empty strings between separators.
- **R74.** Dates are `AAAAMMDD`. Codes are written as in Appendix B: 606 expense type,
  ISR withholding type and payment method as two digits (`02`); identification types as
  one digit; 607 income type as one digit; 608 cancellation type as two digits; 609
  service type as one digit, service detail as two digits, related party `0`/`1`,
  country as three digits.
- **R75.** File names follow DGII's tool: `DGII_F_606_<RNC>_<AAAAMM>.TXT`,
  `DGII_F_607_<RNC>_<AAAAMM>.txt`, `DGII_F_608_<RNC>_<AAAAMM>.txt`,
  `DGII_F_609_<RNC>_<AAAAMM>.txt`.
- **R76.** Rows are ordered by document date, then reported NCF, then row kind (first
  report before withholding row) (our design; DGII imposes no order).
- **R77.** A period with no rows produces no file; the check view says that DGII expects
  a "zero" filing for the format through the OFV ("Declaraciones en cero") (Norma
  07-2018 Art. 8 ¶II; DGII's instructions). Mark as sent is still allowed.
- **R78.** Upload to DGII is manual: the user downloads the file and uploads it in the
  OFV (optionally after DGII's pre-validation program). The module does not log in to
  the OFV.
- **R79.** The generated file is attached to the report with the name of R75; downloads
  always return that stored file, so what was checked is what is sent.
- **R80.** Text fields (609 name and document number) keep their characters when
  Windows-1252 can encode them; a `|`, CR or LF inside a text field is replaced by a
  space; a character Windows-1252 cannot encode is a report-level error naming the row
  (our design).

### L. 608: voided fiscal numbers

- **R81.** A customer document with a pre-electronic NCF that is cancelled
  (`button_cancel`) records a **void date** (today, in the company's time zone) and
  needs a **void reason** (608 codes `01`–`10`, Appendix B.8). Both are editable on
  cancelled moves (our design).
- **R82.** A 608 report for period P lists: every cancelled customer document of the
  company with a pre-electronic NCF whose void date is in P; and **manual entries** the
  user adds on the report while it is a draft or generated (fiscal number, void date,
  void reason), for numbers that never became a document in Odoo (for example a damaged
  pre-printed form) (our design).
- **R83.** 608 rows have three fields: NCF, void date (`Fecha Comprobante`; Norma
  07-2018: the date the NCF was voided), void reason. Errors: NCF not 11 or 19
  characters of series `B`, `A`, `P` (DGII's 608 tool; e-NCF are never in 608, since
  electronic numbers are voided through `l10n_do_ecf`'s voiding request or a credit
  note); void date outside P; no void reason; duplicate NCF.

### M. 609: payments for services abroad

- **R84.** A 609 report for period P lists the vendor bills (`in_invoice`) whose
  reported NCF type is `47` (e-NCF) or `17` (B series), following R38 for first-report
  and withholding rows (Norma 05-2019 Art. 9 defines this NCF for Dominican-source
  income paid to non-residents with full ISR withholding; Norma 07-2018 Art. 6 requires
  609 when paying for services abroad) (our design to select by NCF type). Vendor bills
  from partners outside the Dominican Republic with service lines and no type-17/47 NCF
  are listed as warnings on the report.
- **R85.** 609 fields (Appendix A.4): supplier name (truncated to 50 characters, warning
  when truncated); tax-ID type `1` individual / `2` company (from the partner's "is a
  company"); tax ID (partner `vat`, spaces removed, max 50, required); destination
  country (R86); service type and detail (R87); related party (R88); document number
  (the bill's `ref`, else its `name`, max 30); document date (invoice date); invoiced
  amount (R27); ISR withholding date (R38); presumed income (`Renta Presunta`: the base
  amounts of the bill's ISR withholding tax lines, `tax_base_amount`, in DOP; empty
  while no ISR is reported on the row); ISR withheld.
- **R86.** The destination country is the partner's country as a 3-digit ISO 3166-1
  numeric code (DGII's 609 tool list). The code is found in Babel's CLDR data, which
  Odoo already requires: the key of `babel.core.get_global('territory_aliases')` that is
  three digits and maps to exactly the country's alpha-2 code; where several keys map to
  one country, or DGII uses a different one, Appendix D's override table wins. A country
  whose code is not in DGII's list (Appendix D) or is the Dominican Republic is a row
  error.
- **R87.** Service type (codes 1–8) and service detail (codes 11–84, Appendix B.9) are
  stored on the bill, defaulted from the partner (our design). The first digit of the
  detail must equal the type.
- **R88.** Partners have a "related party" flag (DGII: Código Tributario Art. 281 ¶I and
  ¶IV) used for 609 field 7; default false.

### N. Access and companies

- **R89.** Company settings hold the consumer threshold of R6 (default 250,000.00; DGII
  may adjust it by notice, Norma 07-2018 Art. 4 ¶II).
- **R90.** Read access to period reports: Community group "Read-only" accountant
  (`account.group_account_readonly`) and above. Create, generate, download, add manual
  608 entries: `account.group_account_user`. Mark as sent and new version:
  `account.group_account_manager` (our design).
- **R91.** Record rules restrict period reports and rows to the user's allowed
  companies.
- **R92.** The new fields on taxes, journals, products, categories, accounts and
  partners are editable by `account.group_account_manager`; the new fields on moves
  (fiscal numbers, expense type, payment method override, void reason, service type and
  detail) by whoever may edit the move.
- **R93.** Generating a report reads only posted moves and their reconciliations; it
  writes nothing on moves.
- **R94.** Generation of 10,000 rows completes within the default worker time limits on
  the CI database; rows are computed in batches with prefetching, not one query per
  document (our design).
- **R95.** All new user-visible text is in English in the source with a Spanish (`es`,
  and `es_DO` if Community ships it) translation file; DGII's Spanish field names are
  shown as-is in the check view columns (R47).

### O. ISR withholding checks on 606 rows (issue #25)

The requirements in this section come from the maintainer's runs of DGII's
pre-validation program ("Herramienta de Pre-Validación de Envío de Datos" v5, run
headless with `tools/dgii-prevalidator`), one row per file, on 2026-11-28/29. They are
marked "(from DGII's pre-validator)". DGII describes the same checks, without figures,
in its list of 606 alerts (help answer CA3901): one alert for ISR above the value
expected for the withholding type, and one for ISR missing on services paid to a cédula.
The rates that changed for periods from `202607` are those of Ley 30-26, Art. 17, which
amended Art. 309 of the Código Tributario; DGII's Aviso 10-26 gives 1 July 2026 as the
date the new rates apply (sources §8). The implementation of issue #19 (PR #21) cites
"issue #19, item 1" for what is now R100 and "issue #19, item 2" for what is now
R96–R98; those citations should become these R-numbers. R96–R101 also replace the
warnings that PR #21 gives for ISR types 05 and 09.

- **R96.** _ISR limit by type and period_ (from DGII's pre-validator). On every 606 row
  that writes field 18 (`Monto Retención Renta`), first-report rows and withholding rows
  alike, the ISR withheld must not be more than the row's **ISR limit**: the rate of the
  table below, chosen by the row's ISR withholding type (field 17) and by the **period
  of the report** (not the document date or the payment date), applied to the base field
  of the row as written, rounded as R97 says.

  | ISR type   | Periods up to `202606` | Periods from `202607` | Base                                   |
  | ---------- | ---------------------- | --------------------- | -------------------------------------- |
  | 01, 02, 03 | 10 %                   | 15 %                  | field 8 `Monto Facturado en Servicios` |
  | 04         | 2 %                    | 3 % (see below)       | field 8                                |
  | 05         | 1 %                    | 1 %                   | field 8                                |
  | 06         | 10 %                   | 10 %                  | field 8                                |
  | 07         | 5 %                    | 5 %                   | field 10 `Total Monto Facturado`       |
  | 08         | 5 %                    | 5 %                   | field 8                                |
  | 09         | 1 %                    | 1 %                   | field 9 `Monto Facturado en Bienes`    |

  A row whose ISR withheld is above its limit has a **blocking error** (R60) on field 18
  that names the ISR type, the rate, the base field and its value, the limit and the
  period. For type 04 from `202607`, DGII's tool accepted 3 % and rejected 3.01 %, 3.5 %
  and 4 % (measured 2026-11-30 with DGII's pre-validator, PR #38 comment 7269108491).
  The spec uses 3 % (it is also the rate DGII states, 15 % applied to a presumed income
  of 20 % of the amount, help answers of July 2026, sources §8; see Q16). Periods after
  `202611` could not be measured (the tool hangs on future periods); they use the "from
  `202607`" column (our design; Q17). So a bill dated in June 2026 and paid with 15 %
  ISR in July 2026 passes in its July withholding row (R38), and the same 15 % in a June
  report is an error.

- **R97.** _Rounding of the limit_ (from DGII's pre-validator). The limit is computed in
  IEEE 754 double precision (Python `float`), the way DGII's tool computes it, and
  rounded half-even at two decimals in this exact order:
  1. `b` = the base field's text read as a float (`float("12345.65")`);
  2. `r` = the rate as a float fraction (`0.10`, `0.15`, `0.03`, `0.02`, `0.01`, `0.05`;
     the same float as `percent / 100.0`);
  3. `p` = `b * r`;
  4. limit = `round(p * 100.0) / 100.0`, where `round` is Python's built-in on a float
     (ties to even on the binary value).

  Field 18 is compared with the limit in cents: equal to the limit passes, one cent more
  fails. Neither decimal half-even rounding of the exact product nor Python's
  `round(p, 2)` gives DGII's results; step 4 does. Measured: base 12,345.65 at 10 % →
  limit 1,234.56 (1,234.57 is rejected). The maintainer also measured products ending in
  .545 → .54, .585 → .58, .575 → .58, and 1,851.765 → 1,851.76, 1,851.795 → 1,851.79.
  The issue does not give the bases of these five. The recipe reproduces all of them if
  the bases were 12,345.45, 12,345.85 and 12,345.75 at 10 %, and 12,345.10 and 12,345.30
  at 15 % (Q21). Decimal half-even would give 1,851.80 for the last one.

- **R98.** _ISR without a base_ (from DGII's pre-validator). Under ISR types 01–06 and
  08, a row that writes field 18 but whose field 8 is zero (a goods-only purchase) is
  rejected by DGII's tool. Under type 09 the same applies when field 9 is zero. R96
  already gives such a row the limit 0.00. The error message says instead that ISR of
  this type may only be withheld on services (or, for 09, on goods), so the user knows
  to fix the classification and not the amount (our design for the wording). Type 07 has
  no such rule, because its base is the total.
- **R99.** _Conditions of ISR type 09_ (from DGII's pre-validator). A row whose field 17
  is `09` must also have expense type `02` (field 3), an NCF of type 11 in series `B`
  (`B11…`) or of type 41 in series `E` (`E41…`), and identification type `2` (field 2).
  Each condition that fails is a blocking error naming it. Legacy 19-character NCF with
  type 11 are refused: DGII's tool rejects them for the period ("NCF NO válido para este
  periodo") (measured 2026-11-30 with DGII's pre-validator, PR #38 comment 7269108491).
  The 1 % limit of R96 applies as well.
- **R100.** _Services from an individual need ISR_ (from DGII's pre-validator; DGII help
  answer CA3901). A 606 row with identification type `2` (field 2), a non-zero field 8
  (services) and a filled field 7 (`Fecha Pago`) must carry an ISR withholding type in
  field 17 (and so an amount in field 18, R31). Otherwise it has a blocking error on
  field 17 saying that DGII requires ISR on services paid to an individual. It does not
  matter whether ITBIS is withheld (field 12), or whether there is any ITBIS at all:
  both cases were rejected in the measurements. Not covered:
  - rows whose field 8 is zero. A goods-only row from an individual, with ITBIS withheld
    and no ISR, was accepted;
  - rows without field 7: unpaid first reports and vendor credit notes (R38). DGII's
    alert list gives the payment date as one of the conditions. The measurements do not
    say whether the tool checks unpaid rows (our design; Q18);
  - rows of NCF type 13 or 17 (and 43, 47), which carry the company's own number (R12).
    When the company itself has a cédula, these rows get a **warning** and not an error,
    because the company does not withhold from itself (and R40 leaves ISR out of type-17
    rows) (our design; Q19);
  - rows covered by R101.
- **R101.** _Government e-CF from `202607`_ (from DGII's help answer CA3901; measured:
  DGII's tool accepts such rows from `202607` and rejects them in `202606`, for
  identification types 1 and 2, and rejects the same row on an `E31` NCF (measured
  2026-11-30 with DGII's pre-validator, PR #38 comment 7269108491)). DGII states that
  from period `202607` the ISR amount may be empty or zero on a row whose NCF is a
  governmental e-CF (`E45…`), when field 7 is filled and field 17 holds `07`
  (withholding by suppliers of the State). So for reports of period `202607` or later, a
  row with an `E45` NCF, a filled field 7, a non-zero field 8 and no ISR withheld is
  written with field 17 `07` and field 18 empty, and R100 does not apply to it (our
  design: the module fills field 17 so that the row meets DGII's condition; Q20). In
  earlier periods, R100 applies to such rows as written.

### P. The company's own notes on its buyer-issued documents (issue #50)

- **R102.** _Own notes are netted, not reported._ A credit or debit note that the
  company issues through `l10n_do_ecf` on one of its own documents of types 41, 43 or
  47, or 11, 13 or 17 of the older series (`l10n_do_ecf` R115–R116: e-CF type 34 or 33
  with base type 41, 43 or 47), is never written in 606 or 609. DGII's 606 refuses such
  notes; they reach DGII through the e-CF service only, and the modified document is
  reported with its amounts adjusted, or left out when it is fully voided (DGII help
  answer CA5299). So every row of the modified document (first-report and withholding
  rows, R38, in 606 and 609) takes each amount field as: the modified document's value −
  each own credit note's value + each own debit note's value. Each note's values come
  from the same rules (R26–R32, R37, R85). The notes counted are those posted, and not
  in e-CF state `rejected` or `annulled`, when the report is generated, whatever their
  date (our design, Q23). A note's withholdings are counted with its modified document's
  withholdings, at their dates (R37–R38), not on the note's own settlement (our design:
  the note has no payment of its own). R33's total check uses the same adjusted totals.
  When every adjusted amount of the modified document is 0.00, it produces no row. A
  negative adjusted amount is a row error (R62). Dates and classification fields stay
  the modified document's.
- **R103.** _Rectification warning._ When an own note under R102 is posted after a 606
  or 609 report that contains a row of its modified document was marked sent (R51), the
  report of the same format for the period of the note's accounting date gets a warning.
  The warning names the note, the modified document and the sent report, and says that
  DGII expects a new version of that report (R53) (CA5299; our design for where the
  warning appears). The new version's rows follow R102, and R53's comparison shows the
  changed or removed row.

## Data

All names are ours. New fields on existing models are prefixed `l10n_do_dgii_`.

**New models**

- _DGII period report_ (`l10n_do_dgii.report`): company, format
  (`606`/`607`/`608`/`609`), period (char `AAAAMM`), version (integer, from 1), state
  (draft / generated / sent), generated at, sent at, sent by, rows (one2many), error
  count, warning count, report messages (one2many of findings with no row), attachment
  of the generated file, file name, previous version (many2one, R53). 607 only: consumer
  summary values (R49) and excluded e-CF summary (R50), stored as computed fields or a
  small one2many. Unique: company + format + period + version.
- _DGII report row_ (`l10n_do_dgii.report.line`): report, sequence, row kind (first /
  withholding / manual), source move (many2one, empty for manual 608 entries), one
  stored char field per format field holding the exact text written to the file, the
  same amounts as monetary fields for totals, severity (none / warning / error),
  findings (one2many), and the line text. Manual 608 entries are rows of kind manual
  with editable NCF, date and reason.
- _DGII finding_ (`l10n_do_dgii.report.finding`): report, row (optional), severity,
  field name, message, related record reference.

**Extended Community models**

- `account.move`: fiscal number and modified fiscal number (R14, char 19, indexed);
  expense type (R22, selection, stored, computed with `readonly=False`, recomputed only
  in draft); payment method override (R42); 608 void date and void reason (R81); 609
  service type and detail (R87). Constraints R15, R17, R18 on save/post.
- `account.tax`: DGII category (R28), ITBIS treatment (R30), ISR withholding type (R31).
- `account.journal`: DGII payment method (R41).
- `product.template`, `product.category`, `account.account`: default expense type (R23).
- `res.partner`: default expense type (R23); related party (R88); default 609 service
  type and detail (R87); "electronic issuer since" date (R69).
- `res.company` (+ settings): consumer threshold (R89).

**Code lists** (Appendix B) are selection fields, not models: they are fixed by DGII
norms and change only with a new norm (our design). The ISR limits of R96 are a constant
table in the code, keyed by ISR type and by the first period each rate applies from
(`201805`, `202607`), so that a later change adds a row (our design).

**Dependencies (all LGPL-3, Odoo Community 19.0 or this repository):** `l10n_do_ecf`
(this repository; brings `l10n_do`, `l10n_latam_invoice_document`, `base_vat`,
`account_debit_note`); `account`. Community `l10n_account_withholding_tax` is **not** a
dependency: R37.2 reads payment tax lines generically, so it works with or without that
module installed (tests install it in one case, AT-9).

**Python libraries:** none new. Babel (BSD-3-Clause, an Odoo requirement) for R86.

**Shipped data:** presets for `l10n_do` taxes (Appendix C), applied on install and when
the chart is loaded later; nothing else.

## Acceptance tests

Common setup, all fictional (AGENTS.md rule 24): company "Ficticia SRL", country DO,
currency DOP, tax ID `131000001`, Community `l10n_do` chart loaded, `l10n_do_ecf`
installed with e-CF issuing **off** unless a test says otherwise. Partners are created
with Community's `no_vat_validation` context key where `base_vat` would refuse the
fictional numbers:

- suppliers "Suplidor Uno SRL" (`131000002`, company), "Pedro Abogado" (cédula
  `00100000004`, individual; this fictional number fails the cédula check digit, so
  R58's check-digit warning on his rows is expected in AT-22 to AT-29. New fixtures use
  `00100000009`, which passes Odoo's check and DGII's tool), "Foreign Cloud Inc."
  (country United States, company, `vat` `US987654321`);
- customers "Cliente Dos SRL" (`131000003`), "Consumidor Grande" (cédula `00100000003`),
  "Sin Documento" (no `vat`);
- journals Cash (type cash), Bank (type bank);
- products "Consulting" (service, expense type `02`), "Paper" (goods, category "Office"
  with expense type `09`), "Cloud licence" (service, expense type `02`).

Unless stated, accounting date = invoice date. "606 for 202603" means: create the period
report, Generate, read the rows and the file. Tests 1–20 and 22–30 are
`TransactionCase`; test 21 is an `HttpCase` tour. Tests 2, 3 and 9 use periods from
`202607` because they withhold 15 % ISR, which R96 allows only from then.

1. **(R4, R8, R11, R22–R23, R26–R28, R34–R35, R42, R71–R75) Basic 606 row.** Bill from
   Suplidor Uno, fiscal number `B0100000123`, 2026-03-10: Consulting 10,000.00 with
   `tax_18_purch_serv`, Paper 5,000.00 with `tax_18_purch`; unpaid. 606 for 202603 →
   state generated, no findings, file `DGII_F_606_131000001_202603.TXT` whose bytes are
   `606|131000001|202603|1` CR LF
   `131000002|1|02|B0100000123||20260310||10000.00|5000.00|15000.00|2700.00||||2700.00||||||||04`
   with no trailing CR LF. (Expense type `02` wins: 10,000 > 5,000.)
2. **(R37.1, R38, R39, R96, R100) Bill paid in a later month with withholdings.** Bill
   from Pedro Abogado, `B0100000050`, 2026-07-20: Consulting 20,000.00 with
   `tax_18_purch_serv`, `ret_100_tax_person`, `ret_15_income_person` (total 17,000.00
   after −3,600.00 ITBIS and −3,000.00 ISR withheld). Payment 17,000.00 from Bank dated
   2026-08-05, reconciled. 606 for 202607 → row
   `00100000004|2|02|B0100000050||20260720||20000.00||20000.00|3600.00||||3600.00||||||||04`,
   no finding (unpaid, so R100 does not apply). 606 for 202608 → one withholding row
   `00100000004|2|02|B0100000050||20260720|20260805|20000.00||20000.00|3600.00|3600.00|||3600.00||02|3000.00|||||02`,
   no finding (3,000.00 is exactly the limit: 15 % of 20,000.00). 606 for 202609 → no
   row for this bill.
3. **(R38, R42, R96) Paid in the same month.** As test 2 but `B0100000051`, dated
   2026-07-10, paid 17,000.00 from Cash on 2026-07-25. 606 for 202607 →
   `00100000004|2|02|B0100000051||20260710|20260725|20000.00||20000.00|3600.00|3600.00|||3600.00||02|3000.00|||||01`,
   no finding; 606 for 202608 → no row for it.
4. **(R18, R19, R42, R64) Supplier credit note.** Bill `B0100000200` from Suplidor Uno,
   2026-03-02, Paper 10,000.00 + 18 % (11,800.00). Credit note created from it with
   Community's reversal, dated 2026-03-25, Paper 1,000.00 + 18 % → its modified fiscal
   number is pre-filled `B0100000200`; user enters fiscal number `B0400000007`; posted
   and reconciled with the bill. 606 for 202603 → rows
   `131000002|1|09|B0100000200||20260302|||10000.00|10000.00|1800.00||||1800.00||||||||07`
   and
   `131000002|1|09|B0400000007|B0100000200|20260325|||1000.00|1000.00|180.00||||180.00||||||||06`;
   totals tab shows Total Monto Facturado 9,000.00 (credit note subtracted). Changing
   the note's modified NCF to `B0100000999` and regenerating → warning on the note's row
   (R64), file still built.
5. **(R23, R24, R30) Classification precedence and ITBIS to cost.** (a) Bill with only a
   line without product on an account with expense type `07` and partner default `05` →
   draft shows `07`; remove the account's type → `05`; set `03` by hand, post, then edit
   the lines in a new draft copy → the posted bill keeps `03`. (b) Bill with Consulting
   1,000.00 (`02`) and Paper 1,000.00 (`09`) → `02` (tie → lowest code). (c) Bill from
   Suplidor Uno with fiscal number `E310000000077`, 2026-03-11, Paper 8,000.00 with
   `tax_18_property_cost` → row
   `131000002|1|09|E310000000077||20260311|||8000.00|8000.00|1440.00|||1440.00|0.00||||||||04`.
6. **(R57, R60, R61) Missing RNC and missing classification block the file.** Bill from
   a new supplier without `vat`, `B0100000999`, 2026-03-12, Paper 100.00; another bill
   with no expense type anywhere. 606 for 202603 → both rows have errors
   ("identification missing", "expense type missing"), each linking to its bill; no file
   is attached; fixing both and regenerating builds the file.
7. **(R15) Invalid NCF format on entry.** On a draft bill: entering `b01-0000-0123`
   stores `B0100000123`; entering `B01123` is refused; `E3100000001` (11 characters,
   `E`) is refused; `E460000000001` on a vendor bill is accepted by the field but the
   606 row gets "NCF type not accepted by 606" (Appendix B.2).
8. **(R17, R59) Duplicate NCF.** Posting a second bill from Suplidor Uno with
   `B0100000123` while test 1's bill is posted → refused, message naming the first bill.
   A bill from Pedro Abogado with `B0100000123` → allowed, and both rows are valid
   in 606. Writing a duplicate directly in the database (bypassing the constraint) and
   generating → error "NCF repeated" on both rows.
9. **(R37.2, R96) Withholding at payment time.** With Community
   `l10n_account_withholding_tax` installed and `ret_15_income_person` marked as
   withholding on payment: bill `B0100000060` from Pedro Abogado, 2026-07-15, Consulting
   10,000.00 + 18 %; payment dated 2026-08-02 from Bank with a 1,500.00 ISR withholding
   line. 606 for 202608 → withholding row with field 7 `20260802`, field 17 `02`, field
   18 `1500.00`, no finding. Variant: bills `B0100000062` (10,000.00 + 18 %, 11,800.00)
   and `B0100000063` (5,000.00 + 18 %, 5,900.00), both dated 2026-07-16, paid together
   by one payment entry dated 2026-08-03 that withholds 2,250.00 ISR (15 % of 15,000.00)
   and reconciles 11,800.00 and 5,900.00 → 606 for 202608 has withholding rows with
   field 18 `1500.00` and `750.00` respectively, both within their limits.
10. **(R29, R33, R62) Mismatched totals and unclassified tax.** Create tax "Test fee 3
    %" (purchase, no DGII category, no `l10n_do_ecf` attributes) and use it on a bill →
    row error "tax Test fee 3 % has no DGII category" and "amounts by kind do not add up
    to the document total: 1,030.00 expected, 1,000.00 found"; no file. Set its category
    to `other` → field 21 `30.00`, no error.
11. **(R5, R13, R25, R37.1, R43) Basic 607 with ISR withheld by a government customer.**
    Customer invoice to Cliente Dos, fiscal number `B0100000001`, 2026-03-05, Consulting
    50,000.00 with `tax_18_sale` and `ret_5_income_gov` (total 56,500.00); payment
    56,500.00 to Bank on 2026-03-28. 607 for 202603 → file
    `DGII_F_607_131000001_202603.txt` with header `607|131000001|202603|1` and row
    `131000003|1|B0100000001||1|20260305|20260328|50000.00|9000.00|||2500.00||||||59000.00|||||`.
12. **(R5, R50) e-CF sales left out of 607.** A posted customer invoice whose e-NCF is
    `E310000000001` (posted through `l10n_do_ecf` with its fake DGII server, or with the
    e-NCF written directly in the test), 10,000.00 + 18 %. 607 for 202603 → no row for
    it; the excluded e-CF list shows type 31: 1 document, 10,000.00, ITBIS 1,800.00.
13. **(R6, R13, R49, R57) Consumer invoices and the threshold.** Three customer
    invoices, paid in cash on their date: `B0200000010` to Sin Documento, 2026-03-17,
    240,000.00 + 18 %; `B0200000011` to Consumidor Grande, 2026-03-18, 250,000.00 + 18
    %; `B0200000012` to Sin Documento, 2026-03-19, 260,000.00 + 18 %. 607 for 202603 →
    no row for `…010`; row
    `00100000003|2|B0200000011||1|20260318||250000.00|45000.00||||||||295000.00||||||`;
    row for `…012` with error "identification missing"; consumer summary below
    threshold: 1 document, 240,000.00, ITBIS 43,200.00, total 283,200.00.
14. **(R6, R18, R43) 607 credit note.** Credit note from test 11's invoice, 2026-03-30,
    Consulting 5,000.00 + 18 %, fiscal number `B0400000002` (modified NCF pre-filled
    `B0100000001`) → row
    `131000003|1|B0400000002|B0100000001|1|20260330||5000.00|900.00||||||||||||||`. A
    credit note `B0400000003` modifying `B0200000010` (below threshold) to Sin Documento
    for 1,000.00 → row with empty identification and type, no error.
15. **(R41–R43) Payment methods.** Bill `B0100000300` from Suplidor Uno, 2026-03-05,
    Consulting 1,000.00 + 18 % (1,180.00): pay 500.00 from Cash on 2026-03-15 and 680.00
    from Bank on 2026-03-20 → 606 row
    `131000002|1|02|B0100000300||20260305|20260320|1000.00||1000.00|180.00||||180.00||||||||07`.
    Set the bill's payment method override to `05` → field 23 `05`. Customer invoice
    `B0100000020` to Cliente Dos, 10,000.00 + 18 %, 5,000.00 paid from Cash in March,
    rest unpaid → 607 cash `5000.00`, sale on credit `6800.00`.
16. **(R40, R84–R87) Payment abroad in 606 and 609.** Bill from Foreign Cloud Inc.,
    fiscal number `B1700000001`, `ref` `INV-2026-0042`, 2026-03-12, Cloud licence
    100,000.00 with `ret_15_income_foreign_royalties_technology` (−15,000.00), service
    type 8, detail 84; paid 85,000.00 from Bank on 2026-03-31. 606 for 202603 → row
    `131000001|1|02|B1700000001||20260312|20260331|100000.00||100000.00|0.00||||0.00||||||||02`
    (own RNC, no ISR in 606). 609 for 202603 → file `DGII_F_609_131000001_202603.txt`,
    header `609|131000001|202603|1`, row
    `Foreign Cloud Inc.|2|US987654321|840|8|84|0|INV-2026-0042|20260312|100000.00|20260331|100000.00|15000.00`.
    Changing the detail to 21 → error (detail does not belong to type 8). Changing the
    partner's country to Kosovo → error (no DGII country code).
17. **(R81–R83) 608.** Customer invoice with fiscal number `B0100000005` posted on
    2026-03-10 and cancelled; void date set to 2026-03-15, reason `04`. Manual entry
    `B0100000006`, 2026-03-20, reason `01`. 608 for 202603 → file
    `DGII_F_608_131000001_202603.txt`: `608|131000001|202603|2` CR LF
    `B0100000005|20260315|04` CR LF `B0100000006|20260320|01`. A manual entry
    `E310000000009` → error.
18. **(R45, R51–R53) Sent, locked, new version.** Generate test 1's 606, mark as sent as
    accounting manager → state sent; Generate and Delete are refused; an accountant
    without manager rights cannot mark as sent (access error). New version → draft
    version 2; after adding a second bill and generating, the differences list shows one
    added row.
19. **(R29, R30, R31, Appendix C) Presets.** After loading the `l10n_do` chart:
    `tax_18_purch` has category `itbis`, treatment deductible; `tax_18_serv_cost`
    category `itbis`, treatment carried to cost; `tax_tip_purch` `legal_tip`;
    `tax_10_telco` `isc`; `tax_2_telco` `other`; `ret_30_tax_moral` `itbis_withholding`;
    `ret_15_income_rent` `isr_withholding` with ISR type `01`; `ret_10_income_dividend`
    `isr_withholding` without ISR type.
20. **(R48, R54, R70, R77) Report-level checks.** A posted bill with an ITBIS tax line
    but no fiscal number → listed under "not reported" and the ITBIS ledger comparison
    shows a difference explained by that bill. Re-entering test 1's bill (sent
    in 202603) as a new bill in 202604 with the same NCF but a different supplier
    identification is fine; with the same identification → refused by R17. A 608 for
    202604 with no data → no file, message about a zero filing; mark as sent allowed.
21. **(R45–R47, R79) Tour: accountant checks and downloads a 606.** As an accountant
    user: open Accounting › Reporting › DGII formats, create format 606 period 202603,
    click Generate, see the row of test 1 with its columns, open the Errors filter
    (empty), click the download button and receive `DGII_F_606_131000001_202603.TXT`;
    then with test 6's bill present, regenerate, see the error row, follow its link to
    the bill.

Tests 22–30 cover section O. Besides the common setup, they create these purchase taxes
(amount type percent, category `isr_withholding`, fictional): "ISR 10 % fees" (−10 %,
ISR type `02`), "ISR 5 % State" (−5 %, type `07`), "ISR 6 % State" (−6 %, type `07`),
"ISR 1 % cattle" (−1 %, type `09`). "No finding" means the row has neither an error nor
a warning. Each test checks the error's field and that no file is attached when an error
is expected.

22. **(R96) 15 % before `202607` is blocked; the report's period decides.** (a) Bill
    from Pedro Abogado, `B0100000070`, 2026-06-10: Consulting 20,000.00 with
    `tax_18_purch_serv`, `ret_100_tax_person`, `ret_15_income_person` (17,000.00), paid
    17,000.00 from Bank on 2026-06-20. 606 for 202606 → error on field 18: ISR 3,000.00
    above the limit 2,000.00 (type 02, 10 % of field 8 20,000.00, period 202606); no
    file. (b) The same bill with "ISR 10 % fees" instead of `ret_15_income_person`
    (18,000.00, paid 18,000.00) → no finding, row
    `00100000004|2|02|B0100000070||20260610|20260620|20000.00||20000.00|3600.00|3600.00|||3600.00||02|2000.00|||||02`.
    (c) Bill `B0100000076` as in (a) but dated 2026-06-25 and paid 17,000.00 from Bank
    on 2026-07-03. 606 for 202606 → row
    `00100000004|2|02|B0100000076||20260625||20000.00||20000.00|3600.00||||3600.00||||||||04`,
    no finding. 606 for 202607 → withholding row
    `00100000004|2|02|B0100000076||20260625|20260703|20000.00||20000.00|3600.00|3600.00|||3600.00||02|3000.00|||||02`,
    no finding (a June document in a July report takes July's limit).
23. **(R27, R96) Mixed goods and services: the limit is on services only.** (a) Bill
    from Pedro Abogado, `B0100000071`, 2026-07-08: Consulting 10,000.00 and Paper
    5,000.00, no ITBIS, `ret_15_income_person` on both lines (2,250.00), paid 12,750.00
    from Cash on 2026-07-20. 606 for 202607 → error on field 18: 2,250.00 above the
    limit 1,500.00 (15 % of field 8 10,000.00). (b) `ret_15_income_person` on the
    Consulting line only (1,500.00), paid 13,500.00 → no finding, row
    `00100000004|2|02|B0100000071||20260708|20260720|10000.00|5000.00|15000.00|0.00||||0.00||02|1500.00|||||01`.
24. **(R98) ISR on a goods-only row.** Bill from Pedro Abogado, `B0100000072`,
    2026-07-09: Paper 5,000.00 with `ret_15_income_person` (750.00), paid 4,250.00 from
    Cash the same day. 606 for 202607 → error on field 18 saying that ISR type 02 may
    only be withheld on services; no file.
25. **(R100) Services from an individual without ISR.** (a) Bill from Pedro Abogado,
    `B0100000073`, 2026-07-10: Consulting 1,000.00, no taxes, paid 1,000.00 from Cash on
    2026-07-15. 606 for 202607 → error on field 17 (ISR required on services paid to an
    individual); no file. (b) The same bill left unpaid → row
    `00100000004|2|02|B0100000073||20260710||1000.00||1000.00|0.00||||0.00||||||||04`,
    no finding. (c) Bill `B0100000077`, 2026-07-10: Consulting 1,000.00 with
    `tax_18_purch_serv` and `ret_100_tax_person` (ITBIS 180.00 withheld), paid 1,000.00
    from Cash on 2026-07-15 → the same error as (a). (d) Bill `B0100000074`, 2026-07-10:
    Paper 1,000.00 with `tax_18_purch` and `ret_100_tax_person`, paid 1,000.00 from Cash
    on 2026-07-15 → no finding, row
    `00100000004|2|09|B0100000074||20260710|20260715||1000.00|1000.00|180.00|180.00|||180.00||||||||01`.
26. **(R97) Half-even boundary.** (a) The limit function alone, per R97: base 12,345.65
    at 10 % → 1,234.56; 12,345.45 at 10 % → 1,234.54; 12,345.85 at 10 % → 1,234.58;
    12,345.75 at 10 % → 1,234.58; 12,345.10 at 15 % → 1,851.76; 12,345.30 at 15 % →
    1,851.79. (b) Bill from Pedro Abogado, `B0100000075`, 2026-05-12: Consulting
    12,345.65 with "ISR 10 % fees". Odoo rounds the tax line half-up to 1,234.57, so the
    total is 11,111.08; paid 11,111.08 from Cash on 2026-05-20. 606 for 202605 → error
    on field 18: 1,234.57 above the limit 1,234.56. (c) The same bill with its ISR tax
    line set to 1,234.56 in draft (the total becomes 11,111.09, paid in full) → no
    finding on field 18.
27. **(R96, R98) Type 07 is limited on the total.** (a) Bill from Suplidor Uno,
    `B0100000080`, 2026-07-14: Consulting 6,000.00 and Paper 4,000.00, no ITBIS tax,
    "ISR 5 % State" on both lines (500.00), paid 9,500.00 from Bank on 2026-07-20. 606
    for 202607 → no finding, row
    `131000002|1|02|B0100000080||20260714|20260720|6000.00|4000.00|10000.00|0.00||||0.00||07|500.00|||||02`
    (500.00 would be over a limit on field 8, 300.00). (b) "ISR 6 % State" instead
    (600.00) → error on field 18: 600.00 above the limit 500.00 (5 % of field 10). (c)
    Bill `B0100000081`, same date: Paper 10,000.00 only, with "ISR 5 % State", paid → no
    finding (R98 does not apply to type 07).
28. **(R96, R99) Type 09.** (a) Bill from Pedro Abogado with fiscal number
    `B1100000090`, 2026-07-16: Paper 50,000.00 with "ISR 1 % cattle" (500.00), expense
    type set to `02` by hand, paid 49,500.00 from Cash the same day. 606 for 202607 → no
    finding, row
    `00100000004|2|02|B1100000090||20260716|20260716||50000.00|50000.00|0.00||||0.00||09|500.00|||||01`.
    Each of these changes, made alone, gives one error: (b) expense type `09` → error on
    field 3; (c) fiscal number `B0100000091` → error on field 4 (type 09 needs `B11` or
    `E41`); (d) supplier Suplidor Uno, fiscal number `B1100000092` → error on field 2
    (identification type 2 required), besides R12's warning; (e) ISR line 600.00 → error
    on field 18, limit 500.00 (1 % of field 9); (f) a Consulting line instead of Paper
    (field 9 zero) → error on field 18 (R98: type 09 only on goods).
29. **(R100, R101) Government e-CF.** (a) Bill from Pedro Abogado with fiscal number
    `E450000000001`, 2026-07-10: Consulting 1,000.00, no taxes, paid 1,000.00 from Cash
    on 2026-07-15. 606 for 202607 → no finding, row
    `00100000004|2|02|E450000000001||20260710|20260715|1000.00||1000.00|0.00||||0.00||07||||||01`.
    (b) The same with fiscal number `E450000000002`, dated 2026-06-10 and paid on
    2026-06-15 → 606 for 202606: error on field 17 (R100), field 17 left empty.
30. **(R96) The limit table.** The limit function, given a row with field 8 10,000.00,
    field 9 20,000.00 and field 10 30,000.00, returns these limits for periods `202606`
    / `202607`: types 01, 02, 03 → 1,000.00 / 1,500.00; 04 → 200.00 / 300.00; 05 →
    100.00 / 100.00; 06 → 1,000.00 / 1,000.00; 07 → 1,500.00 / 1,500.00; 08 → 500.00 /
    500.00; 09 → 200.00 / 200.00. Periods `201805` and `202601` give the first column;
    `202612` and `202701` give the second (R96, Q17).
31. **(R102, R103, R4) Own notes on a minor-expense document.** e-CF issuing on, set up
    as in `l10n_do_ecf`'s tests 41–50 (pre-certification ranges, fake DGII server
    accepting every document). Product "Toll" (service, expense type `02`); partner
    "Peaje Ficticio" without tax ID. Bill of type 43 dated 2026-08-05: "Toll" 4 × 100.00
    and "Toll" 1 × 150.00, both `tax_0_purch`, unpaid → `E430000000001`.
    1. Credit note from it, dated 2026-08-10, keeping only the 150.00 line →
       `E340000000001`, not reconciled. 606 for 202608 → exactly one row for these
       documents,
       `131000001|1|02|E430000000001||20260805||400.00||400.00|0.00||||0.00||||||||04`,
       and no row with `E340000000001`.
    2. Debit note on the bill, dated 2026-08-12, "Toll" 1 × 100.00 `tax_0_purch` →
       `E330000000001`. Generate again → the same row with fields 8 and 10 at 500.00;
       still no row for either note.
    3. Mark 202608 as sent. Credit note dated 2026-09-03 for the remaining 500.00 (code
       1. → `E340000000002`. 606 for 202609 → no row for any of the four documents and a
          warning naming `E340000000002`, `E430000000001` and the sent 606 of 202608.
          New version of 202608 → no row for `E430000000001`; the comparison lists it as
          removed.
    4. 609: bill of type 47 from Foreign Cloud Inc., dated 2026-08-03, "Cloud licence" 1
       × 50,000.00 with `ret_27_income_remittance`, paid in full (36,500.00) on
       2026-08-20 → `E470000000001`; credit note on it dated 2026-08-25, 1 × 10,000.00
       with the same tax → `E340000000001`. 609 for 202608 → one row for the bill, with
       field 10 `40000.00`, field 12 `40000.00` and field 13 `10800.00`; no row for the
       note, and field 11 `20260820`. The 606 of 202608 has no row for the note either.

## Integrations

- DGII "Formatos de Envío de Datos" and their Excel tools, Norma General 07-2018
  (Annexes A–D), 10-2018 and 05-2019:
  <https://dgii.gov.do/herramientas/formularios/formatoEnvioDatos/Paginas/default.aspx>,
  <https://dgii.gov.do/publicacionesOficiales/bibliotecaVirtual/contribuyentes/formatoEnvioDatos/Paginas/default.aspx>.
  Every document used is listed with its hash in
  `specs/_sources/l10n_do_dgii_formats.md`.
- DGII's Oficina Virtual: manual upload only (R78). No web service exists for these
  formats in the documents read.
- DGII's pre-validation program ("Herramienta de Pre-validación de Envío de Datos") is a
  Windows .NET program. `tools/dgii-prevalidator` runs it headless under Mono. It is the
  best available oracle for the files, and section O comes from it (Q10).

## Out of scope

- DGII's registry checks (inactive/blocked suppliers, unregistered taxpayers,
  unauthorised NCF, receiver mismatch): need DGII's RNC registry or services (Q8).
- Uploading to the OFV, "Declaraciones en cero", and the OFV consumer-summary form (the
  module shows the figures only).
- Issuing pre-electronic `B` series NCF from ranges (no such module in this suite; Q2).
- Receiving e-CF from suppliers (separate issue); this module only reads the fiscal
  number a received document carries.
- The government variant of 606 ("Formato606Gubernamental") and all other DGII formats
  (612, 613, 615, 616, 623, 629, 632, 641–651, IC1, ITBIS IT-1 and IR-17 returns).
- Rectification of periods before May 2018 (Norma 06-2014 format).
- Perception fields (R32) until DGII enables them.
- Gift certificates as a payment method in 607 (Q12).
- Writing DGII's Excel workbook; the TXT file is what the OFV accepts.

## Open questions

Each states the default this spec takes until the maintainer decides.

- **Q1. Module name.** Issue #2 proposes `l10n_do_reports_dgii`. This spec uses
  `l10n_do_dgii_formats`, after DGII's own term "formatos de envío de datos". Reason:
  the `l10n_<country>_reports` pattern may coincide with Enterprise localisation module
  names, which we cannot check without looking at Enterprise (forbidden), and naming.md
  rule 2 forbids equal names. Default: `l10n_do_dgii_formats`. As with Q23 of the e-CF
  spec, the implementation PR should add it to `docs/module-names.md` (this session may
  write only the spec files).
- **Q2. Where do pre-electronic NCF on sales come from?** This suite issues only e-NCF
  (`l10n_do_ecf`). Default: the user types the `B` NCF on the customer document (R14).
  If a module that issues `B` series from authorised ranges is planned, it should write
  this field. Is one planned?
- **Q3. Own buyer-issued e-CF (41, 43, 47) and received e-CF in 606.** DGII's 606
  instructions (February 2026) say e-CF received from electronic issuers are sent in
  606, and DGII's tool accepts `E31`–`E34`, `E41`–`E45`, `E47`. A DGII help answer of
  January 2024 says an electronic issuer sends 606 only for `B` NCF it receives.
  Default: report every NCF type the tool accepts, including `E` series (R4). A
  per-company switch to leave out `E` series could be added.
- **Q4. Content of a withholding row in a later period.** DGII says an NCF sent a second
  time because it was paid later keeps its original date; it does not say whether the
  invoiced amounts and ITBIS are repeated, or whether withholdings from an earlier
  period are repeated. Default (R38): amounts repeated as in the first report;
  withholdings only those of the new period.
- **Q5. Period by accounting date.** Default (R8): the month of the accounting date,
  with the invoice date as document date. Alternative: the month of the invoice date.
- **Q6. Consumer threshold measure.** Norma 10-2018 says consumer invoices "with a value
  of RD$250,000.00 or more". DGII's 607 tool compares the invoiced amount without taxes
  (field 8) when it exempts notes from identification. Default: field 8 (untaxed).
  Alternative: the total with taxes.
- **Q7. OFV consumer summary fields.** DGII's 607 instructions show a form at upload
  time ("total of consumer NCF issued, total invoiced, and the other information
  required") whose full field list is behind the OFV login. Default: R49's figures.
  Someone with an OFV account could list the fields.
- **Q8. DGII registry.** DGII publishes a downloadable RNC registry; checking suppliers'
  status against it would anticipate several DGII alerts. Default: out of scope;
  separate issue?
- **Q9. Row limits.** DGII's tools cap 606 at 10,000 rows, 607 at 65,000 and 608 at
  5,000; the 609 tool's cap was not checked and DGII does not say whether the OFV
  accepts larger files or several files per period. Default: R56 refuses more rows (609:
  10,000).
- **Q10. Oracle for the files.** DGII's pre-validation program is the closest thing to a
  conformance test. It is a Windows .NET program, and the maintainer now runs it
  headless under Mono with `tools/dgii-prevalidator`; section O comes from those runs.
  Default: tests compare against the exact rows in the acceptance tests, built from
  DGII's macro logic. Request: the files of AT-1, 2, 11, 13, 16, 17 and 22–29 are run
  through `tools/dgii-prevalidator`, with the results recorded in the implementation PR.
- **Q11. ISR withholding-type presets.** Only `ret_15_income_rent` → `01` and
  `ret_15_income_person` → `02` are preset; the others (`ret_10_income_dividend`,
  `ret_3_income_person`, `ret_2_income_transfer`, `ret_3_income_article_70`) need a
  Dominican tax adviser's mapping to DGII's codes `03`–`09`. Default: empty, so a row
  using them errors until the user sets the type. DGII's answers of July 2026 (sources
  §8) say that ISR withheld on technical services by individuals rose from 2 % to 3 %.
  That matches type 04's limits (R96) and suggests `ret_3_income_person` → `04` from
  `202607`, but this spec does not preset it without an adviser.
- **Q12. Gift certificates in 607.** Norma General 03-08 treatment is out of scope for
  e-CF too (`l10n_do_ecf` Q22). Default: the column stays empty.
- **Q13. Field names from `l10n_do_ecf`.** This spec relies on that module's e-NCF
  field, modified-NCF reference, income type and tax attributes (its R11, R16, R77,
  Data). If `l10n_do_ecf` is not implemented when this module is, the implementer should
  ask on the issue rather than guess names.
- **Q14. DGII's 607 tool and 13-character NCF.** The 607 workbook (version 2023.1.1)
  rejects e-NCF. If DGII later accepts e-NCF in 607 for partial electronic issuers, R5
  changes. Default: R5 as written.
- **Q15. Excel workbook redistribution.** DGII's workbooks and PDFs state "Todos los
  Derechos Reservados DGII" / "Herramienta de Distribución Gratuita". This spec takes
  only facts (field order, codes, patterns) from them, and nothing from them is shipped.
  Confirm this is acceptable.
- **Q16–Q22: settled by measurement (2026-11-30)** with DGII's pre-validator, 47 cases
  at periods `202606` and `202607` (PR #38 comment 7269108491):
  - Q16: type 04 from `202607` is 3 % (3.01 % rejected).
  - Q17: still open; the tool hangs on periods after `202611`, so the `202607` rates
    apply until it can be measured.
  - Q18: R100 does not apply to unpaid rows (accepted), but withheld ITBIS needs field 7
    (R39).
  - Q19: own-number rows with identification type 2 are accepted; the warning stands.
  - Q20: R101 is measured.
  - Q21: R97's assumed bases give exactly DGII's results.
  - Q22: legacy NCF type 11 is rejected.
- **Q23. Netting own notes (R102).** DGII's CA5299 says what to do with the company's
  own notes on its self-issued e-CF, but not which notes count when a period is
  generated. Default: every note posted, and not rejected or annulled, at generation
  time, whatever its date, since DGII asks for a rectified 606 rather than for the note
  in a later period. Debit notes add, although CA5299 speaks only of credit notes, and
  the same rule applies to 609 and to notes on older-series 11, 13 and 17 documents (our
  design). Alternatives: count only notes dated up to the end of the report's period;
  leave debit notes out. Mirrors `l10n_do_ecf` Q36.

## Appendix A. Field reference

Sources: Norma General 07-2018 Annexes A–D (types and lengths) and the macros of DGII's
tools (exact output). "Tool" means DGII's Excel tool for that format. Type `N` numeric,
`A` alphanumeric; length is DGII's maximum.

### A.1 606 (Formato de Envío de Compras de Bienes y Servicios)

Header: `606|<RNC>|<AAAAMM>|<rows>`.

| #   | DGII field                                 | Type, length | Source in Odoo (requirement)                | Empty allowed |
| --- | ------------------------------------------ | ------------ | ------------------------------------------- | ------------- |
| 1   | RNC o Cédula                               | A 11         | supplier, or own for types 13/17 (R11, R12) | no            |
| 2   | Tipo Id                                    | N 1          | `1` RNC (9 digits), `2` cédula (11)         | no            |
| 3   | Tipo Bienes y Servicios Comprados          | N 2          | expense type `01`–`11` (R22–R24)            | no            |
| 4   | NCF                                        | A 11/13/19   | reported NCF (R21)                          | no            |
| 5   | NCF o Documento Modificado                 | A 19         | reported modified NCF; notes only (R18)     | yes           |
| 6   | Fecha Comprobante                          | N 8          | invoice date (R8)                           | no            |
| 7   | Fecha Pago                                 | N 8          | R38                                         | yes           |
| 8   | Monto Facturado en Servicios               | N 12         | R27                                         | yes           |
| 9   | Monto Facturado en Bienes                  | N 12         | R27                                         | yes           |
| 10  | Total Monto Facturado                      | N 12         | 8 + 9; always written                       | no            |
| 11  | ITBIS Facturado                            | N 12         | category `itbis` (R28); always written      | no            |
| 12  | ITBIS Retenido                             | N 12         | category `itbis_withholding`, R37–R38       | yes           |
| 13  | ITBIS sujeto a Proporcionalidad (Art. 349) | N 12         | R30                                         | yes           |
| 14  | ITBIS llevado al Costo                     | N 12         | R30                                         | yes           |
| 15  | ITBIS por Adelantar                        | N 12         | 11 − 14; always written                     | no            |
| 16  | ITBIS percibido en compras                 | N 12         | always empty (R32)                          | yes           |
| 17  | Tipo de Retención en ISR                   | N 2          | `01`–`09` when 18 is non-empty (R31); R101  | yes           |
| 18  | Monto Retención Renta                      | N 12         | category `isr_withholding`, R37–R38, R96    | yes           |
| 19  | ISR Percibido en compras                   | N 12         | always empty (R32)                          | yes           |
| 20  | Impuesto Selectivo al Consumo              | N 12         | category `isc`                              | yes           |
| 21  | Otros Impuestos/Tasas                      | N 12         | category `other`                            | yes           |
| 22  | Monto Propina Legal                        | N 12         | category `legal_tip`                        | yes           |
| 23  | Forma de Pago                              | N 2          | `01`–`07` (R42)                             | no            |

Tool behaviour relied on: header has four fields for periods from 201501; expense type,
ISR type and payment method are the first two characters of the selected list entry
(`01`…); `Total Monto Facturado` and `ITBIS por Adelantar` are computed; identification
type is set from the length (more than 9 characters → cédula); at most 10,000 rows;
duplicate = same NCF and same identification.

### A.2 607 (Formato de Envío de Ventas de Bienes y Servicios)

Header: `607|<RNC>|<AAAAMM>|<rows>`.

| #   | DGII field                           | Type, length | Source in Odoo (requirement)           | Empty allowed    |
| --- | ------------------------------------ | ------------ | -------------------------------------- | ---------------- |
| 1   | RNC, Cédula o Pasaporte              | A 11         | customer (R13)                         | only notes of R6 |
| 2   | Tipo Identificación                  | N 1          | `1`, `2`, `3` (R13)                    | only notes of R6 |
| 3   | Número Comprobante Fiscal            | A 11/19      | reported NCF, pre-electronic only (R5) | no               |
| 4   | Número Comprobante Fiscal Modificado | A 19         | notes only (R18)                       | yes              |
| 5   | Tipo de Ingreso                      | 1 digit      | income type 1–6 (R25)                  | no               |
| 6   | Fecha Comprobante                    | N 8          | invoice date                           | no               |
| 7   | Fecha de Retención                   | N 8          | R38                                    | yes              |
| 8   | Monto Facturado                      | N 12         | R27; always written; must be ≥ field 9 | no               |
| 9   | ITBIS Facturado                      | N 12         | category `itbis`; always written       | no               |
| 10  | ITBIS Retenido por Terceros          | N 12         | category `itbis_withholding`, R37–R38  | yes              |
| 11  | ITBIS Percibido                      | N 12         | always empty                           | yes              |
| 12  | Retención Renta por Terceros         | N 12         | category `isr_withholding`, R37–R38    | yes              |
| 13  | ISR Percibido                        | N 12         | always empty                           | yes              |
| 14  | Impuesto Selectivo al Consumo        | N 12         | category `isc`                         | yes              |
| 15  | Otros Impuestos/Tasas                | N 12         | category `other`                       | yes              |
| 16  | Monto Propina Legal                  | N 12         | category `legal_tip`                   | yes              |
| 17  | Efectivo                             | N 12         | R43 cash                               | yes              |
| 18  | Cheque/Transferencia/Depósito        | N 12         | R43                                    | yes              |
| 19  | Tarjeta Débito/Crédito               | N 12         | R43                                    | yes              |
| 20  | Venta a Crédito                      | N 12         | R43                                    | yes              |
| 21  | Bonos o Certificados de Regalo       | N 12         | always empty (R44)                     | yes              |
| 22  | Permuta                              | N 12         | R43                                    | yes              |
| 23  | Otras Formas de Ventas               | N 12         | R43                                    | yes              |

Fields 17–23 include taxes and add up to the invoice total; at least one is non-zero
except on type-04 notes. At most 65,000 rows. The tool's NCF check: length 11 or 19,
pattern of Appendix B.3 (607 column).

### A.3 608 (Formato de Envío de Comprobantes Anulados)

Header: `608|<RNC>|<AAAAMM>|<rows>` (Norma: row count N 6).

| #   | DGII field                | Type, length | Source                |
| --- | ------------------------- | ------------ | --------------------- |
| 1   | Número Comprobante Fiscal | A 11/19      | fiscal number (R82)   |
| 2   | Fecha Comprobante         | N 8          | void date (R81)       |
| 3   | Tipo Anulación            | N 2          | void reason `01`–`10` |

### A.4 609 (Formato de Envío de Pagos por Servicios al Exterior)

Header: `609|<RNC>|<AAAAMM>|<rows>`.

| #   | DGII field                     | Type, length | Source (R85)                               |
| --- | ------------------------------ | ------------ | ------------------------------------------ |
| 1   | Razón Social                   | A 50         | partner name                               |
| 2   | Tipo Id Tributaria             | A 1          | `1` individual, `2` company                |
| 3   | Id Tributaria                  | A 50         | partner `vat`                              |
| 4   | País Destino                   | A 3          | ISO 3166-1 numeric (R86)                   |
| 5   | Tipo Servicio Adquirido        | A 2          | `1`–`8`, one digit (R87)                   |
| 6   | Detalle del Servicio Adquirido | A 2          | `11`–`84` (R87)                            |
| 7   | Parte Relacionada              | A 1          | `0` no, `1` yes (R88)                      |
| 8   | Número de Documento            | A 30         | bill `ref`, else `name`                    |
| 9   | Fecha Documento                | N 8          | invoice date                               |
| 10  | Monto Facturado                | N 12         | R27; always written                        |
| 11  | Fecha Retención ISR            | N 8          | R38                                        |
| 12  | Renta Presunta                 | N 12         | ISR withholding base (R85); always written |
| 13  | ISR Retenido                   | N 12         | R37–R38; always written                    |

The 609 tool writes the service type and detail as the numbers of its list, the country
as the 3-digit text of its list, tax-ID type `1` for "Persona Física" else `2`, and
related party `1` for "Sí" else `0`.

## Appendix B. Code lists and patterns

### B.1 NCF types (pre-electronic and legacy)

| Type | Meaning                                                                                                                    | Source                                         |
| ---- | -------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| 01   | Tax-credit invoice                                                                                                         | tool comments                                  |
| 02   | Consumer invoice                                                                                                           | tool comments; Norma 05-2019                   |
| 03   | Debit note                                                                                                                 | tool comments                                  |
| 04   | Credit note                                                                                                                | tool comments                                  |
| 11   | Purchase from non-registered person (formerly informal supplier)                                                           | tool comments; Norma 05-2019 Art. 7            |
| 12   | Single-income record (Registro Único de Ingresos)                                                                          | tool comments; Norma 05-2019 Art. 5            |
| 13   | Minor expenses                                                                                                             | tool comments; Norma 05-2019 Art. 8            |
| 14   | Special tax regimes                                                                                                        | tool comments; Norma 05-2019 Art. 3            |
| 15   | Government                                                                                                                 | tool comments; Norma 05-2019 Art. 4            |
| 16   | Accepted by the 607 tool; exports (Norma 05-2019 Art. 10 creates the export type; the number 16 is inferred from the tool) | 607 tool pattern                               |
| 17   | Payments abroad                                                                                                            | 606 instructions ("B17"); Norma 05-2019 Art. 9 |

e-NCF types (`E31`…`E47`) are those of spec `l10n_do_ecf` Appendix A.4; their
equivalents for R12/R40/R84 are 41 ≙ 11, 43 ≙ 13, 47 ≙ 17.

### B.2 NCF types accepted per format

| Format | Series `B` (11)                        | Legacy `A`/`P`/`Q` (19), type at chars 10–11 | e-NCF `E` (13)                                                                                            |
| ------ | -------------------------------------- | -------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| 606    | 01, 02, 03, 04, 11, 12, 13, 14, 15, 17 | 01–04, 11–15                                 | 31, 32, 33, 34, 41, 43, 44, 45, 47 (tool pattern also lets 42 pass; 42 is not a DGII type and is refused) |
| 607    | 01, 02, 03, 04, 11, 12, 13, 14, 15, 16 | 01–04, 11–15                                 | none (R5)                                                                                                 |
| 608    | any of B.1                             | any of B.1                                   | none (R83)                                                                                                |
| 609    | selects 17 (R84)                       | —                                            | selects 47 (R84)                                                                                          |

### B.3 Patterns (anchored, upper case after R15)

- 606:
  `^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-5]|17)\d{8}|E(?:3[1-4]|4[1345]|47)\d{10})$`
- 607: `^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-6])\d{8})$`
- 608: `^(?:[AP]\d{17}|B\d{10})$` with the type in B.1.
- Field validation (R15), union: `^(?:[APQ]\d{18}|B\d{10}|E\d{12})$`, with the type in
  B.1 or in `l10n_do_ecf` Appendix A.4.

DGII's tools match case-insensitively and without anchors; anchoring and upper case are
our design (DGII asks for the initial letter in upper case).

### B.4 606 expense types (`Tipo Bienes y Servicios Comprados`)

| Code | Our label                                         | Covers (Norma 07-2018 Annex A, in our words)                                      |
| ---- | ------------------------------------------------- | --------------------------------------------------------------------------------- |
| 01   | Personnel expenses                                | payments to third parties for employee benefits that are not cash pay             |
| 02   | Work, supplies and services                       | professional fees, security, courier, transport, telecom, power, fuel, stationery |
| 03   | Leases                                            | rent of premises, machinery, storage                                              |
| 04   | Fixed-asset expenses                              | repair and maintenance of fixed assets                                            |
| 05   | Representation expenses                           | public relations, advertising, travel, lodging, donations, client attentions      |
| 06   | Other allowed deductions                          | insurance other than staff insurance, business memberships                        |
| 07   | Financial expenses                                | bank fees, interest to local banks, cheque/transfer tax                           |
| 08   | Extraordinary expenses                            | items outside the usual business, e.g. damages paid                               |
| 09   | Purchases and costs forming part of cost of sales | local purchases incorporated into goods sold                                      |
| 10   | Asset acquisitions                                | purchases of fixed assets                                                         |
| 11   | Insurance expenses                                | insurance premiums of any kind except social security                             |

### B.5 607 income types (`Tipo de Ingreso`, written as one digit)

1 operating (non-financial) income · 2 financial income · 3 extraordinary income · 4
lease income · 5 sale of depreciable assets · 6 other income. Same codes as
`l10n_do_ecf`'s `TipoIngresos` `01`–`06`.

### B.6 606 ISR withholding types (`Tipo de Retención en ISR`)

`01` rent · `02` fees for services · `03` other income · `04` other income (presumed) ·
`05` interest paid to resident companies · `06` interest paid to resident individuals ·
`07` withholding by suppliers of the State · `08` telephone games · `09` beef-cattle
subsector withholding (code 09 is in DGII's current tool and instructions, not in Norma
07-2018's table).

### B.7 606 payment methods (`Forma de Pago`)

`01` cash · `02` cheque/transfer/deposit · `03` credit/debit card · `04` purchase on
credit · `05` barter · `06` credit notes · `07` mixed.

### B.8 608 void reasons (`Tipo Anulación`)

`01` damaged pre-printed invoice · `02` printing errors (pre-printed invoice) · `03`
defective printing · `04` correction of information · `05` change of products · `06`
return of products · `07` omission of products · `08` NCF sequence errors · `09`
cessation of operations · `10` loss or theft of invoice books.

### B.9 609 service types and details

| Type | Service                         | Details                                                                                                                                                            |
| ---- | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1    | Personnel expenses              | 11 salaries and wages · 12 other personnel expenses                                                                                                                |
| 2    | Work, supplies and services     | 21 professional fees (companies) · 22 professional fees (individuals) · 23 security, courier, transport and other services (individuals) · 24 the same (companies) |
| 3    | Leases                          | 31 real estate (individuals) · 32 real estate (companies) · 33 other leases                                                                                        |
| 4    | Fixed-asset expenses            | 41 repair · 42 maintenance                                                                                                                                         |
| 5    | Representation expenses         | 51 public relations · 52 advertising · 53 promotions · 54 other representation expenses                                                                            |
| 6    | Financial expenses              | 61 loans from banks · 62 loans from finance companies · 63 loans from individuals · 64 loans from international bodies · 65 other financial expenses               |
| 7    | Insurance expenses              | 71 insurance                                                                                                                                                       |
| 8    | Royalties and other intangibles | 81 assignment/use of trademarks · 82 know-how transfer · 83 assignment/use of patents · 84 other royalties                                                         |

## Appendix C. Presets for Community `l10n_do` taxes

By tax template id (`addons/l10n_do/data/template/account.tax-do.csv`). Group taxes
(`tax_group_*`, `amount_type` group) get no category: only their children produce tax
lines.

| Template ids                                                                                                                                                                                      | Category            | Other                     |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------- | ------------------------- |
| `tax_0_sale`, `tax_0_purch`, `tax_18_sale`, `tax_18_purch`, `tax_16_purch`, `tax_9_purch`, `tax_8_purch`, `tax_18_purch_serv`, `tax_18_importation`, `tax_18_of_10`, `tax_18_10_total_mount`      | `itbis`             | treatment deductible      |
| `tax_18_property_cost`, `tax_18_serv_cost`                                                                                                                                                        | `itbis`             | treatment carried to cost |
| `tax_tip_sale`, `tax_tip_purch`                                                                                                                                                                   | `legal_tip`         |                           |
| `tax_10_telco`                                                                                                                                                                                    | `isc`               |                           |
| `tax_2_telco`, `tax_0015_bank`                                                                                                                                                                    | `other`             |                           |
| `ret_100_tax_security`, `ret_100_tax_nonprofit`, `ret_100_tax_person`, `ret_30_tax_moral`, `ret_30_tax_freelance`, `ret_75_tax_nonformal`, `ret_100_tax_nonformal`                                | `itbis_withholding` |                           |
| `ret_15_income_rent`                                                                                                                                                                              | `isr_withholding`   | ISR type `01`             |
| `ret_15_income_person`                                                                                                                                                                            | `isr_withholding`   | ISR type `02`             |
| `ret_10_income_dividend`, `ret_3_income_person`, `ret_2_income_transfer`, `ret_3_income_article_70`, `ret_27_income_remittance`, `ret_15_income_foreign_royalties_technology`, `ret_5_income_gov` | `isr_withholding`   | no ISR type (Q11)         |

The two 15 % presets stay as they are: `ret_15_income_rent` → `01` and
`ret_15_income_person` → `02`. 15 % is the rate for those types in reports of period
`202607` or later (R96; Ley 30-26, Art. 17). On a report of period `202606` or earlier,
a row that withholds 15 % with either of them is above the 10 % limit and has an error
(R96, AT-22). Community ships no 10 % tax for those concepts. A user who still has to
file or correct such periods creates one and gives it the ISR type (our design; nothing
is shipped for it).

## Appendix D. 609 country codes

DGII's 609 list holds these 245 numeric codes (one, 724, appears twice in the list):

```
004 008 010 012 016 020 024 028 031 032 036 040 044 048 050 051 052 056 060 064 068 070
072 074 076 084 086 090 092 096 100 104 108 112 116 120 124 132 136 140 144 148 152 156
158 162 166 170 174 175 178 180 184 188 191 192 196 203 204 208 212 218 222 226 231 232
233 234 238 239 242 246 248 250 254 258 260 262 266 268 270 275 276 288 292 296 300 304
308 312 316 320 324 328 332 334 336 340 344 348 352 356 360 364 368 372 376 380 384 388
392 398 400 404 408 410 414 417 418 422 426 428 430 434 438 440 442 446 450 454 458 462
466 470 474 478 480 484 492 496 498 499 500 504 508 512 516 520 524 528 530 533 534 540
548 554 558 562 566 570 574 578 580 581 583 584 585 586 591 598 600 604 608 612 616 620
624 626 630 634 638 642 643 646 652 654 659 660 662 666 670 674 678 682 686 688 690 694
702 703 704 705 706 710 716 724 732 736 740 744 748 752 756 760 762 764 768 772 776 780
784 788 792 795 796 798 800 804 807 818 826 831 832 833 834 840 850 854 858 860 862 876
882 887 894
```

Overrides to R86's Babel rule (checked against Babel 2.9.1 CLDR data in the CI image and
DGII's list): `DE` → `276`, `ET` → `231`, `FR` → `250`, `SD` → `736` (DGII's list uses
736), `YE` → `887`; `BQ`, `CW` → `530` (DGII lists only the former Netherlands
Antilles). With these, every alpha-2 code of Odoo's country list maps to one code of the
list above, except `DO` (domestic), `MF`, `SS`, `XI`, `XK`, which have none (R86 error).
