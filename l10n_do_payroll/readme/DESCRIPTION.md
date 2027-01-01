Dominican Republic payroll on OCA `payroll`, for companies of the Dominican Republic
whose currency is DOP.

This first part covers:

- dated legal figures (minimum wages, TSS rates and caps, ISR scale, INFOTEP, additional
  dependants), each with its state and source; a payslip never computes with a figure
  that is missing, ended or waiting for publication, and says which one;
- legal decisions where the official sources leave a point open; the company answers
  each one, with its adviser, before a payslip that needs it can be computed;
- a setup page per company: size tier, salary sector, SRL rate, TSS and DGII partners,
  payroll journal and posting mode, and the 2026 public holidays;
- the employee's Dominican data: cédula and NSS, Social Security contribution,
  additional dependants, ISR withholding agent and other employers, ISR credits (IR-13,
  IR-18);
- the monthly structure "Nómina mensual RD": salary, TSS contributions with their caps,
  INFOTEP, additional dependants, ISR with credits, net pay and employer cost, with the
  checks each payslip records;
- part of a month (hire, exit, salary change) and leave without pay, sick leave and
  maternity leave, prorated by the method the company chose;
- the fortnightly structure "Nómina quincenal RD", whose two fortnights always add up to
  the month;
- checks that stop a payslip before confirmation, payslips locked once confirmed with a
  fingerprint verified every day, and reversal followed by a corrected payslip;
- accounting on the `l10n_do` chart: each pay item posts to its account, withholdings
  and contributions to the TSS or DGII partner, net pay to the employee, the analytic
  account of the version or department on expense lines only; one entry per payslip,
  or one per pay run;
- payroll officers and managers only: other HR users, accountants and employees see no
  payslip, pay run or employee payroll data; officers run pay runs for the payslips they
  may see;
- the pay stub "Volante de pago" in Spanish, printed or sent by email;
- the definitions the statutory payments share: ordinary salary from confirmed payslips
  and from a salary history of the months before this payroll was used, service in
  years, months and days, the average daily wage of the last year, daily and hourly
  rates, and the proportional parts of the Christmas salary, vacation, severance and
  economic assistance;
- off-cycle payslips, with the structure "Nómina complementaria RD": each one has its
  kind and pay date, shares the TSS and ISR of its month with the month's other
  payslips, and can pay in advance the salary of days of a regular period, which that
  period's payslip then deducts;
- pay runs of any size: the payslips of a run are computed together, with each figure
  and decision looked up once, and a run too large for one request is confirmed in the
  background, with its progress and the payslips it could not confirm.

The TSS and IR-3 files, the payment of net pay and the employee's own access to their
payslips come in later modules.

## For modules built on this one

The Christmas salary, overtime, vacation and termination modules use these, by name:

- `hr.payslip.l10n_do_ordinary_salary(employee, date_from, date_to, payslip=None,
  collector=None)`: the ordinary salary of the dates; `l10n_do_ordinary_salary_months`
  gives it month by month, with its source (payslips, history, missing), and is the
  method to override to change the months (for example to project December);
- `hr.employee.l10n_do_service(date_to)`: service as years, months and days
  (`statutory.Service`, with `exactly(n)` and `more_than(n)` months);
- `hr.employee.l10n_do_average_daily_wage(date_to, payslip=None, collector=None)`: the
  window, its ordinary salary, the months worked and the unrounded value (decision D22);
- `hr.employee.l10n_do_daily_rate(day)` and `l10n_do_hourly_rate(day)`: the wage of the
  version in force on the day ÷ 23.83, and ÷ the hours of the normal working day;
- `hr.employee.l10n_do_christmas_proportional(year, date_to=None, payslip=None)`: the
  year's ordinary salary ÷ 12;
- off-cycle payslips: a structure with the Dominican kind `offcycle` and the kind of its
  payslips (`l10n_do_payslip_kind`: vacation pay, Christmas salary, settlement,
  complement); the payslip's pay date, `l10n_do_advance_date_from` and
  `l10n_do_advance_date_to` (the salary it pays in advance), `_l10n_do_pay_month()` (the
  month whose withholding it shares; the end of a settlement) and
  `_l10n_do_month_payslips()` (the month's other confirmed payslips);
- in `models/statutory.py`: `service`, `anniversary`, `vacation_proportional_days`,
  `severance_fraction_days` and `assistance_fraction_days` (they ask decisions D21 and
  D23 through a function only when needed), `amount` (days × a daily value, rounded to
  the cent) and the `format_*` functions (six decimals for daily and hourly values).

While payslips are computed together, `lookup.SharedLookups` keeps each figure
(`base.time.parameter.l10n_do_lookup`) and decision answer looked up once for all of
them; a module that changes a figure or an answer during a computation must not rely on
seeing the change in the same computation.

Each helper records the figures and decisions it used, and what is missing, in the
payslip's collector (`lookup.Collector`); without one, the average daily wage and the
Christmas proportional part stop with the message of what is missing, while the
ordinary salary of the dates counts a missing month as zero, as H3's helper did.
