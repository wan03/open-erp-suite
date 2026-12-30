**Building a WhatsApp step**

1. In an automation, add a step of kind **WhatsApp**.
2. Choose the WhatsApp gateway and a template of that gateway made for the
   automation's model. Only templates that Meta approved can be used: a WhatsApp step
   never sends free text, so the 24-hour service window does not matter to it.
3. On automations over leads, tick **Create a contact for leads that have none** to
   let the step create the contact of a lead that has none. When it is not ticked,
   the message to such a lead is not sent and its trace says why.
4. Add the next steps under the WhatsApp step with the WhatsApp triggers: read, not
   read, replied, not replied and failed. A send that was blocked counts as failed.

The automation cannot start while a WhatsApp step has no gateway, no template, or a
template that is not approved. If a template is paused or disabled by Meta later,
the automation keeps running and the messages fail with Meta's reason.

**Consent**

Every send follows the consent rules of the gateway, as a message sent by hand does:
the person must have opted in (under the gateway's policy), must not have opted out,
and must not have stopped marketing messages when the template is a marketing one.
Consent is checked when the step runs and again when the message leaves. A blocked
message is not sent; its trace is "Cancelled" with the reason.

**Sending and pacing**

A WhatsApp step does not call Meta. It posts the message on the document and in the
conversation and puts it in a queue. The scheduled action "Automation: send WhatsApp
messages" takes the queue in order and hands the messages to Meta, saving after each
one. If the server stops between Meta's answer and that save, the same message can
be sent twice, as can happen with emails.

Each WhatsApp gateway has two settings, on its WhatsApp page, that only this job
uses:

- **Automation messages per minute** (default 60): at most this many automation
  messages of the gateway leave in any 60 seconds.
- **New recipients per 24 hours** (default 250, Meta's starting messaging limit; 0
  for no limit): at most this many different people whose service window is closed
  receive an automation message from the gateway in any 24 hours. People who wrote
  to you in the last 24 hours do not count.

Messages held back by these limits stay in the queue, in their place, and leave as
soon as the limits allow. They are not failed.

**Figures**

The automation and step forms show sent, delivered, read, replied, failed and
blocked WhatsApp messages, with rates. Email Marketing users can open the traces
behind each figure.
