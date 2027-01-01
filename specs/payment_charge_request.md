---
module: payment_charge_request
status: ready
spec_session: c3dce7f1-a243-40f6-b35a-700c74820cc7
date: 2026-12-31
---

# Charges: ask a customer to pay from an opportunity, a quotation, an invoice or a contact (payment_charge_request)

## Purpose

A salesperson talking to a customer, often on a phone, wants to say "here is how to pay"
without first building an order. From an opportunity, a quotation or sales order, a
customer invoice or a contact, they enter an amount, a currency and what it is for, see
a preview, and get a link and a QR code. They copy the link, send it by email, or send
it by WhatsApp. The customer opens a public page, picks one of the business's enabled
payment methods (card, transfer, crypto or any other provider installed), and pays. The
salesperson and the opportunity see what happened: sent, opened, paid, partly paid,
expired, cancelled, refunded. Accountants get a payment that is booked correctly and a
clear way to the fiscal invoice.

The module knows **no provider**. It works through Community's payment framework
(`payment`, `account_payment`), so any provider module that follows that framework (the
ones in Community, the BTCPay Server port, Binance Pay, a Dominican card acquirer later)
is offered on the page without changes here.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"**Community**" marks behaviour that Odoo Community 19.0 already has and that our
modules rely on without re-implementing it. Section and requirement numbers are this
spec's own.

User-visible texts are given in Spanish, as users with a Spanish language see them. The
English source strings in the code are the implementer's choice; the module's `es.po`
MUST render the Spanish texts given here. Where a text is given in quotes, tests check
it exactly (after placeholders are filled).

## Terms

| Term                  | Meaning                                                                                                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Charge                | One request to a customer to pay one amount, kept as a record (`payment.charge.request`, our design). Shown to users as "Cobro".     |
| Source                | The record the charge was started from: a contact, an opportunity, a quotation or sales order, or a customer invoice.                |
| Document charge       | A charge whose source is a customer invoice or a quotation or sales order, or a charge later assigned to an order (R64).             |
| Charge without order  | A charge from a contact, or from an opportunity without choosing one of its quotations. Its payment is a payment on account (§0.3).  |
| Customer              | The contact asked to pay (`res.partner`). The transaction and the payment are made in their name.                                    |
| Link                  | `<base URL>/cobro/<key>`: the public page of one charge.                                                                             |
| Key                   | The random, unguessable part of the link (R30).                                                                                      |
| Transaction           | A Community `payment.transaction` started from the charge's page.                                                                    |
| Collected             | The sum of the charge's transactions in state `done` that are not refunds (in the charge's currency).                                |
| Refunded              | Community refund transactions of the charge in state `done` (as positive amounts), plus external refunds recorded under R83.         |
| Net                   | Collected − refunded.                                                                                                                |
| In progress           | The sum of the charge's transactions in state `pending` or `authorized`.                                                             |
| Payable now           | Amount − net − in progress, never below 0.                                                                                           |
| Shared                | The salesperson sent the link by email or WhatsApp, copied it, or showed its QR code (R20).                                          |
| Charge invoice policy | The company's choice of what fiscal document follows a payment that no invoice covers (section E). Shown as "Factura de los cobros". |
| Accounting contact    | The user named in the company settings to receive accounting tasks of charges (R101); the charge's salesperson when none is named.   |

---

## 0. What exists, the choice made, and the plan

### 0.1 What Community 19.0 already gives (read from the source, §2 of the sources)

- **Payment links (Community).** A wizard (`payment.link.wizard`) builds a URL for any
  record that implements `_get_default_payment_link_values`. Generic records get
  `/payment/pay?amount=…&currency_id=…&partner_id=…&company_id=…&access_token=…`. Sales
  orders get their portal page with a `payment_amount`. Invoices get their portal page
  with `move_id`, `amount` and a `payment_token`. The token is an HMAC of the partner,
  the amount and the currency, so the amount cannot be changed without breaking it.
- **What payment links lack**, for this issue:
  - nothing is stored: there is no record of who was asked for what, when, or whether it
    was opened or paid;
  - the generic link carries the partner's, currency's and company's database ids in the
    URL, never expires, and stays valid after payment (the same amount can be paid
    again);
  - there is no QR code, no email or WhatsApp sending from the wizard, no reminder;
  - there is no link for opportunities or contacts with tracking, and a generic link's
    payment is not tied to any opportunity.
- **Transactions and payments (Community).** When a transaction reaches `done`,
  post-processing (`account_payment`) creates and posts an `account.payment` in the
  provider's journal, for the transaction's commercial partner. If the transaction has
  invoices, the payment is reconciled with them. With no invoice, the payment stays open
  on the customer's receivable account: an outstanding credit that Community offers on
  the customer's later invoices.
- **Orders (Community `sale`).** A transaction linked to a quotation confirms it when
  the amount paid reaches the order's prepayment. If the global setting "automatic
  invoice" (`sale.automatic_invoice`) is on, a done transaction also creates the order's
  invoice: a down-payment invoice when the order is partly paid, the final invoice when
  fully paid; both are posted and reconciled.
- **Refunds (Community).** A payment created by a transaction can be refunded through
  the provider when the provider supports it (`support_refund`: none, full only,
  partial). A refund is a child transaction with operation `refund`.
- **Providers (Community).** Which providers a page offers is decided by
  `_get_compatible_providers`: enabled or test state, the company, published (for
  visitors), the customer's country, the maximum amount and the currency.

OCA 19.0 has no payment-request or payment-link module (OCA/account-payment,
OCA/bank-payment, OCA/sale-workflow, OCA/crm and OCA/e-commerce were listed). OCA's
`sale_advance_payment` (sale-workflow, AGPL-3) registers manual advance payments on a
sales order from a journal; it has no online payment and no public page.

### 0.2 What should a charge create? The options compared

The money must end in the right accounts, a fiscal document must exist when the law
needs one, and nothing fiscal may be issued for money that never arrives. The Dominican
e-CF module of this repository (`specs/l10n_do_ecf.md`, section D3) already handles
deposit invoices of orders and the deductions on the balance invoice.

| Option                                                             | Accounting                                                                    | Fiscal document                                                                                     | Works for                    | Verdict                                                                       |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- | ---------------------------- | ----------------------------------------------------------------------------- |
| A. Pay an existing invoice                                         | Payment reconciled with the invoice (Community).                              | Already issued (the invoice).                                                                       | invoices                     | **Used** for invoice sources.                                                 |
| B. Pay a quotation or order (transaction linked to the order)      | Community confirms at the prepayment; payment on account or invoiced (below). | Community's down-payment or final invoice, which `l10n_do_ecf` D3 supports; or none, see section E. | quotations and orders        | **Used** for order sources.                                                   |
| C. Create a down-payment invoice first, then send its link         | Clean once paid.                                                              | A fiscal document is issued **before** any money arrives; an unpaid one needs a credit note.        | confirmed orders only        | Rejected: burns fiscal numbers and declares tax on money that may never come. |
| D. Payment on account, no document (transaction linked to nothing) | Payment on the customer's receivable: an outstanding credit (Community).      | None at payment. Needs a path to an invoice.                                                        | contacts, opportunities      | **Used** for charges without order, with section E for the invoice.           |
| E. OCA `sale_advance_payment`                                      | Manual advance payment tied to an order.                                      | None.                                                                                               | orders, manual payments only | Not used: no online flow, AGPL-3, and B already covers orders.                |
| F. Community payment link as is                                    | As A, B or D.                                                                 | As A, B or D.                                                                                       | records with a link          | Not used as the link: no record, no expiry, ids in the URL (§0.1).            |

### 0.3 Decision

A charge is its own record. Its page creates Community transactions, and **each
transaction is linked to the charge's source document when there is one**, so Community
does the accounting it already does well:

| Source                                | Transaction linked to | What Community does when it is done                                                    | Then (this spec)                                                                                        |
| ------------------------------------- | --------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Customer invoice                      | the invoice           | posts a payment and reconciles it with the invoice                                     | nothing fiscal to do                                                                                    |
| Quotation or sales order              | the order             | confirms the quotation when the prepayment is reached; invoices if automatic invoicing | if no invoice was made, the charge invoice policy applies (section E)                                   |
| Contact, or opportunity without order | nothing               | posts a payment on account (outstanding credit)                                        | the charge invoice policy applies (section E); the payment can also be assigned to an order later (R64) |

The charge invoice policy is a **company setting with no default**: the law is open to
interpretation here (section E), so the business chooses, and the choice is recorded.

### 0.4 What this spec assumes of related work

Five issues run at the same time. This spec does not specify any of them. It assumes:

- **A1. Providers** (the BTCPay Server port `payment_btcpayserver`, Binance Pay, and any
  future one) are ordinary Community providers: transactions are created by Community's
  `_create_transaction`, the provider updates them through `_set_pending`,
  `_set_authorized`, `_set_done`, `_set_canceled` or `_set_error`, and Community's
  post-processing creates the payment in the provider's journal.
- **A2. Prices are in the charge's currency.** A provider that takes crypto quotes its
  own rate at payment time and reports the transaction in the charge's currency. A
  provider that only accepts some currencies lists them in `available_currency_ids`; the
  page then hides it for other currencies (Community). If the crypto-coin spec makes
  coins Community currencies (`res.currency`), a charge in such a currency works the
  same way.
- **A3. One transaction, one amount.** A transaction marked `done` was paid for its
  recorded amount. How a provider treats an underpaid or overpaid crypto invoice (error,
  cancel, or `done` with the amount received) is the provider spec's choice. This module
  counts whatever `done` transactions say (Q9).
- **A4. Provider-side expiry** (a crypto quote valid for some minutes) is independent of
  the charge's expiry. When the provider cancels its invoice, the transaction is
  cancelled and the customer can start again from the charge's page.
- **A5. Holding or converting received crypto** is accounting in the provider's journal
  and belongs to its own spec. This module only reads Community's transaction and
  payment.
- **A6. WhatsApp** is the repository's `mail_gateway_whatsapp_document` as specified in
  `specs/mail_gateway_whatsapp_document.md` (composer from any `mail.thread` record,
  service window, consent, templates). `mail_gateway_whatsapp_crm` is not needed by the
  bridge, and does not conflict with it.
- **A7. The issue list also names "the spec for a Charge action on opportunities,
  quotations and contacts"**: that is this spec.

### 0.5 Modules and implementation steps

| Step | Module (technical name)            | Depends on                                                    | Licence | What it holds                                                                                                                                    | Can run at the same time as |
| ---- | ---------------------------------- | ------------------------------------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------- |
| 1    | `payment_charge_request`           | `account_payment`, `sales_team`, `portal`, `mail`             | LGPL-3  | Charge record, wizard from contacts and invoices, public page, tracking, reminders, email, section E for charges without order, refunds, rights. | (first)                     |
| 2    | `payment_charge_request_sale`      | step 1, `sale`                                                | LGPL-3  | Charges from quotations and orders; section E for orders; assigning a payment on account to an order (R64).                                      | 4                           |
| 3    | `payment_charge_request_crm`       | step 2, `sale_crm`                                            | LGPL-3  | Charges from opportunities, amount collected, opportunity chatter and activity, stage on payment.                                                | 4                           |
| 4    | `payment_charge_request_whatsapp`  | step 1, `mail_gateway_whatsapp_document`; `auto_install` True | AGPL-3  | Send the link and reminders by WhatsApp.                                                                                                         | 2, 3, 5, 6                  |
| 5    | `payment_charge_request_demo_test` | steps 1–3, `payment_demo`, `payment_custom`                   | LGPL-3  | Test-only: the browser tours where a customer pays (as `website_sale_contract_demo_test` does).                                                  | 4, 6                        |
| 6    | `payment_charge_request_ecf_test`  | step 2, `l10n_do_ecf`                                         | LGPL-3  | Test-only: invoices made by charges are valid e-CF (acceptance tests 80–82).                                                                     | 3, 4, 5                     |

- Each step is one issue. Steps 2–6 need step 1 merged. Step 3 needs step 2.
- All modules: version `19.0.1.0.0`, author "open-erp-suite contributors",
  `development_status` "Alpha", `readme/` and tests as `AGENTS.md` asks.
- `payment_charge_request_whatsapp` is AGPL-3 because `mail_gateway_whatsapp_document`
  is (`standards/licences.md`). Steps 1, 2, 3, 5 and 6 depend on LGPL-3 modules only.
- Names: none uses "Odoo" or an Enterprise app name; the `payment_` prefix follows
  Community's payment family, the suffixes follow OCA's `<base>_<glue>` style. No OCA
  module of these names exists (§0.1). The first implementation PR adds the rows to
  `docs/module-names.md` (Q8).
- Model tests use Community's test helpers (`odoo.addons.payment.tests.common`), whose
  dummy provider needs no network. Tours that pay need a provider with a browser form,
  so they live in step 5 with `payment_demo` and `payment_custom`, which steps 1–3 do
  not depend on.

### 0.6 Users and roles

No new security group (our design). Charges use Community's sales and invoicing groups.

| Role                       | Community group                            | May                                                                                                                                                                    |
| -------------------------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Salesperson, own documents | `sales_team.group_sale_salesman`           | charge from contacts, opportunities, orders and invoices they can read; see, share, remind, extend, renew the link of, and cancel **their** charges; ask for a refund. |
| Salesperson, all documents | `sales_team.group_sale_salesman_all_leads` | the same on every charge of their companies.                                                                                                                           |
| Sales administrator        | `sales_team.group_sale_manager`            | the same, plus the sales settings of section M and a team's stage on payment (R92).                                                                                    |
| Invoicing user             | `account.group_account_invoice`            | read every charge of their companies; charge from contacts and invoices; refund (R80–R83); make the invoice of a charge (R63).                                         |
| Accounting administrator   | `account.group_account_manager`            | the charge invoice policy (R55) and the accounting contact (R101).                                                                                                     |
| Customer                   | none (public visitor)                      | open the link, pay, see the result.                                                                                                                                    |

---

## A. Creating a charge

- **R1. Where the action is.** A "Cobrar" button opens the charge wizard from:
  1. the contact form (`res.partner`), for any contact, company or person (step 1);
  2. the customer invoice form, when the move is an `out_invoice`, posted, with
     `payment_state` `not_paid` or `partial` and an amount due above 0 (step 1);
  3. the quotation and sales order form, when the order is in state `draft`, `sent` or
     `sale` and its total minus Community's `amount_paid` is above 0 (step 2);
  4. the opportunity form (`crm.lead`, type opportunity, active, not won or lost) (step
     3).

  The button is shown only to users who may create charges (section L). It never appears
  on vendor bills, credit notes, cancelled orders or leads of type `lead`.

- **R2. The wizard's fields** (labels in Spanish):

  | Field                       | Rule                                                                                                                                                                  |
  | --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | "Cliente"                   | Required. Default from the source (R3). Read-only for invoice and order sources.                                                                                      |
  | "Pedido" (opportunity only) | Optional: one of the opportunity's orders (Community `order_ids`) in state `draft`, `sent` or `sale`. Default: that order when there is exactly one, else empty (R4). |
  | "Monto"                     | Required, > 0, rounded to the currency. Default from the source (R5).                                                                                                 |
  | "Moneda"                    | Required. The document's currency, read-only, for invoice and order sources. Otherwise any active currency, default the company's currency.                           |
  | "Concepto"                  | Required, at most 200 characters, shown to the customer. Default from the source (R3).                                                                                |
  | "Vence"                     | Optional date and time, in the user's time zone. Default: now + the company's default validity (R100), empty when that is 0. Must be in the future.                   |
  | "Permitir pagos parciales"  | Boolean, default off (our design). When on, "Pago mínimo" appears: optional, > 0 and ≤ the amount.                                                                    |
  | "Métodos de pago"           | Optional list of providers to offer; empty means every compatible provider (R41). Only providers of the charge's company, in state enabled or test, can be chosen.    |
  | "Sin recordatorios"         | Boolean, default off: no automatic reminder for this charge (R72).                                                                                                    |

- **R3. Defaults from the source** (our design):

  | Source             | "Cliente"                                                    | "Concepto"                                                    | Company                                                            |
  | ------------------ | ------------------------------------------------------------ | ------------------------------------------------------------- | ------------------------------------------------------------------ |
  | Contact            | the contact                                                  | empty                                                         | the user's current company, or the contact's company if it has one |
  | Opportunity        | its customer; see R6 when it has none                        | the opportunity's name                                        | the opportunity's company, else the user's current company         |
  | Quotation or order | the order's invoice address (Community `partner_invoice_id`) | "Cotización S00010" (draft or sent) or "Pedido S00010" (sale) | the order's company                                                |
  | Invoice            | the invoice's customer                                       | "Factura INV/2027/00001"                                      | the invoice's company                                              |

  An opportunity with a chosen "Pedido" behaves as an order source for amount, currency
  and customer, and stays linked to the opportunity (R90).

- **R4.** On an opportunity, choosing "Pedido" changes "Monto", "Moneda" and "Cliente"
  to the order's defaults; clearing it restores the opportunity's.

- **R5. Default and maximum amount.** Other open charges of the same document are those
  not cancelled, not expired and not paid; their payable-now amounts are _reserved_.
  1. Invoice: default and maximum = amount due − reserved.
  2. Order: maximum = total − Community `amount_paid` − reserved. Default: when the
     order is a quotation that requires online payment (Community `require_payment`),
     its prepayment (Community `_get_prepayment_required_amount`) − `amount_paid`, if
     above 0; otherwise the maximum.
  3. Contact or opportunity without order: no default (empty), no maximum.

  An amount above the maximum blocks the wizard with "El monto supera el saldo pendiente
  de %(documento)s (%(saldo)s)." When the maximum is 0 or less: "No queda saldo por
  cobrar en %(documento)s."

- **R6. Opportunity without customer.** The wizard shows "Se creará un contacto a partir
  de esta oportunidad." and "Cliente" is empty and read-only. When the link is created
  (R10), the module calls Community's
  `crm.lead._handle_partner_assignment(create_missing=True)` and uses the new contact.
  When the opportunity has neither a contact name, a company name nor an email, the
  wizard is blocked with "Indique el nombre del cliente en la oportunidad antes de
  cobrar." (same approach as `mail_gateway_whatsapp_document` R62).

- **R7. Checks that block the wizard** (each with its message):
  1. an expired quotation (Community `is_expired`): "La cotización está vencida.";
  2. a customer belonging to another company than the charge's (Community
     `_can_partner_pay_in_company` is false): "Este contacto pertenece a otra
     compañía.";
  3. no compatible provider for this customer, amount and currency (R41): "Ningún método
     de pago acepta este cobro (moneda %(moneda)s, cliente de %(país)s). Revise los
     métodos de pago de la compañía.";
  4. a charge that is not an invoice charge while the company has not chosen its charge
     invoice policy (R55): "Antes de cobrar sin factura, un administrador de
     contabilidad debe elegir en Ajustes cómo se facturan los cobros.";
  5. "Vence" in the past: "La fecha de vencimiento ya pasó.";
  6. "Pago mínimo" above "Monto": "El pago mínimo no puede superar el monto.".

- **R8. Information lines** (not blocking, our design), shown above the preview:
  - order source, quotation requiring payment, amount ≥ remaining prepayment: "Este pago
    confirmará la cotización.";
  - order source, quotation requiring payment, amount below it: "Este pago no alcanza el
    anticipo requerido; la cotización no se confirmará.";
  - another open charge exists for the same document or customer: "Ya hay %(n)s cobro(s)
    abiertos para este cliente." with a link to them;
  - a provider in test state is among those offered: "Hay métodos de pago en modo de
    prueba: no cobran dinero real.".

- **R9. The preview.** The wizard's "Vista previa" step shows the same block the
  customer will see at the top of the page (R42 items 1–5), built by the same template,
  and the names of the payment methods that will be offered (R41) for the full amount.
  Buttons: "Atrás" (back to the fields) and "Crear enlace".

- **R10. Creating the link.** "Crear enlace" creates the charge in state "Creado"
  (`issued`), with a new reference from a per-company sequence `COB/<year>/<5 digits>`
  (for example `COB/2027/00001`), a new key (R30), the salesperson = the current user,
  the time zone = the user's, the base URL = the source record's Community
  `get_base_url()` (so a company's website domain is used), and the source. It posts on
  the charge and as an internal note on the source "Cobro %(ref)s creado por %(monto)s."
  (for example "Cobro COB/2027/00001 creado por RD$ 5,900.00."). The salesperson follows
  the charge. The wizard moves to its "Compartir" step (R20).

- **R11. After creation**, only these fields can be changed on a charge: "Vence" (R26),
  "Vendedor", "Sin recordatorios". Amount, currency, customer, concept, partial payments
  and methods are fixed: a different request is a new charge (our design: the customer
  must pay what they were shown).

## B. Sharing: link, QR code, email, WhatsApp

- **R20. The "Compartir" step** (also reachable later from the charge's "Compartir"
  button) shows:
  1. the link, with a copy button (Community `CopyClipboardChar` widget);
  2. a QR code of the link, 300 × 300 pixels, made by Community's
     `ir.actions.report.barcode('QR', link)`, with a "Ver en grande" button that opens
     it alone, full screen, to show the customer's phone camera;
  3. "Enviar por correo" (R21) and, with step 4 installed, "Enviar por WhatsApp" (K);
  4. "Listo", which closes the dialog and opens the charge.

  Copying the link or opening "Ver en grande" marks the charge **shared** with the
  channel "Enlace" (our design: the module cannot see where a copied link goes, so the
  copy counts). Shared sets the share time (first time only), adds the channel to the
  charge's channels, and changes "Creado" to "Enviado" (R50).

- **R21. Email.** "Enviar por correo" opens Community's mail composer on the charge with
  the template "Cobro: solicitud de pago" (R102) and the customer as recipient. Sending
  marks the charge shared with channel "Correo". The button is disabled, with the hint
  "El cliente no tiene correo electrónico.", when the customer has none.
- **R22. The email** is written in the customer's language. It says who is charging
  (company name), the concept, the amount, the expiry when set, and has a "Pagar ahora"
  button and the link in plain text. It does not include the QR code (Q6).
- **R26. Changing the expiry.** A user who may write the charge can change "Vence" while
  the charge is not `paid`, `partly_refunded`, `refunded` or `cancelled`. The new value
  must be empty or in the future (R7.5). The state is recomputed (R50), so an expired
  charge becomes payable again, and a note records the old and new expiry.

## C. The public page

- **R30. The key.** 32 random bytes from Python's `secrets.token_urlsafe(32)` (43
  characters), unique, indexed. It is the only thing in the link: no amount, currency,
  customer, company or database id appears in the URL. "Generar nuevo enlace"
  (salesperson) replaces the key; the old link then behaves as unknown (R32). It is
  refused on paid, refunded and cancelled charges.
- **R31. Route.** `GET /cobro/<key>`: public, no account needed (`auth='public'`). It
  works for visitors and for signed-in users alike; a signed-in user sees the same page
  and pays for the charge's customer, not for themselves (our design).
- **R32. Unknown key.** Any key that does not match a charge returns HTTP 404 with the
  same generic page whatever the key ("Este enlace no es válido."). The response does
  not depend on whether the key ever existed.
- **R33. Headers.** Every response of `/cobro/…` carries `Cache-Control: no-store`,
  `Referrer-Policy: no-referrer` and `X-Robots-Tag: noindex, nofollow`, and the HTML has
  `<meta name="robots" content="noindex, nofollow">`. The routes are not in the sitemap.
- **R34. No customer data.** The page's HTML and the JSON answers of R43–R45 contain
  none of the customer's name, email, phone, address, tax id, or other documents or
  charges. The page shows the charge's company, never the customer (Q1). What a
  provider's own form asks the payer is that provider's matter.
- **R35. Language.** The page uses the customer's language when it is installed, else
  the company's website default, else `es_419` or `es` when installed, else English.

- **R41. Methods offered.** The page offers the providers returned by Community's
  `_get_compatible_providers` for the charge's company, customer, payable-now amount and
  currency, as a visitor sees them (so only published providers), restricted to the
  charge's "Métodos de pago" when that list is not empty. Payment methods within them
  come from Community's `_get_compatible_payment_methods`. Saved payment methods
  (tokens) are never listed and saving one is never offered (our design: the payer may
  not be the customer).

- **R42. What the page shows**, top to bottom:
  1. the company's logo and name, and its public email and phone when set ("who is
     charging");
  2. the reference and the concept ("for what"), and, for document charges, the
     document's number ("Cotización S00010", "Factura INV/2027/00001");
  3. the amount with currency ("RD$ 5,900.00"); for a charge with payments, "Pagado:"
     and "Pendiente:" with the net and the payable-now amounts;
  4. the expiry when set: "Vence el 06/01/2027 a las 18:00 (hora de
     America/Santo_Domingo)" in the charge's time zone;
  5. a banner "Modo de prueba: este pago no es real." when an offered provider is in
     test state;
  6. the state block of R44, or Community's payment form (`payment.form` template) for
     the payable-now amount.

  The page fits a 360-pixel-wide screen without horizontal scrolling.

- **R43. Partial payments.** When the charge allows them, an amount field "Monto a
  pagar" precedes the payment form, prefilled with payable now. The customer may enter
  any amount between the minimum and payable now; the minimum is "Pago mínimo", or
  payable now when that is smaller, or 0.01 in the currency when "Pago mínimo" is empty.
  Out of range: "El monto debe estar entre %(min)s y %(max)s." Charges without partial
  payments show no amount field.

- **R44. State block** (our wording), shown instead of the payment form:

  | Charge state (R50)                   | Text                                                                           |
  | ------------------------------------ | ------------------------------------------------------------------------------ |
  | paid, partly refunded, refunded      | "Este cobro está pagado. Gracias."                                             |
  | payable now is 0 and in progress > 0 | "Recibimos su pago y se está confirmando. No hace falta pagar de nuevo."       |
  | cancelled                            | "Este cobro fue anulado. Si tiene dudas, contacte a %(compañía)s."             |
  | expired with payable now > 0         | "Este cobro venció el %(fecha)s. Pida un nuevo enlace a %(compañía)s."         |
  | no provider offered (R41)            | "No hay métodos de pago disponibles para este cobro. Contacte a %(compañía)s." |

  When payable now > 0 and some payment is in progress, the form is shown with the line
  "Hay un pago de %(monto)s en proceso." above it.

- **R45. Starting a payment.** The page's form posts to `POST /cobro/<key>/pagar` (JSON,
  public, CSRF-protected like Community's transaction route), not to Community's
  `/payment/transaction`. The route:
  1. finds the charge by key, else 404 (R32);
  2. refuses, with the matching text of R44, a charge that is cancelled, expired, or
     whose payable now is 0;
  3. accepts only the keys Community's `_validate_transaction_kwargs` allows plus
     `amount` for partial-payment charges; any other key is refused (HTTP 400);
  4. takes the amount from the charge (payable now), or the posted `amount` checked
     against R43 for partial-payment charges; takes the currency, the customer and the
     company from the charge, never from the request;
  5. refuses a provider or payment method not offered by R41 (HTTP 400);
  6. creates the transaction through Community's `_create_transaction` with flow
     `direct` or `redirect`, tokenization off, the reference prefix = the charge's
     reference, the charge on the transaction, and the source document (R46);
  7. returns Community's processing values. The landing route is `/cobro/<key>`.
- **R46. Links on the transaction.** Every transaction keeps its charge
  (`charge_request_id`). An invoice charge's transaction gets that invoice in
  `invoice_ids`; an order charge's transaction gets that order in `sale_order_ids` (step
  2). Charges without order link nothing else.
- **R47. Opened.** The page sends one `POST /cobro/<key>/visto` (no body, JSON) from its
  script after loading. The route answers 204 and counts an opening unless:
  1. the request comes from a signed-in internal user (the salesperson's own preview);
  2. its `User-Agent` contains, case-insensitively, one of the words in the system
     parameter `payment_charge_request.ignored_user_agents`, default
     `bot,crawler,spider,preview,facebookexternalhit,meta-externalfetcher,whatsapp,telegrambot,slackbot,discordbot,twitterbot,linkedinbot,skypeuripreview`.

  Counting sets the first opening time (first time only), the last opening time, and
  adds 1 to the opening count. The first counted opening posts "El cliente abrió el
  enlace de pago." on the charge with subtype "Cobro abierto" (R71). No IP address or
  user agent is stored (our design). Link previews, which fetch the page without running
  its script (sources §4), therefore do not count.

## D. Paying: what gets created

- **R48. Community does the accounting.** When a transaction of a charge reaches `done`,
  Community's post-processing creates the payment (and, for orders, confirms and maybe
  invoices, §0.1). This module never creates `account.payment` records itself and never
  changes Community's journal entries.
- **R49. On every state change** of a transaction of a charge, after Community's own
  handling of it (post-processing included, when Community runs it), the module
  recomputes the charge's amounts and state (R50), posts the messages of R71, applies
  section E to a `done` transaction, then runs the hooks of step 3 (R91, R92). A failure
  in these steps never undoes the payment: they run in a savepoint after Community's own
  post-processing, and an error is logged and turned into an activity for the accounting
  contact with the error text (our design).

## E. The fiscal document of payments that no invoice covers

**The question.** A charge without order, and an order charge when Community's automatic
invoicing is off, leave a payment with no invoice. Whether a fiscal document must be
issued when such money is collected is open to interpretation in the Dominican Republic,
and other countries differ:

- DGII's official answer to a question of May 2026 (help forum, marked as the official
  solution, citing Reglamento 293-11, Art. 7): ITBIS falls due at the first of
  invoicing, full or partial collection, or delivery of the service, so a partial
  collection needs a document with fiscal value. The same answer says only a formal
  consultation gives a binding ruling. (Sources §3.)
- DGII staff's answer to a question of February 2025 (help forum, not marked as the
  solution) says the invoice of an advance is delivered when the service is performed.
  (Sources §3.)
- Community's own default is a payment on account with no document (§0.1, sources §1).

So the business chooses, and the module records who chose and when (our design).

- **R55. The setting** "Factura de los cobros" (company, field `charge_invoice_policy`),
  in the Invoicing settings, group "Cobros". It is empty at installation. Values, each
  with its source shown under it on the settings form:

  | Key          | Label                                             | What happens to a `done` transaction no invoice covers                                                                       | Source shown on the form                                                                                                                  |
  | ------------ | ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
  | `auto_post`  | "Facturar y validar al recibir el pago"           | an invoice is created, posted and reconciled with the payment (R57)                                                          | "DGII, respuesta oficial a una consulta de mayo de 2026 (Reglamento 293-11, art. 7): el cobro parcial o total genera el ITBIS."           |
  | `auto_draft` | "Crear la factura en borrador al recibir el pago" | the same invoice is created as a draft, with an activity for the accounting contact; posting it reconciles the payment (R58) | "Diseño propio: igual que la anterior, con revisión antes de emitir."                                                                     |
  | `manual`     | "Facturar más tarde (pago a cuenta)"              | nothing is created; the payment stays on account, with an activity for the salesperson (R59)                                 | "DGII, respuesta a una consulta de febrero de 2025: el anticipo se factura al prestar el servicio. Comportamiento estándar de Community." |

  Below the choices, always visible: "Consulte a su contador. Solo una consulta formal a
  la DGII da una respuesta vinculante." Only accounting administrators can change the
  setting. Invoicing users can read it.

- **R56. The choice is recorded.** Each change writes a history line (our design):
  company, old value, new value, user, time. The settings form shows the last line as
  "Elegido por %(usuario)s el %(fecha)s" and a link to the history. History lines cannot
  be edited or deleted by anyone but the superuser. While the setting is empty, R7.4
  blocks charges other than invoice charges.

- **R57. `auto_post`.** For a `done` transaction of a charge, after Community's
  post-processing, when the transaction has no invoice (`invoice_ids` empty):
  1. **charge without order**: create a customer invoice for the customer, in the
     transaction's currency, dated the payment's date, in the company's default sales
     journal, with one line: the product of R60, quantity 1, label = the charge's
     concept and reference, the product's taxes mapped by the customer's fiscal
     position, and a price such that the invoice total equals the transaction amount
     exactly (Community's `account.tax._reduce_base_lines_to_target_amount`, as down
     payments do). Post it, reconcile the transaction's payment with it, and link it to
     the charge and the transaction;
  2. **order charge, order confirmed**: create the invoice Community's automatic
     invoicing would create for this transaction (`_invoice_sale_orders`: a down-payment
     invoice of the transaction amount when the order is not fully paid, the final
     invoice when it is), post it and reconcile it. `l10n_do_ecf` section D3 then
     applies to it like to any Community down payment;
  3. **order charge, quotation not confirmed** (the amount was below the prepayment): no
     invoice, because Community invoices only confirmed orders; an activity for the
     salesperson "Pago recibido en una cotización sin confirmar: confirme el pedido y
     facture el anticipo." (Q3).

  One invoice per transaction: partial payments get one invoice each.

- **R58. `auto_draft`.** As R57 items 1 and 2, but the invoice stays a draft, the
  payment stays on account, and the accounting contact gets the activity "Revise y
  valide la factura del cobro %(ref)s.". When an invoice linked to a charge is posted,
  the module reconciles it with that charge's unreconciled payments, oldest first, up to
  the invoice's amount due (our design). R57.3 applies unchanged.
- **R59. `manual`.** Nothing is created. The salesperson gets the activity "Cobro
  %(ref)s recibido sin factura: facture o asígnelo a un pedido." on the charge (charges
  without order), or nothing (order charges: the order already shows "to invoice").
- **R60. The charge product.** Company setting "Producto de los cobros sin pedido"
  (`charge_product_id`), required before R57.1/R58 can run. The module creates a service
  product "Pago anticipado de cliente" with **no tax** and sets it on every company at
  installation. The settings form shows its taxes, and when it has none the warning
  "Este producto no tiene impuestos: las facturas de cobros sin pedido no llevarán
  impuestos." (our design: the module does not pick a tax, because the tax depends on
  what is sold; some goods and services are exempt from ITBIS). When R57.1 runs without
  a product, no invoice is made and the accounting contact gets "Falta el producto de
  los cobros sin pedido en Ajustes.".
- **R61. Community's automatic invoicing wins for orders.** When
  `sale.automatic_invoice` is on, Community invoices and posts order payments itself
  (§0.1), so R57.2 and R58 find an invoice and do nothing for orders. The settings group
  shows, while that option is on and the policy is not `auto_post`: "La facturación
  automática de Ventas está activa: los pagos de pedidos se facturan y validan al
  recibirse, sea cual sea esta opción." (step 2).
- **R62. Invoice failures.** If creating or posting the invoice raises an error (for
  example a check of `l10n_do_ecf` refuses the customer's data), the payment stays
  recorded, any created invoice stays a draft, and the accounting contact gets the
  activity "No se pudo facturar el cobro %(ref)s: %(error)s". The charge's state is not
  affected.
- **R63. "Crear factura".** On a charge without order whose net is above what its
  invoices already cover, invoicing users see "Crear factura". It creates the draft
  invoice of R57.1 for net − invoiced and opens it. Posting it reconciles as R58.
- **R64. "Asignar a un pedido"** (step 2). On a charge without order that has a net
  above 0 and no invoice, a salesperson may pick an order of the same company,
  commercial customer and currency, in state `draft`, `sent` or `sale`. The module adds
  the order to the `sale_order_ids` of the charge's `done` transactions, so it counts in
  the order's `amount_paid` (Community), sets the charge's order, and posts on both. The
  payment stays on account; Community offers it as an outstanding credit on the order's
  invoices. Nothing is confirmed or invoiced automatically (our design).

## F. Status tracking

- **R50. State** (stored, recomputed on every event of R49, R47, R20, R26, R80–R83, and
  by the hourly job of R73). The first row that matches wins:

  | Order | Condition                              | State (key)       | Label                  |
  | ----- | -------------------------------------- | ----------------- | ---------------------- |
  | 1     | collected > 0 and refunded ≥ collected | `refunded`        | "Reembolsado"          |
  | 2     | collected > 0 and refunded > 0         | `partly_refunded` | "Reembolsado en parte" |
  | 3     | net ≥ amount                           | `paid`            | "Pagado"               |
  | 4     | net > 0                                | `partial`         | "Pagado en parte"      |
  | 5     | cancelled                              | `cancelled`       | "Anulado"              |
  | 6     | expiry set and now > expiry            | `expired`         | "Vencido"              |
  | 7     | opened at least once (R47)             | `opened`          | "Abierto"              |
  | 8     | shared (R20, R21, K)                   | `sent`            | "Enviado"              |
  | 9     | otherwise                              | `issued`          | "Creado"               |

  Besides the state, the charge shows the flags "Pago en proceso" (in progress > 0),
  "Vencido" (expired, also on partly paid charges), "Pagado de más" (net > amount, R84)
  and "Pagado tras anular" (R85).

- **R51. Amounts** shown on the charge, in its currency: "Monto", "Cobrado", "En
  proceso", "Reembolsado", "Neto", "Pendiente" (payable now). Plus, for the opportunity
  (R90), the net in company currency: each transaction converted at the rate of its
  payment's date (Community `_convert`).
- **R52. Dates** kept: created, first shared and channels ("Enlace", "Correo",
  "WhatsApp"), first and last opening and the count, first payment, paid in full,
  cancelled (with user and reason), last reminder and the count.
- **R53. Lists.** The charge list and kanban views show reference, customer, concept,
  amount, net, state (badge), expiry and salesperson. Filters: "Mis cobros", "Abiertos"
  (issued, sent, opened, partial), "Pagados", "Vencidos", "Con pago en proceso",
  "Cobrados sin factura" (net > 0, no invoice covers it), "Pagados de más". Group by
  state, salesperson, customer, month of creation. A menu "Cobros" sits under Sales ›
  Orders (step 2) and under Invoicing › Customers (step 1).

## G. Reminders and who is told

- **R70. Followers.** The salesperson follows the charge from creation, and a new
  salesperson when "Vendedor" changes. The customer is never added as a follower (our
  design: emails to the customer are explicit, R21, R72, R74).
- **R71. Messages and subtypes.** Each event posts on the charge with its own subtype,
  so users choose what notifies them (Community subtypes, default noted):

  | Event                             | Text on the charge                                                   | Subtype (default for followers) | Note on the source |
  | --------------------------------- | -------------------------------------------------------------------- | ------------------------------- | ------------------ |
  | first counted opening (R47)       | "El cliente abrió el enlace de pago."                                | "Cobro abierto" (off)           | no                 |
  | transaction pending or authorized | "Pago de %(monto)s en proceso con %(método)s."                       | "Pago en proceso" (off)         | no                 |
  | transaction done, charge partial  | "Pago recibido: %(monto)s con %(método)s. Pendiente: %(pendiente)s." | "Pago recibido" (on)            | yes                |
  | transaction done, charge paid     | "Cobro pagado: %(monto)s con %(método)s."                            | "Cobro pagado" (on)             | yes                |
  | transaction cancelled or error    | "Pago no completado con %(método)s: %(motivo)s"                      | "Pago no completado" (off)      | no                 |
  | expired (R73)                     | "El cobro venció sin pago completo."                                 | "Cobro vencido" (on)            | yes                |
  | cancelled (R80)                   | "Cobro anulado por %(usuario)s. Motivo: %(motivo)s"                  | note                            | yes                |
  | refund done (R81–R83)             | "Reembolso de %(monto)s registrado."                                 | "Reembolso" (on)                | yes                |

  "Note on the source" means an internal note on the contact, opportunity, order or
  invoice with the same text prefixed by the charge's reference. %(método)s is the
  payment method's name, else the provider's.

- **R72. Automatic reminders** by email (our design). Company settings (R100):
  "Recordatorios automáticos" (default on), "Días después del envío" (a comma-separated
  list of whole days, default `3`), "Días antes del vencimiento" (default `1`, 0 = off).
  A reminder is **due** when now ≥ first share time + n × 24 h for an n of the list not
  yet used, or now ≥ expiry − d × 24 h and the before-expiry reminder was not sent. A
  due reminder is sent when all hold:
  1. the setting is on and the charge's "Sin recordatorios" is off;
  2. the state is `sent`, `opened` or `partial`, and the charge is not expired;
  3. in progress is 0;
  4. the customer has an email;
  5. no reminder was sent to this charge in the last 20 hours.

  Several due reminders give one email. Sending uses the template "Cobro: recordatorio"
  (R102), posts it on the charge, and counts it. A reminder that is not sent because of
  item 3 or 5 stays due; one blocked by items 1, 2 or 4 is dropped.

- **R73. The job.** An hourly scheduled action "Cobros: vencimientos y recordatorios"
  marks expired charges (R50 row 6, posting R71's message and, when the company setting
  "Actividad al vencer" is on (default on), the activity "Cobro %(ref)s vencido sin
  pago." for the salesperson), then sends due reminders.
- **R74. Customer receipt.** When a transaction of a charge reaches `done` and the
  company setting "Enviar recibo al cliente" is on (default on), the customer gets the
  email "Cobro: recibo de pago" (R102) with the amount, method, date, reference, and
  what is still pending. Order charges skip it, because Community's `sale` already
  emails the customer about order payments.
- **R75. Manual reminder.** "Enviar recordatorio" on the charge opens the mail composer
  with the reminder template, for states `sent`, `opened`, `partial` and `expired`.
  Sending counts as a reminder.
- **R76. Activity on payment.** When a charge becomes `paid` and the company setting
  "Actividad al cobrar" is on (default on), the salesperson gets the Community "To-Do"
  activity "Cobro %(ref)s pagado: dar seguimiento." due today, on the opportunity when
  the charge has one (R90), else on the charge.

## H. Cancel, refund, over- and late payment

- **R80. "Anular".** Possible only when net = 0 and in progress = 0, on states `issued`,
  `sent`, `opened` and `expired`. It asks an optional reason, sets cancelled with user,
  time and reason, posts R71, and the page shows R44. Otherwise: "No se puede anular un
  cobro con pagos recibidos o en proceso." Draft transactions already started stay as
  Community left them (R85).
- **R81. "Reembolsar"** (invoicing users). Lists the charge's posted payments that
  Community allows to refund (`amount_available_for_refund` > 0, the provider's
  `support_refund` not `none`); choosing one opens Community's refund wizard for it. The
  refund is a Community child transaction; when `done`, R50 counts it.
- **R82. "Solicitar reembolso"** (salespeople without the invoicing group): asks an
  amount (≤ net) and a reason, and creates the activity "Reembolso solicitado:
  %(monto)s. Motivo: %(motivo)s" for the accounting contact. It changes no amount.
- **R83. "Registrar reembolso externo"** (invoicing users), for refunds made outside the
  provider (common with crypto, A3): pick a posted outbound customer payment
  (`account.payment`, `payment_type` outbound, `partner_type` customer, same commercial
  customer and company) and an amount ≤ both the payment's amount and the net. The
  module stores a refund line (charge, payment, amount, date, user). A payment's refund
  lines across charges cannot exceed its amount.
- **R84. Over-payment.** When net > amount (two payments raced, A3), the charge shows
  "Pagado de más" and the accounting contact gets "Cobro %(ref)s pagado de más por
  %(exceso)s: revise el reembolso.".
- **R85. Late payment.** A transaction that reaches `done` on a cancelled or expired
  charge is still counted. A cancelled charge also gets the flag "Pagado tras anular"
  and the accounting contact gets "Pago recibido en el cobro anulado %(ref)s.".
- **R86. Refunds and invoices.** When a refund is recorded (R81, R83) on a charge whose
  payments are reconciled with a posted invoice, the accounting contact gets "Reembolso
  en el cobro %(ref)s: revise si corresponde una nota de crédito." No credit note is
  made automatically (our design).
- **R87. Invoice paid elsewhere.** When an invoice charge's invoice reaches
  `payment_state` `paid` or `in_payment` by other means and the charge has net = 0 and
  in progress = 0, the charge is cancelled with the reason "Factura pagada por otra
  vía." (our design). The same holds for an order charge whose order's `amount_paid`
  reaches its total.

## I. Opportunities (step 3)

- **R90. Charges of an opportunity** are those created from it and those created from an
  order whose `opportunity_id` is it (the charge keeps the opportunity at creation). The
  opportunity form shows:
  1. a smart button "Cobros" with the number of charges and the sum of their net in the
     company currency (R51), opening the charges;
  2. the field "Cobrado" (same sum), under the expected revenue, shown when it is not 0;
  3. on the kanban card, "Cobrado %(monto)s" when it is not 0;
  4. the notes of R71 in its chatter and the activity of R76.

  The list view gets an optional column "Cobrado" and the filter "Con cobros abiertos".

- **R91. Collected amount** is stored on the opportunity (`charge_amount_collected`,
  company currency) and recomputed when one of its charges changes amounts.
- **R92. Stage on payment** (setting, our design). Each sales team has "Etapa al cobrar"
  (`charge_paid_stage_id`, a CRM stage of the team or of no team; empty by default =
  off). When a charge of an opportunity first becomes `paid`, and the opportunity is
  active, of type opportunity, not lost, and in the team:
  1. if the stage's sequence is greater than the current stage's, the opportunity moves
     to it, with the note "Etapa cambiada a %(etapa)s por el cobro %(ref)s.";
  2. if the stage is a won stage (`is_won`), the move is made through Community's
     `action_set_won` (our design: Community's won logic runs);
  3. otherwise nothing changes (never backwards).

  Only sales administrators can set it.

## J. Quotations and orders (step 2)

- **R95.** Step 2 adds R1.3, R3 for orders, R5.2, R7.1, R8, R46 for orders, R57.2, R58,
  R61, R64, R87 for orders, a smart button "Cobros" on the order form with the count and
  the net, and the menu of R53.
- **R96.** Community's own "generate a payment link" action stays as it is (Q13).

## K. WhatsApp (step 4)

- **R97. The button.** With step 4 installed, the "Compartir" step and the charge form
  show "Enviar por WhatsApp" to users of `mail_gateway.gateway_user` when at least one
  WhatsApp gateway of the charge's company (or of no company) exists. It opens the
  WhatsApp composer of `mail_gateway_whatsapp_document` (its R10–R16) **on the charge**,
  with the customer as recipient. The composer's own rules apply unchanged: the 24-hour
  window, consent and approved templates.
- **R98. Message.** When the window is open, the free text is prefilled with "Hola
  %(nombre)s, le enviamos el enlace para pagar %(concepto)s por %(monto)s: %(enlace)s"
  in the customer's language. When it is closed, a template is needed. Templates for
  charges are WhatsApp templates on the model `payment.charge.request`; their field
  variables can use the charge's fields, including "Enlace de pago" (`public_url`) and
  "Monto" (`amount_display`, the formatted amount). Demo data adds one draft template in
  Spanish: "Hola {{1}}, puede pagar {{2}} por {{3}} aquí: {{4}}", bound to the
  customer's name, the concept, the formatted amount and the link.
- **R99. Shared by WhatsApp.** When the message's gateway notification is sent (it has a
  WhatsApp message id and is not in exception), the charge is marked shared with the
  channel "WhatsApp" and a note goes to the source: "Cobro %(ref)s enviado por
  WhatsApp.". Replies of the customer follow `mail_gateway_whatsapp_document` R42 and
  land on the charge.
- **R99a. Reminders by WhatsApp.** Company settings (step 4): "Canal de los
  recordatorios" (`email`, `whatsapp`, `both`; default `email`) and "Plantilla de
  WhatsApp para recordatorios" (an approved template on the charge model). With
  `whatsapp` or `both`, a due reminder (R72, items 1–3 and 5) is also sent with that
  template through the company's gateway when the WhatsApp module would allow it
  (consent, approved template, a number). With `whatsapp`, a reminder that WhatsApp
  refuses is sent by email instead (if the customer has one).

## L. Rights and multi-company

- **R100a. Access rights** (our design):

  | Model                      | Salesperson (own) | Salesperson (all) | Sales admin | Invoicing user | Accounting admin |
  | -------------------------- | ----------------- | ----------------- | ----------- | -------------- | ---------------- |
  | Charge: read               | own (rule)        | all               | all         | all            | all              |
  | Charge: create             | yes               | yes               | yes         | yes            | yes              |
  | Charge: write (R11 fields) | own               | all               | all         | all            | all              |
  | Charge: delete             | no                | no                | no          | no             | no               |
  | Policy history: read       | no                | no                | no          | yes            | yes              |
  | External refund line       | read own          | read all          | read all    | create, read   | create, read     |

  "Own" means the charge's salesperson or its creator is the user. Charges are never
  deleted; they are cancelled (R80). Creating a charge from a source needs read access
  to that source (Community record rules apply, so a salesperson with own documents only
  can charge only their opportunities and orders).

- **R100b. Buttons.** "Reembolsar", "Registrar reembolso externo" and "Crear factura"
  need `account.group_account_invoice`, checked in the methods too (an access error
  otherwise). "Anular", "Generar nuevo enlace", "Enviar recordatorio" and changing
  "Vence" need write access to the charge.
- **R100c. Companies.** A charge belongs to one company (R3). A record rule limits
  charges to the user's allowed companies. Its sequence, settings, providers, journals,
  invoice policy and branding are that company's. A user cannot create a charge in a
  company they are not allowed in.
- **R100d. Public routes** run with superuser rights only on the charge whose key
  matches and on the records Community's payment form needs; they never read another
  charge.

## M. Settings

- **R100.** Company settings, in the Invoicing settings, group "Cobros" (our design):

  | Setting                              | Field                                | Default               | Who can change                 |
  | ------------------------------------ | ------------------------------------ | --------------------- | ------------------------------ |
  | "Factura de los cobros"              | `charge_invoice_policy`              | empty                 | accounting administrator (R55) |
  | "Producto de los cobros sin pedido"  | `charge_product_id`                  | the module's product  | accounting administrator       |
  | "Vigencia por defecto (días)"        | `charge_default_validity_days`       | 7 (0 = no expiry)     | sales administrator            |
  | "Recordatorios automáticos"          | `charge_reminder_auto`               | on                    | sales administrator            |
  | "Días después del envío"             | `charge_reminder_days`               | `3`                   | sales administrator            |
  | "Días antes del vencimiento"         | `charge_reminder_before_expiry_days` | 1                     | sales administrator            |
  | "Enviar recibo al cliente"           | `charge_customer_receipt`            | on                    | sales administrator            |
  | "Actividad al cobrar"                | `charge_paid_activity`               | on                    | sales administrator            |
  | "Actividad al vencer"                | `charge_expired_activity`            | on                    | sales administrator            |
  | "Responsable contable de los cobros" | `charge_accounting_user_id`          | empty (= salesperson) | accounting administrator       |

  Community's settings form is open to administrators only; a user changes a setting
  there when they are both an administrator and in the group named (the same approach as
  `specs/l10n_do_ecf.md` R139).

- **R101. Accounting contact.** Activities "for the accounting contact" go to
  `charge_accounting_user_id` when set, else to the charge's salesperson.
- **R102. Email templates** (module data, Spanish, our wording), on the charge model:
  "Cobro: solicitud de pago", "Cobro: recordatorio", "Cobro: recibo de pago". Each one
  shows the company, the concept, the amount and the link (receipt: no link, the amount
  paid and what is pending), and is translated through the module's `es.po`.

---

## Data

All names are proposals (our design); the implementer may rename within
`standards/naming.md`, keeping the meaning.

**`payment_charge_request`**

- `payment.charge.request` (new; `mail.thread`, `mail.activity.mixin`):
  - `name` (reference, R10), `company_id`, `partner_id` (customer), `user_id`
    (salesperson), `description` (concept), `amount`, `currency_id`, `expiry_date`
    (datetime, UTC), `tz`, `allow_partial`, `min_partial_amount`, `provider_ids`
    (many2many `payment.provider`), `no_reminders`;
  - source: `source_model` (char) and `source_id` (many2one_reference), `invoice_id`
    (many2one `account.move`);
  - `access_key` (char 43, unique, indexed; readable by users who can read the charge),
    `base_url`, `public_url` (computed);
  - `transaction_ids` (one2many `payment.transaction`), `payment_ids` (computed),
    `refund_line_ids`, `charge_invoice_ids` (many2many `account.move`, invoices made by
    or linked to the charge);
  - amounts (R51): `amount_collected`, `amount_in_progress`, `amount_refunded`,
    `amount_net`, `amount_payable`, `amount_net_company` (stored); `amount_display`
    (formatted, for templates);
  - `state` (R50, stored, indexed), flags `is_expired`, `is_overpaid`,
    `paid_after_cancel`;
  - dates (R52): `shared_date`, `share_channels` (char list or many2many to a small
    channel model), `first_open_date`, `last_open_date`, `open_count`,
    `first_payment_date`, `paid_date`, `cancel_date`, `cancel_user_id`, `cancel_reason`,
    `last_reminder_date`, `reminder_count`, `reminders_used` (which day offsets were
    used).
- `payment.charge.refund` (new): `charge_id`, `payment_id` (`account.payment`),
  `amount`, `date`, `user_id`.
- `payment.charge.policy.change` (new): `company_id`, `old_value`, `new_value`,
  `user_id`, `change_date`.
- `payment.transaction` (extends): `charge_request_id` (many2one, indexed).
- `account.move` (extends): `charge_request_ids` (inverse of `charge_invoice_ids`).
- `res.company` (extends): the fields of R100; `res.config.settings` related fields.
- `res.partner` (extends): smart button count of charges.
- `ir.sequence` per company (`COB/%(year)s/`, padding 5), product "Pago anticipado de
  cliente" (service, no tax), mail templates (R102), subtypes (R71), scheduled action
  (R73), system parameter (R47).
- Wizard `payment.charge.request.wizard` (transient) with the fields of R2 and a step
  field (`form`, `preview`, `share`).

**`payment_charge_request_sale`**: `sale_order_id` on the charge; transaction link to
orders (Community `sale_order_ids`); smart button on `sale.order`.

**`payment_charge_request_crm`**: `lead_id` on the charge; `charge_amount_collected` and
`charge_count` on `crm.lead`; `charge_paid_stage_id` on `crm.team`.

**`payment_charge_request_whatsapp`**: company fields of R99a; demo template (R98).

## Screens

- **Wizard** (dialog; full screen on phones as Community dialogs are): step "Datos"
  (R2), step "Vista previa" (R9, R8), step "Compartir" (R20). One column; on a phone
  every field and button is reachable without horizontal scrolling.
- **Charge form**: header buttons by state: "Compartir", "Enviar por correo", "Enviar
  por WhatsApp" (step 4), "Enviar recordatorio", "Generar nuevo enlace", "Anular",
  "Crear factura", "Asignar a un pedido" (step 2), "Reembolsar", "Registrar reembolso
  externo", "Solicitar reembolso"; state bar `issued → sent → opened → partial → paid`
  (others shown when reached); flags as badges; the amounts block; tabs "Pagos"
  (transactions with provider, method, amount, state, payment), "Facturas",
  "Reembolsos", "Seguimiento" (dates of R52); chatter.
- **Charge list and kanban** (R53); the kanban is the default view on phones.
- **Public page** (R42–R44).
- **Settings**: group "Cobros" (R55, R60, R61, R100).
- Opportunity, order, invoice and contact forms: "Cobrar" button and "Cobros" smart
  button.
- No Enterprise screen, wording or icon is used. Icons are Font Awesome icons that
  Community ships (`fa-qrcode`, `fa-money`).

---

## Acceptance tests

### Common data

All data is fictional. Time is frozen at **2027-01-04 10:00 America/Santo_Domingo**
(14:00 UTC) unless a test says otherwise. Users' time zone: America/Santo_Domingo.
Language of all users and customers: Spanish (`es_419`), with the module's translation
loaded.

- **Company A** "Muebles Coral SRL", RNC `199000072`, country Dominican Republic,
  currency DOP, email `ventas@coral.test`, phone `+1 809 555 0100`. Sales tax "ITBIS
  18%" (18 %, price excluded). Bank journal "Banco Coral". Default validity 7 days,
  other settings at their defaults, charge invoice policy **empty** unless stated.
- **Company B** "Coral Export LLC", country United States, currency USD.
- Currency USD active, rate on 2027-01-04: 1 USD = 60.00 DOP.
- Users:

  | User         | Companies | Groups                                                                |
  | ------------ | --------- | --------------------------------------------------------------------- |
  | Rosa Ventas  | A         | sales, own documents                                                  |
  | Luis Ventas  | A         | sales, own documents                                                  |
  | Marta Jefa   | A         | sales administrator; WhatsApp agent (step 4 tests)                    |
  | Carlos Conta | A         | invoicing user                                                        |
  | Ana Admin    | A, B      | accounting administrator, settings administrator, sales administrator |

- Customers (company A or no company):

  | Customer         | Tax id          | Email             | Phone           | Country |
  | ---------------- | --------------- | ----------------- | --------------- | ------- |
  | Hotel Brisa SRL  | RNC `199000082` | pagos@brisa.test  | +1 809 555 0101 | DO      |
  | Coral Client Inc | none            | ap@client.test    | none            | US      |
  | Juan Pérez       | none            | juan@cliente.test | +1 829 555 0102 | DO      |
  | Lucía Gómez      | none            | none              | none            | DO      |

- Product "Mesa de comedor", 10,000.00, ITBIS 18 %, invoicing policy "ordered". The
  module's product "Pago anticipado de cliente" is given ITBIS 18 % in company A for
  every test except test 34.
- Providers of company A (Community's test helpers; no network):
  - **P-Tarjeta**: enabled, published, journal "Banco Coral", no currency or country
    restriction, `support_refund` partial (the dummy provider of `payment.tests.common`
    with refund support set in the test; `payment_demo` in step 5's tours);
  - **P-Transfer**: Community's wire transfer (`payment_custom`) in step 5; in model
    tests, a dummy provider whose transactions are set to `pending`;
  - **P-Cripto**: enabled, published, `available_currency_ids` = USD only,
    `support_refund` none;
  - **P-Prueba**: test state, published.
  - Company B has **P-B**, enabled, published.
- "Pay with P" in a model test means: call `POST /cobro/<key>/pagar` as a visitor with P
  and then set the created transaction `done` with Community's `_set_done()` and run
  `_post_process()`.

### A. Creating

1. **(R1, R2, R3, R10)** Rosa opens Juan Pérez and clicks "Cobrar". The wizard shows
   Cliente = Juan Pérez, Moneda = DOP, Concepto empty, Vence = 2027-01-11 10:00. Ana
   first sets the policy to `manual`. Rosa enters 5,900.00, "Juego de sillas
   (anticipo)", goes to the preview, and clicks "Crear enlace". A charge
   `COB/2027/00001` exists: state `issued`, amount 5,900.00 DOP, salesperson Rosa, a key
   of 43 characters, link `https://<base>/cobro/<key>`; Juan Pérez's chatter has the
   note "Cobro COB/2027/00001 creado por RD$ 5,900.00."; Rosa follows the charge.
2. **(R7.4, R56)** With the policy empty, the same steps stop at "Crear enlace" with
   R7.4's message, and no charge exists. From a posted invoice the charge is created
   (test 4).
3. **(R7.3, R41)** Rosa charges Juan Pérez 50.00 USD with "Métodos de pago" = P-Cripto
   only: allowed. With currency DOP and methods = P-Cripto only, the wizard shows
   "Ningún método de pago acepta este cobro (moneda DOP, cliente de República
   Dominicana). Revise los métodos de pago de la compañía." and blocks.
4. **(R1.2, R3, R5.1)** Posted invoice `INV/2027/00001` to Juan Pérez, 1 × Mesa de
   comedor = 11,800.00. Carlos clicks "Cobrar": Cliente Juan Pérez (read-only), Moneda
   DOP (read-only), Monto 11,800.00, Concepto "Factura INV/2027/00001". He creates the
   charge C1 for 5,000.00. A second wizard on the same invoice proposes 6,800.00;
   7,000.00 is refused with "El monto supera el saldo pendiente de INV/2027/00001 (RD$
   6,800.00)."
5. **(R1.3, R5.2, R8)** (step 2) Quotation `S00010` for Hotel Brisa: 2 × Mesa de comedor
   = 23,600.00, online payment required, prepayment 50 %. Rosa's wizard proposes
   11,800.00, Concepto "Cotización S00010", Cliente Hotel Brisa SRL, and shows "Este
   pago confirmará la cotización.". With 5,000.00 it shows "Este pago no alcanza el
   anticipo requerido; la cotización no se confirmará.". With the quotation's validity
   date set to 2027-01-03 the wizard shows "La cotización está vencida.".
6. **(R1.4, R3, R4, R6)** (step 3) Opportunity "Muebles para lobby" with no customer and
   contact name "Pedro Ruiz", email `pedro@lobby.test`: the wizard shows "Se creará un
   contacto a partir de esta oportunidad."; after "Crear enlace" a contact "Pedro Ruiz"
   exists, is the opportunity's customer and the charge's customer. On an opportunity
   linked to `S00010` only, "Pedido" defaults to `S00010` and the amount to 11,800.00;
   clearing "Pedido" empties the amount and sets Concepto to the opportunity's name.
7. **(R11)** On C1, Rosa can change "Vence" and "Sin recordatorios"; writing `amount` or
   `description` raises an error.

### B. Sharing

10. **(R20)** On the "Compartir" step of test 1, the link field has a copy button and
    the QR image decodes (test helper with a QR reader on the PNG, or by comparing with
    `ir.actions.report.barcode('QR', link)`) to the link. Calling the copy action sets
    state `sent`, shared time 2027-01-04 10:00, channel "Enlace".
11. **(R21, R22)** "Enviar por correo" on test 1's charge: the composer has template
    "Cobro: solicitud de pago" and recipient Juan Pérez. After sending, one mail to
    `juan@cliente.test` exists whose body contains "Muebles Coral SRL", "Juego de sillas
    (anticipo)", "RD$ 5,900.00", "Pagar ahora" and the link; the channel "Correo" is
    recorded. For Lucía Gómez (no email) the button is disabled.

### C. Public page

20. **(R31, R34, R42)** As a visitor, `GET /cobro/<key>` of test 1's charge returns 200.
    The page shows "Muebles Coral SRL", `ventas@coral.test`, "COB/2027/00001", "Juego de
    sillas (anticipo)", "RD$ 5,900.00", "Vence el 11/01/2027 a las 10:00 (hora de
    America/Santo_Domingo)" and offers P-Tarjeta and P-Transfer. P-Cripto (USD only) is
    not offered. P-Prueba is unpublished for this test: it is not offered and the
    test-mode banner is absent; once published, it is offered and the page shows "Modo
    de prueba: este pago no es real.". The HTML contains neither "Juan", "Pérez",
    "juan@cliente.test", "555 0102" nor `partner_id` followed by the customer's database
    id.
21. **(R32)** `GET /cobro/AAAA…` (43 × "A") and `GET /cobro/x` both return 404 with
    identical bodies "Este enlace no es válido.". After "Generar nuevo enlace" on test
    1's charge, the old key returns the same 404 and the new key returns 200.
22. **(R33)** Test 20's response has `Cache-Control: no-store`,
    `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex, nofollow`.
23. **(R45)** For test 1's charge (no partial payments), `POST /cobro/<key>/pagar` with
    P-Tarjeta and `amount: 1.0` returns HTTP 400 and creates no transaction. Without
    `amount`, it creates one transaction: amount 5,900.00, currency DOP, partner Juan
    Pérez, reference starting with `COB/2027/00001`, `charge_request_id` set, `tokenize`
    false, landing route `/cobro/<key>`. A post naming P-B (company B) returns 400.
24. **(R43, R45)** Charge C2 for Juan Pérez: 3,000.00, partial payments on, minimum
    1,000.00. The page shows "Monto a pagar" = 3,000.00. Posting 500.00 is refused with
    "El monto debe estar entre RD$ 1,000.00 y RD$ 3,000.00."; posting 1,000.00 and
    paying with P-Tarjeta gives state `partial`, net 1,000.00, payable 2,000.00. Then
    2,500.00 is refused ("…entre RD$ 1,000.00 y RD$ 2,000.00."); paying 2,000.00 gives
    `paid`.
25. **(R47)** On a charge in state `sent`: a `POST /cobro/<key>/visto` with
    `User-Agent: facebookexternalhit/1.1` and one with `WhatsApp/2.23.20.0` change
    nothing. A POST signed in as Rosa changes nothing. A visitor POST with a desktop
    browser agent sets state `opened`, open count 1, first opening 2027-01-04 10:00, and
    posts "El cliente abrió el enlace de pago."; a second one makes the count 2 and
    posts nothing. No field of the charge contains the user agent or an IP address.
26. **(R44, R45)** Pay test 1's charge with P-Transfer (transaction `pending`): state
    stays `opened` or `sent` with flag "Pago en proceso", in progress 5,900.00; the page
    shows "Recibimos su pago y se está confirmando. No hace falta pagar de nuevo." and
    `POST …/pagar` is refused. Confirming the transaction (`_set_done`) gives `paid`;
    the page shows "Este cobro está pagado. Gracias.".

### D–E. What gets created

30. **(R46, R48, A)** Pay C1 (test 4, 5,000.00 on `INV/2027/00001`) with P-Tarjeta. One
    posted payment of 5,000.00 in "Banco Coral" is reconciled with the invoice; amount
    due 6,800.00, payment state `partial`; C1 is `paid`; no other invoice exists. The
    policy (here empty) plays no role.
31. **(R57.1, R55)** Policy `auto_post`. Charge for Hotel Brisa of 5,900.00 without
    order, paid with P-Tarjeta on 2027-01-04. Result: a posted customer invoice to Hotel
    Brisa SRL dated 2027-01-04, one line "Pago anticipado de cliente", label containing
    "Juego de sillas (anticipo)" and "COB/2027/0000n", untaxed 5,000.00, ITBIS 900.00,
    total 5,900.00, payment state `paid` or `in_payment`, reconciled with the
    transaction's payment; it is in the charge's invoices.
32. **(R57.1)** Same with 1,000.00: untaxed 847.46, ITBIS 152.54, total 1,000.00.
33. **(R57, partial)** Policy `auto_post`, C2 (test 24): two invoices, of 1,000.00 and
    2,000.00 total, each reconciled with its own payment.
34. **(R60)** With the product having no tax, the settings form shows "Este producto no
    tiene impuestos: las facturas de cobros sin pedido no llevarán impuestos." and test
    31 gives an invoice of 5,900.00 untaxed with no ITBIS.
35. **(R58)** Policy `auto_draft`: test 31 gives a **draft** invoice of 5,900.00; the
    payment is posted and not reconciled; Carlos-as-accounting-contact (set
    `charge_accounting_user_id` = Carlos) has the activity "Revise y valide la factura
    del cobro COB/2027/0000n.". Posting the invoice reconciles it with the payment.
36. **(R59, R63)** Policy `manual`: test 31 gives no invoice; Hotel Brisa has an
    outstanding credit of 5,900.00 (Community); Rosa has the activity "Cobro
    COB/2027/0000n recibido sin factura: facture o asígnelo a un pedido."; the filter
    "Cobrados sin factura" lists the charge. Carlos clicks "Crear factura": a draft of
    5,900.00 total opens; posting it reconciles it and the filter no longer lists the
    charge. Rosa (not invoicing) does not see "Crear factura", and calling the method as
    Rosa raises an access error.
37. **(R62)** Policy `auto_post`, with a test override that makes the invoice's posting
    raise `UserError("Falta el RNC")`: after paying, the payment is posted, the invoice
    is a draft, the charge is `paid`, and the accounting contact has "No se pudo
    facturar el cobro COB/2027/0000n: Falta el RNC".
38. **(R56)** Ana sets `manual` on 2027-01-02 09:00, then `auto_post` on 2027-01-04
    10:00. The history has two lines (empty → manual by Ana at 2027-01-02 09:00; manual
    → auto_post by Ana at 2027-01-04 10:00), and the form shows "Elegido por Ana Admin
    el 04/01/2027". Carlos can read the setting and cannot write it (access error).
39. **(R57.2, R61)** (step 2) `sale.automatic_invoice` off, policy `auto_post`. Pay test
    5's charge of 11,800.00 on `S00010`: the quotation is confirmed (Community); a
    posted down-payment invoice of 11,800.00 (untaxed 10,000.00, ITBIS 1,800.00) exists
    and is reconciled. With policy `manual` instead, the order is confirmed, no invoice
    exists, and the order's `amount_paid` is 11,800.00. With `sale.automatic_invoice` on
    and policy `manual`, Community makes and posts the invoice, and the settings show
    R61's warning.
40. **(R57.3)** (step 2) Policy `auto_post`. Pay 5,000.00 on `S00010` (below the
    prepayment): the quotation stays unconfirmed, no invoice exists, and Rosa has "Pago
    recibido en una cotización sin confirmar: confirme el pedido y facture el
    anticipo.".
41. **(R64)** (step 2) Policy `manual`. A paid charge without order of 5,900.00 for
    Hotel Brisa; Rosa uses "Asignar a un pedido" with `S00010`: the order's
    `amount_paid` becomes 5,900.00, the charge shows `S00010`, both have a note, and no
    invoice is created. An order of Juan Pérez is not offered.

### F. Tracking

45. **(R50, R51)** A charge of 5,900.00: after a done payment of 5,900.00 → `paid`;
    after a done refund of 1,000.00 (R81) → `partly_refunded`, net 4,900.00; after a
    refund of the remaining 4,900.00 → `refunded`, net 0.00.
46. **(R50, R73)** Charge with expiry 2027-01-06 18:00, state `opened`. Run the job at
    2027-01-06 17:59: unchanged. At 2027-01-06 18:01: `expired`; R71's message; Rosa has
    "Cobro COB/… vencido sin pago."; the page shows "Este cobro venció el 06/01/2027.
    Pida un nuevo enlace a Muebles Coral SRL." and `…/pagar` is refused. Changing
    "Vence" to 2027-01-10 18:00 makes it `opened` again.
47. **(R50, partial and expired)** A charge with net 1,000.00 of 3,000.00 that passes
    its expiry is `partial` with the flag "Vencido".

### G. Reminders and notifications

50. **(R72, R73)** Charge shared on 2027-01-04 10:00, expiry 2027-01-10 18:00, defaults
    (`3`, 1 day before). Job at 2027-01-07 09:00: nothing. At 2027-01-07 10:00: one
    email "Cobro: recordatorio" to `juan@cliente.test`, count 1. At 2027-01-07 15:00:
    nothing. At 2027-01-09 18:00: the before-expiry reminder, count 2. At 2027-01-10
    12:00: nothing.
51. **(R72)** Same charge with a P-Transfer payment pending on 2027-01-07 at 08:00: no
    reminder at 10:00; when the transaction is cancelled at 11:00, the reminder goes at
    the 12:00 run. With "Sin recordatorios" on, no reminder is ever sent. For Lucía
    Gómez (no email) none is sent and nothing fails.
52. **(R71, R74, R76)** Paying test 1's charge in full: the charge has "Cobro pagado:
    RD$ 5,900.00 con <method>." with subtype "Cobro pagado"; Rosa (follower) is
    notified; Juan Pérez's chatter has the note "COB/2027/00001 — Cobro pagado: …"; Juan
    gets the email "Cobro: recibo de pago"; Rosa has the to-do "Cobro COB/2027/00001
    pagado: dar seguimiento." With "Enviar recibo al cliente" off, no receipt is sent.
    For an order charge (step 2) no receipt is sent by this module.

### H. Cancel and refunds

55. **(R80)** Rosa cancels test 1's charge (state `opened`) with reason "Cliente
    desistió": state `cancelled`, the page shows "Este cobro fue anulado. Si tiene
    dudas, contacte a Muebles Coral SRL.". On a `partial` charge "Anular" is refused
    with "No se puede anular un cobro con pagos recibidos o en proceso.".
56. **(R81, R82, R86)** Policy `auto_post`, paid charge with invoice (test 31). Rosa
    sees "Solicitar reembolso" only; requesting 1,000.00 "Mesa dañada" gives the
    accounting contact "Reembolso solicitado: RD$ 1,000.00. Motivo: Mesa dañada". Carlos
    uses "Reembolsar" (P-Tarjeta supports partial) for 1,000.00: a refund transaction
    exists; when done, the charge is `partly_refunded` and the accounting contact has
    "Reembolso en el cobro COB/…: revise si corresponde una nota de crédito."
57. **(R83)** A paid charge of 100.00 USD with P-Cripto (no refund support):
    "Reembolsar" lists nothing. Carlos records an outbound customer payment of 100.00
    USD to Juan Pérez and uses "Registrar reembolso externo" with it for 100.00: state
    `refunded`. A second external refund line using the same payment on another charge
    for any amount is refused (the payment is used up).
58. **(R84)** Charge without partial payments, 5,900.00. Transaction T1 is created
    (draft, never sent to the provider) and then T2 is created and set `done`. Then T1
    is set `done`: net 11,800.00, flag "Pagado de más", activity "Cobro COB/… pagado de
    más por RD$ 5,900.00: revise el reembolso.".
59. **(R85, R87)** A transaction created before cancelling the charge reaches `done`
    after it: the charge is `paid` with "Pagado tras anular" and the accounting contact
    has "Pago recibido en el cobro anulado COB/….". An invoice charge with nothing paid
    whose invoice is paid by a manual payment becomes `cancelled` with reason "Factura
    pagada por otra vía.".

### I. Opportunity (step 3)

63. **(R90, R91)** Opportunity "Muebles para lobby" (company A, team "Ventas Tienda")
    with two paid charges: 5,900.00 DOP and 100.00 USD (rate 60.00). "Cobrado" shows
    RD$
    11,900.00; the smart button shows 2 and RD$ 11,900.00; the kanban card shows
    "Cobrado RD$ 11,900.00". A refund of 1,000.00 DOP makes it RD$ 10,900.00.
64. **(R92)** Team "Ventas Tienda" stages: Nueva (1), Propuesta (2), Anticipo recibido
    (3), Negociación (4), Ganada (5, won). "Etapa al cobrar" = Anticipo recibido. An
    opportunity in Propuesta whose charge becomes `paid` moves to Anticipo recibido with
    the note "Etapa cambiada a Anticipo recibido por el cobro COB/….". One in
    Negociación stays. With "Etapa al cobrar" = Ganada, the opportunity is won through
    Community (`won_status` won). With the setting empty, nothing moves. A partial
    payment moves nothing.
65. **(R90)** A charge created from `S00010`, whose opportunity is "Muebles para lobby",
    counts in the opportunity's "Cobrado".

### K. WhatsApp (step 4)

66. **(R97–R99)** With the fake Meta server and data of
    `specs/mail_gateway_whatsapp_document.md` §10.1, a gateway of company A, Juan Pérez
    opted in and an open window: Marta opens "Enviar por WhatsApp" on a charge; the body
    is prefilled "Hola Juan Pérez, le enviamos el enlace para pagar Juego de sillas
    (anticipo) por RD$ 5,900.00: https://<base>/cobro/<key>"; after sending (fake Meta
    returns a message id) the charge records the channel "WhatsApp" and Juan Pérez's
    chatter has "Cobro COB/… enviado por WhatsApp.". With the window closed the template
    is required, and the approved test template renders `{{4}}` as the link. Without any
    gateway the button is absent.
67. **(R99a)** Channel `whatsapp`, an approved reminder template: the reminder of test
    50 is sent to the fake Meta and no email is sent. When Juan has opted out, the
    reminder goes by email.

### L. Rights and companies

90. **(R100a, R100b)** Rosa creates charge R1 and Luis charge L1, both on contacts.
    Luis's charge list shows L1 only; reading R1 as Luis raises an access error. Marta
    and Carlos see both. Luis cannot cancel R1 (access error); Rosa can cancel R1. As
    Rosa, calling the refund, external-refund and invoice methods on R1 raises an access
    error. No user but the superuser can delete a charge.
91. **(R100a)** (step 3) An opportunity whose salesperson is Rosa: Luis (own documents)
    cannot read it, so he cannot open the wizard on it; Marta can, and her charge's
    salesperson is Marta.
92. **(R100c, R42)** (step 2) Ana, in company B, charges B's quotation `S00011` for
    Coral Client Inc (USD 1,000.00): the reference is `COB/2027/00001` of company B's
    sequence, the page shows "Coral Export LLC" and offers P-B only (no provider of
    company A). Rosa (company A only) cannot read the charge. A charge in company A
    never offers P-B.
93. **(R35, R75)** Hotel Brisa's language is English, which is installed: the page's
    fixed texts are in English. "Enviar recordatorio" on a `sent` charge opens the
    composer with "Cobro: recordatorio"; sending it increments the reminder count and
    sets the last reminder time to now.

### Browser tours (step 5, `payment_charge_request_demo_test`)

70. **(R1, R9, R20, R42, R45)** Desktop tour: Rosa opens Juan Pérez, "Cobrar", fills
    5,900.00 and the concept, "Vista previa" shows the amount and "Demo", "Crear
    enlace", copies the link; the tour then opens the link signed out, picks Demo, pays
    with the demo form's "done" outcome, and sees "Este cobro está pagado. Gracias.".
    Back in, the charge is `paid`.
71. **(R2, R42, Screens)** The same tour at a 375 × 667 viewport: every step completes,
    and the page's body is no wider than the viewport.
72. **(R44)** Tour paying by wire transfer: the page shows the transfer instructions
    (Community) and then "Recibimos su pago y se está confirmando. No hace falta pagar
    de nuevo." on reload.
73. **(R1.4, R90)** Tour from an opportunity: "Cobrar", pay with Demo, the opportunity's
    smart button shows 1 and the amount.

### e-CF (step 6, `payment_charge_request_ecf_test`)

Company A with `l10n_do_ecf` configured as in that module's tests (test certificate made
at test time, fake DGII server).

80. **(R57.1, `l10n_do_ecf`)** Policy `auto_post`. Charge without order for Hotel Brisa
    (RNC `199000082`), 5,900.00, paid: the invoice is posted as e-CF type 31 with one
    item "Pago anticipado de cliente", `MontoGravadoTotal` 5,000.00, `TotalITBIS`
    900.00, `MontoTotal` 5,900.00, and its XML validates against DGII's XSD.
81. **(R57.2, `l10n_do_ecf` D3)** Policy `auto_post`, `S00010` paid 11,800.00 by a
    charge: the down-payment invoice is an e-CF 31 of 11,800.00; the later balance
    invoice of the order has the discount entry of `l10n_do_ecf` R132 for 10,000.00 and
    `MontoTotal` 11,800.00.
82. **(R62, `l10n_do_ecf` R9)** Policy `auto_post`. Charge without order for Juan Pérez
    (no tax id) of 300,000.00, paid. `l10n_do_ecf` refuses to post a consumer invoice of
    250,000.00 or more without the buyer's identification (its R9). The payment of
    300,000.00 is posted, the invoice is a draft, the charge is `paid`, and the
    accounting contact's activity starts with "No se pudo facturar el cobro COB/2027/"
    and contains `l10n_do_ecf`'s message.

## Integrations

- **Community payment framework** (`payment`, `account_payment`): provider selection,
  the payment form, `_create_transaction`, transaction states, post-processing, refunds.
  Any provider module that follows it works (A1).
- **Community sales and CRM** (`sale`, `sale_crm`, `crm`): prepayment, confirmation,
  automatic invoicing and down payments, `order_ids`, `_handle_partner_assignment`,
  `action_set_won`.
- **WhatsApp** (`mail_gateway_whatsapp_document`, this repository): the composer,
  window, consent and templates (A6). Meta's link previews are described in Meta's
  public Cloud API documentation (sources §4).
- **Dominican e-CF** (`l10n_do_ecf`, this repository): invoices made under section E are
  ordinary invoices or Community down-payment invoices, which it already handles.
- **No external service is called by this module.** Tests use Community's dummy
  provider, `payment_demo`, `payment_custom` and the WhatsApp spec's fake Meta server.

## Out of scope

- Any provider: their set-up, rates, crypto coins, settlement, holding or conversion
  (A1–A5, other issues).
- Saved cards and charging a saved payment method (contract_payment_token covers
  contracts).
- Credit notes made automatically after refunds (R86 only creates a task).
- Charging several documents at once; recurring charges; instalment plans.
- Amount limits per salesperson or approval before sending (Q5).
- SMS sending (Community `sms` could be added later as a channel).
- A public list of a customer's charges in the portal.
- Rate limiting of the public routes (left to the reverse proxy; the key's 256 bits make
  guessing hopeless).
- Translations other than Spanish.

## Open questions

Each has a default that the spec already follows; implementation can start now.

- **Q1. Customer's name on the public page.** Showing it reassures the payer but leaks
  it to anyone the link reaches. _Default: not shown (R34)._
- **Q2. No default for the charge invoice policy.** Charges other than invoice charges
  are blocked until an accounting administrator chooses (R7.4). _Default: as written;
  the maintainer may prefer `manual` as a default, which matches Community, but that
  would pick an interpretation silently._
- **Q3. Quotation paid below its prepayment under `auto_post`.** Community will not
  invoice an unconfirmed quotation. _Default: payment on account and a task for the
  salesperson (R57.3); no standalone invoice, because it could not later be deducted
  from the order's invoice._
- **Q4. Who may refund.** _Default: invoicing users; salespeople ask (R81, R82)._
- **Q5. Amount limits or approval for salespeople.** _Default: none (out of scope)._
- **Q6. QR code in the email.** Many email clients block inline images, and the customer
  reading the email can tap the button. _Default: no QR in emails (R22)._
- **Q7. Route name.** _Default: `/cobro/<key>` (Spanish, as the suite's users are); the
  implementer may add an English alias later._
- **Q8. Module-name register.** A spec session writes only spec files. _Default: the
  step-1 PR adds the six modules of §0.5 to `docs/module-names.md`._
- **Q9. Crypto under- and over-payments** (A3). This spec counts `done` transactions as
  they are. The BTCPay Server and Binance Pay specs should say whether an underpaid
  crypto invoice becomes `done` for the received amount, `error`, or `cancel`. _Default:
  whatever they choose works here; an over-payment shows R84's flag._
- **Q10. Partial payments by the customer** are off per charge by default. _Default: off
  (R2)._
- **Q11. Reminder defaults** (on, 3 days after sending, 1 day before expiry). _Default:
  as R100._
- **Q12. Licences.** _Default: steps 1, 2, 3, 5, 6 LGPL-3; step 4 AGPL-3 (§0.5)._
- **Q13. Community's own payment-link action** stays visible next to "Cobrar". _Default:
  kept (R96); hiding it would surprise users who already use it._
