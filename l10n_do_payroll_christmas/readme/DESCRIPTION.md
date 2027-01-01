The Christmas salary of the Dominican Labour Code (the "regalía pascual", Labour Code
arts. 219 to 222), on top of `l10n_do_payroll`:

- the structure "Salario de Navidad RD", with the pay items "Salario de Navidad"
  (`DO_NAV`) and "Salario de Navidad adicional" (`DO_NAV_EXTRA`), exempt from ISR and
  outside the TSS and INFOTEP bases;
- the amount: one twelfth of the ordinary salary the employee earned in the calendar
  year, from confirmed payslips and the salary history; on a Christmas payslip, the
  months from its pay date's month on that have no confirmed regular payslip count at
  the wage in force, so that it can be paid before December's salary is earned;
- the cap of five minimum wages, with decision D11 saying which minimum wage; D11 is
  asked only when the cap could change the amount;
- an amount above the legal one, typed on the payslip or, for a whole run, "Pagar la
  doceava parte sin tope"; decision D12 says whether what exceeds one twelfth of the
  year's ordinary salary is taxable (line `DO_NAV_GRAV`, ISR withheld as for the rest of
  the month);
- the December run, "Nómina › Navidad › Nómina de Navidad": the employees whose
  Christmas salary is due, with the year's ordinary salary, the projected months, the
  twelfth, the cap and the amount;
- employees who leave: decision D13 says whether their Christmas salary is paid with the
  settlement or in December; the "Constancia de salario de Navidad" is the written
  statement of the amount owed at the end of the contract;
- a warning when the pay date is after 20 December, and one Christmas salary per
  employee and year: a second Christmas payslip, or a settlement that would pay it
  again, is refused;
- after December's payslip, the Christmas salary recomputed with the salary actually
  paid: "Nómina › Navidad › Diferencias" lists each difference; a positive one is paid
  with a complement, a negative one is never deducted;
- the entries: the Christmas salary debits 61010200 "Regalía Pascual" and net pay
  credits 21010600 with the employee as partner.

The legal readings that the official sources leave open are decisions that each company
answers with its own adviser; the module stays "Alpha" until a Dominican labour lawyer
and an accountant have reviewed them.

## For the termination module

- `hr.employee.l10n_do_christmas_salary(year, date_to=None, pay_date=None, payslip=None,
  collector=None, lookup_day=None)` gives the Christmas salary of a year (the ordinary
  salary, the projected months, the twelfth, the cap and its option, the amount); a
  settlement calls it with `date_to` = T and `payslip` = the settlement, without pay
  date, so nothing is projected;
- `hr.employee._l10n_do_christmas_payslips(year)` and `_l10n_do_christmas_paid(year)`
  give what the employee was already paid for the year. A payslip with a line `DO_NAV`,
  `DO_NAV_EXTRA` or `DO_NAV_GRAV` is refused (N-E1) when another confirmed payslip paid
  the same year, unless it is marked as complement (`l10n_do_christmas_complement`).
