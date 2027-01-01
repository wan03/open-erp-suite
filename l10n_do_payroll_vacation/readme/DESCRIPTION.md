Vacation for Dominican payroll, on `l10n_do_payroll` and Community Time Off.

It covers:

- the leave type "Vacaciones" (TSS novelty code `VC`), which only the payroll staff
  allocate;
- the yearly entitlement: on each anniversary of the employee's start date a daily job
  gives 14 working days (anniversaries 1 to 4) or 18 (from the 5th), approved at once;
  the job catches up days it missed and never gives the same year twice;
- an opening balance per employee, with a note, recorded by a payroll manager;
- the count of vacation days in working days: Sundays and public holidays never count,
  and a shorter Saturday counts as half a day or a whole day, as the company decides
  (decision D18);
- warnings for vacations acquired more than six months ago and not taken, for a first
  vacation of the service year shorter than a week, and for a minor who splits their
  vacation; warnings never block;
- the yearly vacation plan per company, as PDF or spreadsheet;
- "Pagar vacaciones": an approved vacation is paid once, before it starts, on an
  off-cycle payslip "Pago de vacaciones" (which also pays the salary of the period up to
  the day before the vacation) or on a regular payslip; the regular payslips then take
  the vacation days out of the paid time, period by period;
- the daily rate: the ordinary monthly salary ÷ 23.83, and, when the employee had
  commissions or other variable ordinary pay, the rule the company chose (decision
  D19);
- days paid and then not taken, because the vacation was shortened or cancelled, are
  used first by the next vacation pay;
- unused vacation on termination, with the proportional part of the year in progress
  as the company decides (decision D20), as the pay item `DO_VAC_NOD` a settlement
  payslip uses, posted to account 61010400 as the vacation pay. The days of a vacation
  approved for after the termination date and not paid are paid out; the days paid in
  advance are not paid again.

It adds two small hooks to `l10n_do_payroll`: the leave types whose days come out of the
paid time, and the days of a leave that stay paid (the public holidays inside a
vacation).
