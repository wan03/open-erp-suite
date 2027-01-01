The lists the Dominican Ministry of Labour asks employers for, prepared from the
employees' versions, for the user to type or paste in the Ministry's online office:

- **DGT-3, permanent staff list**, for a year: one row per employee whose version in
  force on the reference date (1 January by default) is on a contract type of class
  "permanent", with the columns the Ministry's guide lists (document, name,
  nationality, sex, education level, disability, salary, start date, occupation,
  vacation dates, shift and establishment). It is due by 15 January.
- **DGT-4, changes in the permanent staff list**, for a month: the hires, the exits
  and, for each new version in the month, one row per item it changes (salary,
  occupation and position, shift, transfer to another establishment) with the old and
  the new value. A change of vacation dates is added by hand. It is due five days after
  the month ends.
- **DGT-5, mobile or occasional staff**, for a month: one row per employee on a
  contract type of class "mobile or occasional" with the days of the month worked. It
  is due five days after the month ends.

Each list is a filed document, like the TSS files: it is computed and checked in draft,
where rows can be left out, added or edited (each change records who made it), then
**Generate file** keeps a PDF and an XLSX, both with their SHA-256, and the list can no
longer change. The checks stop the list when an employee has no document or no salary,
and warn about a job without occupation code, a schedule without shift ID, an
establishment ID that is not four digits, a salary with cents, or more than one
vacation period in the year.

The module adds what the lists need and the payroll does not keep yet: the DGT class
of each contract type, the occupation code of each job position, the shift ID of each
working schedule, the establishment ID of each work location, the disability of each
employee, and the company's vacation leave types (on the payroll's setup page).

It makes no upload file for the Ministry's portal: that template is only available
after login, and no public layout exists.

This module is at an early stage ("Alpha").
