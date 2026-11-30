# Module names

Every module of this repository, with a one-line purpose (see `standards/naming.md`).

| Module                                     | Purpose                                                                                                                  |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| `l10n_do_ecf`                              | Issue Dominican electronic fiscal documents (e-CF) to DGII from invoices, credit and debit notes and vendor bills.       |
| `l10n_do_dgii_formats`                     | Build DGII's data-sending formats 606, 607, 608 and 609 from posted accounting data.                                     |
| `l10n_do_ecf_receiver`                     | Receive suppliers' e-CF: answer with ARECF, check DGII's status, build draft bills, approve or reject (ACECF).           |
| `automation_oca_mass_mailing`              | SMS steps, mailing traces with UTM reporting, and CRM figures for OCA `automation_oca`.                                  |
| `website_seo_structured_data`              | Describe the business (type, contact, address, hours, returns) to search engines with JSON-LD on the home page.          |
| `mail_gateway_whatsapp_document`           | WhatsApp templates and replies from any document, with the 24-hour window, consent, statuses and retries.                |
| `mail_gateway_whatsapp_crm`                | WhatsApp buttons on leads, quotations and invoices; contacts from leads; leads from new conversations.                   |
| `website_crm_lead_capture`                 | Website lead forms with tags, source and campaign, landing-page UTM without cookies, marketing consent and a honeypot.   |
| `account_bill_receipt_match`               | Hold vendor bills that charge more than was received on their purchase orders until goods, a credit or a release arrive. |
| `account_bill_receipt_match_payment_batch` | Keep vendor bills on receipt hold out of OCA payment orders (auto-installed glue).                                       |
