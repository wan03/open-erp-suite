1. Open _Automation_ and create an automation. A UTM campaign titled after it is created
   when you save it; you can pick another one as long as no message was sent.
2. Add a step of kind _SMS_, choose an SMS template of the automation's model, and keep
   or remove the opt-out link. Under an SMS step, child steps can wait for a click, for
   no click within a delay, or for a failed delivery.
3. Start the automation. It refuses to start while an SMS step has no template.
4. The automation form shows the email and SMS figures of all its steps, and the step
   form shows those of the step. Email Marketing users can open the matching traces from
   each figure, and the step mailing from the step form.
5. Step mailings are hidden from the default Email Marketing and SMS Marketing views.
   Use the _Automation mailings_ search filter to list them. They cannot be sent,
   tested, scheduled or duplicated.
6. Sales users see the leads of the automation campaign and, for automations on leads,
   the conversion and win figures of the participants.

Emails sent before the module was installed get no trace.

**Where replies go.** The module does not change an email's Reply-To; the email template
decides it. A reply creates a new lead only when the template's Reply-To is the email
alias of a sales team that creates leads. With the default reply address, the reply is
posted in the chatter of the participant's own document (the lead, or the contact) and
no lead is created. In both cases the reply counts as a reply in the figures.

**Unsubscribing.** Every automation email carries a one-click unsubscribe header
(`List-Unsubscribe` and `List-Unsubscribe-Post`) and an opt-out link in its body, both
through Email Marketing's unsubscribe pages. Using either adds the address to the email
blocklist, and later automation emails to it are cancelled. To use your own wording, put
a link to `/unsubscribe_from_list` in the email template: the module turns it into the
recipient's opt-out link instead of adding its own paragraph. Mail providers accept the
one-click header only over HTTPS and with a DKIM signature: in production, set an `https`
base URL (`web.base.url`) and have your outgoing mail server sign emails with DKIM.
