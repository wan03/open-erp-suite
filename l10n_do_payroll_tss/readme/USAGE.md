Setup, by the payroll manager:

- **Payroll › Configuration › TSS payrolls**: the payrolls the company has in SUIR, each
  with its key. Installing the module creates `001` "Nómina principal" for each
  Dominican company. A contract version can name another one.
- On the employee, for workers registered with a passport only: the names and surnames
  as the TSS has them. On the contract version: the TSS income type (empty means `0001`).
- **Payroll › Configuration › Dominican payroll settings**, group "TSS file settings":
  the encoding and line end of the files. Each change is logged.
- **Payroll › Configuration › Legal decisions**: the answers to DT1–DT5, which the files
  ask for when they need them.

Each month, by a payroll officer:

1. Confirm every payslip of the month.
2. Open **Payroll › Filings › TSS files** and create a document. The form proposes the
   AM while its window is open and the AR after it; an RT also needs the tick saying
   the TSS payment notice of the period is paid.
3. **Compute** gathers one line per employee from the confirmed payslips; **Check**
   lists every error and warning; **Generate file** writes the file once, if there is
   no error; **Download** gives it back, byte for byte.
4. An NV proposes one line per hire, exit, salary change and reported time off of the
   month (leave types with a TSS change code). While it is a draft, a payroll officer
   can leave a line out, add one for any employee or change its dates and amounts; the
   line keeps what was proposed and who changed it. Without a confirmed payslip of the
   month, the amounts are projected from the wage and the month's AM replaces them.
5. After uploading it to SUIR, a payroll manager marks it presented, with the date and
   the reference. A generated document never changes: to correct it, use **Create
   correction**, which makes a new draft; a document never presented can be discarded
   with a reason.
