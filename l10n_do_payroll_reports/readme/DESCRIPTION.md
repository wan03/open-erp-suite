Reports on the confirmed Dominican payslips, under Payroll > Reports:

- **Payroll register**: one row per payslip of a month or of a pay run, with the
  earnings, the deductions, the net pay and the employer contributions, and a totals
  row. Reversed payslips and their reversals are left out.
- **Year to date by employee**: month by month, from January up to the chosen month, the
  amounts each employee was paid, contributed and had withheld.
- **Employer cost by department**: gross pay and each employer contribution, by
  department, over a range of months.
- **Headcount**: on a date, the employees under contract by department, contract type
  and sex, and the hires and exits of that month.

- **ISR check (IR-3)**: for a month, per employee, the taxable income per payroll and
  per the month's reference TSS file (the latest presented AM or AR, else the latest
  generated one, with a later RT replacing the ISR fields), the ISR withheld, the IR-18
  credit applied and the ISR of DGII's IR-4 sheet, which the user types. A status says
  whether the row matches, has no file, differs (to correct with an AR or an RT), has
  an IR-18 credit (DGII's figure is then higher) or still lacks the IR-4 amount. The
  month's total ISR withheld is there to compare with the IR-3.
- **Yearly check (IR-13)**: for a year, per employee, the twelve monthly statuses and
  the year's taxable income per payroll and per files, exempt income, ISR withheld and
  IR-4 amounts typed.

The IR-4 amounts typed are kept per company, month and employee, with who typed them
and when; a change leaves the previous amount in the record's chatter.

Every report shows only the payslips the reader may open, totals included: a payroll
officer who sees one department sees that department's figures only. Each report can be
shown on screen, downloaded as PDF or downloaded as XLSX.

This module is at an early stage ("Alpha").
