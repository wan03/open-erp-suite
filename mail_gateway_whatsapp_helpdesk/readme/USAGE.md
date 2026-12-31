1. On the gateway, page _WhatsApp_, choose _Create or continue a ticket_ in _New
   messages without a document_ and set the _Support team_. The webhook user of the
   gateway must be a helpdesk user; if not, messages stay in the conversation and the
   server log names the missing right.
2. A message from a customer without an open ticket opens one, named after the contact
   and the first words of the message; the next messages join it. A ticket closed less
   than _Reopen tickets closed less than (days) ago_ days before is moved back to _Stage
   when reopened_; set 0 days to always open a new ticket, which then refers to the
   closed one.
3. Reactions, stickers and opt-in or opt-out keywords join an open ticket but never open
   one.
4. Answer from the ticket with **WhatsApp**, or in the conversation in Discuss: both end
   up in the ticket's history. The user assigned to the ticket is told of every customer
   message, even after leaving its followers.
5. In any WhatsApp conversation, type `/soporte` to link it to the customer's open
   ticket in the support team of the number, or to a new ticket holding the last
   messages; type `/soporte HT00042` (a ticket number) to link it to that ticket, which
   is reopened if it was closed. Nothing is sent to the customer.
6. Tickets list: the column _Last WhatsApp_ and the filter _By WhatsApp_.
