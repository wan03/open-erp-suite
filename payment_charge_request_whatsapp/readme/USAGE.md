To send a charge by WhatsApp you must be a WhatsApp agent (group **Gateway user** of
OCA's `mail_gateway`), and a WhatsApp gateway must exist for the charge's company or
for no company.

1. Create a charge (button **Cobrar** on a contact or an invoice), or open one.
2. On the **Compartir** step, or on the charge form, click **Enviar por WhatsApp**.
3. If the customer wrote in the last 24 hours, check the prefilled text and send it.
   Otherwise choose an approved template on charges and send it.

To send automatic reminders by WhatsApp, go to the Invoicing settings, block
**Cobros**, and set **Canal de los recordatorios** to WhatsApp, or to email and
WhatsApp, and choose the **Plantilla de WhatsApp para recordatorios**: an approved
template on charges, of a gateway of the company or of no company. With the channel
WhatsApp, a reminder that WhatsApp refuses is sent by email instead, when the customer
has an email address; the charge gets a note saying why.

A template is made under the WhatsApp templates of the gateway, with the model
**Cobro**. Its variables can use, for example, `partner_id.name` (the customer),
`description` (the concept), `amount_display` (the amount, formatted) and
`public_url` (the payment link). It must be exported to Meta and approved before it can
be sent.
