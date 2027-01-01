---
module:
  l10n_do_payroll_christmas, l10n_do_payroll_overtime, l10n_do_payroll_vacation,
  l10n_do_payroll_termination
status: ready
spec_session: 644a9bb7-26d8-47af-ac9b-d9db23cf2bd2
date: 2027-01-01
---

# Christmas salary, overtime, vacation and termination pay for Dominican payroll (survey H5 to H8)

## Purpose

Every Dominican employer pays, besides the monthly or fortnightly salary, four amounts
that the Labour Code fixes: the Christmas salary each December, extra pay for overtime,
night work, rest days and holidays, paid vacation every year, and a settlement when a
contract ends. Each one is computed from the same few things: the ordinary salary the
worker earned, a daily or hourly value of that salary, the length of service, and the
proportional part owed for an incomplete year. Errors in them end in labour court. These
four modules let the payroll officer compute them on top of `l10n_do_payroll`, from
dated figures, with every legal reading that the sources leave open chosen and recorded
by the business, and with the reason for a termination always chosen by a person.

Users: the **payroll administrator** (answers the legal decisions, enters salary
history), the **payroll officer** (runs the Christmas payroll, approves hours, pays
vacations, prepares settlements), the **accountant** (sees the entries) and the
employees.

### Terms and conventions

The terms of `specs/l10n_do_payroll.md` ("H3" below) apply: figure, decision, version,
pay run, TSS, ISR, SMN, size tier. In addition:

- **CT** is the Labour Code (Ley 16-92); **Reg.** is its regulation 258-93 as amended by
  Decreto 565-99; **CTrib** is the Tax Code (Ley 11-92); **Reg. 139-98** is the
  income-tax regulation. All are cited by article.
- **Ordinary salary**, **average daily wage**, **daily rate**, **hourly rate**,
  **service** and **proportional part** are defined once, in section A, and used with
  those meanings everywhere.
- **Regular payslip**: a monthly or fortnightly payslip of H3's structures. **Off-cycle
  payslip**: a payslip of the same employee paid between regular ones (vacation pay,
  Christmas salary, settlement, a complement). **Settlement**: the last payslip of a
  contract, with the termination amounts.
- **T** is the termination date: the last day of the contract, a day of service.
- Marks: **[official]** taken from a source in
  `specs/_sources/l10n_do_payroll_statutory_pay.md` (cited as S1, S2…); **[inferred]**
  our conclusion from official text, reasoning given; **(our design)** a choice no
  source prescribes.
- Money is in Dominican pesos. Every amount is rounded half up to the cent on its own
  line, as in H3 section F; daily and hourly values are kept unrounded and only the
  amount that uses them is rounded (survey Example F). People, companies, identity
  numbers and amounts in examples are made up.
- Every user-visible string is shown in Spanish: written in English in the source and
  shipped with a complete Spanish translation, as in H3 (R91). Appendix C gives the
  Spanish texts; codes (`DO_NAV`, `D11`…) are not translated.

### What these modules rest on

`l10n_do_payroll` (H3) is installed and its items I1 to I4 are built (checked in this
repository on 2027-01-01, S9): dated figures, the register of decisions, employee data
and the monthly structure. These parts of it are used by name:

| H3 piece (built)                                                                                                                                                              | Used for                                                           |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Figure lookup `base.time.parameter.l10n_do_get_figure(code, date, company, collector)` (R11, R104)                                                                            | minimum wages and the SMN for the Christmas cap; the 23.83 divisor |
| Decision lookup `l10n_do.payroll.decision.l10n_do_get_decision(code, date, company, collector)` and answers with adviser, user and moment (R19–R27)                           | decisions D11 to D26 of this spec                                  |
| Rule flags (R37), including `l10n_do_ordinary`, and the reserved codes `DO_NAV`, `DO_PREAV`, `DO_CES`, `DO_VAC`, `DO_HEX35`, `DO_HEX100`, `DO_NOCT`, `DO_FERIADO` (R38, R101) | what each new pay item counts for                                  |
| `hr.payslip.l10n_do_ordinary_salary(employee, date_from, date_to)` (R99)                                                                                                      | the start of the ordinary-salary helper of R1                      |
| `hr.version.l10n_do_daily_rate(day)`, `l10n_do_hourly_rate(day)`, `l10n_do_working_day_hours()`, `l10n_do_service_start()` (R100)                                             | daily and hourly rates, service                                    |
| Checks with severity, code and Spanish message (section I), figure snapshot (R18), decisions used (R22)                                                                       | every check of this spec; the audit trail of each payslip          |
| Schedule "Jornada RD 44 horas" and the 2026 public holidays (R4, R5)                                                                                                          | overtime, rest days, holidays, vacation days                       |

H3 items **not yet built** on 2027-01-01, which some steps here wait for (section
"Implementation steps"): I5 (part of a month: D1–D4 and the leave types), I6 (checks,
locks, refunds and corrected payslips), I7 (fortnightly pay and D10), I8 (accounting)
and I9 (access rights and payslip document).

### Modules

| Module                        | What it adds                                                                                              | Depends on                                              |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| `l10n_do_payroll_christmas`   | Christmas salary: December run, leavers, cap, tax limit, written statement for leavers                    | `l10n_do_payroll`                                       |
| `l10n_do_payroll_overtime`    | Weekly hours sheets from attendance or typed; overtime, night, rest-day and holiday pay; DGT-2 list       | `l10n_do_payroll`, `hr_attendance`                      |
| `l10n_do_payroll_vacation`    | Yearly entitlement on each anniversary, vacation pay before the leave, pending and schedule lists         | `l10n_do_payroll`                                       |
| `l10n_do_payroll_termination` | Termination record with the reason a person chooses, settlement, notice, severance, assistance, documents | `l10n_do_payroll_christmas`, `l10n_do_payroll_vacation` |

Section A is built into `l10n_do_payroll` itself (steps P1 and P2), because H10 (profit
sharing) needs the same definitions (our design; Q1). Each module is version
`19.0.1.0.0`, author "open-erp-suite contributors", `development_status` "Alpha" until
the professional review of Q2, with `readme/` and `tests/` as AGENTS.md rule 14 asks.
**Licence AGPL-3**: `l10n_do_payroll` is AGPL-3 (its `CLEANROOM.md`, issue #253), and a
module that depends on an AGPL-3 module is AGPL-3 (`standards/licences.md`).
`hr_attendance` is Community (LGPL-3). Names follow `standards/naming.md`: `l10n_do_`
prefix, no Enterprise app name; none exists in OCA [checked in the survey's OCA lists].

## Behaviour

### A. Shared definitions (in `l10n_do_payroll`)

- **R1. Ordinary salary.** The ordinary salary of an employee between two dates is the
  sum of the lines of rules flagged "ordinary salary = yes" (H3 R37) on that employee's
  confirmed Dominican payslips, regular and off-cycle, with refunds counted negative. It
  excludes overtime and profit sharing (CT art. 219), the Christmas salary itself, and
  every item of Appendix B flagged "no". Only pay for ordinary hours counts (CT art. 85
  last paragraph; Reg. art. 32 last paragraph) [official, S1]. A payslip whose period
  lies partly inside the dates counts in proportion to the calendar days of its period
  inside them (our design). The helper replaces H3's R99 helper and keeps its name and
  arguments, with an optional argument for the payslip being computed, whose own
  ordinary lines are added (our design).
- **R2. Salary history.** A payroll manager can enter, per employee and calendar month,
  an **ordinary salary earned before the suite was used**: month, amount, and a required
  source note (our design: a company that starts mid-year must be able to pay December
  and settlements). A month uses its history amount only if no confirmed Dominican
  payslip covers any day of it; if both exist, payslips win and warning S-W1 says so.
  Zero is a valid amount. When a computation needs the ordinary salary of a month inside
  the employee's service, before the month being paid, and that month has neither a
  confirmed payslip nor history, the computation stops with S-E1 naming every such month
  (our design: the ordinary salary is never assumed to be zero).
- **R3. Service.** Service runs from the service start (H3 R100: the first day of the
  unbroken run of the employee's versions) to T, both days included. It is expressed as
  completed years, then completed months, then days: Y is the largest number with
  start + Y years − 1 day ≤ T; months likewise from start + Y years; the rest are days
  (our design). A start on 29 February has its anniversaries on 28 February in other
  years (our design). Leave, sick leave, maternity leave, vacation and unpaid leave are
  service (CT art. 84: continuous service includes holidays, rest days, vacations and
  every suspension of art. 51 or agreed by the parties) [official, S1]. "Exactly N
  months" means T = start + N months − 1 day. Examples: 2021-01-04 to 2026-09-30 is 5
  years, 8 months and 27 days; 2026-01-01 to 2026-06-30 is exactly 6 months; 2024-03-01
  to 2026-09-30 is exactly 2 years and 7 months.
- **R4. Average daily wage** (for notice, severance, economic assistance and the
  late-payment days of CT art. 86). For a monthly or fortnightly salary: the ordinary
  salary (R1, R2) of the **window** ÷ the months worked in the window ÷ 23.83 (CT art.
  85; Reg. art. 14 e) [official, S1]. The window is the last year ending on T exactly
  (Reg. art. 14, paragraph): from T − 1 year + 1 day to T, or from the service start if
  later. Months worked = the sum, over the calendar months the window touches, of the
  days of the month inside both the window and the service ÷ the days of the month; how
  unpaid leave counts is decision **D22**. The divisor 23.83 is H3's figure
  `DO_DIVISOR_DIARIO`. The value is not rounded. Examples: Ana, T 2026-09-30, ordinary
  salary 720,000.00 over 12 months: 2,517.834662…; Rosa, raise in July: 738,000.00 ÷ 12
  ÷ 23.83 = 2,580.780529….
- **R5. Daily rate** (for vacation pay and its payout): the version's monthly wage in
  force on the reference day ÷ 23.83 (Reg. art. 32 d) [official, S1], with the reference
  day given by each use; an employee with other ordinary pay than the wage in the last
  12 months needs decision **D19**. H3's `l10n_do_daily_rate(day)` gives the wage part.
- **R6. Hourly rate** (for overtime, night, rest-day and holiday pay): the daily rate ÷
  the hours of the normal working day (Reg. art. 34 d) [official, S1], from H3's
  `l10n_do_hourly_rate(day)` on the day the hours were worked. On "Jornada RD 44 horas"
  the normal day is 8 hours: 47,660.00 ÷ 23.83 ÷ 8 = 250.00.
- **R7. Proportional parts.** Each proportional amount is defined once, here, and the
  modules use it:
  1. **Christmas salary**: the ordinary salary of the calendar year up to the end of the
     contract or of the year, ÷ 12 (CT art. 220; Reg. art. 37) [official, S1]; section B
     adds the cap and the December projection.
  2. **Vacation for an incomplete year of service**, CT art. 180 [official, S1]: more
     than 5 months → 6 days; more than 6 → 7; more than 7 → 8; more than 8 → 9; more
     than 9 → 10; more than 10 → 11; more than 11 → 12. "More than N months" means
     service of N months and at least one more day. When the scale applies is decision
     **D20**.
  3. **Severance for a fraction of a year** over 3 months (CT art. 80, last paragraphs):
     the amounts of art. 80 ordinals 1 and 2 (6 days, or 13 days over 6 months);
     fractions at exactly 3 or 6 months follow decision **D21**.
  4. **Economic assistance for a fraction of a year**: decision **D23**.
- **R8. Off-cycle payslips and the month's withholding.** An employee may have, in one
  calendar month, several Dominican payslips: regular ones (one monthly, or two
  fortnightly) and off-cycle ones. An off-cycle payslip has a **pay date**; it belongs
  to the month of that date (a settlement belongs to the month of T). For every payslip
  of a month, the TSS contributions, the dependants' charge and the ISR are computed as
  H3 section F would compute them for the **whole month so far**: all confirmed payslips
  of that employee and month plus this one, their bases summed; the payslip withholds
  that result minus what the month's confirmed payslips already withheld (our design,
  generalising H3 R57). H3's D10 still governs the first fortnight's own regular
  payslip; every other payslip uses the month so far. A settlement is always computed as
  the last payslip of its month. Sums over a month equal, line by line, a single monthly
  payslip with the same items (test A6).
- **R9. Salary paid in advance.** When an off-cycle payslip pays salary for days of a
  regular period (the salary earned before a vacation, R56), the regular payslip of that
  period pays its salary as usual and adds the line `DO_SAL_ADEL` "Salario pagado por
  adelantado" with the opposite amount, carrying the same flags as `DO_SAL` (our
  design).
- **R10. New decisions.** The modules ship decisions D11 to D26 of Appendix A through
  H3's mechanism (H3 R19–R27, R104): options in the order shown, each with its source or
  basis, none pre-selected, answered by a payroll manager with a start date and an
  adviser, the user and moment recorded, never applied silently. A payslip that needs an
  unanswered decision stops with H3's D-E4 naming all of them (H3 R13, R21). Each
  decision says when it is needed; a payslip that does not need it computes without an
  answer.
- **R11. Readings built in.** Where an official source is clear, the rule is built in
  and its figures stay editable (H3 section B). Table R11 lists each such reading that a
  professional might question, with its source, so that none is silent; Q2 asks for
  their review. A company that reads one differently changes the flag or the amount
  through the editable pay item (H3 R41) and records why in the item's note.

| Reading built in                                                                                                           | Source                                                                                                |
| -------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Notice, severance and economic assistance use the average of the last year, not the current month's salary                 | CT art. 85; Reg. art. 14 (Decreto 565-99 also lists omitted notice in art. 32; the law prevails, Q12) |
| The art. 86 late-payment days apply to notice and severance only, and use the average daily wage                           | CT arts. 86, 95 ordinal 3                                                                             |
| Notice indemnity = the notice days of art. 76 not given, × the average daily wage                                          | CT arts. 76, 79 [inferred: "insufficient" notice owes the missing part]                               |
| Proportional Christmas salary and unused vacation are owed whatever the reason of termination                              | CT arts. 182, 184, 220                                                                                |
| Notice and severance are ISR-exempt up to the legal amounts; an agreed extra is taxable                                    | CT art. 86; CTrib art. 299 k ("conforme a lo establecido en el Código de Trabajo")                    |
| Economic assistance and the late-payment days are ISR-taxable and outside the TSS salary                                   | CTrib art. 299 k and the TSS field list name only notice, severance, Christmas salary and travel      |
| Vacation days are paid only by the vacation pay; the regular payslip removes them from paid time like any leave (D1)       | CT arts. 177 ("con disfrute de salario"), 181 (the vacation salary is paid the day before)            |
| The salary earned up to the day before the vacation is paid with the vacation pay                                          | CT art. 181 ("junto con los salarios que a esta fecha hubiera ganado")                                |
| Absences, sick leave and unpaid leave do not reduce vacation days or move anniversaries                                    | CT arts. 84, 185                                                                                      |
| Each surcharge (overtime, night) is computed on the normal hourly value and they add up                                    | CT arts. 203, 204 ("sobre el valor de la hora normal")                                                |
| Night surcharge on scheduled hours is ordinary salary (in the TSS and INFOTEP bases); on overtime hours it is overtime pay | CT art. 85; Reg. art. 32 last paragraph [inferred]; Q4                                                |

- **R12. Pay items.** The new pay items, with their flags (H3 R37), accounts and
  sources, are those of Appendix B. H3's structures accept them as inputs (H3 R101).
- **R13. Rounding and display.** Days are shown with up to two decimals, hours with two
  decimals, daily and hourly values with six decimals on the payslip's detail (our
  design: so that a person can check each amount by hand); amounts to the cent.

### B. Christmas salary (`l10n_do_payroll_christmas`)

- **R20.** The module ships the structure **"Salario de Navidad RD"**, the pay items
  `DO_NAV` "Salario de Navidad" and `DO_NAV_EXTRA` "Salario de Navidad adicional" of
  Appendix B, and decisions D11, D12 and D13. A Christmas payslip belongs to a year; its
  pay date is chosen by the officer.
- **R21. Amount** (CT art. 219; Reg. art. 37) [official, S1]. `DO_NAV` = the smaller of
  (a) the ordinary salary of the calendar year (R1, R2, with R22's projection) ÷ 12 and
  (b) the cap of R23. Overtime and profit sharing are excluded by R1.
- **R22. December projection.** On a Christmas payslip, each month of the year from the
  month of its pay date onwards that has no confirmed regular payslip is counted at the
  monthly wage of the version in force in it, in proportion to the calendar days of the
  month inside the employment (our design: art. 220 requires payment by 20 December,
  before December's salary is earned). Months before the pay date's month follow R2
  (S-E1 if missing). The payslip shows each projected month as information N-I2.
- **R23. Cap.** The cap is 5 × the minimum wage that decision **D11** designates, looked
  up on the first day of the payslip's month (H3 R10) [official: CT art. 219 fixes
  "cinco salarios mínimos"; which one is D11]. D11 is needed only when the year's
  ordinary salary ÷ 12 is higher than the smallest of the three caps D11 could give;
  below that every option gives the same amount (test B3). The payslip shows the cap and
  the option used (N-I1).
- **R24. Above the legal amount.** A company may pay more than the legal amount (CT art.
  219 first paragraph; Reg. art. 36: by agreement) [official, S1]. The officer types it
  as `DO_NAV_EXTRA` on the payslip, or fills it for a whole run with the run option
  **"Pagar la doceava parte sin tope"**, which sets `DO_NAV_EXTRA` = (ordinary salary
  ÷ 12) − `DO_NAV` for each employee whose cap applied (our design). The extra is never
  added without one of these two actions.
- **R25. Tax limit.** `DO_NAV` is exempt from ISR and outside the TSS and INFOTEP bases
  (CT art. 222; TSS field list: "ingresos exentos del ISR") [official, S1, S4]. When the
  Christmas amount paid for the year (`DO_NAV` + `DO_NAV_EXTRA`, over all the year's
  Christmas payslips) is higher than the year's ordinary salary ÷ 12 (the limit of Reg.
  139-98 art. 48), decision **D12** decides the excess: `exento` leaves it exempt;
  `exento_hasta_doceava` makes the part above the limit taxable, irregular (H3 D6)
  "other pay", reported outside the exempt field. The payslip shows the exempt and
  taxable parts (N-I3). ISR on a taxable part is withheld by R8.
- **R26. December run.** The menu **Nómina › Navidad › Nómina de Navidad** creates a run
  for a year and a pay date. It adds every employee of the company with ordinary salary
  in that year (R1, R2, R22) who has no confirmed Christmas payslip for the year, and,
  when D13 is `en_diciembre`, every employee who left in that year without one (our
  design). The run shows, per employee, the year's ordinary salary, the projected
  months, ÷ 12, the cap and the amount.
- **R27. Leavers.** Decision **D13** says when a leaver's Christmas salary is paid:
  `con_liquidacion`, on the settlement (section E); `en_diciembre`, in the December run
  of that year. In both cases, at termination the module prints the **"Constancia de
  salario de Navidad"**, a written statement of the amount owed, computed as R21 up to T
  without projection (CT art. 221) [official, S1].
- **R28. Deadline.** A Christmas payslip whose pay date is after 20 December of its year
  gets warning N-W1 (CT art. 220) [official, S1]; it can still be confirmed.
- **R29. One per year.** A second confirmed, non-refunded Christmas payslip for the same
  employee and year is refused with N-E1, except a complement of R30 (our design). H3's
  duplicate check (R73) does not compare Christmas payslips with regular ones.
- **R30. Complement.** After December's regular payslip is confirmed, the module
  recomputes each Christmas salary of the year without projection. A difference of at
  least 0.01 is listed under **Nómina › Navidad › Diferencias** with warning N-W2. A
  positive difference can be paid with **"Crear complemento"**, an off-cycle Christmas
  payslip of the difference marked as complement. A negative difference is shown and
  never deducted (our design: CT art. 201 limits deductions from salary; Q6).
- **R31. Accounting.** `DO_NAV` and `DO_NAV_EXTRA` debit 61010200 "Regalía Pascual"; net
  pay credits 21010600 with the employee as partner (H3 R83, R103; Appendix B).

### C. Overtime, night, rest-day and holiday work (`l10n_do_payroll_overtime`)

- **R39. Figures and the shift setting** (issue #347). The numbers of the law that this
  section uses are dated figures of H3 (H3 section B: each version with a start date, a
  value and its source, looked up by H3's figure lookup, editable by a payroll manager),
  so that a change in the law is a new version of a figure and not a new program.
  Shipped with a version from 2025-01-01, as H3's other legal constants:

  | Code                        | Name (es)                                             | Value | Source                 | Read on                       |
  | --------------------------- | ----------------------------------------------------- | ----- | ---------------------- | ----------------------------- |
  | `DO_HEX_RECARGO`            | Aumento por horas extraordinarias (%)                 | 35    | CT art. 203, ordinal 1 | the day the hours were worked |
  | `DO_HEX_RECARGO_ALTO`       | Aumento por horas extraordinarias sobre el umbral (%) | 100   | CT art. 203, ordinal 2 | the day the hours were worked |
  | `DO_HEX_UMBRAL_ALTO`        | Horas semanales desde las que rige el aumento mayor   | 68    | CT art. 203, ordinal 2 | the week's Monday             |
  | `DO_NOCT_RECARGO`           | Aumento por trabajo nocturno (%)                      | 15    | CT art. 204            | the day the hours were worked |
  | `DO_NOCHE_INICIO`           | Inicio del período nocturno (hora del día)            | 21    | CT art. 149            | the week's Monday             |
  | `DO_NOCHE_FIN`              | Fin del período nocturno (hora del día)               | 7     | CT art. 149            | the week's Monday             |
  | `DO_NOCT_JORNADA_HORAS`     | Horas nocturnas que hacen nocturna una jornada (D15)  | 3     | CT art. 149            | the week's Monday             |
  | `DO_DESCANSO_SEMANAL_HORAS` | Duración del descanso semanal (horas)                 | 36    | CT arts. 163, 164      | the week's Monday             |
  | `DO_HEX_TOPE_TRIMESTRE`     | Tope de horas extraordinarias por trimestre           | 80    | CT art. 155            | the last day counted (R48)    |

  A missing figure stops the payslip that needs it with H3's message (H3 R11, R13). A
  sheet whose week lacks one shows the message and classifies nothing until a payroll
  manager adds it; it cannot be approved. The 3 night hours of `DO_NOCT_JORNADA_HORAS`
  are the number of D15's option `por_jornada` (CT art. 149), made a figure with the
  others (our design). **Not a legal number**: the gap under which two intervals of one
  day are one shift (R44) is a company setting, "Pausa máxima dentro de una jornada
  (horas)", 2 hours unless changed, on the payroll settings page; the page says that it
  is the company's rule and not a figure of the law (our design).

- **R40. Hours sheet.** Per employee and week, a **hoja de horas** lists each day's
  worked intervals (start and end in the company's time zone), taken from the employee's
  closed Community attendances (`hr.attendance` with check-out) or typed by the officer,
  and the classification of R41–R46. The week runs Monday 00:00 to Sunday 24:00 (our
  design). States: `borrador`, `aprobada` (by a payroll officer), `pagada` (its hours
  are on confirmed payslips). Regenerating a draft sheet from attendance replaces its
  lines; an approved sheet changes only by going back to draft, which a payroll officer
  can do while no confirmed payslip used it (our design). The module does not read
  Community's overtime rules or overtime lines: their rules cannot express the Dominican
  weekly tiers, night period and holiday rules (S8) (our design). **Time zone** (issue
  #347): the web client shows date and time columns in the browser's time zone, so each
  interval also shows its start and end as text in the company's time zone
  (`dd/mm/aaaa hh:mm`), and the sheet names that zone. When the browser's zone gives the
  week another offset from UTC than the company's, the sheet says so above the
  intervals, and says that the text columns are the ones the classification uses (our
  design).
- **R41. Kinds of time.** Each worked interval is split into:
  1. **holiday time**: on a date that is a public holiday of the employee's schedule (H3
     R5) (CT arts. 165, 205) [official, S1];
  2. **weekly-rest time**: inside the `DO_DESCANSO_SEMANAL_HORAS` hours (36) that start
     when the week's last scheduled attendance ends (Saturday 12:00 on "Jornada RD 44
     horas") (CT arts. 163, 164: 36 uninterrupted hours, from Saturday noon unless
     agreed) [official, S1]; a holiday inside the rest is weekly-rest time (CT art. 165:
     holidays on the rest day are not extra rest) [inferred];
  3. **working-week time**: everything else.

  Holiday and weekly-rest time do not count in the week's total for overtime (CT art.
  156 names them apart from hours over the normal day) (our design; Q8).

- **R42. Overtime hours** (CT arts. 147, 203) [official, S1]. W = working-week time of
  the week − the schedule's hours of that week (44 on the shipped schedule, fewer for a
  shorter schedule or when holidays fall on scheduled days), at least 0. D = the sum
  over the days of (working-week time of the day − scheduled hours of the day), each at
  least 0. Decision **D14** decides: `semanal` counts W hours; `diaria_y_semanal` counts
  max(D, W). D14 is needed only when D > W in a week. Which hours are overtime: first
  each day's hours beyond that day's schedule (the latest hours of the day), taking the
  latest of them in the week when fewer are counted; then, if more are counted, the
  latest remaining working-week hours of the week (our design).
- **R43. Tiers** (CT art. 203) [official, S1]. Of the week's overtime hours, as many as
  the working-week time exceeds `DO_HEX_UMBRAL_ALTO` (68 hours) are `DO_HEX100`, taken
  as the latest overtime hours of the week; the others are `DO_HEX35` (our design for
  which hours). Amounts: hours × hourly rate (R6) × (1 + `DO_HEX_RECARGO` ÷ 100) for
  `DO_HEX35` and × (1 + `DO_HEX_RECARGO_ALTO` ÷ 100) for `DO_HEX100`, that is × 1.35 and
  × 2.00 with the shipped figures. Example D of the survey: 50 hours in a week → 6 ×
  250.00 × 1.35 = 2,025.00; 72 hours → 24 × 337.50 + 4 × 500.00 = 10,100.00. The item
  codes keep their names when the figures change.
- **R44. Night work** (CT arts. 149, 204) [official, S1]. Night time runs from
  `DO_NOCHE_INICIO` to `DO_NOCHE_FIN` (21:00 to 07:00). Decision **D15** decides which
  hours get the surcharge: `por_hora` (every hour worked in night time) or `por_jornada`
  (a shift with `DO_NOCT_JORNADA_HORAS` (3) or more night hours is a night shift and all
  its hours get it; a shift with fewer gets none). A shift is one attendance interval,
  or intervals of the same day separated by less than the company's shift gap of R39 (2
  hours; our design, not a legal number). D15 is needed only when a week has a shift for
  which the options give different hours. Night surcharge = hours × hourly rate ×
  `DO_NOCT_RECARGO` ÷ 100 (0.15), on hours that are not overtime as `DO_NOCT` and on
  overtime hours as `DO_NOCT_HEX` (R11). Whether the surcharge is also paid on holiday
  hours (R45) and on weekly-rest hours paid by the worker's choice (R46) is decision
  **D26** (issue #347): `con_aumento` pays it on them as on any other hour;
  `sin_aumento` pays none on them. D26 is needed only when a week has holiday hours, or
  weekly-rest hours not compensated by rest, that get the surcharge by D15; with
  `sin_aumento` they get none.
- **R45. Holiday work** (CT arts. 165, 205) [official, S1]. Holiday hours are
  `DO_FERIADO`. Decision **D16** decides the amount: `doble`, hours × hourly rate × 2
  (the monthly salary already pays the holiday as paid rest; the work adds the day's pay
  plus 100 %); `recargo`, hours × hourly rate × 1 (the 100 % increase only). Needed when
  a sheet has holiday hours.
- **R46. Weekly-rest work** (CT art. 164) [official, S1]. For each day with weekly-rest
  time, the officer records the **worker's choice**: `pago` or `descanso_compensatorio`
  (equal rest in the following week). There is no default, and a sheet with a missing
  choice cannot be approved (H-E2). With `pago`, the hours are `DO_DESCANSO` and
  decision **D17** gives the amount with the same options as D16; with
  `descanso_compensatorio` nothing is paid and the payslip shows information H-I1.
- **R47. To the payslip.** A regular payslip and a settlement read the approved sheets'
  lines whose days fall in their period: hours per pay item and, when the hourly rate or
  a figure of R39 changed in the period, one line per rate (a raise applies to the hours
  of the days on or after the new version's start). A week that crosses two periods
  gives each period the hours of its own days (our design). Any other off-cycle payslip
  (R8: vacation pay, Christmas salary, complement) never reads the sheets: it pays no
  sheet hours, links no interval, and gives none of the warnings H-W1, H-W3 and H-W4;
  hours typed on it as inputs of the same codes are paid as typed (issue #347). Typed
  inputs of the same codes replace the sheet for that payslip, with warning H-W2 (our
  design). A draft sheet with days in the period gives warning H-W3 and is not used. The
  pay items are ISR-taxable, irregular (H3 D6) and outside the TSS and INFOTEP bases,
  except `DO_NOCT` (R11; Appendix B) [official: TSS field list puts overtime in "other
  pay", S4].
- **R48. Limits and DGT-2.** When an employee's overtime hours (`DO_HEX35` +
  `DO_HEX100`) in a calendar quarter exceed `DO_HEX_TOPE_TRIMESTRE` (80), the sheet and
  the payslip get warning H-W1 (CT art. 155) [official, S1]; nothing is blocked (art.
  153 allows exceptional extensions). The figure is read on the last day counted: the
  sheet's Sunday, or the payslip's last day. **Nómina › Informes › Horas extraordinarias
  (DGT-2)** lists, for a month, each employee with cédula, position and overtime hours
  per day and kind, as a printable report and a spreadsheet (our design: the ministry
  publishes no layout, survey §3.3).
- **R49. Attendance corrected after payment** (issue #347). When an attendance is
  created, changed or deleted and its time falls in the week of a sheet that a confirmed
  payslip used, the sheet is left as paid, and the module records the change: the
  employee, the day, the interval and its hours in the sheet before, and the interval
  and hours of the attendance after (cut at the week's limits; none when deleted or
  without check-out), with the user and moment. The sheet lists these changes and shows
  warning H-W4 for each. The employee's next regular payslip or settlement computed
  after the change shows the same warning H-W4, and so does every one computed until a
  payslip that shows it is confirmed. Nothing is paid or deducted by itself: the payroll
  officer decides whether an adjustment is due and types it as an input (our design).

### D. Vacation (`l10n_do_payroll_vacation`)

- **R50. Leave type.** The module ships the leave type **"Vacaciones"** with TSS change
  code `VC` (H3 R64, R102), counted in days, allocations required.
- **R51. Entitlement** (CT arts. 177, 178) [official, S1]. On each anniversary of the
  service start (R3), a daily scheduled job creates an approved allocation of
  "Vacaciones" for the service year just completed: **14 days** at anniversaries 1 to 4,
  **18 days** from anniversary 5. The allocation records the service year and the rule
  applied; it has no expiry (CT art. 182: unused vacation cannot be replaced by money
  while the contract lasts) [official]. The job takes a date, so that tests and late
  runs create the same allocations (our design). Absences and unpaid leave change
  nothing (R11).
- **R52. Opening balance.** A payroll manager can create one allocation per employee
  marked **"Saldo inicial"**, with a required note, for days acquired before the suite
  was used (our design).
- **R53. Counting days.** Vacation is counted in working days (CT art. 177: "días
  laborables"). Sundays and public holidays are never vacation days. Decision **D18**
  says how a Saturday half-day of the schedule counts: `medio_dia` (0.5, as Community
  counts a half-day attendance and as the 23.83 divisor assumes 5.5 days a week,
  [inferred]) or `dia_completo` (1). The duration of a "Vacaciones" leave follows the
  answer; D18 is needed when a vacation leave includes a Saturday of a schedule whose
  Saturday is shorter than the other days.
- **R54. Vacation pay** (CT arts. 177, 181; Reg. art. 32 d) [official, S1]. `DO_VAC` =
  vacation days × daily rate (R5), the reference day being the day before the vacation
  starts. 14 days at 60,000.00 = 35,249.69; 18 days = 45,321.02 (survey Example F). A
  raise before the vacation is used; a raise during it is not (our design).
- **R55. When it is paid.** The officer pays an approved vacation with **"Pagar
  vacaciones"** on the leave: either on an **off-cycle payslip "Pago de vacaciones"**
  whose pay date is on or before the day before the vacation starts, or added to a
  regular payslip whose period ends before the vacation starts. Paying later adds
  warning V-W1 (CT art. 181) [official, S1]; paying earlier is allowed (our design).
  Each leave is paid once; a second payment is refused.
- **R56. Salary earned before the vacation.** The off-cycle "Pago de vacaciones" also
  pays the salary of the current regular period from its start to the day before the
  vacation, prorated with D1 (H3 R61), unless that salary was already paid (CT art. 181)
  [official, S1]. The regular payslip of that period then adds `DO_SAL_ADEL` (R9).
- **R57. Vacation time in the regular payslips.** The days of an approved "Vacaciones"
  leave are removed from the paid time of the regular payslips they fall in, with D1, as
  any leave (H3 R63), because the vacation pay already paid them (R11). A vacation that
  crosses two periods is removed from each period for its own days (test D4).
- **R58. Variable ordinary pay.** When the employee had, in the 12 months before the
  reference day, ordinary pay other than the wage (commissions, H3 `DO_COM`), decision
  **D19** gives the daily rate: `salario_fijo` (the version's wage ÷ 23.83, Reg. art. 32
  d read as the agreed monthly salary); `ultimo_mes` (the ordinary salary of the last
  full calendar month before the vacation ÷ 23.83, Reg. art. 32 d "devengados en el
  mes"); `promedio_12_meses` (the ordinary salary of the 12 full months before ÷ 12 ÷
  23.83, by analogy with CT art. 183 and Reg. art. 14).
- **R59. TSS and tax.** `DO_VAC` keeps H3's flags: TSS base as decision D7 says,
  ISR-taxable, regular, ordinary salary.
- **R60. Checks.** (a) A vacation acquired more than 6 months ago and not fully taken is
  listed under **Nómina › Vacaciones › Vacaciones pendientes** with warning V-W2 (CT
  art. 188) [official, S1]. (b) A first vacation leave of a service year shorter than 7
  calendar days gives warning V-W3 (art. 177: at least one week at a time) [official].
  (c) A vacation leave of an employee under 18 that does not take all the remaining days
  of that service year gives warning V-W4 (art. 177: no splitting for minors)
  [official]. Warnings never block (our design).
- **R61. Schedule.** **Nómina › Vacaciones › Plan anual de vacaciones** lists, for a
  year, each employee's name, cédula, position and planned vacation periods (the
  contents of Reg. art. 30) [official, S1], printable and as a spreadsheet, for the
  posting and filing of CT arts. 186–187 (our design: the filing itself is done by the
  user).
- **R62. Payout at termination.** `DO_VAC_NOD` "Compensación por vacaciones no
  disfrutadas" (CT arts. 182, 184) [official] = (the remaining days of all "Vacaciones"
  allocations + the proportional days of R7.2 for the service year in progress, as D20
  allows) × the daily rate (R5) on T. It is computed by section E. Its flags are those
  of `DO_VAC`, except that it is not ordinary salary (our design: it pays no hours in
  the window; Q5).

### E. Termination and settlement (`l10n_do_payroll_termination`)

- **R70. Termination record.** **Nómina › Terminaciones** holds one record per contract
  end: employee, **motivo** (reason), date the decision was communicated, T, notice days
  given (computed: T − communication date, at least 0), the date the Ministry of Labour
  was informed, a reference for the supporting document (letter, judgment, approval),
  attachments, and, where a reason needs them, the extra fields of R72. States:
  `borrador`, `confirmada`, `liquidada` (settlement confirmed), `pagada` (its net pay
  reconciled).
- **R71. Only a person chooses the reason.** The reason is a required field with **no
  default and no suggestion**: the list shows every reason in the order of the Labour
  Code, each with what it pays (table R72), and nothing (attachments, other fields,
  imports, scheduled jobs, other modules) sets or changes it. It is chosen in the form
  by a payroll officer or manager; the record keeps who chose it and when, and each
  change while in draft is logged in the chatter. After confirmation it cannot change; a
  different reason needs the settlement refunded (H3 R79) and a new record (our design).
  The module never infers fault, cause or justification.
- **R72. What each reason pays.** "Base" means: the salary owed up to T (D1 for part of
  a period), the proportional Christmas salary (R7.1, paid as D13 says) and the vacation
  payout (R62); it is owed whatever the reason (R11). A **tick** means computed by the
  module; "typed" means the officer enters the amount with a reference.

| Reason (code, name in the UI)                                                             | Notice `DO_PREAV`               | Severance `DO_CES` | Assistance `DO_ASIST` | Other                                                                                                                 | Sources                       |
| ----------------------------------------------------------------------------------------- | ------------------------------- | ------------------ | --------------------- | --------------------------------------------------------------------------------------------------------------------- | ----------------------------- |
| `desahucio_empleador` "Desahucio ejercido por el empleador"                               | ✓ for the notice days not given | ✓                  | —                     | base                                                                                                                  | CT arts. 75–81, 85, 86        |
| `desahucio_trabajador` "Desahucio ejercido por el trabajador (renuncia)"                  | —                               | —                  | —                     | base; notice not given by the worker: D25                                                                             | CT arts. 75–79                |
| `despido` "Despido (art. 88)"                                                             | —                               | —                  | —                     | base; warning if not communicated within 48 hours (T-W1)                                                              | CT arts. 87–93                |
| `despido_injustificado` "Despido declarado injustificado"                                 | ✓ all the notice days           | ✓                  | —                     | base; art. 95 ordinal 3 salaries typed, at most 6 months (the cap is shown); judgment or agreement reference required | CT art. 95                    |
| `dimision` "Dimisión"                                                                     | —                               | —                  | —                     | base                                                                                                                  | CT arts. 96–100               |
| `dimision_justificada` "Dimisión declarada justificada"                                   | ✓ all the notice days           | ✓                  | —                     | as `despido_injustificado`                                                                                            | CT art. 101                   |
| `mutuo_consentimiento` "Mutuo consentimiento"                                             | —                               | —                  | —                     | base; agreed amounts typed as `DO_TERM_EXTRA`                                                                         | CT arts. 68, 71               |
| `fin_contrato` "Fin del contrato por tiempo o por obra"                                   | —                               | —                  | —                     | base                                                                                                                  | CT arts. 72, 73               |
| `art82` "Terminación del art. 82" with the ordinal (1 to 5) chosen                        | —                               | —                  | ✓                     | base; ordinal 2: payee (R77); ordinal 5: approval reference required (T-E4)                                           | CT art. 82; Reg. art. 12      |
| `fuerza_mayor` "Caso fortuito o fuerza mayor"                                             | —                               | —                  | —                     | base; an insurance-funded indemnity is typed, at most the severance amount (shown)                                    | CT art. 74                    |
| `jubilacion` "Jubilación o retiro", with "¿Pensión del régimen contributivo?" (yes or no) | —                               | —                  | —                     | base; with "yes", information T-I2 (Ley 87-01 art. 58 frees the employer); with "no", art. 83 amounts typed           | CT art. 83; Ley 87-01 art. 58 |

- **R73. Notice** (CT arts. 76, 79, 85) [official, S1]. Required notice days by service
  on T: from 3 to 6 months → 7; over 6 months and up to 1 year → 14; over 1 year → 28;
  under 3 months → 0. `DO_PREAV` = (required days − notice days given, at least 0) ×
  average daily wage (R4). Service of exactly 12 months falls in both the 14 and the
  28-day ranges: decision D21.
- **R74. Severance** (CT art. 80) [official, S1]. Under 3 months → 0; from 3 to 6 months
  → 6 days; from 6 months to 1 year → 13 days; from 1 to 5 years → 21 days per completed
  year; 5 years or more → 23 days per completed year; plus, from 1 year, the fraction of
  R7.3 for the months and days beyond the completed years. `DO_CES` = days × average
  daily wage (R4). At exactly 6 months, 1 year or 5 years, and for fractions of exactly
  3 or 6 months, the ranges overlap: decision **D21** decides. Service before 29 May
  1992 (the Code's date) counts at 15 days a year (art. 80 last paragraph): decision
  **D24** decides how.
- **R75. Economic assistance** (CT art. 82) [official, S1]. From 3 to 6 months → 5 days;
  from 6 months to 1 year → 10 days; from 1 year, 15 days per completed year. Fractions
  beyond completed years: decision **D23**; exact limits: D21. `DO_ASIST` = days ×
  average daily wage.
- **R76. Late payment** (CT art. 86) [official, S1]. The settlement shows the deadline
  T + 10 days. If the planned pay date is later, the settlement adds `DO_ATRASO` = (pay
  date − deadline) in days × average daily wage, and warning T-W2. If the net pay is
  reconciled after the date used, the record lists the further days and offers **"Crear
  complemento por atraso"**: an off-cycle payslip of those days, dated the payment date
  (our design). Only notice and severance carry this (R11); with neither, nothing is
  added.
- **R77. Payee.** For `art82` ordinal 2 (the worker's death), the net pay goes to the
  person(s) designated before the Ministry or a notary (CT art. 82 ordinal 2; Reg. art.
  12), entered with their identity document and share; the net-pay move lines use their
  partners in those shares (our design). Without a designated person, T-E5 stops the
  confirmation until the payees (spouse and minor children, or others in the order of
  art. 82) are entered by the officer.
- **R78. Worker's notice not given** (reason `desahucio_trabajador`; CT art. 79)
  [official, S1]. The amount the worker owes = (required notice days − days given) ×
  average daily wage, shown as information T-I1. Decision **D25**: `no_descontar` shows
  it only; `descontar` deducts it as `DO_PREAV_TRAB`, at most the net pay without the
  Christmas salary (CT art. 222: the Christmas salary cannot be encumbered or assigned)
  [inferred], and shows what is left.
- **R79. Checks before confirming.** (a) `desahucio_empleador` communicated on a day
  inside an approved vacation of the employee → error T-E2 (CT art. 75 ordinal 3); (b)
  inside a sick or maternity leave → error T-E3 (CT art. 75 ordinal 2) [official, S1];
  (c) `despido`, `desahucio_empleador` or `dimision` with the Ministry date empty or
  more than 2 days after the communication → warning T-W1 (CT arts. 77, 91, 93, 100);
  (d) `art82` ordinal 5 without the approval reference → error T-E4; (e) a reason with a
  ✓ that needs an answered decision stops as R10 says.
- **R80. The settlement payslip.** Confirming the record creates a draft settlement
  payslip of the structure **"Liquidación RD"** from the start of the employee's current
  regular period to T, with the lines of R72 in this order: salary (D1), other inputs of
  the period (commissions, overtime from approved sheets), notice, severance,
  assistance, Christmas salary (if D13 = `con_liquidacion`), vacation payout, late days,
  typed amounts, then H3's deductions and employer contributions computed as the last
  payslip of the month (R8). It replaces the regular payslip of that period; a regular
  payslip of the same period, not confirmed, is refused (T-E6). The average daily wage
  uses the ordinary lines of this payslip except the termination items (R1).
- **R81. The settlement document.** The PDF **"Liquidación de prestaciones laborales"**
  shows the employee, T, the reason chosen and who chose it, service in years, months
  and days, the window and its ordinary salary, months worked, the average daily wage
  and the daily rate with six decimals, and each line with its days, value, amount and
  article; then deductions and net pay, and blank signature lines (our design). It also
  prints, on request: the **"Certificado de trabajo"** with only the entry date, exit
  date, kind of work and salary (CT art. 70: "únicamente") [official, S1], and the
  Christmas statement of R27.
- **R82. For TSS and H4.** Confirming the settlement ends the employee's version on T
  (if open) and records a TSS change **`SA`** (exit) with date T for H4 (survey §3.1)
  [official: TSS change codes]. The exempt amounts go to H3's stored exempt income by
  TSS code: `DO_NAV` code 01, `DO_PREAV` and `DO_CES` code 02 (H3 R98).
- **R83. Accounting.** Appendix B: notice and severance debit 61011100 "Prestaciones
  Laborales (Preaviso y Cesantía)"; assistance and late days 61010700 "Indemnizaciones";
  agreed extras 61010800; the vacation payout 61010400 as `DO_VAC`; net pay to 21010600
  with the employee or payees as partner.

### F. Access, language and tests

- **R90.** Access follows H3 section L: payroll officers compute and confirm Christmas
  payslips, approve hours sheets, pay vacations and confirm termination records and
  settlements; only payroll managers answer decisions, enter salary history and opening
  vacation balances, refund, and set "Pagar la doceava parte sin tope" as a company
  default (our design). Ordinary HR users and accountants see none of these records.
  Attendance users keep Community's access to attendance; they see no hours-sheet
  amounts (our design).
- **R91.** Every user-visible string is written in English in the source and shipped
  with a complete Spanish (`es`) translation; Appendix C gives the Spanish texts the
  translation uses (H3 R105).
- **R92.** Tests use the fixtures of "Acceptance tests", run without network access,
  cite the requirement they cover, and compare money to the cent.

## Data

In our own terms (the implementation chooses model names under each module's prefix):

- **Salary history** (`l10n_do_payroll`): employee, company, month, amount, source note,
  user and moment (R2).
- **Termination-related stored values on payslips** (`l10n_do_payroll`): kind (regular,
  vacation, Christmas, settlement, complement), pay date, month of withholding (R8).
- **Christmas payslip** fields: year, complement flag and the payslip it complements; on
  the run: year, pay date, "Pagar la doceava parte sin tope" (R20–R30).
- **Hours sheet**: employee, week start, state, approver and moment; **lines**: date,
  start, end, source (attendance or typed), kind of time (R41), overtime hours by tier,
  night hours, holiday hours, rest hours, worker's choice for rest (R46), hourly rate,
  version, payslip that used it (R40–R47). **Changes after payment**: sheet, employee,
  attendance, day, interval and hours before, interval and hours after, the confirmed
  payslip that had used the sheet, the payslip that reported the change, user and moment
  (R49). **Company setting**: the gap that joins intervals into one shift (R39, R44).
- **Vacation**: on allocations of "Vacaciones": service year, rule (14, 18, opening
  balance), note; on leaves: paid flag, payslip that paid it, pay date (R50–R62).
- **Termination record**: employee, reason and its ordinal or pension answer, who chose
  it and when, communication date, T, notice days given, Ministry date, document
  reference, judgment or approval reference, payees with share, settlement payslip,
  late-payment complement, state (R70–R82).
- **TSS exit change**: employee, code `SA`, date, termination record (R82).
- **Decisions D11–D26**: records of H3's decision model, shipped by the module that owns
  each (Appendix A).

## Acceptance tests

### Fixtures

H3's fixtures apply ("Prueba Nómina SRL", medium company, figures of H3 Appendix A, SRL
1.10 %, schedule "Jornada RD 44 horas" with the 2026 holidays, users), with these
additions. Unless a test says otherwise, the decisions the test needs are answered from
2025-01-01 by the payroll manager with adviser "Contadora de prueba": D1 `horas`, D2
`ninguno`, D6 `anualizar_todo`, D7 `si`, D13 `con_liquidacion`, D18 `medio_dia`, D20
`escala_180_siempre`, D21 `mayor`, D22 `meses_calendario`, D23 `fraccion_por_analogia`;
every other decision is unanswered. "History" means salary-history entries (R2) of the
stated amount for each stated month. All employees are monthly on "Nómina mensual RD"
unless stated.

| Employee (fictional)  | Cédula        | Versions and wage                                                                          | Used in |
| --------------------- | ------------- | ------------------------------------------------------------------------------------------ | ------- |
| Ana Ficticia Pérez    | `99900000011` | H3's version from 2025-01-01, 60,000.00; plus one from 2021-01-04 to 2024-12-31, 60,000.00 | B, D, E |
| Bruno Inventado Gómez | `99900000029` | H3's, 300,000.00                                                                           | B       |
| Eva Turnos Rosario    | `99900000078` | from 2025-01-01, 47,660.00                                                                 | B, C    |
| Nico Nocturno Peña    | `99900000086` | from 2025-01-01, 47,660.00                                                                 | C       |
| Luis Breve Castillo   | `99900000094` | from 2026-07-16, 45,000.00                                                                 | B, E    |
| Rosa Aumento Cruz     | `99900000102` | from 2024-03-01, 60,000.00; from 2026-07-01, 66,000.00                                     | D, E    |
| Tomás Licencia Ortiz  | `99900000110` | from 2025-01-01, 60,000.00                                                                 | B, D, E |
| Enrique Quincena Díaz | `99900000128` | from 2024-06-01, 60,000.00, fortnightly structure, D10 `proporcional`                      | E       |
| Sofía Semestre Lara   | `99900000136` | from 2026-01-01, 40,000.00                                                                 | E       |
| Marta Cierre Gil      | `99900000144` | from 2024-03-01, 50,000.00                                                                 | E       |
| Pablo Despido Luna    | `99900000151` | from 2023-05-02, 35,000.00                                                                 | E       |
| Irene Renuncia Soto   | `99900000169` | from 2025-01-01, 40,000.00                                                                 | E       |
| Gerardo Gerente Mota  | `99900000177` | from 2025-01-01, 400,000.00                                                                | B       |
| Ramón Ejemplo Vidal   | `99900000185` | from 2022-02-01, 30,000.00                                                                 | E       |
| Carmen Comisión Reyes | `99900000193` | from 2025-01-01, 25,000.00                                                                 | D       |
| Hugo Antiguo Marte    | `99900000201` | from 1990-06-01, 50,000.00                                                                 | E       |

The cédulas have valid check digits (as H3's fixtures, S10) and belong to no one.

### A. Shared definitions

1. (R3) Service: Ana to 2026-09-30 is 5 years, 8 months, 27 days; Sofía 2026-01-01 to
   2026-06-30 is 0 years, 6 months, 0 days; Luis to 2026-09-30 is 0, 2, 15; Rosa to
   2026-09-30 is 2, 7, 0; Enrique to 2026-03-10 is 1, 9, 10; a start on 2024-02-29 has
   its first anniversary on 2025-02-28.
2. (R1, R2) Ana with history of 60,000.00 for October 2025 to August 2026 and a
   confirmed regular payslip for August 2026 of 60,000.00 (`DO_SAL`) and overtime
   2,025.00: the ordinary salary from 2025-10-01 to 2026-08-31 is 660,000.00 (the August
   payslip wins over its history, warning S-W1 once; overtime excluded).
3. (R2) The same without the history of March 2026: computing Ana's settlement of test
   E1 stops with S-E1 naming "03/2026"; with history 0.00 for March 2026 it computes.
4. (R4, D22) Ana, T 2026-09-30, history 60,000.00 for October 2025 to August 2026 and
   the settlement's September salary 60,000.00: window 2025-10-01 to 2026-09-30,
   ordinary salary 720,000.00, months 12, average daily wage 2,517.834662 (shown).
5. (R4) Enrique, T 2026-03-10: window 2025-03-11 to 2026-03-10; history 60,000.00 for
   March 2025 to February 2026; March 2025 counts 21/31 of its history (40,645.16);
   months worked 21/31 + 11 + 10/31 = 12; with the settlement's salary 20,454.55 the
   ordinary salary is 721,099.71 and the average daily wage 2,521.680344.
6. (R8) Ana, March 2026: an off-cycle payslip dated 2026-03-10 with input `DO_COM`
   10,000.00 only, then the regular March payslip: the off-cycle withholds SFS 304.00,
   AFP 287.00, ISR 0.00; the regular one withholds SFS 1,824.00, AFP 1,722.00, ISR
   5,368.45; the sums (SFS 2,128.00, AFP 2,009.00, ISR 5,368.45) equal H3's test 5
   (commission case) line by line.
7. (R10) A fresh company with no decision answered: Ana's Christmas payslip of test B1
   computes (it needs no decision); test B3's stops naming D11.
8. (R90) A user with only `hr.group_hr_user` gets an access error reading Ana's
   Christmas payslip of test B1, Eva's hours sheet of test C1 or Ana's termination
   record of test E1. A payroll officer (`group_payroll_user`) can read and confirm
   them, but answering D11, entering a salary history month (R2) or creating a "Saldo
   inicial" allocation (R52) gives an access error; a payroll manager can do all three.
   (Needs H3 I9.)

### B. Christmas salary

Ana, Eva and Tomás have history for January to November 2026 at their wage unless
stated; the Christmas payslips have pay date 2026-12-18.

1. (R20, R21, R22, R26) A run "Navidad 2026" with Ana: her payslip shows the year's
   ordinary salary 720,000.00 (11 months of history and December projected at 60,000.00,
   N-I2), ÷ 12 = `DO_NAV` 60,000.00; no SFS, AFP, ISR or INFOTEP line; net 60,000.00
   (survey Example E).
2. (R21, R27) A leaver on 2026-07-31 with 60,000.00 a month from January: 420,000.00 ÷
   12 = 35,000.00 (survey Example E); the "Constancia de salario de Navidad" printed at
   termination shows 35,000.00.
3. (R23, D11) Gerardo, 400,000.00 all year: the ordinary salary ÷ 12 is 400,000.00, more
   than the smallest cap (84,966.00), so computing stops naming D11. With
   `minimo_empresa`: `DO_NAV` 137,448.00 (5 × 27,489.60, medium company); with the
   company's size tier changed to `grande` from 2026-01-01: 149,940.00 (survey Example
   E); with `smn`: 116,115.00; with `minimo_micro`: 84,966.00. Information N-I1 names
   the cap and the option. Ana (60,000.00) computes without D11.
4. (R21, R1) Raise in the year: an employee with 60,000.00 from January to June 2026 and
   66,000.00 from July: (6 × 60,000.00 + 6 × 66,000.00) ÷ 12 = 63,000.00.
5. (R21, R2) Unpaid leave: Tomás's March 2026 payslip paid 47,500.00 (H3 test 21: unpaid
   leave 9–13 March, D1 `horas`): (11 × 60,000.00 + 47,500.00) ÷ 12 = 58,958.33.
6. (R21) Less than three months: Luis, history July 2026 22,500.00 and August 45,000.00,
   leaves on 2026-09-30 with 45,000.00 for September on his settlement: (22,500.00 +
   45,000.00 + 45,000.00) ÷ 12 = 9,375.00.
7. (R1, R21) Overtime excluded: Eva with confirmed March 2026 overtime of 2,025.00:
   Christmas salary 47,660.00.
8. (R30) Ana's December 2026 regular payslip confirmed with `DO_COM` 6,000.00 after test
   B1: the difference list shows recomputed 60,500.00 against 60,000.00 paid (N-W2);
   "Crear complemento" makes a complement payslip of 500.00. With a December unpaid
   leave instead (December paid 50,000.00), the list shows 59,166.67 against 60,000.00
   and offers no action.
9. (R24, R25, D12, R8) Exempt up to a limit: Ana's Christmas payslip with `DO_NAV_EXTRA`
   30,000.00 typed (total 90,000.00; the limit of Reg. 139-98 art. 48 is 720,000.00 ÷ 12
   = 60,000.00): computing stops naming D12. With `exento`: all exempt, net 90,000.00,
   and Ana's December regular payslip has ISR 3,486.65, net 52,967.35. With
   `exento_hasta_doceava`: N-I3 shows exempt 60,000.00 and taxable 30,000.00; the
   Christmas payslip withholds ISR 0.00 (the month so far: 30,000.00 × 12 is below the
   exempt amount), net 90,000.00; the December regular payslip then withholds ISR
   10,196.44 with D6 `anualizar_todo` (net 46,257.56) or 9,486.65 with D6 `marginal`
   (net 46,967.35).
10. (R24) A run for Bruno (300,000.00) and Ana with D11 `minimo_empresa` and "Pagar la
    doceava parte sin tope": Bruno's `DO_NAV` 137,448.00 and `DO_NAV_EXTRA` 162,552.00;
    Ana's `DO_NAV_EXTRA` 0.00. Both exempt under either D12 option (not above 1/12).
11. (R27, D13) Luis leaves on 2026-09-30 (test E3). With D13 `en_diciembre` his
    settlement has no `DO_NAV` line and the statement shows 9,375.00; the run "Navidad
    2026" includes him with 9,375.00. With `con_liquidacion` the run leaves him out.
12. (R28, R29) A Christmas payslip dated 2026-12-21 warns N-W1. A second one for Ana for
    2026 is refused with N-E1; the complement of test B8 is accepted.
13. (R31) Ana's test B1 payslip posts debit 61010200 60,000.00 and credit 21010600
    60,000.00 (partner Ana). (Needs H3 I8.)

### C. Overtime

Eva unless stated, hourly rate 47,660.00 ÷ 23.83 ÷ 8 = 250.00. Times are local. A week
is named by its Monday. Sheets are approved unless stated.

1. (R6, R42, R43) Week 2026-03-02: Monday to Wednesday 08:00–12:00 and 13:00–19:00,
   Thursday and Friday 08:00–12:00 and 13:00–17:00, Saturday 08:00–12:00 (50 hours). W =
   6, D = 6: 6 hours `DO_HEX35` = 2,025.00, with either D14 option and without needing
   D14.
2. (R42, D14) Week 2026-03-09: Monday 08:00–12:00 and 13:00–21:00 (12 h), Tuesday
   08:00–12:00 (4 h), Wednesday to Friday 8 h, Saturday 4 h (44 hours). D = 4 > W = 0:
   computing the March payslip stops naming D14. `semanal`: no overtime;
   `diaria_y_semanal`: 4 hours `DO_HEX35` on Monday = 1,350.00.
3. (R43) Week 2026-03-16: Monday to Friday 07:00–12:00 and 12:30–21:00 (13.5 h each),
   Saturday 07:00–11:30 (72 hours, no night time). W = D = 28 overtime hours (each day's
   hours after its 8 or 4 scheduled ones): 24 `DO_HEX35` = 8,100.00 and 4 `DO_HEX100`
   (the latest: Friday 17:30–21:00 and Saturday 11:00–11:30) = 2,000.00; total 10,100.00
   (survey Example D).
4. (R44, D15) Nico, week 2026-03-09: Tuesday 17:00 to Wednesday 01:00 (8 h, 4 of them
   night time) and Thursday 14:00–22:00 (8 h, 1 night hour); no overtime. Computing
   stops naming D15. `por_hora`: 5 night hours, `DO_NOCT` 187.50; `por_jornada`:
   Tuesday's shift is a night shift (8 h), Thursday's is not: `DO_NOCT` 300.00.
5. (R42, R44, R11) Eva, week 2026-03-23: Monday 08:00–12:00 and 13:00–23:00 (14 h),
   Tuesday to Friday 8 h, Saturday 4 h (50 hours). W = D = 6; the overtime hours are
   Monday 17:00–23:00 (one shift, 2 night hours): `DO_HEX35` 2,025.00; with D15
   `por_hora` also `DO_NOCT_HEX` 2 × 250.00 × 0.15 = 75.00 (total 2,100.00); with
   `por_jornada` the shift has 2 night hours and gets nothing.
6. (R41, R45, D16) Week 2026-06-01: Monday to Wednesday 8 h, Thursday 2026-06-04 (a
   holiday) 08:00–12:00 and 13:00–17:00, Friday 8 h, Saturday 4 h. No overtime (36
   working-week hours); 8 holiday hours: `doble` 4,000.00; `recargo` 2,000.00 (survey
   Example D and §8.11).
7. (R46, D17) Sunday 2026-03-15 08:00–12:00: the sheet cannot be approved (H-E2) until
   the worker's choice is recorded. `pago`: `DO_DESCANSO` with `doble` 2,000.00,
   `recargo` 1,000.00. `descanso_compensatorio`: nothing paid, information H-I1.
8. (R42, R47) A week that crosses two months, 2026-06-29: Monday to Friday 08:00–12:00
   and 13:00–19:00 (10 h), Saturday 08:00–12:00 (54 hours). W = D = 10 (no D14 needed);
   the overtime hours are 17:00–19:00 of each weekday: June (29, 30) 4 h = 1,350.00 on
   June's payslip; July (1–3) 6 h = 2,025.00 on July's. With a raise to 52,426.00 from
   2026-07-01 (hourly 275.00): July 2,227.50; June unchanged.
9. (R47, R11) Eva's March 2026 payslip with test C1's week only: `DO_HEX35` 2,025.00
   outside the TSS base; SFS 1,448.86; AFP 1,367.84; ISR 1,827.50 with either D6 option;
   net 45,040.80 (survey Example D).
10. (R48) Eva with 81 overtime hours in weeks of January to March 2026: the last sheet
    and the March payslip warn H-W1 naming 81 and 80; both can be confirmed.
11. (R47) A draft sheet for a week of March: the March payslip warns H-W3 and pays no
    overtime from it. A typed `DO_HEX35` input of 10 hours replaces an approved sheet
    with warning H-W2.
12. (R40) A typed sheet with test C1's intervals gives the same lines as the sheet from
    attendances.
13. (R48) The DGT-2 list for March 2026 shows Eva (cédula `99900000078`) with the hours
    of tests C1, C3 and C5 by day and kind, as PDF and as a spreadsheet.
14. (R47) Test C1's week, approved. An off-cycle complement paid on 2026-03-10 pays no
    `DO_HEX35`, links no interval and has no H-W1, H-W3 or H-W4; with a typed `DO_HEX35`
    input of 2 hours it pays 2 × 250.00 × 1.35 = 675.00 without H-W2. A settlement of
    Eva with T 2026-03-04 pays the overtime of 2 to 4 March: 6 hours = 2,025.00. The
    regular March payslip pays 2,025.00 as in C1.
15. (R39, R43) A version of `DO_HEX_RECARGO` at 50 from 2026-07-01: the week of test C8
    gives June 4 × 250.00 × 1.35 = 1,350.00 and July 6 × 250.00 × 1.50 = 2,250.00. When
    the version of `DO_HEX_UMBRAL_ALTO` in force ends on 2026-02-28, test C1's sheet
    names the missing figure, has no classified hours and cannot be approved, and the
    March payslip stops naming `DO_HEX_UMBRAL_ALTO`.
16. (R39, R44, D15) Nico, Thursday 2026-03-12 18:00–21:30 and 23:00–02:00, D15
    `por_jornada`. With the shift gap of 2 hours the two intervals are one shift with
    3.5 night hours: its 6.5 hours get the increase, `DO_NOCT` 243.75. With the setting
    at 1 hour they are two shifts and only the second (3 night hours) gets it: `DO_NOCT`
    112.50.
17. (R49) Test C1's week loaded from Eva's attendances; the March payslip is confirmed
    with `DO_HEX35` 2,025.00. Wednesday's attendance 13:00–19:00 becomes 13:00–20:00:
    the sheet stays paid with its intervals and lists the change with H-W4, 6 hours
    before (13:00–19:00) and 7 after (13:00–20:00); the March payslip is unchanged.
    Eva's April payslip shows the same H-W4 and pays no `DO_HEX35`; once it is
    confirmed, her May payslip has no H-W4. Deleting Friday's 13:00–17:00 attendance
    gives 4 hours before and 0 after ("ninguno"). An off-cycle payslip in April shows no
    H-W4.
18. (R40) An interval typed from 2026-03-09 08:00 to 12:00 reads "09/03/2026 08:00" and
    "09/03/2026 12:00", and the sheet names "America/Santo_Domingo".
19. (R44, R45, R46, D26) Eva, week 2026-06-01: Wednesday 2026-06-03 22:00 to Thursday (a
    holiday) 06:00, D16 `doble`: `DO_FERIADO` 6 × 250.00 × 2 = 3,000.00; the 8 night
    hours are one night shift (D15 not needed); the June payslip stops naming D26.
    `con_aumento`: `DO_NOCT` 8 × 250.00 × 0.15 = 300.00; `sin_aumento`: `DO_NOCT` 2 ×
    250.00 × 0.15 = 75.00. Sunday 2026-03-15 21:00–24:00 on the weekly rest (3 night
    hours, one night shift: D15 not needed), choice `pago`, D17 `doble`: `DO_DESCANSO` 3
    × 250.00 × 2 = 1,500.00; `con_aumento` adds `DO_NOCT` 3 × 250.00 × 0.15 = 112.50,
    `sin_aumento` nothing; with `descanso_compensatorio` D26 is not needed.

### D. Vacation

1. (R51, R11) Running the job for 2026-01-01 gives Tomás an allocation of 14 days
   (service year 2025); for 2026-01-04, Ana 18 days (5 years). Tomás with unpaid leave
   on 9–13 March 2026 still gets 14 days on 2027-01-01. Running the job twice creates
   nothing more.
2. (R5, R54) Vacation pay: Tomás 14 days 35,249.69 (60,000.00 ÷ 23.83 = 2,517.834662 ×
   14); Ana 18 days 45,321.02; 8 days 20,142.68 (survey Example F).
3. (R54) Raise: Rosa's vacation of 14 days from 2026-08-03, wage 66,000.00 since
   2026-07-01: 38,774.65.
4. (R9, R53, R55–R57, R59, D18) A leave that crosses two periods: Tomás, 14 days from
   Monday 2026-07-20. With D18 `medio_dia` it ends Wednesday 2026-08-05 (10.5 days in
   July, 3.5 in August); with `dia_completo`, Tuesday 2026-08-04 (11 and 3). "Pagar
   vacaciones" with an off-cycle payslip dated 2026-07-17: salary 1–19 July 34,800.00
   (116 of 200 scheduled hours) + `DO_VAC` 35,249.69; SFS 2,129.51; AFP 2,010.43; ISR
   5,377.80; net 60,531.95. July's regular payslip: `DO_SAL` 34,800.00 and `DO_SAL_ADEL`
   −34,800.00, no withholding, net 0.00. August's regular payslip with `medio_dia`:
   salary 51,063.83 (160 of 188 hours); SFS 1,552.34; AFP 1,465.53; ISR 2,004.14; net
   46,041.82; with `dia_completo`: salary 53,617.02 (168 of 188 hours); SFS 1,629.96;
   AFP 1,538.81; ISR 2,364.49; net 48,083.76. With D7 `no` the off-cycle payslip has SFS
   1,057.92, AFP 998.76, ISR 5,794.45, net 62,198.56.
5. (R55) The same vacation paid on Tomás's June regular payslip instead: June SFS
   2,895.59, AFP 2,733.67, ISR 10,988.05, net 78,632.38; July's regular payslip pays
   salary 34,800.00, SFS 1,057.92, AFP 998.76, ISR 0.00, net 32,743.32; no V-W1. Paying
   with an off-cycle payslip dated 2026-07-20 warns V-W1. Paying the leave a second time
   is refused.
6. (R58, D19) Carmen, history: ordinary salary of the 12 months from July 2025 to June
   2026 totals 360,000.00 (wage 25,000.00 + commissions 60,000.00 in all), June 2026
   33,000.00 (commission 8,000.00); 14 days from 2026-07-06: computing stops naming D19.
   `salario_fijo` 14,687.37; `ultimo_mes` 19,387.33; `promedio_12_meses` 17,624.84.
7. (R60) On 2026-07-05 Ana's 18 days acquired 2026-01-04 are untaken: listed with V-W2.
   A first leave of 3 days warns V-W3. An employee aged 17 taking 7 of 14 days warns
   V-W4.
8. (R61, R50) The 2027 plan lists Tomás with cédula, position and his planned leave; the
   "Vacaciones" leave type has TSS code `VC`.
9. (R52) A payroll manager creates for Bruno a "Saldo inicial" allocation of 5 days with
   the note "Saldo al 31/12/2025 del registro anterior": the allocation is of type
   "Vacaciones" with 5.00 days remaining. Saving it without a note fails; a second
   "Saldo inicial" allocation for Bruno is refused.

### E. Termination

Unless stated, the termination record is confirmed by the payroll officer, notice days
given are 0, and each employee has history at the wage for every month needed and has
taken all vacation allocations except as stated.

1. (R62, R71, R72, R80, R82; survey Example H) Ana, `desahucio_empleador` communicated
   and effective 2026-09-30 (service 5 years, 8 months, 27 days), her 18 days of 2026
   all taken. Settlement: salary 60,000.00; notice 28 days 70,499.37; severance 5 × 23 +
   13 = 128 days 322,282.84; Christmas salary 540,000.00 ÷ 12 = 45,000.00; vacation
   payout 9 days (8 months and 27 days since the last anniversary: "more than 8 months")
   22,660.51; SFS 2,512.88; AFP 2,372.36; ISR 8,026.76; net 507,530.72. Exempt income:
   code 01 45,000.00, code 02 392,782.21. Ana's version ends on 2026-09-30 and a TSS
   change `SA` dated 2026-09-30 exists. With D7 `no`: SFS 1,824.00; AFP 1,722.00; ISR
   8,361.57; net 508,535.15. With D13 `en_diciembre`: no Christmas line, net 462,530.72.
   With D20 `escala_180_primer_anio`: no vacation line; SFS 1,824.00; AFP 1,722.00; ISR
   3,486.65; net 490,749.56.
2. (R76) Test E1's settlement planned for 2026-10-08 and its net pay reconciled on
   2026-10-13: the record lists 3 days late (deadline 2026-10-10); "Crear complemento
   por atraso" gives an October payslip `DO_ATRASO` 3 × 2,517.834662 = 7,553.50, ISR
   0.00 with either D6 option, net 7,553.50. Reconciled on 2026-10-10: nothing.
3. (R73, R74; less than three months) Luis, `desahucio_empleador` effective 2026-09-30
   (2 months, 15 days): no notice, severance or vacation line; salary 45,000.00;
   Christmas 9,375.00; SFS 1,368.00; AFP 1,291.50; ISR 1,148.33; net 50,567.17.
4. (R4, R73, R74; raise in the year) Rosa, `desahucio_empleador` communicated
   2026-09-10, effective 2026-09-30 (2 years, 7 months; 20 notice days given), history
   60,000.00 for October 2025 to June 2026 and 66,000.00 for July and August 2026, her
   14 days of 2026 untaken. Average daily wage 738,000.00 ÷ 12 ÷ 23.83 = 2,580.780529;
   notice 28 − 20 = 8 days 20,646.24; severance 2 × 21 + 13 = 55 days 141,942.93;
   Christmas (6 × 60,000.00 + 3 × 66,000.00) ÷ 12 = 46,500.00; vacation payout 14 + 7 =
   21 days × 66,000.00 ÷ 23.83 = 58,161.98; SFS 3,774.52; AFP 3,563.45; ISR 17,788.94;
   net 308,124.24.
5. (R4, D22; unpaid leave) Tomás, unpaid leave for all of May 2026 (history May 0.00),
   `desahucio_empleador` effective 2026-09-30 (1 year, 9 months). Ordinary salary of the
   window 660,000.00. `meses_calendario`: months 12, average 2,308.015107, notice 28
   days 64,624.42, severance 21 + 13 = 34 days 78,472.51. `meses_con_salario`: months
   11, average 2,517.834662, notice 70,499.37, severance 85,606.38. Christmas 480,000.00
   ÷ 12 = 40,000.00; vacation payout 9 days 22,660.51.
6. (R8, R80, D1; termination in the middle of a fortnight) Enrique, fortnightly,
   `desahucio_empleador` effective Tuesday 2026-03-10 (1 year, 9 months, 10 days), no
   payslip yet in March; his 14 days of the 2025–2026 service year taken. Settlement
   from 2026-03-01 to 2026-03-10: with D1 `horas`, salary 30,000.00 × 60 ÷ 88 hours =
   20,454.55; average 2,521.680344 (test A5); notice 28 days 70,607.05; severance 34
   days 85,737.13; Christmas (2 × 60,000.00 + 20,454.55) ÷ 12 = 11,704.55; vacation 10
   days ("more than 9 months") 25,178.35; SFS 1,387.24; AFP 1,309.66; ISR 1,237.65; net
   209,747.08. With `dias_2383`: salary 18,883.76 (7.5 days); notice 70,453.24;
   severance 85,550.37; Christmas 11,573.65; ISR 1,015.96; net 208,019.34. With
   `dias_calendario`: salary 20,000.00 (10 of 15 days); notice 70,562.54; severance
   85,683.09; Christmas 11,666.67; ISR 1,173.50; net 209,247.11. A draft regular payslip
   for 1–15 March is refused (T-E6).
7. (R7, R74, D21; exact limits) Sofía, `desahucio_empleador` effective 2026-06-30
   (exactly 6 months): notice 7 days 11,749.90; severance with `mayor` 13 days
   21,821.23, with `menor` 6 days 10,071.34; Christmas 20,000.00; vacation 6 days
   10,071.34; SFS 1,522.17; AFP 1,437.05; ISR 1,864.07; net 98,819.18 (`mayor`) or
   87,069.29 (`menor`).
8. (R75, D23) Marta, `art82` ordinal 5 (closure approved, reference "Resolución de
   prueba 001"), effective 2026-09-30 (2 years, 7 months): no notice or severance;
   assistance `fraccion_por_analogia` 2 × 15 + 10 = 40 days 83,927.82, or
   `solo_anios_completos` 30 days 62,945.87; Christmas 37,500.00; vacation 7 days
   14,687.37. With 40 days: SFS 1,966.50; AFP 1,856.53; ISR 24,780.98 (D6
   `anualizar_todo`) or 21,154.28 (`marginal`); net 157,511.18 or 161,137.88. Without
   the approval reference: T-E4.
9. (R77, D23) Ramón, `art82` ordinal 2, died 2026-05-31 (4 years, 4 months): assistance
   4 × 15 + 5 (fraction of 4 months) = 65 days × 30,000.00 ÷ 23.83 = 81,829.63
   (`solo_anios_completos`: 60 days 75,535.04); Christmas 12,500.00. Without a payee:
   T-E5. With payee "Lucía Vidal Ejemplo" (cédula `99900000219`, 100 %): the net-pay
   line has her partner.
10. (R72, D20) Pablo, `despido` effective 2026-04-15 (2 years, 11 months, 14 days),
    Ministry informed 2026-04-16: no notice or severance; salary 17,500.00 (96 of 192
    hours); Christmas (3 × 35,000.00 + 17,500.00) ÷ 12 = 10,208.33; vacation payout 12
    days ("more than 11 months") 17,624.84; SFS 1,067.80; AFP 1,008.08; ISR 0.00; net
    43,257.29. With D20 `escala_180_primer_anio`: no vacation line; SFS 532.00; AFP
    502.25; net 26,674.08. With the Ministry date empty: warning T-W1.
11. (R78, D25) Irene, `desahucio_trabajador` communicated and effective 2026-08-14 (1
    year, 7 months, 14 days), 14 days of 2026 taken: salary 18,723.40 (88 of 188 hours);
    Christmas (7 × 40,000.00 + 18,723.40) ÷ 12 = 24,893.62; vacation 8 days 13,428.45;
    SFS 977.42; AFP 922.76; ISR 0.00. Average 1,680.860553; notice owed by the worker 28
    days 47,064.10 (T-I1). Computing stops naming D25. `no_descontar`: net 55,145.29.
    `descontar`: `DO_PREAV_TRAB` −30,251.67 (the net without the Christmas salary),
    16,812.43 shown as not deducted, net 24,893.62.
12. (R79) Tomás with vacation from 2026-07-20 to 2026-08-05 and `desahucio_empleador`
    communicated on 2026-07-27: confirming fails with T-E2 naming the vacation. With a
    sick leave from 2026-09-01 to 2026-09-10 and communication on 2026-09-05: T-E3.
13. (R74, D24) Hugo, `desahucio_empleador` effective 2026-09-30 (36 years, 4 months):
    computing stops naming D24. `quince_dias`: 1 completed year before 1992-05-29 × 15
    - 35 years × 23 + 6 (fraction of 4 months) = 826 days × 50,000.00 ÷ 23.83 =
      1,733,109.53 severance. `monto_manual`: severance is the amount typed with its
      note.
14. (R11, R72) Ana's test E1 with `DO_TERM_EXTRA` 50,000.00 typed (agreed extra): ISR
    20,526.76 with either D6 option; net 545,030.72; exempt income unchanged.
15. (R71) The termination form opens with an empty reason; saving a confirmed record
    without one fails with T-E1; attaching a dismissal letter or filling other fields
    does not set a reason; the record shows the user and moment of the choice, and after
    confirmation writing the reason fails.
16. (R13, R81) Ana's "Certificado de trabajo" contains "04/01/2021", "30/09/2026", her
    position and "60,000.00", and does not contain the reason or the severance amount.
    The settlement PDF contains "2,517.834662", "70,499.37", "CT art. 80" and the name
    of the user who chose the reason.
17. (R83, R12) Ana's test E1 settlement posts debit 61011100 392,782.21 (notice and
    severance), 61010200 45,000.00 and 61010400 22,660.51, with the salary of 60,000.00
    and the withholdings of 12,912.00 posted as H3 posts them, and credit 21010600
    507,530.72 (partner Ana). Test E2's complement posts debit 61010700 7,553.50 and
    credit 21010600 7,553.50. (Needs H3 I8.)

### F. Browser tours

1. (R23, R26, R91; tour) The payroll manager answers D11 with `minimo_empresa`; the
   payroll officer creates "Navidad 2026" for 2026-12-18, sees Ana 60,000.00 and Gerardo
   137,448.00, and confirms the run; all texts in Spanish.
2. (R40, R46; tour) The payroll officer opens Eva's sheet for the week of 2026-03-09,
   records "Pago" for the Sunday row, approves it, and sees the hours on her March
   payslip.
3. (R70, R71, R80; tour) The payroll officer opens "Nómina › Terminaciones", creates
   Ana's record, reads the table of what each reason pays, chooses "Desahucio ejercido
   por el empleador", confirms, and opens the draft settlement with net 507,530.72.
4. (R40, R49; tour) With the browser in UTC, the payroll officer opens Eva's paid sheet
   of the week of 2026-03-02 (test C17): the sheet says that the browser is in another
   time zone, the intervals read 08:00 in the text columns, and the change of
   Wednesday's attendance is listed with 6 hours before and 7 after. With the company on
   UTC the sheet says nothing about the time zone. Also on a phone-sized screen.

## Integrations

None. No module calls an outside service. TSS, DGII and the Ministry of Labour receive
data only through H4's files and the lists of R48 and R61, which the user uploads or
types.

## Implementation steps (issues)

Each step is one issue and one PR. Steps on the same row of "can run with" touch
different modules or files and can run at the same time.

| Step | Module                        | Content                                                                                                                      | Requirements                         | Tests                 | Depends on                                    | Can run with |
| ---- | ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ | --------------------- | --------------------------------------------- | ------------ |
| P1   | `l10n_do_payroll`             | Ordinary salary with proration, salary history, service, average daily wage (D22), daily rate, proportional tables           | R1–R7, R10 (D22), R13                | A1–A5                 | H3 I4 (built)                                 | P2, O1, V1   |
| P2   | `l10n_do_payroll`             | Off-cycle payslips, the month so far, `DO_SAL_ADEL`, settlement as last payslip                                              | R8, R9                               | A6                    | H3 I5 (part of a month); H3 I7 for fortnights | P1, O1, V1   |
| O1   | `l10n_do_payroll_overtime`    | Hours sheets, kinds of time, overtime tiers, night, holiday, rest, D14–D17, payslip inputs                                   | R40–R47, R12                         | C1–C9, C11, C12       | H3 I4 (built)                                 | P1, P2, V1   |
| V1   | `l10n_do_payroll_vacation`    | Leave type, anniversaries and allocations, opening balance, day counting (D18), checks, plan                                 | R50–R53, R60, R61                    | D1, D7–D9             | H3 I4, I5 (leave types)                       | P1, P2, O1   |
| N1   | `l10n_do_payroll_christmas`   | Structure, amount, projection, cap (D11), extra, tax limit (D12), run, leavers (D13), complement                             | R20–R31                              | B1–B12, A7            | P1, P2                                        | V2, T1, O2   |
| V2   | `l10n_do_payroll_vacation`    | Vacation pay, "Pagar vacaciones", salary before the vacation, removal from regular pay, D19, payout                          | R54–R59, R62                         | D2–D6                 | P1, P2, V1                                    | N1, T1, O2   |
| O2   | `l10n_do_payroll_overtime`    | Quarterly limit, DGT-2 list                                                                                                  | R48                                  | C10, C13              | O1                                            | N1, V2, T1   |
| O3   | `l10n_do_payroll_overtime`    | Figures and shift setting, off-cycle payslips, attendance corrected after payment, time zone text, D26 (issue #347)          | R39, R40, R44, R47, R49, R10 (D26)   | C14–C19, F4           | O2, P2                                        | —            |
| T1   | `l10n_do_payroll_termination` | Termination record, reasons, the no-default choice, checks, payees, documents without amounts                                | R70–R72, R77, R79, R81 (certificate) | E12, E15              | P1                                            | N1, V2, O2   |
| T2   | `l10n_do_payroll_termination` | Settlement: notice, severance, assistance, D21, D23–D25, late days, vacation payout, Christmas, TSS `SA`, settlement PDF     | R73–R76, R78, R80–R82                | E1–E11, E13, E14, E16 | N1, V2, T1                                    | —            |
| F1   | all four                      | Accounting mapping (Appendix B), access rights, Spanish translations, browser tours, readmes, `docs/module-names.md` entries | R31, R83, R90–R92                    | A8, B13, E17, F1–F3   | T2, O2; H3 I8, I9                             | —            |

P1, P2, O1 and V1 can run at the same time. P1 and O1 need only what H3 has built and
can start now; P2 and V1 start when H3's I5 is merged (a partial-month salary and the
leave types), and P2's fortnightly cases need I7, so I5 and I7 should be scheduled
first. After P1 and P2, N1 and V2 (after V1) and T1 can run in parallel with O2. T2
waits for N1, V2 and T1. F1 is last; H3's I8 and I9 are needed only by F1.

## Out of scope

- Profit sharing (H10), the TSS files (H4), payroll reports (H12), labour forms DGT-3
  and DGT-4 (H14); this spec only stores what they will read (R82, R48, R61).
- Accrual entries that provision the Christmas salary or vacation each month.
- Piece-rate, hourly-paid and weekly-paid workers (CT art. 183; Reg. art. 14 a–c, f):
  the structures are monthly and fortnightly only, as in H3.
- Computing the art. 95 ordinal 3 salaries, art. 83 retirement compensation, or
  insurance-funded art. 74 indemnities: they are typed (R72).
- Protection against dismissal of pregnant workers and union officers (CT arts. 75
  ordinal 4, 232, 392): no check, because the suite does not hold the facts it needs.
- Choosing a termination reason, a legal option or any advice for the business.

## Open questions

Legal readings are decisions (Appendix A) or built-in readings listed in R11, not
questions. These are for the maintainer; each has the default this spec uses. They are
also in `.fleet/questions.md`.

- **Q1. Where the shared definitions live.** Section A extends `l10n_do_payroll` (steps
  P1, P2), so that H10 can use it too. _Default: yes; the alternative is a small module
  `l10n_do_payroll_base_pay` that the four modules depend on._
- **Q2. Professional review.** Will a Dominican labour lawyer and an accountant review
  decisions D11–D26 and table R11 before the modules leave "Alpha"? _Default: the
  modules stay "Alpha" and their readmes say each company answers the decisions with its
  own adviser._
- **Q3. Commissions as ordinary salary.** H3 flags `DO_COM` as ordinary salary, so
  commissions count in the Christmas salary and the average daily wage. _Default: keep
  H3's flag; a company that reads otherwise changes it (H3 R41)._
- **Q4. Night surcharge on scheduled hours.** Treated as ordinary salary, in the TSS and
  INFOTEP bases (R11). _Default: as written; listed for the review of Q2._
- **Q5. Vacation payout flags.** `DO_VAC_NOD` has `DO_VAC`'s flags (TSS by D7, taxable,
  not irregular) but is not ordinary salary. _Default: as written._
- **Q6. Christmas projection and complement.** December is projected at the wage, and a
  later difference is paid if positive and never recovered if negative (R22, R30).
  _Default: as written._
- **Q7. Week and weekly rest.** Weeks run Monday to Sunday; the weekly rest is the 36
  hours after the last scheduled attendance of the week (R40, R41). _Default: as
  written; a company setting for another week start is a later change._
- **Q8. Holiday and rest hours in the weekly total.** They do not count toward 44 or 68
  hours (R41). _Default: as written; listed for the review of Q2._
- **Q9. Vacation paid earlier than the day before.** Allowed without warning (R55).
  _Default: as written._
- **Q10. Tax on assistance, late days and agreed extras.** Built in as ISR-taxable,
  because the exemption lists do not name them (R11). _Default: as written; listed for
  the review of Q2._
- **Q11. Salary history by hand.** Companies enter past ordinary salary by hand (R2).
  _Default: yes; an import from a spreadsheet is a later change._
- **Q12. Omitted notice and Decreto 565-99.** The decree's text of Reg. art. 32 lists
  omitted notice among the amounts paid with the month's daily salary, while CT art. 85
  and Reg. art. 14 use the average of the last year; the Ministry's consolidated edition
  of art. 32 does not list it. _Default: CT art. 85 (a law prevails over a decree),
  listed in R11._

## Appendix A. Decisions D11 to D26

Each follows H3's mechanism (R10). "Needed when" is the condition under which a payslip
stops without an answer. The question in Spanish is the one the UI shows.

| Code | Module      | Question (es)                                                                                                               | Options, each with its source or basis                                                                                                                                                                                                                                                                                                                                                                                                  | Needed when                                                                                                     |
| ---- | ----------- | --------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| D11  | christmas   | ¿Qué salario mínimo limita el salario de Navidad a cinco salarios mínimos?                                                  | **minimo_empresa**: the minimum wage of the company's size tier or sector (H3 R30), the one that applies to the worker (CT art. 219; CNS-01-2025) [S1, S6]. **smn**: the national minimum wage for contributions published by TSS, the average of the private minimums (Ley 87-01 art. 18) [S5]. **minimo_micro**: the lowest private non-sectorised minimum, the smallest amount "legally established" (CNS-01-2025, micro tier) [S6]. | the year's ordinary salary ÷ 12 exceeds the smallest of the three caps                                          |
| D12  | christmas   | ¿La parte del salario de Navidad que supera la doceava parte del salario anual está exenta del ISR?                         | **exento**: CT art. 222 paragraph (Ley 204-97): exempt even above five minimum wages [S1]. **exento_hasta_doceava**: Reg. 139-98 art. 48: exempt up to one twelfth of the annual salary; the rest is taxable [S2].                                                                                                                                                                                                                      | the year's Christmas amounts exceed the year's ordinary salary ÷ 12                                             |
| D13  | christmas   | ¿Cuándo se paga el salario de Navidad de quien sale de la empresa?                                                          | **con_liquidacion**: in the settlement (CT art. 220 sets 20 December as the latest date) [S1]. **en_diciembre**: in the December payroll; at termination the employer gives the written statement (CT arts. 220, 221) [S1].                                                                                                                                                                                                             | a settlement of an employee with ordinary salary in the year                                                    |
| D14  | overtime    | ¿Qué horas son extraordinarias?                                                                                             | **semanal**: hours beyond the week's scheduled hours; the tiers of art. 203 are weekly (CT arts. 147, 203) [S1]. **diaria_y_semanal**: hours beyond the scheduled day or the scheduled week, whichever gives more; the normal day has its own limit (CT arts. 147, 203: "en exceso de la jornada") [S1].                                                                                                                                | a week whose daily excess is larger than its weekly excess                                                      |
| D15  | overtime    | ¿Qué horas reciben el aumento por trabajo nocturno?                                                                         | **por_hora**: every hour worked between 21:00 and 07:00 (CT arts. 149, 204) [S1]. **por_jornada**: every hour of a shift with 3 or more night hours, none of a mixed shift with fewer (CT art. 149 defines night and mixed shifts; art. 204 pays "horas de la jornada nocturna") [S1].                                                                                                                                                  | a week with a shift for which the options differ                                                                |
| D16  | overtime    | ¿Cuánto se paga por hora trabajada en un día feriado?                                                                       | **doble**: twice the hourly value on top of the monthly salary, which already pays the holiday as paid rest (CT arts. 165, 205) [S1]. **recargo**: the hourly value once more, the 100 % increase of art. 205 on a day the salary already pays [S1].                                                                                                                                                                                    | a sheet with holiday hours                                                                                      |
| D17  | overtime    | ¿Cuánto se paga por hora trabajada en el descanso semanal, cuando el trabajador elige el pago?                              | **doble**: twice the hourly value ("salario ordinario aumentado en un ciento por ciento" for time not covered by the salary, CT art. 164) [S1]. **recargo**: the hourly value once more (the 100 % increase only) [S1].                                                                                                                                                                                                                 | a sheet with rest hours whose worker chose pay                                                                  |
| D18  | vacation    | ¿Cómo cuenta un sábado de media jornada en los días de vacaciones?                                                          | **medio_dia**: as half a day; the 23.83 divisor assumes 5.5 working days a week (Reg. art. 32 d) [S1, inferred]. **dia_completo**: as a whole day; the Saturday morning is a working day (CT arts. 147, 177 "días laborables") [S1].                                                                                                                                                                                                    | a vacation leave that includes a shorter Saturday                                                               |
| D19  | vacation    | Con pagos ordinarios variables, ¿qué salario diario se usa para las vacaciones?                                             | **salario_fijo**: the agreed monthly wage ÷ 23.83 (Reg. art. 32 d) [S1]. **ultimo_mes**: the ordinary salary earned in the last full month ÷ 23.83 (Reg. art. 32 d, "devengados en el mes") [S1]. **promedio_12_meses**: the ordinary salary of the last 12 months ÷ 12 ÷ 23.83 (by analogy with CT art. 183 and Reg. art. 14) [S1].                                                                                                    | ordinary pay other than the wage in the 12 months before                                                        |
| D20  | vacation    | ¿Cuándo se pagan vacaciones proporcionales por un año de servicio incompleto?                                               | **escala_180_siempre**: for the incomplete service year at termination, whatever the years served (CT arts. 179, 180, 184) [S1]. **escala_180_primer_anio**: only when the worker had not completed a first year; later, only completed years (CT art. 178: the right is acquired per completed year) [S1].                                                                                                                             | a settlement with more than 5 months since the last anniversary or the start                                    |
| D21  | termination | En los límites exactos de antigüedad (6 meses, 1 año, 5 años), ¿qué tramo se aplica?                                        | **mayor**: the larger amount; doubt is resolved for the worker (CT Principle VIII) [S1]. **menor**: the range whose text "ni mayor de" includes the limit (CT arts. 76, 80, 82) [S1].                                                                                                                                                                                                                                                   | service, or a fraction, falls exactly on a limit where two ranges overlap                                       |
| D22  | shared      | ¿Cómo cuentan los meses con licencia sin sueldo en el salario diario promedio?                                              | **meses_calendario**: every month of the window counts; suspensions are service (CT art. 84; Reg. art. 14 paragraph: the last year ends on the termination date) [S1]. **meses_con_salario**: months count only for their paid days; the divisor is the months worked (Reg. art. 14 e, "número de meses trabajados") [S1].                                                                                                              | the window has unpaid leave                                                                                     |
| D23  | termination | ¿Se paga la fracción de año en la asistencia económica?                                                                     | **solo_anios_completos**: art. 82 pays per completed year and, unlike art. 80, has no fraction rule [S1]. **fraccion_por_analogia**: a fraction over 3 months pays 5 days, over 6 months 10 days, art. 82's own amounts for short service, applied to the fraction by analogy with the last paragraphs of CT art. 80 [S1].                                                                                                              | assistance with service of at least 1 year plus more than 3 months                                              |
| D24  | termination | ¿Cómo se calcula la cesantía por servicio anterior al 29 de mayo de 1992?                                                   | **quince_dias**: completed years before that date at 15 days each; the rest of the service by art. 80 ordinals 3–4 and the fraction rule, the rate set by total service (CT art. 80 last paragraph) [S1]. **monto_manual**: the company enters the amount with its adviser's note; no regulation sets the computation for mixed periods [S1].                                                                                           | service starting before 1992-05-29                                                                              |
| D25  | termination | Cuando el trabajador no dio el preaviso, ¿se descuenta de la liquidación?                                                   | **no_descontar**: wages and the worker's credits may be reduced only by deductions the law authorises (CT arts. 200, 201); none names this indemnity [S1]. **descontar**: the party that omits notice owes the other an indemnity equal to the notice pay (CT art. 79) [S1].                                                                                                                                                            | `desahucio_trabajador` with fewer notice days given than required                                               |
| D26  | overtime    | ¿Las horas nocturnas trabajadas en un día feriado o en el descanso semanal reciben también el aumento por trabajo nocturno? | **con_aumento**: the increase of art. 204 is paid on every night hour, holiday and weekly-rest hours included, as R11 reads each surcharge on the normal hourly value and adds them up (CT arts. 164, 204, 205). **sin_aumento**: the pay that arts. 205 and 164 set for work on a holiday or on the weekly rest is read as the whole pay of those hours, and the increase of art. 204 is not added to it (CT arts. 164, 204, 205).     | a week with holiday hours, or weekly-rest hours paid by the worker's choice, that get the night increase by D15 |

D26 was added by the implementation session of issue #347, which has no web access: its
two options are built only from the articles this spec already cites for R44–R46, no
source was read for it, and the professional review of Q2 covers it.

## Appendix B. Pay items, flags and accounts

Flags as H3 R37. "Other pay" is the TSS file field "otras remuneraciones"; "exempt 01"
and "exempt 02" are the TSS exempt-income codes (survey §3.1) [S4]. Accounts are
`l10n_do` template codes [S7].

| Code            | Name (es)                                    | TSS base    | INFOTEP     | ISR                     | Irregular | Ordinary | TSS file field    | Debit / credit                                                      | Source                                         |
| --------------- | -------------------------------------------- | ----------- | ----------- | ----------------------- | --------- | -------- | ----------------- | ------------------------------------------------------------------- | ---------------------------------------------- |
| `DO_NAV`        | Salario de Navidad                           | no          | no          | exempt                  | —         | no       | exempt 01         | 61010200 Regalía Pascual                                            | CT arts. 219–222; TSS FAQ [S1, S4]             |
| `DO_NAV_EXTRA`  | Salario de Navidad adicional                 | no          | no          | exempt, or split by D12 | yes       | no       | exempt 01 / other | 61010200                                                            | CT art. 219; Reg. art. 36; Reg. 139-98 art. 48 |
| `DO_HEX35`      | Horas extraordinarias (35 %)                 | no          | no          | taxable                 | yes       | no       | other pay         | 61011300 Horas Extras                                               | CT art. 203.1; TSS FAQ                         |
| `DO_HEX100`     | Horas extraordinarias sobre 68 horas (100 %) | no          | no          | taxable                 | yes       | no       | other pay         | 61011300                                                            | CT art. 203.2                                  |
| `DO_NOCT`       | Aumento por trabajo nocturno                 | yes         | yes         | taxable                 | no        | yes      | salario cotizable | 61011300                                                            | CT art. 204; R11                               |
| `DO_NOCT_HEX`   | Aumento nocturno en horas extraordinarias    | no          | no          | taxable                 | yes       | no       | other pay         | 61011300                                                            | CT arts. 203, 204; R11                         |
| `DO_FERIADO`    | Trabajo en día feriado                       | no          | no          | taxable                 | yes       | no       | other pay         | 61011300                                                            | CT art. 205                                    |
| `DO_DESCANSO`   | Trabajo en el descanso semanal               | no          | no          | taxable                 | yes       | no       | other pay         | 61011300                                                            | CT art. 164                                    |
| `DO_VAC`        | Vacaciones (H3's item, computed here)        | D7          | no          | taxable                 | no        | yes      | D7                | 61010400 (H3)                                                       | CT arts. 177, 181; H3                          |
| `DO_VAC_NOD`    | Compensación por vacaciones no disfrutadas   | D7          | no          | taxable                 | no        | no       | D7                | 61010400                                                            | CT arts. 182, 184                              |
| `DO_SAL_ADEL`   | Salario pagado por adelantado (negative)     | as `DO_SAL` | as `DO_SAL` | as `DO_SAL`             | no        | yes      | as `DO_SAL`       | 61010100 (credit)                                                   | R9                                             |
| `DO_PREAV`      | Indemnización por omisión del preaviso       | no          | no          | exempt                  | —         | no       | exempt 02         | 61011100 Prestaciones Laborales (Preaviso y Cesantía)               | CT arts. 76, 79, 85, 86; CTrib art. 299 k      |
| `DO_CES`        | Auxilio de cesantía                          | no          | no          | exempt                  | —         | no       | exempt 02         | 61011100                                                            | CT arts. 80, 85, 86; CTrib art. 299 k          |
| `DO_ASIST`      | Asistencia económica                         | no          | no          | taxable                 | yes       | no       | other pay         | 61010700 Indemnizaciones                                            | CT art. 82; R11                                |
| `DO_ATRASO`     | Días de salario por pago tardío              | no          | no          | taxable                 | yes       | no       | other pay         | 61010700                                                            | CT art. 86; R11                                |
| `DO_TERM_EXTRA` | Pago adicional por terminación               | no          | no          | taxable                 | yes       | no       | other pay         | 61010800 Bonificaciones y Gratificaciones                           | CTrib art. 299 k; R11                          |
| `DO_PREAV_TRAB` | Descuento por preaviso omitido (deduction)   | —           | —           | —                       | —         | —        | none              | credit 61011100 (placeholder flagged "to review", as H3's `DO_ANT`) | CT art. 79; D25                                |

Net pay of every payslip here credits 21010600 "Nóminas por Pagar" with the employee (or
the payees of R77) as partner (H3 R83, R103).

## Appendix C. Spanish texts

Messages (placeholders in `{}`); H3's D-E4 is used for unanswered decisions.

- **S-E1** "Falta el salario ordinario de {empleado} para {meses}. Confirme las nóminas
  de esos meses o regístrelo en Nómina › Configuración › Historial de salario
  ordinario."
- **S-W1** "{empleado} tiene nómina confirmada e historial para {mes}; se usó la
  nómina."
- **N-E1** "{empleado} ya tiene un salario de Navidad confirmado para {año}: {número}."
- **N-W1** "El salario de Navidad se paga a más tardar el 20 de diciembre (CT art. 220).
  Fecha de pago: {fecha}."
- **N-W2** "El salario de Navidad de {empleado} para {año} fue {pagado}; con la nómina
  de diciembre resulta {recalculado}."
- **N-I1** "Salario de Navidad limitado a cinco salarios mínimos: {tope} ({opción})."
- **N-I2** "Mes proyectado con el salario vigente: {mes}, {monto}."
- **N-I3** "Salario de Navidad exento: {exento}. Parte gravada: {gravado}."
- **H-E2** "Registre la elección de {empleado} para el trabajo en su descanso semanal
  del {fecha}: pago o descanso compensatorio (CT art. 164)."
- **H-W1** "{empleado} suma {horas} horas extraordinarias en el trimestre; el límite es
  de 80 (CT art. 155)."
- **H-W2** "Las horas extraordinarias escritas a mano reemplazan la hoja de horas de la
  semana del {fecha}."
- **H-W3** "La hoja de horas de {empleado} de la semana del {fecha} no está aprobada y
  no se pagó."
- **H-I1** "Descanso compensatorio elegido por el trabajador por el {fecha}."
- **H-W4** "La asistencia de {empleado} del {fecha} cambió después de que la nómina
  {nómina} pagó la hoja de la semana del {semana}: antes {antes} horas ({intervalo
  anterior}), ahora {después} horas ({intervalo nuevo}). No se pagó ni se descontó nada:
  decida si corresponde un ajuste." An interval reads "13:00–19:00", with the date of
  its end when it ends on another day; none reads "ninguno".
- **V-W1** "Las vacaciones de {empleado} empiezan el {fecha}; se pagan a más tardar el
  día anterior (CT art. 181)."
- **V-W2** "{empleado} tiene {días} días de vacaciones adquiridos el {fecha} sin
  disfrutar después de seis meses (CT art. 188)."
- **V-W3** "El primer período de vacaciones del año de servicio dura menos de una semana
  (CT art. 177)."
- **V-W4** "{empleado} es menor de edad y sus vacaciones no se pueden fraccionar (CT
  art. 177)."
- **T-E1** "Elija el motivo de la terminación."
- **T-E2** "El desahucio no surte efecto durante las vacaciones del trabajador (CT art.
  75, ordinal 3): vacaciones del {desde} al {hasta}."
- **T-E3** "El desahucio no surte efecto mientras el contrato está suspendido por una
  causa del trabajador (CT art. 75, ordinal 2): {licencia} del {desde} al {hasta}."
- **T-E4** "Falta la referencia de la aprobación del cierre o de la reducción de
  personal (CT art. 82, ordinal 5)."
- **T-E5** "Indique quién recibe los pagos por el fallecimiento del trabajador (CT art.
  82, ordinal 2)."
- **T-E6** "{empleado} tiene una nómina regular del {desde} al {hasta} sin confirmar; la
  liquidación la reemplaza."
- **T-W1** "No consta la comunicación al Ministerio de Trabajo dentro de las 48 horas
  (CT arts. 77, 91 y 100). Un despido no comunicado en ese plazo se reputa sin justa
  causa (CT art. 93)."
- **T-W2** "La liquidación se paga {días} días después del plazo de diez días (CT art.
  86)."
- **T-I1** "Preaviso no dado por el trabajador: {monto} (CT art. 79). Descontado:
  {descontado}. Sin descontar: {resto}."
- **T-I2** "La pensión del régimen contributivo libera al empleador de la cesantía por
  jubilación (Ley 87-01 art. 58)."

Menus, documents and labels: "Nómina › Navidad › Nómina de Navidad", "Diferencias",
"Crear complemento", "Pagar la doceava parte sin tope", "Constancia de salario de
Navidad"; "Nómina › Horas › Hojas de horas", "Cambios después del pago", "Pausa máxima
dentro de una jornada (horas)", "Aprobar", "Pago", "Descanso compensatorio", "Nómina ›
Informes › Horas extraordinarias (DGT-2)"; "Vacaciones", "Saldo inicial", "Pagar
vacaciones", "Pago de vacaciones", "Nómina › Vacaciones › Vacaciones pendientes", "Plan
anual de vacaciones"; "Nómina › Terminaciones", "Motivo", "Fecha de comunicación",
"Fecha de terminación", "Días de preaviso dados", "Comunicación al Ministerio de
Trabajo", "Liquidación RD", "Liquidación de prestaciones laborales", "Certificado de
trabajo", "Crear complemento por atraso", "Beneficiarios"; "Nómina › Configuración ›
Historial de salario ordinario". State names: "Borrador", "Aprobada", "Pagada",
"Confirmada", "Liquidada". Reason names are those of table R72. Decision questions are
those of Appendix A; option labels are written by the implementer in plain Spanish from
the option text and reviewed in the PR.

## Appendix D. Worked arithmetic

So that a person can check the main figures by hand (divisions kept unrounded until the
last step):

- 60,000.00 ÷ 23.83 = 2,517.834662…; × 28 = 70,499.37; × 128 = 322,282.84; × 9 =
  22,660.51; × 14 = 35,249.69; × 18 = 45,321.02; × 3 = 7,553.50.
- Ana's settlement (E1): TSS base 60,000.00 + 22,660.51 = 82,660.51; SFS × 3.04 % =
  2,512.88; AFP × 2.87 % = 2,372.36; ISR base 82,660.51 − 4,885.24 = 77,775.27; × 12 =
  933,303.24; 79,776.00 + 25 % × (933,303.24 − 867,123.00) = 96,321.06; ÷ 12 = 8,026.76;
  earnings 520,442.72 − 12,911.99 = 507,530.72.
- Rosa (E4): (9 × 60,000.00 + 3 × 66,000.00) ÷ 12 ÷ 23.83 = 2,580.780529…; × 8 =
  20,646.24; × 55 = 141,942.93. Daily rate 66,000.00 ÷ 23.83 = 2,769.618128…; × 21 =
  58,161.98.
- Tomás (E5): 660,000.00 ÷ 12 ÷ 23.83 = 2,308.015107…; × 28 = 64,624.42; × 34 =
  78,472.51.
- Enrique (E6, `horas`): 1–15 March 2026 has 88 scheduled hours (2–6 and 9–13 March at
  8, 7 and 14 March at 4); 1–10 March has 60; 30,000.00 × 60 ÷ 88 = 20,454.55.
- Tomás's vacation (D4): 1–19 July 2026 has 116 of July's 200 scheduled hours; 60,000.00
  × 116 ÷ 200 = 34,800.00. August 2026 has 188 hours; `medio_dia` removes Saturday 1
  August (4) and 3–5 August (24): 160; `dia_completo` removes 1, 3 and 4 August
  (20): 168.
- Christmas with an extra (B9, `anualizar_todo`): December ISR base 60,000.00 +
  30,000.00 − 1,824.00 − 1,722.00 = 86,454.00; × 12 = 1,037,448.00; 79,776.00 + 25 % ×
  170,325.00 = 122,357.25; ÷ 12 = 10,196.44.
- Overtime (C1, C9): 47,660.00 ÷ 23.83 ÷ 8 = 250.00; 6 × 250.00 × 1.35 = 2,025.00; ISR
  base 47,660.00 + 2,025.00 − 1,448.86 − 1,367.84 = 46,868.30; × 12 = 562,419.60; 15 % ×
  (562,419.60 − 416,220.00) ÷ 12 = 1,827.50.
