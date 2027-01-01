The termination record of a Dominican employment contract, on top of `l10n_do_payroll`.
This first part covers:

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
  followers and messages of a termination go only to people who may read it.

The settlement (notice, severance, economic assistance, late payment, the settlement
payslip and its document) comes in a later version of this module.

The module stays "Alpha" until the decisions and readings it relies on are reviewed by a
Dominican labour lawyer and an accountant; each company answers the legal decisions with
its own adviser.
