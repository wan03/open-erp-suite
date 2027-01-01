---
module: l10n_do_payroll
status: ready
spec_session: 576bf6c0-7a7e-4f6d-983b-ea32d323cb31
date: 2026-12-31
---

# Dominican payroll on OCA `payroll` (survey H3)

## Purpose

A company in the Dominican Republic pays its staff every month or every fortnight. From
each payslip it must withhold the employee's social security contributions (SFS and AFP)
and the income tax on salaries (ISR), pay its own contributions (SFS, AFP, SRL) and
INFOTEP, and book all of it. This module gives the payroll user a Dominican salary
structure on OCA `payroll` that does those calculations from dated legal figures, asks
the business to make each legal reading that the law leaves open instead of guessing it,
checks every payslip before it is confirmed, posts it to `l10n_do`'s payroll accounts
and keeps salaries away from users who should not see them. Later items (H4 to H12 of
`specs/hr-payroll-survey.md` §6) build on the data and hooks it defines.

Users: the **payroll administrator** (sets the company up, records legal decisions, adds
next year's figures), the **payroll officer** (runs the monthly or fortnightly payroll),
the **accountant** (sees the entries), and the employees (whose data it holds).

### Terms used in this spec

- **TSS**: Tesorería de la Seguridad Social, which collects all contributions through a
  monthly notice. **SFS**: family health insurance. **AFP**: pension (old age,
  disability and survivors) insurance. **SRL**: occupational risk insurance.
  **INFOTEP**: the training institute, funded by a 1 % employer contribution collected
  by TSS.
- **ISR**: income tax withheld on salaries; reported to DGII through the TSS file.
- **SMN**: the "salario mínimo nacional" for contributions: the simple average of the
  four private-sector minimum wages (Ley 87-01 art. 18), published by TSS. The TSS caps
  are multiples of it.
- **Size tier**: large, medium, small or micro company, as defined by the minimum-wage
  resolution CNS-01-2025, which fixes a minimum wage per tier.
- **Version**: Community 19.0's `hr.version`, the dated contract record of an employee
  (wage, schedule, structure). OCA `payroll` uses it as the payslip's contract.
- **Figure**: a legal value that changes by date (a rate, a cap, a scale), kept as a
  dated parameter (`base_time_parameter`).
- **Decision**: the business's recorded answer to a legal question that the sources
  leave open (section C).
- **Pay run**: OCA `payroll`'s payslip batch (`hr.payslip.run`).
- Marks: **[official]** means taken from an official source listed in
  `specs/_sources/l10n_do_payroll.md` (cited as S1, S2…); **(our design)** marks a
  choice no source prescribes; **[inferred]** marks our conclusion from sources, with
  the reasoning.
- Amounts are in Dominican pesos. People, companies and identity numbers in examples are
  fictional.

### What this module rests on

| Piece                         | Where                         | What H3 uses                                                                               |
| ----------------------------- | ----------------------------- | ------------------------------------------------------------------------------------------ |
| `payroll`, `payroll_account`  | OCA, LGPL-3, released on 19.0 | structures, rules, payslips, runs, refunds, one journal entry per payslip                  |
| `payroll_worked_days_fix`     | this repository, issue #239   | worked days that do not fail with public holidays and stop at employment dates (survey H1) |
| `base_time_parameter`         | this repository, issue #239   | dated parameters with versions                                                             |
| `payroll_rule_time_parameter` | this repository, issue #239   | `payslip.rule_parameter(code)` in salary rules                                             |
| `l10n_do`                     | Community 19.0                | the payroll accounts of Appendix C                                                         |
| `hr_holidays`                 | Community 19.0                | leave types for unpaid, sick and maternity leave                                           |

Two facts about the #239 modules matter here (read in their 18.0 source as vendored on
branch `fleet/impl-239`, S26): `get_time_parameter()` calls the lookup with
`raise_if_not_found=False`, so a missing figure comes back as `None`; and the lookup
treats a stored value of `0` as "no value". R11 and R12 make this module's lookups safe
regardless.

## Behaviour

### A. Module, dependencies and setup

- **R1.** The module is `l10n_do_payroll`, version `19.0.1.0.0`, licence LGPL-3, author
  "open-erp-suite contributors", `development_status` "Alpha" until the review of Q1 is
  done. It depends only on `payroll`, `payroll_account`, `payroll_worked_days_fix`,
  `payroll_rule_time_parameter` (and through it `base_time_parameter`), `l10n_do` and
  `hr_holidays`. It does **not** depend on `hr_employee_relative` or any other AGPL-3
  module, so that it stays LGPL-3 (`standards/licences.md`); it keeps its own list of
  additional dependants (R33).
- **R2.** The module refuses to compute or confirm a payslip of a company whose currency
  is not DOP or whose country is not the Dominican Republic, with the message of D-E1
  (Appendix D). It does not change payslips of other companies (our design).
- **R3.** A setup page **Nómina › Configuración › Ajustes de nómina dominicana**, open
  to the payroll manager, holds per company: the size tier (dated, R29), the salary
  sector (R30), the SRL rate (dated, R31), the partner that stands for TSS and the one
  that stands for DGII (R88), the payroll journal, the posting mode (R86), the
  fortnightly method (decision D10) and a link to the decisions of section C. The page
  shows which of these are still empty; each empty item that a payslip needs is reported
  by that payslip (R13, R21).
- **R4.** The module ships a working schedule **"Jornada RD 44 horas"**: Monday to
  Friday 08:00–12:00 and 13:00–17:00, Saturday 08:00–12:00, i.e. 44 hours a week (CT
  art. 147: at most 8 hours a day and 44 a week, the week ending at noon on Saturday)
  [official, S9]. It is offered on new versions of companies that use this module; it
  does not replace a schedule already set.
- **R5.** A button **Cargar feriados** on the setup page adds a year's public holidays,
  as company-wide time off, to the schedules the user selects. The module ships the 2026
  list published by the Ministry of Labour (Appendix A.4) [official, S21]. Other years
  are added by the same button from a list the payroll manager types or imports (date
  and name), with its source (our design; see Q5 for 2025 and 2027).
- **R6.** The module ships two salary structures, **"Nómina mensual RD"** and **"Nómina
  quincenal RD"**, the pay items of section E, the leave types of R64, the figures of
  Appendix A and the account mapping of Appendix C. A company can copy and change the
  structures; the shipped rules are protected from edits by anyone but the payroll
  manager (our design).

### B. Dated figures

- **R7.** Every legal figure the rules use is a dated parameter with a code of Appendix
  A. Rules read figures only through the lookup of R11, never as numbers written in rule
  code (our design).
- **R8.** Each version of a figure has, besides the start date and value of
  `base_time_parameter`:
  - **Vigente hasta** (optional end date): yearly figures such as the ISR scale end on
    31 December, so that a payslip of a later year never takes them silently;
  - **Estado**: `oficial` (published by the authority), `provisional` (expected to
    change, used with a warning) or `pendiente` (a change is known but its value is not
    published; no value);
  - **Fuente** (required): the publication it comes from, as a reference and an optional
    URL;
  - **Revisar desde** (optional date): from this payslip date on, using the version adds
    a warning that it should be checked;
  - **Nota** (optional).
- **R9.** Company-specific figures (the SRL rate, the size tier, a sector minimum wage)
  are parameters with the company set; shipped legal figures have no company. When both
  a company parameter and a shared one exist for a code, the company's one is used; the
  lookup never fails because two parameters match (our design).
- **R10.** The lookup date of every figure on a payslip is the first day of the
  payslip's month, for monthly and for both fortnightly payslips (our design: one month,
  one set of figures).
- **R11.** Looking up a figure for a payslip gives exactly one of these results:
  1. the value of the latest version starting on or before the lookup date, if that
     version is `oficial` and not ended before the date;
  2. the same with a **warning** recorded on the payslip (R74) if the version is
     `provisional`, or if the lookup date is on or after its **Revisar desde**;
  3. an **error** that stops the computation, if no version starts on or before the
     date, if the latest one has ended before the date, or if it is `pendiente`.

  A value of zero is a value, not a missing figure. The error names the figure, its
  code, the date, and where to add it (D-E2 or D-E3 of Appendix D). The computation
  never falls back to zero or to an older version.

- **R12.** The `rule_parameter` helper of `payroll_rule_time_parameter` is not used by
  the shipped rules; they use this module's lookup, which behaves as R11 (our design,
  because of the two facts above).
- **R13.** A computation that hits several missing figures or decisions reports all of
  them in one message, not the first only (our design).
- **R14.** The menu **Nómina › Configuración › Cifras legales** lists the figures with
  their versions, state and source. Payroll managers create and edit versions; payroll
  officers read them. Adding the next figure is: open the figure, add a version with its
  start date, value, state and source. The ISR scale has its own form, one row per
  bracket (from, to, fixed amount, rate, over), stored as the JSON value of Appendix B
  (our design).
- **R15.** A version that a confirmed payslip used cannot be changed or deleted; the
  error says how many confirmed payslips used it. To correct a figure, add a new version
  and correct the payslips (section J) (our design).
- **R16.** Saving a new version whose start date is on or before the end of a period
  that already has confirmed payslips shows a warning with the number of those payslips
  and a button to list them; it does not change them (our design).
- **R17.** A module update adds new shipped versions but never overwrites or deletes a
  version that a user created or changed; when a shipped version and a user's version
  have the same start date, the user's stays and the update logs a warning (our design).
- **R18.** Each payslip keeps a snapshot of the figures it used: code, name, value as
  text, version start date, state and source (our design; for H12 and audits).

### C. Legal and setup decisions

Where the official sources are clear, the rule is built in and its figures are editable
(section B). Where the sources disagree or leave a point open, the business decides,
with its own accountant or lawyer, by choosing one of the neutral options below.
**Nothing is pre-selected and no option is applied silently.**

- **R19.** The module ships the decisions of the table below. Each decision has a code,
  a question, its options (each with its source or its basis), and the condition under
  which a payslip needs it.
- **R20.** A payroll manager answers a decision for a company by choosing one option and
  giving: the date from which it applies, the name and role of the person who advised it
  (free text, for example "Contador externo"), and optional notes and attachment. The
  module records the user and the moment. Answers are never edited: a new answer with a
  later start date replaces the old one from that date, and the history stays readable.
- **R21.** When a payslip needs a decision (the "needed when" column) and the company
  has no answer in force on the payslip's lookup date (R10), the computation stops with
  D-E4, naming every unanswered decision the payslip needs (R13). A payslip that needs
  none of them computes without any answer: Example A of the survey computes on a fresh
  company with no decision recorded.
- **R22.** Each payslip keeps the list of the decision answers it used (code, option,
  start date, who chose it).
- **R23.** Answering or replacing a decision does not change confirmed payslips (as R16,
  with the same warning listing payslips of later periods that used another answer).
- **R24.** Decisions and their answers are readable by payroll officers and editable
  only by payroll managers; other users cannot read them.
- **R25.** The decisions page shows, for each decision, whether the company has answered
  it, the option in force, and how many draft payslips are stopped because it is
  unanswered (our design).
- **R26.** The answer form lists the options in the order of the table, each with its
  source or basis; none is pre-selected, and the form cannot be saved without an option,
  a start date and an adviser (our design).
- **R27.** Later modules (H4–H12) add their own decisions with the same mechanism and
  the same rule: nothing applied silently (R104).

| Code | Question (in Spanish in the UI: Appendix D)                                                                          | Options and their source or basis                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          | Needed when                                                                                |
| ---- | -------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| D1   | How is a monthly salary paid for part of a month (hire, exit, salary change, unpaid leave)?                          | **horas**: monthly salary × paid scheduled hours ÷ scheduled hours of the month (CT art. 192: salary pays the work done; holidays are paid rest, art. 165) [S9]. **dias_2383**: monthly salary ÷ 23.83 × working days paid, Monday–Friday counting 1 and Saturday 0.5, at most the monthly salary (Reg. 258-93 art. 32 d daily rate; 23.83 = 5.5 days × 52 ÷ 12 [inferred]) [S9]. **dias_calendario**: monthly salary × calendar days paid ÷ days in the month (no official source found; market practice, our judgement). | the employee is not employed for the whole month, or leave reduces the paid time (R61–R66) |
| D2   | Is there a minimum contribution base (Ley 87-01 art. 57: the minimum contributory salary is one legal minimum wage)? | **siempre**: if the month's TSS base is below the company's minimum wage (R30), SFS, AFP and SRL are computed on that minimum (art. 57, literal reading) [S6]. **proporcional**: the minimum is reduced in the proportion of the part-time hours and of the part of the month worked (our reading of art. 57 with CNS-01-2025 sixth point on part time) [S6, S7]. **ninguno**: the payroll uses the actual base and leaves the minimum to TSS's notice (art. 57 does not say who applies it) [S6].                         | the TSS base of the month is above zero and below the company's minimum wage               |
| D3   | What does the employer pay for days of sick leave?                                                                   | **nada**: no salary for the days of leave (CT art. 50 and art. 51.6: suspension frees the employer from paying; Ley 87-01 art. 131: SFS pays a subsidy from the 4th day) [S6, S9]. **tres_dias**: the employer pays the first 3 days, not covered by the subsidy, and nothing after (Ley 87-01 art. 131) [S6]. **completo**: the employer pays the full salary (CT art. 50 allows a contract or collective agreement to say so) [S9].                                                                                      | the period has sick leave                                                                  |
| D4   | What does the employer pay during maternity leave?                                                                   | **nada**: Ley 87-01 art. 132: the SFS maternity subsidy of 14 weeks frees the employer from paying the salary of CT art. 239 [S6]. **mitad**: CT art. 239: the employer pays half the salary and the social insurer the other half [S9]. **completo**: the employer pays the full salary (company policy, CT art. 50) [S9].                                                                                                                                                                                                | the period has maternity leave                                                             |
| D5   | Does the charge for additional dependants reduce the ISR base?                                                       | **no**: DGII's IR-3 guide excludes only the AFP and SFS contributions from the base [S14]. **si**: the charge is a health-insurance (SFS) per capita that TSS deducts from the worker [S4, S5].                                                                                                                                                                                                                                                                                                                            | the employee has additional dependants in the month                                        |
| D6   | How is ISR withheld in a month with irregular pay (incentives, bonuses, overtime)?                                   | **anualizar_todo**: the month's taxable pay, irregular items included, × 12, scale, ÷ 12 (Reg. 139-98 art. 65 and its paragraph: other payments are added to the salary for the month's withholding) [S16]. **marginal**: regular pay is annualised as before; the irregular items add tax(12 × regular + irregular) − tax(12 × regular) in the month (same article, read as taxing the one-off amount once) [S16].                                                                                                        | the payslip has a taxable pay item marked irregular (R38)                                  |
| D7   | Is statutory vacation pay part of the TSS salary?                                                                    | **si**: TSS FAQ, definition of "Salario cotizable para la Seguridad Social" (ordinary salary + commissions + statutory vacation) [S1]. **no**: TSS FAQ, definition of "Otras remuneraciones", which also lists statutory vacation [S1].                                                                                                                                                                                                                                                                                    | the payslip has the vacation pay item (H7)                                                 |
| D8   | How is an education-expense credit notified by DGII (IR-18) given to the employee?                                   | **compensar**: it reduces the employee's ISR withholding month by month until used up (DGII Guía 25; Ley 179-09 as amended by Ley 30-26 art. 26) [S18, S13]. **reembolsar**: it is paid in full on the next payslip as a non-taxable refund ("el empleador reembolsará", Guía 25) [S18].                                                                                                                                                                                                                                   | the employee has an education credit with a balance                                        |
| D9   | How are other employers' pay amounts added to the ISR base when this company is the single withholding agent?        | **tal_cual**: the amount reported by the other employer is added as it is (TSS FAQ, field "Remuneraciones pagadas por otros agentes"; Reg. 139-98 art. 73) [S1, S16]. **neto_tss**: the employee's SFS and AFP on that amount, at the rates and caps in force, are deducted first (DGII IR-3 guide: the base excludes AFP and SFS) [S14].                                                                                                                                                                                  | the employee has other employers' pay in the month                                         |
| D10  | When are TSS contributions and ISR withheld in fortnightly pay? (an operating choice, not a legal one; our design)   | **proporcional**: the first fortnight withholds half of the month projected from it; the second withholds the rest of the month (R57). **segunda_quincena**: the first fortnight withholds nothing; the second withholds the whole month (R58).                                                                                                                                                                                                                                                                            | the payslip uses the fortnightly structure                                                 |

Points the survey listed in §8 and this spec settles without a decision, because an
official source is clear: the SRL cap is 4 SMN, as applied by TSS (CNSS Res. 151-10,
quoted in the official consolidated text of Ley 87-01 under art. 201; TSS notices and
FAQ) [S1, S2, S6]; the ISR scale's fixed amounts are DGII's published ones (79,776.00,
not the arithmetic 79,774.80) [S11, S12]; a balance in favour from IR-13 reduces the
month's ISR (TSS FAQ, field "Saldo a favor del período") [S1]. Points outside H3
(Christmas salary, holiday pay, profit sharing, severance, file layouts) stay with their
H-items.

### D. Company and employee data

- **R28.** Identity of an employee, using Community fields: **cédula**
  (`identification_id`), **NSS** (`ssnid`) and **pasaporte** (`passport_id`). A cédula
  is 11 digits, stored without dashes. Its check digit is the check of
  `stdnum.do.cedula` (`python-stdnum` is already a requirement of Community) [S27]; a
  cédula that fails it is still used, with a warning (R70): TSS's own templates do not
  check the digit, keep a list of real cédulas that fail it, and accept TSS's
  identifiers for foreigners as cédulas (`l10n_do_payroll_filings` R48 and Q2; issue
  #333). The NSS is kept as digits; H3 does not check its length (our design; H4 checks
  it against the TSS layout).
- **R29.** **Tamaño de la empresa (CNS)**: the company's size tier as a dated company
  figure (`DO_COMPANY_SIZE`, values `grande`, `mediana`, `pequena`, `micro`). The setup
  page explains the CNS-01-2025 criteria (workers or gross annual sales; the higher tier
  wins when they differ) [official, S7]; the user chooses, the module does not compute
  the tier (our design).
- **R30.** **Sector salarial**: `privado_no_sectorizado` (default on install, shown on
  the setup page) uses the minimum wage of the company's tier from Appendix A;
  `otro_sector` uses the company figure `DO_MIN_WAGE_COMPANY`, which the payroll manager
  enters with its source (for free zones, security firms and other sectorised
  resolutions). This minimum is "the company's minimum wage" in R71 and D2.
- **R31.** **Tasa SRL**: the company's total SRL rate in percent (1 % fixed plus the
  0.10–0.30 % assigned for its risk class [official, S1]), as a dated company figure
  `DO_SRL_RATE`. Nothing is shipped: a payslip of a company without it stops with D-E2.
- **R32.** **Cotiza a la Seguridad Social** on the employee, default yes. "No" is for a
  foreign worker without legal residence, who is registered with TSS and pays ISR and
  INFOTEP but no SFS, AFP or SRL (TSS FAQ q.22) [official, S1]. For such an employee the
  SFS, AFP and SRL lines are zero and the payslip shows an information line (R74).
- **R33.** **Dependientes adicionales**: a list on the employee, readable and editable
  only by payroll officers and managers: name, relationship (parent, parent-in-law,
  child over 21 or over 18 and not studying, other), start date, end date [official, S1
  q.30]. The month's count is the number of dependants whose dates cover the payslip's
  lookup date.
- **R34.** **Agente de retención del ISR**, a dated list on the employee (payroll users
  only). Each row is one of: `unico_empleador` (only this employer; the situation when
  the list is empty, which is a fact, not a legal choice); `esta_empresa` (this company
  is the single withholding agent; the row lists the other employers' RNC, name and
  monthly pay from the employee's IR-10); `otro_agente` (another employer is the single
  agent; the row has its RNC). Reg. 139-98 art. 73 and DGII's single-agent guide
  [official, S16, S19].
- **R35.** **Créditos de ISR**, a list on the employee (payroll users only): type
  (`saldo_favor_ir13` or `gastos_educativos_ir18`), amount, date notified, DGII
  reference, and the remaining balance, computed from the confirmed payslips that used
  it.
- **R36.** On a version (`hr.version`), the module adds: **Motivo de excepción al
  salario mínimo** (text, editable only by payroll managers; R71) and **Tipo de ingreso
  TSS** (selection, empty by default; values and labels come with H4, see survey §8.15).

### E. Pay items and what each counts for

- **R37.** Each salary rule that pays something carries these flags (our design, values
  from the sources in the table): counts for the **TSS base**, for the **INFOTEP base**,
  is **ISR-taxable** or **ISR-exempt**, is **irregular** (for D6), counts as **ordinary
  salary** (for H5 and H8), and its **TSS-file field** (for H4).
- **R38.** The shipped pay items, with their codes, are:

| Code       | Name in the UI (Spanish)                          | TSS base | INFOTEP base | ISR              | Irregular | Ordinary salary | TSS-file field                    | Source                                   |
| ---------- | ------------------------------------------------- | -------- | ------------ | ---------------- | --------- | --------------- | --------------------------------- | ---------------------------------------- |
| `DO_SAL`   | Salario                                           | yes      | yes          | taxable          | no        | yes             | salario cotizable / ISR / INFOTEP | TSS FAQ q.20 [S1]                        |
| `DO_COM`   | Comisiones                                        | yes      | yes          | taxable          | no        | yes             | salario cotizable / ISR / INFOTEP | TSS FAQ q.20 [S1]                        |
| `DO_INC`   | Incentivos y bonos                                | no       | no           | taxable          | yes       | no              | otras remuneraciones              | TSS FAQ q.20 [S1]                        |
| `DO_HEX`   | Horas extraordinarias (amount typed; H6 computes) | no       | no           | taxable          | yes       | no              | otras remuneraciones              | TSS FAQ q.20 [S1]                        |
| `DO_VAC`   | Vacaciones (H7 computes)                          | D7       | no           | taxable          | no        | yes             | D7                                | TSS FAQ q.20 [S1]                        |
| `DO_BVAC`  | Bono vacacional                                   | no       | no           | taxable          | yes       | no              | otras remuneraciones              | TSS FAQ q.20 [S1]                        |
| `DO_OTR`   | Otras remuneraciones gravadas                     | no       | no           | taxable          | yes       | no              | otras remuneraciones              | TSS FAQ q.20 [S1]                        |
| `DO_VIAT`  | Viáticos                                          | no       | no           | exempt           | no        | no              | ingresos exentos, code 02         | TSS FAQ q.20; CTrib art. 299 l [S1, S17] |
| `DO_REEMB` | Reembolso de crédito educativo (D8 `reembolsar`)  | no       | no           | outside the base | no        | no              | none                              | Guía 25 [S18]                            |
| `DO_ANT`   | Anticipo de salario (deduction)                   | —        | —            | —                | —         | —               | none                              | CT art. 201.3 [S9]                       |
| `DO_DESC`  | Otros descuentos (deduction)                      | —        | —            | —                | —         | —               | none                              | CT art. 201 [S9]                         |

Christmas salary, profit sharing, notice and severance are added by H5, H10 and H8 with
the same flags; this spec reserves their codes `DO_NAV`, `DO_BONIF`, `DO_PREAV` and
`DO_CES`.

- **R39.** `DO_SAL` is computed from the version's wage (R43, R61); the other earnings
  are payslip inputs typed by the payroll officer or filled by later H-items, with the
  same codes.
- **R40.** The payslip shows these totals as lines (our design): **Total devengado**
  (all earnings), **Base TSS**, **Base INFOTEP**, **Base ISR del mes**, **Total
  descuentos**, **Neto a pagar**, and **Costo patronal** (employer contributions).
- **R41.** A company may add pay items; the form requires every flag of R37 to be set
  before the rule can be used in a structure (our design: no item without a known tax
  treatment).
- **R42.** A typed input whose code is not in the payslip's structure is refused when
  the payslip is computed, naming the code (our design). Its test uses a code that no
  module of the suite defines: a reserved code of R101 is accepted once the module that
  defines it is installed, so a test with it fails when the modules run together (issue
  #347).

### F. Monthly computation

The month is a calendar month. Every amount below is rounded half up to the cent on its
own line (our design; the survey found no source on rounding). Rates and caps come from
the figures of Appendix A at the lookup date (R10).

- **R43.** **Salary** `DO_SAL` = the version's monthly wage for a full month; for part
  of a month see section H.
- **R44.** **TSS base** = sum of the items flagged for it, after D2 when it applies.
  **INFOTEP base** = sum of the items flagged for it (never raised by D2).
- **R45.** **Employee contributions**: SFS = min(TSS base, SFS cap) × employee SFS rate;
  AFP = min(TSS base, AFP cap) × employee AFP rate. Caps: SFS 10 × SMN, AFP 20 × SMN
  (Ley 87-01 arts. 57 and 143) [official, S6, S2]. Caps are monthly and are not prorated
  for part of a month (our design; Q2).
- **R46.** **Employer contributions**: SFS = min(TSS base, SFS cap) × employer SFS rate;
  AFP = min(TSS base, AFP cap) × employer AFP rate; SRL = min(TSS base, 4 × SMN) ×
  company SRL rate; INFOTEP = INFOTEP base × 1 % (Ley 116-80 art. 24 a, as quoted in
  S22). INFOTEP has no cap (no source gives one; survey §8.6). They are payslip lines of
  the category "Aportes del empleador", not deducted from net pay.
- **R47.** For an employee who does not contribute (R32), SFS, AFP and SRL (employee and
  employer) are zero; INFOTEP and ISR are computed.
- **R48.** **Additional dependants**: deduction = number of dependants (R33) × the
  figure `DO_DEP_ADIC` at the lookup date. With D5 = `si` it reduces the ISR base.
- **R49.** **ISR base of the month** = ISR-taxable items + other employers' pay (R50) −
  employee SFS − employee AFP [− dependants' charge if D5 = `si`]. Exempt items are not
  in it.
- **R50.** **Single withholding agent** (R34): with `esta_empresa`, the other employers'
  monthly pay of the row in force is added to the ISR base, as entered or net of SFS and
  AFP per D9; a payslip input `DO_OTROS_EMPL` replaces it for one month when typed. With
  `otro_agente`, the ISR line is zero and the payslip shows the agent's RNC.
- **R51.** **ISR of the month**: with no irregular items, or with D6 = `anualizar_todo`:
  annual = 12 × ISR base; tax = the scale at the lookup date applied to annual (Appendix
  B), unrounded; ISR = round(tax ÷ 12). With D6 = `marginal`: regular base R = ISR base
  without irregular items; ISR = round(tax(12 × R) ÷ 12 + tax(12 × R + irregular) −
  tax(12 × R)). In the scale, "the excess over X.01" is computed as the excess over X,
  the top of the previous bracket [inferred: DGII's fixed amounts match this, S11, S12].
  A negative ISR base gives ISR 0.00.
- **R52.** **Credits** (R35): the month's ISR is first reduced by the balance-in-favour
  credits, oldest first, up to the ISR of the month; then by education credits if D8 =
  `compensar`, the same way. With D8 = `reembolsar`, the remaining education credit is
  paid once as `DO_REEMB`. The payslip shows the ISR before credits, each credit applied
  and the ISR withheld. Balances carry to the next months.
- **R53.** **Net pay** = total earnings − employee SFS − employee AFP − dependants'
  charge − ISR withheld − other deductions.
- **R54.** The shipped rule order is: earnings, bases, employee SFS and AFP, dependants,
  ISR base, ISR, credits, other deductions, net, employer contributions (our design).
- **R55.** All monthly results of examples A, B and C of the survey are reproduced
  exactly (acceptance tests 1–5).

### G. Fortnightly pay

- **R56.** The fortnightly structure is used for versions whose pay schedule is
  `bi-monthly` (we read OCA's `bi-monthly` as twice a month and `bi-weekly` as every two
  weeks [inferred from their labels, S24]). Its periods are the 1st to the 15th and the
  16th to the last day of a calendar month. A payslip whose dates are not one of those
  two periods is refused (D-E5). Other pay schedules are refused by both structures (our
  design: weekly pay is out of scope, survey Q3).
- **R57.** With D10 = `proporcional`: the **first fortnight** pays salary = monthly wage
  ÷ 2 (prorated as in section H if the employee is not employed for the whole fortnight,
  using that fortnight's own hours or days) plus its inputs. Each contribution, the
  dependants' charge and ISR of the first fortnight = round(A ÷ 2), where A is the
  amount the monthly computation of section F gives for bases equal to twice the first
  fortnight's bases. The **second fortnight** computes the whole month as section F
  would (salary prorated over the month, all the month's inputs from both fortnights,
  credits, other employers' pay) and pays or withholds the month's amount minus what the
  first fortnight paid or withheld.
- **R58.** With D10 = `segunda_quincena`: the first fortnight pays its salary and inputs
  with no contribution, charge or ISR; the second computes the month as in R57 and
  withholds all of it.
- **R59.** For each employee and month, the sum of the two fortnightly payslips equals,
  line by line (earnings, employee and employer contributions, dependants, ISR, credits,
  net), the monthly payslip for the same data. Tests 14–16 check it.
- **R60.** The second fortnight cannot be computed while the same employee's first
  fortnight of that month is in draft; the message names it (our design). If the
  employee had no first-fortnight payslip (hired on the 16th or later), the second
  fortnight is the whole month.

### H. Part of a month, salary changes and leave

- **R61.** **Hire and exit**: when the employee's versions cover only part of the month
  (contract start after the 1st, or end before the last day), `DO_SAL` is prorated with
  the D1 answer. Worked days come from `payroll_worked_days_fix`, bounded by the
  employment dates.
- **R62.** **Salary change in the month**: each version's wage is prorated over the days
  it covers, with D1, and the parts are summed into `DO_SAL` with one line per version.
  Contributions, caps, dependants and ISR are computed once on the month's totals, not
  per version (our design).
- **R63.** **Unpaid leave** ("Licencia sin disfrute de sueldo") reduces the paid time of
  the month; `DO_SAL` is prorated with D1 over the remaining paid time.
- **R64.** The module ships three leave types: **Licencia sin disfrute de sueldo**,
  **Licencia médica** and **Licencia por maternidad**, each with a work-entry code
  (`DO_LV`, `DO_LD`, `DO_LM`) that the rules read from the worked days, and a field "TSS
  change code" (`LV`, `LD`, `LM`) for H4 [official: the change codes of the TSS
  instructivo, survey §3.1].
- **R65.** **Sick leave**: paid time is reduced according to D3: `nada` removes all the
  leave's scheduled hours; `tres_dias` removes those after the first 3 calendar days of
  each leave; `completo` removes none. The subsidy paid by SFS is not part of the
  payslip (our design: it is not paid by the employer).
- **R66.** **Maternity leave**: according to D4, the employer pays nothing, half or all
  of the salary of the leave's time; the half is a separate line "Salario durante
  licencia de maternidad (50 %)" in the TSS base (our design).
- **R67.** **Minimum contribution base**: when the month's TSS base is above zero and
  below the company's minimum wage, D2 applies: `siempre` uses the minimum as the base
  for SFS, AFP and SRL; `proporcional` uses minimum × (version's weekly hours ÷ 44, at
  most 1) × (paid scheduled hours ÷ scheduled hours of the month) when that is higher
  than the base; `ninguno` keeps the base. A month whose TSS base is zero because of
  leave or suspension has no contributions and needs no D2 answer (our design: CT art.
  50; TSS learns of the leave through the change file, H4).
- **R68.** A payslip with zero earnings and zero deductions can be confirmed (for
  example a whole month of maternity leave with D4 = `nada`); it posts no entry.

### I. Checks

Each payslip has a list of **comprobaciones** (checks): a severity (`error`, `aviso` or
`información`), a code and a message in Spanish (Appendix D). Errors stop confirmation;
warnings and information do not. The list is refreshed on every computation and shown on
the payslip and, summed up, on the pay run.

- **R69.** Missing figure or decision: the computation stops (R11, R21); no payslip is
  left half computed.
- **R70.** **Identity**: an employee with none of cédula, NSS or passport → error D-C1.
  A cédula that is not 11 digits, or has anything but digits once dashes and spaces are
  taken out (R28) → error D-C2. An 11-digit cédula whose check digit fails → warning
  D-C10, which names the employee and asks to compare the number with the identity
  document; the payslip can be confirmed (issue #333). A cédula but no NSS → warning
  D-C3 (TSS can identify the worker by cédula, survey §3.1). Only a passport and
  "cotiza" = yes → warning D-C4 (a foreign worker with legal residence has an NSS, TSS
  FAQ q.21) [S1].
- **R71.** **Minimum wage**: for a version with 30 or more weekly hours (its working
  schedule), the monthly wage is compared with the company's minimum wage in force on
  the version's start date when the version is saved, and on the payslip's lookup date
  when a payslip is computed. For fewer than 30 hours (part time, at most 29 hours a
  week), the minimum is the monthly minimum ÷ 23.83 ÷ 8 × weekly hours × 52 ÷ 12
  (CNS-01-2025 sixth point gives the hourly minimum; the monthly equivalent is our
  design) [S7]. Below it: a warning banner on the version form, and error D-C5 on the
  payslip unless the version has a **Motivo de excepción al salario mínimo** (R36), in
  which case information D-C6 shows the reason.
- **R72.** **Negative net pay** → error D-C7 with the amount; the officer must reduce
  the deductions typed (our design: the module never carries a negative net to another
  month).
- **R73.** **Duplicate**: a second payslip of the same employee, structure type and
  period, when the first is confirmed and not refunded → error D-C8 (our design).
- **R74.** Every provisional or past-review figure used gives warning D-W1 or D-W2; an
  employee who does not contribute gives information D-I1; `otro_agente` gives
  information D-I2 with the agent's RNC.
- **R75.** The pay run shows the number of payslips with errors and warnings, and a
  button that lists them. Confirming a run confirms the payslips without errors and
  lists the others (our design).

### J. Confirmed and paid payslips; corrections

- **R76.** A confirmed payslip (`done`) cannot be changed: its lines, inputs, worked
  days, dates, employee, version, structure and amounts are read-only for every user,
  whatever OCA's "allow edit payslip lines" setting says. Only the note, the "paid"
  flag, the links to its entry and to its refund, and the chatter can change.
- **R77.** A confirmed payslip cannot go back to draft. It can be cancelled only if its
  net pay line is not reconciled (not paid) and OCA's "allow cancelling payslips" is on;
  otherwise the only way is a refund (R79). The error is D-E6.
- **R78.** On confirmation the payslip stores a **huella** (fingerprint): the SHA-256 of
  its employee, dates, structure and, for each line ordered by sequence and code, code,
  quantity, rate, amount and total. The button **Verificar integridad** on a payslip,
  and a daily scheduled check of the last 13 months, recompute it; a mismatch adds error
  D-C9 to the payslip, posts a message in its chatter and is listed under **Nómina ›
  Informes › Nóminas alteradas** (our design: this catches changes made outside the user
  interface).
- **R79.** **Correction** of a confirmed payslip: a payroll manager uses **Reversar**
  (OCA's refund), giving a required reason. The refund payslip has the opposite amounts,
  is confirmed at once and posts the reversing entry (`payroll_account`). The original
  is marked "reversada" with a link. Then **Crear nómina corregida** creates a draft
  payslip for the same employee, period and structure, linked as "corrige a" the
  original; R73 ignores refunded payslips. The corrected payslip is computed from the
  current data and decisions in force for the period.
- **R80.** When the original's net pay was paid, the employee's balance on the net-pay
  account after the refund and the corrected payslip equals the corrected net minus the
  net already paid (test 33).
- **R81.** Refunds and corrected payslips carry the same snapshot (R18, R22) and checks
  as any payslip. Only payroll managers can refund.

### K. Accounting

- **R82.** Each shipped rule has the debit and credit accounts of Appendix C, found in
  the company's `l10n_do` chart by the template codes; a company can change them. A rule
  with no account on a company whose chart lacks the code stops the confirmation with
  D-E7, naming the rule and the code (our design).
- **R83.** The partner of each move line is chosen by the rule, not by the account type
  (our design; `payroll_account` alone puts the employee on current liabilities and the
  register's partner on payables, survey §3.4): net pay → the employee's work contact;
  TSS lines (employee and employer SFS, AFP, SRL, dependants' charge, INFOTEP) → the TSS
  partner of the setup page; ISR → the DGII partner; expense lines → no partner.
- **R84.** Analytic distribution goes on expense lines only, never on liability lines
  (our design [inferred]: `payroll_account` puts the same analytic on both sides of a
  line, so the analytic account would net to zero). It comes from, in order: the
  version's analytic account (`payroll_account`), the analytic account of the employee's
  department (a new field on the department, our design), the rule's analytic account.
- **R85.** The entry's label and lines never include the employee's wage in the text;
  the reference is the payslip number (our design).
- **R86.** The default **posting mode** is one entry per payslip, as `payroll_account`
  does. A company can choose **one entry per pay run**: confirming the run posts one
  entry dated the run's end date, with lines grouped by account, partner and analytic
  distribution, so that expense and liability totals do not show each employee's gross
  pay (net pay keeps one line per employee). A refund always posts its own entry.
- **R87.** The TSS notice and its payment, and the DGII payment, are not posted by this
  module; the liability accounts of Appendix C hold the amounts until they are paid (H4,
  H12).
- **R88.** The setup page creates, if missing, a partner "Tesorería de la Seguridad
  Social" and a partner "Dirección General de Impuestos Internos", with no tax ID; the
  user adds it (our design: no identifier is shipped). INFOTEP lines use the TSS
  partner, because TSS collects INFOTEP [official, survey §2.2].

### L. Privacy and access

Built on the groups that exist (Community: `hr.group_hr_user` and `hr.group_hr_manager`;
OCA `payroll`: `group_payroll_user`, which implies both HR groups, and
`group_payroll_manager`; Community accounting groups) [S23, S24].

- **R89.** An **ordinary HR user** (`hr.group_hr_user` only) sees employee identity data
  as Community allows (cédula, NSS), but not the wage (Community restricts it to HR
  administrators), no payslip, pay run, pay-item input, dependants list, withholding
  agent list, ISR credits, decision or payroll setting. Attempts raise an access error.
- **R90.** An **accountant** without a payroll group cannot open payslips, runs, inputs
  or the employee payroll data of R33–R35. Journal entries are visible as for any
  accountant: with one entry per payslip they show each employee's amounts; with one
  entry per run (R86) they show totals by account and department and net pay per
  employee. The setup page says this next to the posting mode (our design: the
  accountant needs the entries; the company chooses how much they reveal).
- **R91.** An **employee** with no HR or payroll group sees nothing of payroll in the
  back office; access to their own payslips is H11.
- **R92.** A **payroll officer** sees the payslips that OCA's record rules allow (their
  own, those of employees without a department, and those of departments they manage),
  computes and confirms them, reads figures and decisions, and cannot change figures,
  decisions, the setup page or shipped rules, refund, or set a minimum-wage exception. A
  **payroll manager** can do all of that for every payslip of their companies.
- **R93.** Payroll data of R33–R36 follows the company's multi-company rules; figures
  with a company are visible only in that company.
- **R94.** The payslip PDF and payslip email are available to payroll officers and
  managers only (H11 adds the employee's own access).

### M. The payslip document ("Volante de pago")

No source found prescribes its content (survey §8.14); the layout is our design.

- **R95.** The PDF, in Spanish, shows: company name and RNC; employee name, cédula or
  passport, NSS, job position, department and hire date; period, pay date and payslip
  number; for a fortnight, which fortnight; earnings with their amounts; deductions
  (SFS, AFP, additional dependants, ISR before credits, each credit, ISR withheld,
  others); net pay in figures; and, for a corrected payslip, the number of the payslip
  it corrects. It does not show employer contributions, figures or decisions (they are
  on the payslip form for payroll users).
- **R96.** A refund prints as "Reverso del volante <number>" with the opposite amounts.
- **R97.** The report has a stable XML id, `l10n_do_payroll.report_volante_pago`, and
  its template has named blocks (`header`, `earnings`, `deductions`, `footer`) that
  later modules can extend.

### N. What later items build on

H3 does not build H4–H12. It provides, with stable names, what they need (our design):

- **R98.** On each confirmed payslip, stored per payslip: TSS base, INFOTEP base, ISR
  base, ISR before credits, credits applied by type, ISR withheld, other employers' pay,
  single-agent RNC (for `otro_agente`), exempt income by TSS-file code, "other pay"
  total, number of additional dependants and their charge, and the employee's identity
  document type and number used (H4, H12).
- **R99.** The flags of R37 on every rule, and a helper on the payslip that returns, for
  any date range, the sum of an employee's confirmed lines of the rules flagged as
  ordinary salary (H5, H8).
- **R100.** Helpers on the version: hourly rate = monthly wage ÷ 23.83 ÷ hours of the
  normal working day, and daily rate = monthly wage ÷ 23.83 (Reg. 258-93 arts. 32 d and
  34 d) [S9]; and the employee's service start date across consecutive versions (H6, H7,
  H8, H10).
- **R101.** Reserved input codes for H6 (`DO_HEX35`, `DO_HEX100`, `DO_NOCT`,
  `DO_FERIADO`) and pay-item codes for H5, H8, H10 (R38), accepted by the structures as
  inputs with the flags of R37 once those modules define them.
- **R102.** Leave types carry the TSS change code (R64); the vacation leave type of H7
  uses `VC`.
- **R103.** The net-pay move line of each payslip has the employee's work contact as
  partner and the account of the `DO_NETO` rule (H9 pays from it).
- **R104.** The figure lookup (R11) and the decision lookup (R21) are public methods
  that later modules call for their own figures and decisions (for example the
  Christmas-salary cap of H5).

### O. Language and tests

- **R105.** All user-visible text is written in English in the source and translated in
  a complete Spanish (`es`) translation shipped with the module; the Spanish texts of
  Appendix D are the ones the translation uses. Codes (`DO_SAL`, `D1`…) are not
  translated.
- **R106.** Tests use the fixtures of "Acceptance tests", run without network access,
  and cite the requirement they cover. Money tests compare amounts to the cent.

## Data

New data, in our own terms (the implementation chooses model names under the
`l10n_do_payroll` prefix, `standards/naming.md`):

- **Figure version extras** on `base.time.parameter.version`: end date, state, source
  reference, source URL, review date, note, and the count of confirmed payslips that
  used it (R8, R15).
- **Decision** (shipped, per code): code, question, options with their source text,
  condition. **Decision answer** (per company): decision, option, start date, adviser
  name and role, notes, attachment, user, moment (R19–R24).
- **Company**: TSS partner, DGII partner, payroll journal, posting mode, salary sector
  (R30, R86, R88); the size tier, SRL rate and sector minimum wage are company figures.
- **Department**: analytic account (R84).
- **Employee**: "cotiza a la Seguridad Social" (R32); additional dependants (R33);
  withholding-agent rows with other employers (R34); ISR credits (R35).
- **Version** (`hr.version`): minimum-wage exception reason; TSS income type (R36).
- **Salary rule** (`hr.salary.rule`): the flags of R37; the partner source of R83.
- **Leave type** (`hr.leave.type`): TSS change code (R64).
- **Payslip** (`hr.payslip`): checks (R69–R75); figure snapshot (R18); decision answers
  used (R22); fingerprint and its last check (R78); "corrige a" link and refund reason
  (R79); the stored values of R98.

## Acceptance tests

### Fixtures (shared)

Unless a test says otherwise:

- Company **"Prueba Nómina SRL"**, RNC `199000013` (fictional), country Dominican
  Republic, currency DOP, chart `l10n_do`, posting mode one entry per payslip. Figures
  of Appendix A loaded; company figures: `DO_COMPANY_SIZE` = `mediana` from 2025-01-01;
  `DO_SRL_RATE` = 1.10 from 2025-01-01. Sector `privado_no_sectorizado`. Partners
  "Tesorería de la Seguridad Social" and "Dirección General de Impuestos Internos" (no
  tax ID). No decision answered.
- Departments **Ventas** (analytic account "Ventas"; its manager is the employee linked
  to the payroll officer user, so that OCA's officer rule lets that user see Ventas
  payslips) and **Administración** (analytic account "Administración").
- Schedule "Jornada RD 44 horas" (R4) with the 2026 holidays (Appendix A.4).
- **Ana Ficticia Pérez**: cédula `99900000011`, NSS `199000021`, department Ventas;
  version from 2025-01-01, wage 60,000.00, monthly, structure "Nómina mensual RD".
- **Bruno Inventado Gómez**: cédula `99900000029`, NSS `199000031`, department
  Administración; version from 2025-01-01, wage 300,000.00, monthly.
- **Carla Ejemplo Díaz**: cédula `99900000037`, department Ventas; version from
  2025-01-01, wage 25,000.00. **Darío Muestra Peña**: cédula `99900000045`, wage
  40,000.00. Carla's NSS is `199000064`, Darío's `199000072` (fictional).
- Users: **payroll manager** (`payroll.group_payroll_manager`), **payroll officer**
  (`payroll.group_payroll_user`), **HR user** (`hr.group_hr_user` only), **accountant**
  (`account.group_account_user` only), and **Ana's user** (internal user, no HR group,
  linked to Ana).

"March 2026" means a monthly payslip from 2026-03-01 to 2026-03-31. Amounts are in RD$.
"SFS/AFP" without "employer" means the employee's.

### Monthly computation (survey examples A, B, C)

1. (R21, R43–R46, R51, R53, R55, R98) **Example A.** Ana, March 2026, no decision
   answered: SFS 1,824.00; AFP 1,722.00; ISR base 56,454.00; ISR 3,486.65; net
   52,967.35; employer SFS 4,254.00; employer AFP 4,260.00; SRL 660.00; INFOTEP 600.00;
   employer cost 9,774.00. No check of severity error or warning.
2. (R45, R46, R51, R55) **Example B.** Bruno, March 2026: SFS 7,059.79 (on 232,230.00);
   AFP 8,610.00; ISR base 284,330.21; ISR 59,665.49; net 224,664.72; employer SFS
   16,465.11; employer AFP 21,300.00; SRL 1,021.81 (on 92,892.00); INFOTEP 3,000.00.
3. (R45, R46, R10) Bruno, May 2025 (SMN 21,674.80): SFS 6,589.14 (on 216,748.00); AFP
   8,610.00; ISR 59,783.15; net 225,017.71; SRL 953.69 (on 86,699.20).
4. (R51, R55) **Example C.** Carla, March 2026: SFS 760.00; AFP 717.50; ISR 0.00; net
   23,522.50. Darío, March 2026: SFS 1,216.00; AFP 1,148.00; ISR 442.65; net 37,193.35.
   Darío, March 2027: ISR 0.00; net 37,636.00 (with the 2027 warning of test 8).
5. (R38, R44, R51) Ana, March 2026, input `DO_COM` 10,000.00: SFS 2,128.00; AFP
   2,009.00; ISR 5,368.45; net 60,494.55; INFOTEP 700.00. Instead, input `DO_INC`
   10,000.00 with D6 answered `anualizar_todo`: SFS 1,824.00; ISR 5,486.65; net
   60,967.35; INFOTEP 600.00; with D6 `marginal` the same ISR 5,486.65 (both in the 20 %
   bracket).

### Dated figures

6. (R11, R13, R14) Ana, March 2025: computing stops with one message naming `DO_SMN`,
   `DO_MIN_WAGE_MEDIUM` and their date 01/03/2025 (no version before 2025-04-01) and the
   menu where to add them; no line is created. After the payroll manager adds `DO_SMN` =
   20,000.00 and `DO_MIN_WAGE_MEDIUM` = 25,000.00 (made-up test values) from 2025-01-01,
   state `oficial`, source "prueba", the payslip computes.
7. (R8, R11) Ana, January 2028: computing stops naming `DO_ISR_ESCALA` at 01/01/2028
   (the 2027 version ends on 2027-12-31). It does not use the 2027 scale.
8. (R8, R11, R74) **Ley 30-26 scale.** Ana, March 2027: ISR 2,468.10; net 53,985.90;
   warning D-W1 naming "Escala del ISR" 2027 and its source; warning D-W2 for `DO_SMN`
   (review date 2027-02-26 passed). Then the payroll manager sets the 2027 scale to
   `oficial` and moves the SMN review date: a new computation has no warning, and Ana's
   confirmed March 2026 payslip still shows ISR 3,486.65.
9. (R11) Ana with one additional dependant from 2025-12-01, January 2027, D5 answered:
   computing stops with D-E3 for `DO_DEP_ADIC` (state `pendiente` from 2027-01-01).
10. (R15, R16) With Ana's March 2026 payslip confirmed, editing the value of the
    `DO_SFS_EMPLEADO` version of 2025-01-01 is refused, naming 1 confirmed payslip.
    Adding a version from 2026-03-01 is accepted with a warning naming 1 confirmed
    payslip in an affected period.
11. (R9, R31) A company without `DO_SRL_RATE`: computing stops naming it. With a shared
    and a company version of the same code, the company's is used.

### Decisions

12. (R20–R22, R48, D5) Ana with one additional dependant (her mother) from 2025-12-01,
    March 2026: computing stops naming D5. With D5 = `no`: deduction 1,919.78; ISR
    3,486.65; net 51,047.57. With D5 = `si` (a new answer from 2026-03-01): ISR base
    54,534.22; ISR 3,102.69; net 51,431.53; the payslip lists the D5 answer with its
    user and adviser. October 2026 with D5 = `no`: deduction 1,970.42; net 50,996.93.
13. (R21, R51, D6) Carla, March 2026, input `DO_INC` 20,000.00: computing stops naming
    D6. With `anualizar_todo`: ISR base 43,522.50; ISR 1,325.63; net 42,196.87. With
    `marginal`: ISR 0.00; net 43,522.50.

### Fortnightly pay

Ana's version uses the fortnightly structure and pay schedule `bi-monthly` from
2026-01-01.

14. (R57, R59, D10) D10 = `proporcional`, March 2026. First fortnight (1–15): salary
    30,000.00; SFS 912.00; AFP 861.00; ISR 1,743.33; net 26,483.67; employer SFS
    2,127.00, AFP 2,130.00, SRL 330.00, INFOTEP 300.00. Second fortnight (16–31): salary
    30,000.00; SFS 912.00; AFP 861.00; ISR 1,743.32; net 26,483.68. Sums equal test 1.
15. (R58, R59) D10 = `segunda_quincena`: first fortnight net 30,000.00 with no
    deduction; second: SFS 1,824.00; AFP 1,722.00; ISR 3,486.65; net 22,967.35.
16. (R57, R59) D10 = `proporcional`, input `DO_COM` 10,000.00 in the first fortnight:
    first: SFS 1,216.00; AFP 1,148.00; ISR 3,700.47. Second: SFS 912.00; AFP 861.00; ISR
    1,667.98. Sums equal test 5's commission case (SFS 2,128.00; AFP 2,009.00; ISR
    5,368.45).
17. (R56, R60) A fortnightly payslip from 2026-03-01 to 2026-03-20 is refused (D-E5).
    Computing the second fortnight while the first is in draft is refused, naming it.

### Part of a month and leave

Ana, monthly, March 2026 (192 scheduled hours, no holiday) unless stated.

18. (R61, D1) Version starting 2026-03-16: computing stops naming D1. Salary with
    `horas` 32,500.00 (104 h), net 30,579.25, employer SFS 2,304.25; with `dias_2383`
    32,731.85 (13 days), net 30,797.40; with `dias_calendario` 30,967.74 (16/31), net
    29,137.55. ISR 0.00 in all three.
19. (R61, R67, D1, D2) Version ending 2026-06-12, June 2026 (holiday 2026-06-04 counts
    as paid, 192 scheduled hours). The salary is below 27,489.60, so D2 is needed too.
    With D2 = `ninguno`: `horas` 26,250.00 (84 h), net 24,698.62; `dias_2383` 26,437.26
    (10.5 days), net 24,874.82; `dias_calendario` 24,000.00 (12/30), net 22,581.60. With
    D1 = `horas` and D2 = `proporcional` (minimum 12,026.70) the same as `ninguno`; with
    D2 = `siempre`: SFS 835.68 and AFP 788.95 (on 27,489.60), net 24,625.37.
20. (R62, D1) A second version from 2026-03-16 with wage 66,000.00: `horas`: salary
    lines 27,500.00 and 35,750.00, total 63,250.00, SFS 1,922.80, AFP 1,815.28, ISR
    4,098.23, net 55,413.69. `dias_2383`: 27,696.18 + 36,005.04 = 63,701.22, ISR
    4,183.14, net 55,753.33. `dias_calendario`: 29,032.26 + 34,064.52 = 63,096.78, ISR
    4,069.40, net 55,298.36.
21. (R63, D1) Unpaid leave 2026-03-09 to 2026-03-13: `horas` 47,500.00, ISR 1,501.16,
    net 43,191.59; `dias_2383` 47,838.86, ISR 1,548.99, net 43,462.59; `dias_calendario`
    50,322.58, ISR 1,899.53, net 45,448.98.
22. (R65, D3) D1 = `horas`; sick leave 2026-03-09 to 2026-03-13: computing stops naming
    D3. `nada`: salary 47,500.00, net 43,191.59. `tres_dias`: salary 55,000.00 (the 3
    first days paid), ISR 2,559.68, net 49,189.82. `completo`: as test 1.
23. (R66, R68, D4) Employee **María Modelo Reyes** (cédula `99900000052`, wage
    60,000.00), D1 = `horas`, on maternity leave the whole of April 2026. `nada`: no
    earnings, no contributions, net 0.00, the payslip confirms and posts no entry.
    `mitad`: salary line 30,000.00, SFS 912.00, AFP 861.00, ISR 0.00, net 28,227.00.
    `completo`: as test 1.
24. (R67, D2) **Pedro Parcial Soto** (cédula `99900000060`), schedule of 20 hours a
    week, wage 15,000.00, March 2026: computing stops naming D2. `siempre`: SFS 835.68
    and AFP 788.95 (on 27,489.60), net 13,375.37, employer SFS 1,949.01, AFP 1,951.76,
    SRL 302.39, INFOTEP 150.00. `proporcional` (minimum 12,495.27 < 15,000.00) and
    `ninguno`: SFS 456.00, AFP 430.50, net 14,113.50, employer SFS 1,063.50, AFP
    1,065.00, SRL 165.00, INFOTEP 150.00.

### ISR situations

25. (R34, R50, D9) Ana, March 2026, agent row `esta_empresa` with another employer (RNC
    `199000048`) paying 30,000.00: computing stops naming D9. `tal_cual`: ISR base
    86,454.00; ISR 10,196.44; net 46,257.56. `neto_tss`: ISR base 84,681.00; ISR
    9,753.19; net 46,700.81.
26. (R34, R50, R74) Ana with row `otro_agente` (RNC `199000048`): ISR 0.00; net
    56,454.00; information D-I2 with that RNC.
27. (R35, R52) Ana with a balance-in-favour credit (IR-13) of 5,000.00 notified
    2026-03-05: March 2026 ISR before credits 3,486.65, credit 3,486.65, ISR withheld
    0.00, net 56,454.00; April 2026 credit 1,513.35, ISR withheld 1,973.30, net
    54,480.70; May 2026 no credit.
28. (R35, R52, D8) Same with an education credit (IR-18) of 5,000.00: computing stops
    naming D8. `compensar`: as test 27. `reembolsar`: March 2026 ISR withheld 3,486.65,
    line `DO_REEMB` 5,000.00 outside every base, net 57,967.35; the entry debits
    21030401 by 5,000.00.
29. (R32, R47, R70, R74) **Frank Extranjero Lima**, passport `X0000001`, no cédula, no
    NSS, "cotiza" = no, wage 60,000.00, March 2026: SFS, AFP and SRL 0.00; INFOTEP
    600.00; ISR 4,195.85; net 55,804.15; information D-I1; no identity error.

### Checks

30. (R70) An employee with no cédula, NSS or passport: confirming fails with D-C1. With
    cédula `99900000012` (wrong check digit) and no NSS: warnings D-C10 and D-C3,
    confirm succeeds. With cédula `9990000001`, `999000000111` or `9990000AB01`:
    confirming fails with D-C2. With a valid cédula and no NSS: warning D-C3, confirm
    succeeds.
31. (R71, survey example I) A version from 2026-03-01 with wage 27,000.00 at the medium
    company: saving shows the banner; the March 2026 payslip has error D-C5 naming
    27,000.00 and 27,489.60. A version from 2026-01-15 with 27,000.00 saves without
    banner (minimum 25,656.96 then), and its February 2026 payslip has D-C5. With an
    exception reason "Contrato de aprendizaje" set by the payroll manager the error
    becomes information D-C6; a payroll officer cannot set that reason. Pedro's 20-hour
    version with wage 12,000.00 shows D-C5 with the minimum 12,497.02.
32. (R72) Carla, March 2026, input `DO_ANT` 30,000.00: net −6,477.50; confirming fails
    with D-C7.

### Locks and corrections

33. (R76–R81) Ana's March 2026 payslip computed with a wrong wage of 50,000.00: SFS
    1,520.00, AFP 1,435.00, ISR 1,854.00, net 45,191.00; confirmed, and its net pay line
    reconciled with a bank payment of 45,191.00. Then: writing an input, resetting to
    draft or cancelling fail with D-E6. The payroll manager reverses it with reason
    "Salario incorrecto"; the wage is corrected to 60,000.00 on the version; "Crear
    nómina corregida" gives the payslip of test 1 (net 52,967.35) linked to the
    original. Ana's balance on 21010600 is 7,776.35 (credit); the net balances of
    21030401, 21030402 and 21030403 from the three entries are 3,486.65, 1,824.00 and
    1,722.00.
34. (R78) A confirmed payslip whose ISR line total is changed by SQL to 3,000.00:
    "Verificar integridad" adds D-C9 and a chatter message; the payslip appears in
    "Nóminas alteradas".
35. (R73) A second March 2026 payslip for Ana while test 1's is confirmed: D-C8. After
    test 33's reversal, the corrected payslip has no D-C8.

### Accounting

36. (R82–R85) Ana's March 2026 payslip (test 1) posts one entry, reference the payslip
    number (account names abbreviated):

    | Account  | Name (es)                                   | Debit     | Credit    | Partner            | Analytic |
    | -------- | ------------------------------------------- | --------- | --------- | ------------------ | -------- |
    | 61010100 | Sueldos y Salarios                          | 60,000.00 |           | —                  | Ventas   |
    | 61010104 | Contribución al Seguro Familiar de Salud    | 4,254.00  |           | —                  | Ventas   |
    | 61010102 | Contribución a la AFP                       | 4,260.00  |           | —                  | Ventas   |
    | 61010103 | Contribución al Seguro Riesgo Laboral (SRL) | 660.00    |           | —                  | Ventas   |
    | 61010205 | Contribución al INFOTEP                     | 600.00    |           | —                  | Ventas   |
    | 21030402 | Retención de Seguro Familiar de Salud (SFS) |           | 1,824.00  | TSS                | —        |
    | 21030403 | Retención de Fondo de Pensiones (AFP)       |           | 1,722.00  | TSS                | —        |
    | 21030401 | Retención de Impuesto al Salario (ISR)      |           | 3,486.65  | DGII               | —        |
    | 21020700 | Seguro Familiar de Salud (SFS) por Pagar    |           | 4,254.00  | TSS                | —        |
    | 21020800 | Aporte a Fondo de Pensiones (AFP) por Pagar |           | 4,260.00  | TSS                | —        |
    | 21020900 | Seguro de Riesgo Laboral (SRL) por Pagar    |           | 660.00    | TSS                | —        |
    | 21021000 | INFOTEP por Pagar                           |           | 600.00    | TSS                | —        |
    | 21010600 | Nóminas por Pagar                           |           | 52,967.35 | Ana Ficticia Pérez | —        |
    | Total    |                                             | 69,774.00 | 69,774.00 |                    |          |

    The analytic account Ventas shows 69,774.00 of cost; no analytic line comes from a
    liability. No line label contains "60,000".

37. (R86, R90) Posting mode "one entry per pay run"; a run "Nómina marzo 2026" with Ana
    and Bruno, confirmed: one entry with debits 61010100 60,000.00 (Ventas) and
    300,000.00 (Administración), 61010104 4,254.00 and 16,465.11, 61010102 4,260.00 and
    21,300.00, 61010103 660.00 and 1,021.81, 61010205 600.00 and 3,000.00; credits
    21030402 8,883.79, 21030403 10,332.00, 21030401 63,152.14, 21020700 20,719.11,
    21020800 25,560.00, 21020900 1,681.81, 21021000 3,600.00 (all partner TSS except
    ISR, partner DGII), 21010600 52,967.35 (Ana) and 224,664.72 (Bruno); total
    411,560.92. Ventas analytic 69,774.00; Administración 341,786.92.

### Privacy

38. (R89) As the HR user: reading Ana's version wage, searching payslips, reading her
    dependants list or the decisions raises an access error; reading her cédula
    succeeds.
39. (R90) As the accountant: searching payslips raises an access error; reading test
    37's entry succeeds.
40. (R91) As Ana's user: searching payslips raises an access error; the payroll menu is
    not in the menus loaded for that user.
41. (R92, R24, R14) As the payroll officer: computing and confirming test 1 succeeds;
    writing a figure version, answering a decision, reversing a payslip or setting a
    minimum-wage exception raises an access error.

### Payslip document and user journeys (browser tours)

42. (R95, R105) Ana's March 2026 PDF, in Spanish (`es_DO`), contains "Volante de pago",
    "99900000011", "Ventas", "52,967.35", "1,824.00", "1,722.00", "3,486.65", and does
    not contain "4,254.00" (employer SFS).
43. (R3, R20, R14; tour) The payroll manager opens "Ajustes de nómina dominicana", sets
    size `mediana` and SRL 1.10 % from 2026-01-01, answers D1 with `horas` from
    2026-01-01 with adviser "Contadora de prueba", then adds a version of `DO_SMN` with
    its source; each step is visible in Spanish.
44. (R75, R79; tour) The payroll officer creates a run for March 2026 with Ana and Carla
    (Carla with the input of test 32), sees 1 payslip with errors, confirms the run, and
    Ana's payslip is confirmed while Carla's stays in draft with D-C7. The payroll
    manager then reverses Ana's payslip and creates the corrected one.

## Integrations

None. The module calls no outside service; TSS, DGII and the Ministry of Labour receive
data only through files and forms of later items (H4, H12, H14), uploaded by the user.

## Implementation steps (issues)

Each step is a separate issue against the same module, `l10n_do_payroll`, in this order
of dependency. Steps on the same line of "can run with" touch different files and can be
done at the same time by different sessions.

| Issue | Content                                                                                                                | Requirements              | Tests              | Depends on                     | Can run with   |
| ----- | ---------------------------------------------------------------------------------------------------------------------- | ------------------------- | ------------------ | ------------------------------ | -------------- |
| I1    | Module skeleton; dated-figure extras, lookup and figures of Appendix A; the ISR scale form                             | R1, R2, R7–R18            | 6–11 (with I4)     | #239 (H1, H2 ports merged)     | I2, I3         |
| I2    | Decisions and answers; setup page; partners; size tier, sector, SRL                                                    | R3, R19–R24, R29–R31, R88 | 43 (with I4)       | skeleton of I1                 | I1, I3         |
| I3    | Employee and version data: identity, "cotiza", dependants, withholding agent, ISR credits, exception reason            | R28, R32–R36              | 30 (with I6)       | skeleton of I1                 | I1, I2         |
| I4    | Monthly structure: pay items and flags, bases, TSS, INFOTEP, dependants, ISR, credits, net; schedule and 2026 holidays | R4–R6, R37–R55, R98–R104  | 1–5, 12, 13, 25–29 | I1, I2, I3                     | —              |
| I5    | Part of a month and leave: D1–D4, minimum contribution base, leave types                                               | R61–R68                   | 18–24              | I4                             | I6, I7, I8, I9 |
| I6    | Checks, locks, fingerprint, refunds and corrected payslips                                                             | R69–R81                   | 30–35              | I4                             | I5, I7, I8, I9 |
| I7    | Fortnightly structure and D10                                                                                          | R56–R60                   | 14–17              | I4 (I5 for partial fortnights) | I6, I8, I9     |
| I8    | Accounting: accounts, partners, analytic, posting per run                                                              | R82–R87                   | 33 (part), 36, 37  | I4                             | I5, I6, I7, I9 |
| I9    | Access rights and payslip document; Spanish translation completed                                                      | R89–R97, R105             | 38–42              | I4                             | I5–I8          |
| I10   | Browser tours of the two journeys; `docs/module-names.md` entry; readme                                                | R106                      | 43, 44             | I2–I9                          | —              |

I1, I2 and I3 can start together once the skeleton exists (one short commit). After I4,
I5, I6, I8 and I9 can run in parallel; I7 needs I5 only for partial fortnights and can
start its full-month part with I5.

## Out of scope

- H4–H14 (TSS files, Christmas salary, overtime, vacation, termination, payment, profit
  sharing, portal, reports, appraisals, labour forms), except the hooks of section N.
- Weekly or every-two-weeks pay; hourly-paid employees (Q3 of the survey).
- Public-sector payroll, domestic workers and other sectorised rules beyond entering a
  sector minimum wage (R30).
- Posting the TSS notice, its payment and surcharges, and the DGII payment (R87).
- Computing the education deduction itself: DGII computes it; payroll applies the credit
  DGII notifies (survey §2.3).
- Voluntary pension contributions (the TSS field exists; no rule here).
- Retroactive pay for past periods other than by the correction of section J.
- Choosing a legal option for the business, or any advice on which option is right.

## Open questions

Legal readings are not open questions here: they are decisions (section C) that each
business answers. The questions below are for the maintainer; each has the default this
spec uses. They are also in the PR's questions.

- **Q1. Professional review.** Will the maintainer have a Dominican accountant and a
  labour lawyer read sections C, F, G and H before the module leaves "Alpha"? _Default:
  the module stays "Alpha" and its readme says that each company must answer the
  decisions with its own adviser before use._
- **Q2. Caps in part of a month.** The TSS caps are applied monthly, never prorated
  (R45). No source says otherwise, but none says so either. Add it as decision D11?
  _Default: no; built in as monthly, revisited after Q1._
- **Q3. January–March 2025 figures.** The SMN and minimum wages in force before
  2025-04-01, and the dependants' charge before the November 2025 notification, could
  not be read in an official source (TSS's resolution pages answered 404). Ship nothing
  for those dates? _Default: yes; a 2025 payslip before April stops with the
  missing-figure error and the company adds the value with its source (test 6)._
- **Q4. Dependants' charge in January and February 2027.** CNSS Res. 650-02 raises it to
  2,052.50 in two steps in the January and February 2027 notifications, without the
  split being published (S8). _Default: a `pendiente` version from 2027-01-01 (test 9);
  the company enters TSS's figures when the notices arrive._
- **Q5. 2025 and 2027 holiday lists.** Only the 2026 list was read in an official
  source. _Default: ship 2026 only; companies load other years with R5; a later spec
  session adds the 2027 list from the Ministry of Labour's publication._
- **Q6. Licence of the #239 modules.** The vendored `base_time_parameter` and
  `payroll_rule_time_parameter` declare LGPL-3 in their manifests but carry "AGPL-3.0 or
  later" in their file headers (S26). If they were AGPL-3, this module would have to be
  AGPL-3. _Default: LGPL-3, as the manifests say; the #239 implementer confirms._
- **Q7. Size tier.** The module asks the user for the company's tier rather than
  computing it from headcount and sales. _Default: asked (R29)._

## Appendix A. Figures shipped (2025–2027)

All with no company; "S" numbers are entries of `specs/_sources/l10n_do_payroll.md`. The
lookup date is the first day of the payslip's month (R10).

### A.1 Social security and INFOTEP

| Code                   | Name (es)                               | Start      | End | Value     | State     | Review from | Source                                                         |
| ---------------------- | --------------------------------------- | ---------- | --- | --------- | --------- | ----------- | -------------------------------------------------------------- |
| `DO_SMN`               | Salario mínimo nacional (TSS)           | 2025-04-01 |     | 21,674.80 | oficial   |             | TSS notice of 2025-04-03 (Res. 01-2025) [S3]                   |
| `DO_SMN`               |                                         | 2026-02-01 |     | 23,223.00 | oficial   | 2027-02-26  | TSS notices of 2025-04-03 and 2026-02-04; TSS FAQ q.14 [S1–S3] |
| `DO_TOPE_SFS_SMN`      | Tope SFS (múltiplo del SMN)             | 2025-01-01 |     | 10        | oficial   |             | Ley 87-01 art. 143 [S6]                                        |
| `DO_TOPE_AFP_SMN`      | Tope AFP (múltiplo del SMN)             | 2025-01-01 |     | 20        | oficial   |             | Ley 87-01 art. 57 [S6]                                         |
| `DO_TOPE_SRL_SMN`      | Tope SRL (múltiplo del SMN)             | 2025-01-01 |     | 4         | oficial   |             | CNSS Res. 151-10 under art. 201 [S6]; TSS FAQ q.14 [S1]        |
| `DO_SFS_EMPLEADO`      | SFS, aporte del trabajador (%)          | 2025-01-01 |     | 3.04      | oficial   |             | Ley 87-01 art. 140 [S6]; TSS FAQ q.13 [S1]                     |
| `DO_SFS_EMPLEADOR`     | SFS, aporte del empleador (%)           | 2025-01-01 |     | 7.09      | oficial   |             | same                                                           |
| `DO_AFP_EMPLEADO`      | AFP, aporte del trabajador (%)          | 2025-01-01 |     | 2.87      | oficial   |             | Ley 87-01 art. 56 (Ley 13-20) [S6]; TSS FAQ q.13 [S1]          |
| `DO_AFP_EMPLEADOR`     | AFP, aporte del empleador (%)           | 2025-01-01 |     | 7.10      | oficial   |             | same                                                           |
| `DO_INFOTEP_EMPLEADOR` | INFOTEP, aporte del empleador (%)       | 2025-01-01 |     | 1.00      | oficial   |             | Ley 116-80 art. 24 a, quoted in S22                            |
| `DO_DEP_ADIC`          | Cargo mensual por dependiente adicional | 2025-11-01 |     | 1,919.78  | oficial   |             | TSS notice of 2025-11-05 (CNSS Res. 624-02) [S4]               |
| `DO_DEP_ADIC`          |                                         | 2026-10-01 |     | 1,970.42  | oficial   |             | TSS notice of 2026-10-05 (CNSS Res. 645-16) [S5]               |
| `DO_DEP_ADIC`          |                                         | 2027-01-01 |     | —         | pendiente |             | CNSS Res. 650-02, as reported by DIDA on 2026-12-15 [S8]       |
| `DO_DIVISOR_DIARIO`    | Divisor del salario diario              | 2025-01-01 |     | 23.83     | oficial   |             | Reg. 258-93 art. 32 d [S9]                                     |

Caps derived: SRL 86,699.20 / SFS 216,748.00 / AFP 433,496.00 from 2025-04-01 and
92,892.00 / 232,230.00 / 464,460.00 from 2026-02-01, as TSS published them [S2, S3]. A
test checks that the derived caps equal these published amounts.

### A.2 Minimum wages, private non-sectorised sector (CNS-01-2025) [S7]

| Code                 | Start      | Value     | State   | Review from |
| -------------------- | ---------- | --------- | ------- | ----------- |
| `DO_MIN_WAGE_LARGE`  | 2025-04-01 | 27,988.80 | oficial |             |
| `DO_MIN_WAGE_LARGE`  | 2026-02-01 | 29,988.00 | oficial | 2027-02-26  |
| `DO_MIN_WAGE_MEDIUM` | 2025-04-01 | 25,656.96 | oficial |             |
| `DO_MIN_WAGE_MEDIUM` | 2026-02-01 | 27,489.60 | oficial | 2027-02-26  |
| `DO_MIN_WAGE_SMALL`  | 2025-04-01 | 17,193.12 | oficial |             |
| `DO_MIN_WAGE_SMALL`  | 2026-02-01 | 18,421.20 | oficial | 2027-02-26  |
| `DO_MIN_WAGE_MICRO`  | 2025-04-01 | 15,860.32 | oficial |             |
| `DO_MIN_WAGE_MICRO`  | 2026-02-01 | 16,993.20 | oficial | 2027-02-26  |

The review date 2027-02-26 is two years after the resolution's date: the committee must
review minimum wages at least every two years (CT art. 456) [S9] (our design).

### A.3 ISR scale (Appendix B for the stored form)

| Code            | Start      | End        | Exempt up to | State       | Source                                                                           |
| --------------- | ---------- | ---------- | ------------ | ----------- | -------------------------------------------------------------------------------- |
| `DO_ISR_ESCALA` | 2025-01-01 | 2025-12-31 | 416,220.00   | oficial     | DGII Res. DDG-AR1-2025-00001, fifth point [S11]                                  |
| `DO_ISR_ESCALA` | 2026-01-01 | 2026-12-31 | 416,220.00   | oficial     | DGII Res. DDG-AR1-2026-00001, fifth point [S12]; DGII ISR page [S10]; IR-3 [S14] |
| `DO_ISR_ESCALA` | 2027-01-01 | 2027-12-31 | 480,000.00   | provisional | Ley 30-26 art. 10 (CT art. 296) [S13]; DGII Aviso 10-26 [S15]                    |

The 2027 version is provisional because art. 296 as rewritten indexes the scale every
year by the previous year's inflation, and on 2026-12-31 DGII had not published its 2027
figures (a press report of 2026-12-29 gives the unindexed 480,000.00, S20). When DGII
publishes, the payroll manager sets the version to `oficial` or adds the indexed one.

### A.4 Public holidays 2026 (Ministry of Labour, 2025-11-05) [S21]

1 Jan; 5 Jan (6 Jan moved); 21 Jan; 26 Jan; 27 Feb; 3 Apr; 4 May (1 May moved); 4 Jun;
16 Aug; 24 Sep; 9 Nov (6 Nov moved); 25 Dec. Names in Spanish are typed in our own words
(for example "Día de la Independencia").

## Appendix B. ISR scale as stored

A JSON list of brackets, ascending. `hasta` is the top of the bracket (`null` for the
last); tax for an annual income I in the bracket = `fijo` + `tasa` × (I − `sobre`).

2026 (and 2025):

```json
[
  {"hasta": 416220.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
  {"hasta": 624329.0, "fijo": 0.0, "tasa": 0.15, "sobre": 416220.0},
  {"hasta": 867123.0, "fijo": 31216.0, "tasa": 0.2, "sobre": 624329.0},
  {"hasta": null, "fijo": 79776.0, "tasa": 0.25, "sobre": 867123.0}
]
```

2027 (Ley 30-26, unindexed):

```json
[
  {"hasta": 480000.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
  {"hasta": 685000.0, "fijo": 0.0, "tasa": 0.15, "sobre": 480000.0},
  {"hasta": 910000.0, "fijo": 30750.0, "tasa": 0.2, "sobre": 685000.0},
  {"hasta": 4800000.0, "fijo": 75750.0, "tasa": 0.25, "sobre": 910000.0},
  {"hasta": null, "fijo": 1048250.0, "tasa": 0.27, "sobre": 4800000.0}
]
```

The form of R14 refuses a scale whose brackets are not ascending, overlap, or leave a
gap (our design).

## Appendix C. Account mapping (`l10n_do` template codes) [S25]

| Rule                | Debit                                 | Credit                                                | Partner (R83) |
| ------------------- | ------------------------------------- | ----------------------------------------------------- | ------------- |
| `DO_SAL`            | 61010100 Sueldos y Salarios           | —                                                     | —             |
| `DO_COM`            | 61010600 Comisiones a Empleados       | —                                                     | —             |
| `DO_INC`, `DO_OTR`  | 61011200 Incentivos                   | —                                                     | —             |
| `DO_HEX`            | 61011300 Horas Extras                 | —                                                     | —             |
| `DO_VAC`, `DO_BVAC` | 61010400 Bono Vacacional              | —                                                     | —             |
| `DO_VIAT`           | 61010900 Comidas o Dietas al Personal | —                                                     | —             |
| `DO_REEMB`          | 21030401 Retención ISR (IR-3)         | —                                                     | DGII          |
| `DO_ANT`            | —                                     | 61011500 Otros Gastos de Personal (company to change) | —             |
| `DO_DESC`           | —                                     | 21030309 Otras Retenciones                            | —             |
| SFS (employee)      | —                                     | 21030402 Retención de SFS                             | TSS           |
| AFP (employee)      | —                                     | 21030403 Retención de AFP                             | TSS           |
| Dependants' charge  | —                                     | 21030402 Retención de SFS                             | TSS           |
| ISR withheld        | —                                     | 21030401 Retención de ISR (IR-3)                      | DGII          |
| SFS (employer)      | 61010104 Contribución al SFS          | 21020700 SFS por Pagar                                | TSS           |
| AFP (employer)      | 61010102 Contribución a la AFP        | 21020800 AFP por Pagar                                | TSS           |
| SRL                 | 61010103 Contribución al SRL          | 21020900 SRL por Pagar                                | TSS           |
| INFOTEP             | 61010205 Contribución al INFOTEP      | 21021000 INFOTEP por Pagar                            | TSS           |
| `DO_NETO` (net pay) | —                                     | 21010600 Nóminas por Pagar                            | employee      |

Earnings are debited on their expense account; deductions and net pay are credited; the
entry balances because net = earnings − deductions. A salary advance (`DO_ANT`) should
credit the account where the company booked the advance (usually a receivable from the
employee); the shipped mapping is a placeholder the setup page flags as "to review" (our
design).

## Appendix D. Spanish texts

Messages (placeholders in `{}`):

- **D-E1** "La nómina dominicana solo se calcula para empresas de República Dominicana
  con moneda DOP."
- **D-E2** "Falta la cifra «{nombre}» ({código}) vigente el {fecha}. Un administrador de
  nómina puede agregarla, con su fuente, en Nómina › Configuración › Cifras legales."
- **D-E3** "La cifra «{nombre}» ({código}) desde el {fecha} está pendiente de
  publicación ({fuente}). Introduzca el valor publicado antes de calcular esta nómina."
- **D-E4** "Esta nómina necesita una decisión que la empresa aún no ha tomado: {código}
  «{pregunta}». Un administrador de nómina debe registrarla, con su asesor, en Nómina ›
  Configuración › Decisiones legales."
- **D-E5** "Las nóminas quincenales van del 1 al 15 y del 16 al último día del mes."
- **D-E6** "Esta nómina está confirmada y no se puede modificar. Para corregirla, use
  «Reversar» y cree una nómina corregida."
- **D-E7** "La regla «{regla}» no tiene cuenta contable: falta la cuenta {código} en el
  plan de la empresa."
- **D-C1** "Falta la cédula, el NSS o el pasaporte de {empleado}."
- **D-C2** "La cédula {cédula} de {empleado} no es válida."
- **D-C3** "{empleado} no tiene NSS; la TSS lo identificará por su cédula."
- **D-C4** "{empleado} solo tiene pasaporte pero cotiza a la Seguridad Social: verifique
  su NSS."
- **D-C5** "El salario de {empleado} ({salario}) es inferior al mínimo de {mínimo}
  vigente el {fecha} para {tamaño o sector}."
- **D-C6** "Salario inferior al mínimo con excepción registrada: {motivo}."
- **D-C7** "El neto a pagar de {empleado} es negativo ({monto}). Reduzca los
  descuentos."
- **D-C8** "{empleado} ya tiene una nómina confirmada para este período: {número}."
- **D-C9** "El contenido de esta nómina cambió después de confirmarla."
- **D-C10** "El dígito verificador de la cédula {cédula} de {empleado} no es el
  esperado. Compare el número con el documento de identidad."
- **D-W1** "Se usó una cifra provisional: «{nombre}» desde el {fecha} ({fuente}).
  Confirme si ya se publicó la cifra definitiva."
- **D-W2** "La cifra «{nombre}» no se ha revisado desde el {fecha}. Confirme que sigue
  vigente."
- **D-I1** "{empleado} no cotiza a la Seguridad Social (trabajador extranjero sin
  residencia)."
- **D-I2** "El agente único de retención del ISR de {empleado} es otro empleador (RNC
  {rnc})."

Menus and labels: "Nómina › Configuración › Ajustes de nómina dominicana", "Cifras
legales", "Decisiones legales"; "Nómina › Informes › Nóminas alteradas"; "Volante de
pago"; "Reversar"; "Crear nómina corregida"; "Verificar integridad"; "Cargar feriados";
"Cotiza a la Seguridad Social"; "Dependientes adicionales"; "Agente de retención del
ISR"; "Créditos de ISR"; "Motivo de excepción al salario mínimo"; "Tamaño de la empresa
(CNS)"; "Sector salarial"; "Tasa SRL"; "Comprobaciones"; "Costo patronal"; "Neto a
pagar". Decision questions are the "Question" column of section C in Spanish, written by
the implementer in plain words and reviewed in the PR.
