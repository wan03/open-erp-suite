# Module names

Every module of this repository, with a one-line purpose (see `standards/naming.md`).

| Module                                         | Purpose                                                                                                                            |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `l10n_do_ecf`                                  | Issue Dominican electronic fiscal documents (e-CF) to DGII from invoices, credit and debit notes and vendor bills.                 |
| `l10n_do_dgii_formats`                         | Build DGII's data-sending formats 606, 607, 608 and 609 from posted accounting data.                                               |
| `l10n_do_ecf_receiver`                         | Receive suppliers' e-CF: answer with ARECF, check DGII's status, build draft bills, approve or reject (ACECF).                     |
| `automation_oca_mass_mailing`                  | SMS steps, mailing traces with UTM reporting, and CRM figures for OCA `automation_oca`.                                            |
| `automation_oca_goal`                          | Goals for OCA automations: stop when reached, conversions and revenue with last-touch attribution.                                 |
| `automation_oca_ab_test`                       | A/B tests of email and SMS steps of OCA automations: shares, held participants, winner by metric.                                  |
| `website_seo_structured_data`                  | Describe the business (type, contact, address, hours, returns) to search engines with JSON-LD on the home page.                    |
| `mail_gateway_whatsapp_document`               | WhatsApp templates and replies from any document, with the 24-hour window, consent, statuses and retries.                          |
| `mail_gateway_whatsapp_crm`                    | WhatsApp buttons on leads, quotations and invoices; contacts from leads; leads from new conversations.                             |
| `website_crm_lead_capture`                     | Website lead forms with tags, source and campaign, landing-page UTM without cookies, marketing consent and a honeypot.             |
| `account_bill_receipt_match`                   | Hold vendor bills that charge more than was received on their purchase orders until goods, a credit or a release arrive.           |
| `account_bill_receipt_match_payment_batch`     | Keep vendor bills on receipt hold out of OCA payment orders (auto-installed glue).                                                 |
| `resource_booking_policy`                      | Minimum notice, horizon, buffers, seats per slot and a slot lock for OCA `resource_booking` types.                                 |
| `website_sale_seo`                             | Product offers for search engines, sitemap dates, faster shop images and public caching of shop images.                            |
| `sale_commission_oca_target`                   | Target plans on OCA commissions: period targets, measures, a payout curve, results settled as OCA settlements.                     |
| `account_cutoff_start_end_dates`               | Cut-off entries from invoice lines' start and end dates: prepaid and accrued revenue and expense (port of OCA PR #383, AGPL-3).    |
| `voip_oca_call_log`                            | Calls of the OCA softphone linked to their records: number matching, caller identification, outcome, wrap-up, chatter note.        |
| `voip_oca_crm`                                 | Leads in the OCA softphone: caller identification, lead pop-up, lead from an unknown caller, call counts.                          |
| `resource_booking_question`                    | Questions on OCA `resource_booking` types, the answers on each booking, and the answers in the meeting.                            |
| `l10n_do_ecf_website_sale`                     | Dominican web shop checkout: prices with ITBIS, e-CF 31 or 32 fiscal receipt step, terms checkbox.                                 |
| `l10n_do_mis_reports`                          | NIIF statements and IR-2 annexes A-1/B-1 as MIS Builder templates for the Dominican chart of accounts.                             |
| `currency_rate_update_bcrd`                    | Daily exchange rates from Banco Central de la República Dominicana for OCA's rate updater.                                         |
| `l10n_do_dgii_returns`                         | Compute DGII's monthly IT-1 (ITBIS) and IR-17 (ISR withholdings) returns and post their closing entries.                           |
| `l10n_do_rnc_registry`                         | Local copy of DGII's taxpayer list: RNC and cédula checks, partner names and status, warnings on bills.                            |
| `l10n_do_rnc_registry_dgii_formats`            | Supplier-status warnings from the DGII taxpayer list on `l10n_do_dgii_formats` 606 reports.                                        |
| `stock_barcodes`                               | OCA's barcode scanning screens for transfers and inventory counts, ported to 19.0 here (AGPL-3, survey P1).                        |
| `stock_move_line_qty_picked`                   | Picked quantity on move lines, kept apart from the reserved quantity; needed by `stock_barcodes` (OCA PR #2459, AGPL-3).           |
| `l10n_do_bank_statement_import`                | Sheet-import mappings (templates now, bank layouts later) for Dominican bank statement files.                                      |
| `l10n_do_bank_payment_file`                    | Dominican bank directory (ACH routing, LBTR codes) and the Banesco payment file for OCA payment orders.                            |
| `website_resource_booking`                     | Public booking pages for OCA `resource_booking` types: time zones, booking form, a page to move or cancel, booking emails.         |
| `resource_booking_crm_lead`                    | A lead or opportunity per OCA `resource_booking` booking, with its answers, the visitor's origin and notes on later changes.       |
| `contract_payment_token`                       | Charge a contract's saved payment method when its invoices are issued: retries, holds, emails, portal choice.                      |
| `contract_revenue_report`                      | Monthly recurring revenue of OCA customer contracts: new, expansion, reactivation, contraction, churn, rates.                      |
| `mrp_multi_level_schedule`                     | A period-by-product demand schedule on OCA multi-level MRP: forecasts, plan figures, recompute, ordering.                          |
| `website_sale_contract`                        | Sell OCA contract products in the shop: sign-in, saved payment method, contract and paid first invoice.                            |
| `website_sale_contract_demo_test`              | Test-only: the payment tests of `website_sale_contract`, with the demo and wire transfer providers.                                |
| `automation_oca_whatsapp`                      | WhatsApp template steps in OCA automations: queued, paced sending, statuses, replies, triggers and figures.                        |
| `automation_oca_send_time`                     | Sending windows for OCA automation steps: days and hours, recipient's time zone, best hour from past opens and clicks.             |
| `automation_oca_template`                      | Campaign templates for OCA automations: save, share as files, start from one, three built-in examples.                             |
| `sale_rental`                                  | Rental services on sale orders: out to a rental location, back, extensions, sale of rented items (OCA, ported, AGPL-3).            |
| `rental_base`                                  | Rental orders with their own order type, rental times on lines, and a wizard to change them later (OCA, ported, AGPL-3).           |
| `rental_pricelist`                             | Rental prices by hour, day, week and month with bulk prices; the rented product on order lines (OCA, ported, AGPL-3).              |
| `website_sale_resource_booking`                | OCA's shop booking step, ported here: visitors pick a time for each bookable product before paying (AGPL-3, survey P14).           |
| `payment_btcpayserver`                         | Payment provider for a BTCPay Server store: crypto checkout, signed webhook, refunds (BTCPay team, ported, GPL-3).                 |
| `payment_btcpayserver_flow_test`               | Test-only: `payment_btcpayserver` paid in the shop, on a quotation, on a portal invoice and by payment link.                       |
| `website_helpdesk_mgmt`                        | Public website form that opens helpdesk tickets: public teams only, captcha, per-visitor limit (OCA, ported).                      |
| `helpdesk_mgmt_assign_method`                  | Automatic assignment of new tickets to available team members: turns or balance (OCA, ported, AGPL-3).                             |
| `helpdesk_mgmt_assign_method_hr_holidays`      | No automatic ticket assignment to team members on leave (OCA, ported, AGPL-3).                                                     |
| `payment_binance_merchant`                     | Binance Pay for merchants: orders, webhooks, states, refunds and an optional QR page, on the Community payment framework.          |
| `payment_binance_merchant_places_test`         | Test-only: Binance Pay at every place that takes online payments.                                                                  |
| `l10n_do_payment_binance_merchant`             | Dominican setup for Binance Pay: DGII payment column choice and official notices.                                                  |
| `contract_payment_link`                        | Contracts paid by a payment link emailed with each invoice: reminders, unpaid rule, portal Pay buttons.                            |
| `website_sale_contract_payment_link`           | Contract products sold in the shop without a saved payment method when the contract is paid by link.                               |
| `website_sale_contract_payment_link_demo_test` | Test-only: the payment tests of `website_sale_contract_payment_link`, with wire transfer and demo.                                 |
| `l10n_do_ecf_receiver_import`                  | Import suppliers' e-CF XML files (upload, ZIP, e-mail) into draft bills with the receiver's checks; never answers the supplier.    |
| `website_sale_resource_booking_payment_hold`   | Shop bookings stay held while their online payment is confirmed; staff are told when a payment comes after the release.            |
| `account_crypto_ledger`                        | Crypto assets held by place: exact quantities, lots, cost, policies, remeasurement, gains, entries and reports.                    |
| `account_crypto_conversion`                    | Sells received crypto assets on an exchange by rules, with limits, safety switches, two-person approval and a simulator.           |
| `account_crypto_conversion_kraken`             | Kraken connector for crypto conversions: markets, limit sell orders, fills, errors that never resend, the ledger.                  |
| `account_crypto_reconcile`                     | Statements from BTCPay, Binance Pay, exchanges or CSV files matched against crypto movements, with differences and balances.       |
| `mail_gateway_whatsapp_helpdesk`               | Support tickets from WhatsApp: a number per support team, replies kept on the ticket, the `/soporte` command.                      |
| `rental_return`                                | Rental returns: due moments, overdue list and reminders, damaged and lost items, charges and their invoices, legal settings.       |
| `rental_deposit`                               | Security deposits on rentals: how much, collecting, blocks, receipts, settlement against charges, refunds.                         |
| `rental_deposit_demo_test`                     | Test-only: the online payment and refund tests of `rental_deposit`, with the demo provider.                                        |
| `rental_late_fee`                              | Late-return fee policies by company, category and product; fees at each return, estimates, waivers.                                |
| `l10n_do_ecf_rental`                           | Dominican e-CF for rental charge and deposit invoices; deposit credit notes after 30 days without ITBIS.                           |
| `payment_crypto_receipt`                       | Crypto paid through a payment provider becomes receipts of the crypto sub-ledger, with a retry when it cannot be booked.           |
| `payment_charge_request`                       | Charges from contacts and invoices: a payment link and QR code, a public page for any provider, tracking and reminders.            |
| `payment_charge_request_whatsapp`              | Send a charge's payment link and reminders by WhatsApp, under the WhatsApp module's window, consent and template rules.            |
| `payment_charge_request_sale`                  | Charges from quotations and orders: confirm on payment, advance invoices, assign a payment on account to an order.                 |
| `payment_charge_request_crm`                   | Charges from opportunities: contact from the lead, amount collected, chatter, activity and stage on payment.                       |
| `payment_charge_request_demo_test`             | Test-only: browser tours where a customer pays a charge with the demo and custom providers.                                        |
| `payment_charge_request_ecf_test`              | Test-only: invoices made by charges are valid Dominican e-CF.                                                                      |
| `base_time_parameter`                          | Figures that change on dates, per company, read by date from any model (OCA, ported from 18.0, LGPL-3, survey H2).                 |
| `payroll_rule_time_parameter`                  | Dated figures for OCA payroll's salary rules, valid on the payslip's start date (OCA, ported from 18.0, LGPL-3, survey H2).        |
| `payroll_worked_days_fix`                      | Fixes OCA payroll's worked days (holidays, employment dates), payslip email and refunds' company (LGPL-3, survey H1).              |
| `l10n_do_payroll`                              | Dominican payroll on OCA payroll: figures, decisions, TSS, ISR, entries, pay stub; monthly or fortnightly (AGPL-3, survey H3).     |
| `language_model_provider`                      | Language models the business chooses: providers, legal choices, consent, masking, a request log without content, limits.           |
| `crm_lead_suggestion`                          | A next step, a summary and a draft reply on opportunities, from a language model; a person sends.                                  |
| `language_model_provider_ollama`               | Provider kind for language models on the business's own server, through Ollama's HTTP API.                                         |
| `language_model_provider_openai`               | Provider kind for paid hosted language models through the OpenAI-compatible API, own key.                                          |
| `payroll_portal`                               | Employees' own confirmed payslips in the portal, PDF and email; how long former employees keep access.                             |
| `dms_file_search`                              | Search OCA `dms` files by the text inside them, in the three storage types, within each user's access (survey T6).                 |
| `dms_field`                                    | A document folder inside contacts (and other records), shown to users who may open the record (OCA, ported, AGPL-3).               |
| `account_dms_field`                            | A documents tab on invoices with the invoice's `dms_field` folder, shown to users who may open the invoice (AGPL-3).               |
| `project_dms_field`                            | A documents tab on projects with the project's `dms_field` folder, shown to users who may open the project (AGPL-3).               |
| `fieldservice_worksheet`                       | Worksheet templates copied into OCA field service orders; required answers block completion; report and retention.                 |
| `fieldservice_worker_day`                      | The technician's own orders of the day on a phone: answers, timer and timesheets, materials, signature, offline sending.           |
| `hr_employee_calendar_planning`                | Working times that change by date; fixed so Community's time-off demo data loads (OCA, vendored, AGPL-3, survey V9).               |
| `hr_timesheet_sheet_activity`                  | Reminders to submit and review timesheet sheets, at most one per person and period (OCA, ported, AGPL-3, V10).                     |
| `sign_oca_workflow`                            | Signing workflow on OCA `sign_oca`: legal choices, consent, evidence record with hash chain, integrity checks, safer links.        |
| `sign_oca_workflow_whatsapp`                   | One-time signing codes of `sign_oca_workflow` by WhatsApp, with Meta's delivery status and fallback to e-mail.                     |
| `sale_sign_oca_workflow`                       | Send quotations to sign with the signing workflow; the order keeps the signature and can be confirmed.                             |
| `contract_sign_oca_workflow`                   | Send OCA contracts to sign with the signing workflow; the contract records when it was signed.                                     |
| `payment_btcpay_coins`                         | Bitcoin, Lightning, USDT and Monero as BTCPay coins per place, payment states, reviews of odd payments, webhook hardening.         |
| `payment_btcpay_coins_contract_test`           | Test-only: `payment_btcpay_coins` with contract invoices, donations and sale orders.                                               |
| `payment_btcpayserver_crypto_receipt`          | BTCPay payments to receipts of the crypto sub-ledger, and BTCPay rows for its reconciliation (GPL-3).                              |
| `payment_binance_merchant_crypto_receipt`      | Binance Pay orders to receipts of the crypto sub-ledger, and Binance Pay rows for its reconciliation.                              |
| `pos_online_payment_btcpay`                    | BTCPay coins at the point of sale and self-order: waiting screens, payments without an open order, coins fit for a counter.        |
| `pos_online_payment_btcpay_self_order_test`    | Test-only: `pos_online_payment_btcpay` with self-order online payments (kiosk and phone orders).                                   |
| `pos_online_payment_btcpay_setup_test`         | Test-only: `pos_online_payment_btcpay` with `payment_btcpay_setup` (the crypto notice on the pay page).                            |
| `payment_btcpay_refund`                        | Crypto refunds per coin: BTCPay claim links, refunds sent by hand with the customer's address and proof, no double refund.         |
| `payment_btcpay_refund_setup_test`             | Test-only: `payment_btcpay_refund` with `payment_btcpay_setup` (refund basis and refunds agree).                                   |
| `payment_btcpay_setup`                         | BTCPay setup: connection test with a diagnosis per check, checklist, guide, legal and tax choices, gate before going live.         |
| `sale_payment_btcpay`                          | Crypto payments of online quotations and down payments: no second payment while one confirms.                                      |
| `website_sale_payment_btcpay`                  | Crypto payments in the web shop: coins of the shop place, the payment's status on the order page.                                  |
| `l10n_do_bill_pdf_text`                        | Read Dominican vendor bills from a PDF's text layer into draft bills a person reviews and confirms; never posts.                   |
| `payroll_payment_batch`                        | Net pay of confirmed payslips paid through OCA payment orders, never twice, with approval of changed accounts (AGPL-3, survey H9). |
| `l10n_do_payroll_tss`                          | TSS files AM, AR, NV and RT from confirmed Dominican payslips, checked and kept as filed documents (AGPL-3, H4).                   |
| `l10n_do_payroll_profit_sharing`               | Yearly Dominican profit sharing: pool, caps, split, payment and INFOTEP bonus file (AGPL-3, survey H10).                           |
| `l10n_do_payroll_reports`                      | Dominican payroll register, year to date, employer cost, headcount, IR-3 and IR-13 checks (AGPL-3, H12).                           |
| `l10n_do_payroll_labour_forms`                 | Ministry of Labour staff lists DGT-3, DGT-4 and DGT-5, printable and as spreadsheets (AGPL-3, H14).                                |
| `l10n_do_payroll_termination`                  | Dominican termination: the reason a person chooses, checks, payees, the settlement, late days, documents (AGPL-3, survey H8).      |
| `l10n_do_payroll_vacation`                     | Dominican vacation: yearly days, day counting, pay before the leave, paid once, plan, payout (AGPL-3, statutory pay V1, V2).       |
| `l10n_do_payroll_christmas`                    | Dominican Christmas salary: December run, five-minimum-wage cap, tax limit, leavers, differences (AGPL-3, survey H5).              |
| `l10n_do_payroll_overtime`                     | Dominican overtime: weekly hours sheets, overtime tiers, night, holiday and rest work on payslips (AGPL-3, survey H6).             |
| `hr_appraisal_oca`                             | Employee appraisals; manager feedback hidden until shared, self-assessment until published (OCA 18.0 port, AGPL-3, H13).           |
| `l10n_do_payroll_payment`                      | Dominican salaries paid by Banesco payroll file: net pay, the payslip's cédula, decision DB1 (AGPL-3, survey H9).                  |
| `l10n_do_payroll_portal_test`                  | Test-only: the Dominican pay stub of `l10n_do_payroll` downloaded from the portal of `payroll_portal`.                             |
| `l10n_do_bill_qr`                              | Find DGII's e-CF QR code in suppliers' PDF files and photos, on the company's server, and check it is DGII's own.                  |
| `l10n_do_bill_pdf_text_rnc_registry`           | Supplier names from the local DGII taxpayer list on read vendor bills; create a supplier from the list in one click.               |
