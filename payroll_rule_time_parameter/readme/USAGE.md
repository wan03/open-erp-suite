1. Go to *Payroll > Configuration > Rule Parameters* and create a parameter: a code
   (for example `TSS_CAP`), its type, and one line per version with the date from
   which it is valid and its value.
2. In a salary rule written in Python, read it with
   `payslip.rule_parameter("TSS_CAP")`. The payslip gets the version valid on its
   start date, for its own company.
3. When the figure changes, add a version with the new start date. Payslips of earlier
   periods keep the earlier value.

A company may have its own parameter with the same code: its payslips use it, and the
other companies keep the shared one (a parameter without a company). If no version is
valid on the payslip's date, computing the payslip stops with an error that names the
parameter; it never uses zero instead.

The *Help* page of the salary rule form lists the ways to call `rule_parameter`.
