Pays the net pay of confirmed payslips from the bank through OCA payment orders
(`account_payment_batch_oca`), so that each salary is ordered exactly once and the
company can show later that it was paid.

- A salary rule is marked **Net pay to the employee**. When a payslip is confirmed,
  the journal item of that rule gets the employee's work contact and a link to the
  payslip: this is the net-pay item, which payments are reconciled with.
- **Pay by bank**, on a pay run or on a selection of payslips, creates a payroll
  payment order with one line per salary account, split as the employee's salary
  distribution says, and lists every payslip it skipped with the reason.
- A net-pay item is never in live orders, held or paid for more than what is still
  owed on it. Supplier orders never include net pay, and net pay in a live order can
  be neither refunded, cancelled nor paid another way.
- The pay run shows how many payslips are paid, partly paid, in orders, held and not
  paid.
