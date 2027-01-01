Nothing to configure: install the module next to OCA's `payroll`.

- Payslips for a period with a holiday of the whole company (a time off on the working
  schedule without an employee) fill their worked days with a `GLOBAL` line: one day
  less of work for each such day, as a negative line when payroll's "leaves positive"
  setting is off. Salary rules can read it as `worked_days.GLOBAL`.
- *Payroll > Employee Payslips*, select payslips, *Actions > Send email with payslip*:
  each email goes to the employee's work contact, with the payslip PDF.
- A payslip of an employee whose version starts or ends inside the period counts only
  the days of that version.

The module depends on Community's `hr_work_entry_holidays`, which gives leave types a
work entry type; that is the case in which the holiday defect happens.
