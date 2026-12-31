---
module: mail_gateway_whatsapp_helpdesk
status: ready
spec_session: 9465d44b-1c94-4550-8e95-df008bf96439
date: 2026-12-31
---

# Customer support on WhatsApp (mail_gateway_whatsapp_helpdesk)

## Purpose

Support teams of Dominican small and medium businesses receive most customer problems on
WhatsApp. This module turns those conversations into OCA `helpdesk_mgmt` tickets: a
WhatsApp number (gateway) is given to one support team, a customer's message opens a
ticket or joins the customer's open ticket, every reply in either direction is kept on
the ticket, and the customer can be told by WhatsApp when the ticket is created,
assigned, solved or reopened and be asked to rate the service. Support agents work from
the ticket (a **WhatsApp** button) or from the Discuss conversation; administrators set
the team, opening hours, spam limits, update templates and the legal choices the
business must make. It is item V1 of `specs/services-survey.md` §7 (feature H4) and
follows the pattern `mail_gateway_whatsapp_crm` already uses for leads.

### How to read this spec

- "**Base**" means behaviour that `mail_gateway_whatsapp_document` already has (spec
  `specs/mail_gateway_whatsapp_document.md`, called "the base spec"; its requirements
  are cited as **B-R*n***). This module relies on it and does not re-specify it: the
  24-hour service window (B-R20–B-R24), consent and keywords (B-R30–B-R40), copying
  replies to one document (B-R41–B-R47), statuses, failures and retries (B-R50–B-R57),
  the composer (B-R10–B-R16) and the fake Meta of its §10.1.
- "**OCA**" means behaviour of OCA's `helpdesk_mgmt` 19.0 (or another OCA module named
  there) as read in its source (sources file §1).
- "**(our design)**" marks a choice that no source prescribes.
- "**Law:**" marks a rule taken from an official Dominican text (sources file §4). Where
  the text leaves room for interpretation the module does **not** choose: it offers a
  setting with neutral options (section 7) and records who chose and when.
- Requirements of this module are **R1…**; requirements for the two existing modules
  that step 1 changes are **S1-R1…** (section 3).
- Every user-visible string is given in Spanish (`es_DO`), exactly as a Spanish-speaking
  user must see it. Interface strings follow OCA practice: English source terms (the
  implementer's own words) with an `i18n/es.po` that yields the Spanish given here.
  Texts that are **sent to customers** are field values whose defaults are the Spanish
  texts given here, editable by the administrator (our design).

### Terms

| Term                 | Meaning                                                                                                                                                                                                                                                  |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Gateway              | A WhatsApp `mail.gateway` (one business phone number). Base.                                                                                                                                                                                             |
| Conversation         | The Discuss `discuss.channel` of type `gateway` holding all messages with one WhatsApp user on one gateway. Base.                                                                                                                                        |
| Document link        | The conversation's pointer to the document that receives copies of the customer's messages (base B-R41, B-R42).                                                                                                                                          |
| Route                | Our new gateway setting saying what a message that reaches **no** document creates: nothing, a lead (sales) or a ticket (support). One value per gateway (section 3).                                                                                    |
| Support gateway      | A gateway whose route is `support`.                                                                                                                                                                                                                      |
| Support team         | The `helpdesk.ticket.team` named on a gateway (`whatsapp_ticket_team_id`).                                                                                                                                                                               |
| Ticket               | OCA's `helpdesk.ticket`: number (sequence `HT` + 5 digits, OCA), title, description (required), team, stage, assigned user, contact, company, channel.                                                                                                   |
| Open / closed ticket | A ticket whose stage has `closed` false / true (OCA stage flag). OCA's default stages (English names New, In Progress, Awaiting open; Done, Cancelled, Rejected closed) are called Nuevo, En curso, En espera, Hecho, Cancelado, Rechazado in this spec. |
| WhatsApp ticket      | A ticket with a conversation in `whatsapp_channel_id` (R12): created from WhatsApp, moved there by an agent, or used to send a WhatsApp message.                                                                                                         |
| Customer message     | An incoming WhatsApp message (from the customer), as opposed to an outgoing one (from the business).                                                                                                                                                     |
| Identity             | The customer's WhatsApp phone number (E.164) and/or BSUID, as the base finds them (B-R5).                                                                                                                                                                |
| Ticket update        | A WhatsApp message the module sends by itself when a ticket event happens (section 6).                                                                                                                                                                   |
| Legal choice         | A gateway setting whose value depends on how the business reads a law; it has no default, must be chosen before the gateway can serve support, and each change is logged (section 7).                                                                    |
| Fake Meta            | The test double of base spec §10.1.                                                                                                                                                                                                                      |

---

## 1. Survey and decision

- **OCA has nothing to reuse.** No module joining WhatsApp and helpdesk exists in OCA
  (OCA/helpdesk branches 16.0–19.0, OCA/mail 19.0, OCA/social 17.0–18.0) or on PyPI
  (`odoo-addon-mail_gateway_whatsapp_helpdesk` and `odoo-addon-helpdesk_mgmt_whatsapp`
  do not exist), checked 2026-12-31 (sources file §1.3).
- **Build** a new module `mail_gateway_whatsapp_helpdesk` in this repository on
  `mail_gateway_whatsapp_document` (this repository) and OCA `helpdesk_mgmt` (released
  19.0.1.5.2, in the `services` profile of the services survey).
- **Name.** `mail_gateway_whatsapp_<area>` like its two siblings; it is not an
  Enterprise app's technical name (it only contains the word `helpdesk`, as OCA's
  `helpdesk_mgmt` does); no OCA or PyPI clash (above). The implementer adds it to
  `docs/module-names.md`.
- **Public documentation** of comparable products describes two things we take as
  _behaviour_ only: an agent can turn a WhatsApp conversation into a ticket with a chat
  command, and a business may use separate WhatsApp numbers per department (sources file
  §2). Everything else here is our design, OCA's behaviour, Meta's rules or law.

### 1.1 Manifest

- `depends`:
  `["mail_gateway_whatsapp_document", "helpdesk_mgmt", "rating", "resource"]`. `rating`
  and `resource` are Community modules (LGPL-3), named because R45 and R50 use them.
- Licence **AGPL-3** (it extends AGPL-3 OCA models, like its siblings), author
  "open-erp-suite contributors", `development_status` "Alpha", version `19.0.1.0.0`,
  category "Helpdesk".
- `test-requirements.txt` pins `odoo-addon-helpdesk_mgmt==19.0.1.5.2` (released on PyPI
  on 2026-12-09; the implementer uses the newest 19.0 release if it changed and says so
  in the PR).
- No external Python dependency beyond the base's.
- It does **not** depend on `crm`, `helpdesk_mgmt_rating`, `helpdesk_mgmt_sla` or
  `helpdesk_ticket_partner_response`, and does not test for their presence (our design:
  no soft dependencies).

### 1.2 Users and roles

| Role                   | Who                                                                              | Can                                                                                                                                 |
| ---------------------- | -------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Support agent          | internal user in `mail_gateway.gateway_user` and in a `helpdesk_mgmt` user group | answer conversations; send WhatsApp from tickets they can read; use `/soporte`; block a number.                                     |
| Helpdesk manager       | `helpdesk_mgmt.group_helpdesk_manager` (and gateway user)                        | as agent, plus unblock a number.                                                                                                    |
| Settings administrator | `base.group_system`                                                              | configure gateways: route, support team, updates, hours, limits, legal choices (gateways are readable by administrators only, OCA). |
| Webhook user           | the gateway's `webhook_user_id` (base)                                           | creates tickets and contacts when messages arrive; needs `helpdesk_mgmt.group_helpdesk_user` (R60).                                 |
| Customer               | a WhatsApp user                                                                  | writes, sends photos, audio and documents; receives replies and ticket updates; rates the service.                                  |

No new security group (our design).

---

## 2. Behaviour overview

```
customer message on gateway G
  └─ base: post on the conversation (always), keywords, window   (B-R42, B-R45)
      └─ base: is there a document for the copy?
           1. the quoted message's document                       (base)
           2. the linked document, if R21 keeps it                 (base + R21)
           3. G.route = support → R20–R27: open ticket / reopen / new ticket
              G.route = sales   → lead (mail_gateway_whatsapp_crm)
              G.route = none    → no copy
```

Exactly one branch of step 3 runs for one message, because the route is a single
selection value (S1-R1). That is how a message can never make both a lead and a ticket.

---

## 3. Step 1: exclusive routing in the two existing modules

These requirements change `mail_gateway_whatsapp_document` and
`mail_gateway_whatsapp_crm`. They are a separate issue (section 12, step 1) so that this
module can extend a field that already exists.

- **S1-R1.** `mail_gateway_whatsapp_document` adds to `mail.gateway` the selection
  **`whatsapp_route`** ("Mensajes nuevos sin documento"), required, default `none`, with
  one value: `none` ("Solo en la conversación"). Other modules add values with
  `selection_add` and `ondelete={"<value>": "set default"}`. The base's step 3 of B-R42
  (`_whatsapp_incoming_document`) calls, for a gateway whose route is `<value>`, only
  the handler registered for that value, and nothing for `none` (our design).
- **S1-R2.** `mail_gateway_whatsapp_crm` adds the value `sales` ("Crear o continuar un
  lead"). Its lead creation (base spec R61) runs **only** when the route is `sales`;
  `whatsapp_lead_team_id` is required when the route is `sales` (constraint message
  "Elija el equipo de ventas que recibe los leads de este número.") and may also be set
  with another route, where it only serves `/ventas` (S1-R4).
- **S1-R3.** Migration of `mail_gateway_whatsapp_crm` (version `19.0.1.1.0`, a
  `post-migrate` script): every WhatsApp gateway with a `whatsapp_lead_team_id` gets
  route `sales`; the others keep `none`. Behaviour of existing databases does not
  change.
- **S1-R4.** **`/ventas`** (our design), a Discuss command of
  `mail_gateway_whatsapp_crm` on conversations of WhatsApp gateways (`channel_types`
  `["gateway"]`), for users in `mail_gateway.gateway_user` and
  `sales_team.group_sale_salesman`:
  - without argument: finds the conversation author's open lead (the rule of base spec
    R61 step 1) in the gateway's `whatsapp_lead_team_id`, else creates one as R61 step 2
    does but as the current user, with `description` = the transcript of R27; then moves
    the document link to it (B-R41 fields, date now);
  - with a lead id (`/ventas 42`): moves the link to that lead if the user can read it;
  - posts an internal note in the conversation (not sent to WhatsApp, no call to Meta):
    "Conversación enlazada a <lead name>." and, on the previous linked document if any,
    "La conversación de WhatsApp pasó a <lead name>.";
  - without lead team on the gateway, it changes nothing and shows "Este número no tiene
    un equipo de ventas para traspasos.".
- **S1-R5.** The gateway form shows `whatsapp_route` at the top of the base's "WhatsApp"
  page, with the help "Un número atiende ventas o soporte, nunca ambos. Para ambos use
  dos números." (our design; services survey Q7 default).

Acceptance tests of step 1 are tests 1 and 2 of section 10.

---

## 4. Requirements: this module

### A. Gateway and support team

- **R1.** This module adds the route value **`support`** ("Crear o continuar un ticket")
  to `whatsapp_route` (S1-R1).
- **R2.** A gateway has a **support team** `whatsapp_ticket_team_id` (many2one
  `helpdesk.ticket.team`). It is required when the route is `support` ("Elija el equipo
  de soporte que recibe los tickets de este número."). It may be set with another route,
  where it only serves `/soporte` (R26) (our design).
- **R3.** The support team's company must be the gateway's company, or the team has no
  company; otherwise saving fails with "El equipo de soporte debe ser de la misma
  empresa que el número de WhatsApp." (our design).
- **R4.** A team may serve several gateways (for example two numbers). A gateway serves
  exactly one team (our design).
- **R5.** A gateway cannot be saved with route `support` until the three legal choices
  of section 7 have a value (R71).

### B. A customer message on a support gateway

The rules below run at step 3 of B-R42 for a support gateway, and also replace step 2
when the linked document is a ticket (R21). "The contact" is the author the base found
(B-R7), or the contact created by R53.

- **R20.** **Blocked or excluded messages** (our design). No ticket is found or created,
  and the message stays only in the conversation, when:
  1. the identity is blocked for support (R56);
  2. the message is an opt-out or opt-in keyword (B-R36);
  3. the message is a `reaction`, a `sticker` or a `system` message (B-R47) and the
     contact has no open ticket (R22);
  4. a creation limit is reached (R54, R55) — this applies only when a **new** ticket
     would be created;
  5. the unknown-number policy is `conversation_only` and the author is not a known
     contact (R53).
- **R21.** **Linked document that is a ticket.** When the conversation's document link
  points to a ticket (any route):
  - if that ticket is **open**, it receives the message, whatever the link's age (the
    base's link lifetime, B-R42 step 2, does not apply to open tickets; our design);
  - if it is **closed**, the base's step 2 is skipped and R23–R24 decide (so a closed
    ticket never silently receives messages). A link to any other document (lead, order,
    invoice, contact) follows the base rules unchanged.
- **R22.** **The contact's open ticket.** Otherwise, the candidates are the open tickets
  whose `partner_id` is the contact (not other contacts of the same company; our
  design), whose team is the gateway's support team, and whose company is the gateway's
  company (or none). If there are several, the one chosen is the one with the latest
  WhatsApp activity (`whatsapp_last_message_date`, R13), then the latest `create_date`,
  then the highest id. The message is posted on it and the conversation's link moves to
  it.
- **R23.** **Recently closed ticket: reopen** (our design). If no open ticket exists,
  the contact's most recently closed ticket in the same team and company (latest
  `closed_date`) is reopened when `closed_date` ≥ message time − `whatsapp_reopen_days`
  days (gateway field, default **7**; 0 = never reopen):
  - its stage becomes the gateway's `whatsapp_reopen_stage_id` if set, else the first
    open stage applicable to the team (OCA `_get_applicable_stages()`, lowest sequence,
    `closed` false);
  - the message is posted on it, then the internal note "Reabierto por un mensaje de
    WhatsApp del cliente." is posted on it;
  - the link moves to it, and the "reopened" update may be sent (R41).
- **R24.** **New ticket.** Otherwise a ticket is created (unless R20 item 4 or 5
  applies) with:

  | Field                 | Value                                                                                                                                                                                                                                                                    |
  | --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | `name`                | `<who>: <summary>` where `<who>` is the contact's name and `<summary>` is the message text with line breaks replaced by spaces, cut to 60 characters and ended with "…" when cut; for a message without text, the type label of R31 (for example `Ana Pérez: (imagen)`). |
  | `description`         | the message body as HTML (the same HTML the base posts), or `<p>(imagen)</p>`-style type label when there is no text.                                                                                                                                                    |
  | `team_id`             | the support team.                                                                                                                                                                                                                                                        |
  | `company_id`          | the team's company, else the gateway's (OCA already takes the team's).                                                                                                                                                                                                   |
  | `partner_id`          | the contact.                                                                                                                                                                                                                                                             |
  | `user_id`             | **empty**, given explicitly, so OCA's "auto assign tickets" company option does not assign the webhook user (our design; automatic assignment is item V3 of the survey).                                                                                                 |
  | `channel_id`          | the ticket channel **"WhatsApp"** created by this module (`helpdesk.ticket.channel`, XML id `mail_gateway_whatsapp_helpdesk.helpdesk_ticket_channel_whatsapp`, no company).                                                                                              |
  | `whatsapp_channel_id` | the conversation (R12).                                                                                                                                                                                                                                                  |
  | stage                 | OCA's default for the team (first applicable stage).                                                                                                                                                                                                                     |

  The ticket is created as the gateway's webhook user (base B-R73). The message is then
  posted on it as the base posts a copy (B-R43), and the link moves to it. The team's
  followers are notified of the new ticket by OCA's "Ticket created" subtype.

- **R25.** **Continuation note** (our design). When R24 creates a ticket and the contact
  has a closed ticket in the same team that R23 did not reopen, the new ticket gets the
  internal note "Continúa del ticket <número anterior>." (with a link to it), and the
  previous ticket gets "El cliente volvió a escribir por WhatsApp; se abrió el ticket
  <número nuevo>.".
- **R26.** **`/soporte`** (our design), a Discuss command on conversations of WhatsApp
  gateways (`channel_types` `["gateway"]`), for users in `mail_gateway.gateway_user` and
  `helpdesk_mgmt.group_helpdesk_user_own` (or above), on any route:
  - without argument: applies R22–R24 to the conversation's contact, as the current
    user, with the gateway's support team, ignoring the limits of R54–R55 and the
    `conversation_only` policy (an agent decided); a ticket created this way has as
    description the transcript of R27; then the link moves to it;
  - with a ticket number (`/soporte HT00042`): moves the link to that ticket if the user
    can read it and it belongs to the gateway's company; a closed ticket is reopened as
    in R23;
  - posts the internal note "Conversación enlazada al ticket <número>." in the
    conversation (no call to Meta), and on the previously linked document, if any and if
    it is not that ticket, "La conversación de WhatsApp pasó al ticket <número>.";
  - if the author of the conversation is a guest (unknown number, no contact), a contact
    is created first as in R53;
  - errors, shown to the user and changing nothing: no support team on the gateway
    ("Este número no tiene un equipo de soporte para traspasos."), unknown number ("No
    se encontró el ticket <texto>."), no access (Community's access error).
- **R27.** **Transcript** (our design). The last 20 messages of the conversation that
  are not internal notes, oldest first, as HTML paragraphs
  `<p><b>dd/mm/aaaa hh:mm Autor:</b> texto</p>` in the user's timezone; attachments are
  listed by name.

### C. What a ticket shows and keeps

- **R10.** **WhatsApp button.** `helpdesk.ticket` inherits the base's
  `mail.whatsapp.document.mixin`: a **WhatsApp** header button on the ticket form opens
  the base composer (B-R10), shown to gateway users when a WhatsApp gateway of their
  companies exists. The recipient defaults to the ticket's `partner_id` (OCA's
  `_whatsapp_get_partner`).
- **R11.** **Gateway default in the composer** (our design). For a ticket with a
  conversation, the composer's gateway is that conversation's gateway; else a support
  gateway whose support team is the ticket's team; else the base rule (B-R11).
- **R12.** **Conversation of a ticket.** `whatsapp_channel_id` is set when R22–R26 route
  a message to the ticket, and when a message is sent from the ticket's composer (the
  conversation the base used). It is replaced when another conversation is used later.
  The ticket form shows, when set, a "Conversación de WhatsApp" smart button opening it
  in Discuss and the window end (B-R20) as "Mensajes libres hasta <fecha>" or "Solo
  plantillas (ventana de 24 horas cerrada)".
- **R13.** **WhatsApp activity date.** `whatsapp_last_message_date` (stored) is the date
  of the latest WhatsApp message (incoming or outgoing) posted on the ticket. Used by
  R22 and as a sortable list column "Último WhatsApp".
- **R14.** **Agent replies from Discuss** (our design). An outgoing message that an
  agent posts in the conversation (not sent from a document) is also posted on the
  conversation's linked document when it is an **open ticket**, as a comment authored by
  the agent with `gateway_type` `whatsapp`, linked as the base links copies (B-R44) and
  **without** a second send to Meta (exactly one HTTP call). So the ticket holds both
  sides of the exchange.
- **R15.** The ticket list and search get a filter "Por WhatsApp" (channel WhatsApp) and
  the kanban card shows the WhatsApp icon (`fa-whatsapp`) for WhatsApp tickets.

### D. Replies, notifications, media

- **R30.** **Notification of the assignee.** A customer message posted on a ticket is a
  comment (B-R43): the ticket's followers are notified as for any comment (Community).
  The assigned user is a follower because Community subscribes the tracked `user_id`
  when it is set. When the assigned user is not a follower (removed by hand), the module
  subscribes them again before posting (our design), so the assignee is always told.
- **R31.** **Media.** Photos (`image`), audio and voice notes (`audio`), videos
  (`video`) and documents (`document`) arrive as attachments on the conversation message
  (base) and on the ticket copy, with the file name Meta gives for documents and the
  base's name otherwise; they appear in the ticket's attachments. A media message
  without caption has no text; its type labels, used by R24, are: `(imagen)`, `(audio)`,
  `(video)`, `(documento)`, `(sticker)`, `(ubicación)`, `(contacto)`.
- **R32.** Media the base could not download (B-R47) create or join a ticket like any
  message; the base's notice is the body.
- **R33.** Agents send photos and documents to the customer from the ticket composer
  (base B-R14, only inside the window).
- **R34.** **Stage on customer reply** (our design). A customer message posted on an
  open ticket does not change its stage. (OCA's `helpdesk_ticket_partner_response` moves
  the stage on e-mail and portal replies only, because it checks the posting user;
  making it react to WhatsApp replies is a later bridge module, section 9.)

### E. Ticket updates to the customer (settings)

- **R40.** **Events and settings.** Each support gateway has, on a "Avisos al cliente"
  group of its form, one setting per event; empty means the event sends nothing:

  | Event    | Setting (field)                                                                                                      | When it fires                                                                            |
  | -------- | -------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
  | Created  | `whatsapp_ack_text` (text, default below)                                                                            | A ticket is created by R24 (not by `/soporte`, not by hand).                             |
  | Assigned | `whatsapp_update_assigned_template_id` (template)                                                                    | `user_id` changes to a non-empty user (not at creation).                                 |
  | Solved   | `whatsapp_update_solved_template_id` (template) and `whatsapp_solved_stage_ids` (stages; empty = every closed stage) | The stage changes from an open stage to a closed stage that is in the list.              |
  | Reopened | `whatsapp_update_reopened_template_id` (template)                                                                    | The stage changes from a closed stage to an open stage, by hand or by R23/R26.           |
  | Rating   | `whatsapp_update_rating_template_id` (template)                                                                      | Right after a "solved" event of the same write (also when the solved template is empty). |

  Template fields only offer templates of the same gateway whose model is
  `helpdesk.ticket`. The "created" acknowledgement is **free text**, because the
  customer has just written and the window is open (our design); the others are
  **templates**, which Meta allows at any time (B-R23).

- **R41.** Updates are sent only for **WhatsApp tickets** (R12), through the ticket's
  conversation and its gateway, as a document message on the ticket (B-R10: chatter
  message with a gateway notification, statuses, failures and retries as in the base). A
  ticket without conversation never gets an update, whatever its contact's links.
- **R42.** The same template is not sent twice for the same event and ticket within 60
  seconds (our design: guards against repeated writes in one save).
- **R43.** Updates follow the base's checks: consent (B-R31–B-R34, with R70's basis),
  window (free text only), and a blocked identity (R56) gets no update. A blocked update
  leaves a failed notification on the ticket message with the reason (B-R54); it never
  raises an error in the user's action (moving a stage must always work).
- **R44.** **Default acknowledgement text** (Spanish, editable): "Recibimos su mensaje.
  Su número de caso es {numero}. Le responderemos por esta vía." Placeholders (our
  design) in all texts of this module: `{numero}` ticket number, `{empresa}` company
  name, `{direccion}` company street, street 2 and city joined by ", " (empty parts left
  out), `{apertura}` next opening time (R51), `{dias}` complaint period (R72). An
  unknown placeholder is sent as written (no error).
- **R45.** **Rating link variable** (our design). The base's template variable kinds
  (B-R25: field, document link) get a third kind, **rating link** ("Enlace de
  valoración"): its value is the record's base URL + `/rate/<token>/5`, where `<token>`
  comes from Community's `_rating_get_access_token(partner)` for the ticket's contact
  (which creates the `rating.rating` request). The Community page at that URL lets the
  customer change the preselected neutral score (value 5) and add a comment; the rating
  is then posted on the ticket (Community `rating_apply`). The kind is accepted on any
  template model, since Community's `rating` gives these methods to every `mail.thread`
  model.
- **R46.** **Demo data** (Spanish, state `draft`, our own texts, model
  `helpdesk.ticket`, category `utility`):
  - "Ticket asignado": "Hola {{1}}, su caso {{2}} está a cargo de {{3}}."
    (`partner_id.name`, `number`, `user_id.name`);
  - "Ticket resuelto": "Hola {{1}}, dimos por resuelto su caso {{2}}. Si necesita algo
    más, responda a este mensaje." (`partner_id.name`, `number`);
  - "Ticket reabierto": "Hola {{1}}, su caso {{2}} está abierto de nuevo." ;
  - "Valore nuestra atención": "Hola {{1}}, ¿cómo le atendimos en el caso {{2}}?
    Valórenos aquí: {{3}}" (`{{3}}` rating link).

  Meta accepts specific feedback requests about a past interaction as utility; a generic
  survey is marketing (sources file §3), so the rating template names the case.

### F. Opening hours

- **R50.** A support gateway may name an opening-hours calendar
  `whatsapp_support_calendar_id` (Community `resource.calendar`, of the gateway's
  company or none). Empty = always open. Holidays are the calendar's global time off
  (`resource.calendar.leaves` without resource), which the business enters; the module
  does not ship a holiday list (our design).
- **R51.** A customer message is **out of hours** when its timestamp is not inside a
  working interval of the calendar (Community `_work_intervals_batch`, leaves counted),
  in the calendar's timezone. Tickets are still created and joined out of hours.
- **R52.** **Out-of-hours reply.** If `whatsapp_closed_hours_text` is set (default
  "Gracias por escribirnos. Estamos fuera de horario y le responderemos a partir del
  {apertura}."), it is sent once as free text to an out-of-hours message, and not again
  to the same conversation until the next opening time has passed (stored on the
  conversation as `whatsapp_closed_reply_until`). `{apertura}` is the start of the next
  working interval, formatted `dd/mm/aaaa hh:mm` in the calendar's timezone. It is sent
  after the ticket is created or joined and after the acknowledgement (R40), so the
  customer gets the case number first.

### G. Unknown numbers and spam

- **R53.** **Unknown numbers.** A gateway setting `whatsapp_unknown_policy` ("Números
  desconocidos"):
  - `create_contact` (default, "Crear contacto y ticket"): when the author is a guest
    (no contact matched, B-R7), a contact is created with name = the WhatsApp profile
    name, else `+<digits>`, else the BSUID; `phone` = `+<digits>` when known; no
    company; `whatsapp_auto_created` true; and a contact link (base) on the gateway with
    the conversation's token and BSUID. The ticket copy and later conversation messages
    have that contact as author.
  - `conversation_only` ("Solo conversación; un agente decide"): no contact and no
    ticket; the message stays in the conversation until an agent uses `/soporte` (R26).
- **R54.** **Ticket limit per identity** (our design): at most
  `whatsapp_ticket_limit_per_day` (default **3**, 0 = no limit) tickets created by R24
  for the same contact on the same gateway in the 24 hours before the message. Over the
  limit, the message stays in the conversation and the conversation gets the internal
  note "No se creó un ticket: este número ya abrió <n> tickets en 24 horas.".
- **R55.** **Limit for unknown numbers** (our design): at most
  `whatsapp_unknown_limit_per_hour` (default **20**, 0 = no limit) contacts created by
  R53 per gateway in the 60 minutes before the message. Over it, R53 is not applied (no
  contact, no ticket), the message stays in the conversation, and a warning naming the
  gateway is logged once per hour.
- **R56.** **Blocking** (our design). The base consent (`mail.whatsapp.consent`) gets
  `support_blocked` (boolean), `support_block_reason` (text), `support_block_date` and
  `support_block_user_id`. A support agent blocks the identity of a ticket's
  conversation with the ticket button "Bloquear número" (reason required); the consent
  of the gateway's company is created if missing. A blocked identity's messages are
  posted only in the conversation: no ticket, no copy on any document, no automatic
  reply, no update. Blocking does not change opt-in or opt-out. Only helpdesk managers
  can unblock ("Desbloquear número" on the consent form). Blocking is per company like
  consent (B-R72).
- **R57.** A keyword opt-out (B-R36) never creates a ticket (R20); if the contact has an
  open ticket, the message is posted on it as usual.

### H. Rights and multi-company

- **R60.** Tickets and contacts are created by the webhook user (base). If that user
  lacks the rights (for example not in `helpdesk_mgmt.group_helpdesk_user`), the message
  stays in the conversation, nothing else is created, and a warning naming the gateway
  and the missing right is logged (our design, like the CRM module).
- **R61.** The WhatsApp button, the composer, "Bloquear número" and `/soporte` need
  `mail_gateway.gateway_user` (base B-R70) and read access to the ticket (OCA sets
  `_mail_post_access = "read"` on tickets). OCA's record rules decide which tickets a
  user can read (personal, team or all tickets).
- **R62.** Gateway settings of this module are readable and writable only by Settings
  administrators, like the rest of the gateway (OCA). The legal-choice log (R71) is
  readable by Settings administrators and helpdesk managers, and nobody can edit or
  delete its lines (our design).
- **R63.** **Multi-company.** A message on gateway G only finds, reopens or creates
  tickets of G's company (or without company) and of G's support team; tickets of the
  same contact in another company are never joined. Consent and blocking are per company
  (B-R72). Templates offered are those of the conversation's gateway.

---

## 5. Data

All names are proposals (our design); the implementer may rename within
`standards/naming.md`, keeping the meaning.

**`mail.gateway`** (extends; WhatsApp gateways only)

| Field                                  | Type                                                                                 | Default          |
| -------------------------------------- | ------------------------------------------------------------------------------------ | ---------------- |
| `whatsapp_route`                       | selection value `support` added (S1-R1)                                              | —                |
| `whatsapp_ticket_team_id`              | many2one `helpdesk.ticket.team`                                                      | —                |
| `whatsapp_reopen_days`                 | integer ≥ 0                                                                          | 7                |
| `whatsapp_reopen_stage_id`             | many2one `helpdesk.ticket.stage` (open stages)                                       | —                |
| `whatsapp_unknown_policy`              | selection `create_contact`, `conversation_only`                                      | `create_contact` |
| `whatsapp_ticket_limit_per_day`        | integer ≥ 0                                                                          | 3                |
| `whatsapp_unknown_limit_per_hour`      | integer ≥ 0                                                                          | 20               |
| `whatsapp_ack_text`                    | text                                                                                 | R44's text       |
| `whatsapp_update_assigned_template_id` | many2one `mail.whatsapp.template`                                                    | —                |
| `whatsapp_update_solved_template_id`   | many2one `mail.whatsapp.template`                                                    | —                |
| `whatsapp_solved_stage_ids`            | many2many `helpdesk.ticket.stage` (closed stages)                                    | —                |
| `whatsapp_update_reopened_template_id` | many2one `mail.whatsapp.template`                                                    | —                |
| `whatsapp_update_rating_template_id`   | many2one `mail.whatsapp.template`                                                    | —                |
| `whatsapp_support_calendar_id`         | many2one `resource.calendar`                                                         | —                |
| `whatsapp_closed_hours_text`           | text                                                                                 | R52's text       |
| `whatsapp_update_consent_basis`        | selection (R70), **no default**                                                      | —                |
| `whatsapp_privacy_notice_mode`         | selection (R72), **no default**                                                      | —                |
| `whatsapp_privacy_notice_text`         | text                                                                                 | R72's text       |
| `whatsapp_complaint_notice_mode`       | selection (R73), **no default**                                                      | —                |
| `whatsapp_complaint_days`              | integer > 0                                                                          | —                |
| `whatsapp_complaint_text`              | text                                                                                 | R73's text       |
| `<choice>_by`, `<choice>_date`         | many2one `res.users`, datetime, read-only, for each of the three legal choices (R71) | —                |

**`helpdesk.ticket`** (extends): inherits `mail.whatsapp.document.mixin`;
`whatsapp_channel_id` many2one `discuss.channel` (index); `whatsapp_gateway_id` related
to the conversation's gateway; `whatsapp_last_message_date` datetime (stored);
`whatsapp_window_end` related (read-only); `whatsapp_created_by_route` boolean (set by
R24, used by R54).

**`discuss.channel`** (extends): `whatsapp_closed_reply_until` datetime.

**`res.partner`** (extends): `whatsapp_auto_created` boolean (R53), with a filter
"Creado por WhatsApp".

**`mail.whatsapp.consent`** (extends): `support_blocked`, `support_block_reason`,
`support_block_date`, `support_block_user_id`, `privacy_notice_date` (R72).

**`mail.whatsapp.template.variable`** (extends): `value_kind` gets `rating_link`.

**`mail.gateway.legal.choice`** (new, our design; read-only log): `gateway_id`,
`setting` (selection: `update_consent_basis`, `privacy_notice_mode`,
`complaint_notice_mode`), `value` (char), `value_label` (char, Spanish label at the
time), `source` (char: the source text of R70–R73 for that value), `user_id`, `date`,
`company_id` (related, for the record rule). Created by the gateway's `write` and
`create`; no `write` or `unlink` for anyone except the superuser.

**`helpdesk.ticket.channel`**: record "WhatsApp" (R24).

**Demo**: the four templates of R46, on no gateway (the user picks one).

---

## 6. Screens

- **Gateway form**, base "WhatsApp" page: route (S1-R5); when route is `support` or a
  support team is set, a group "Soporte" (team, reopen days and stage, unknown-number
  policy, limits), a group "Avisos al cliente" (R40), a group "Horario" (R50, R52), and
  a group "Decisiones legales" (R70–R73) where each choice shows its options with their
  source and, below, "Elegido por <usuario> el <fecha>" and a "Historial" button opening
  the log.
- **Ticket form**: WhatsApp header button (R10), "Bloquear número" (R56, in the action
  menu), smart button "Conversación de WhatsApp" and the window line (R12).
- **Ticket list and kanban**: "Último WhatsApp" column, "Por WhatsApp" filter, icon
  (R13, R15).
- **Discuss**: `/soporte` in WhatsApp conversations (R26); internal notes of R26, R54.
- **Consent form**: blocking fields and "Desbloquear número" (R56).
- Strings and icons are ours; the WhatsApp icon is Font Awesome's `fa-whatsapp`, which
  Community ships. No Enterprise screen, wording or icon is used.

---

## 7. Legal choices (Dominican law)

### 7.1 What is built in because the rule is clear

- **R74.** **Spanish.** Law: Ley 358-05, art. 33 (c), gives consumers the right to
  information in Spanish, including through messaging services. Every default text sent
  to customers by this module (R44, R52, R72, R73) and the demo templates (R46) are in
  Spanish. The texts stay editable (a business may add another language, for its own
  reasons).
- **R75.** **Contents of the privacy notice.** Law: Ley 172-13, art. 5, numeral 3, lists
  what a person must be told before data that needs consent is collected: the purpose
  and recipients, the existence of the file and the identity and address of who is
  responsible for it, and the right to access, correct and delete. The default text of
  R72 contains those four items; whether to send it is a legal choice (R72).
- **R76.** **Honouring opt-out** is already built into the base (B-R32: an opt-out
  blocks every template); this module adds nothing that bypasses it: no legal choice can
  let an update reach an identity that opted out.

### 7.2 Settings, because the rule is open to interpretation

Each choice below has **no default** (R5), lists neutral options in the order shown,
shows each option's source next to it, and records who chose it and when (R71). The
module never picks one; the spec makes no recommendation.

- **R70.** **Basis for ticket updates** (`whatsapp_update_consent_basis`, "Base para
  enviar avisos de tickets"). Question: does a customer who writes to the support number
  about a problem agree, by doing so, to receive updates about that problem?

  | Value                  | Label (Spanish)                       | Behaviour                                                                                                                                                                                                                                                                  | Source shown                                                                                                                                                                           |
  | ---------------------- | ------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `recorded_opt_in`      | "Solo con aceptación registrada"      | Templates sent for a ticket follow the gateway's consent policy unchanged (B-R32).                                                                                                                                                                                         | "Ley 172-13, art. 5, numeral 4 (consentimiento expreso); política de Meta sobre aceptación previa."                                                                                    |
  | `service_relationship` | "El cliente escribió sobre este caso" | For a **WhatsApp ticket** whose conversation holds at least one customer message, a **utility** template sent from that ticket (update or composer) does not need a recorded opt-in. An opt-out still blocks (R76). Marketing templates and other documents are unchanged. | "Ley 172-13, art. 27, numeral 4 (datos de una relación comercial o contractual, necesarios para cumplirla); política de Meta: la aceptación puede ser general si cumple la ley local." |

- **R72.** **Privacy notice** (`whatsapp_privacy_notice_mode`, "Aviso de privacidad").
  Question: is a WhatsApp support conversation a collection of data that requires the
  notice of art. 5, numeral 3, or is the data covered by the exception of art. 27,
  numeral 4, or by a notice the business gives elsewhere?

  | Value           | Label (Spanish)                            | Behaviour                                                                                                                                                                                                                                                                            | Source shown                                                  |
  | --------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------- |
  | `first_contact` | "Enviar aviso al primer mensaje"           | The first customer message of an identity on a gateway of this company gets `whatsapp_privacy_notice_text` as free text, before the acknowledgement; the identity's consent of the company stores `privacy_notice_date` (created without state if missing) and it is not sent again. | "Ley 172-13, art. 5, numeral 3."                              |
  | `elsewhere`     | "No enviar: el aviso se da por otro medio" | Nothing is sent.                                                                                                                                                                                                                                                                     | "Ley 172-13, art. 27, numeral 4; aviso propio de la empresa." |

  Default text (R75): "{empresa} usará los datos de esta conversación para atender su
  solicitud y los guardará en su sistema de atención al cliente. Responsable: {empresa},
  {direccion}. Puede pedir acceso, corrección o eliminación de sus datos respondiendo a
  este chat."

- **R73.** **Complaint period notice** (`whatsapp_complaint_notice_mode`, "Plazo de
  reclamación"). Question: when support is given by WhatsApp for something sold at a
  distance, must the business state, through that channel, the period for complaints?

  | Value        | Label (Spanish)                          | Behaviour                                                                                                                                               | Source shown                                                                                         |
  | ------------ | ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
  | `in_ack`     | "Indicar el plazo en el acuse de recibo" | `whatsapp_complaint_days` is required (> 0); the acknowledgement (R40) is followed, in the same message, by a blank line and `whatsapp_complaint_text`. | "Ley 358-05, art. 62, literal d)."                                                                   |
  | `not_in_ack` | "No indicarlo en WhatsApp"               | Nothing added.                                                                                                                                          | "Ley 358-05, art. 62 (ventas a distancia; el plazo puede informarse en otro documento de la venta)." |

  Default text: "Si desea presentar una reclamación, puede hacerlo por este mismo medio
  dentro de {dias} días."

- **R71.** **Record of each choice.** When a legal-choice field gets a value (on create
  or write, including back to a former value), the gateway stores the user and time in
  `<choice>_by` and `<choice>_date`, and a `mail.gateway.legal.choice` line is created
  with the value, its Spanish label, its source text, the user and the time. Lines are
  never changed or deleted (R62). Changing a choice is allowed at any time.

### 7.3 Tax

No tax rule applies: the module creates no invoice, payment or accounting entry. Meta's
per-message charges are Meta's invoice to the business, outside this module.

---

## 8. Integrations

| Integration                | Spec                                                                     | Failure handling                                                                                                           |
| -------------------------- | ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| Meta WhatsApp Cloud API    | Through the base only (base spec §3, §11); no new endpoint.              | Base: blocked or failed sends become failed notifications on the ticket message (B-R54); temporary errors retried (B-R55). |
| OCA `helpdesk_mgmt`        | Ticket creation, stages, teams, rules (sources §1).                      | R60: missing rights keep the message in the conversation.                                                                  |
| Community `rating`         | `/rate/<token>/<rate>` page, `_rating_get_access_token`, `rating_apply`. | A missing contact on the ticket: the rating variable renders a single space (base B-R26 rule for empty values).            |
| Community `resource`       | `resource.calendar` work intervals and global leaves.                    | No calendar = always open.                                                                                                 |
| Community Discuss commands | `discuss.channel_commands` registry, `execute_command_<name>` methods.   | Errors shown to the user only; nothing changed.                                                                            |

---

## 9. Out of scope

- Automatic assignment of tickets (survey V3), SLA targets (OCA `helpdesk_mgmt_sla`),
  e-mail ratings (OCA `helpdesk_mgmt_rating`; a business that turns on both WhatsApp and
  e-mail rating requests gets both).
- Merging the conversations of one person on two numbers or two BSUIDs (base spec §13).
- Chatbots, menus, WhatsApp Flows, interactive lists to choose a department (a business
  that needs two departments uses two numbers, S1-R5).
- Transcribing audio, reading text from photos.
- A shipped list of Dominican public holidays (R50; the business enters them, or uses
  OCA `hr_holidays_public` for its own calendars).
- Deleting customer media after a period (see Q5).
- Moving a ticket's stage when the customer answers on WhatsApp, as OCA's
  `helpdesk_ticket_partner_response` does for e-mail (R34): a later bridge module.
- Moving a ticket to a lead through OCA `helpdesk_mgmt_crm`'s wizard and moving the
  conversation with it: agents use `/ventas` (S1-R4) after converting.
- Any Odoo Enterprise or Odoo Online behaviour or data.

---

## 10. Acceptance tests

### 10.1 Common data

Unless a test says otherwise, the data of **base spec §10.1** is used (companies C1
"Demo Company" and C2, users `agent`, `plain`, `hook`, gateway G1 with its keys, fake
Meta, webhook helper, contacts P1 "Ana Pérez" `+18095550101` and P2 "Luis Gómez"
`+18095550102`, consent K1 of P1 `opt_in`), with these changes:

- Clock frozen at **2027-01-04 14:00:00 UTC** (Monday, 10:00 in
  `America/Santo_Domingo`).
- `helpdesk_mgmt`'s data is loaded. Its stages are called here by our Spanish names for
  OCA's records (tests use the XML ids): Nuevo `helpdesk_ticket_stage_new` (1), En curso
  `…_in_progress` (2), En espera `…_awaiting` (3) are open; Hecho `…_done` (4),
  Cancelado `…_cancelled` (5), Rechazado `…_rejected` (6) are closed. The company option
  "auto assign tickets" is left at OCA's default (true).
- Users: `agent` and `hook` also get `helpdesk_mgmt.group_helpdesk_user`; user
  **agent2** "Marta Díaz": internal, `mail_gateway.gateway_user`,
  `helpdesk_mgmt.group_helpdesk_user`, company C1; user **manager**: as agent plus
  `helpdesk_mgmt.group_helpdesk_manager`; user **admin2**: `base.group_system`.
- Team **TS** "Soporte técnico", company C1, members agent, agent2 and hook. Team **TV**
  "Ventas postventa", company C1, members agent.
- G1: name "Soporte", route `support`, support team TS, reopen days 7, no reopen stage,
  unknown policy `create_contact`, limits 3 and 20, **`whatsapp_ack_text` empty** (so
  only tests about it see an acknowledgement), no update templates, no calendar,
  `whatsapp_closed_hours_text` empty, consent basis `service_relationship`, privacy
  notice `elsewhere`, complaint notice `not_in_ack`, all three chosen by the admin user
  at 2027-01-01 12:00 UTC.
- Template **TA** "Ticket asignado", `template_name` `ticket_assigned`, `es`, `utility`,
  model `helpdesk.ticket`, body `Hola {{1}}, su caso {{2}} está a cargo de {{3}}.`,
  variables `partner_id.name`, `number`, `user_id.name`, approved, `template_uid`
  `300000000000011`, gateway G1. **TR** "Ticket resuelto", `ticket_solved`, body
  `Hola {{1}}, dimos por resuelto su caso {{2}}.`, variables `partner_id.name`,
  `number`. **TO** "Ticket reabierto", `ticket_reopened`, body
  `Hola {{1}}, su caso {{2}} está abierto de nuevo.`. **TV1** "Valoración",
  `ticket_rating`, body `Hola {{1}}, valore el caso {{2}}: {{3}}`, `{{3}}` rating link.
  All `utility`, approved, G1.
- **M(from, id, ts, text, name)** is base spec §10.1's incoming message with defaults
  from `18095550101`, id `wamid.IN1`, **ts `"1799070900"` (2027-01-04 13:55:00 UTC)**,
  text `Hola`, profile name `Ana`.
- "The ticket of P1" below means the only `helpdesk.ticket` with `partner_id` P1 unless
  stated. Ticket numbers come from OCA's sequence and are read from the record, written
  `<n>` below.

### 10.2 Step 1: routing (in `mail_gateway_whatsapp_document` and `mail_gateway_whatsapp_crm` tests)

1. **(S1-R1, S1-R2)** With `mail_gateway_whatsapp_crm` installed, G1 route `none`,
   `whatsapp_lead_team_id` = team "WhatsApp": M(from `18095550199`, id `wamid.IN12`) →
   no `crm.lead` created; the message is only in the conversation. Route `sales` → one
   lead "WhatsApp: Ana". Route `sales` without lead team → ValidationError "Elija el
   equipo de ventas que recibe los leads de este número.". `whatsapp_route` holds one
   value (it is a selection field).
2. **(S1-R3, S1-R4)** A gateway with lead team and route `none` before the update gets
   route `sales` after running the migration. In a conversation of P1 linked to P1
   (contact), `/ventas` as agent (sales user) → a lead for P1 in the lead team, the
   conversation linked to it, the internal note "Conversación enlazada a <lead name>."
   in the conversation, "La conversación de WhatsApp pasó a <lead name>." on P1, and no
   call to the fake Meta. On a gateway without lead team → the message "Este número no
   tiene un equipo de ventas para traspasos." and nothing changed.

### 10.3 Gateway

3. **(R1–R5)** Setting G1 route `support` without support team → ValidationError "Elija
   el equipo de soporte que recibe los tickets de este número.". Team of C2 on G1 (C1) →
   "El equipo de soporte debe ser de la misma empresa que el número de WhatsApp.". A new
   gateway with route `support`, team TS and `whatsapp_update_consent_basis` empty →
   ValidationError naming "Base para enviar avisos de tickets"; with all three choices
   set → saved.

### 10.4 New conversation, open, closed and several tickets

4. **(R20, R24, R12, R13, R30)** M() → HTTP 200. One ticket: name `Ana Pérez: Hola`,
   description `<p>Hola</p>`, team TS, company C1, partner P1, **user empty** (although
   hook is in TS and auto assign is on), channel "WhatsApp", stage Nuevo,
   `whatsapp_channel_id` = P1's conversation on G1, `whatsapp_last_message_date`
   2027-01-04 13:55:00. Its chatter has the message `Hola`, author P1, `gateway_type`
   `whatsapp`. The conversation's document link is the ticket. TS's followers got the
   ticket-created notification. No call to the fake Meta.
5. **(R22)** After test 4, M(id `wamid.IN2`, ts `"1799070960"`, text
   `Sigue sin funcionar`) → no new ticket; the message is on the same ticket.
6. **(R24)** M(text
   `La impresora del segundo piso no imprime desde ayer en la tarde y ya la reiniciamos`)
   → ticket name
   `Ana Pérez: La impresora del segundo piso no imprime desde ayer en la tarde y y…` (60
   characters of text, then "…").
7. **(R23)** P1 has ticket X (team TS) in stage Hecho with `closed_date` 2027-01-01
   14:00 UTC; no other ticket. M() → no new ticket; X is in stage Nuevo; X's chatter has
   `Hola` then the note "Reabierto por un mensaje de WhatsApp del cliente."; the
   conversation links to X. With G1's reopen stage = En curso → X goes to En curso.
8. **(R23, R25)** X closed on 2026-12-25 14:00 UTC (10 days ago). M() → a new ticket Y;
   Y has the note "Continúa del ticket <X>."; X has "El cliente volvió a escribir por
   WhatsApp; se abrió el ticket <Y>."; X stays closed. With reopen days 0 and X closed
   one hour ago → also a new ticket.
9. **(R21)** The conversation is linked to X (closed 2027-01-03, link date 2027-01-03).
   M() → X is reopened (R23), not silently given the message while closed. The
   conversation linked to an **open** ticket Z with link date 2026-11-01 (older than the
   base's 30 days) → M() goes to Z.
10. **(R22)** P1 has two open tickets in TS: A (created 2027-01-02, last WhatsApp
    2027-01-03 10:00) and B (created 2027-01-03, last WhatsApp 2027-01-02 10:00); the
    conversation has no link. M() → posted on A only. If neither has a WhatsApp date →
    on B (latest creation). If P1's only open ticket is in team TV → a new ticket in TS.
11. **(R20)** M(text `BAJA`) with no open ticket → K1 `opt_out` (base), no ticket. A
    `sticker` message with no open ticket → no ticket. A `reaction` with an open ticket
    → handled by the base (posted as a reply in the conversation), no new ticket.

### 10.5 Replies, agents, media

12. **(R30)** Ticket of test 4 assigned to agent2 → agent2's partner is a follower.
    agent2 removed from followers by hand; M(id `wamid.IN2`) → agent2 is a follower
    again and has a `mail.notification` for the ticket copy of `wamid.IN2`.
13. **(R14)** After test 4, agent posts `Ya lo revisamos` in the conversation in Discuss
    → exactly one call to the fake Meta (a text to `+18095550101`); the ticket has a
    message `Ya lo revisamos`, author agent, `gateway_type` `whatsapp`; the conversation
    message's `gateway_message_id` is that ticket message.
14. **(R10, R11, R12)** As agent, on the ticket of test 4, the WhatsApp button opens the
    composer with contact P1, number `+18095550101` and gateway G1; sending TA → fake
    Meta receives template `ticket_assigned` with parameters `["Ana Pérez", "<n>", " "]`
    (no assignee: empty value sent as a space, B-R26); the ticket's chatter has the
    rendered message.
15. **(R31, R24)** M with
    `{"type": "image", "image": {"id": "555", "mime_type": "image/jpeg"}}` (no caption),
    the fake answering `GET /v27.0/555` with a media URL and the bytes
    `\xff\xd8\xff\xe0TEST` → a ticket `Ana Pérez: (imagen)`, description
    `<p>(imagen)</p>`, one `ir.attachment` on the ticket with mimetype `image/jpeg`. An
    `audio` message (`audio/ogg`) on that ticket → a second attachment `audio/ogg`. A
    `document` message with `filename` `factura.pdf`, caption `Esta es la factura` →
    body `Esta es la factura`, attachment named `factura.pdf`.
16. **(R32, R34)** M with an `image` whose download the fake answers with HTTP 500 and
    caption `Pantalla rota` → a ticket named
    `Ana Pérez: Pantalla rota (The image could not be downloaded.)` (the base's body, in
    the webhook user's language, English in this test), with no attachment. A customer
    message on a ticket in En espera leaves it in En espera.

### 10.6 Ticket updates

17. **(R40, R44)** G1 ack text `Recibimos su mensaje. Su número de caso es {numero}.` →
    M() → one free-text call with body
    `Recibimos su mensaje. Su número de caso es <n>.`. M(id `wamid.IN2`) → no second
    acknowledgement. `/soporte` creating a ticket (test 33) → no acknowledgement.
18. **(R40, R41)** G1 assigned template TA. After test 4, agent sets user agent2 → one
    template call, parameters `["Ana Pérez", "<n>", "Marta Díaz"]`; setting it again to
    agent2 → no call; to empty → no call. A ticket of P1 created by hand (no
    conversation) assigned to agent2 → no call, although P1 has a contact link.
19. **(R40)** G1 solved template TR, solved stages [Hecho]. Ticket of test 4 moved to
    Hecho → one call `ticket_solved` `["Ana Pérez", "<n>"]`; another ticket moved to
    Cancelado → no call. Solved stages empty → Cancelado also sends.
20. **(R40, R23)** G1 reopened template TO. Ticket in Hecho moved by agent to En curso →
    one `ticket_reopened` call. Test 7's reopening by a customer message → one
    `ticket_reopened` call too.
21. **(R40, R45)** G1 rating template TV1, solved template empty. Ticket of test 4 moved
    to Hecho → one call whose third parameter is `<base url>/rate/<token>/5`, where a
    `rating.rating` with that `access_token` exists for the ticket (`res_model`
    `helpdesk.ticket`), partner P1. Applying rate 10 with that token through Community's
    `rating_apply` posts the rating on the ticket.
22. **(R42)** With the data of test 19, the ticket is moved Hecho → En curso → Hecho
    within the same (frozen) second → one `ticket_solved` call, not two.
23. **(R43)** Fake Meta answers error 131026 to the TA send → the stage change succeeds,
    the ticket message's notification is an exception `[131026] …`; no error is raised
    to the user.

### 10.7 Legal choices

24. **(R70)** P2 writes M(from `18095550102`, id `wamid.IN20`) → ticket T2 for P2 (no
    consent for P2). G1 template TA set; basis `service_relationship`; assigning T2 to
    agent2 → template sent. Basis `recorded_opt_in`, policy `all_templates` → no call;
    the ticket message's notification is an exception with the base's opt-in reason
    (B-R34: "This person has not opted in to WhatsApp messages from Demo Company.",
    which the base has not translated yet). K1 (P1) set to `opt_out` → under both bases
    TA to P1 is blocked with the opt-out reason (R76).
25. **(R70)** Basis `service_relationship`. A ticket of P2 created by hand (no
    conversation) → sending TA from its composer is blocked (no opt-in). A marketing
    template of model `helpdesk.ticket` sent from T2 → blocked (no opt-in).
26. **(R71, R62)** As admin2 at 2027-01-04 14:00, G1's privacy notice set to
    `first_contact` → G1 shows "Elegido por <admin2> el 04/01/2027 10:00" (user's
    timezone); a log line (G1, `privacy_notice_mode`, `first_contact`, "Enviar aviso al
    primer mensaje", "Ley 172-13, art. 5, numeral 3.", admin2, 2027-01-04 14:00:00). Set
    back to `elsewhere` → a second line; the first is unchanged. agent cannot read the
    log; manager can; nobody (not even admin2) can write or delete a line.
27. **(R72, R75)** Privacy `first_contact`, ack text as test 17, company C1 street
    "Calle Ficticia 10", city "Santo Domingo". M(from `18095550102`, id `wamid.IN21`) →
    two free-text calls in this order: first the notice
    `Demo Company usará los datos de esta conversación para atender su solicitud y los guardará en su sistema de atención al cliente. Responsable: Demo Company, Calle Ficticia 10, Santo Domingo. Puede pedir acceso, corrección o eliminación de sus datos respondiendo a este chat.`,
    then the acknowledgement. P2's consent of C1 has `privacy_notice_date` 2027-01-04
    14:00:00 and no state. M(from `18095550102`, id `wamid.IN22`) → no second notice.
28. **(R73)** Complaint notice `in_ack` without days → ValidationError. With 15 days and
    ack text as test 17 → M() sends one call with body
    `Recibimos su mensaje. Su número de caso es <n>.\n\nSi desea presentar una reclamación, puede hacerlo por este mismo medio dentro de 15 días.`.

### 10.8 Opening hours

29. **(R50, R51, R52)** Calendar "Horario de soporte", timezone `America/Santo_Domingo`,
    Monday–Friday 08:00–17:00; G1 uses it with the default closed-hours text. Clock
    2027-01-02 14:10 UTC. M(ts `"1798898400"`, 2027-01-02 14:00 UTC, Saturday 10:00
    local) → a ticket is created; one free-text call
    `Gracias por escribirnos. Estamos fuera de horario y le responderemos a partir del 04/01/2027 08:00.`.
    M(id `wamid.IN2`, ts `"1798899000"`) → no second reply. Clock 2027-01-04 14:00 UTC,
    M(id `wamid.IN3`, ts `"1799070900"`, Monday 09:55 local) → no reply.
30. **(R50)** A global leave on 2027-01-06 (all day, local). Clock 2027-01-06 15:00 UTC,
    M(id `wamid.IN4`, ts `"1799247600"`, Wednesday 11:00 local) → reply with
    `…a partir del 07/01/2027 08:00.`. G1 without calendar → never a reply.

### 10.9 Unknown numbers and spam

31. **(R53)** M(from `18095550199`, id `wamid.IN30`, name `Carla`) → a contact "Carla",
    phone `+18095550199`, `whatsapp_auto_created`, no company, with a contact link on G1
    token `18095550199`; a ticket `Carla: Hola` with that contact; the ticket message's
    author is Carla. With an empty profile name → contact named `+18095550199`.
32. **(R53, R26)** Policy `conversation_only`: M(from `18095550198`, id `wamid.IN31`) →
    no contact, no ticket, message only in the conversation.
33. **(R26, R27)** Continuing test 32, agent types `/soporte` in that conversation → a
    contact `Ana` with phone `+18095550198` and a ticket in TS whose description holds
    `<b>04/01/2027 09:55 Ana:</b> Hola`; the conversation links to it; the internal note
    "Conversación enlazada al ticket <n>." is in the conversation; no call to the fake
    Meta. `/soporte HT99999` → "No se encontró el ticket HT99999." and nothing changed.
    On a gateway without support team → "Este número no tiene un equipo de soporte para
    traspasos.".
34. **(R26)** The conversation of P1 is linked to P1 (sent from the contact).
    `/soporte <number of closed ticket X>` → X reopened, linked, and P1's chatter has
    "La conversación de WhatsApp pasó al ticket <X>.".
35. **(R54)** P1 has three closed tickets in TS created by R24 at 2027-01-03 15:00,
    18:00 and 21:00 UTC; reopen days 0. M() → no ticket; the conversation has the note
    "No se creó un ticket: este número ya abrió 3 tickets en 24 horas.". Same data with
    the first created at 2027-01-03 13:00 (more than 24 hours) → a ticket is created.
36. **(R55)** Unknown limit 2. Unknown numbers `18095550191`, `18095550192`,
    `18095550193` write in that order at 13:55 (ids `wamid.IN32`, `wamid.IN33`,
    `wamid.IN34`) → contacts and tickets for the first two; the third has neither, and
    one warning naming "Soporte" is logged.
37. **(R56)** As agent on P1's ticket, "Bloquear número" with reason
    `Mensajes ofensivos` → K1 `support_blocked`, reason, user agent, date now; K1's
    opt-in is unchanged. M(id `wamid.IN40`) → only in the conversation: not on the
    ticket, no new ticket, no acknowledgement (ack text set), no update. agent cannot
    unblock (access error); manager can, and then M(id `wamid.IN41`) reaches the ticket.

### 10.10 Rights and multi-company

38. **(R61)** plain does not see the WhatsApp button on tickets; calling the composer
    action as plain raises an access error. A user with `group_helpdesk_user_own` only
    and the gateway group cannot open the composer on a ticket of TS assigned to agent2
    (access error from the ticket's record rules).
39. **(R60)** hook without any helpdesk group: M() → no ticket, no contact created by
    R53 for an unknown number, the message is in the conversation, and a warning naming
    G1 is logged.
40. **(R63)** G2 (C2) route `support` with team TS2 "Soporte C2" (company C2), legal
    choices set. P1 has an open ticket in TS (C1). M on G2 (`phone_number_id`
    `100000000000002`) → a new ticket in TS2, company C2; the C1 ticket gets nothing. K1
    `support_blocked` in C1 does not block P1 on G2.

### 10.11 Browser tours (HttpCase)

41. **(R10, R12, R14)** Tour "whatsapp_helpdesk_reply": as agent, open the ticket of
    test 4, see "Mensajes libres hasta 05/01/2027 09:55", click WhatsApp, write
    `Ya lo revisamos`, Send; the chatter shows the message with the WhatsApp marker.
42. **(R26)** Tour "whatsapp_helpdesk_command": as agent, open P2's conversation in
    Discuss, type `/soporte`, send; the note "Conversación enlazada al ticket" appears;
    open the ticket from the note's link.

### 10.12 Translation

43. **(R74, all strings)** With `es_DO` loaded, the gateway fields' labels and the
    selection labels of R53, R70, R72, R73 read as in this spec; the default texts of
    R44, R52, R72, R73 on a new gateway equal this spec's texts.

---

## 11. Text catalogue (Spanish, as users see it)

| Where               | Text                                                                                                                                                                         |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Route values        | "Solo en la conversación", "Crear o continuar un lead", "Crear o continuar un ticket"                                                                                        |
| Route field / help  | "Mensajes nuevos sin documento" / "Un número atiende ventas o soporte, nunca ambos. Para ambos use dos números."                                                             |
| Support team field  | "Equipo de soporte"                                                                                                                                                          |
| Reopen days / stage | "Reabrir tickets cerrados hace menos de (días)" / "Etapa al reabrir"                                                                                                         |
| Unknown policy      | "Números desconocidos": "Crear contacto y ticket", "Solo conversación; un agente decide"                                                                                     |
| Limits              | "Tickets por número en 24 horas", "Contactos nuevos por hora"                                                                                                                |
| Update fields       | "Acuse de recibo", "Aviso de asignación", "Aviso de resolución", "Etapas de resolución", "Aviso de reapertura", "Solicitud de valoración"                                    |
| Hours               | "Horario de atención", "Respuesta fuera de horario"                                                                                                                          |
| Legal group         | "Decisiones legales", "Elegido por {usuario} el {fecha}", "Historial"                                                                                                        |
| Ticket              | "Conversación de WhatsApp", "Mensajes libres hasta {fecha}", "Solo plantillas (ventana de 24 horas cerrada)", "Último WhatsApp", "Por WhatsApp", "Bloquear número", "Motivo" |
| Consent             | "Bloqueado para soporte", "Desbloquear número", "Aviso de privacidad enviado"                                                                                                |
| Contact filter      | "Creado por WhatsApp"                                                                                                                                                        |
| Variable kind       | "Enlace de valoración"                                                                                                                                                       |
| Channel record      | "WhatsApp"                                                                                                                                                                   |
| Notes and messages  | as written in R23, R25, R26, R54, S1-R4                                                                                                                                      |
| Errors              | as written in R2, R3, R26, S1-R2, S1-R4                                                                                                                                      |
| Customer texts      | R44, R52, R72, R73                                                                                                                                                           |

---

## 12. Work plan (separate issues)

| Step | Issue scope                                                                                                                                                                                                        | Modules touched                                               | Depends on | Can run in parallel with | Tests                    |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------- | ---------- | ------------------------ | ------------------------ |
| 1    | Exclusive route field, CRM gated by route, migration, `/ventas` (S1-R1–S1-R5)                                                                                                                                      | `mail_gateway_whatsapp_document`, `mail_gateway_whatsapp_crm` | —          | —                        | 1, 2                     |
| 2    | Module skeleton, team, ticket routing and creation, closed and several tickets, `/soporte`, replies, media, rights (R1–R5 without R5's legal check, R10–R15, R20–R27, R30–R34, R53 `create_contact` only, R60–R63) | `mail_gateway_whatsapp_helpdesk` (new)                        | 1          | —                        | 3–16, 31, 33, 34, 38–42  |
| 3    | Ticket updates and rating link (R40–R46)                                                                                                                                                                           | this module                                                   | 2          | 4, 5, 6                  | 17–23                    |
| 4    | Unknown-number policy, limits, blocking (R53 `conversation_only`, R54–R57)                                                                                                                                         | this module                                                   | 2          | 3, 5, 6                  | 32, 35–37                |
| 5    | Opening hours (R50, R51, R52)                                                                                                                                                                                      | this module                                                   | 2          | 3, 4, 6                  | 29, 30                   |
| 6    | Legal choices, log, privacy and complaint notices, R5's check (R5, R70–R76)                                                                                                                                        | this module                                                   | 2          | 3, 4, 5                  | 3 (last part), 24–28, 43 |

Steps 3–6 each own a separate group on the gateway form and separate fields, so they can
be built at the same time on separate branches; they meet only in the order of automatic
texts for one message, fixed here: privacy notice (6), acknowledgement with complaint
text (3, 6), out-of-hours reply (5). Step 6's `service_relationship` plugs into the
base's consent check (`mail.whatsapp.consent._whatsapp_block_reason`) and is tested with
composer sends, so it does not wait for step 3.

Step 6 also adds a gate (our design: never pick silently): a support gateway whose legal
choices are not all set shows the warning "Faltan decisiones legales: este número no
enviará avisos hasta que se elijan." on its form and **sends no update, notice or
acknowledgement**; tickets are still created. Gateways set to `support` before step 6 is
installed start in that state. Steps 2–5 work without the choices; the maintainer should
merge step 6 before tagging any release that contains step 3.

## Open questions

Each question has a default so implementation can start; they are repeated in the PR's
questions file.

- **Q1. Route name and `none` default for existing gateways.** _Default: S1-R3 maps
  gateways with a lead team to `sales`, all others to `none`._
- **Q2. Reopen window.** _Default: 7 days (R23); 0 turns reopening off._
- **Q3. Unknown numbers.** _Default: `create_contact` (R53), so updates and the button
  work; businesses worried about spam choose `conversation_only`._
- **Q4. Limits.** _Default: 3 tickets per number per 24 hours, 20 new contacts per
  gateway per hour (R54, R55)._
- **Q5. Retention of customer media and conversations.** Ley 172-13 has principles on
  data quality and deletion that we did not read closely enough to build a rule on.
  _Default: no automatic deletion; media follow the ticket. A later issue may add a
  retention setting as a legal choice._
- **Q6. Ley 310-14 (unsolicited commercial messages).** Its official copy could not be
  fetched (sources §4.3), so no rule is built on it. Ticket updates are utility
  templates about the customer's own case, not commercial messages. _Default: no setting
  for it in this module; the base's consent policy governs marketing templates._
- **Q7. Ley 358-05 copy.** The only official copy reached (MICM) carries the heading
  "Proy. de ley" on its pages. _Default: the article numbers used (33 c, 62 d) are shown
  as sources in the legal choices; the maintainer may correct them from the Gaceta
  Oficial text without changing behaviour._
- **Q8. Rating score preselected.** _Default: the link opens Community's page with the
  neutral score preselected (5); the customer changes it there._
- **Q9. Meta error 131064** (utility volume cap, sources §3) is not in the base's error
  table, so the base treats it as permanent. _Default: unchanged here; a base issue may
  class it as temporary._
