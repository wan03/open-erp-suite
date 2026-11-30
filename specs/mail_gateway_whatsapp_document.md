---
module: mail_gateway_whatsapp_document
status: ready
spec_session: ca752cda-5392-43a6-9e0b-710a981c7cbf
date: 2026-11-30
---

# WhatsApp conversations on business documents (mail_gateway_whatsapp_document)

## Purpose

Sales and support staff want to talk to customers on WhatsApp from the record they are
working on: a lead or opportunity, a contact, a quotation or sales order, or a customer
invoice. They send an approved message template filled from the record, answer freely
while the customer's 24-hour service window is open, and see the customer's replies and
the delivery and read status of each message in the record's chatter. Marketing teams
later want a WhatsApp step in their `automation_oca` campaigns. Everything goes through
Meta's official WhatsApp Business Cloud API.

This spec covers issue #41. It has three parts:

- **Survey and decision** (sections 1 and 2): what OCA already has. Decision: **build
  on** OCA's `mail_gateway_whatsapp` (OCA/mail, 19.0, released). No port and no new
  connector.
- **Phase 1** (sections 3 to 11), specified in full and ready to implement. It is two
  modules of ours:
  - `mail_gateway_whatsapp_document`: sending from any document, the 24-hour window,
    consent (opt-in and opt-out), replies threaded into the document, statuses and
    failure handling, and fixes to the OCA connector's webhook handling;
  - `mail_gateway_whatsapp_crm`: the CRM, sales and invoicing glue (buttons, lead
    contact creation, leads from new conversations).
- **Phase 2** (section 12): `automation_oca_whatsapp`, a WhatsApp step for
  `automation_oca` campaigns. Its requirements are given, but it is **not** part of the
  `ready` status; it gets its own issue once phase 1 is merged.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"**Provided by OCA**" marks behaviour that `mail_gateway` or `mail_gateway_whatsapp`
already has on 19.0 and that our modules rely on without re-implementing it. "**Meta**"
marks a rule taken from Meta's public Cloud API documentation (sources file, section 3).

### Terms used in this spec

| Term                 | Meaning                                                                                                                                                                                                                     |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Gateway              | One `mail.gateway` record of type `whatsapp` (provided by OCA): one WhatsApp business phone number of one Meta app, with its access token, phone number ID, account ID, API version, app secret and verify token.           |
| Conversation         | The OCA `discuss.channel` of type `gateway` that holds every message exchanged with one WhatsApp user on one gateway. Its `gateway_channel_token` identifies the user (section 3.2).                                        |
| Contact link         | OCA's `res.partner.gateway.channel`: "this contact is this WhatsApp user on this gateway". At most one per contact and gateway (OCA constraint).                                                                            |
| Document             | Any record of a model that inherits `mail.thread`: `crm.lead`, `res.partner`, `sale.order`, `account.move` and others.                                                                                                      |
| Document message     | The chatter message posted on the document when a WhatsApp message is sent from it or copied to it.                                                                                                                         |
| Gateway notification | OCA's `mail.notification` of type `gateway`. A message sent from a document has two: one on the document message and one on the conversation message. Both carry the same WhatsApp message ID once sent (provided by OCA).  |
| wamid                | The WhatsApp message ID Meta returns for a sent message and puts in incoming messages and status webhooks (`messages[].id`, `statuses[].id`).                                                                               |
| BSUID                | Meta's business-scoped user ID (`user_id`, `from_user_id`, `recipient_user_id`), for example `US.13491208655302741918`: a two-letter country code, a dot, then up to 128 alphanumeric characters. Present in every webhook. |
| Service window       | **Meta:** 24 hours from the WhatsApp user's last incoming message (or call), renewed by each new one. Free-form ("non-template") messages may be sent only while it is open; templates may be sent at any time.             |
| Template             | OCA's `mail.whatsapp.template`: a Meta message template with its name, language, category (`marketing`, `utility`, `authentication`), body, variables, buttons and status (provided by OCA).                                |
| Consent              | Our `mail.whatsapp.consent` record: whether a phone number (or BSUID) has opted in to, or out of, WhatsApp messages from one company, and whether it stopped marketing messages in WhatsApp itself (section 6).             |
| Document link        | Our pointer from a conversation to the document that last sent a message in it, used to copy the customer's replies to that document (section 7).                                                                           |
| Fake Meta            | The test double of section 10.1 that replaces every HTTP call to `graph.facebook.com` and media URLs in tests.                                                                                                              |

---

## 1. Survey of open modules (measured 2026-11-30)

### 1.1 Candidates

| Module                               | Repository                                     | Versions and state on 2026-11-30                                                                                                                                                                                                                      | Licence | Authors / maintainers                                                                                                                                                                           | Last activity         | Use for this issue                                                          |
| ------------------------------------ | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- | --------------------------------------------------------------------------- |
| `mail_gateway`                       | OCA/mail (19.0, 20.0), OCA/social (16.0–18.0)  | **19.0 merged** (OCA/mail PR #202 migration, then #321, #324, #353). Manifest `19.0.1.2.2`. Released on PyPI as `odoo-addon-mail_gateway` `19.0.1.2.2` (2026-11-19). Open 19.0 PRs: #299, #300 (Discuss fixes), #318 (drops an unused token field).   | AGPL-3  | Authors "Creu Blanca, Dixmit, OCA". No `maintainers` key in the manifest. Contributors: Enric Tobella, Olga Marco, Tecnativa (Carlos Roca, Eduardo Ezerouali, Carlos Lopez), Vitalijus Gavinas. | 2026-11-19 (commits)  | **Depend on it** (brought by `mail_gateway_whatsapp`).                      |
| `mail_gateway_whatsapp`              | OCA/mail (19.0), OCA/social (16.0–18.0)        | **19.0 merged** (migration commit `b2377f35` by duc.tdm, PR #321 by Carlos Roca merged 2026-11-18). Manifest `19.0.1.0.1`. Released on PyPI as `odoo-addon-mail_gateway_whatsapp` `19.0.1.0.1.1` (2026-11-20). Python dependency `requests_toolbelt`. | AGPL-3  | Same authors. Contributors: Olga Marco, Enric Tobella, Tecnativa (Carlos Lopez, Carlos Roca, Pedro M. Baeza), Adrien Didot, Julio Santa Cruz, Marcel Savegnago. Funded by AEOdoo.               | 2026-11-19            | **Depend on it.** It is the Cloud API connector (section 2).                |
| `mail_gateway_whatsapp_message_echo` | OCA/social PR #1912 (18.0)                     | Open since 2026-09-03, not merged. 18.0 only.                                                                                                                                                                                                         | AGPL-3  | Neitherkx                                                                                                                                                                                       | 2026-10-26            | Not used (WhatsApp Business app "echo" messages; out of scope, section 13). |
| `mail_message_import_whatsapp`       | OCA/social PRs #1962 (18.0), #1963 (17.0)      | Open since 2026-11-03, not merged. No 19.0.                                                                                                                                                                                                           | AGPL-3  | oliverg09                                                                                                                                                                                       | 2026-11-04            | Not used (imports exported chat files).                                     |
| `website_whatsapp`                   | OCA/website                                    | Released up to 18.0 (`18.0.1.0.1.3`). 19.0 migration PRs #1154 (2026-01-09) and #1207 (2026-07-27) open.                                                                                                                                              | AGPL-3  | Studio73                                                                                                                                                                                        | 2026-11-09 (PR #1207) | Not used: a website button that opens a `wa.me` link; no API.               |
| `web_phone_field_whatsapp`           | OCA/web                                        | 16.0 only (`16.0.1.0.0.4`). No 19.0 branch or PR found.                                                                                                                                                                                               | LGPL-3  | Binhex                                                                                                                                                                                          | 2026-11-13 (PR #3030) | Not used: a `wa.me` link next to phone fields; no API.                      |
| `sms_whatsapp_meta`                  | OCA/connector-telephony PR #361 (13.0)         | Closed without merge (2026-08-02).                                                                                                                                                                                                                    | —       | rpsjr                                                                                                                                                                                           | 2026-08-02            | Not used.                                                                   |
| "draft meta whatsapp"                | OCA/social PR #1815 (13.0)                     | Closed without merge (2026-10-04).                                                                                                                                                                                                                    | —       | rpsjr                                                                                                                                                                                           | 2026-10-04            | Not used.                                                                   |
| `automation_oca`                     | OCA/automation (pinned to PR #58 in this repo) | No WhatsApp step. Steps are email, server action, activity; our `automation_oca_mass_mailing` adds SMS.                                                                                                                                               | AGPL-3  | Dixmit                                                                                                                                                                                          | see its own spec      | Phase 2 extends it (section 12).                                            |

PyPI's index of `odoo-addon-*` packages (every released OCA module is published there)
holds exactly three WhatsApp packages: `mail-gateway-whatsapp`, `website-whatsapp` and
`web-phone-field-whatsapp`. No OCA module named `mail_gateway_whatsapp_document`,
`mail_gateway_whatsapp_crm` or `automation_oca_whatsapp` exists in OCA/mail, OCA/social
or on PyPI.

### 1.2 Decision: build on `mail_gateway_whatsapp`

We **depend on** `mail_gateway_whatsapp` 19.0 and write two thin modules on top of it.
Reasons:

1. It is already on 19.0, merged and released; nothing has to be ported.
2. It already does the hard, protocol-level work (section 2): the webhook endpoint with
   Meta's verification handshake and `X-Hub-Signature-256` check, incoming text, media,
   location and quoted replies, the Discuss conversation per WhatsApp user, sending
   text, media and templates, template import, export and sync with Meta, template
   variables taken from record fields, delivery and read statuses, and Meta's error
   reasons on failed messages.
3. It is actively maintained (commits weekly in November 2026, by several companies).
4. Writing our own connector would duplicate all of that and split the community.

What it lacks for this issue is listed in section 2.2. Each gap is covered by a
requirement of ours. Gaps that are generic fixes rather than features are also marked
"upstream candidate": the maintainer may propose them to OCA/mail, and our module drops
its override once OCA merges an equivalent fix (our design).

**Licence.** Our modules extend AGPL-3 models and import AGPL-3 code, so they are
**AGPL-3**, as `automation_oca_mass_mailing` is (default; see question Q1). Every
dependency is AGPL-3 (OCA), LGPL-3 (Community) or Apache-2.0 (`requests_toolbelt`), all
on `standards/licences.md`. No OCA code is copied: our modules inherit and override.

## 2. What OCA provides, and what it lacks

### 2.1 Provided by OCA (relied on, not re-specified)

Read at OCA/mail 19.0 commit `63ebdc49bcf4fa2135ad877dd062bcce059ec52b`:

- **Gateway configuration** (`mail.gateway`, readable and writable by Settings
  administrators only): name, access token (`token`), `webhook_key` (unique, part of the
  callback URL), `webhook_secret` (the Meta app secret, used for the signature),
  `whatsapp_security_key` (the verify token of the handshake), `whatsapp_from_phone`
  (the phone number ID), `whatsapp_account_id` (the WhatsApp Business Account ID),
  `whatsapp_version` (default `"23.0"`), `webhook_user_id` (the user that writes
  incoming messages), `member_ids` (users added to every new conversation),
  `company_id`, and the multi-company record rule.
- **Callback URL** `<base url>/gateway/whatsapp/<webhook_key>/update`, `auth="public"`,
  GET and POST. GET answers Meta's handshake for a gateway in state `pending` and sets
  it to `integrated`. POST checks the signature and dispatches the payload.
- **Incoming messages** of types `text`, `image`, `audio`, `video`, `document`,
  `sticker` (media downloaded through the Graph API with the gateway token) and
  `location`; WhatsApp text markers turned into HTML; the contact found by contact link
  or by `phone_sanitized`, otherwise a `mail.guest`; a conversation created on first
  contact, named after the WhatsApp profile name; quoted replies (`context.id`) posted
  also on the document whose message was quoted.
- **Sending** from a conversation, from the chatter's "Gateway" composer (to followers
  that have a contact link), from the phone field's WhatsApp button
  (`whatsapp.composer`) and from a server action of type `whatsapp`; text (HTML
  formatting turned into WhatsApp markers), media (uploaded first), and templates
  (`type: template` with `name`, `language.code` and body, header and URL-button
  parameters).
- **Templates** (`mail.whatsapp.template`): positional variables `{{1}}`…, each bound to
  a field path of the template's model; buttons (quick reply, URL static or dynamic,
  phone); categories; states `draft`, `pending`, `approved`, `in_appeal`, `rejected`,
  `pending_deletion`, `deleted`, `disabled`, `paused`, `limit_exceeded`, `archived`;
  import of all templates of the account, export of one template to Meta, sync of one
  template; multi-company rule.
- **Statuses**: `sent`, `delivered`, `read` stored on the gateway notification
  (`whatsapp_status`), never moved backwards, shown in the message's notification
  popover; `failed` turns the notification into an exception with `[code] details` as
  reason. Synchronous API errors keep Meta's code, message and details in the failure
  reason.
- **Security**: group `mail_gateway.gateway_user` ("Gateway / User"); conversations
  readable and writable by that group within the user's companies; templates readable by
  every internal user, editable by Settings administrators.

### 2.2 Gaps found, and where this spec covers them

| #   | Gap in OCA 19.0 (as read)                                                                                                                                                                                          | Effect                                                                                                    | Covered by       | Upstream candidate |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- | ---------------- | ------------------ |
| G1  | The free-form check (`whatsapp.composer`) looks at the last WhatsApp message of the conversation in either direction, so the business's own messages keep the "window" open. Other send paths do not check at all. | Agents send free text after the window closed; Meta refuses it (error 131047).                            | R20–R24          | yes                |
| G2  | No consent: nothing records opt-in or opt-out, and Meta's `user_preferences` webhook and error 131050 are ignored.                                                                                                 | Breaks Meta's opt-in policy and the customer's choice.                                                    | R30–R40          | partly (R37, R38)  |
| G3  | The phone-field button posts only in the Discuss conversation, not on the document. Replies reach a document only when the customer quotes one of its messages.                                                    | The lead or invoice shows nothing of the WhatsApp exchange.                                               | R10–R16, R41–R46 | no                 |
| G4  | Incoming messages are read from `messages[].from`. **Meta:** `from` and `wa_id` are omitted for users who adopted a username; only the BSUID is sure to be present.                                                | Such a message raises an error, the whole webhook call fails, and Meta retries it for 7 days.             | R5–R8            | yes                |
| G5  | Outgoing `to` is the bare digits (`18095550101`). **Meta:** without `+`, the business number's country code may be prepended.                                                                                      | Possible misdelivery.                                                                                     | R9               | yes                |
| G6  | Statuses are matched by `recipient_id` (to find the conversation) and wamid. **Meta:** `recipient_id` is omitted when the message went to a BSUID and no phone is shared.                                          | Statuses of such messages are lost.                                                                       | R52              | yes                |
| G7  | No deduplication of incoming messages. **Meta:** failed deliveries are retried for up to 7 days and "can result in duplicate webhook notifications".                                                               | The same customer message appears twice.                                                                  | R3               | yes                |
| G8  | Message types `button` (template quick-reply), `interactive` (list or button replies), `reaction`, `contacts`, `unsupported` are dropped silently.                                                                 | Quick-reply answers such as "Stop promotions" never reach anyone.                                         | R47              | yes                |
| G9  | Signature compared with `==` (not constant-time); a gateway without app secret raises an error; an invalid signature answers HTTP 200.                                                                             | Timing leak; errors; Meta never retries a payload the server rejected because of a configuration mistake. | R1, R2           | yes                |
| G10 | The GET handshake is answered only while the gateway is `pending`. **Meta:** it sends the handshake again whenever the callback URL or verify token is edited.                                                     | Editing the Meta app's configuration later fails verification.                                            | R4               | yes                |
| G11 | One failing message (for example a media download error) aborts the whole webhook call.                                                                                                                            | Every other message and status of the batch is lost until Meta's retry.                                   | R3               | yes                |
| G12 | Body parameters are ordered by variable name as text, so `{{10}}` comes before `{{2}}`.                                                                                                                            | Templates with 10 or more variables get their values in the wrong places.                                 | R27              | yes                |
| G13 | `_whatsapp_get_channel` creates a contact link even when the contact already has one with another number on the same gateway, which violates OCA's unique constraint.                                              | An SQL error when a contact's number changed.                                                             | R13              | yes                |
| G14 | No handling of rate limits (130429, 131056, 80007, 4) or temporary errors: the message just fails.                                                                                                                 | Messages lost under load.                                                                                 | R55–R57          | no                 |
| G15 | Template states change only by manual sync; the `message_template_status_update` webhook is ignored.                                                                                                               | Paused or disabled templates stay offered; sends fail (132015, 132016).                                   | R28              | yes                |
| G16 | One app callback URL serves every phone number of the app, but the payload is always handled by the gateway whose URL was called, whatever `metadata.phone_number_id` says.                                        | With two numbers on one app, messages land in the wrong gateway.                                          | R4a              | yes                |

---

## 3. Meta Cloud API facts this spec relies on

All from Meta's public documentation, read on 2026-11-30 (sources file, section 3).
Graph API **v27.0** is the latest version (introduced 2026-11-04); v25.0 is available
until 2028-07-29, v24.0 until 2028-02-18 and v23.0 (OCA's default) until 2027-10-08.

### 3.1 Endpoints used

| Purpose                 | Request                                                                                                                        |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Send any message        | `POST https://graph.facebook.com/v<version>/<phone number ID>/messages`, `Authorization: Bearer <token>`, JSON body            |
| Mark a message as read  | same endpoint, body `{"messaging_product": "whatsapp", "status": "read", "message_id": "<wamid>"}` (not used in phase 1)       |
| Media URL               | `GET https://graph.facebook.com/v<version>/<media id>`; the URL expires after 5 minutes; webhook media IDs expire after 7 days |
| Templates of an account | `GET/POST https://graph.facebook.com/v<version>/<WABA id>/message_templates` (used by OCA's import and export)                 |

Send body, common part: `messaging_product` = `"whatsapp"`, `recipient_type` =
`"individual"`, then **either** `to` (the phone number, recommended with `+` and country
code) **or** `recipient` (a BSUID; used only when `to` is absent or empty), then `type`
and the object named after the type. Free text:
`"type": "text", "text": {"body": …, "preview_url": false}`. Template:
`"type": "template", "template": {"name": …, "language": {"code": …}, "components": [{"type": "body", "parameters": [{"type": "text", "text": …}, …]}, …]}`.
A reply may carry `"context": {"message_id": <wamid>}`.

Success response:
`{"messaging_product": "whatsapp", "contacts": [{"input": …, "wa_id": …}], "messages": [{"id": "<wamid>"}]}`.
It means "accepted", not delivered.

Error response:
`{"error": {"message": "(#<code>) <title>", "type": …, "code": <int>, "error_data": {"messaging_product": "whatsapp", "details": …}, "fbtrace_id": …}}`.
**Meta:** build error handling on `code` and `details`, not on HTTP status or titles.

### 3.2 Webhooks

- **Handshake (GET):** query `hub.mode=subscribe`, `hub.challenge=<random>`,
  `hub.verify_token=<our string>`. Valid when `hub.verify_token` equals our verify
  token; answer HTTP 200 with the `hub.challenge` value as body. Otherwise answer a
  400-class status. Sent each time the callback URL or verify token is set or edited.
- **Notifications (POST):** JSON body, header `X-Hub-Signature-256: sha256=<hex>` where
  `<hex>` is HMAC-SHA256 of the raw body with the **app secret** as key. Valid when the
  hashes match. Answer 200 when valid, a 400-class status otherwise. Up to 1000 updates
  per call, payloads up to 3 MB. Failed deliveries are retried with decreasing frequency
  for up to 7 days; duplicates are possible.
- **Structure:**
  `{"object": "whatsapp_business_account", "entry": [{"id": <WABA id>, "changes": [{"field": <field>, "value": {…}}]}]}`.
  For field `messages`, `value` holds `messaging_product`,
  `metadata.display_phone_number`, `metadata.phone_number_id`, `contacts[]`
  (`profile.name`, `profile.username`, `wa_id`, `user_id`), and either `messages[]`
  (incoming) or `statuses[]` (outgoing).
- **Incoming message:** `from` (phone, omitted when unavailable), `from_user_id`
  (BSUID), `id` (wamid), `timestamp` (Unix seconds, as a string), `type`, the object
  named after the type, optional `context` (`id` of the quoted message), optional
  `errors[]`. Types used here: `text` (`text.body`), `image`/`audio`/`video`/`document`
  /`sticker` (`id`, `mime_type`, `caption`, `url`), `location`, `button` (`button.text`,
  `button.payload`), `interactive` (`interactive.type` `button_reply` or `list_reply`,
  with `id` and `title`), `reaction` (`reaction.message_id`, `reaction.emoji`, emoji
  omitted when removed), `contacts`, `unsupported` (`unsupported.type`, `errors[]`),
  `system`.
- **Status:** `statuses[]` with `id` (wamid), `status` (`sent`, `delivered`, `read`,
  `failed`, `played`), `timestamp`, `recipient_id` (omitted when sent to a BSUID with no
  phone shared), `recipient_user_id`, optional `biz_opaque_callback_data`, `pricing`,
  and on failure `errors[]` (`code`, `title`, `message`, `error_data.details`, `href`).
  Failed status webhooks have no `contacts`. A read message may arrive without a
  delivered status.
- **`user_preferences`** (field `user_preferences`): `value.user_preferences[]` with
  `wa_id` (may be omitted), `user_id`, `category` = `"marketing_messages"`, `value`
  `"stop"` or `"resume"`, `detail`, `timestamp`.
- **`message_template_status_update`**: `value.event` (`APPROVED`, `REJECTED`, `PAUSED`,
  `DISABLED`, `PENDING`, `IN_APPEAL`, `FLAGGED`, `LIMIT_EXCEEDED`, `LOCKED`,
  `PENDING_DELETION`, `DELETED`, `ARCHIVED`, `UNARCHIVED`, `REINSTATED`),
  `message_template_id`, `message_template_name`, `message_template_language`, `reason`.

### 3.3 Rules

- **Service window:** opens with each incoming message (or call) and lasts 24 hours from
  it. Outside it only templates may be sent. Meta's refusal is error **131047**.
- **Opt-in:** businesses must have the person's opt-in before messaging them on
  WhatsApp. It may be general (not WhatsApp-specific) if local law allows; it must name
  the business and say the person agrees to receive messages. People can also stop and
  resume **marketing** messages inside WhatsApp; sending a marketing template to someone
  who stopped them fails asynchronously with **131050**.
- **Throughput:** 80 messages per second per phone number by default (error **130429**
  when exceeded). **Pair rate limit:** 1 message every 6 seconds to the same user,
  bursts up to 45; error **131056**; Meta advises retrying after 4^X seconds, X = 0, 1,
  2…
- **Messaging limit:** a new business portfolio may reach 250 unique users per moving 24
  hours outside service windows (then 2,000, 10,000, 100,000, unlimited).
- **API rate limit** (management endpoints such as `message_templates`): 200 requests
  per hour per app and account by default, 5,000 for active accounts (error **80007**,
  or **4** for the app's own limit).
- **Order** of delivery is not guaranteed to follow the order of requests.
- **BSUID:** sending to a BSUID works for all message types except authentication
  templates (error **131062**). A BSUID changes when the user changes phone number.

### 3.4 Error codes handled (section 9)

| Code                                   | Meaning (summary)                                                        | Class (our design) |
| -------------------------------------- | ------------------------------------------------------------------------ | ------------------ |
| 0, 3, 10, 190, 200–299                 | Token or permission problem                                              | configuration      |
| 368, 130497, 131031                    | Account restricted                                                       | configuration      |
| 131042, 131045, 133010                 | Billing or phone-number registration problem                             | configuration      |
| 1, 2, 131000, 131016, 133004, 131057   | Server error, temporary outage, maintenance                              | temporary          |
| 4, 80007, 130429, 131056               | Rate, throughput or pair limit                                           | temporary          |
| 131047                                 | Service window closed                                                    | window             |
| 131050                                 | Recipient stopped marketing messages                                     | consent            |
| 131049                                 | Not delivered "to maintain healthy ecosystem engagement"; retry not sure | permanent          |
| 131026, 131021, 130403                 | Not a WhatsApp user / own number / business blocked the user             | permanent          |
| 132000, 132001, 132005, 132007, 132012 | Template parameters, existence, translation or policy problem            | template           |
| 132015, 132016                         | Template paused / permanently disabled                                   | template           |
| 131062                                 | BSUID not allowed for this message (authentication templates)            | permanent          |
| 100, 131008, 131009, 131051, 131053    | Invalid request, parameter, message type or media                        | permanent          |
| any other                              | —                                                                        | permanent          |

---

## 4. Phase 1 modules

### 4.1 `mail_gateway_whatsapp_document`

- Technical name `mail_gateway_whatsapp_document`, after OCA's `mail_gateway_whatsapp_*`
  naming: it extends the WhatsApp gateway to documents. Contains no "Odoo" and is not an
  Enterprise app name; no OCA module of that name exists (section 1.1).
- `depends`: `["mail_gateway_whatsapp"]` (which brings `mail_gateway`, `mail`,
  `phone_validation`). Nothing else: it works on any `mail.thread` model.
- Licence AGPL-3 (Q1), author "open-erp-suite contributors", development status Alpha,
  version `19.0.1.0.0`. External Python dependency: none beyond OCA's
  `requests_toolbelt`.
- `test-requirements.txt` pins `odoo-addon-mail_gateway_whatsapp==19.0.1.0.1.1`
  (released on PyPI, so not in `test-requirements-unreleased.txt`) (Q9).

### 4.2 `mail_gateway_whatsapp_crm`

- Technical name `mail_gateway_whatsapp_crm`, same naming rule; no clash found.
- `depends`: `["mail_gateway_whatsapp_document", "sale_crm"]`. `sale_crm` (Community)
  brings `crm`, `sale` and `account`, which hold the four document types of the issue.
- Same licence, author, status and version.

### 4.3 Users and roles

| Role                   | Who                                                   | Can                                                                                                                                         |
| ---------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| WhatsApp agent         | internal user in `mail_gateway.gateway_user`          | send from documents they can post on; answer conversations; record opt-in and opt-out; read consents of their companies.                    |
| Other internal user    | internal user without that group                      | see WhatsApp messages in chatters of documents they can read; no WhatsApp buttons; read consents (to understand why a message was refused). |
| Settings administrator | `base.group_system`                                   | configure gateways and templates (provided by OCA), the consent policy and keywords (R35), lead creation (R61); delete consents.            |
| Meta                   | the webhook caller (anonymous, authenticated by HMAC) | post incoming messages, statuses, preferences and template events.                                                                          |

No new security group (our design): the OCA group is the WhatsApp agent role.

---

## 5. Phase 1 requirements: `mail_gateway_whatsapp_document`

### A. Webhook endpoint hardening

- **R1.** **Signature.** A POST to a gateway's callback URL is processed only when its
  `X-Hub-Signature-256` header equals `sha256=` followed by the lowercase hex
  HMAC-SHA256 of the raw request body, keyed with the gateway's `webhook_secret` (Meta).
  The comparison is constant-time (`hmac.compare_digest`). When the header is missing,
  malformed or different, or the gateway has no `webhook_secret`, nothing is processed,
  a warning naming the gateway (not the secret) is logged, and the answer is **HTTP
  403** with an empty JSON body (our design: a non-200 answer makes Meta retry for 7
  days, so messages are not lost while an administrator fixes a wrong secret).
- **R2.** A POST whose `webhook_key` matches no integrated WhatsApp gateway answers HTTP
  404 and processes nothing (our design; OCA answers 200). A POST whose body is not
  valid JSON answers HTTP 400 after the signature check passed.
- **R3.** **Batches, isolation and duplicates.** A valid POST answers HTTP 200 once
  every update in it has been handled. Each incoming message and each status is handled
  in its own savepoint: if one raises, it is rolled back, logged with the wamid and the
  error, and the others are still handled (our design). An incoming message whose wamid
  is already stored on a message of a conversation of the same gateway (R58,
  `whatsapp_wamid`) is skipped: no message, no consent change, no lead (Meta retries may
  repeat it). A status is applied idempotently (R50).
- **R4.** **Handshake.** A GET with `hub.mode=subscribe` and `hub.verify_token` equal to
  the gateway's `whatsapp_security_key` answers HTTP 200 with the `hub.challenge` value
  as plain text body, whether the gateway is `pending` or already `integrated`; a
  `pending` gateway becomes `integrated` (provided by OCA for `pending`). Any other GET
  (wrong or missing token, gateway without verify token, unknown key) answers HTTP 403
  and changes nothing.
- **R4a.** **Routing by phone number.** For each `changes[].value` that has
  `metadata.phone_number_id`, the update is handled by the WhatsApp gateway whose
  `whatsapp_from_phone` equals it, if that gateway is not the one called but belongs to
  the same `whatsapp_account_id` (one Meta app may serve several numbers through one
  callback URL). If no gateway has that phone number ID, the update is ignored and
  logged at info level. The signature is always checked with the secret of the gateway
  whose URL was called (our design).

### B. WhatsApp user identity (BSUID)

- **R5.** For every incoming message, the WhatsApp user is identified by, in order: the
  message's `from`; the `wa_id` of the matching `contacts[]` entry; the message's
  `from_user_id`. The conversation token is the phone digits when a phone is known,
  otherwise the BSUID. The BSUID (`from_user_id`, else the contact's `user_id`) is
  stored on the conversation (`whatsapp_user_id`) and on the contact link when one
  exists.
- **R6.** Lookup order for an existing conversation of the gateway: token equal to the
  phone digits; else `whatsapp_user_id` equal to the BSUID; else token equal to the
  BSUID. A conversation first created under a BSUID token whose user later arrives with
  a phone keeps its token and gets nothing else changed (our design; merging is out of
  scope, section 13).
- **R7.** The author of an incoming message is found as OCA does (contact link, then
  `phone_sanitized` = `+` and the digits), with one more step before falling back to a
  guest: a contact link whose `whatsapp_user_id` equals the BSUID. A guest created for a
  BSUID-only user gets the profile name, else the `profile.username`, else the BSUID as
  name.
- **R8.** An incoming message with neither phone nor BSUID is logged and skipped; it
  does not fail the batch.
- **R9.** **Recipient field.** Every send request (text, media, template) addresses the
  user as follows: when the conversation token is all digits, `"to": "+<digits>"`; when
  it is a BSUID (it contains a dot), `"recipient": "<BSUID>"` and no `to`. An
  authentication template is never sent to a BSUID: it fails before any HTTP call (R54)
  with a reason saying a phone number is required.

### C. Sending from a document

- **R10.** OCA's WhatsApp composer (`whatsapp.composer`, opened by the phone-field
  button and by the buttons of R16 and R60) sends **from the document**: it posts a
  document message on the record (body = the free text, or the rendered template), with
  `message_type` `comment`, subtype `mail.mt_comment`, `gateway_type` `whatsapp` and one
  gateway notification for the recipient's contact link. Through OCA's mechanism this
  posts the conversation message, calls Meta, and gives both notifications the returned
  wamid (provided by OCA). The record's followers are notified as for any comment.
- **R11.** **Recipient defaults** (our design). When the composer opens:
  - **contact**: the record itself for `res.partner`; otherwise the record's
    `_whatsapp_get_partner()` (OCA: its `partner_id`), extended in
    `mail_gateway_whatsapp_crm` (R62); the field is editable and required at send time;
  - **number**: the contact's existing contact link on the chosen gateway, if any (then
    read-only, R13); else the field that was clicked (phone-field button); else the
    first non-empty field of the record's `_phone_get_number_fields()`; else the
    contact's `phone`. It is normalised to E.164 with Community's `_phone_format`
    (record's country, else the contact's, else the company's). A number that cannot be
    normalised blocks sending with the message "This phone number is not valid for
    WhatsApp."
  - **gateway**: among the WhatsApp gateways the user can read (R70), the one whose
    company is the record's company (`company_id` when the model has it), else the first
    one without company; the field is shown only when more than one gateway is available
    (OCA behaviour).
- **R12.** **What the composer shows** (our design), above the message: the contact, the
  number, the service-window state (R22), the consent state (R33) and, when sending is
  blocked, why (R23, R34). The send button is disabled while sending is blocked. The
  template list offers only templates of the gateway, in state `approved`, supported,
  and whose model is the record's model (provided by OCA), and hides authentication
  templates when the recipient is a BSUID-only conversation (R9).
- **R13.** **Contact link.** At send time, if the contact has no contact link on the
  gateway, one is created with the number's digits as token (provided by OCA). If the
  contact already has a link on the gateway, the number field shows its number and
  cannot be changed; to use another number the agent removes that link first (OCA's list
  of the contact's gateway links). The module never creates a second link for the same
  contact and gateway (fixes G13).
- **R14.** Attachments added in the composer are sent as media after the text or
  template, each with OCA's type mapping (provided by OCA). Media are free-form
  messages: they are blocked outside the service window like free text (R21).
- **R15.** The composer has an **Open conversation** button that opens the conversation
  in Discuss (provided by OCA). Opening the composer no longer creates the contact link
  or conversation (they are created at send time only; our design, OCA creates them
  while computing a field).
- **R16.** The contact form (`res.partner`) gets a **WhatsApp** header button opening
  the composer, shown to WhatsApp agents when at least one WhatsApp gateway exists.

### D. Service window

- **R20.** A conversation's **last incoming time** (`whatsapp_last_inbound_date`) is the
  latest `timestamp` (UTC) of the incoming messages stored for it. Outgoing messages,
  statuses and reactions sent by the business never change it. Its **window end** is
  last incoming time + 24 hours. The window is **open** when now < window end (at
  exactly 24 hours it is closed; our design). A conversation with no incoming message
  has no open window.
- **R21.** A free-form message (text or media) is sent to Meta only while the window is
  open, whatever the path: document composer, chatter "Gateway" composer, Discuss
  conversation, server action, or retry (R56). Otherwise no HTTP call is made, and the
  gateway notification becomes an exception (R54) with failure type `unknown`, code
  `131047` and the reason "The 24-hour service window is closed. Send an approved
  template instead." (our design: the same code as Meta's own refusal, so reports group
  them).
- **R22.** The composer shows, when the window is open, "Free messages allowed until
  <window end in the user's timezone>", and otherwise "Only an approved template can be
  sent: the customer has not written in the last 24 hours." The template field is
  required when the window is closed (OCA's rule, with R20's computation).
- **R23.** Templates are not affected by the window.
- **R24.** When Meta itself answers 131047 (for example clocks differ), the message
  fails as in R21 with Meta's details as reason, and the conversation's last incoming
  time is not changed.

### E. Templates

- **R25.** **Portal link variable** (our design). A template variable has a kind:
  **field** (OCA behaviour, a field path) or **document link**. A document-link variable
  takes no field; its value is the record's base URL followed by its `get_portal_url()`
  (Community `portal.mixin`, which includes the access token), for example
  `https://erp.example.com/my/orders/42?access_token=…`. On a model without
  `get_portal_url` the template cannot be saved with such a variable ("This model has no
  customer portal page."). OCA's check that every variable has a field ignores
  document-link variables.
- **R26.** The values of a template are rendered with the sending user's language
  context replaced by the recipient contact's language (our design, so dates and
  selection labels match the template's language), from the record the composer was
  opened on. An empty value is sent as a single space (provided by OCA; Meta refuses
  empty parameters).
- **R27.** Body parameters are sent in the numeric order of their placeholders: `{{1}}`,
  `{{2}}`, …, `{{10}}`, `{{11}}` (fixes G12).
- **R28.** **Template status webhook.** On a `message_template_status_update` change
  whose `message_template_id` equals a template's `template_uid` on a gateway of the
  same `whatsapp_account_id`, the template's state becomes the event in lower case when
  it is one of OCA's states (`approved`, `pending`, `rejected`, `paused`, `disabled`,
  `in_appeal`, `pending_deletion`, `deleted`, `archived`, `limit_exceeded`). `FLAGGED`,
  `LOCKED` and `UNARCHIVED` and `REINSTATED` leave the state unchanged and log the
  event; an unknown template ID is ignored (our design).
- **R29.** When a send fails with 132015 the template becomes `paused`; with 132016 it
  becomes `disabled` (our design).

### F. Consent (opt-in and opt-out)

- **R30.** A **consent** belongs to one company (or none, for gateways without company)
  and one WhatsApp identity: a normalised phone number (E.164) and/or a BSUID. It has:

  - **state**: `opt_in` (the person agreed to receive WhatsApp messages from the
    company), `opt_out` (the person asked not to receive them), or no consent record at
    all ("unknown");
  - **marketing stopped**: true when the person stopped marketing messages inside
    WhatsApp (R37, R38);
  - for the last change: date, user, **source** (`in_person`, `phone_call`, `web_form`,
    `written`, `customer_message` (keyword), `whatsapp_setting` (Meta preference),
    `delivery_error`, `import`, `other`) and a free note;
  - the history of every change in its chatter (tracking of state, marketing stopped and
    source).

  There is at most one consent per company and phone number, and at most one per company
  and BSUID (SQL constraints). A consent created from a BSUID-only user gets the phone
  number later if one arrives in a webhook for the same BSUID (our design).

- **R31.** The consent that applies to a send is the one of the gateway's company with
  the recipient's phone number, else with the recipient's BSUID.
- **R32.** **Consent policy** per gateway (`whatsapp_consent_policy`, our design):

  - `all_templates` (default, Q2): every template needs consent `opt_in`;
  - `marketing`: marketing templates need `opt_in`; utility and authentication templates
    need only "not `opt_out`".

  Under both policies: `opt_out` blocks every template; "marketing stopped" blocks
  marketing templates; free-form messages inside an open window are allowed whatever the
  consent, because the customer wrote first (our design).

- **R33.** The composer shows the consent state ("Opted in on <date> (<source>)", "Opted
  out on <date>", "No consent recorded", and "Marketing messages stopped in WhatsApp"
  when set).
- **R34.** A blocked template send makes no HTTP call. From the composer, the send
  button is disabled with the reason ("This person has not opted in to WhatsApp messages
  from <company>.", "This person opted out of WhatsApp messages from <company>.", "This
  person stopped marketing messages in WhatsApp."). From any other path the gateway
  notification becomes an exception (R54) with that reason and no `whatsapp_error_code`
  (our design: no Meta code applies, and 0 is a Meta code).
- **R35.** **Recording consent by hand.** A WhatsApp agent can, from the composer
  ("Record opt-in" and "Record opt-out") or from the consents list, set the state with a
  required source and an optional note; the consent is created if missing. The change is
  stored with the user and now. Opt-in recorded by hand clears nothing else; "marketing
  stopped" can be changed only by Meta (R37, R38) (our design: it reflects the WhatsApp
  setting, which we cannot change).
- **R36.** **Keywords** (our design). Each gateway has a comma-separated list of opt-out
  keywords (default `STOP, BAJA, CANCELAR`) and of opt-in keywords (default
  `START, ALTA`) (Q3). An incoming `text` body, `button.text` or interactive reply
  `title` that equals a keyword, ignoring case, accents and surrounding spaces and
  punctuation, sets the consent of the gateway's company to `opt_out` or `opt_in`, with
  source `customer_message` and the message time. Only the whole text counts: "baja por
  favor" is not a keyword. The message itself is posted normally. If the gateway has an
  opt-out confirmation text (empty by default), it is sent as a free-form reply after an
  opt-out (the window is open, since the customer just wrote).
- **R37.** **Meta preferences.** A `user_preferences` update with `category`
  `marketing_messages` sets "marketing stopped" to true for `value` `stop` and false for
  `resume`, on the consent of the gateway's company matching `wa_id` (as `+<digits>`) or
  `user_id`, created with no state if missing, source `whatsapp_setting`.
- **R38.** A send that fails with 131050 (synchronously or in a failed status) sets
  "marketing stopped" on the recipient's consent (created if missing), source
  `delivery_error`.
- **R39.** Consents have a list and form, reached from a "WhatsApp consents" menu next
  to OCA's "Gateway" menu (Settings › Technical › Emails), with filters by state,
  marketing stopped and company; and from a "WhatsApp consent" smart button on the
  contact form, shown to internal users when a consent of one of their companies matches
  the contact's `phone_sanitized` (our design).
- **R40.** Consents can be imported from CSV (Community import) with source `import`.

### G. Incoming messages and documents

- **R41.** **Document link.** When a message is sent from a document (R10), the
  conversation's document link is set to that document and the send time. A later send
  from another document moves it. Sending from the conversation itself does not change
  it.
- **R42.** **Copy of replies.** An incoming message is posted on the conversation
  (provided by OCA) and also on exactly one document, chosen in this order:

  1. the document whose message it quotes (`context.id` is the wamid of a document
     message's notification) (provided by OCA, kept);
  2. else the linked document, if the link was set less than the gateway's
     `whatsapp_document_link_days` days ago (default 30, our design, Q8) and the
     document still exists and is not archived;
  3. else the document chosen by `mail_gateway_whatsapp_crm` (R61), if any;
  4. else none: the message stays only in the conversation.

  It is never posted twice on the same document.

- **R43.** The copy on the document has the incoming body and attachments,
  `message_type` `comment`, subtype `mail.mt_comment`, `gateway_type` `whatsapp`, the
  message time, and as author the contact found by R7. When the author is a guest, the
  copy has no `author_id` and its `email_from` is "<guest name> (WhatsApp <+digits or
  BSUID>)" (our design; otherwise Community would show the webhook user as author). The
  document's followers are notified as for any comment.
- **R44.** The conversation message and the document copy are linked as OCA links them
  (`gateway_message_id`), so Discuss shows "posted on <document>".
- **R45.** An incoming message updates the conversation's last incoming time (R20) and
  is checked for keywords (R36) before the copy is posted.
- **R46.** An incoming message's own `errors[]` (for example media Meta could not fetch)
  are appended to the body as "(WhatsApp could not deliver part of this message:
  [<code>] <details>)" (our design).
- **R47.** **Message types** (our design for those OCA drops):
  - `button`: body = `button.text`;
  - `interactive`: body = `button_reply.title` or `list_reply.title`;
  - `reaction` with an emoji: body = the emoji, posted as a reply (`parent_id`) to the
    message whose wamid is `reaction.message_id` when found; a removed reaction (no
    emoji) is ignored;
  - `contacts`: body = one line per shared contact, "<formatted name>: <phone 1>, <phone
    2>";
  - `unsupported`, `system` and any other type: body = "(Message of type <type> that
    cannot be shown here.)"; `system` messages are posted only on the conversation;
  - media whose download fails (any HTTP error or timeout): the caption, if any, is
    posted with "(The <type> could not be downloaded.)" and no attachment.

### H. Statuses, failures and retries

- **R50.** A status update finds the gateway notifications whose `gateway_message_id`
  equals `statuses[].id` among the conversations of the gateway, whatever `recipient_id`
  holds or omits (fixes G6). `sent`, `delivered`, `read` are applied by OCA's ranking
  (never backwards, provided by OCA). `played` and unknown statuses are ignored. A
  status for an unknown wamid is ignored.
- **R51.** A `failed` status sets both notifications of the message (document and
  conversation) to exception with failure type `unknown`, `whatsapp_error_code` = the
  first error's code and the reason `[<code>] <details>` (provided by OCA for the
  reason), then applies R29 and R38 when the code calls for it. A failed status never
  triggers a retry (our design: Meta already tried).
- **R52.** The document message shows the WhatsApp status (sent, delivered, read, failed
  with reason) in its notification popover, like the conversation message (provided by
  OCA once R50 finds both notifications).
- **R53.** A synchronous error answer (HTTP error with an `error` object) is classed by
  its `error.code` with the table of section 3.4. A timeout or connection error is class
  `temporary` with no error code, and its reason is the exception's text without the
  URL's query string (our design).
- **R54.** **Failed send.** A send that is blocked (R9, R21, R34) or refused sets the
  gateway notification(s) to `exception`, failure type `unknown`, `whatsapp_error_code`
  and a reason that starts with `[<code>]` for Meta errors. The document message shows
  the failure as OCA shows it on conversations. Nothing is raised to the user, except in
  the composer, where a blocked send cannot be confirmed (R12).
- **R55.** **Retry of temporary errors** (our design, following Meta's advice for
  131056). A send that fails with class `temporary` is retried automatically up to 3
  times, 1, 4 and 16 minutes after the previous attempt. The notification shows
  "Retrying (attempt <n> of 3) at <time>" in its reason while a retry is planned. A
  scheduled action "WhatsApp: retry messages" runs every minute and resends the
  notifications whose retry time has passed.
- **R56.** A retry sends exactly the same request body as the first attempt (template,
  language, parameter values, text), even if the document changed since (our design).
  Before resending, it checks the window (R21) and consent (R34) again; if they block
  now, the retry stops with that reason. A retry that succeeds sets both notifications
  to `sent` with the new wamid.
- **R57.** A user can retry a failed message by hand from the message's notification
  popover ("Retry"), for any class except `consent` and `window` (our design); the same
  checks apply.
- **R58.** Every incoming message stores its wamid on the conversation message
  (`whatsapp_wamid`, indexed). `gateway_message_id` on notifications is indexed.

### I. Configuration and installation

- **R59.** New WhatsApp gateways get `whatsapp_version` `"27.0"` (Meta's latest on
  2026-11-30; Q7). Existing gateways keep their value. The gateway form shows a warning
  when the version is below 24.0 ("This Graph API version stops working on <date>;
  update it in Meta and here.", with the dates of section 3) (our design).
- **R59a.** The gateway form gets a "WhatsApp" page with: consent policy, opt-out and
  opt-in keywords, opt-out confirmation text, document link days. The module's
  `readme/CONFIGURE.md` says, in our own words, which Meta value goes in which OCA
  field: access token → Token; phone number ID → WhatsApp from phone; WhatsApp Business
  Account ID → WhatsApp account; **app secret → Webhook secret**; **verify token of your
  choice → WhatsApp security key**; and that the Meta app must subscribe the webhook
  fields `messages`, `user_preferences` and `message_template_status_update`.

## 6. Phase 1 requirements: `mail_gateway_whatsapp_crm`

- **R60.** A **WhatsApp** header button opens the composer (R10) on:

  - the lead and opportunity form (`crm.lead`);
  - the quotation and sales order form (`sale.order`);
  - the customer invoice and credit note form (`account.move` with `move_type`
    `out_invoice` or `out_refund`, any state except `cancel`); not on vendor bills or
    journal entries.

  It is shown to WhatsApp agents when at least one WhatsApp gateway exists.

- **R61.** **Leads from new conversations** (our design, Q4). A gateway may name a sales
  team (`whatsapp_lead_team_id`, empty by default = off). When an incoming message
  reaches step 3 of R42 on such a gateway:

  1. if the author is a contact with an open lead (active, not won, `type` lead or
     opportunity) in the gateway's company or without company, the most recently created
     one is the document;
  2. otherwise a lead is created: name "WhatsApp: <profile name or number>", the type
     Community gives a new lead (`lead` when the company uses leads, else
     `opportunity`), the team and its company, `partner_id` = the contact when known,
     else `contact_name` = the profile name and `phone` = `+<digits>` (when known),
     medium "WhatsApp" (`utm.medium` created by the module, XML id
     `mail_gateway_whatsapp_crm.utm_medium_whatsapp`), source none;

  and the conversation's document link is set to that lead, so later messages follow R42
  step 2. The lead is created as the gateway's webhook user, who must have rights on
  leads; if it lacks them, the message stays in the conversation and the error is logged
  (our design).

- **R62.** **Lead without contact.** When the composer is opened on a lead with no
  `partner_id`, its contact field is empty and the note "A contact will be created from
  this lead when you send." is shown. At send time the module calls Community's
  `crm.lead._handle_partner_assignment(create_missing=True)`, which creates the contact
  from the lead's contact name, email, phone and address and sets it on the lead; that
  contact gets the contact link. The contact is created before the template is rendered,
  so variables such as `partner_id.name` get its name. The number defaults to the lead's
  `phone` (R11). If sending is then blocked or fails, the contact stays (our design: it
  is a normal Community contact creation).
- **R63.** Sales orders and invoices use their `partner_id` as contact (OCA's default).
  Their templates can use the document-link variable of R25 (both models have a customer
  portal page).
- **R64.** Demo data (`demo/`): three templates in state `draft`, written by us, in
  Spanish (`es`): one for leads ("Hola {{1}}, gracias por su interés. ¿Le podemos llamar
  hoy?"), one for sales orders ("Hola {{1}}, su cotización {{2}} está lista: {{3}}") and
  one for invoices ("Hola {{1}}, le enviamos la factura {{2}} por {{3}}: {{4}}"), with
  their variables bound. They are not approved, so they are not offered until exported
  and approved.

## 7. Data

All new names are proposals (our design); the implementer may rename within
`standards/naming.md`, keeping the meaning.

**`mail_gateway_whatsapp_document`**

- `mail.gateway` (extends): `whatsapp_consent_policy` selection (`all_templates`,
  `marketing`), default `all_templates`; `whatsapp_optout_keywords` char, default
  `"STOP, BAJA, CANCELAR"`; `whatsapp_optin_keywords` char, default `"START, ALTA"`;
  `whatsapp_optout_reply` text; `whatsapp_document_link_days` integer, default 30, must
  be ≥ 0 (0 = no copy through the link); default of `whatsapp_version` = `"27.0"`.
- `discuss.channel` (extends): `whatsapp_user_id` char (BSUID, indexed);
  `whatsapp_last_inbound_date` datetime; `whatsapp_window_end` datetime, computed, not
  stored; `whatsapp_document_model` char; `whatsapp_document_id` many2one_reference;
  `whatsapp_document_date` datetime.
- `res.partner.gateway.channel` (extends): `whatsapp_user_id` char (indexed).
- `mail.message` (extends): `whatsapp_wamid` char, indexed, set on incoming messages.
- `mail.notification` (extends): `gateway_message_id` gets an index;
  `whatsapp_error_code` integer; `whatsapp_retry_count` integer;
  `whatsapp_next_retry_date` datetime (indexed); `whatsapp_request` JSON (the send body
  of the last attempt, without any token); `whatsapp_template_id` many2one
  `mail.whatsapp.template`.
- `mail.whatsapp.template.variable` (extends): `value_kind` selection (`field`,
  `document_link`), default `field`.
- `mail.whatsapp.consent` (new, `mail.thread`): `company_id` (many2one, may be empty),
  `phone_sanitized` char (E.164), `whatsapp_user_id` char, `partner_id` (many2one,
  computed and stored from `phone_sanitized`, the first contact with that number, for
  display), `state` selection (`opt_in`, `opt_out`, tracked), `marketing_stopped`
  boolean (tracked), `source` selection (R30, tracked), `note` text, `change_date`
  datetime, `change_user_id` many2one `res.users`. Constraints: unique (`company_id`,
  `phone_sanitized`) and unique (`company_id`, `whatsapp_user_id`), each where not null;
  at least one of the two must be set.
- `whatsapp.composer` (extends OCA's transient): `partner_id`, `phone` (char),
  `channel_id`, `window_end`, `window_open`, `consent_id`, `consent_summary`,
  `block_reason` (char, computed), `will_create_partner` (boolean, CRM).
- `ir.cron` "WhatsApp: retry messages" (every minute).

**`mail_gateway_whatsapp_crm`**

- `mail.gateway` (extends): `whatsapp_lead_team_id` many2one `crm.team`.
- `utm.medium` record `utm_medium_whatsapp` ("WhatsApp").
- View inheritances for the three header buttons (R60).

## 8. Screens

- **Composer** (OCA's dialog, extended): contact, number (read-only when linked),
  gateway (only if several), a status block (window, consent, block reason), the
  template, the message (read-only when a template is chosen, provided by OCA),
  attachments; buttons Send, Open conversation, Record opt-in, Record opt-out, Cancel.
- **Gateway form**: the WhatsApp page of R59a; in `mail_gateway_whatsapp_crm`, the lead
  team field on it.
- **Consents** list (state, marketing stopped, number, BSUID, contact, company, last
  change) and form (with chatter); the contact form's smart button.
- **Chatter** of documents: WhatsApp messages with OCA's WhatsApp marker and status
  popover, failure reason and Retry (R57).
- UI strings in this spec are ours. No Enterprise screen, wording or icon is used; the
  buttons use Font Awesome's `fa-whatsapp` icon, which Community already ships.

## 9. Security and multi-company

- **R70.** The composer, the header buttons, consent recording and Retry require
  `mail_gateway.gateway_user`. A user without it who calls the composer action gets an
  access error. Gateways are read with `sudo` only for technical values (OCA's own
  pattern); the list of gateways offered is limited to those whose company is one of the
  user's allowed companies or empty.
- **R71.** Sending from a document requires the right to post a message on it
  (Community's `_mail_post_access` check: write on `crm.lead`, read on `sale.order` and
  `account.move`).
- **R72.** `mail.whatsapp.consent`: read for internal users, create and write for
  WhatsApp agents, delete for Settings administrators; record rule: company in the
  user's companies or empty. Consents are matched across companies only through the
  gateway's company (R31): an opt-out in one company does not block another company's
  gateway.
- **R73.** The webhook runs as the gateway's webhook user (provided by OCA); documents
  and leads it creates get the gateway's company. `whatsapp_request` never stores the
  access token, and no log line contains the token or the app secret.

## 10. Acceptance tests

### 10.1 Common data and the fake Meta

Unless a test says otherwise:

- Clock frozen at **2026-12-01 12:00:00 UTC**. Users' timezone `America/Santo_Domingo`
  (UTC−4).
- Company **C1** "Demo Company" (main company, country Dominican Republic). Company
  **C2** "Second Company" (Dominican Republic).
- User **agent**: internal, groups `mail_gateway.gateway_user` and
  `sales_team.group_sale_salesman_all_leads`, companies C1. User **plain**: internal, no
  gateway group, companies C1. User **hook**: internal, gateway group, sales manager,
  companies C1 and C2 (the webhook user).
- Gateway **G1**: name "Ventas", type `whatsapp`, token `TEST-TOKEN`, `webhook_key`
  `wa-test-key`, `webhook_secret` `test-app-secret`, `whatsapp_security_key`
  `verify-me`, `whatsapp_from_phone` `100000000000001`, `whatsapp_account_id`
  `200000000000001`, `whatsapp_version` `27.0`, company C1, members [agent], webhook
  user hook, state `integrated`, policy `all_templates`, default keywords. Gateway
  **G2** (only where named): same but name "Second", token `TEST-TOKEN-2`, `webhook_key`
  `wa-test-key-2`, phone number ID `100000000000002`, same account ID, company C2.
- Contact **P1** "Ana Pérez", phone `+1 809 555 0101` (normalised `+18095550101`,
  WhatsApp digits `18095550101`), country DO, language Spanish, no company. Contact
  **P2** "Luis Gómez", phone `809-555-0102` (normalised `+18095550102`), country DO.
- Template **T1**: name "Pedido listo", `template_name` `order_ready`, language `es`,
  category `utility`, model `res.partner`, body `Hola {{1}}, su pedido está listo.`,
  variable `{{1}}` = field `name`, state `approved`, supported, `template_uid`
  `300000000000001`, gateway G1. Template **T2**: "Oferta", `december_offer`, `es`,
  `marketing`, `res.partner`, body `Hola {{1}}, tenemos ofertas.`, `{{1}}` = `name`,
  approved, `template_uid` `300000000000002`, G1.
- Consent **K1**: C1, `+18095550101`, `opt_in`, source `web_form`. P2 has no consent.
- **Fake Meta**: every `requests.get`/`requests.post` call made by the gateway modules
  is intercepted (patch of `requests` in the OCA module and ours). It records URL,
  headers and JSON body. A send to `/v27.0/100000000000001/messages` answers HTTP 200
  `{"messaging_product": "whatsapp", "contacts": [{"input": <to or recipient>, "wa_id": <digits>}], "messages": [{"id": "wamid.OUT<n>"}]}`
  with n = 1, 2, … per call, unless the test queues another answer. A queued error
  answers HTTP 400
  `{"error": {"message": "(#<code>) <title>", "type": "OAuthException", "code": <code>, "error_data": {"messaging_product": "whatsapp", "details": "<details>"}, "fbtrace_id": "TRACE"}}`.
  Any URL not foreseen by the test fails the test. No test opens a network connection.
- **Webhook helper**: POST the JSON body (compact, UTF-8, as bytes) to
  `/gateway/whatsapp/wa-test-key/update` with `Content-Type: application/json` and
  `X-Hub-Signature-256: sha256=<hex HMAC-SHA256 of the body bytes with key test-app-secret>`.
- **Incoming message M(from, id, ts, text)**:
  `{"object": "whatsapp_business_account", "entry": [{"id": "200000000000001", "changes": [{"field": "messages", "value": {"messaging_product": "whatsapp", "metadata": {"display_phone_number": "18095550000", "phone_number_id": "100000000000001"}, "contacts": [{"profile": {"name": "Ana"}, "wa_id": <from>, "user_id": "DO.1000000000000000001"}], "messages": [{"from": <from>, "from_user_id": "DO.1000000000000000001", "id": <id>, "timestamp": <ts>, "type": "text", "text": {"body": <text>}}]}}]}]}`.
  Default from `18095550101`, id `wamid.IN1`, ts `"1796119200"` (2026-12-01 10:00:00
  UTC), text `Hola`.
- **Status S(id, status, errors=None)**: same envelope,
  `value.statuses = [{"id": <id>, "status": <status>, "timestamp": "1796127000", "recipient_id": "18095550101", "recipient_user_id": "DO.1000000000000000001"}]`
  plus `errors` when given.

### 10.2 Webhook

1. **(R1)** Body `{"object":"whatsapp_business_account","entry":[]}` (exactly these
   bytes) with header
   `sha256=c84a394cc475525991e78ff16e430b02e47f953877d2af0ade26956ce6f384dc` → HTTP 200.
   The same body with
   `sha256=427319d9da742e75b6d633ec37fe8951457dd74f4362f2f7f3024b7047b06d2b` (made with
   key `other-secret`) → HTTP 403. Without header → 403. M() with a wrong signature →
   403 and no `mail.message` created. G1 with `webhook_secret` empty and a header made
   with `test-app-secret` → 403, no exception raised.
2. **(R2)** M() posted to `/gateway/whatsapp/no-such-key/update` → 404. Body `not json`
   with a valid signature for those bytes → 400.
3. **(R4)** G1 set to `pending`. GET
   `/gateway/whatsapp/wa-test-key/update?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=1158201444`
   → 200, body `1158201444`, G1 `integrated`. The same GET again (now integrated) → 200,
   body `1158201444`. With `hub.verify_token=wrong` → 403.
4. **(R3, R5, R20, R58)** M() → 200. A conversation of G1 with token `18095550101`
   exists, `whatsapp_user_id` `DO.1000000000000000001`, `whatsapp_last_inbound_date`
   2026-12-01 10:00:00; one message with body `Hola`, author P1, `whatsapp_wamid`
   `wamid.IN1`. Posting M() a second time → 200 and still one message.
5. **(R3, R47)** One webhook with two messages: first
   `{"id": "wamid.IN2", "type": "image", "image": {"id": "555", "mime_type": "image/jpeg", "caption": "Foto"}, …}`
   where the fake answers HTTP 500 to `GET /v27.0/555`; second M(id `wamid.IN3`, text
   `Sigue`). → 200. Two messages: `Foto (The image could not be downloaded.)` without
   attachment, and `Sigue`.
6. **(R5, R6, R7, R8)** A message without `from` and contacts
   `[{"profile": {"name": "Carla", "username": "carla.r"}, "user_id": "DO.1000000000000000009"}]`,
   message `from_user_id` `DO.1000000000000000009`, id `wamid.IN4`, text `Hola` → 200. A
   conversation with token `DO.1000000000000000009`, a guest "Carla" as author. A
   message with neither `from` nor `from_user_id` nor contact ids in the same batch as
   M(id `wamid.IN5`) → `wamid.IN5` is still posted.
7. **(R4a)** M() with `metadata.phone_number_id` `100000000000002`, posted to G1's URL,
   with G2 existing → the conversation belongs to G2. With phone number ID
   `100000000000999` → 200, nothing created.
8. **(R47)** Incoming `button` `{"text": "Sí, llámenme", "payload": "Sí, llámenme"}` →
   body `Sí, llámenme`. Interactive `button_reply` title `Mañana` → `Mañana`. Reaction
   `{"message_id": "wamid.OUT1", "emoji": "👍"}` after test 11 → message `👍` whose
   parent is the conversation message of `wamid.OUT1`. Reaction without emoji → no
   message. `{"type": "unsupported", "unsupported": {"type": "edit"}}` →
   `(Message of type edit that cannot be shown here.)`.

### 10.3 Sending, window and templates

9. **(R9)** Agent answers P1's conversation in Discuss with `Gracias` after test 4 → the
   fake receives
   `{"messaging_product": "whatsapp", "recipient_type": "individual", "to": "+18095550101", "type": "text", "text": {"preview_url": false, "body": "Gracias"}}`.
   Answering the BSUID conversation of test 6 with `Hola Carla` → body has
   `"recipient": "DO.1000000000000000009"` and no `to`.
10. **(R20, R21, R22)** After test 4 (last incoming 2026-12-01 10:00:00 UTC):
    - clock 2026-12-02 09:59:59 UTC: agent opens the composer on P1, writes
      `¿Le sirve mañana?` → it shows "Free messages allowed until 12/02/2026 06:00:00"
      (the window end 10:00:00 UTC in UTC−4), Send → one call to the fake, P1's chatter
      has the message with status sent (`wamid.OUT1`);
    - clock 2026-12-02 10:00:00 UTC: the composer shows the closed-window text and
      requires a template; the same text posted from the conversation in Discuss → no
      HTTP call, the conversation notification is an exception with code 131047 and the
      reason of R21.
    - Outgoing message at 2026-12-01 20:00 UTC does not move the window: at 2026-12-02
      10:30 UTC it is closed.
11. **(R10, R13, R26)** Clock 2026-12-01 12:00. Agent opens the composer on P1, picks
    T1, Send → the fake receives exactly
    `{"messaging_product": "whatsapp", "recipient_type": "individual", "to": "+18095550101", "type": "template", "template": {"name": "order_ready", "language": {"code": "es"}, "components": [{"type": "body", "parameters": [{"type": "text", "text": "Ana Pérez"}]}]}}`.
    P1's chatter has a message `Hola Ana Pérez, su pedido está listo.` with
    `gateway_type` `whatsapp` and a gateway notification `sent`, `gateway_message_id`
    `wamid.OUT1`; the conversation has the same message with its own notification
    carrying `wamid.OUT1`; the conversation's document link is P1.
12. **(R13)** P1 has a contact link on G1 with token `18095550101`. Opening the composer
    on P1 shows `+18095550101` read-only. A lead whose phone is `+1 809 555 0111` and
    whose contact is P1 opens with `+18095550101` too, read-only. No second link is ever
    created.
13. **(R27)** A template with body `{{1}} {{2}} … {{11}}` (eleven variables bound to
    fields whose values are `v1` … `v11`) → parameters sent in the order
    `v1, v2, …, v11`.
14. **(R25, R63)** `mail_gateway_whatsapp_crm` installed. Template T3: "Cotización",
    `quotation_ready`, `es`, `utility`, model `sale.order`, body
    `Hola {{1}}, su cotización {{2}} está disponible: {{3}}`, `{{1}}` = field
    `partner_id.name`, `{{2}}` = field `name`, `{{3}}` = document link; approved. Order
    S1 for P1 named `S00042`. Sending T3 from S1 → parameters
    `["Ana Pérez", "S00042", S1.get_base_url() + S1.get_portal_url()]`, the last one
    containing `access_token=`. Saving a template on `res.partner` with a document-link
    variable → validation error "This model has no customer portal page.".
15. **(R28, R29)** A `message_template_status_update` webhook with `event` `PAUSED`,
    `message_template_id` `300000000000001` → T1 state `paused`; the composer on P1 no
    longer offers T1. Event `APPROVED` → `approved`. `message_template_id` `999` →
    nothing changes. A send of T2 answered with error 132016 → T2 `disabled`.
16. **(R14, R21)** Clock 2026-12-02 12:00 (window closed). Composer on P1 with T1 and a
    PDF attachment → the template is sent; the PDF is not sent (no media call) and its
    notification is an exception with code 131047.

### 10.4 Consent

17. **(R32, R34, R35)** Policy `all_templates`. Composer on P2 with T1: shows "No
    consent recorded", Send disabled with "This person has not opted in to WhatsApp
    messages from Demo Company."; no HTTP call. Agent clicks Record opt-in, source
    `in_person`, note `Firmó en tienda` → consent (C1, `+18095550102`, `opt_in`, source
    `in_person`, user agent, date 2026-12-01 12:00); Send → sent.
18. **(R32)** Policy `marketing`. P2 without consent: T1 (utility) is sent; T2
    (marketing) is blocked with the opt-in reason.
19. **(R32, R34)** K1 set to `opt_out`. Under both policies T1 and T2 are blocked with
    "This person opted out of WhatsApp messages from Demo Company.". After test 4
    (window open), free text to P1 is sent.
20. **(R34)** A server action of type `whatsapp` (OCA) on model `res.partner`, gateway
    G1, template T1, partner expression `{{ object.id }}`, run on P2 without consent →
    no HTTP call; P2's message notification is an exception with no error code and the
    opt-in reason.
21. **(R36)** M(text ` baja.`) → K1 `opt_out`, source `customer_message`, date
    2026-12-01 10:00:00; the message ` baja.` is posted. With G1's opt-out reply
    `Listo, no le escribiremos más.` → one free-text send with that body. M(id
    `wamid.IN6`, text `baja por favor`) → no change. A `button` message with text `STOP`
    → `opt_out`. M(id `wamid.IN7`, text `Alta`) → `opt_in`, source `customer_message`.
22. **(R37)** A `user_preferences` webhook
    `{"wa_id": "18095550101", "user_id": "DO.1000000000000000001", "category": "marketing_messages", "value": "stop", "detail": "User requested to stop marketing messages", "timestamp": 1796119200}`
    → K1 marketing stopped, source `whatsapp_setting`; T2 blocked with "This person
    stopped marketing messages in WhatsApp."; T1 still sent. `value` `resume` → not
    stopped. Same webhook for `wa_id` `18095550177` → a new consent for `+18095550177`
    without state, marketing stopped.
23. **(R38, R51)** T2 sent to P1 (`wamid.OUT1`), then S(`wamid.OUT1`, `failed`, errors
    `[{"code": 131050, "title": "Unable to deliver the message. This recipient has chosen to stop receiving marketing messages on WhatsApp from your business.", "message": "Unable to deliver the message.", "error_data": {"details": "Recipient stopped marketing"}}]`)
    → both notifications exception, code 131050, reason
    `[131050] Recipient stopped marketing`; K1 marketing stopped, source
    `delivery_error`; no retry planned.
24. **(R72)** G2 (C2) exists, K1 (C1) is `opt_out`. A template of G2 on model
    `res.partner` sent to P1 from C2 by a C2 agent → not blocked by K1 (sent). A user of
    C1 only does not see C2's consents.

### 10.5 Statuses, failures and retries

25. **(R50, R52)** After test 11: S(`wamid.OUT1`, `delivered`) → both notifications
    `whatsapp_status` `delivered`; S(`read`) → `read`; S(`delivered`) again → still
    `read`. S(`wamid.OUT1`, `read`) without `recipient_id` (only `recipient_user_id`) →
    applied. S(`wamid.OUT1`, `played`) → nothing, 200. S(`wamid.UNKNOWN`, `read`) →
    nothing, 200.
26. **(R51)** S(`wamid.OUT1`, `failed`,
    `[{"code": 131049, "title": "Not delivered", "message": "Not delivered", "error_data": {"details": "Healthy ecosystem"}}]`)
    → both notifications exception, reason `[131049] Healthy ecosystem`, no retry.
27. **(R53, R55, R56)** Fake queues error 130429 then success. Send T1 to P1 at 12:00:00
    → notification exception, `whatsapp_retry_count` 1, next retry 12:01:00, reason
    starting `Retrying (attempt 1 of 3)`. Cron at 12:00:30 → no call. Cron at 12:01:00 →
    one call with a body equal to the first one, notification `sent` with `wamid.OUT1`,
    both notifications updated.
28. **(R55)** Fake queues error 131056 four times. Send at 12:00 → attempts at 12:00,
    12:01, 12:05, 12:21; after the fourth failure the notification stays exception
    `[131056] …`, no next retry; a cron run at 13:00 makes no call.
29. **(R56)** As test 27, but P1's name changes to `Ana P. Rosario` before the retry →
    the retried parameters still say `Ana Pérez`. As test 27, but K1 becomes `opt_out`
    before the retry → no call, reason the opt-out reason, no more retries.
30. **(R53, R54)** Errors 131026 and 190 → exception with `[131026] …` / `[190] …`, no
    retry. A `requests` timeout → class temporary, retried.
31. **(R57)** After test 30's 131026, the agent clicks Retry in the popover with the
    fake answering success → `sent`. For a 131047 failure, Retry is not offered.

### 10.6 Documents and CRM

32. **(R41, R42, R43)** `mail_gateway_whatsapp_crm` installed; leads enabled
    (`crm.group_use_lead`). Template **T-lead**: "Seguimiento", `lead_followup`, `es`,
    `utility`, model `crm.lead`, body
    `Hola {{1}}, gracias por su interés. ¿Le podemos llamar hoy?`, `{{1}}` = field
    `partner_id.name`, approved, G1. Lead L1 "Mesa de comedor", contact P1, salesperson
    agent, company C1. Agent sends T-lead from L1 at 2026-12-01 12:00 → the
    conversation's document link is L1, date 2026-12-01 12:00.
    - M(id `wamid.IN8`, ts `1796205600` = 2026-12-02 10:00, text `Sí, a las 3`) → on the
      conversation and on L1's chatter (author P1, `gateway_type` `whatsapp`); agent
      gets the usual follower notification; not posted on P1.
    - Clock 2027-01-01 12:00:01 (link older than 30 days): M(id `wamid.IN9`, ts
      `1798804801`) → only on the conversation (G1 without lead team).
33. **(R41, R42)** After 32's first step, agent sends T3 from order S1 → link moves to
    S1. M(id `wamid.IN10`, text `Recibido`) → on S1. M(id `wamid.IN11`, `context`
    `{"from": "18095550000", "id": "wamid.OUT1"}`) quoting L1's message → on L1 only,
    once, not on S1.
34. **(R61)** G1 lead team "WhatsApp" (company C1). Unknown number `18095550199`,
    profile `Carla`: M(from `18095550199`, id `wamid.IN12`, text `Quiero información`) →
    a lead "WhatsApp: Carla", type lead, team "WhatsApp", company C1, no partner,
    contact name `Carla`, phone `+18095550199`, medium "WhatsApp"; the message is on its
    chatter with no author and `email_from` `Carla (WhatsApp +18095550199)`; the
    conversation links to it. M(from `18095550199`, id `wamid.IN13`) 5 minutes later →
    same lead, no new one. P1 with an open lead L1 and no document link: M() → posted on
    L1, no new lead. P1 whose only lead is won: M(id `wamid.IN14`) → a new lead with
    partner P1. With the lead team empty: M(from `18095550198`, id `wamid.IN15`) → no
    lead.
35. **(R62)** Lead L2 "Pedro Ruiz – sillas", no contact, contact name `Pedro Ruiz`,
    phone `+1 809 555 0103`, consent opt-in for `+18095550103`. Composer shows the
    "contact will be created" note and number `+18095550103`. Send T-lead → a contact
    "Pedro Ruiz" with phone `+1 809 555 0103` is created and set on L2, has a contact
    link on G1 with token `18095550103`, and the fake received `"to": "+18095550103"`.
36. **(R60)** The WhatsApp button is shown on L1, S1 and a customer invoice of P1, and
    not on a vendor bill. For user plain it is not shown, and calling the composer
    action as plain raises an access error (R70).
37. **(R71)** A user with gateway group but only "own documents" rights on leads cannot
    send from another salesperson's lead (access error).

### 10.7 Browser tours (HttpCase)

38. **(R10, R12, R52, R60)** Tour "whatsapp_send_from_lead": as agent, open L1, click
    WhatsApp, the dialog shows `+18095550101` and "Opted in", pick the lead template,
    click Send, the dialog closes, L1's chatter shows the template text with the
    WhatsApp marker; open the message's status popover, it says sent.
39. **(R33, R35)** Tour "whatsapp_record_opt_in": as agent, open P2, click WhatsApp,
    pick T1, Send is disabled and the opt-in reason shows; click Record opt-in, choose
    "In person", save; the dialog shows "Opted in" and Send is enabled.

### 10.8 Install

40. **(R59)** A gateway created after install has version `27.0`. A gateway with version
    `23.0` shows the warning with the date 2027-10-08.

### 10.9 Other requirements

41. **(R15, R16)** Opening the composer on P2 (no contact link, no conversation) and
    closing it without sending creates no `res.partner.gateway.channel` and no
    `discuss.channel`. P1's contact form shows the WhatsApp header button to agent, not
    to plain.
42. **(R24)** After test 4 (window open), the fake answers error 131047 to a free text →
    notification exception `[131047] <details>`; the conversation's last incoming time
    is still 2026-12-01 10:00:00.
43. **(R26)** Spanish (`es_ES`) is installed and is P1's language. A template variable
    bound to a selection field whose Spanish label differs from the English one (for
    example `type` on `crm.lead`, "Oportunidad") sends the Spanish label, while agent's
    language is English.
44. **(R46)** An incoming text with
    `errors: [{"code": 131052, "title": "Media download error", "message": "Media download error", "error_data": {"details": "Could not download"}}]`
    and body `Mire` → message
    `Mire (WhatsApp could not deliver part of this message: [131052] Could not download)`.
45. **(R39, R40)** Importing a CSV with columns `phone_sanitized,state,source` and the
    row `+18095550104,opt_in,import` creates a consent of the importing user's company;
    a contact with phone `+1 809 555 0104` then shows the "WhatsApp consent" smart
    button.
46. **(R73)** With logging captured at DEBUG level for the modules' loggers, tests 1, 11
    and 27 log no line containing `TEST-TOKEN` or `test-app-secret`, and no
    `whatsapp_request` value contains `TEST-TOKEN`.

## 11. Integrations and failure handling

| Integration                       | Spec                                                                                            | Failure handling                                                                                                |
| --------------------------------- | ----------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Meta Messages API (send)          | developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages        | R53–R57: classed by `error.code`; temporary errors retried 3 times (1, 4, 16 min); others shown on the message. |
| Meta webhooks (receive)           | …/webhooks/create-webhook-endpoint, …/webhooks/reference/messages, …/status, …/user_preferences | R1–R4a: 403 on bad signature (Meta retries 7 days); per-update savepoints; deduplication by wamid.              |
| Meta template events              | …/webhooks/reference/message_template_status_update                                             | R28: unknown IDs ignored.                                                                                       |
| Meta media download               | …/business-phone-numbers/media (OCA does the call)                                              | R47: a failed download keeps the text and says so.                                                              |
| Community `crm`, `sale`, `portal` | Community 19.0 source                                                                           | R61 logs and keeps the message in the conversation when the webhook user cannot create leads.                   |

Tests never call Meta (section 10.1). The fake follows the request and answer structures
of section 3.

---

## 12. Phase 2: `automation_oca_whatsapp` (not part of this spec's `ready` status)

Module `automation_oca_whatsapp`, AGPL-3, depends on `automation_oca_mass_mailing` and
`mail_gateway_whatsapp_document`. It follows the pattern of the SMS steps of
`specs/automation_oca_mass_mailing.md` (R10–R27 there). Requirements for its own issue:

- **P2-R1.** A step kind **WhatsApp** (`step_type` `whatsapp`) with a gateway and an
  approved template of the automation's model (required to start the automation).
- **P2-R2.** Running a WhatsApp participant step sends the template to the participant's
  document as in R10 (document message, contact link, consent R32–R34, identity R9). A
  blocked send ends the step `done` with a `cancel` trace and the block reason; children
  under `after_step` still run (same rule as SMS R20 there).
- **P2-R3.** Each send creates a `mailing.trace` with `trace_type` `whatsapp` (selection
  added), linked to the step's step mailing (mailing type `whatsapp`, hidden from Email
  and SMS Marketing menus), the participant step, the automation campaign and the wamid.
  Statuses map to the trace: `sent` → sent, `delivered` → sent, `read` → open, a reply
  in the conversation within the step's window → reply, `failed` → error (bounce for
  131026).
- **P2-R4.** Triggers under a WhatsApp parent: `whatsapp_read`, `whatsapp_not_read`,
  `whatsapp_replied`, `whatsapp_not_replied`, `whatsapp_failed`, with the same
  activation and expiry rules as the SMS triggers.
- **P2-R5.** **Pacing.** WhatsApp steps due at the same time are sent at most
  `whatsapp_batch_per_minute` (gateway, default 60) per gateway per cron run; the rest
  stay scheduled for the next run. A gateway may set a 24-hour limit of unique
  recipients outside service windows (default 250, Meta's starting messaging limit);
  steps over the limit are postponed by one hour, not failed.
- **P2-R6.** Automation and step forms show WhatsApp figures (sent, delivered, read,
  replied, failed) beside the email and SMS ones.
- **P2-R7.** JSON export and import carry WhatsApp steps with a reference to their
  template by `template_name` and language (templates are not created by import: they
  must exist and be approved on the target database).

Acceptance tests for phase 2 are written with its issue; they reuse the fake Meta of
section 10.1.

## 13. Later phases and out of scope

Later (each needs its own issue):

- merging a BSUID conversation with a phone conversation of the same person, and Meta's
  `system` messages `user_changed_number` / `user_changed_user_id` (BSUID changes);
- media headers, location headers and named parameters (`parameter_format` `named`) in
  templates; template creation from our side beyond OCA's export;
- marking incoming messages as read and typing indicators;
- the Marketing Messages API (`marketing_lite`), WhatsApp Flows, catalogs, payments,
  calling, groups, WhatsApp Business app "coexistence" and its echo messages;
- per-conversation assignment of agents and unread queues (Discuss behaviour is OCA's);
- Embedded Signup or any onboarding wizard for Meta accounts.

Out of scope: any Odoo Enterprise or Odoo Online behaviour or data; SMS fall-back;
personal WhatsApp accounts or WhatsApp Web automation (forbidden by Meta's terms).

## 14. Upstream candidates (for the maintainer to propose to OCA/mail)

R1 (constant-time compare, 403, missing secret), R2 (404), R3 (isolation and
deduplication), R4 (handshake when integrated), R4a (routing by phone number ID), R5–R9
(BSUID and `+` in `to`), R13 (no duplicate contact link), R15 (no records created while
computing), R20–R21 (window from incoming messages only, on every path), R27 (numeric
parameter order), R28 (template status webhook), R47 (more message types), R50 (statuses
by wamid). Until OCA merges an equivalent, our module keeps its override and a test for
it.

## Open questions

The questions, each with the default this spec uses, are in `.fleet/questions.md`
(posted on issue #41):

- **Q1** licence of our modules: default AGPL-3.
- **Q2** default consent policy: default `all_templates`.
- **Q3** default keywords: default `STOP, BAJA, CANCELAR` / `START, ALTA`.
- **Q4** leads from new conversations: default off (no team set).
- **Q5** phase 2 as a separate module `automation_oca_whatsapp`: default yes.
- **Q6** proposing section 14 upstream: default yes, after phase 1 is merged.
- **Q7** API version for new gateways: default `27.0`.
- **Q8** document link lifetime: default 30 days.
- **Q9** pin `odoo-addon-mail_gateway_whatsapp==19.0.1.0.1.1`: default yes.
