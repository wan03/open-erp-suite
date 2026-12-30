This module adds a **WhatsApp** step kind to OCA's marketing automations
(`automation_oca`, with the SMS steps and mailing figures of
`automation_oca_mass_mailing`). A WhatsApp step sends an approved WhatsApp template
to each participant through the WhatsApp gateway of `mail_gateway_whatsapp_document`.

- The message is posted on the participant's document and in the WhatsApp
  conversation, as when an agent sends it from the document, and is recorded as a
  mailing trace under the automation's campaign, with the UTM medium "WhatsApp".
- Sends are checked the same way as in the document composer: a valid number, a
  contact, the person's consent under the gateway's policy, and no authentication
  template to a user known only by their WhatsApp user ID. A blocked send is
  recorded with its reason and the journey goes on.
- Messages leave through a scheduled send job, after the step that queued them is
  saved, paced per gateway (messages per minute, new recipients per 24 hours).
- Delivery statuses, reads, replies and failures update the trace and can start the
  next steps: "WhatsApp read", "not read", "replied", "not replied" and "failed".
- The automation and step forms show WhatsApp figures: sent, delivered, read,
  replied, failed and blocked.
