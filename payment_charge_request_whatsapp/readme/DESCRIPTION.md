Sends a charge's payment link, and its reminders, by WhatsApp.

It joins two modules of this repository: `payment_charge_request` (charges with a
public payment page) and `mail_gateway_whatsapp_document` (WhatsApp messages from any
business document, on OCA's WhatsApp gateway). It installs itself when both are
installed.

- The charge form and the **Compartir** step of the charge wizard get a **Enviar por
  WhatsApp** button. It opens the WhatsApp composer on the charge, with the customer as
  recipient.
- When the customer has written in the last 24 hours, the message is already written:
  a greeting, the concept, the amount and the link. Otherwise an approved WhatsApp
  template on charges is needed; such templates can use the charge's fields, including
  the payment link and the formatted amount.
- Once WhatsApp has taken the message, the charge counts as shared by WhatsApp and the
  contact or invoice it came from gets a note. Replies of the customer land on the
  charge.
- Automatic reminders can go by email, by WhatsApp or both. A reminder that WhatsApp
  refuses (no consent, no approved template, no number, or an error from Meta) goes by
  email when the channel is WhatsApp, and is never sent twice.

The WhatsApp module's own rules always apply: the 24-hour service window, the
customer's consent and approved templates.
