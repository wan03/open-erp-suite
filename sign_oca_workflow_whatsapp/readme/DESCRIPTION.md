This module lets `sign_oca_workflow` send the one-time signing code by WhatsApp
instead of e-mail. It adds the code channel "By WhatsApp" to signers, sends the code
with an authentication template through the WhatsApp Cloud API connection of
`mail_gateway_whatsapp_document`, and follows Meta's delivery statuses.

- The code is never posted in a WhatsApp conversation or a chatter, never kept in
  readable form and never written to the log. The code record keeps only Meta's
  message id and the delivery status.
- A code that was sent is not shown as arrived: the signer page and the request form
  show the delivery status as Meta reports it (sent, delivered, read, not delivered).
- When WhatsApp refuses or fails to deliver the code, the signer is told. If the
  company allows it and the signer has an e-mail address, the page offers to send the
  code by e-mail instead; the change of channel is kept in the evidence record.
- A request cannot be sent when a signer's code cannot go by WhatsApp: no account or
  template, a template that is not an approved authentication template, a missing or
  unreadable phone number, or no WhatsApp consent from the person.
