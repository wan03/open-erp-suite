# Module names

Every module of this repository, with a one-line purpose (see `standards/naming.md`).

| Module                        | Purpose                                                                                                            |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| `l10n_do_ecf`                 | Issue Dominican electronic fiscal documents (e-CF) to DGII from invoices, credit and debit notes and vendor bills. |
| `l10n_do_dgii_formats`        | Build DGII's data-sending formats 606, 607, 608 and 609 from posted accounting data.                               |
| `l10n_do_ecf_receiver`        | Receive suppliers' e-CF: answer with ARECF, check DGII's status, build draft bills, approve or reject (ACECF).     |
| `automation_oca_mass_mailing` | SMS steps, mailing traces with UTM reporting, and CRM figures for OCA `automation_oca`.                            |
| `stock_barcodes`              | OCA's barcode scanning screens for transfers and inventory counts, ported to 19.0 here (AGPL-3, survey P1).        |
