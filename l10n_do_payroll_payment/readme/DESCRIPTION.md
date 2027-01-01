Pays the salaries of Dominican companies from the bank with the Banesco payroll file.
It joins three modules and installs itself when they are all present:
`payroll_payment_batch` (payroll payment orders), `l10n_do_payroll` (Dominican
payslips) and `l10n_do_bank_payment_file` (the Banesco file).

- The Dominican structure's net-pay rule (`DO_NETO`) is marked as the rule whose
  result the employee receives, so its journal item is what payroll orders pay.
- With one journal entry per pay run, each payslip keeps its own net-pay item.
- Decision **DP1** asks how the company knows that salaries may be paid by bank
  transfer: each employee's acceptance, dated on their employee record, or a
  collective agreement or arbitral award whose reference is noted. Nothing is chosen
  for the company; until it answers, payslips are not paid by bank. With individual
  acceptance, an employee who has not accepted by the execution date is left out.
- A payroll order's Banesco file always says `PN` (payroll) in its header, whatever
  the method says; supplier orders keep the method's type.
- Each employee is identified in the file by the identity document stored on the
  payslip when it was confirmed, not by the contact's tax ID; a later change of the
  employee's cédula does not change the file.
- A company setting decides whether the file carries the employees' work email and
  work mobile.
- A salary account without a Dominican account type (savings or current) is left out
  when the order is made, instead of stopping the order later.
- The warning for an execution date on a Sunday or on a public holiday of the
  company's schedule also cites the Labour Code, art. 196.
