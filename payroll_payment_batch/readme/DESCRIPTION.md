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
- When a payslip is corrected (refunded and confirmed again), the refund is offset
  against the original and then against the corrected payslip, so the employee is
  paid the difference only. Money an employee owes after a correction is shown, not
  recovered automatically.
- Cancelling an order after its file was generated asks whether the file reached the
  bank. If it did, or nobody knows, each line's amount is held until a payroll manager
  releases it or confirms it paid, with a reason.
- Every file generated is recorded (number, checksum, size, count, total, user,
  moment); generating again shows the earlier ones.
- A payment the bank rejected can be marked as such; its net pay becomes payable again.
- A confirmed order waits for approval by a user of the group **Approve payroll
  payments** other than the one who confirmed it (a company setting). The approver
  sees, without amounts, every salary account that differs from what the employee was
  last paid to, and ticks that they reviewed them. Any later change of an account or
  line voids the approval; the file can be generated and the order marked uploaded
  only while it is approved.
