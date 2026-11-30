---
module: l10n_do_bank_payment_file
status: ready
spec_session: 89095f7a-3aa9-48e6-9558-a271944425cc
date: 2026-11-30
---

# Dominican bank payment files for OCA payment orders (survey P8)

## Purpose

Dominican companies pay most suppliers by bank transfer. Each bank's business portal
lets the treasurer upload one text file for a whole pay run instead of typing each
transfer. OCA's `account_payment_batch_oca` already turns open vendor bills into a
payment order, groups them into payments and posts and reconciles them once the bank has
the file. It does not know any Dominican bank's file layout.

This module adds two things. First, a **directory of Dominican banks** with the codes
their transfers need: the ACH routing number and the instant-payment (LBTR) code.
Second, a **payment file format for each bank that publishes its layout**. On 2026-11-30
only one bank does: **Banesco Banco Múltiple (Banesco RD)**. Section 0 records what each
main bank publishes. Banks without a public layout go to the maintainer as questions
(Q1, Q2), and the module is built so that their formats can be added later without
changing what exists.

Users: the company's treasurer or accountant, who prepares a supplier pay run, downloads
the file and uploads it to the bank's portal. The implementation needs no bank account,
portal or network access.

Requirements are R1…R54. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. Spanish names in `code` style are the bank's names for
fields and codes. They are kept so that users can match them with the bank's guide.

### Terms used in this spec

| Term                  | Meaning                                                                                                                                                                       |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Payment order         | OCA's `account.payment.order` (outbound), with its payment lines, lots and payments, as in `account_payment_batch_oca` 19.0.2.2.0.                                            |
| Lot                   | OCA's `account.payment.lot`: the payments of one order that share an execution date and a currency.                                                                           |
| Payment               | An `account.payment` created by confirming the order. With line grouping on (OCA's default), one payment pays every bill of one supplier with the same bank account and date. |
| Banesco               | Banesco Banco Múltiple, S.A., Dominican Republic. Not Banesco in other countries.                                                                                             |
| Banesco file          | The text file described in Appendix B, which Banesco's portal (`BanescOnline Business`) accepts through its "load a batch from a file" option.                                |
| ACH                   | The Dominican interbank transfer network that Banesco's guide calls `Red ACH`. Transfers settle in batches.                                                                   |
| LBTR, instant payment | The central bank's real-time transfer system, which Banesco's guide calls `Pagos al instante (LBTR)`.                                                                         |
| Routing number        | A bank's ACH code: 9 digits, the last of which is a check digit (Banesco: `Ruta y tránsito; dígito de chequeo`).                                                              |
| LBTR code             | The 12-character code that Banesco's current list gives each institution for instant payments (R8).                                                                           |
| Bank directory        | The table of Dominican institutions in Appendix A, which the module loads into `res.bank`.                                                                                    |
| Debit account         | The company's Banesco account that the file debits: the bank account of the payment order's journal.                                                                          |
| Normalised text       | Text after R42.                                                                                                                                                               |

## 0. What is public: survey of the main Dominican banks (2026-11-30)

The issue asks to measure what is public before writing a format. For each bank we
searched the bank's own site and a general web search, and we read every bank page or
document listed below (sources §2–§4). "Public layout" means a document from the bank,
reachable without logging in, that gives the field order, lengths and codes of its
supplier-payment upload file.

| Bank                                                                                                   | Public layout? | What the bank publishes                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------ | -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Banesco**                                                                                            | **Yes**        | A guide to the payroll and supplier file (October 2026 edition, and the 2023 edition, which its page offers for automating the file from a payroll system or ERP), with record layouts, codes, rules, two example files, the ACH routing list and the LBTR code list; an Excel entry template; and a superseded 2019 layout. |
| Banco Popular Dominicano                                                                               | No             | Product pages say Internet Banking Empresarial pays suppliers and payroll to Popular and ACH accounts. The site answered every automated request with a bot-protection page (HTTP 403), so we stopped there (sources §3.1). Web search found no layout on the bank's domain.                                                 |
| Banco de Reservas (Banreservas)                                                                        | No             | Product pages say TuBanco Empresas has bulk upload for payroll and ACH transfers, and that payroll customers fill in an Excel sheet. Some pages answered 403 (bot protection) and we stopped there. No layout found.                                                                                                         |
| Banco BHD                                                                                              | No             | Product pages: payroll in batches through Internet Banking Empresarial; "Multipagos Empresarial" exchanges PGP-encrypted files host-to-host through a shared folder, for ACH, payroll, LBTR and supplier payments. No layout.                                                                                                |
| Scotiabank (República Dominicana)                                                                      | No             | Step-by-step manuals for ScotiaConnect: the upload takes a `.TXT` file that the bank's own Excel produces, and the portal reports the line of any error. The Excel and the layout are not public.                                                                                                                            |
| Banco Santa Cruz                                                                                       | No             | Payroll product page only.                                                                                                                                                                                                                                                                                                   |
| Banco Caribe                                                                                           | No             | Site answered 403; stopped.                                                                                                                                                                                                                                                                                                  |
| BDI, Promerica, Vimenca, López de Haro, APAP, Asociación Cibao, LAFISE (RD), Ademi, Qik, Citibank (RD) | No             | Web searches restricted to each bank's domain found contracts, fee schedules and product pages, but no upload layout.                                                                                                                                                                                                        |

Consequences for this spec:

- Banesco is the only bank whose format can be built now (sections D–G).
- Every other bank is a question for the maintainer (Q1), with the default that it has
  no file format and its payments stay manual. The bank directory (section B) covers all
  of them anyway, because a Banesco file pays into any of them through ACH or LBTR.
- Banesco's ACH and LBTR lists are a public, dated list of routing numbers and LBTR
  codes for the whole Dominican system. Appendix A is built from it.

## Behaviour

### A. Module, dependencies and licence

- **R1.** The module is `l10n_do_bank_payment_file`, version `19.0.1.0.0`, author
  `open-erp-suite contributors`, `development_status` `Beta`. It depends on
  `account_payment_batch_oca` (OCA bank-payment-alternative, pinned at 19.0.2.2.0.3 by
  the survey) and nothing else outside Community.
- **R2.** Its licence is **AGPL-3**: it depends on an AGPL-3 module, and OCA's licence
  check (`manifestoo check-licenses`, run in CI) refuses an LGPL-3 module that depends
  on an AGPL-3 one. This follows the maintainer's decision for `voip_oca_crm` (commit
  b9a475f) and departs from AGENTS.md rule 14's `LGPL-3` for that reason (Q11). It
  copies no OCA code; it extends OCA's models by inheritance.
- **R3.** The module adds its name and one-line purpose to `docs/module-names.md`
  (`standards/naming.md` rule 5).
- **R4.** The module changes nothing for payment orders whose payment method is not one
  of its own (R17). OCA's existing tests keep passing with the module installed.

### B. Bank directory

- **R5.** `res.bank` gets two fields (our design for the names):
  - **ACH routing number**: 9 digits, or empty;
  - **LBTR code**: up to 12 characters (`A–Z`, `0–9`), or empty.
- **R6.** _Routing number check (our design):_ a non-empty routing number must be
  exactly 9 digits and pass the weighted check where the digits d1…d9 give
  `3·(d1+d4+d7) + 7·(d2+d5+d8) + (d3+d6+d9) ≡ 0 (mod 10)`. Saving anything else fails
  with a message that names the bank and the value. Basis: Banesco's list says the last
  digit is a check digit without naming the method; all 27 routing numbers Banesco
  published in 2026 pass this check (the 26 of Appendix A and Banco Múltiple Activo's
  `253113210` from the April 2026 template), and it is the method of US ABA routing
  numbers, which have the same 9-digit shape.
- **R7.** _LBTR code check:_ a non-empty LBTR code must be 1–12 characters from `A–Z`
  and `0–9`; it is stored in upper case. No other check, because the published list
  contains codes that are not valid BICs (Appendix A, note 3).
- **R8.** _Directory data:_ installing or upgrading the module loads the 48 institutions
  of Appendix A, each with its name, country Dominican Republic, BIC, routing number and
  LBTR code as listed there. The data is taken from Banesco's October 2026 guide, the
  newest list (sources §2.1).
- **R9.** _No duplicates (our design):_ when loading an Appendix A row whose BIC is not
  empty, the module looks for an existing `res.bank` whose BIC's first 8 characters
  equal the row's BIC's first 8 characters (case-insensitive) and whose country is the
  Dominican Republic or empty. If it finds one, it fills that bank's empty routing
  number and LBTR code (and its empty country) from the row and creates nothing. It
  never overwrites a value the user has set, and it gives the matched bank the row's XML
  id, so that later upgrades find it. Rows with no BIC, and rows with no match, create a
  new bank. A bank that already has the row's XML id is treated the same way: empty
  fields are filled, set values are kept. Loading twice creates nothing the second time.
- **R10.** _Banesco identification:_ a bank is "Banesco" when its routing number is
  `111023280` or its BIC starts with `BANSDOSD`. These two values are constants of the
  module.
- **R11.** The bank form shows the two new fields below the BIC. The bank list can be
  searched by routing number and LBTR code.

### C. Supplier bank accounts

- **R12.** `res.partner.bank` gets a field **Dominican account type** (our design for
  the name), with the values _savings_ and _current_ (Banesco codes `S` and `C`). It is
  empty by default; no value is guessed.
- **R13.** The partner bank account form shows the field when the account's bank is in
  the Dominican Republic or the account's company is a Dominican company. The bank
  account list shows it as an optional column.
- **R14.** Banesco also accepts loan (`L`) and credit-card (`R`) destinations. This
  module does not offer them (our design: a supplier pay run pays accounts, and storing
  card numbers is out of place in partner bank accounts). See Out of scope and Q12.
- **R15.** The module adds no constraint to existing bank accounts. Missing data is
  reported only when an account is used in a Banesco payment order (section E).

### D. Payment method and settings

- **R16.** The module creates one outbound payment method, **Banesco (RD) payment file**
  (our wording), code `l10n_do_banesco`, with "payment orders" and "bank account
  required" on. Its payment method information is mode `multi`, journal type `bank`, so
  that a company can add it to any bank journal.
- **R17.** "This module's methods" in this spec means `l10n_do_banesco` and any method a
  later version adds for another bank. Each format answers OCA's `generate_payment_file`
  only for its own method code and calls the parent otherwise.
- **R18.** The code `l10n_do_banesco` is added to Community's list of payment method
  codes that use a partner bank account, so that a payment with this method shows its
  recipient bank account.
- **R19.** A payment method line with this method has two more settings (our design):
  - **File transaction type**: _supplier payment_ (`PP`, default) or _payroll_ (`PN`);
  - **Default interbank channel**: _ACH_ (default) or _instant payment (LBTR)_.

  A new payment method line with this method gets _fixed date_ as its default execution
  date type, because a Banesco file has one execution date (R25).

- **R20.** A payment order whose method is `l10n_do_banesco` has an **Interbank
  channel** field, _ACH_ or _instant payment (LBTR)_, taken from the method line when
  the method is chosen. It can be changed while the order is draft or confirmed, and is
  read-only afterwards. It is shown on the order form only for this method.

### E. Checks

Checks run when the order is **confirmed** (OCA's draft → open step) and again when the
**file is generated**, because data can change in between. Each run collects every
problem of the order and shows them in one error, one line per problem, each naming the
payment line or payment, the partner and the problem (our design; OCA collects
payment-line errors the same way). When a check fails, confirmation creates no payments
and generation creates no file; the order keeps its state.

- **R21.** _Debit account:_ the order's journal has a bank account, its bank is Banesco
  (R10), and its number (Community's sanitised account number) is 1–12 digits.
- **R22.** _Currency:_ every payment line's currency is DOP or USD.
- **R23.** _USD (our design, Q8):_ in a USD order every beneficiary account must be at
  Banesco. Banesco lists all its ACH routes with currency DOP and gives no currency for
  LBTR.
- **R24.** _Beneficiary bank account_ (each payment line):
  1. it has a bank (`bank_id`);
  2. its sanitised number is 1–20 digits;
  3. its Dominican account type is set (R12);
  4. if the account has a currency, it is the payment line's currency;
  5. if its bank is not Banesco and the order's channel is ACH, the bank has a routing
     number; if the channel is LBTR, the bank has an LBTR code.

  OCA's own checks (account present, belongs to the partner, trusted for sending money,
  not the debit account) still apply.

- **R25.** _One execution date and currency:_ all payment lines, after OCA has set their
  payment dates at confirmation, have the same date and the same currency, so that the
  order has exactly one lot. Otherwise the error lists the dates and currencies found
  and says to use a fixed execution date or to split the order.
- **R26.** _Beneficiary identification:_ the payment line's partner's commercial entity
  has a tax ID (`vat`) that gives 1–15 characters after R43. Basis: Banesco's guide
  marks only email, phone and description as optional, so the identification is
  required.
- **R27.** _Beneficiary name:_ the normalised name (R42) of the bank account's holder
  (`acc_holder_name`, which Community fills from the partner) is not empty.
- **R28.** _Amounts:_ at file generation, every payment amount and the total are at most
  9,999,999,999.99 (12 digits with 2 implied decimals), and every payment amount is
  greater than zero (OCA already refuses null or negative payments at confirmation).
- **R29.** _Count:_ the number of payments is at most 999,999,999.
- **R30.** The checks of R21–R29 apply only to orders whose method is `l10n_do_banesco`.

### F. The Banesco file

Appendix B gives the layout in full; this section states the rules. A worked example is
in Appendix C and in acceptance tests 9–12.

- **R31.** _Generation:_ "Generate file" on a confirmed Banesco order produces one text
  file and attaches it as OCA does. The file name is OCA's (order reference with `/`
  replaced by `-`) with extension `txt`.
- **R32.** _Records:_ the file has one **header** record (`C`) followed by one
  **detail** record (`D`) per payment of the order's lot, in the order of OCA's payment
  sequence within the lot. There is no trailer record (the 2019 layout had one; the 2023
  and 2026 guides do not).
- **R33.** _Fixed width:_ every header is exactly 79 characters and every detail exactly
  188 characters, with every field present and padded, including empty optional fields
  at the end (our design; Banesco's guide gives fixed positions up to 188).
- **R34.** _Line ends and character set (our design, Q9):_ every record, including the
  last, ends with CR LF. The file contains only the characters listed in R42 and R44–R46
  plus CR and LF, so it is plain ASCII.
- **R35.** _Alignment and padding:_ text fields and the account, bank-code and
  identification fields are left-aligned and padded on the right with spaces. Amount and
  count fields are right-aligned and padded on the left with zeros. (Banesco's rules 4
  and 5 and legend 4; the example files show the account, bank code and identification
  left-aligned with spaces.)
- **R36.** _Header fields_ (positions in Appendix B.1):
  1. record type `C`;
  2. debit description: the order's description, or its reference if it has none,
     normalised (R42) and cut to 30;
  3. transaction code: `PP` or `PN` from the method line (R19);
  4. debit account: the debit account number (R21), digits only, left-aligned in 12 (our
     design for accounts shorter than 12, Q5);
  5. execution date: the lot date as `DD/MM/YYYY` (Q4);
  6. currency: `DOP` or `USD`, the lot currency;
  7. total: the sum of the detail amounts, in cents, 12 digits;
  8. count: the number of detail records, 9 digits.
- **R37.** _Detail fields_ (positions in Appendix B.2), for each payment:
  1. record type `D`;
  2. bank indicator: `B` if the beneficiary account's bank is Banesco (R10), whatever
     the channel; otherwise `A` if the order's channel is ACH, `L` if it is LBTR;
  3. beneficiary name: R27's name, normalised and cut to 30;
  4. account number: the beneficiary account's sanitised number, left-aligned in 20;
  5. account type: `S` for savings, `C` for current;
  6. bank code: empty (spaces) for `B`; the bank's routing number for `A`; the bank's
     LBTR code for `L`;
  7. amount: the payment amount in cents, 12 digits;
  8. identification: R43's value, left-aligned in 15;
  9. description: the payment's reference (OCA joins the communications of its lines
     with `-`), normalised and cut to 30; spaces if that gives nothing;
  10. email: R45's value or spaces;
  11. phone: R46's value or spaces.
- **R38.** _Amounts in cents:_ an amount (which has the 2 decimals of DOP or USD) is
  written as the integer number of cents, with no sign, point, comma or space (Banesco
  rules 1 and 4). The conversion uses the currency's rounding, not binary floating
  point, so 17,500.50 → `000001750050` and 0.29 → `000000000029`.
- **R39.** The header's total equals the sum of the detail amounts as written (in
  cents), so that rounding can never make them disagree.
- **R40.** Generating the file again after cancelling and re-confirming the order gives
  a file with the same content for the same data (deterministic output).

### G. Text normalisation

- **R41.** All text that goes into the file passes through one normalisation function,
  so the same input always gives the same field.
- **R42.** _Names and descriptions_ (header description, beneficiary name, detail
  description) are normalised as follows (our design within Banesco's rule 3, which
  forbids special characters "such as `&`, `%`, `#`, `ñ`"):
  1. decompose accented letters and drop the accents (`á`→`a`, `ñ`→`n`, `Ñ`→`N`,
     `ü`→`u`);
  2. convert to upper case;
  3. replace `-`, `/` and `_` with a space;
  4. remove every character that is not `A–Z`, `0–9` or a space;
  5. collapse runs of spaces into one and trim both ends;
  6. cut to the field's length;
  7. trim the spaces that the cut may leave at the end.

  Digits are kept (Q10).

- **R43.** _Identification:_ the partner's `vat` with every character other than `A–Z`,
  `a–z` and `0–9` removed, then upper-cased. An RNC `1-99-00008-2` gives `199000082`; a
  cédula `001-0000000-9` gives `00100000009`. More than 15 characters is an error (R26).
- **R44.** _Account numbers:_ Community's sanitised account number; it must be all
  digits (R21, R24).
- **R45.** _Email (our design, Q13):_ the email of the payment's partner (the commercial
  entity's email when the partner has none) is written when it is at most 50 characters
  and matches `^[A-Za-z0-9._-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$`; otherwise the field
  is spaces. It is never an error.
- **R46.** _Phone (our design, Q13):_ take the partner's phone (or the commercial
  entity's), keep its digits only; if that gives 11 digits starting with `1`, drop the
  `1`. Write it when it then has exactly 10 digits; otherwise spaces. Never an error.

### H. After the file

- **R47.** The rest of OCA's flow is unchanged: the user uploads the file to the bank
  outside the system, then marks the order "uploaded", which posts and reconciles the
  payments (and sends OCA's optional notification emails).
- **R48.** The order form shows, for a Banesco order in state _file generated_, a short
  reminder in our own words (our design): upload the file in the bank's business portal
  using its batch-from-file option, and approve the batch there before the execution
  date. The module's `readme/USAGE.md` says the same and adds that Banesco asks a
  company to send its first file to the bank for validation before the first payment.
- **R49.** The module does not read bank answer files, rejection lists or statements.

### I. Banks without a public layout

- **R50.** The module ships formats only for banks with a public layout. On 2026-11-30
  that is Banesco only (section 0).
- **R51.** `readme/DESCRIPTION.md` lists the banks for which no format is shipped and
  why, in our own words, so that integrators do not expect them.
- **R52.** A later format for another bank is added as another payment method of this
  module, with its own code and generator, after its own spec section is written from a
  public layout (Q1, Q2). The directory (B), account type (C) and normalisation (G) are
  shared and must not depend on Banesco.

### J. Tests and data

- **R53.** Tests use only fictional data: RNCs `199000005`, `199000082`, `199000031`,
  `199000021` (they pass the RNC check of spec `l10n_do_rnc_registry`), cédula
  `00100000009`, phone numbers in the `809-555-01xx` range, emails at `example` domains,
  and the account numbers of the acceptance tests. No real company, account or person.
- **R54.** Tests compare generated files byte for byte with expected files kept in the
  module's `tests/files/` folder (excluded from pre-commit formatting, so trailing
  spaces survive). The expected files are written by hand from Appendix C, not produced
  by the module.

## Data

| Where                         | What (our terms)                                                                                         | Suggested technical name                      |
| ----------------------------- | -------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| `res.bank`                    | ACH routing number (R5, R6)                                                                              | `l10n_do_ach_routing`                         |
| `res.bank`                    | LBTR code (R5, R7)                                                                                       | `l10n_do_lbtr_code`                           |
| `res.bank`                    | 48 Dominican institutions (Appendix A), loaded per R8–R9; XML ids `l10n_do_bank_payment_file.bank_<key>` | —                                             |
| `res.partner.bank`            | Dominican account type: savings / current (R12)                                                          | `l10n_do_account_type`                        |
| `account.payment.method`      | Banesco (RD) payment file, code `l10n_do_banesco` (R16)                                                  | —                                             |
| `account.payment.method.line` | File transaction type PP/PN; default interbank channel ACH/LBTR (R19)                                    | `l10n_do_transaction_type`, `l10n_do_channel` |
| `account.payment.order`       | Interbank channel ACH/LBTR (R20)                                                                         | `l10n_do_channel`                             |

The file itself is stored as OCA's payment file attachment. Nothing else is stored.

## Acceptance tests

Common setup for tests 5–16, unless a test says otherwise:

- Today is frozen at **2026-12-10**.
- Company "Comercial Prueba Caribe SRL", country Dominican Republic, currency DOP, RNC
  `199000005`.
- Bank journal "Banesco DOP" with company bank account `1234567890` at the directory's
  Banesco (`bank_banesco`), currency DOP. A payment method line on it with method
  `l10n_do_banesco`, transaction type `PP`, channel ACH, selectable, grouping on.
- Suppliers (companies unless stated), each with one trusted ("send money") bank
  account:

| Key | Partner (name as stored)            | `vat`           | Email                     | Phone             | Account        | Bank (directory key) | Type    |
| --- | ----------------------------------- | --------------- | ------------------------- | ----------------- | -------------- | -------------------- | ------- |
| S1  | `Suplidora Ñame & Hijos, S.R.L.`    | `1-99-00008-2`  | `pagos@suplidora.example` | `+1 809-555-0101` | `001234567890` | `banesco`            | current |
| S2  | `José Pérez Núñez` (individual)     | `001-0000000-9` | —                         | —                 | `0712345678`   | `popular`            | savings |
| S3  | `Ferretería La Tuerca, E.I.R.L.`    | `199000031`     | —                         | —                 | `960-012345-6` | `banreservas`        | current |
| S4  | `Servicios Técnicos del Este, S.A.` | `199000021`     | `cobros@ste`              | `809-555-0102`    | `23456789012`  | `bhd`                | current |

- Posted vendor bills (DOP), with the payment reference given:

| Bill | Supplier | Amount    | Payment reference     | Due date   |
| ---- | -------- | --------- | --------------------- | ---------- |
| B1   | S1       | 15,000.00 | `FACT-1001`           | 2026-12-12 |
| B2   | S1       | 2,500.50  | `FACT-1002`           | 2026-12-14 |
| B3   | S2       | 8,250.75  | `Honorarios nov/2026` | 2026-12-15 |
| B4   | S3       | 1,000.00  | `B0100000045`         | 2026-12-15 |
| B5   | S4       | 49,999.99 | `Contrato 7/2026`     | 2026-12-11 |
| B6   | S1       | 300.00    | `FACT-1003`           | 2026-12-11 |

In the expected records below, each record is shown between `|` bars that are not part
of the file. Every record ends with CR LF in the file.

### Bank directory

1. (R5, R6, R8, R10) After install, the bank with XML id `bank_banesco` has BIC
   `BANSDOSDXXX`, routing number `111023280` and LBTR code `BANSDOSDXXXX`;
   `bank_fihogar` has no BIC and LBTR code `AHCG0DOS3XXX`; `bank_bonao` has no routing
   number. Exactly 48 banks carry an XML id of this module, and every non-empty routing
   number passes R6.
2. (R6, R7) On any bank: routing `101010708` saves; `101010709` fails (check digit);
   `10101070` fails (8 digits); `10101070A` fails. LBTR code `bcbhdosdxxxx` is stored as
   `BCBHDOSDXXXX`; `BCBH-DOSD` fails; a 13-character code fails.
3. (R9) Before install, the database has a bank "Popular (mi banco)" with BIC
   `BPDODOSX`, no country, routing empty, and a bank "BHD viejo" with BIC `BCBHDOSDXXX`
   and routing `101012308`. After install: "Popular (mi banco)" has routing `101010708`,
   LBTR code `BPDODOSXXXXX` and country Dominican Republic, and no second bank with BIC
   starting `BPDODOSX` exists; "BHD viejo" keeps routing `101012308` and gets LBTR code
   `BCBHDOSDXXXX`. Running the loader a second time changes nothing and creates nothing.
4. (R10) A bank with routing `111023280` and no BIC is Banesco; a bank with BIC
   `BANSDOSD` and no routing is Banesco; a bank with BIC `BANSPAMA` is not.

### Settings and checks

5. (R16, R19, R20) A new method line with method `l10n_do_banesco` has transaction type
   `PP`, channel ACH and default execution date type _fixed date_. A payment order
   created with it has channel ACH; changing the method line's channel to LBTR and
   creating a second order gives channel LBTR. After the order's file is generated, the
   channel cannot be changed.
6. (R24, R30) Order with B3 (S2), but S2's account has no Dominican account type.
   Confirming fails; the error names S2's payment line and the missing account type; no
   payment exists and the order is draft. Set the type to savings: confirming succeeds.
   The same missing type on an order with OCA's manual method confirms without error.
7. (R21, R22, R23, R24, R26, R25) Each of these, alone, makes confirmation of an order
   with B1 and B3 (fixed date 2026-12-15) fail with a message naming the problem: (a)
   the journal's bank account is at `bank_popular`; (b) the journal's account number is
   `1234-567890-123` (13 digits); (c) S2's account number is `07-12345A`; (d) S2's
   account is at a bank "Banco sin código" with no routing number (channel ACH); (e) the
   channel is LBTR and S2's bank `bank_popular` has had its LBTR code cleared; (f) S2's
   `vat` is empty; (g) S2's account has currency USD. With two problems at once ((c) and
   (f)), one error lists both.
8. (R25) Order with B1 and B5, execution date type _due date_. OCA sets the dates
   2026-12-12 and 2026-12-11. Confirming fails, and the message lists both dates and
   suggests a fixed date or splitting the order. With type _fixed date_ 2026-12-15 it
   confirms, with one lot.

### Files

9. (R31–R39, R42–R46) Order with B1, B2, B3, B4; description
   `Pago suplidores diciembre`; fixed date 2026-12-15; channel ACH. Confirm, then
   generate. OCA groups B1 and B2 into one payment of 17,500.50 with reference
   `FACT-1001 - FACT-1002`. The file name is the order reference with `.txt`, and the
   file is exactly these four records (Appendix C explains each field):

   ```text
   |CPAGO SUPLIDORES DICIEMBRE     PP1234567890  15/12/2026DOP000002675125000000003|
   |DBSUPLIDORA NAME HIJOS SRL      001234567890        C            000001750050199000082      FACT 1001 FACT 1002           pagos@suplidora.example                           8095550101      |
   |DAJOSE PEREZ NUNEZ              0712345678          S101010708   00000082507500100000009    HONORARIOS NOV 2026                                                                             |
   |DAFERRETERIA LA TUERCA EIRL     9600123456          C101010106   000000100000199000031      B0100000045                                                                                     |
   ```

   The file is 79 + 2 + 3 × (188 + 2) = 651 bytes.

10. (R36, R37 item 2, R45, R46) Order created with reference `PAY0042`, no description,
    with B5 and B6, fixed date 2026-12-11, channel **LBTR**. S4's email `cobros@ste` has
    no dot after `@`, so it is not written; its phone gives `8095550102`. S1 is at
    Banesco, so its record uses `B` although the channel is LBTR. Expected file:

    ```text
    |CPAY0042                       PP1234567890  11/12/2026DOP000005029999000000002|
    |DLSERVICIOS TECNICOS DEL ESTE SA23456789012         CBCBHDOSDXXXX000004999999199000021      CONTRATO 7 2026                                                                 8095550102      |
    |DBSUPLIDORA NAME HIJOS SRL      001234567890        C            000000030000199000082      FACT 1003                     pagos@suplidora.example                           8095550101      |
    ```

11. (R19, R36 item 3) Same as test 9 but the method line's transaction type is payroll.
    Only the header changes:

    ```text
    |CPAGO SUPLIDORES DICIEMBRE     PN1234567890  15/12/2026DOP000002675125000000003|
    ```

12. (R22, R23, R36) A second journal "Banesco USD", currency USD, company account
    `1234567891` at Banesco. S1 has a second trusted account `009988776655`, Banesco,
    savings, currency USD. A USD bill B7 of S1 for 1,234.56 with payment reference
    `FACT-2001`, due 2026-12-15. A USD order (description `Pago USD`, fixed date
    2026-12-15) with B7 gives:

    ```text
    |CPAGO USD                      PP1234567891  15/12/2026USD000000123456000000001|
    |DBSUPLIDORA NAME HIJOS SRL      009988776655        S            000000123456199000082      FACT 2001                     pagos@suplidora.example                           8095550101      |
    ```

    Adding a USD bill of S2 (account at Popular, given currency USD for this test) to
    the order makes confirmation fail with R23's message.

13. (R42) Normalisation, as a unit test of the shared function (field length in
    brackets):

    | Input                                                                   | Result                                                                  |
    | ----------------------------------------------------------------------- | ----------------------------------------------------------------------- |
    | `Suplidora Ñame & Hijos, S.R.L.` [30]                                   | `SUPLIDORA NAME HIJOS SRL`                                              |
    | `Construcciones Ávila & Peña S.A.S. #2` [30]                            | `CONSTRUCCIONES AVILA PENA SAS` (31 characters cut to 30, then trimmed) |
    | `Distribuidora Internacional de Productos Agrícolas del Cibao SRL` [30] | `DISTRIBUIDORA INTERNACIONAL DE`                                        |
    | `Pago -- nómina / 1ª quincena` with two spaces before and after [30]    | `PAGO NOMINA 1A QUINCENA`                                               |
    | `%#&` [30]                                                              | empty                                                                   |

    (`ª` decomposes to `a` under compatibility decomposition; the implementation uses
    NFKD.) With the holder name of S2's bank account set to
    `Distribuidora Internacional de Productos Agrícolas del Cibao SRL`, the record of S2
    in test 9 becomes
    `|DADISTRIBUIDORA INTERNACIONAL DE0712345678          S101010708   00000082507500100000009    HONORARIOS NOV 2026                                                                             |`.

14. (R28, R29) A bill of S1 for 10,000,000,000.00 DOP in an order: generating the file
    fails, naming the payment and the 12-digit limit. 9,999,999,999.99 generates
    `999999999999` in the amount and total fields.
15. (R38, R39) Bills of S1 for 0.29, 0.57 and 1,234.56, each in its own order: the
    amount fields read `000000000029`, `000000000057` and `000000123456` (0.29 and 0.57
    are values that a naive `int(amount * 100)` turns into 28 and 56). In test 9, the
    header total equals the sum of the three detail amount fields read as integers
    (`1750050 + 825075 + 100000 = 2675125`).
16. (R40, R47) In test 9, cancel the order, set it back to draft, confirm and generate
    again: the new file is byte-identical to the first. Mark it uploaded: the four bills
    are paid and reconciled, exactly as with OCA's manual method.
17. (R4) With the module installed, OCA's `account_payment_batch_oca` test suite passes.
18. (R13, R48, user journey; `HttpCase` tour) As an accountant: open S2's bank account,
    set the Dominican account type to savings, save; create a payment order with the
    Banesco method from the vendor bills list ("add to payment order" on B3 and B4); set
    a fixed date 2026-12-15; confirm; generate the file. The tour checks that the order
    reaches _file generated_, a `.txt` attachment named after the order exists, and the
    reminder of R48 is visible.

## Integrations

- OCA `account_payment_batch_oca` 19.0.2.2.0.3 and `account_payment_base_oca`
  (OCA/bank-payment-alternative, AGPL-3): payment orders, lines, lots, payments; the
  hooks used are `generate_payment_file` (per method code, as OCA's SEPA credit-transfer
  module does), `_draft2open_payment_line_check`, `draft2open` and
  `_get_payment_method_information`.
- Banesco RD: the file is uploaded by a person in `BanescOnline Business`. There is no
  API, network call or credential in this module.
- No DGII exchange. The file has no tax content.

## Out of scope

- Formats for any bank other than Banesco (section 0; Q1, Q2), and a user-configurable
  generic layout engine (Q3).
- Banesco's loan (`L`) and credit-card (`R`) destination types (R14, Q12).
- Payroll as such: the `PN` code is offered for companies that pay payroll-like items
  through payment orders, but nothing here reads payroll data.
- Collections or direct debits (inbound orders): Banesco's file is credits only.
- Reading the bank's answer, rejections or statements (R49); OCA-side "uploaded" stays a
  manual step.
- Host-to-host or SFTP delivery and PGP encryption (as BHD's Multipagos uses).
- Putting the module into a distribution profile; that is a change to `distribution/`
  under its own issue.
- Checking a beneficiary's account number with its bank, or any bank-side limits.

## Open questions

Each question has a default, so implementation can start without waiting. The questions
for the maintainer are also in the PR description.

- **Q1. Banks without a public layout.** Popular, Banreservas, BHD, Scotiabank, Santa
  Cruz, Caribe, BDI, Promerica, Vimenca, López de Haro, APAP, Cibao, LAFISE, Ademi, Qik
  and Citibank publish no upload layout (section 0). Can the maintainer obtain, from any
  of them, a layout the bank agrees to have used in an open-source module, or point to a
  public one we missed? _Default: no format for these banks; their payments stay manual
  (or go through Banesco's file by ACH/LBTR when the company banks with Banesco); each
  bank gets its own spec issue when a public or licensed layout exists._
- **Q2. Layouts that customers hold privately.** Banks give the layout to their business
  customers. May a spec session use a layout that a customer passes on, and on what
  terms (bank's written consent, confidentiality)? It is not an allowed source in
  `standards/clean-room.md` §1 today. _Default: no; it would need a change to the
  clean-room standard first._
- **Q3. Generic layout engine.** Should a later module let an integrator configure a
  fixed-width or CSV layout (fields, positions, padding) from records, so that a
  customer can set up its own bank's format without us publishing it? _Default: not in
  this module; open an issue if wanted._
- **Q4. Date format.** Banesco's tables and its Excel template say `DD/MM/YYYY` (example
  `15/07/2023`, and the template's prompt asks for "dd/mm/aaaa"); the 2023 example file
  uses `18/10/2022`; but the October 2026 example files show `07/15/2021`, which is
  month first. _Default: `DD/MM/YYYY`._
- **Q5. Debit account shorter than 12 digits.** The 2023 example file writes a 10-digit
  debit account left-aligned with two spaces; the Excel template formats the cell with
  12 zeros. _Default: left-aligned with spaces (R36 item 4)._
- **Q6. LBTR code length.** Banesco's October 2026 guide and its example file use 12
  characters (the BIC plus one `X`); the 2023 guide and the April 2026 template list
  11-character BICs (the template keeps the extra `X` in a separate column). _Default:
  the 12-character codes of the newest guide, as in Appendix A._
- **Q7. Two odd codes.** The newest list gives JMMB Bank `AHRIDOS2XXXX` where older
  lists give `AHRIDOS1XXXX`, and Fihogar `AHCG0DOS3XXX`, which is not a valid BIC.
  _Default: load them as the newest list gives them (Appendix A notes 2–3); a user can
  correct them on the bank record._
- **Q8. USD payments to other banks.** Are USD ACH or LBTR transfers possible in a
  Banesco file? _Default: no; USD files pay Banesco accounts only (R23)._
- **Q9. Line ends.** The guide does not say. The example files are shown in Windows
  Notepad. _Default: CR LF after every record, including the last (R34)._
- **Q10. Digits in names.** The guide calls the name field alphabetic but the template
  accepts any 30 characters, and many company names contain digits. _Default: keep
  digits (R42)._
- **Q11. Licence.** AGENTS.md rule 14 asks for `LGPL-3`; OCA's licence check refuses an
  LGPL-3 module that depends on AGPL-3 `account_payment_batch_oca`. _Default: AGPL-3, as
  decided for `voip_oca_crm` (R2)._
- **Q12. Loan and credit-card destinations.** _Default: not offered (R14)._
- **Q13. Beneficiary email and phone.** They are optional in the file; Banesco may use
  them to notify the beneficiary. _Default: write them when valid (R45, R46), with no
  setting to turn them off._

## Appendix A. Dominican bank directory

Source: Banesco's guide, October 2026 edition (sources §2.1), pages 3–4: the ACH list
(26 institutions, all DOP) and the LBTR list (50 rows). The two lists were paired by
institution name (our work). Names are our short forms. "BIC" is the LBTR code's first
11 characters when they form a valid BIC (8 or 11 characters, pattern of
`account_payment_base_oca`), otherwise empty.

| Key               | Institution (our short name)                   | ACH routing | LBTR code      | BIC           |
| ----------------- | ---------------------------------------------- | ----------- | -------------- | ------------- |
| `banesco`         | Banesco Banco Múltiple                         | `111023280` | `BANSDOSDXXXX` | `BANSDOSDXXX` |
| `popular`         | Banco Popular Dominicano                       | `101010708` | `BPDODOSXXXXX` | `BPDODOSXXXX` |
| `bhd`             | Banco BHD                                      | `101012308` | `BCBHDOSDXXXX` | `BCBHDOSDXXX` |
| `banreservas`     | Banco de Reservas de la República Dominicana   | `101010106` | `BRRDDOSDXXXX` | `BRRDDOSDXXX` |
| `santa_cruz`      | Banco Santa Cruz                               | `101013404` | `SCRZDOSDXXXX` | `SCRZDOSDXXX` |
| `citibank`        | Citibank (República Dominicana)                | `101010601` | `CITIDOSDXXXX` | `CITIDOSDXXX` |
| `scotiabank`      | Scotiabank (República Dominicana)              | `101010300` | `NOSCDOSDXXXX` | `NOSCDOSDXXX` |
| `apap`            | Asociación Popular de Ahorros y Préstamos      | `479409009` | `APOPDOSXXXXX` | `APOPDOSXXXX` |
| `bdi`             | Banco BDI                                      | `101013608` | `BBDIDOSDXXXX` | `BBDIDOSDXXX` |
| `blh`             | Banco López de Haro                            | `101013909` | `BLDHDOSDXXXX` | `BLDHDOSDXXX` |
| `promerica`       | Banco Promerica                                | `444059002` | `PRHRDOSDXXXX` | `PRHRDOSDXXX` |
| `vimenca`         | Banco Vimenca                                  | `101013802` | `VIMEDOSDXXXX` | `VIMEDOSDXXX` |
| `caribe`          | Banco Múltiple Caribe                          | `101013501` | `STGODOSDXXXX` | `STGODOSDXXX` |
| `cibao`           | Asociación Cibao de Ahorros y Préstamos        | `489912007` | `ACIBDOSXXXXX` | `ACIBDOSXXXX` |
| `ademi`           | Banco Múltiple Ademi                           | `101013006` | `AHCMDOSDXXXX` | `AHCMDOSDXXX` |
| `la_nacional`     | Asociación La Nacional de Ahorros y Préstamos  | `102310342` | `ANAYDOSDXXXX` | `ANAYDOSDXXX` |
| `atlantico`       | Banco Atlántico de Ahorro y Crédito            | `111010125` | `BAACDOSDXXXX` | `BAACDOSDXXX` |
| `jmmb`            | Banco de Ahorro y Crédito JMMB Bank            | `492118005` | `AHRIDOS2XXXX` | `AHRIDOS2XXX` |
| `empire`          | Banco de Ahorro y Crédito Empire               | `101727143` | `AHREDOS1XXXX` | `AHREDOS1XXX` |
| `union`           | Banco de Ahorro y Crédito Unión                | `302324235` | `UNONDOSDXXXX` | `UNONDOSDXXX` |
| `lafise`          | Banco Múltiple LAFISE                          | `111212143` | `BCCEDOSDXXXX` | `BCCEDOSDXXX` |
| `fondesa`         | Banco de Ahorro y Crédito Fondesa (Banfondesa) | `434911008` | `ACFEDOS1XXXX` | `ACFEDOS1XXX` |
| `duarte`          | Asociación Duarte de Ahorros y Préstamos       | `423986002` | `ADUADOS1XXXX` | `ADUADOS1XXX` |
| `qik`             | Qik Banco Digital Dominicano                   | `132498412` | `QDDMDOSDXXXX` | `QDDMDOSDXXX` |
| `agricola`        | Banco Agrícola de la República Dominicana      | `401007660` | `BAGRDOS1XXXX` | `BAGRDOS1XXX` |
| `motor_credito`   | Motor Crédito Banco de Ahorro y Crédito        | `214221219` | `MCARDOSDXXXX` | `MCARDOSDXXX` |
| `bonao`           | Asociación Bonao de Ahorros y Préstamos        | —           | `ABHRDOS2XXXX` | `ABHRDOS2XXX` |
| `la_vega_real`    | Asociación La Vega Real de Ahorros y Préstamos | —           | `ALVRDOS2XXXX` | `ALVRDOS2XXX` |
| `maguana`         | Asociación Maguana de Ahorros y Préstamos      | —           | `AMAPDOS1XXXX` | `AMAPDOS1XXX` |
| `mocana`          | Asociación Mocana de Ahorros y Préstamos       | —           | `AMARDOS2XXXX` | `AMARDOS2XXX` |
| `romana`          | Asociación Romana de Ahorros y Préstamos       | —           | `ARAODOS1XXXX` | `ARAODOS1XXX` |
| `bacc`            | Banco BACC de Ahorro y Crédito del Caribe      | —           | `AHRCDOS1XXXX` | `AHRCDOS1XXX` |
| `fihogar`         | Banco de Ahorro y Crédito Fihogar              | —           | `AHCG0DOS3XXX` | — (note 3)    |
| `atlas`           | Banco de Ahorro y Crédito Atlas                | —           | `AHCADOS1XXXX` | `AHCADOS1XXX` |
| `bancotui`        | Banco de Ahorro y Crédito Bancotui             | —           | `ACAPDOS1XXXX` | `ACAPDOS1XXX` |
| `cofaci`          | Banco de Ahorro y Crédito Cofaci               | —           | `AHCCDOS1XXXX` | `AHCCDOS1XXX` |
| `confisa`         | Banco de Ahorro y Crédito Confisa              | —           | `AHCODOS1XXXX` | `AHCODOS1XXX` |
| `gruficorp`       | Banco de Ahorro y Crédito Gruficorp            | —           | `BACGDOS1XXXX` | `BACGDOS1XXX` |
| `bandex`          | Banco Nacional de las Exportaciones (Bandex)   | —           | `BNVPDOS1XXXX` | `BNVPDOS1XXX` |
| `bonanza`         | Bonanza Banco de Ahorro y Crédito              | —           | `BADODOS1XXXX` | `BADODOS1XXX` |
| `adopem`          | Banco de Ahorro y Crédito Adopem               | —           | `AHCDDOS2XXXX` | `AHCDDOS2XXX` |
| `peravia`         | Asociación Peravia de Ahorros y Préstamos      | —           | `APARDOS1XXXX` | `APARDOS1XXX` |
| `nordestana`      | Corporación de Crédito Nordestana de Préstamos | —           | `CCNPDOS1XXXX` | `CCNPDOS1XXX` |
| `optima`          | Óptima Corporación de Crédito                  | —           | `OPCCDOS1XXXX` | `OPCCDOS1XXX` |
| `leasing_confisa` | Leasing Confisa Banco de Ahorro y Crédito      | —           | `CCLCDOSMXXXX` | `CCLCDOSMXXX` |
| `oficorp`         | Corporación de Crédito Oficorp                 | —           | `CODODOS1XXXX` | `CODODOS1XXX` |
| `monumental`      | Corporación de Crédito Monumental              | —           | `CRDLDOS1XXXX` | `CRDLDOS1XXX` |
| `reido`           | Corporación de Crédito Reido                   | —           | `COEDDOS1XXXX` | `COEDDOS1XXX` |

Notes:

1. **Left out:** the central bank (`BCRDDOSPXXXX`), which holds no supplier accounts; a
   second row for Banco Unión with the same code; Banco Múltiple Activo (routing
   `253113210`) and Bellbank, which appear in the 2023 guide and the April 2026 template
   but not in the October 2026 guide.
2. JMMB: the October 2026 list gives `AHRIDOS2XXXX`; the 2023 guide and the April 2026
   template give `AHRIDOS1XXXX` (Q7).
3. Fihogar: the published code `AHCG0DOS3XXX` has a digit in the fifth position, so it
   is not a valid BIC; it is loaded as the LBTR code only (Q7).
4. All 26 routing numbers pass R6's check.

## Appendix B. Banesco file layout (2026 guide, in our words)

Positions are 1-based and inclusive. "A" = letters, "N" = digits, "X" = any allowed
character (R42–R46). Field names in Spanish are Banesco's.

### B.1 Header record (79 characters)

| #   | Field (Banesco)               | From–to | Len | Type | Content in this module                             |
| --- | ----------------------------- | ------- | --- | ---- | -------------------------------------------------- |
| 1   | `Código tipo de registros`    | 1–1     | 1   | A    | `C`                                                |
| 2   | `Descripción del débito`      | 2–31    | 30  | X    | order description or reference, normalised (R36.2) |
| 3   | `Código de transacción`       | 32–33   | 2   | A    | `PP` supplier payment, `PN` payroll (R19)          |
| 4   | `Cuenta a debitar`            | 34–45   | 12  | N    | debit account, left-aligned, spaces (R36.4, Q5)    |
| 5   | `Fecha de ejecución del pago` | 46–55   | 10  | date | `DD/MM/YYYY` (Q4)                                  |
| 6   | `Moneda`                      | 56–58   | 3   | A    | `DOP` or `USD`                                     |
| 7   | `Monto total`                 | 59–70   | 12  | N    | sum of detail amounts in cents, zero-padded        |
| 8   | `Cantidad de registro`        | 71–79   | 9   | N    | number of detail records, zero-padded              |

### B.2 Detail record (188 characters)

| #   | Field (Banesco)            | From–to | Len | Type | Required | Content in this module                                 |
| --- | -------------------------- | ------- | --- | ---- | -------- | ------------------------------------------------------ |
| 1   | `Código tipo de registros` | 1–1     | 1   | A    | yes      | `D`                                                    |
| 2   | `Indicador del banco`      | 2–2     | 1   | A    | yes      | `B` Banesco, `A` ACH, `L` LBTR (R37.2)                 |
| 3   | `Nombre del beneficiario`  | 3–32    | 30  | A    | yes      | holder name, normalised                                |
| 4   | `No. de cuenta`            | 33–52   | 20  | N    | yes      | account number, left-aligned, spaces                   |
| 5   | `Tipo de cuenta destino`   | 53–53   | 1   | A    | yes      | `S` savings, `C` current (Banesco also has `L`, `R`)   |
| 6   | `Código de bancos destino` | 54–65   | 12  | X    | for A, L | spaces for `B`; routing (9) for `A`; LBTR code for `L` |
| 7   | `Valor de la transacción`  | 66–77   | 12  | N    | yes      | amount in cents, zero-padded                           |
| 8   | `No. de identificación`    | 78–92   | 15  | X    | yes      | RNC, cédula or other ID, left-aligned, spaces          |
| 9   | `Descripción del crédito`  | 93–122  | 30  | X    | no       | payment reference, normalised                          |
| 10  | `Correo electrónico`       | 123–172 | 50  | X    | no       | email or spaces (R45)                                  |
| 11  | `Teléfono celular`         | 173–188 | 16  | N    | no       | 10-digit phone or spaces (R46)                         |

### B.3 Rules from the guide, restated

- Accounts, bank codes and amounts contain no hyphens, points, commas or spaces.
- The bank code is not needed for Banesco accounts; ACH needs the routing number with
  its check digit; LBTR needs the institution's code from the bank's list.
- Records must not contain special characters (the guide names `&`, `%`, `#`, `ñ`).
- The last two digits of an amount are the decimals.
- The header total and count and the detail amount are padded with leading zeros.
- Destination accounts are left-aligned.
- The first file a company produces is sent to the bank for validation; the bank returns
  an incompatible file with the reasons. The guide asks for the file four days before
  the first payroll or supplier payment.

## Appendix C. Field-by-field reading of test 9

Header
`|CPAGO SUPLIDORES DICIEMBRE     PP1234567890  15/12/2026DOP000002675125000000003|`:

| Pos.  | Value                                  | Why                                         |
| ----- | -------------------------------------- | ------------------------------------------- |
| 1     | `C`                                    | header                                      |
| 2–31  | `PAGO SUPLIDORES DICIEMBRE` + 5 spaces | description normalised, 25 chars + padding  |
| 32–33 | `PP`                                   | supplier payment                            |
| 34–45 | `1234567890` + 2 spaces                | debit account, 10 digits                    |
| 46–55 | `15/12/2026`                           | lot date                                    |
| 56–58 | `DOP`                                  | lot currency                                |
| 59–70 | `000002675125`                         | 17,500.50 + 8,250.75 + 1,000.00 = 26,751.25 |
| 71–79 | `000000003`                            | three payments                              |

First detail (S1, Banesco):

| Pos.    | Value                                 | Why                                               |
| ------- | ------------------------------------- | ------------------------------------------------- |
| 1–2     | `DB`                                  | detail, beneficiary at Banesco                    |
| 3–32    | `SUPLIDORA NAME HIJOS SRL` + 6 spaces | `Suplidora Ñame & Hijos, S.R.L.` normalised       |
| 33–52   | `001234567890` + 8 spaces             | account                                           |
| 53      | `C`                                   | current                                           |
| 54–65   | 12 spaces                             | no bank code for Banesco                          |
| 66–77   | `000001750050`                        | 15,000.00 + 2,500.50                              |
| 78–92   | `199000082` + 6 spaces                | `1-99-00008-2` without hyphens                    |
| 93–122  | `FACT 1001 FACT 1002` + 11 spaces     | `FACT-1001 - FACT-1002` normalised                |
| 123–172 | `pagos@suplidora.example` + 27 spaces | email                                             |
| 173–188 | `8095550101` + 6 spaces               | `+1 809-555-0101`: 11 digits, leading `1` dropped |

Second detail (S2, Popular by ACH): `DA`; name `JOSE PEREZ NUNEZ`; account `0712345678`;
`S`; bank code `101010708` + 3 spaces; amount `000000825075`; identification
`00100000009` + 4 spaces; description `HONORARIOS NOV 2026`; email and phone spaces.

Third detail (S3, Banreservas by ACH): account `960-012345-6` is sanitised to
`9600123456`; bank code `101010106`; identification `199000031`; description
`B0100000045`.
