This module lets sales and support staff talk to customers on WhatsApp from the record
they work on, through Meta's WhatsApp Business Cloud API and OCA's
`mail_gateway_whatsapp` connector.

- A **WhatsApp** button on contacts (and, with `mail_gateway_whatsapp_crm`, on leads,
  quotations and invoices) opens a dialog that sends an approved template or, while the
  customer's 24-hour service window is open, free text and files. The message is posted
  on the record and in the Discuss conversation, and shows its delivery and read status.
- The 24-hour window is computed from the customer's own messages only, and checked on
  every way of sending.
- Consent: opt-in and opt-out per company and number, recorded by hand, by keyword
  (STOP, BAJA, ...), from Meta's marketing preference or from delivery errors; a template
  is not sent without the consent the gateway's policy asks for.
- Replies are copied to the record that last wrote to the customer (or to the record
  whose message they quote).
- Failed messages show Meta's reason; rate limits and temporary errors are retried
  three times, and other failures can be retried by hand.
- The webhook is hardened: constant-time signature check, 403 and 404 answers, the
  verification handshake at any time, one update failing alone, duplicates skipped,
  updates routed by phone number, users known only by their WhatsApp user ID (BSUID).
