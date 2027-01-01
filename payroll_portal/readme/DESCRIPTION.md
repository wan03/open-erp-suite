Employees see their own confirmed payslips in the portal, and each business decides,
with a recorded choice, how long a former employee keeps that access.

- A card **Payslips** on the portal home and a page `/my/payslips`: the person's
  confirmed payslips, newest period first, 20 per page, by year, with number, period,
  company (when there are several), type (payslip or refund) and whether it is paid. No
  amount is shown in the list.
- A page for each payslip with its PDF and a download button, and the link between a
  payslip and its refund. The PDF is rendered for that one payslip, never stored and
  never cached.
- Only the payslips of the employee records linked to the logged-in user, confirmed
  and published; any other address answers "not found". Payslips have no share links.
  Nothing changes in the back office: users without a payroll group still cannot read
  payslips.
- Company settings, on **Payroll › Configuration › Payslips in the portal**: publish a
  payslip when it is confirmed or only once it is paid; which PDF report the portal
  gives; an email to the employee when a payslip becomes visible (off by default).
- The first time the employee opens a payslip's PDF is recorded and shown to payroll
  users.

- A refund is shown with the company of the payslip it refunds, and follows that
  company's settings, even when the payroll user who made it was working in another
  company (this comes from `payroll_worked_days_fix`).

The module works for a company of any country and depends only on OCA `payroll`, this
repository's `payroll_worked_days_fix` and Community `portal`.
