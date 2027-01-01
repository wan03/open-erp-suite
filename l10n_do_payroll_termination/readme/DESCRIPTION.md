The termination of a Dominican employment contract and its settlement, on top of
`l10n_do_payroll`, `l10n_do_payroll_christmas` and `l10n_do_payroll_vacation`. It
covers:

- one record per contract end under **Nómina › Terminaciones**: employee, the date the
  decision was communicated, the termination date, the notice days given, the date the
  Ministry of Labour was informed, the supporting documents and their references;
- the reason of the termination, which only a person chooses: the list shows every
  reason of the Labour Code in the Code's order next to what each one pays, with nothing
  selected; nothing else sets or changes it (not an import, an automated action, another
  module or a default), the record keeps who chose it and when, each change is logged in
  the chatter, and once the record is confirmed the reason cannot change. The module
  never infers fault, cause or justification;
- the fields some reasons need (the ordinal of art. 82, the pension answer for a
  retirement, the judgment, agreement or approval reference) and the payees of a
  worker's death, with their identity document and share;
- the checks before confirming: a termination with notice by the employer during the
  worker's vacation, sick leave or maternity leave is refused; a dismissal, a
  termination with notice by the employer or a resignation for cause not reported to the
  Ministry of Labour within 48 hours gets a warning;
- the work certificate "Certificado de trabajo", which shows only the entry date, the
  exit date, the kind of work and the salary;
- access for payroll officers and managers only, as the payslips of `l10n_do_payroll`:
  other HR users, accountants and employees see no termination, and activities,
  followers and messages of a termination go only to people who may read it;
- the settlement, a payslip "Liquidación RD" made and computed when the record is
  confirmed, and confirmed later by the payroll officer: the salary of the last period
  not paid yet, the notice not given, the severance, the economic assistance of art. 82,
  the Christmas salary of the year less what was already paid of it, the vacation not
  taken (with the days paid in advance and not taken deducted), the days of salary for a
  payment planned after the legal deadline of ten days, and typed agreed amounts, with
  TSS, AFP and ISR as on any payslip. The amounts come only from the reason chosen, the
  dates and the salaries: each line keeps its days, daily value and article for the
  document;
- nothing paid twice: a settlement does not pay again the salary of a confirmed payslip
  or of a vacation pay, the vacation days already paid, a Christmas salary already paid
  or, with `l10n_do_payroll_overtime`, the hours of a sheet already paid; a second
  settlement of the same employee and end is refused, and a regular payslip of the
  period it replaces is refused while it is not confirmed. A settlement reversed can be
  made again, and the record can then take another reason;
- the TSS exit (change `SA`) recorded on the termination date when the settlement is
  confirmed, with the end of the employee's contract; both are undone if the settlement
  is reversed;
- the record follows its settlement: "Liquidada" once it is confirmed, "Pagada" once its
  net pay is reconciled with a payment, with the payment date. Paid after the deadline,
  the record counts the late days and makes their complement;
- the net pay owed to the payees of a worker's death, in their shares;
- the settlement document "Liquidación de prestaciones laborales" and, on request, the
  Christmas salary statement of `l10n_do_payroll_christmas`.

The module stays "Alpha" until the decisions and readings it relies on are reviewed by a
Dominican labour lawyer and an accountant; each company answers the legal decisions with
its own adviser.
