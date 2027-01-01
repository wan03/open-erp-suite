Nothing to configure: install the module next to OCA's `payroll`.

- Payslips for a period with a holiday of the whole company (a time off on the working
  schedule without an employee) fill their worked days with a `GLOBAL` line: one day
  less of work for each such day, as a negative line when payroll's "leaves positive"
  setting is off. Salary rules can read it as `worked_days.GLOBAL`.
- *Payroll > Employee Payslips*, select payslips, *Actions > Send email with payslip*:
  each email goes to the employee's work contact, with the payslip PDF.
- A payslip of an employee whose version starts or ends inside the period counts only
  the days of that version.
- *Refund* on a confirmed payslip makes the refund in the payslip's company, even when
  another company is active. Payslips of several companies refunded together each get
  a refund in their own company.

**Refunds made before this correction.** A refund made before the module was installed
or updated, while another company was active, stays in that other company: nothing is
moved, because its number was taken from that company's sequence and its entry, if
any, was posted there. When the module is installed or updated, the server log lists
each such refund with a warning ("refund(s) belong to another company than the payslip
they refund"), giving the payslip and refund numbers and companies. For each one, the
payroll manager decides with the accountant what to do: for example cancel the refund
(when payroll allows cancelling) and its entry, and refund the payslip again, which now
makes the refund in the right company.

The module depends on Community's `hr_work_entry_holidays`, which gives leave types a
work entry type; that is the case in which the holiday defect happens.
