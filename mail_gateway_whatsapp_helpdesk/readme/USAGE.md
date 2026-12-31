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
7. _Legal choices_: before a number serves support, an administrator answers three
   questions whose answer depends on how the business reads Dominican law, each option
   shown with its source: the basis for ticket notices, whether a privacy notice is sent
   with a customer's first message, and whether the complaint period is stated in the
   acknowledgement. The module never picks an answer. Each choice keeps who made it and
   when, and its _History_ lists every choice; nobody can change or delete that list. A
   support number whose choices are missing still makes tickets but sends no automatic
   message, and its form says so.
8. Automatic messages: a customer gets at most one automatic text for one message,
   joining in this order the privacy notice, the acknowledgement and the out-of-hours
   reply, and none after opting out.
9. _Customer notices_: the _Acknowledgement_ is sent once as free text when a message
   opens a ticket (placeholders `{numero}`, `{empresa}`, `{direccion}`, `{apertura}`).
   The assignment, solved, reopening and rating notices are approved ticket templates of
   the number; they go only to tickets that have a WhatsApp conversation, never twice in
   a minute, and a failure never stops the change on the ticket. A template variable of
   kind _Rating link_ gives the address of the rating page, with the neutral score
   chosen.
10. _Unknown numbers_: _Create a contact and a ticket_ (default), or _Conversation only;
    an agent decides_ with `/soporte`. _Tickets per number in 24 hours_ (default 3) and
    _New contacts per hour_ (default 20) stop floods; 0 is no limit. Over the first, the
    conversation gets a note; over the second, the server log names the number once an
    hour.
11. _Block number_, in the action menu of a ticket, keeps a number's messages in its
    conversation only (no ticket, no copy, no automatic message), with a reason. Only a
    helpdesk manager unblocks it, from the number's WhatsApp consent.
12. _Hours_: choose the support team's _Opening hours_, a working-time calendar of the
    number's company (its company-wide time off counts as holidays). A message received
    outside them still opens or updates its ticket, and the customer gets the
    _Out-of-hours reply_ once, with `{apertura}` replaced by the next opening time (for
    example 04/01/2027 08:00, in the calendar's time zone); the next reply comes only
    after that time. No calendar means always open; an empty reply sends nothing.
