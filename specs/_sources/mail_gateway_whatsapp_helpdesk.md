# Sources: mail_gateway_whatsapp_helpdesk

Spec: `specs/mail_gateway_whatsapp_helpdesk.md` (issue #250, services survey item V1).
Spec session `9465d44b-1c94-4550-8e95-df008bf96439`, 2026-12-31. Everything below was
read on **2026-12-31** (UTC).

Hashes are sha256 of the bytes fetched: the file at the stated git commit for repository
files, the installed file for Community and OCA files in the CI image, and the raw
response body for web pages and PDFs (web pages may change; their hashes will not always
reproduce). Downloaded material was kept outside the repository (`/tmp/src`, `/tmp/dl`)
and is not committed.

Nothing was copied verbatim except technical identifiers the spec must name (model,
field, method, route, group, XML id, command and selection names) and the short legal
references ("Ley 172-13, art. 5, numeral 3" and the like). Every sentence of the spec,
every Spanish text meant for users or customers, and every example is our own. The
Dominican laws were read in Spanish and are summarised in our words.

**Clean-room notes.** No Odoo Enterprise source, package, instance, trial or screenshot
was opened or searched for. No Enterprise model, field or XML id is named in the spec.
Odoo's public user documentation was read only for what features do; no UI string,
command name, help text or example was reused (the chat command of the docs is not used;
ours are `/soporte` and `/ventas`). No form was submitted, no account was used, no live
service was called, and nobody was written to. Forbidden material encountered: none.

## 1. OCA source (allowed source §1.3)

### 1.1 OCA/helpdesk, branch 19.0 (AGPL-3)

`git clone --depth 50 -b 19.0 https://github.com/OCA/helpdesk.git`, read-only, at commit
`8f86e2e38f6be385eda91988886b9ffb423623c4` (2026-12-26).

| File                                                                                    | sha256                                                                                                                                 | What was taken                                                                                                                                                                                                                                                |
| --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `helpdesk_mgmt/__manifest__.py`                                                         | `a3c8f64e53b49c11197f94388a7749e09d7c4023a6f7bc1426d11d5e47c90f3d`                                                                     | Version 19.0.1.5.2, AGPL-3, `depends` `mail`, `portal` (1.1).                                                                                                                                                                                                 |
| `helpdesk_mgmt/models/helpdesk_ticket.py`                                               | `3caf5e110b4e0166b2ced32e7e511fb26b9ae45b9322afff41f3f7bd0e9133d7`                                                                     | Ticket fields (number, name, required description, team, stage, user, partner, company, channel, closed date), `_mail_post_access = "read"`, auto-assign in `default_get`, team stage on create, `portal.mixin` and `/my/ticket/<id>` (Terms, R10, R24, R61). |
| `helpdesk_mgmt/models/helpdesk_ticket_team.py`                                          | `869f7e447f6b05d68cb77bc0a0c7712f6befa7ab6406df8773d6c47c24a3fa10`                                                                     | Team members, company, `_get_applicable_stages()` (R3, R23).                                                                                                                                                                                                  |
| `helpdesk_mgmt/models/helpdesk_ticket_stage.py`                                         | `7ff3747e337b4e000dec2052d501c86ace9fadea8597b028f6846cf30d7134c3`                                                                     | Stage flags `closed`, `unattended`, stage e-mail template (Terms, R23, R40).                                                                                                                                                                                  |
| `helpdesk_mgmt/models/helpdesk_ticket_channel.py`                                       | `1bf4cc839e8e05d111c763bfde8f9ed7aa2160afee52034eddb47d21b2660fac`                                                                     | Ticket channel model (R24).                                                                                                                                                                                                                                   |
| `helpdesk_mgmt/models/res_company.py`                                                   | `7ccb96dae2a763cf87627f9d0004d118a0cf8eda793dd8c65cefb51180f88bd2`                                                                     | Company option "auto assign tickets", default true (R24).                                                                                                                                                                                                     |
| `helpdesk_mgmt/models/res_users.py`, `res_partner.py`                                   | `60bbf2236772e076f0c5ad87b84c42f732e304b84d5f0a0c7616220fe8ed4232`, `77bdbecc6037fd68b93abab37f5030215c17a676a352be0d5959d4d8fd8d6182` | Users' teams; tickets per contact (R22).                                                                                                                                                                                                                      |
| `helpdesk_mgmt/security/helpdesk_security.xml`, `ir.model.access.csv`                   | `490dc29440ed0ab1bf234a86d945bcf6ba4174c2004cf520dbbd9b121be2c4a9`, `4e59ed036b1682b73639d50744c4f273c34452e1bde40ddc552741ac7eb3427b` | Groups (personal, team, all tickets, manager), record rules, company rules (1.2, R60–R63).                                                                                                                                                                    |
| `helpdesk_mgmt/data/helpdesk_data.xml`                                                  | `426a0843d6d89e238589357b7fe5e58da5a6b1ecf11924859b08be737d616e0f`                                                                     | Default stages and which are closed, ticket sequence `HT` + 5 digits, default channels, "ticket created" subtypes (Terms, 10.1).                                                                                                                              |
| `helpdesk_mgmt_rating/models/helpdesk_ticket.py`, `helpdesk_ticket_stage.py`            | `a555a5361a5ea7aca10062738bce771c8b8c38d0181e10c1e7e8dd3d2efec023`, `929306c488b1641c5977cd1e952f02b186cccb9ec24abfc5632eb5ea679ff439` | E-mail rating on stage change through `rating.mixin` (R45, section 9).                                                                                                                                                                                        |
| `helpdesk_ticket_partner_response/models/helpdesk_ticket.py`, `helpdesk_ticket_team.py` | `befff6884758cd406e2ba3fb9fb44c387457eedce799a59a9e9d1174c65b6cdd`, `79a057dbda1b517a6e3e0588b4fba0ca2cac37512953b849a0c9fd42c091181b` | Stage move on customer replies, checked against the posting user (R34, section 9).                                                                                                                                                                            |
| `helpdesk_mgmt_crm/wizard/helpdesk_ticket_create_lead.py`, `models/helpdesk_ticket.py`  | `67c937b4552b026fcfadba736e9030b7de10a7497c82ecf2c24fd0ce8776bc38`, `05276dac8561da7e8525e3bc0d2fb486bebe3b3b2d5a702d74c12857b700ed14` | Ticket-to-lead conversion exists and copies messages (S1-R4, section 9).                                                                                                                                                                                      |
| `helpdesk_mgmt_sla/models/helpdesk_ticket_team.py`                                      | `3a74a2114de0b8bd6075b2ff49a861f809b9730f4e3a0dabc0be57338b5199c4`                                                                     | Teams get a working calendar there; we keep our own calendar on the gateway so as not to depend on it (R50).                                                                                                                                                  |

The top-level module list of the clone (24 modules) has no WhatsApp module.

### 1.2 OCA/mail `mail_gateway` 19.0 (AGPL-3), as installed in the CI image

| File                                           | sha256                                                             | What was taken                                                              |
| ---------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| `mail_gateway/models/mail_gateway.py`          | `4f3a888b8875209eb9907428602ce1ea202c1c2d2cf39ab103d869cb4a3a0415` | `mail.gateway` has no chatter, hence our log model for legal choices (R71). |
| `mail_gateway/models/mail_gateway_abstract.py` | `48a9fb4cd64397ac3f20a6f665008f8e1e01b276da5f46b6ce3df9b8eef054c8` | Conversation creation with the gateway's members (R30).                     |

### 1.3 Name and existence checks (public, unauthenticated reads)

| Request                                                                                   | Result                                                                      |
| ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `https://pypi.org/pypi/odoo-addon-mail-gateway-whatsapp-helpdesk/json` (and `_` spelling) | HTTP 404: no such package.                                                  |
| `https://pypi.org/pypi/odoo-addon-helpdesk-mgmt-whatsapp/json`                            | HTTP 404.                                                                   |
| `https://api.github.com/repos/OCA/helpdesk/contents?ref=<16.0, 17.0, 18.0>`               | No module name containing "whats".                                          |
| `https://api.github.com/repos/OCA/mail/contents?ref=19.0`                                 | `mail_gateway`, `mail_gateway_telegram`, `mail_gateway_whatsapp` only.      |
| `https://api.github.com/repos/OCA/social/contents?ref=<17.0, 18.0>`                       | Gateway modules for Instagram, Telegram and WhatsApp; nothing for helpdesk. |

## 2. Odoo public documentation (allowed source §1.1)

Read from the public documentation's source repository
`https://github.com/odoo/documentation`, branch `19.0`, commit
`2388a413179adbe2b36eebf8f63dd82d44a53a28` (2026-12-29), sparse checkout of the files
below (CC-BY-SA; ideas only, no sentence reused).

| File (under `content/applications/`)               | sha256                                                             | What was taken (in our words)                                                                                                                  |
| -------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `services/helpdesk/overview/receiving_tickets.rst` | `a0833bf180c0945838a6511edddf107e82bacdfe037e7506ab45237f754542f8` | An agent can turn a chat conversation, including a WhatsApp one, into a ticket with a command; the transcript goes into the ticket (R26, R27). |
| `productivity/whatsapp.rst` (introduction only)    | `6d29fd731622b127c3d4b8700467ba57958090bea350979c5d31ec89987169ef` | Customer-started conversations reach a group of operators; the tip of one WhatsApp account per department (S1-R5).                             |
| `services/helpdesk/overview/ratings.rst`           | `9677f9c202abee8d4bb35d03c655148412c3ae8dc7a1d7c856ae5376073e9c7b` | Ratings are asked when a ticket reaches a closed stage, with a follow-up page for a comment (R40, R45).                                        |
| `services/helpdesk/advanced/close_tickets.rst`     | `69a5a1e945fd48c5ae615714c708b107fbf7dbac82915a6d363ba232b10ca7a8` | Headings only: closing by stage, by inactivity and by the customer (context for R23).                                                          |

## 3. Meta's public WhatsApp documentation (allowed source §1.4)

Fetched with `curl -A 'curl/8.5.0'` (Meta then answers in Markdown). Prefix `…/` =
`https://developers.facebook.com/documentation/business-messaging/whatsapp/`. The base
spec's Meta sources (window, templates, errors, webhooks) are relied on through the base
and are not repeated here.

| URL                                                  | sha256                                                             | What was taken                                                                                                                                                                                                    |
| ---------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `…/getting-opt-in.md`                                | `df17e5780907aa8974d1f607e4d32538ec4b46c96c7dc04064af95bf13fdb88d` | Opt-in is required before messaging; it may be general if local law is followed; it must name the business (R70 sources).                                                                                         |
| `…/templates/template-categorization.md`             | `1907c4e33d1cfa6ec908b34d2cda3581a5ede435443e529c2adc134d72258a0b` | Utility covers updates about a customer's own service and feedback requests about a specific interaction; a generic survey is marketing; a utility volume cap with error 131064 (R46, Q9).                        |
| `…/templates/utility-templates/utility-templates.md` | `816bd1648e14707fa53db48f0e43ae645bd32a3fb391480f91e715e0068085fa` | Utility templates are for transactional updates (R46).                                                                                                                                                            |
| `…/templates/overview.md`                            | `d3ef1d006b14c5b4fa8f232786441c5e232f5c1766a09ff75718a5f5d0085879` | Every template has one of three categories (R40, R46).                                                                                                                                                            |
| `…/pricing.md`                                       | `6205a352caa2b5a1d8f7c0984fcdbf96bf435aa778cd8c025883db5a241a4062` | Non-template messages only inside the 24-hour window, which each user message opens or resets; templates sent in the window are not charged (R40: acknowledgement as free text; section 7.3: charges are Meta's). |

`…/templates/utility-templates.md` (without the second path part) returned an HTML page
(sha256 `cf17c58e981c08914ccf6292c228d5277ff0b499b4db924a489291d032e39a9d`); not relied
on.

## 4. Dominican law (allowed source §1.4)

### 4.1 Ley 172-13, protección integral de los datos personales

| Copy                                                                                                                                       | sha256                                                             | Notes                                                                                                                                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `https://migracion.gob.do/wp-content/uploads/2019/10/Ley-172-13-sobre-proteccion-de-datos-personales-de-fecha-13-de-diciembre-de-2013.pdf` | `4d0f1820af5ed7e4d5c03155731e33490db166df6a05ff50eda0fa17436ea127` | Government site; returned a 5 KB HTML page, not the PDF. Not relied on.                                                                                                                                                                   |
| `https://pwc.com/ia/es/servicios/Regulacion-Legal/RD-Ley-172-13%20.pdf`                                                                    | `29719c241bf4580a033133b66234ff9538bbb436795d2069fa72f57f2f9ec526` | A scan of the law as published (signatures, promulgation by the President). Not an official site, but the only full copy reached; the Senate's copy (`memoriahistorica.senadord.gob.do`) failed with a TLS error. Text extracted locally. |

Taken (in our words): art. 5, numeral 3 — before collecting data that needs consent, the
person is told the purpose and recipients, that the file exists and who is responsible
for it and where, and that they may ask for access, correction and deletion (R72, R75);
art. 5, numeral 4 — processing without free, express and informed consent, in writing or
an equivalent, is unlawful (R70); art. 27, numeral 4 — no consent is needed for data
that come from a commercial, employment, contractual, scientific or professional
relationship and are needed for it (R70, R72).

### 4.2 Ley 358-05, general de protección de los derechos del consumidor o usuario

| Copy                                                                                                                                                              | sha256                                                             | Notes                                                                                                                                                                   |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `https://www.micm.gob.do/transparencia/images/pdf/transparencia/base-legal-de-la-institucion/leyes/Ley%20358-05%20Proteccion%20al%20Consumidor%20o%20Usuario.pdf` | `3e3710fe1526c6651f1dd4389a3c0cadda1446cc9fa50081009b3a82051bfc1c` | Ministry of Industry, Commerce and SMEs (official site). Its page headers read "Proy. de ley general…", so it may be the bill's text (spec Q7). Text extracted locally. |

Taken (in our words): art. 33 (c) — the right to truthful, clear and timely information
in Spanish, including through messaging services (R74); art. 62 (d) — in sales made at a
distance (telephone, digital media, messaging services), the provider lets the consumer
complain, return or exchange through similar means and states clearly the period for
complaints (R73).

### 4.3 Ley 310-14, envío de correos electrónicos comerciales no solicitados

**Not read.** The official copy
(`https://wp.ogtic.gob.do/wp-content/uploads/2019/02/Ley-310-14.pdf`) did not resolve
(DNS failure) and the Senate's copies failed (TLS error, timeout). Search result
snippets were seen but are not a source; nothing in the spec rests on this law (spec
Q6).

## 5. Odoo Community 19.0 source (allowed source §1.3)

The CI image's Odoo (`/opt/odoo`, 19.0, not a git checkout), LGPL-3.

| File                                                             | sha256                                                                                                                                 | What was taken                                                                          |
| ---------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `addons/rating/controllers/main.py`                              | `7d37a6020428229e0d4ace06b391ba3b38c32e69d422fb59aad18a5f6af55764`                                                                     | Routes `/rate/<token>/<rate>` (1, 5 or 10) and `/rate/<token>/submit_feedback` (R45).   |
| `addons/rating/views/rating_templates.xml`                       | `b039b1d86f2e8c93b14ed455500edf544e5d0e2b4fca6561f606d2be6936e655`                                                                     | The rating page offers all three scores, so a preselected one can be changed (R45, Q8). |
| `addons/rating/models/mail_thread.py`, `rating_data.py`          | `34a51ed02d4c6ce0c57928a08689ba91bc369724a86e50beaa918d537e65ad9b`, `39a7568874aeb96c360bec7d59c41b609c9387014e724fc02f5d1d55c3945fd3` | `_rating_get_access_token`, `rating_apply` on every `mail.thread`; score values (R45).  |
| `addons/mail/models/mail_thread.py`                              | `b8211c80c7aa5821acae8ce067e9a247631851fa267df3486d8aa1ccb24e6095`                                                                     | The tracked `user_id` is subscribed and notified on assignment (R30).                   |
| `addons/mail/models/discuss/discuss_channel.py`                  | `ae63f90a212121e3a7e0624d351087da705ecf52986634b81be52e0bd9daf870`                                                                     | `execute_command_<name>` methods (R26, S1-R4).                                          |
| `addons/mail/static/src/discuss/core/common/channel_commands.js` | `87a51009f3a19aa21b317f916508f30396b6f2a4619374a925f4001fb2b18dd4`                                                                     | The `discuss.channel_commands` registry with `channel_types` (R26, S1-R4).              |
| `addons/resource/models/resource_calendar.py`                    | `33daa2f56a0ccd66f7fc6be9f7ec301dc32698ecf2ae4e246d51c8c12dbdbb51`                                                                     | `_work_intervals_batch` with leaves (R51).                                              |

## 6. This repository

At commit `ccf0b3443d4509e00d3d3d630de1960fa9bd96e4` (branch `19.0`):
`specs/mail_gateway_whatsapp_document.md` (the base spec, all B-R references),
`specs/services-survey.md` (§1.1 H4, §5.3, §7 V1, Q7), `mail_gateway_whatsapp_crm/`
(lead routing hook `_whatsapp_incoming_document`, `whatsapp_lead_team_id`) and
`mail_gateway_whatsapp_document/` (`_whatsapp_block`, consent block reason, document
link fields, incoming flow, `i18n/es.po` showing which base strings are translated).
