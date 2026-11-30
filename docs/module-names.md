# Module names

Every module of this repository, with a one-line purpose (see `standards/naming.md`).

| Module                           | Purpose                                                                                                                         |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| `l10n_do_ecf`                    | Issue Dominican electronic fiscal documents (e-CF) to DGII from invoices, credit and debit notes and vendor bills.              |
| `l10n_do_dgii_formats`           | Build DGII's data-sending formats 606, 607, 608 and 609 from posted accounting data.                                            |
| `l10n_do_ecf_receiver`           | Receive suppliers' e-CF: answer with ARECF, check DGII's status, build draft bills, approve or reject (ACECF).                  |
| `automation_oca_mass_mailing`    | SMS steps, mailing traces with UTM reporting, and CRM figures for OCA `automation_oca`.                                         |
| `account_cutoff_start_end_dates` | Cut-off entries from invoice lines' start and end dates: prepaid and accrued revenue and expense (port of OCA PR #383, AGPL-3). |
