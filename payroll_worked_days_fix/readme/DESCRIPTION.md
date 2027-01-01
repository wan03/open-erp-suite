Corrects four defects of OCA's released `payroll` for 19.0 (19.0.1.0.2.8) by
inheritance, until OCA releases the fixes. It is not a fork: uninstall it when they
are released.

1. **A month with a company-wide public holiday can be paid.** With Community's
   `hr_work_entry_holidays` installed, filling a payslip's worked days failed with a
   database error ("null value in column code"), because the holiday has no leave
   type. The holiday is now a worked-days line with code `GLOBAL` and sequence 5, as
   payroll intends. (OCA/payroll issue #344, replaced by PR #345.)
2. **The payslip email reaches the employee.** The *Send payslip by email* template
   now uses its own recipients (the employee's work contact) instead of the record's
   default recipients, which a payslip does not have. The sender is the user's work
   email as an employee, or the user's own address when there is none. A value of the
   template that a user has changed is kept. (OCA/payroll issue #335, replaced by
   PR #336.)
3. **Worked time stops at the employment dates.** The worked days of a payslip count
   only the days on which the employee's version (contract) is in effect, read in the
   time zone of the working schedule. A version not in effect on any day of the period
   gives a `WORK100` line of zero days and hours. (Replaced by OCA/payroll PR #330.)
4. **A refund belongs to the company of the payslip it refunds.** Payroll refunds a
   payslip by copying it, without its company, so a user working in several
   companies gave the refund the company that was active. The refund is now made in
   the payslip's company, whichever company is active: it takes that company's
   number sequence, its structure and journal stay the payslip's, its entry reads
   that company's accounts, and the people of that company see it, in the back
   office and in the portal. Like payroll, the refund joins no pay run. (Issue #340;
   no OCA pull request yet.)

**When to remove it.** The tests in `tests/test_still_needed.py` run released
payroll's own code with these corrections switched off, and pass only while each
defect is still there. After updating the `payroll` pin, run this module's tests
(`run-tests payroll_worked_days_fix`): when a test of that file fails, OCA's release
has that fix, and the matching correction can be removed. When all four fail,
uninstall this module and delete it.
