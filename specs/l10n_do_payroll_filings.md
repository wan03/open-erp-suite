---
module:
  l10n_do_payroll_tss, l10n_do_payroll_profit_sharing, l10n_do_payroll_reports,
  l10n_do_payroll_labour_forms
status: ready
spec_session: a0e0b41e-7b57-4603-86ba-6eea65ddca9a
date: 2027-01-01
---

# Dominican payroll filings: TSS files, profit sharing, payroll reports and labour forms (survey H4, H10, H12, H14)

## Purpose

Every month a Dominican employer tells the social security treasury (TSS) what it paid
each worker. TSS bills the contributions from that file and passes the same figures to
the tax office (DGII), which builds the salary withholding return (IR-3) from them. Once
a year the employer shares 10 % of its profit with its permanent staff and reports that
payment to TSS for INFOTEP. The Ministry of Labour wants a yearly staff list and monthly
lists of changes. These four modules prepare all of that from the confirmed payslips of
`l10n_do_payroll`, check it, and let a person download it. **Nothing is ever sent to
TSS, DGII or the Ministry of Labour**: the user uploads or types what the suite
prepares.

Users: the **payroll officer** (prepares and downloads files and lists each month), the
**payroll manager** (records legal decisions, marks documents as presented, corrects
them, runs profit sharing), the **accountant** (reads the reports and checks DGII's IR-3
against the payroll).

### Terms used in this spec

- **TSS**, **SFS**, **AFP**, **SRL**, **INFOTEP**, **ISR**, **SMN**, **version**,
  **figure**, **decision**, **pay run**: as in `specs/l10n_do_payroll.md` ("H3").
- **SUIR**: TSS's online system where the employer uploads files.
- **File kinds** (TSS's own codes): **AM** monthly self-declaration of the whole
  payroll; **AR** the same for a past period; **NV** changes (hires, exits, leave,
  salary changes); **RT** ISR-only correction ("rectificativa IR-3"); **BO** INFOTEP
  bonus report.
- **DGT-3, DGT-4, DGT-5**: the Ministry of Labour's staff list, monthly change list and
  monthly list of mobile or occasional staff.
- **Filed document**: a record of one file or list this suite made (section 2.B).
- **Payslips in force** for an employee and a month: R21.
- **Period**: a calendar month, written `MMAAAA` in TSS files (for example `032026`).
- **H3** is `specs/l10n_do_payroll.md`; "H3 R98" means its requirement R98.
- Marks: **[official]** taken from a source in
  `specs/_sources/l10n_do_payroll_filings.md` (cited S1, S2…); **[inferred]** our
  conclusion from sources, with the reasoning; **(our design)** a choice no source
  prescribes.
- Amounts are Dominican pesos. People, companies, RNCs, cédulas, NSS and passports in
  examples are fictional.

### What these modules rest on

`l10n_do_payroll` is built up to its step I4 (commit `2e8368b`): figures, decisions,
employee data, the monthly structure and the stored values of H3 R98. Its steps I5
(leave types and their TSS change codes), I6 (locks, refunds, corrected payslips), I7
(fortnights), I8 (accounting) and I9 (access, payslip document) are **not built yet**.
Where a requirement here needs one of them, it says so, and the implementation steps
list the dependency. Its manifest declares **AGPL-3** (H3 R1 asked for LGPL-3; see Q6).

What this spec reads from the built module [checked in its source, S10]:

| Stored value (H3 R98)                | Field on `hr.payslip`                                                      | Used by            |
| ------------------------------------ | -------------------------------------------------------------------------- | ------------------ |
| TSS base of the month                | `l10n_do_base_tss`                                                         | AM, AR, NV         |
| INFOTEP base                         | `l10n_do_base_infotep`                                                     | AM, AR, NV         |
| ISR base, ISR before credits         | `l10n_do_base_isr`, `l10n_do_isr_before_credits`                           | reports            |
| Credits applied (IR-13, IR-18)       | `l10n_do_credit_ir13`, `l10n_do_credit_ir18`                               | AM, AR, NV, RT     |
| ISR withheld                         | `l10n_do_isr_withheld`                                                     | reports            |
| Other employers' pay                 | `l10n_do_other_employers_pay`                                              | AM, AR, NV, RT     |
| RNC of the single agent              | `l10n_do_agent_rnc`                                                        | AM, AR, NV, RT     |
| Exempt income by TSS code            | `l10n_do_exempt_income` (JSON `{"02": 5000.0}`)                            | AM, AR, NV, RT     |
| "Other pay" total                    | `l10n_do_other_pay_total`                                                  | AM, AR, NV, RT     |
| Dependants and their charge          | `l10n_do_dependant_count`, `l10n_do_dependant_charge`                      | reports            |
| Capped SFS, AFP, SRL bases           | `l10n_do_sfs_base`, `l10n_do_afp_base`, `l10n_do_srl_base`                 | reports            |
| Identity document used               | `l10n_do_id_type` (`cedula`, `pasaporte`), `l10n_do_id_number`             | all files          |
| Rule flags (H3 R37)                  | `hr.salary.rule.l10n_do_*`, `l10n_do_exempt_code`                          | R23, R68           |
| Ordinary salary helper (H3 R99)      | `hr.payslip.l10n_do_ordinary_salary(employee, date_from, date_to)`         | profit sharing     |
| Service start (H3 R100)              | `hr.version.l10n_do_service_start()`                                       | NV, profit sharing |
| Figure and decision lookup (H3 R104) | `base.time.parameter.l10n_do_get_figure`, `…decision.l10n_do_get_decision` | all                |

From OCA `payroll` 19.0: a refund is a copy of the payslip with `credit_note` set, and
the refunded payslip gets `refunded_id` [checked, S11]. From Community 19.0: identity
fields (`identification_id`, `ssnid`, `passport_id`, `sex`, `country_id`) and
`department_id` live on `hr.version`; `birthday` on `hr.employee`; the fiscal year end
on `res.company` (`fiscalyear_last_day`, `fiscalyear_last_month`); `hr.contract.type`,
`hr.job`, `resource.calendar` and `hr.work.location` exist; `XlsxWriter` is a Community
requirement [checked, S12].

## 1. Modules

| Module                           | Survey item | What it does                                                              | Depends on            |
| -------------------------------- | ----------- | ------------------------------------------------------------------------- | --------------------- |
| `l10n_do_payroll_tss`            | H4          | TSS files AM, AR, NV, RT; the filed-document record used by all four      | `l10n_do_payroll`     |
| `l10n_do_payroll_profit_sharing` | H10         | Yearly profit sharing: pool, caps, split, payment, INFOTEP 0.5 %, BO file | `l10n_do_payroll_tss` |
| `l10n_do_payroll_reports`        | H12         | Register, year to date, employer cost, headcount, IR-3 and IR-13 checks   | `l10n_do_payroll_tss` |
| `l10n_do_payroll_labour_forms`   | H14         | DGT-3, DGT-4, DGT-5 as printable and spreadsheet lists                    | `l10n_do_payroll_tss` |

The names follow `standards/naming.md`: `l10n_do_` prefix, no "Odoo", no clash with a
Community module or an Enterprise name that Community source exposes (checked on
2027-01-01, S12). They enter `docs/module-names.md` in the last implementation step.

## Behaviour

### 2. Rules for all four modules

#### 2.A Module and company

- **R1.** Each module has version `19.0.1.0.0`, licence **AGPL-3** (it depends on
  `l10n_do_payroll`, whose manifest is AGPL-3; `standards/licences.md`), author
  "open-erp-suite contributors", `development_status` "Alpha" until the review of Q1.
  Its only dependencies are those of the table in section 1 plus Community modules
  already installed by them.
- **R2.** The menus and actions of these modules act only for companies whose country is
  the Dominican Republic and whose currency is DOP. Creating a filed document, a profit
  sharing run or a report for another company is refused with H3's message D-E1.
- **R3.** No module opens a network connection, calls a government service, or sends
  email to an authority. Every output is a download started by a person. Tests run with
  outgoing connections blocked and pass.

#### 2.B Filed documents: made once, kept as they were

Every TSS file, BO file and DGT list is a **filed document** (model of
`l10n_do_payroll_tss`; our design).

- **R4.** A filed document has: kind (`AM`, `AR`, `NV`, `RT`, `BO`, `DGT3`, `DGT4`,
  `DGT5`), company, period (month; a year for DGT-3), lines, the checks found (R47), the
  decision answers used (with code, option, start date and who chose it, as H3 R22), and
  a state: **Borrador**, **Generado**, **Presentado** or **Descartado**.
- **R5.** In **Borrador**, **Calcular** rebuilds the lines from the payroll data and
  **Comprobar** runs the checks. **Generar archivo** runs the checks; with any error it
  stops and lists them all; otherwise it writes the file (or lists), stores its bytes,
  file name, SHA-256, user and moment, and moves to **Generado**.
- **R6.** From **Generado** on, the lines, amounts, decision answers, bytes, name and
  SHA-256 can no longer change for any user, including administrators through the user
  interface or RPC; a write is refused with G-E1. Later changes to payslips, employees
  or decisions never alter a generated document.
- **R7.** **Descargar** returns the stored bytes under the stored name. Before serving,
  the SHA-256 of the bytes is recomputed; if it differs, the download is refused with
  G-E3 and the document gets an error check (our design: it catches a change made
  outside the interface). Each download is logged in the document's chatter with user
  and moment.
- **R8.** **Marcar como presentado** (payroll manager) asks for the date it was
  presented (not after today) and an optional reference (for example the number SUIR or
  the Ministry's portal showed). It records who did it and when. A presented document
  cannot be discarded, deleted or un-presented (G-E2).
- **R9.** **Descartar** (payroll manager, with a required reason) applies only to a
  generated document that was not presented. It stays readable and downloadable, marked
  as discarded.
- **R10.** **Crear corrección** on a generated or presented document creates a new draft
  of the same company and period, linked as "corrige a" the original, computed from the
  current data. Its kind is the same, except that a correction of an `AM` is an `AR`
  when the AM window of the period is over (R29). The original is never changed. A
  correction is an ordinary document: it is generated and presented on its own.
- **R11.** Only Borrador documents can be deleted.

#### 2.C Decisions, access and language

- **R12.** Where the official sources disagree or leave a reading open, these modules
  add decisions to H3's decision mechanism (H3 R19–R27): shipped questions with neutral
  options, each with its source; nothing pre-selected; answered by a payroll manager
  with start date and adviser; history kept. A document or run that needs an unanswered
  decision stops with H3's D-E4 naming every missing one (H3 R13). The decision's lookup
  date is the first day of the document's period, or the last day of the fiscal year for
  profit sharing. Clear official rules are built in; their figures are dated figures (H3
  section B) that the payroll manager can edit.
- **R13.** Access: payroll officers (`payroll.group_payroll_user`) create, compute,
  check, generate and download documents, run reports and type IR-4 amounts; payroll
  managers (`payroll.group_payroll_manager`) also mark presented, discard, create
  corrections, answer decisions, edit settings and confirm profit sharing runs. No other
  user can read any of these records (they contain salaries). Records follow the
  company's multi-company rules.
- **R14.** All user-visible text is written in English in the source with a complete
  Spanish (`es`) translation; Appendix D gives the Spanish texts. Codes (`AM`, `DT1`,
  `DO_BONIF`, `T-E5`…) are not translated.

### A. TSS files (`l10n_do_payroll_tss`)

#### A.1 Setup data

- **R15.** **Nóminas TSS**: a list per company of the payrolls the employer has in SUIR,
  each with a key of 1 to 3 digits (written `001`…`999`) and a name [official: the
  "clave de nómina" is the number under which the worker is registered in SUIR, S1c].
  Installing the module creates `001` "Nómina principal" for each Dominican company; the
  company has a default nómina (our design).
- **R16.** On `hr.version`: **Nómina TSS** (empty means the company's default). On
  `hr.employee` (payroll users only): **Nombres (TSS)**, **Primer apellido (TSS)** and
  **Segundo apellido (TSS)**, used only for workers registered with a passport (R24).
- **R17.** The version field **Tipo de ingreso TSS** that H3 R36 left empty gets the
  codes of Appendix C.1, each labelled with its code, name and the list it comes from.
  Empty means `0001` "Normal", which both lists share; the form says so.
- **R18.** **Ajustes de archivos TSS** on H3's setup page, per company, editable by the
  payroll manager, each change logged with user and moment (our design):
  - **Codificación**: `windows-1252` (default), `iso-8859-1`, or `ascii` (accented
    letters written without the accent, `ñ`→`n`, `Ñ`→`N`). The default is what TSS's own
    Excel templates produce: they write the file with VBA's `Print #`, which writes the
    Windows code page, one byte per character [inferred from the templates' code, S2,
    and how VBA writes text files, S13]. The instructivo does not state an encoding
    [S1a].
  - **Fin de línea**: `CRLF` (default, as `Print #` ends every record, the last one
    included [inferred, S2, S13]) or `LF`.

#### A.2 Decisions added by this module

- **R19.** The module ships these decisions (R12). "Needed when" refers to the lines of
  the document being computed.

| Code | Question (Spanish in Appendix D)                                                                            | Options and their source                                                                                                                                                                                                                                                                                                                                                                         | Needed when                                                                                   |
| ---- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| DT1  | Which list of income-type codes does the company use in TSS files?                                          | **instructivo**: codes `0001`–`0008` of the TSS instructivo v6.0 (pp. 15, 22) [S1a]. **plantilla**: codes `0001`, `0006`, `0009`, `0010`, `0011` written by TSS's Excel templates AM v5.5 and NV v5.3 [S2a, S2b].                                                                                                                                                                                | a line's income type is not `0001` or `0006` (the two codes both lists give the same meaning) |
| DT2  | When the ISR salary equals the Social Security salary, what goes in the field "Salario ISR"?                | **ceros**: zeros; the instructivo says to report it only if it differs from Salario_SS (pp. 13, 20) [S1a]. **monto**: the amount; the TSS FAQ defines "Salario ISR" as ordinary salary + commissions with no condition [S3], and TSS's NV template refuses a line whose ISR fields are all zero [S2b].                                                                                           | a line of AM, AR or NV has Salario ISR > 0 equal to Salario_SS                                |
| DT3  | Which amount is reported as "Saldo a favor del período"?                                                    | **aplicado**: the IR-13 balance the payroll applied in the period (H3 R52 reduces the month's ISR by it; TSS FAQ: the field applies after an IR-13 filing) [S3]. **disponible**: the IR-13 balance available at the start of the period ("saldo a favor disponible para el trabajador en el período", instructivo pp. 14, 22, 29) [S1a].                                                         | an employee of the document has an IR-13 credit with a balance or a use in the period         |
| DT4  | How is the salary of a worker who does not contribute to Social Security (H3 R32) reported?                 | **ss_cero**: Salario_SS `0.00`; Salario ISR and Salario INFOTEP carry the amounts (TSS FAQ q.22: such a worker is registered and contributes to DGII and INFOTEP only) [S3]. **ss_reportado**: Salario_SS as for any worker; TSS excludes the worker from contributions through the registration (FAQ q.22) and the instructivo has an income type for workers exempt by law (`0007`) [S3, S1a]. | a line is for an employee with "Cotiza a la Seguridad Social" = no                            |
| DT5  | Are payments to people who no longer work for the company (for example profit sharing) put in the AM or AR? | **incluir**: yes, with Salario_SS `0.00`; DGII builds the IR-3 only from the TSS file, so withholding on them reaches DGII only this way (survey §3.2, DGII IR-3 guide) [S14]. **excluir**: no; the AM is for the workers registered in the payroll, and an AM can change a worker's registration (TSS FAQ q.23, q.24) [S3].                                                                     | a payslip in force in the period belongs to an employee with no version in force in it        |

- **R20.** The file layouts' own defects are resolved as follows, each documented in
  Appendix A, not as decisions, because TSS's own tool and the instructivo's other
  columns agree on one reading [inferred]:
  1. RT header: 20 positions like the other files (`E`, `RT`, RNC in 4–14, period in
     15–20), as the instructivo's "Hasta" column and TSS's RT template v1.7 write it;
     the instructivo's "Longitud" (4 for the process) and "Desde" (6, 17) columns
     contradict that [S1a p.26, S2c].
  2. BO detail: the document type is position 2; the instructivo prints "Desde 3 Hasta
     2" but its other positions (number from 3 to 27) leave only position 2 [S1b p.7,
     S2d].
  3. Exempt-income blocks: written only for codes with an amount above zero, in code
     order, appended after the last fixed field; each block is the 2-digit code and a
     16-position amount. The instructivo's note ("se agregarán automáticamente al
     final") and all TSS templates do this; the layout table shows the positions they
     take when all three are present [S1a pp. 17, 25, 31; S2a–S2c].
  4. NV header: the instructivo labels positions 15–20 "Período de la bonificación"
     (copied from the BO layout); they hold the period of the changes [S1a p.10].
  5. RT detail: the instructivo describes "Salario_ISR" as the salary "aplicable a la
     Seguridad Social" (copied text); the field carries the ISR salary [S1a p.27].

#### A.3 Which payslips, and which values

- **R21.** The **payslips in force** of an employee for a period are the employee's
  Dominican payslips (H3 structure kind set) whose `date_from` is in the period, whose
  state is `done`, which are not refunds (`credit_note` false) and which have not been
  refunded (`refunded_id` empty). After H3 step I6 the "reversada" mark of H3 R79 is the
  same as `refunded_id` for this purpose. A refunded payslip and its refund are both
  left out; the corrected payslip counts.
- **R22.** The value of each amount field for an employee is the **sum** over the
  payslips in force of the stored value named in Appendix A, so a fortnightly employee's
  two payslips add up (this needs each fortnight to store its own share; Q3). Identity
  and text fields come from the payslip in force with the latest `date_from`, and its
  version.
- **R23.** This module adds a stored value to `hr.payslip`, written whenever H3 stores
  its R98 values: **Salario ISR del período** (`l10n_do_salary_isr`) = the sum of the
  payslip's earnings whose TSS-file field resolves to "salary" (with D7 resolved as that
  payslip resolved it) and whose ISR flag is "taxable". For payslips confirmed before
  the module is installed, installation computes it from their lines and the rules'
  current flags and posts a note in each payslip's chatter saying so (our design:
  payslip lines do not copy the rules' Dominican flags [checked, S11]).
- **R24.** **Identity of a line**: if the payslip's `l10n_do_id_type` is `cedula`, type
  `C` with that number (TSS also accepts under `C` the identifier it assigns to
  foreigners, S1c); otherwise, if the version has an NSS (`ssnid`), type `N` with the
  NSS left-padded with zeros to 9 digits (as TSS's templates do, S2a); otherwise type
  `P` with the payslip's passport number. Names, sex and birth date are written **only**
  on `P` lines (TSS user guide 2026: "solo completar para extranjeros registrados con
  pasaportes", S1c); on `C` and `N` lines those positions are spaces.
- **R25.** The employees of an AM or AR are those with at least one payslip in force in
  the period, plus, according to DT5, payees with no version in force in the period.
- **R26.** Before computing, if any Dominican payslip of the period for the company is
  in draft or waiting (`draft`, `verify`), the computation stops with T-E2 listing them
  (our design: a TSS file replaces the period's payroll, so it must be complete).
- **R27.** An employee with a version in force for at least one day of the period but no
  payslip in force gets warning T-W1 and no line (TSS can read a worker missing from an
  AM as an exit, FAQ q.24 [inferred, S3]).

#### A.4 Monthly and retroactive self-declaration (AM, AR)

- **R28.** An AM or AR document is for one company and one period. Its lines are one per
  employee of R25, ordered by nómina key, then document type, then document number (our
  design). Its fields are those of Appendix A.1 with the values named there.
- **R29.** **Window**: the AM of a period can be sent from the calendar day after the
  third working day of the period until the third working day of the next month; the AR
  is for a period whose window is over [official, S1a pp. 18, 25; S3 q.23]. Working days
  are Monday to Friday minus the company-wide public holidays on the company's default
  working schedule (our design). The new-document form proposes AM or AR from today's
  date; choosing AM after the window or AR before its end gives warning T-W2.
- **R30.** **Salario ISR**: as DT2 says when it equals Salario_SS; the amount when it
  differs. **Salario cotizable INFOTEP**: zeros when it equals Salario_SS, otherwise the
  amount [official, S1a pp. 14, 22].
- **R31.** **Worker who does not contribute**: as DT4 says.
- **R32.** **Saldo a favor**: as DT3 says. With `disponible`, the value is the sum of
  the employee's IR-13 credits notified on or before the last day of the period, minus
  what confirmed payslips of earlier periods used of them (H3 R35), never below zero.
- **R33.** The file name is `AM_<RNC>_<MMAAAA>.txt` or `AR_<RNC>_<MMAAAA>.txt`, with the
  company's RNC or cédula as digits [official, S1a p.9; S2a].
- **R34.** When a generated or presented AM or AR already exists for the same period,
  the new one shows warning T-W6: every upload replaces the earlier one entirely
  [official, S1a p.25].

#### A.5 Changes (NV)

- **R35.** An NV document is for one company and one period; several NV documents may
  exist for the same period [official: as many as needed, S1a p.17]. **Calcular**
  proposes one line per event of the table below whose date falls in the period (our
  design for how events are found):

| Type                   | Event                                                                                                                                                      | Start date                | End date |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- | -------- |
| `IN` hire              | a version whose start is the employee's service start (H3 R100)                                                                                            | service start             | spaces   |
| `SA` exit              | the end of the employee's last version (`contract_date_end` with no version starting the next day), or the employee's `departure_date` if earlier          | exit date                 | spaces   |
| `AD` data or salary    | a version starting in the period the day after another version of the same employee ends, with a different wage                                            | new version's start       | spaces   |
| `VC`, `LV`, `LM`, `LD` | a validated time off (`hr.leave`) whose leave type has that TSS change code (H3 R64; the field comes with H3 step I5) and whose first day is in the period | first day of the time off | last day |

- **R36.** **Amounts on an NV line**: the employee's values for the period as in an AM
  line (R22, R30–R32), when the employee has payslips in force in the period. Otherwise
  the line is **proyectada**: Salario_SS is the monthly wage of the version in force on
  the event date, Salario ISR and Salario INFOTEP follow R30 from it, the other amounts
  are zero, and the line has warning T-W3 (our design: TSS asks for the amounts of the
  period, S1a p.8, and the month's AM later replaces them).
- **R37.** **Saldo a favor** is written only on `IN`, `AD` and `SA` lines; on other
  types it is zeros [official, S1a p.14].
- **R38.** The end date is required for `VC`, `LV`, `LM`, `LD`, must not be before the
  start date, and is spaces for `IN`, `SA`, `AD` [official: S1a p.11; TSS's NV template
  requires it for the leave types, S2b]. A date after today gives warning T-W4 (TSS's NV
  template refuses future dates, S2b; SUIR's own rule is not published).
- **R39.** In a draft NV, a payroll officer may exclude a proposed line, add a line for
  any employee of the company, and change a line's dates or amounts. Each changed line
  shows information T-I1 with who changed it and when; the original proposal is kept on
  the line (our design).
- **R40.** The file name is `NV_<RNC>_<MMAAAA>.txt` [official, S1a p.9].
- **R41.** A time off already reported in a presented NV (same employee, type and start
  date) is not proposed again (our design).
- **R42.** Until H3 step I5 is merged, leave types have no TSS change code and no leave
  line is proposed; manual lines (R39) can still carry these types.

#### A.6 ISR correction (RT)

- **R43.** An RT document is for one company and one period, with one line per employee
  of R25, carrying only the ISR fields of Appendix A.3 [official, S1a pp. 26–30]. **Tipo
  trabajador** is `P` when the line's income type is `0006` (pensioner before Ley 87-01)
  and `N` otherwise [inferred from the two code meanings, S1a].
- **R44.** **Salario ISR** is always written with its amount (the field is required in
  RT, S1a p.27); DT2 does not apply. **Saldo a favor** follows DT3.
- **R45.** **Generar archivo** on an RT requires the user to tick "La notificación de
  pago de la TSS del período está pagada"; without it, error T-E20 [official: the RT is
  sent after the TSS notice is paid, S1a p.30; S3 q.26]. The tick, user and moment are
  stored.
- **R46.** An RT covers every employee of the period, never a subset (our design: each
  RT upload replaces the earlier one entirely, S1a p.30, and the instructivo does not
  say what happens to workers left out). The file name is `RT_<RNC>_<MMAAAA>.txt`.

#### A.7 What is refused before a file is made

- **R47.** **Comprobar** and **Generar archivo** run every check of the table on every
  line and report all failures at once. Errors stop the file; warnings and information
  do not. Sources: TSS's templates refuse the same cases before writing a file
  [S2a–S2d], unless marked (our design).

| Code  | Files              | Condition                                                                                                                                                 | Severity    |
| ----- | ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| T-E1  | all                | The company's RNC (`vat`, digits only) does not have 9 or 11 digits                                                                                       | error       |
| T-E2  | AM, AR, NV, RT, BO | A Dominican payslip of the company for the period is in draft or waiting (R26)                                                                            | error       |
| T-E3  | all                | The document has no line                                                                                                                                  | error       |
| T-E4  | all                | An employee has no cédula, NSS or passport                                                                                                                | error       |
| T-E5  | all                | Type `C` and the number is not 11 digits                                                                                                                  | error       |
| T-E6  | all                | Type `N` and the number is not 9 digits or fails TSS's NSS check: digits 1–8 × weights 4, 5, 2, 3, 7, 9, 2, 6, summed, modulo 9, must equal digit 9 [S2a] | error       |
| T-E7  | all                | Type `P` and the number is empty, longer than 25, or has characters other than letters and digits [S1a "sin guiones y sin caracteres especiales"]         | error       |
| T-E8  | all                | Type `P` and any of Nombres (TSS), Primer apellido (TSS), sex (`male`/`female`) or birth date is missing [S2a: all required for `P`]                      | error       |
| T-E9  | all                | A name has a character outside Appendix C.4, or is longer than its field (50 or 40) (our design: refuse, not cut)                                         | error       |
| T-E10 | all                | Two lines have the same nómina key, document type and number (NV: and the same change type and start date)                                                | error       |
| T-E11 | all                | An amount is negative                                                                                                                                     | error       |
| T-E12 | AM, AR, NV; RT; BO | AM/AR/NV: every amount of the line is zero; RT: every ISR field is zero; BO: the amount is zero [S2a, S2b]                                                | error       |
| T-E13 | all                | An amount is above 9,999,999,999,999.99 (does not fit 16 positions)                                                                                       | error       |
| T-E14 | AM, AR, NV, RT     | The agent's RNC is not 9 or 11 digits                                                                                                                     | error       |
| T-E15 | AM, AR, NV, RT     | An exempt-income code other than `01`, `02`, `03` has an amount                                                                                           | error       |
| T-E16 | all                | A needed decision is unanswered (H3 D-E4)                                                                                                                 | error       |
| T-E17 | all                | A character cannot be written in the chosen encoding                                                                                                      | error       |
| T-E18 | NV                 | A date breaks R38 (missing start; missing end for a leave type; end before start; end on `IN`/`SA`/`AD`)                                                  | error       |
| T-E19 | AM, AR, NV, RT     | The income type is not in the list chosen in DT1                                                                                                          | error       |
| T-E20 | RT                 | The payment confirmation of R45 is not ticked                                                                                                             | error       |
| T-E21 | AM, AR, NV         | The nómina key is not a whole number from 1 to 999                                                                                                        | error       |
| T-W1  | AM, AR             | R27: a version in force and no payslip in force                                                                                                           | warning     |
| T-W2  | AM, AR             | R29: outside the window                                                                                                                                   | warning     |
| T-W3  | NV                 | R36: projected amounts                                                                                                                                    | warning     |
| T-W4  | NV                 | R38: a date after today                                                                                                                                   | warning     |
| T-W5  | AM, AR, NV, RT     | An IR-18 education credit was applied in the period (`l10n_do_credit_ir18` > 0): no TSS field carries it, so DGII's IR-4 will show more ISR (our design)  | warning     |
| T-W6  | AM, AR, RT         | R34: this file will replace one already generated or presented                                                                                            | warning     |
| T-W7  | AM, AR             | DT5 = `excluir` left out payments to people without a version                                                                                             | warning     |
| T-I1  | NV                 | R39: line changed by hand                                                                                                                                 | information |

- **R48.** TSS's templates do **not** check the cédula's check digit (the check is
  commented out, and the AM template keeps a list of real cédulas that fail it) [S2a].
  These files therefore check only its length (T-E5). H3's D-C2 still refuses such
  payslips (Q2).
- **R49.** TSS's structure validator (a Windows program in a `.rar` archive, S1) was not
  run and is not an oracle for tests (survey §3.1).

#### A.8 How a file is written

- **R50.** Each file is a header record, the detail records, and a summary record, in
  that order [official, S1a p.9]. Each record is followed by the line end of R18, the
  last one included. Nothing else is written (no byte order mark, no blank line).
- **R51.** Field formats [official, S1a; padding as TSS's templates write it, S2]:
  - amounts: 16 positions, 13 digits with leading zeros, a point, 2 decimals
    (`0000000060000.00`);
  - text (`AN`) fields and document numbers: left-aligned, padded with spaces on the
    right;
  - RNCs (employer and agent), sex and dates: right-aligned, padded with spaces on the
    left; an empty one is all spaces;
  - nómina key: 3 digits with leading zeros; income type: 4 digits;
  - dates `DDMMAAAA`, periods `MMAAAA`;
  - the summary count: 6 digits with leading zeros, counting the header and the summary.
- **R52.** Names are written as stored, in their case, with the encoding of R18.
- **R53.** A file's bytes are reproducible: generating twice from the same data gives
  the same bytes (tests compare SHA-256 values, Appendix B).

### B. Profit sharing (`l10n_do_payroll_profit_sharing`)

#### B.1 Rules built in, and decisions

Built in from the Labour Code (CT, Ley 16-92) and its regulation (Reg. 258-93, art. 32
as amended by Decreto 565-99) [official, S4]:

- **R54.** **Pool**: 10 % of the company's annual net profit, computed before income tax
  and before bonuses to board members, directors, administrators or managers, shared
  among workers on contracts **for an indefinite time** (CT arts. 223, 227). The 10 % is
  the dated figure `DO_BONIF_PORCENTAJE` = 10 from 1992-05-29 (source "CT art. 223").
- **R55.** **Days**: 45 days of ordinary salary for under 3 years of continuous service,
  60 days from 3 years (CT art. 223). Figures `DO_BONIF_DIAS_MENOS_3` = 45 and
  `DO_BONIF_DIAS_3_O_MAS` = 60 from 1992-05-29. The daily divisor is H3's
  `DO_DIVISOR_DIARIO` (23.83).
- **R56.** **Cap of each worker** (computed unrounded and rounded half up once, our
  design as H3 Example F):
  - a worker **employed for the whole fiscal year** under indefinite versions with **one
    year or more** of service: daily salary (DP1) × days (Reg. 258-93 art. 38 b, c);
  - **any other worker** (less than one year of service, joined or left during the
    year): ordinary salary earned in the fiscal year ÷ 12 ÷ 23.83 × days (Reg. 258-93
    art. 38 a, d; CT art. 223: "proporcional al salario del tiempo trabajado").
    "Ordinary salary earned" is what H3 R99 sums (lines flagged ordinary salary on
    confirmed payslips, refunds subtracted), taken only from payslips whose version has
    an indefinite contract type.
- **R57.** **Split**: if the pool covers the sum of the caps, each worker gets the cap.
  Otherwise each worker gets cap × pool ÷ sum of caps (Reg. 258-93 art. 38 e), rounded
  half up to the cent; the run shows the difference between the pool and the total
  split, if rounding leaves one (warning P-W2; our design: no cent is moved between
  workers).
- **R58.** **Deadline**: payment between 90 and 120 days after the fiscal year closes
  (CT art. 224). A payment date more than 120 days after the close gives warning P-W1
  (our reading: the article sets the latest date, so earlier payment is not warned).
- **R59.** **Taxes** [official unless marked]: the payment is taxable for ISR as other
  pay and irregular pay (H3 D6 applies); it is not in the TSS or INFOTEP salary (TSS FAQ
  q.20 lists "bonificaciones" under "Otras remuneraciones", S3); the worker pays INFOTEP
  0.5 % of it, withheld by the employer (Ley 116-80 art. 24 b, quoted by TSS, S1b),
  dated figure `DO_INFOTEP_BONIF` = 0.50 (%) from 1980-01-01; it is not ordinary salary
  (CT art. 219 excludes it from the Christmas salary). No source reduces the ISR base by
  the INFOTEP 0.5 %; it is not deducted (DGII's IR-3 guide excludes only AFP and SFS, H3
  S14).
- **R60.** The module ships these decisions (R12):

| Code | Question (Spanish in Appendix D)                                                                        | Options and their source                                                                                                                                                                                                                                                                                                                                    | Needed when                                 |
| ---- | ------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| DP1  | For a worker employed the whole year with one year or more of service, which daily salary sets the cap? | **salario_vigente**: the monthly wage of the version in force on the last day of the fiscal year ÷ 23.83 (Reg. 258-93 art. 32 d: the month's salary ÷ 23.83) [S4]. **promedio_ejercicio**: ordinary salary earned in the fiscal year ÷ 12 ÷ 23.83 (art. 38 b and c speak of the "salario diario promedio"; art. 38 a and d average the year this way) [S4]. | a run has a worker of the first case of R56 |
| DP2  | On which date is continuous service counted for the 45 or 60 days?                                      | **cierre**: the last day of the fiscal year, or the exit date for a worker who left (CT art. 223 and Reg. art. 38 measure service against the fiscal year) [S4]. **pago**: the payment date of the run (CT art. 224: the participation becomes payable 90 to 120 days after the close) [S4].                                                                | any run                                     |
| DP3  | Is the company exempt from profit sharing (CT art. 226)?                                                | **no**. **agricola_industrial_3_anios**: agricultural, agro-industrial, industrial, forestry or mining company in its first three years of operation, unless agreed otherwise. **agricola_capital**: agricultural company with capital up to RD$1,000,000. **zona_franca**: free-zone company. All from CT art. 226 [S4].                                   | any run                                     |
| DP4  | To which payments does the INFOTEP 0.5 % apply?                                                         | **solo_participacion**: profit sharing only (CT Title VIII, "participación en los beneficios"; TSS's BO file and FAQ q.27 speak of "bonificaciones" for INFOTEP) [S4, S1b, S3]. **participacion_e_incentivos**: profit sharing and the "Incentivos y bonos" item `DO_INC` (Ley 116-80 art. 24 b: "utilidades y bonificaciones", as quoted by TSS) [S1b].    | a payslip has the `DO_INC` item             |

- **R61.** A run of a company whose DP3 answer in force on the last day of the fiscal
  year is not `no` is refused with P-E1, naming the ground.

#### B.2 The profit sharing run

- **R62.** **Setup**: on `hr.contract.type` a field **Por tiempo indefinido (CT
  art. 223)**, editable by payroll managers; nothing is flagged on install (our design:
  the company decides which of its contract types are indefinite). A run with no flagged
  type stops with P-E2.
- **R63.** A **run** (menu Nómina › Presentaciones › Participación en los beneficios)
  has: company; fiscal year start and end (proposed from the company's fiscal year end
  in Community, the last closed one; a fiscal year that is not a calendar year is
  allowed); **Beneficio neto antes del ISR** (typed) with a required **Fuente del
  beneficio** (text, for example "IR-2 2026") and an optional attachment (P-E3 without a
  source); the pool (computed, R54); the payment date; the decisions used; lines; state
  **Borrador → Calculado → Confirmado → Pagado**.
- **R64.** **Calcular** lists every employee with a version overlapping the fiscal year
  whose contract type is flagged indefinite. Each line shows: service start (H3 R100),
  service years on the DP2 date, days (45 or 60), whether the worker was employed the
  whole year, the ordinary salary of the year, the daily salary used, the cap, the
  share, and the INFOTEP 0.5 % of the share. Employees with other contract types are not
  listed. With a profit of zero or less the pool is zero, there are no lines, and the
  run shows information P-I1; it can be confirmed as "sin participación".
- **R65.** **Confirmar** (payroll manager) freezes the lines, stores the decisions used,
  generates the run's PDF "Cálculo de la participación en los beneficios" (company,
  fiscal year, profit and its source, pool, one row per worker as in R64, totals,
  decisions and who confirmed) and attaches it. A confirmed run cannot be recomputed or
  changed (P-E4); **Crear corrección** creates a new draft run linked as "corrige a" it
  (our design; the payments already made are corrected through H3 section J).

#### B.3 Paying it through the payroll

- **R66.** **Crear pagos** on a confirmed run, for each line with a share above zero:
  - if the employee has a version in force on the payment date, it adds the input
    `DO_BONIF` with the share to the employee's Dominican payslip of the payment month,
    creating a draft monthly payslip for that month if none exists (for fortnightly
    employees, the second fortnight);
  - otherwise (the worker has left) it creates a draft payslip with the structure **Pago
    de participación RD** (R68) for the payment month, on the worker's last indefinite
    version. The run links every payslip it touched and moves to **Pagado** when all of
    them are confirmed.
- **R67.** The module adds to H3's structures the pay item **`DO_BONIF` "Participación
  en los beneficios"** with flags (H3 R37): TSS base no, INFOTEP base no, ISR taxable,
  irregular yes, ordinary salary no, TSS-file field "other" (R59); and the deduction
  **`DO_INFOTEP_BONIF` "Retención INFOTEP 0.5 %"** = round(0.5 % × the payslip's amounts
  subject to it: `DO_BONIF`, and `DO_INC` when DP4 = `participacion_e_incentivos`). H3's
  net pay subtracts it (it is a deduction).
- **R68.** **Pago de participación RD** is a structure with a new H3 structure kind
  "bonus" whose period is one calendar month. Its rules: `DO_BONIF` (input),
  `DO_INFOTEP_BONIF`, the ISR of H3 R51 with a regular base of zero and irregular pay
  equal to `DO_BONIF` (so D6 `anualizar_todo` gives round(tax(12 × B) ÷ 12) and
  `marginal` gives round(tax(B))), and net pay. It has no SFS, AFP, SRL or employer
  INFOTEP. the stored values of H3 R98 are written as for any payslip.
- **R69.** Accounts [official: codes of Community's `l10n_do` chart, S12]: `DO_BONIF`
  debits **61010800** "Bonificaciones y Gratificaciones"; `DO_INFOTEP_BONIF` credits
  **21030404** "Retención de INFOTEP (0.5%)" with the TSS partner (H3 R83, R88). These
  mappings take effect with H3's accounting step I8.

#### B.4 INFOTEP bonus file (BO)

- **R70.** A BO document is for one company and one period (the month the bonuses were
  paid). Its lines are one per employee with payslips in force in that month (R21) whose
  items subject to the 0.5 % (R67) add up to more than zero; the amount is that sum. It
  includes former workers (R66). Layout: Appendix A.4.
- **R71.** Identity and names as R24. Checks of R47 marked for BO apply.
- **R72.** The file name is `<RNC>_<MMAAAA>_BO.txt` [official, S1b p.5]. TSS computes a
  separate INFOTEP liquidation from it, paid apart from the monthly notice [official,
  S1b pp. 4–5].

### C. Payroll reports (`l10n_do_payroll_reports`)

All reports read only payslips in force (R21) and their stored values; none recomputes a
payslip. Each is shown on screen and can be downloaded as PDF and XLSX (written with
`XlsxWriter`, already required by Community; our design). The department of a payslip is
its version's department, or "Sin departamento".

- **R73.** **Registro de nómina**, for a pay run or for a period: one row per payslip
  with employee, document, department, one column per salary rule with a non-zero total
  among the rows (in rule sequence, grouped under earnings, deductions and employer
  contributions), net pay and employer cost (H3 R40); a totals row.
- **R74.** **Acumulado anual por empleado**, for a year, up to a month, for one or more
  employees: one row per month with gross pay, TSS base, INFOTEP base, SFS, AFP,
  dependants' charge, ISR base, ISR before credits, IR-13 and IR-18 credits, ISR
  withheld, other pay, exempt income and net pay; totals for the year to date.
- **R75.** **Costo patronal por departamento**, for a range of months: per department,
  gross pay, employer SFS, AFP, SRL, INFOTEP, total employer contributions, total cost
  (gross + contributions) and the number of employees with payslips in force; totals.
- **R76.** **Plantilla de personal**, on a date: per department, the employees with a
  version in force on that date, split by contract type and by sex; and for the month of
  the date, the hires and exits (R35's `IN` and `SA` events).
- **R77.** **Verificación del ISR (IR-3)**, for a month, one row per employee of R25:
  - **Ingreso gravado según nómina**: Σ `l10n_do_salary_isr` + Σ
    `l10n_do_other_pay_total` + Σ `l10n_do_other_employers_pay`;
  - **Ingreso gravado según archivo**: the same from the **reference TSS document** of
    the month: the latest presented AM, AR or RT (else the latest generated one), where
    an RT presented after the AM or AR replaces the ISR fields; Salario ISR zeros means
    Salario_SS (DT2);
  - **ISR retenido** (Σ `l10n_do_isr_withheld`), **crédito IR-18 aplicado** (Σ
    `l10n_do_credit_ir18`), and **ISR según IR-4 (DGII)**, typed by the user from DGII's
    per-employee sheet, with its difference to ISR retenido;
  - a **status**: "Sin archivo" (no reference document), "Diferencia" (the two incomes
    differ; the row says "corrija con un AR o una RT"), "Crédito IR-18" (a credit was
    applied, so DGII's figure will be higher), "Sin IR-4" (not typed), or "Cuadra". The
    footer gives the month's total ISR withheld, to compare with the IR-3 total.
- **R78.** Typed IR-4 amounts are stored per company, month and employee with who typed
  them and when; changing one keeps the previous value in the chatter (our design).
- **R79.** **Verificación anual (IR-13)**, for a calendar year: one row per employee
  with the twelve monthly statuses of R77, the year's taxable income per payroll and per
  reference documents, exempt income, ISR withheld and IR-4 amounts typed; months with
  payslips and no reference document are flagged "Sin archivo" [official: IR-13 is the
  yearly summary of the IR-3s, corrected only through TSS files, survey §3.2].
- **R80.** Reports are read-only and open to payroll officers and managers only (R13).

### D. Labour forms (`l10n_do_payroll_labour_forms`)

The Ministry of Labour takes these forms only in its online office; the bulk-upload text
file is made by a template that is available only after login, so no public layout
exists (survey §3.3, Q5). These lists carry the data the portal asks for, for the user
to type or paste.

- **R81.** **Setup fields** (our design, each editable by payroll managers):
  - on `hr.contract.type`: **Clase para formularios DGT**: `fijo` (indefinite, or for a
    determined work or service), `movil_ocasional`, `estacional` [official: the three
    classes of Reg. 258-93 arts. 15, 18, 19, S4];
  - on `hr.job`: **Código de ocupación (Ministerio de Trabajo)**, from the Ministry's
    occupation catalogue, typed by the user [official: the DGT forms ask for the
    catalogue code and a description, S5];
  - on `resource.calendar`: **ID de turno (OVI)**; on `hr.work.location`: **ID del
    establecimiento (RNL)**, 4 digits [official: the last four digits of the
    establishment's RNL, S5];
  - on `hr.employee`: **Discapacidad** (text; empty prints "Ninguna") [official: the
    form asks for it, S5];
  - per company: **Tipos de ausencia de vacaciones** (leave types whose validated time
    off are the year's vacation dates).
- **R82.** **DGT-3 Planilla de personal fijo**, for a company, a year and a reference
  date (default 1 January of the year): one row per employee whose version in force on
  the reference date has a contract type of class `fijo`, with the columns of Appendix
  E.1. Due: within 15 days of starting activities, and renewed every year by 15 January
  [official, Reg. 258-93 art. 15, S4]; the document shows the due date.
- **R83.** **DGT-4 Cambios en la planilla de personal fijo**, for a month: rows of type
  **Ingreso** (a `fijo` employee's service start in the month), **Salida** (the end of
  employment in the month) and **Modificación** (a new version in the month that changes
  wage, job position, working schedule or work location; one row per changed item, with
  old and new values), columns of Appendix E.2 [official: the change types of S5 p.24;
  items of S5 p.21]. Vacation-date changes are added as manual rows. Due: within 5 days
  after the month ends [official, Reg. 258-93 art. 17, S4].
- **R84.** **DGT-5 Relación de personal móvil u ocasional**, for a month: one row per
  employee with a version of class `movil_ocasional` overlapping the month, with the
  dates worked in the month, columns of Appendix E.3. Due: within 5 days after the month
  ends [official, Reg. 258-93 art. 18, S4].
- **R85.** Each list is a filed document (section 2.B) of kind `DGT3`, `DGT4` or `DGT5`;
  **Generar archivo** stores a PDF and an XLSX together (one filed document, two
  attachments, both hashed). Rows can be excluded, added or edited while in Borrador (as
  R39). File names `DGT3_<RNC>_<AAAA>.xlsx`, `DGT4_<RNC>_<MMAAAA>.xlsx`,
  `DGT5_<RNC>_<MMAAAA>.xlsx` and the same with `.pdf` (our design).
- **R86.** Checks: **L-E1** an employee without cédula, NSS or passport, and **L-E2** a
  salary not above zero, are errors; **L-W1** job position without occupation code,
  **L-W2** schedule without shift ID, **L-W3** an establishment ID that is not 4 digits,
  **L-W4** a salary with cents (the portal asks for the salary "sin puntos ni comas",
  S5), and **L-W5** more than one vacation period in the year (only the first is listed)
  are warnings.
- **R87.** Document types in these lists: `C` cédula, `N` NSS, `P` passport, chosen as
  R24. The portal also accepts `M` (migration card) and `I` (Interior card) [S5]; the
  suite does not store those documents, so they are never produced (users type them in
  the portal).
- **R88.** Nothing here produces the portal's upload file, DGT-2, DGT-9, DGT-11 or
  DGT-12.

## Data

In our own terms; model names are the implementer's choice under each module's prefix.

- **Filed document** (`l10n_do_payroll_tss`): kind, company, period (month or year),
  state, lines, checks, decision answers used, bytes and name of each output, SHA-256,
  generated by/at, presented date, reference, presented by/at, discard reason, "corrige
  a" link, RT payment confirmation (who, when), download log in chatter.
- **TSS line**: employee, payslips used, nómina key, change type, start and end dates
  (NV), document type and number, names, sex, birth date, each amount of Appendix A,
  agent RNC, income type, exempt amounts by code, worker type (RT), projected flag,
  original proposed values and who changed them (NV).
- **Nómina TSS**: company, key, name; company default. **Version**: Nómina TSS; income
  type values (field of H3 R36). **Employee**: Nombres, Primer apellido, Segundo
  apellido (TSS). **Company**: encoding, line end. **Payslip**: `l10n_do_salary_isr`
  (R23).
- **Profit sharing run**: company, fiscal year dates, profit, source, attachment, pool,
  payment date, state, decisions used, "corrige a", PDF; **run line**: employee, service
  start, years, days, whole-year flag, ordinary salary, daily salary, cap, share,
  INFOTEP 0.5 %, payslip created or updated. **Contract type**: indefinite flag.
  **Salary rules**: `DO_BONIF`, `DO_INFOTEP_BONIF`; structure "Pago de participación
  RD"; H3 structure kind "bonus".
- **IR-4 amount** (`l10n_do_payroll_reports`): company, month, employee, amount, typed
  by, at.
- **Labour forms**: contract type DGT class; job occupation code; calendar shift ID;
  work location establishment ID; employee disability text; company vacation leave
  types; DGT rows (type, employee, document, columns of Appendix E, old and new values).
- **Dated figures** added: `DO_BONIF_PORCENTAJE`, `DO_BONIF_DIAS_MENOS_3`,
  `DO_BONIF_DIAS_3_O_MAS`, `DO_INFOTEP_BONIF`. **Decisions** added: DT1–DT5, DP1–DP4.

## Acceptance tests

### Fixtures

H3's shared fixtures (`specs/l10n_do_payroll.md`, "Fixtures"): company **"Prueba Nómina
SRL"**, RNC `199000013`, medium size, SRL 1.10 %; **Ana Ficticia Pérez** (cédula
`99900000011`, Ventas, 60,000.00 from 2025-01-01), **Bruno Inventado Gómez** (cédula
`99900000029`, Administración, 300,000.00 from 2025-01-01), **Carla Ejemplo Díaz**
(cédula `99900000037`, Ventas, 25,000.00 from 2025-01-01); users payroll manager,
payroll officer, HR user, accountant. Added here (all fictional):

- Bruno's withholding-agent row `otro_agente`, RNC `199000048`, from 2025-01-01.
- **Frank Extranjero Lima**: passport `X0000001`, no cédula, no NSS, "cotiza" = no, sex
  male, birthday 1990-04-15, Nombres (TSS) "Frank", Primer apellido (TSS) "Extranjero",
  Segundo apellido (TSS) "Lima", wage 60,000.00 from 2025-01-01 (H3 test 29).
- **Elena Nueva Ruiz**: cédula `99900000078`, Ventas, version from 2026-04-01, wage
  45,000.00.
- **Gabriela Prueba Soto**: cédula `99900000086`, versions from 2022-06-01, wage
  30,000.00. **Hugo Salida Mota**: cédula `99900000094`, versions from 2020-02-01 to
  2026-06-30, wage 45,000.00. **Irene Reciente Vega**: cédula `99900000102`, version
  from 2026-07-01, wage 36,000.00. **Jorge Temporal Cruz**: cédula `99900000110`,
  contract type "Temporal" (not indefinite), wage 35,000.00 from 2026-01-01. **Luis
  Umbral Paz**: cédula `99900000128`, versions from 2024-02-15, wage 40,000.00.
- **Karen Residente Gil**: no cédula, NSS `199000106` (valid by T-E6), passport
  `Y0000002`, sex female, birthday 1995-02-02, wage 40,000.00 from 2026-05-01.
- Contract types "Indefinido" (flagged indefinite, DGT class `fijo`), "Temporal" (DGT
  class `fijo`, not indefinite) and "Ocasional" (DGT class `movil_ocasional`). Every
  employee above except Jorge uses "Indefinido".
- Nómina TSS `001` "Nómina principal" (default). Encoding `windows-1252`, line end
  `CRLF`. Unless a test says otherwise, these answers are recorded from 2025-01-01 by
  the payroll manager: D6 `anualizar_todo`, DT1 `instructivo`, DT2 `ceros`, DT3
  `aplicado`, DT4 `ss_cero`, DT5 `incluir`.
- "March 2026 payslips" means H3 monthly payslips computed and confirmed for every
  employee with a version in the month. Amounts of payslips are those H3's tests give.

Tests that need an H3 step not yet built say so; they are added when that step is
merged.

### TSS files

1. (R21–R33, R50–R53, DT2 `ceros`, DT4 `ss_cero`) March 2026 payslips of Ana (input
   `DO_INC` 10,000.00), Bruno, Carla (input `DO_VIAT` 5,000.00) and Frank, all
   confirmed. An AM for `032026`, generated: the bytes are Appendix B.1 exactly, 1,305
   bytes, SHA-256 `6c88ec1ca61f2e716a4c674102997ecc83582a9a03a1692dcb84b459f97d647a`,
   name `AM_199000013_032026.txt`, state Generado. Carla's line is 330 characters (one
   `02` block), the others 312.
2. (DT2 `monto`, DT4 `ss_reportado`) Same data and these answers: Appendix B.2, SHA-256
   `ac084040921ac2f1ac66a1f7b90b6cb8c29b0e815867f1e8d6d578ed8a18d681`.
3. (R12, T-E16) Same data, no DT answer: Comprobar lists T-E16 naming DT2 and DT4 in one
   message. Without Frank's payslip, only DT2.
4. (R17, DT1, T-E19) Carla's version with income type `0003` and DT1 unanswered: T-E16
   naming DT1. With DT1 = `instructivo` her line ends `0003` before the block; with
   `plantilla`, error T-E19 naming `0003`. Income type `0009` with `instructivo`: T-E19.
5. (R26, T-E2) Bruno's March 2026 payslip in draft: Calcular stops with T-E2 naming it.
6. (R27, T-W1) Carla has no March 2026 payslip: warning T-W1 naming her; the file has 3
   detail lines and summary `S000005`.
7. (R24, R47) Refusals, each alone on top of test 1's data: Karen with a version from
   2026-03-01, a confirmed March payslip and her NSS changed to `199000107`: T-E6; Frank
   without birthday: T-E8 naming "fecha de nacimiento"; Frank's Nombres (TSS) "Frank2":
   T-E9 naming "2"; Frank's Nombres (TSS) "Françoise": T-E9 naming "ç"; company VAT
   `19900001`: T-E1.
8. (R18, R52) A passport worker with Nombres (TSS) "Ñúñez" and Primer apellido (TSS)
   "Peña": with `windows-1252`, bytes 31–35 of the line are `D1 FA F1 65 7A` and bytes
   81–84 are `50 65 F1 61`; with `ascii` the same positions hold "Nunez" and "Pena";
   with `LF` the file of test 1 is 1,299 bytes.
9. (R4–R11, G-E1, G-E2) Test 1's AM marked presented on 2026-04-02 with reference
   "SUIR-0001": writing a line or its bytes, deleting, discarding and returning to draft
   are refused (G-E1, G-E2) for the payroll manager. Crear corrección on 2026-04-10
   gives a draft **AR** for `032026` linked to it; the AM's bytes and SHA-256 are
   unchanged.
10. (R7, G-E3) The AM's stored bytes changed by SQL: Descargar is refused with G-E3 and
    the document shows an error check.
11. (R21) After test 1's AM, Ana's March payslip is refunded (OCA refund) and a new
    March payslip with input `DO_COM` 10,000.00 and `DO_INC` 10,000.00 is confirmed
    (once H3 step I6 is merged, its reversal of H3 R79 takes the place of the OCA refund
    here). A new AR for `032026`: Ana's line has Salario_SS `0000000070000.00`, Salario
    ISR zeros (`ceros`), Otras remuneraciones `0000000010000.00`, Salario INFOTEP zeros;
    the refunded payslip and the refund are not counted.
12. (R29, T-W2) With today 2026-04-10 the new-document form proposes AR for `032026`;
    creating an AM instead shows T-W2. With today 2026-03-20 it proposes AM.
13. (R32, DT3) Ana with an IR-13 credit of 5,000.00 notified 2026-03-05 and March and
    April 2026 payslips without inputs (H3 test 27: credit used 3,486.65 in March,
    1,513.35 in April): March AM Saldo a favor = `0000000003486.65` with `aplicado`,
    `0000000005000.00` with `disponible`; April = `0000000001513.35` with either.
14. (R35–R37, R40) April 2026: Elena's version from 2026-04-01; Ana's second version
    from 2026-04-01 with wage 66,000.00; Bruno's version ending 2026-04-30 with no
    successor; April payslips confirmed. An NV for `042026` proposes exactly IN for
    Elena (01042026), AD for Ana (01042026) and SA for Bruno (30042026); the file is
    Appendix B.3, SHA-256
    `5ac94db27ba4d55f5d97df8763e583916a449cf69d59ee9a0989d0a6f85553cb`.
15. (R36, T-W3, R39, T-I1) Same, before the April payslips exist (Bruno's and Ana's
    March ones only): Elena's IN line is projected with Salario_SS `0000000045000.00`
    and warning T-W3. The officer changes it to 43,000.00: information T-I1 names the
    officer; the original 45,000.00 stays on the line.
16. (R24, R36) Karen (no cédula, NSS `199000106`) hired 2026-05-01, May payslip
    confirmed: her NV IN line begins `D001IN01052026        N199000106` and has spaces
    where names, sex and birth date go.
17. (R35, R38, needs H3 I5) María Modelo Reyes (H3 test 23's employee) on maternity
    leave 2026-04-06 to 2026-07-12, leave type with code `LM`, April payslip confirmed:
    the NV of `042026` proposes an `LM` line with start `06042026` and end `12072026`;
    with today 2026-05-01, warning T-W4.
18. (R43–R46, T-E20) RT for `032026` on test 1's data: Generar without the payment tick
    fails with T-E20; with it, the file is Appendix B.4, SHA-256
    `8b374b732afb6b9dbf153f29ce2f3a3431493d38b75a67a0889639f4b00c2ec3`.
19. (T-W5) H3 test 28 with D8 = `compensar` (IR-18 credit of 5,000.00): the March AM has
    warning T-W5 naming Ana and 3,486.65.
20. (R3) Tests 1, 14 and 18 with outgoing connections blocked (socket connect patched to
    raise): all succeed.
21. (R13) The HR user and the accountant get an access error reading a filed document or
    Nóminas TSS; the payroll officer cannot mark presented, discard or answer DT1.

### Profit sharing

Fiscal year 2026 (calendar year), payment date 2027-04-15, DP2 = `cierre`, DP3 = `no`,
DP4 = `solo_participacion`, D6 = `anualizar_todo` unless a test says otherwise.

22. (R54–R57, R64, survey Example G) Only Ana and Gabriela, DP1 = `salario_vigente`,
    profit 5,000,000.00, source "IR-2 2026": pool 500,000.00; Ana 2 years on 2026-12-31,
    45 days, cap 113,302.56; Gabriela 4 years, 60 days, cap 75,535.04; shares equal the
    caps; INFOTEP 0.5 % 566.51 and 377.68.
23. (R57) Same with profit 1,000,000.00 (pool 100,000.00): shares 60,000.00 and
    40,000.00; no P-W2.
24. (R56, R64) Ana, Gabriela, Hugo, Irene and Jorge; 2026 payslips confirmed for Hugo
    (January–June) and Irene (July–December); profit 1,500,000.00 (pool 150,000.00).
    Jorge is not listed. Hugo (left, ≥ 3 years): 270,000.00 ÷ 12 ÷ 23.83 × 60 =
    56,651.28; Irene (< 1 year): 216,000.00 ÷ 12 ÷ 23.83 × 45 = 33,990.77; caps total
    279,479.65; shares Ana 60,810.81, Gabriela 40,540.54, Hugo 30,405.41, Irene
    18,243.24, total 150,000.00.
25. (DP1) Ana with a second version from 2026-07-01 at 66,000.00 and all 2026 payslips
    confirmed, pool 500,000.00: cap 124,632.82 with `salario_vigente`, 118,967.69 with
    `promedio_ejercicio`. Without an answer, Calcular stops naming DP1.
26. (DP2) Luis (from 2024-02-15), pool 500,000.00: 45 days and cap 75,535.04 with
    `cierre`; 60 days and cap 100,713.39 with `pago`.
27. (R61, DP3) DP3 = `zona_franca` from 2026-01-01: Calcular is refused with P-E1.
28. (R62, P-E2; R63, P-E3; R64, P-I1) No contract type flagged: P-E2. No source: P-E3.
    Profit −20,000.00: pool 0.00, no lines, P-I1; the run confirms as "sin
    participación".
29. (R58, P-W1) Payment date 2027-05-01 (121 days after the close): warning P-W1 naming
    2027-04-30; 2027-04-30 gives none.
30. (R65, R66, R67, needs H3 2027 figures) Test 22's run confirmed, Crear pagos: Ana's
    April 2027 draft payslip has input `DO_BONIF` 113,302.56. Computed: SFS 1,824.00 and
    AFP 1,722.00 (the bonus is not in the TSS base), `DO_INFOTEP_BONIF` 566.51, ISR
    29,793.31 with D6 `anualizar_todo` and 24,751.01 with `marginal`, net 139,396.74 and
    144,439.04. Gabriela: `DO_INFOTEP_BONIF` 377.68; ISR 13,294.68 (`anualizar_todo`) or
    0.00 (`marginal`); net 90,089.68 or 103,384.36. The warnings of H3 for the 2027
    provisional scale appear.
31. (R66, R68) Test 24's run confirmed and paid on 2027-04-15: Hugo (no version in
    force) gets a draft payslip with structure "Pago de participación RD" for April
    2027: `DO_BONIF` 30,405.41, `DO_INFOTEP_BONIF` 152.03, ISR 0.00 with either D6
    answer (12 × 30,405.41 = 364,864.92 is below 480,000.00), net 30,253.38; no SFS,
    AFP, SRL or employer INFOTEP line.
32. (R70–R72) BO for `042027` after test 30's payslips are confirmed: Appendix B.5,
    SHA-256 `9408ea2cf3723377a514058f40eb660575a38b09ee6f386585818d2b94fb6a1e`, name
    `199000013_042027_BO.txt`.
33. (DP4, R67, R70) Ana's April 2027 payslip also has input `DO_INC` 10,000.00: with
    `solo_participacion` `DO_INFOTEP_BONIF` is 566.51 and her BO amount 113,302.56; with
    `participacion_e_incentivos` 616.51 and 123,302.56.
34. (DT5) Test 31 with every April 2027 payslip confirmed; AM for `042027`: with DT5 =
    `incluir` Hugo's line has Salario_SS and Salario ISR zeros and Otras remuneraciones
    `0000000030405.41`; with `excluir` he has no line and warning T-W7 names him.
35. (R65, P-E4) Changing a line of a confirmed run is refused with P-E4; Crear
    corrección creates a draft run linked to it.

### Reports

36. (R73) Register of H3 test 37's run "Nómina marzo 2026" (Ana and Bruno): totals gross
    360,000.00, SFS 8,883.79, AFP 10,332.00, ISR 63,152.14, net 277,632.07, employer SFS
    20,719.11, AFP 25,560.00, SRL 1,681.81, INFOTEP 3,600.00, employer cost 51,560.92.
    The XLSX has the same totals row.
37. (R74) Ana, January–March 2026 payslips (no inputs): year to date gross 180,000.00,
    SFS 5,472.00, AFP 5,166.00, ISR 10,459.95, net 158,902.05.
38. (R75) March 2026, Ana and Bruno: Ventas 69,774.00 total cost (1 employee),
    Administración 341,786.92 (1), total 411,560.92.
39. (R76) On 2026-03-31 with Ana, Bruno and Carla: Ventas 2, Administración 1; hires 0,
    exits 0. On 2026-04-30 with test 14's data: hires 1 (Elena), exits 1 (Bruno).
40. (R77, R78) Test 1's AM presented. Ana: payroll 70,000.00, file 70,000.00, ISR
    5,486.65, status "Sin IR-4"; the officer types 5,486.65: "Cuadra". Frank: ISR
    4,195.85. Month total ISR withheld 9,682.50. Then test 11's correction without a new
    file: Ana's payroll 80,000.00, file 70,000.00, "Diferencia".
41. (R77) H3 test 28 with `compensar`: Ana's status "Crédito IR-18", credit 3,486.65.
42. (R79) Ana's January–March 2026 payslips; AMs presented for January and March only:
    the IR-13 row shows February "Sin archivo" and year taxable income 180,000.00 per
    payroll and 120,000.00 per files.

### Labour forms

43. (R81, R82) Ana's job "Vendedora" with occupation code `999901`, her schedule with
    shift ID `1`, work location with establishment ID `0001`, a validated vacation
    2027-07-05 to 2027-07-23 of a leave type listed for vacations. DGT-3 for 2027: Ana's
    row is exactly the values of Appendix E.1's example; Jorge (Temporal, class `fijo`)
    is listed; an employee on "Ocasional" is not.
44. (R83) April 2026 with test 14's data: DGT-4 rows Ingreso Elena 01/04/2026;
    Modificación Ana "Salario" 60,000.00 → 66,000.00 on 01/04/2026; Salida Bruno
    30/04/2026.
45. (R84) "Oscar Ocasional Ramos" (cédula `99900000136`, class `movil_ocasional`, wage
    20,000.00) with a version from 2026-03-10 to 2026-03-20: DGT-5 for March 2026 has
    one row with those dates.
46. (R86) Ana's job without occupation code: warning L-W1; Frank without passport: error
    L-E1; a wage of 27,489.60: warning L-W4.
47. (R85, R4–R11) DGT-4 generated: PDF and XLSX stored with SHA-256; marked presented
    with reference "OVI-2026-04"; edits refused with G-E1.

### Browser tours

48. (R5, R8; tour) The payroll officer opens Nómina › Presentaciones › Archivos TSS,
    creates the AM of March 2026, runs Comprobar, sees no error, generates and downloads
    it; the payroll manager marks it presented. All labels in Spanish.
49. (R63–R66; tour) The payroll manager creates the 2026 profit sharing run, types the
    profit and source, computes, confirms and creates the payments.
50. (R77; tour) The accountant with payroll officer rights opens Verificación del ISR
    for March 2026 and types an IR-4 amount.
51. (R83, R85; tour) The payroll officer creates the DGT-4 of April 2026, excludes a row
    and generates the list.

## Integrations

None. TSS (SUIR), DGII and the Ministry of Labour (OVI) receive nothing from the suite;
the user downloads a file or list and uploads or types it in the authority's own portal.
Layouts: TSS instructivos (S1) and templates (S2); the Ministry's SIRLA guide (S5).

## Implementation steps (issues)

Each step is one issue. "Can run with" lists steps that touch different files and can be
done at the same time by different sessions, once their dependencies are merged.

| Step | Module         | Content                                                                                                                                                       | Requirements      | Tests                    | Depends on                        | Can run with         |
| ---- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------- | ------------------------ | --------------------------------- | -------------------- |
| F1   | all four       | Skeletons of the four modules (manifests, security groups, menus, empty readmes); one short commit                                                            | R1, R2, R13       | —                        | `l10n_do_payroll` (I1–I4, merged) | —                    |
| F2   | tss            | Filed-document record and its lifecycle; Nóminas TSS; employee and version fields; encoding settings; DT1–DT5; writer and common checks; `l10n_do_salary_isr` | R3–R24, R47–R53   | 3, 7, 8, 9, 10, 20, 21   | F1                                | F6, F9, F11          |
| F3   | tss            | AM and AR                                                                                                                                                     | R25–R34           | 1, 2, 4, 5, 6, 11–13, 19 | F2                                | F4, F5, F7, F10, F12 |
| F4   | tss            | NV (IN, SA, AD, manual lines; leave lines once H3 I5 is merged)                                                                                               | R35–R42           | 14–17                    | F2 (and H3 I5 for test 17)        | F3, F5, F7, F10, F12 |
| F5   | tss            | RT                                                                                                                                                            | R43–R46           | 18                       | F2                                | F3, F4, F7, F10, F12 |
| F6   | profit sharing | Run, figures, DP1–DP4, computation, confirmation and PDF                                                                                                      | R54–R65           | 22–29, 35                | F1                                | F2, F9, F11          |
| F7   | profit sharing | Payments: `DO_BONIF`, `DO_INFOTEP_BONIF`, the bonus structure and kind, account mapping                                                                       | R66–R69           | 30, 31, 33 (part)        | F6                                | F3, F4, F5, F8, F10  |
| F8   | profit sharing | BO file                                                                                                                                                       | R70–R72           | 32, 33, 34               | F2, F3 (for test 34), F7          | F4, F5, F10, F12     |
| F9   | reports        | Register, year to date, employer cost, headcount                                                                                                              | R73–R76, R80      | 36–39                    | F1                                | F2, F6, F11          |
| F10  | reports        | IR-3 and IR-13 checks, IR-4 amounts                                                                                                                           | R77–R79           | 40–42                    | F3, F9                            | F4, F5, F7, F8, F12  |
| F11  | labour forms   | Setup fields and DGT-3                                                                                                                                        | R81, R82, R85–R88 | 43, 46                   | F1, F2 (filed document)           | F6, F9               |
| F12  | labour forms   | DGT-4 and DGT-5                                                                                                                                               | R83, R84          | 44, 45, 47               | F11                               | F3, F4, F5, F8, F10  |
| F13  | all four       | Browser tours, readmes, `CLEANROOM.md`, `docs/module-names.md` entries, catalogue entries                                                                     | R14               | 48–51                    | F2–F12                            | —                    |

After F1, three sessions can start at once: F2, F6 and F9. After F2: F3, F4, F5 and F11
in parallel (with F6 and F9 still running). F7 follows F6; F8 needs F7 and F3; F10 needs
F3 and F9; F12 follows F11. F11 needs F2 only for the filed-document record; its setup
fields can be written during F2.

## Out of scope

- Sending anything to TSS, DGII or the Ministry of Labour, or reading their answers.
- The TSS additional-dependants file (`RD`), voluntary pension contributions (always
  `0.00`), and the "child-support" exempt column beyond writing code `03` when a company
  item carries it.
- The Ministry's bulk-upload text file and forms DGT-2, DGT-9, DGT-11, DGT-12 (survey
  Q5; DGT-2 belongs to H6).
- Computing the company's net profit from the accounts; posting a profit sharing
  provision.
- Christmas salary (H5), vacation (H7), termination (H8), payment orders (H9).
- Any advice on which decision option is right.

## Open questions

Each has the default this spec uses, so implementation can start. They are also in the
PR's questions.

- **Q1. Professional review.** Will an accountant and a labour lawyer read DT1–DT5 and
  DP1–DP4, and will someone upload the example files of Appendix B to SUIR's test or
  TSS's structure validator, before these modules leave "Alpha"? _Default: they stay
  "Alpha"; each readme says the company must answer the decisions with its adviser and
  check its first file with TSS._
- **Q2. Cédula check digit in H3.** TSS's own templates do not check the cédula's check
  digit, keep a list of real cédulas that fail it, and accept TSS's identifiers for
  foreigners under `C`; H3's D-C2 refuses such payslips. Should H3 turn D-C2 into a
  warning? _Default: no change here; a separate issue for H3 is suggested._
- **Q3. Fortnightly stored values.** R22 sums the payslips of a month; this is right
  only if each fortnightly payslip stores its own share of the H3 R98 values (H3 step
  I7). _Default: H3 I7 stores each fortnight's own share; F3 adds a test when I7 is
  merged._
- **Q4. Leave lines in NV.** They need the TSS change code on leave types (H3 step I5).
  _Default: F4 ships without them (R42) and adds them when I5 is merged._
- **Q5. Encoding and line ends.** No source states them; the defaults come from how
  TSS's templates write files. _Default: `windows-1252` and `CRLF`, editable per
  company._
- **Q6. Licence.** `l10n_do_payroll` is AGPL-3 in its manifest (its spec asked for
  LGPL-3), so these modules are AGPL-3. _Default: AGPL-3; if H3 is relicensed LGPL-3,
  these can follow._
- **Q7. H3 fixture NSS numbers.** Three of the four NSS values in H3's fixtures fail
  TSS's NSS check (R47 T-E6). They are never used as documents here, because those
  employees have cédulas. _Default: no change; new fixtures here use valid NSS values._
- **Q8. RT coverage.** The instructivo does not say whether an RT listing only some
  workers leaves the others untouched. _Default: an RT always lists every worker of the
  period (R46)._
- **Q9. Profit from the accounts.** _Default: the profit is typed with its source (R63);
  computing it from the chart of accounts is a later item._

## Appendix A. File layouts field by field

Positions are 1-based. "Type" is the instructivo's (`AN` text, `N` number). "Reads"
names what the line takes (R22: summed over payslips in force). Sources: **I** = TSS
instructivo v6.0 (S1a), page; **IB** = INFOTEP instructivo v3.0 (S1b); **P** = TSS Excel
template (S2a AM v5.5, S2b NV v5.3, S2c RT v1.7, S2d BO v1.4).

### A.1 AM and AR (header 20, detail 312 + 18 per exempt block, summary 7)

| #   | Positions                 | Len     | Field (official name)                                                                                               | Type | Written                                                              | Reads                                                            | Source                                 |
| --- | ------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------- | ---- | -------------------------------------------------------------------- | ---------------------------------------------------------------- | -------------------------------------- |
| E1  | 1                         | 1       | Tipo de registro                                                                                                    | AN   | `E`                                                                  | —                                                                | I 18                                   |
| E2  | 2–3                       | 2       | Proceso                                                                                                             | AN   | `AM` or `AR`                                                         | document kind                                                    | I 18                                   |
| E3  | 4–14                      | 11      | RNC o cédula del empleador                                                                                          | N    | digits, right-aligned, spaces on the left                            | `res.company.vat`                                                | I 18; P: 2 spaces before a 9-digit RNC |
| E4  | 15–20                     | 6       | Período de autodeterminación                                                                                        | N    | `MMAAAA`                                                             | document period                                                  | I 19                                   |
| D1  | 1                         | 1       | Tipo de registro                                                                                                    | AN   | `D`                                                                  | —                                                                | I 19                                   |
| D2  | 2–4                       | 3       | Clave de nómina                                                                                                     | N    | 3 digits                                                             | version's Nómina TSS (R16)                                       | I 19; S1c                              |
| D3  | 5                         | 1       | Tipo de documento                                                                                                   | AN   | `C`, `N` or `P`                                                      | R24                                                              | I 19                                   |
| D4  | 6–30                      | 25      | Número de documento                                                                                                 | AN   | left-aligned, no dashes                                              | R24                                                              | I 19                                   |
| D5  | 31–80                     | 50      | Nombres                                                                                                             | AN   | `P` lines only, else spaces                                          | employee Nombres (TSS)                                           | I 19; S1c                              |
| D6  | 81–120                    | 40      | Primer apellido                                                                                                     | AN   | `P` lines only                                                       | employee Primer apellido (TSS)                                   | I 19                                   |
| D7  | 121–160                   | 40      | Segundo apellido                                                                                                    | AN   | `P` lines only                                                       | employee Segundo apellido (TSS)                                  | I 20                                   |
| D8  | 161                       | 1       | Sexo                                                                                                                | AN   | `M`/`F` on `P` lines, else a space                                   | version `sex`                                                    | I 20                                   |
| D9  | 162–169                   | 8       | Fecha de nacimiento                                                                                                 | N    | `DDMMAAAA` on `P` lines, else spaces                                 | employee `birthday`                                              | I 20                                   |
| D10 | 170–185                   | 16      | Salario_SS                                                                                                          | N    | amount; DT4 for non-contributors                                     | `l10n_do_base_tss`                                               | I 20; S3 q.20                          |
| D11 | 186–201                   | 16      | Aporte ordinario voluntario                                                                                         | N    | `0000000000000.00`                                                   | — (out of scope)                                                 | I 20                                   |
| D12 | 202–217                   | 16      | Salario_ISR                                                                                                         | N    | R30 / DT2                                                            | `l10n_do_salary_isr` (R23)                                       | I 20; S3 q.20                          |
| D13 | 218–233                   | 16      | Otras remuneraciones                                                                                                | N    | amount                                                               | `l10n_do_other_pay_total`                                        | I 21; S3 q.20                          |
| D14 | 234–244                   | 11      | RNC o cédula del agente de retención del ISR                                                                        | N    | right-aligned; spaces when none                                      | `l10n_do_agent_rnc` (set only for `otro_agente`)                 | I 21                                   |
| D15 | 245–260                   | 16      | Remuneraciones de otros empleadores                                                                                 | N    | amount                                                               | `l10n_do_other_employers_pay` (non-zero only for `esta_empresa`) | I 21                                   |
| D16 | 261–276                   | 16      | Ingresos exentos de ISR                                                                                             | N    | always `0000000000000.00`                                            | —                                                                | I 21; P                                |
| D17 | 277–292                   | 16      | Saldo a favor del período                                                                                           | N    | DT3, R32                                                             | `l10n_do_credit_ir13` or the IR-13 balance                       | I 22                                   |
| D18 | 293–308                   | 16      | Salario cotizable INFOTEP                                                                                           | N    | zeros when equal to D10, else amount                                 | `l10n_do_base_infotep`                                           | I 22                                   |
| D19 | 309–312                   | 4       | Tipo ingreso                                                                                                        | N    | 4 digits; `0001` when empty                                          | version Tipo de ingreso TSS                                      | I 22; P; DT1                           |
| B   | 313–330, 331–348, 349–366 | 18 each | Regalía pascual (`01`); preaviso, cesantía, viáticos e indemnizaciones (`02`); retención pensión alimenticia (`03`) | N    | only codes with amount > 0, in code order: code + 16-position amount | `l10n_do_exempt_income`                                          | I 22–23, 25; P                         |
| S1  | 1                         | 1       | Tipo de registro                                                                                                    | AN   | `S`                                                                  | —                                                                | I 23                                   |
| S2  | 2–7                       | 6       | Número de registros                                                                                                 | N    | detail lines + 2                                                     | —                                                                | I 23                                   |

### A.2 NV (header 20, detail 330 + 18 per block, summary 7)

Header as A.1 with process `NV` (positions 15–20: the period of the changes; R20.4) [I
10]. Detail [I 11–16; P NV v5.3]:

| #   | Positions | Len     | Field                                | Written                                              | Reads                         |
| --- | --------- | ------- | ------------------------------------ | ---------------------------------------------------- | ----------------------------- |
| D1  | 1         | 1       | Tipo de registro                     | `D`                                                  | —                             |
| D2  | 2–4       | 3       | Clave de nómina                      | as A.1                                               | as A.1                        |
| D3  | 5–6       | 2       | Tipo de novedad                      | `IN`, `SA`, `VC`, `LV`, `LM`, `LD`, `AD`             | R35                           |
| D4  | 7–14      | 8       | Fecha de inicio                      | `DDMMAAAA`                                           | R35                           |
| D5  | 15–22     | 8       | Fecha de fin                         | `DDMMAAAA` for leave types, else spaces              | R35, R38                      |
| D6  | 23        | 1       | Tipo de documento                    | as A.1 D3                                            | R24                           |
| D7  | 24–48     | 25      | Número de documento                  | as A.1 D4                                            | R24                           |
| D8  | 49–98     | 50      | Nombres                              | as A.1 D5                                            |                               |
| D9  | 99–138    | 40      | Primer apellido                      | as A.1 D6 (the instructivo types it `N`: a misprint) |                               |
| D10 | 139–178   | 40      | Segundo apellido                     | as A.1 D7                                            |                               |
| D11 | 179       | 1       | Sexo                                 | as A.1 D8                                            |                               |
| D12 | 180–187   | 8       | Fecha de nacimiento                  | as A.1 D9                                            |                               |
| D13 | 188–203   | 16      | Salario_SS                           | as A.1 D10, or projected (R36)                       | `l10n_do_base_tss`            |
| D14 | 204–219   | 16      | Aporte ordinario voluntario          | zeros                                                | —                             |
| D15 | 220–235   | 16      | Salario_ISR                          | as A.1 D12                                           | `l10n_do_salary_isr`          |
| D16 | 236–251   | 16      | Otras remuneraciones                 | as A.1 D13                                           | `l10n_do_other_pay_total`     |
| D17 | 252–262   | 11      | RNC o cédula del agente de retención | as A.1 D14                                           | `l10n_do_agent_rnc`           |
| D18 | 263–278   | 16      | Remuneraciones de otros empleadores  | as A.1 D15                                           | `l10n_do_other_employers_pay` |
| D19 | 279–294   | 16      | Ingresos exentos de ISR              | zeros                                                | —                             |
| D20 | 295–310   | 16      | Saldo a favor del período            | as A.1 D17 on `IN`, `AD`, `SA`; zeros otherwise      | R37                           |
| D21 | 311–326   | 16      | Salario cotizable INFOTEP            | as A.1 D18                                           | `l10n_do_base_infotep`        |
| D22 | 327–330   | 4       | Tipo ingreso                         | as A.1 D19                                           |                               |
| B   | 331–…     | 18 each | exempt blocks                        | as A.1 B                                             | `l10n_do_exempt_income`       |

### A.3 RT (header 20, detail 258 + 18 per block, summary 7)

Header: `E`, `RT`, RNC in 4–14, period in 15–20 (R20.1) [I 26 "Hasta" column; P RT
v1.7]. Detail [I 26–29; P RT v1.7]:

| #   | Positions | Len     | Field                                        | Written              | Reads                         |
| --- | --------- | ------- | -------------------------------------------- | -------------------- | ----------------------------- |
| D1  | 1         | 1       | Tipo de registro                             | `D`                  | —                             |
| D2  | 2         | 1       | Tipo trabajador                              | `N` or `P` (R43)     | version Tipo de ingreso TSS   |
| D3  | 3         | 1       | Tipo de documento                            | as A.1 D3            | R24                           |
| D4  | 4–28      | 25      | Número de documento                          | as A.1 D4            | R24                           |
| D5  | 29–78     | 50      | Nombres                                      | as A.1 D5            |                               |
| D6  | 79–118    | 40      | Primer apellido                              | as A.1 D6            |                               |
| D7  | 119–158   | 40      | Segundo apellido                             | as A.1 D7            |                               |
| D8  | 159       | 1       | Sexo                                         | as A.1 D8            |                               |
| D9  | 160–167   | 8       | Fecha de nacimiento                          | as A.1 D9            |                               |
| D10 | 168–183   | 16      | Salario_ISR (required)                       | amount, always (R44) | `l10n_do_salary_isr`          |
| D11 | 184–199   | 16      | Otras remuneraciones                         | amount               | `l10n_do_other_pay_total`     |
| D12 | 200–210   | 11      | Agente de retención                          | as A.1 D14           | `l10n_do_agent_rnc`           |
| D13 | 211–226   | 16      | Remuneraciones de otros agentes de retención | amount               | `l10n_do_other_employers_pay` |
| D14 | 227–242   | 16      | Ingresos exentos del período                 | zeros                | —                             |
| D15 | 243–258   | 16      | Saldo a favor del período                    | DT3                  | as A.1 D17                    |
| B   | 259–…     | 18 each | exempt blocks                                | as A.1 B             | `l10n_do_exempt_income`       |

### A.4 BO (header 20, detail 182, summary 7)

Header as A.1 with process `BO`; positions 15–20 the month of payment [IB 6]. Detail [IB
7; P BO v1.4]:

| #   | Positions | Len | Field               | Written           | Reads                                     |
| --- | --------- | --- | ------------------- | ----------------- | ----------------------------------------- |
| D1  | 1         | 1   | Tipo de registro    | `D`               | —                                         |
| D2  | 2         | 1   | Tipo de documento   | as A.1 D3 (R20.2) | R24                                       |
| D3  | 3–27      | 25  | Número de documento | as A.1 D4         | R24                                       |
| D4  | 28–77     | 50  | Nombres             | as A.1 D5         |                                           |
| D5  | 78–117    | 40  | Primer apellido     | as A.1 D6         |                                           |
| D6  | 118–157   | 40  | Segundo apellido    | as A.1 D7         |                                           |
| D7  | 158       | 1   | Sexo                | as A.1 D8         |                                           |
| D8  | 159–166   | 8   | Fecha de nacimiento | as A.1 D9         |                                           |
| D9  | 167–182   | 16  | Monto bonificación  | amount            | Σ payslip lines of the items of R67 (R70) |

## Appendix B. Example files

Each line below is one record; in the file every record ends with CR LF (R18 defaults).
Encoding `windows-1252`. The company RNC `199000013` has 9 digits, so it is written with
two spaces before it. Lines are long: they are shown whole, without wrapping.

### B.1 AM March 2026, DT2 `ceros`, DT4 `ss_cero` (test 1)

```text
EAM  199000013032026
D001C99900000011                                                                                                                                                         0000000060000.000000000000000.000000000000000.000000000010000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001
D001C99900000029                                                                                                                                                         0000000300000.000000000000000.000000000000000.000000000000000.00  1990000480000000000000.000000000000000.000000000000000.000000000000000.000001
D001C99900000037                                                                                                                                                         0000000025000.000000000000000.000000000000000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001020000000005000.00
D001PX0000001                 Frank                                             Extranjero                              Lima                                    M150419900000000000000.000000000000000.000000000060000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000060000.000001
S000006
```

Reading Frank's line: `D`, key `001`, type `P`, `X0000001` and 17 spaces, "Frank" in 50,
"Extranjero" in 40, "Lima" in 40, `M`, `15041990`, Salario_SS `0000000000000.00` (DT4
`ss_cero`), voluntary `0000000000000.00`, Salario ISR `0000000060000.00` (differs from
Salario_SS), other pay zeros, 11 spaces (no agent), other employers zeros, exempt total
zeros, balance zeros, INFOTEP `0000000060000.00` (differs), type `0001`.

### B.2 AM March 2026, DT2 `monto`, DT4 `ss_reportado` (test 2)

```text
EAM  199000013032026
D001C99900000011                                                                                                                                                         0000000060000.000000000000000.000000000060000.000000000010000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001
D001C99900000029                                                                                                                                                         0000000300000.000000000000000.000000000300000.000000000000000.00  1990000480000000000000.000000000000000.000000000000000.000000000000000.000001
D001C99900000037                                                                                                                                                         0000000025000.000000000000000.000000000025000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001020000000005000.00
D001PX0000001                 Frank                                             Extranjero                              Lima                                    M150419900000000060000.000000000000000.000000000060000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001
S000006
```

### B.3 NV April 2026, DT2 `ceros` (test 14)

```text
ENV  199000013042026
D001IN01042026        C99900000078                                                                                                                                                         0000000045000.000000000000000.000000000000000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001
D001AD01042026        C99900000011                                                                                                                                                         0000000066000.000000000000000.000000000000000.000000000000000.00           0000000000000.000000000000000.000000000000000.000000000000000.000001
D001SA30042026        C99900000029                                                                                                                                                         0000000300000.000000000000000.000000000000000.000000000000000.00  1990000480000000000000.000000000000000.000000000000000.000000000000000.000001
S000005
```

### B.4 RT March 2026 (test 18)

```text
ERT  199000013032026
DNC99900000011                                                                                                                                                         0000000060000.000000000010000.00           0000000000000.000000000000000.000000000000000.00
DNC99900000029                                                                                                                                                         0000000300000.000000000000000.00  1990000480000000000000.000000000000000.000000000000000.00
DNC99900000037                                                                                                                                                         0000000025000.000000000000000.00           0000000000000.000000000000000.000000000000000.00020000000005000.00
DNPX0000001                 Frank                                             Extranjero                              Lima                                    M150419900000000060000.000000000000000.00           0000000000000.000000000000000.000000000000000.00
S000006
```

### B.5 BO April 2027 (test 32)

```text
EBO  199000013042027
DC99900000011                                                                                                                                                         0000000113302.56
DC99900000086                                                                                                                                                         0000000075535.04
S000004
```

## Appendix C. Code lists

### C.1 Income types ("Tipo ingreso") [official code names, kept so users can match them]

| Code   | Name                                        | List (DT1)                        |
| ------ | ------------------------------------------- | --------------------------------- |
| `0001` | Normal                                      | both                              |
| `0002` | Trabajador ocasional (no fijo)              | instructivo v6.0 [S1a pp. 15, 22] |
| `0003` | Asalariado por hora o labora tiempo parcial | instructivo                       |
| `0004` | No laboró mes completo por razones varias   | instructivo                       |
| `0005` | Salario prorrateado semanal/bisemanal       | instructivo                       |
| `0006` | Pensionado antes de la Ley 87-01            | both                              |
| `0007` | Exento por Ley de pago al SDSS              | instructivo                       |
| `0008` | Trabajador con salario sectorizado          | instructivo                       |
| `0009` | Entrada de trabajador                       | plantilla [S2a, S2b]              |
| `0010` | Salida de trabajador                        | plantilla                         |
| `0011` | Trabajador con jornada reducida             | plantilla                         |

TSS's NV template also accepts the label "Trabajador ocasional (no fijo)" but writes
`0000` for it (a defect of the template); that is not reproduced.

### C.2 Change types (NV) [S1a p.11]

`IN` hire, `SA` exit, `VC` vacation, `LV` voluntary leave, `LM` maternity leave, `LD`
disability leave, `AD` data update (for example a salary change).

### C.3 Document types and exempt-income codes

Documents: `C` cédula (also TSS's identifier for foreigners, S1c), `N` NSS, `P` passport
[S1a]. Exempt income: `01` Christmas salary ("regalía pascual"); `02` notice, severance,
travel allowances and work-accident indemnities; `03` child-support withholding [S1a].
H3 gives `DO_VIAT` code `02`; H5 and H8 will give `DO_NAV` `01` and `DO_PREAV`, `DO_CES`
`02`.

### C.4 Characters allowed in names

As TSS's templates check them [S2a, S2b]: `A`–`Z`, `a`–`z`, space, hyphen `-`,
apostrophe `'`, grave accent `` ` ``, and `Á Ä É Ë Í Ï Ñ Ó Ö Ú Ü á ä é ë í ï ñ ó ö ú ÿ`.
The templates' list has no lower-case `ü` (it has `ÿ` where `ü` would be expected); the
suite follows the list as published.

## Appendix D. Spanish texts

Messages (placeholders in `{}`):

- **G-E1** "Este documento ya se generó y no se puede modificar. Para corregirlo, use
  «Crear corrección»."
- **G-E2** "Un documento presentado no se puede descartar, eliminar ni volver a
  borrador."
- **G-E3** "El archivo guardado no coincide con su huella y no se descargará. Avise al
  administrador de nómina."
- **T-E1** "El RNC o la cédula de la empresa debe tener 9 u 11 dígitos; tiene
  «{valor}»."
- **T-E2** "Hay nóminas de este período sin confirmar: {lista}. Confírmelas o elimínelas
  antes de preparar el archivo."
- **T-E3** "El documento no tiene ninguna línea."
- **T-E4** "{empleado} no tiene cédula, NSS ni pasaporte."
- **T-E5** "La cédula {número} de {empleado} debe tener 11 dígitos."
- **T-E6** "El NSS {número} de {empleado} no es válido: debe tener 9 dígitos y un dígito
  verificador correcto."
- **T-E7** "El pasaporte {número} de {empleado} solo puede tener letras y números, hasta
  25."
- **T-E8** "{empleado} está registrado con pasaporte y le falta: {campos}."
- **T-E9** "El campo {campo} de {empleado} no es válido para la TSS: {detalle}."
- **T-E10** "{empleado} aparece más de una vez en el documento ({detalle})."
- **T-E11** "El monto «{campo}» de {empleado} es negativo: {monto}."
- **T-E12** "La línea de {empleado} no tiene ningún monto mayor que cero."
- **T-E13** "El monto «{campo}» de {empleado} no cabe en el archivo: {monto}."
- **T-E14** "El RNC del agente de retención de {empleado} debe tener 9 u 11 dígitos."
- **T-E15** "{empleado} tiene ingresos exentos con el código {código}, que el archivo no
  admite."
- **T-E17** "El carácter «{carácter}» de {campo} de {empleado} no se puede escribir con
  la codificación {codificación}."
- **T-E18** "Novedad {tipo} de {empleado}: {problema}."
- **T-E19** "El tipo de ingreso {código} de {empleado} no está en la lista que eligió la
  empresa ({lista})."
- **T-E20** "Confirme que la notificación de pago de la TSS de este período está pagada
  antes de generar la rectificativa."
- **T-E21** "La clave de nómina «{clave}» no es válida: debe ser un número del 1 al
  999."
- **T-W1** "{empleado} tiene contrato vigente en el período pero ninguna nómina
  confirmada: no irá en el archivo, y la TSS puede tomarlo como una salida."
- **T-W2** "La autodeterminación mensual de {período} se envía hasta el {fecha}; después
  se usa la retroactiva." / "El período {período} aún está en plazo para la
  autodeterminación mensual (hasta el {fecha})."
- **T-W3** "Montos proyectados para {empleado}: todavía no hay nómina confirmada de este
  período."
- **T-W4** "La fecha {fecha} de {empleado} es posterior a hoy; la plantilla de la TSS no
  admite fechas futuras."
- **T-W5** "{empleado} recibió en este período un crédito educativo (IR-18) de {monto}.
  El archivo no tiene campo para él, y el IR-4 de la DGII mostrará más ISR."
- **T-W6** "Ya existe {documento} para este período; al cargar este archivo, la TSS lo
  reemplazará por completo."
- **T-W7** "No se incluyen pagos a personas sin contrato vigente: {lista}. El ISR
  retenido sobre ellos no llegará a la DGII por este archivo."
- **T-I1** "Línea modificada a mano por {usuario} el {fecha}."
- **P-E1** "La empresa está exceptuada de la participación en los beneficios ({motivo},
  desde el {fecha})."
- **P-E2** "Ningún tipo de contrato está marcado «Por tiempo indefinido (CT art. 223)».
  Márquelos en la configuración de tipos de contrato."
- **P-E3** "Indique la fuente del beneficio neto, por ejemplo la declaración IR-2."
- **P-E4** "Este cálculo está confirmado y no se puede cambiar. Para corregirlo, use
  «Crear corrección»."
- **P-W1** "La fecha de pago {fecha} pasa el plazo de 120 días después del cierre del
  ejercicio ({límite}), CT art. 224."
- **P-W2** "Por redondeo, lo repartido difiere del monto a repartir en {diferencia}."
- **P-I1** "El beneficio neto es cero o negativo: no hay participación que repartir."
- **L-E1** "{empleado} no tiene cédula, NSS ni pasaporte."
- **L-E2** "El salario de {empleado} debe ser mayor que cero."
- **L-W1** "El puesto {puesto} de {empleado} no tiene código de ocupación del Ministerio
  de Trabajo."
- **L-W2** "El horario {horario} no tiene ID de turno del portal del Ministerio."
- **L-W3** "El ID del establecimiento de {lugar} debe tener 4 dígitos."
- **L-W4** "El salario de {empleado} tiene centavos; el portal pide el salario sin
  puntos ni comas."
- **L-W5** "{empleado} tiene más de un período de vacaciones en el año; solo se lista el
  primero."

Decisions (question; options in order):

- **DT1** "¿Qué lista de códigos de tipo de ingreso usa la empresa en los archivos de la
  TSS?" — "Lista del instructivo de la TSS, versión 6.0 (0001 a 0008)"; "Lista de las
  plantillas Excel de la TSS (0001, 0006, 0009, 0010 y 0011)".
- **DT2** "Cuando el salario ISR es igual al salario de la Seguridad Social, ¿qué se
  escribe en el campo «Salario ISR»?" — "Ceros"; "El monto".
- **DT3** "¿Qué monto se reporta como saldo a favor del período?" — "El que la nómina
  aplicó en el período"; "El disponible al inicio del período".
- **DT4** "¿Cómo se reporta el salario de un trabajador que no cotiza a la Seguridad
  Social?" — "Salario de la Seguridad Social en cero"; "Salario de la Seguridad Social
  como para cualquier trabajador".
- **DT5** "¿Se incluyen en la autodeterminación los pagos a personas que ya no trabajan
  en la empresa?" — "Sí, con salario de la Seguridad Social en cero"; "No".
- **DP1** "Para quien trabajó todo el ejercicio y tiene un año o más de servicio, ¿qué
  salario diario fija el tope de la participación?" — "Salario mensual vigente al cierre
  entre 23.83"; "Salario ordinario del ejercicio entre 12 y entre 23.83".
- **DP2** "¿En qué fecha se cuenta la antigüedad para los 45 o 60 días?" — "Al cierre
  del ejercicio (o a la salida)"; "En la fecha de pago".
- **DP3** "¿Está la empresa exceptuada de la participación en los beneficios (CT art.
  226)?" — "No"; "Sí: empresa agrícola, agroindustrial, industrial, forestal o minera en
  sus tres primeros años"; "Sí: empresa agrícola con capital de hasta RD$1,000,000";
  "Sí: empresa de zona franca".
- **DP4** "¿A qué pagos se aplica la retención del 0.5 % del INFOTEP?" — "Solo a la
  participación en los beneficios"; "A la participación y a los incentivos y bonos".

Menus, buttons and labels: "Nómina › Presentaciones › Archivos TSS", "Participación en
los beneficios", "Formularios del Ministerio de Trabajo"; "Nómina › Informes › Registro
de nómina", "Acumulado anual por empleado", "Costo patronal por departamento",
"Plantilla de personal", "Verificación del ISR (IR-3)", "Verificación anual (IR-13)";
"Nómina › Configuración › Nóminas TSS"; "Ajustes de archivos TSS". Buttons: "Calcular",
"Comprobar", "Generar archivo", "Descargar", "Marcar como presentado", "Descartar",
"Crear corrección", "Confirmar", "Crear pagos". States: "Borrador", "Generado",
"Presentado", "Descartado"; runs "Borrador", "Calculado", "Confirmado", "Pagado".
Fields: "Clave de nómina", "Nómina TSS", "Nombres (TSS)", "Primer apellido (TSS)",
"Segundo apellido (TSS)", "Tipo de ingreso TSS", "Codificación", "Fin de línea", "Fecha
de presentación", "Referencia", "Corrige a", "La notificación de pago de la TSS del
período está pagada", "Por tiempo indefinido (CT art. 223)", "Beneficio neto antes del
ISR", "Fuente del beneficio", "Monto a repartir", "Fecha de pago", "Tope",
"Participación", "Retención INFOTEP 0.5 %", "Participación en los beneficios", "Pago de
participación RD", "ISR según IR-4 (DGII)", "Ingreso gravado según nómina", "Ingreso
gravado según archivo", "Cuadra", "Diferencia", "Sin archivo", "Crédito IR-18", "Sin
IR-4", "Clase para formularios DGT", "Código de ocupación (Ministerio de Trabajo)", "ID
de turno (OVI)", "ID del establecimiento (RNL)", "Discapacidad", "Tipos de ausencia de
vacaciones", "Ingreso", "Salida", "Modificación".

## Appendix E. Labour-form columns

In the order the Ministry's guide lists the data for bulk loading [S5 pp. 14–17], plus
the identity columns of Reg. 258-93 arts. 15 and 17 [S4] for the printable list.

### E.1 DGT-3

| Column                      | Content                                                                                      | Example (test 43)       |
| --------------------------- | -------------------------------------------------------------------------------------------- | ----------------------- |
| Tipo de novedad             | "Ingreso" (every row)                                                                        | Ingreso                 |
| Tipo de documento           | `C`, `N`, `P` (R87)                                                                          | C                       |
| Número de documento         | as R24                                                                                       | 99900000011             |
| Nombre                      | employee name                                                                                | Ana Ficticia Pérez      |
| Nacionalidad                | version `country_id`                                                                         | República Dominicana    |
| Sexo                        | `M`/`F`                                                                                      | F                       |
| Nivel educativo             | employee `certificate` label                                                                 | (as stored)             |
| Discapacidad                | employee field, "Ninguna" when empty                                                         | Ninguna                 |
| Salario                     | monthly wage of the version in force; whole pesos without separators when there are no cents | 60000                   |
| Fecha de ingreso            | service start (H3 R100), `DD/MM/AAAA`                                                        | 01/01/2025              |
| Ocupación                   | job's occupation code                                                                        | 999901                  |
| Descripción de la ocupación | job title                                                                                    | Vendedora               |
| Vacaciones desde / hasta    | first validated vacation time off of the year                                                | 05/07/2027 / 23/07/2027 |
| ID del turno                | schedule's shift ID                                                                          | 1                       |
| ID del establecimiento      | work location's establishment ID                                                             | 0001                    |

### E.2 DGT-4

Columns of E.1 plus **Tipo de cambio** ("Ingreso", "Modificación", "Salida"), **Fecha
del movimiento**, and for "Modificación" **Dato que cambia** ("Salario", "Ocupación y
cargo", "Turno", "Traslado"), **Valor anterior** and **Valor nuevo** (for "Traslado",
the destination establishment ID).

### E.3 DGT-5

Tipo de documento, Número de documento, Nombre, Nacionalidad, Sexo, Ocupación,
Descripción de la ocupación, Salario, **Desde** and **Hasta** (the days of the month the
worker was employed), ID del establecimiento.
