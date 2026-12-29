# Sources: automation_oca_phase2

Spec: `specs/automation_oca_phase2.md` (issue #51). Spec session
`4809277a-9442-460e-ab47-8e3c08981001`, 2026-12-29. All pages and files were read on
2026-12-29 (UTC). Hashes are sha256 of the bytes fetched: the raw HTML or JSON response
for web pages and API calls, the file as installed for local Community and OCA files,
and the file at commit `b22a29b` for files of this repository. Nothing was copied
verbatim apart from technical identifiers (model, field, method, XML id, selection value
and route names) that the spec must name. No Odoo Enterprise source, package or instance
was searched for, opened or used. Encountered forbidden material: none.

## 1. OCA (allowed source §1.3)

GitHub's public REST API, unauthenticated, read-only; PyPI's public simple index.

| Request                                                                                             | sha256                                                             | What was taken                                                                                                             |
| --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| `GET /repos/OCA/automation/contents?ref=16.0`                                                       | `23e1b8ae8e535cee982ea65ed74e1ee94287b822a4764918f4d077748fa6f72d` | Only `automation_oca` on 16.0 (name check, section 1).                                                                     |
| `GET /repos/OCA/automation/contents?ref=17.0`                                                       | `9057cb71620d9942fa966b8e14f523c09bc970ae6b2f15b67ea1582ec18ac8c7` | Same on 17.0.                                                                                                              |
| `GET /repos/OCA/automation/contents?ref=18.0`                                                       | `532b338ac0438583519a910590be6e54decb291c22df311db362b8b875719913` | Same on 18.0.                                                                                                              |
| `GET /repos/OCA/automation/contents?ref=19.0`                                                       | `c2f06811eae9d47e53b0d84e46f492aa00fa28062f2aed9688d866f4e885ca04` | No module on 19.0 yet (PR #58 still open).                                                                                 |
| `GET /repos/OCA/automation/pulls?state=all&per_page=100`                                            | `caeb901dfc952094199a458859b572f002bafae2ce905b86eb48793dec2a96aa` | No open or closed PR adds goals, A/B tests, send times, templates or WhatsApp steps; no module name like ours (section 1). |
| `GET https://pypi.org/simple/odoo-addon-automation-oca-{goal,ab-test,send-time,template,whatsapp}/` | not hashed (HTTP 404 each)                                         | No released OCA package with these names (section 1).                                                                      |

Local OCA files (as installed from the pinned PR #58 head `050bdd1` and from
`odoo-addon-mail_gateway_whatsapp==19.0.1.0.1.1`):

| File                                                     | sha256                                                             | What was taken                                                                                                                                                                                                       |
| -------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `automation_oca/models/automation_configuration.py`      | `6feaf40716f6fc00b5abc7fdfad0db46ad4ce745dfa42cd567344e017d0b9678` | Enrolment (`run_automation`, company filter), `_create_record_vals`, JSON export and import (`_export_configuration`, `_create_document_from_data`), external ids (R4, R18, R58, R73, R97; test 5's company remark). |
| `automation_oca/models/automation_configuration_step.py` | `49be63c5e745180767e12cd1b2eaa0ee553d5b90dfb792c396cf652c4ab0d76d` | `_trigger_types()` keys, parent check, `_get_record_activity_scheduled_date` (where timing hooks in, R61), `_create_record_activity_vals` (`do_not_wait`), step export.                                              |
| `automation_oca/models/automation_record.py`             | `019062f4609cf94cbd702a876e776a948282929c1a2d63fd40139cdad6e36189` | Participant state computed from scheduled steps (R14).                                                                                                                                                               |
| `automation_oca/models/automation_record_step.py`        | `0ec2bab361f924c3a789231b5aa4c16a697e46a1cd506b8cc566b38ac9d1faf9` | `run`, `cancel`, `_activate` (activation date = now + delay), `_trigger_activities`, event setters, `_check_to_execute`, `step_actions`, `retry` (R14, R45, R62, R92, tests 6, 38).                                  |
| `automation_oca/security/security.xml`                   | not hashed                                                         | Group ids `group_automation_user`, `group_automation_manager` (R5, R39).                                                                                                                                             |
| `mail_gateway/models/mail_thread.py`                     | `8613a535b14cd715d4ebbdd36be12fc23f21caa0f7c31a81a976b84d21113c0d` | Gateway notifications are sent while the message is posted (`_notify_thread_by_gateway`), so a WhatsApp send happens inside the poster's transaction (R87, R88).                                                     |
| `mail_gateway/models/mail_message.py`                    | `5454d89ee4135da2696eccfbf7c24a28051e07100bcc878620ce90244b9da42a` | `_send_to_gateway_thread`: conversation message and the document notification copying its status and wamid (R83, R88).                                                                                               |
| `mail_gateway/models/mail_notification.py`               | `993954fa9b3fb867cb5c24e1d30d6f80fb278095ce69a1abbce5b1f4c28f5aa9` | `send_gateway` (R88).                                                                                                                                                                                                |

## 2. This repository at `b22a29b` (merged work phase 2 builds on)

Read as the base the issue says to build on (our own code and specs, not a web source):

- `specs/automation_oca_mass_mailing.md` and its implementation
  `automation_oca_mass_mailing/` (models `automation_record_step.py`: batches,
  savepoints, locks, `_commit_step_batch`, grouped rendering;
  `automation_configuration.py`: step mailings, figures;
  `wizards/mail_compose_message.py` and `sms_composer.py`: where the step mailing is
  chosen for a trace; `mailing_mailing.py`: `automation_configuration_id`). Taken: every
  "phase 1 R*n*" reference, R2, R3, R44, R54, and the hooks named in Data.
- `specs/mail_gateway_whatsapp_document.md` (sections 3, 5, 7, 10.1 and 12) and its
  implementation `mail_gateway_whatsapp_document/` (`models/mail_gateway_whatsapp.py`:
  `_whatsapp_deliver`, `_whatsapp_block`, `_whatsapp_failure_values`;
  `models/mail_whatsapp_consent.py`: `_whatsapp_block_reason`;
  `wizards/whatsapp_composer.py`: recipient and block rules;
  `models/mail_notification.py`: retry job; `tests/common.py`: `FakeMeta`,
  `WhatsAppCommon`). Taken: section F, the WhatsApp acceptance-test data, and the
  observation that phase 1 WhatsApp sends synchronously (R87).
- Git history: `f9c0b08` (#57), `b2105e0` (#53), `e736a2e` (#125), `efa75e3` (#62),
  `bd3ff6a` (#106) to confirm the blockers of #51 are merged ("Where phase 2 starts").

## 3. Odoo Community 19.0 (allowed source §1.3, LGPL-3), as installed under `/opt/odoo`

| File                                              | sha256                                                             | What was taken                                                                                                                                                                           |
| ------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `addons/mass_mailing/models/mailing.py`           | `d3bd67361082b04eb3fd8de594bc86ad9f49c10646306917796f8e65ff093acf` | How Community's one-shot A/B testing works: test percentage, random sample, winner by sorting on a ratio, copy of the winner sent to the rest; `mailing_type` selection (R41, R50, R82). |
| `addons/mass_mailing/models/utm_campaign.py`      | `1d76c01ad4a421aa64eab7a676e3bcd2f132652ceda4cfefd3fb636df1b5e919` | Winner choices (manual, open, click, reply ratio), "send final on" date and its job (R46, R50).                                                                                          |
| `addons/mass_mailing/models/mailing_trace.py`     | `75173cf473fb3bdd3dd5165ae45f4ef8a4e616847d4bf5f8452aac8e29ca2b35` | Trace statuses (`pending` = Sent, `sent` = Delivered, …), `sent_datetime`, `open_datetime`, `reply_datetime`, `links_click_datetime` (R30, R86, R90).                                    |
| `addons/mass_mailing_sms/models/mailing_trace.py` | `9b658dadeb46df553258583be40386ffeaf43e7ca677cca998afc0cf5e1e60a3` | `trace_type` `selection_add` pattern and `sms_number` (R86).                                                                                                                             |
| `addons/mass_mailing_sms/models/utm.py`           | `45d9ddd4661305697061ac6535d4c94509126aa44196152f7772ba6868f2b85e` | SMS winner choice is click rate only (R50).                                                                                                                                              |
| `addons/mass_mailing_crm/models/utm.py`           | `761fa23634952805082497cd24d3f8360b0669d8c6b9be948bd4fc908901e551` | Winner by leads (R50 background).                                                                                                                                                        |
| `addons/mass_mailing_sale/models/utm.py`          | `4ba6fca79906c1281ed7dec1380c2f34143153af526a603ebb09d4d7a8310944` | Winner by quotations and revenue (R50 background).                                                                                                                                       |
| `addons/utm/models/utm_mixin.py`                  | `c76099837ed8af10fc84da7ce0497c99cdda22cefe8b7c7fc588957704ee7ed5` | `_find_or_create_record` (R82).                                                                                                                                                          |
| `odoo/addons/base/models/res_partner.py`          | `bc891cfd47e529fec445be3b498a70061afd94f7ecfacf4264ed766631ca7f5c` | Partner `tz` field (R60).                                                                                                                                                                |
| `addons/crm/models/crm_lead.py`                   | not hashed                                                         | `expected_revenue` (monetary in the company currency), `date_closed`, `won_status`, `date_conversion` (R74, tests).                                                                      |
| `odoo/addons/base/models/res_currency.py`         | not hashed                                                         | `_convert(from_amount, to_currency, company, date)` (R13).                                                                                                                               |

## 4. Odoo public documentation (allowed source §1.1), for what features do

Read as descriptions of behaviour only. No sentence, UI string, template name or image
was taken; our built-in template names and texts (R74) are our own and differ from the
examples these pages list.

| URL                                                                                                                      | sha256                                                             | What was taken                                                                                                                                                           |
| ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| https://www.odoo.com/documentation/19.0/applications/marketing/marketing_automation.html                                 | `f3c319778a6687e66df827bcc00926c9218c3801ebdf031e623b0ca9de6c8444` | The idea of a gallery of campaign templates grouped by theme, next to "start from scratch" (R70, R73).                                                                   |
| https://www.odoo.com/documentation/19.0/applications/marketing/marketing_automation/understanding_metrics.html           | `4e75e4b6da74410633e13fe6ff9c14cbcb1ebeee4e76940c7c7f7db742d68f87` | That journey tools show per-step message figures, including for a WhatsApp step (R95), and that open tracking is approximate.                                            |
| https://www.odoo.com/documentation/19.0/applications/marketing/marketing_automation/workflow_activities.html             | `23adf510ea9868b51b4bcb913e962c72c4dc0bbff770aba224db3bcdb6eb5da5` | General behaviour of delays and expiry (already in automation_oca); nothing new taken.                                                                                   |
| https://www.odoo.com/documentation/19.0/applications/marketing/email_marketing.html                                      | `bccd78ee09ad397a0e33ae065cc0981eaeaac25342dc36bc17eacf103589c344` | A/B testing of mailings: a test percentage, winner criteria (open, click, reply rate, leads, quotations, revenue, manual) and a date to send the winner (R41, R46, R50). |
| https://www.odoo.com/documentation/19.0/applications/marketing/marketing_automation/campaign_templates/double_optin.html | `b761e86f9cb8869c8f5d0f00e6c05c462f520d6eda6b44a2476af44c3f199595` | Fetched with the index; not used.                                                                                                                                        |
| https://www.odoo.com/documentation/19.0/applications/marketing/marketing_automation/testing_running.html                 | `1d826c0719bcd2df3b56d22262af6e0895647a3fadd0337fefb5cddc9ee70b6c` | Fetched with the index; not used.                                                                                                                                        |
| https://www.odoo.com/documentation/19.0/applications/marketing/sms_marketing.html                                        | `cdc73aa40406ac358e8f95d84250df01d914a11ddebc3311ac06648d52663a24` | Index page only; not used.                                                                                                                                               |

## 5. Comparable open products (allowed source §1.6)

| URL                                                              | sha256                                                             | What was taken                                                                                                                                                                                                               |
| ---------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| https://kb.mautic.org/print-24.html (Mautic KB, A/B test emails) | `67b0dc991e3ee68efa71f334e699f09c1b6efcf76738bf1bccf06767ed957f39` | Variants with traffic weights summing to at most 100 %, the parent taking the remainder, winner criteria, ending a test early by picking a winner by hand (R40, R41, R47).                                                   |
| https://docs.mautic.org/en/7.2/campaigns/campaign_builder.html   | `71db4f8bbac686aadc533b1ee856168c2bbcbc6889f624bb60e92e0bd38e3f8b` | "Smart event schedule": an optimal hour from a contact's past interactions, each counted once per hour, a minimum number of interactions, fall back to default hours, contact's time zone (R63). Delays on non-action paths. |

Two web searches (Mautic send-time restrictions; Mautic A/B winner criteria) only
located the two pages above; forum posts and third-party pages in the results were not
used.

## 6. General knowledge (allowed source §1.6)

- Last-touch attribution within a lookback ("attribution") window, a common marketing
  analytics notion (R30, R31). The defaults (7 days, sent) are our design (Q3).
- Smooth weighted round-robin (largest-deficit) allocation, used in load balancers, for
  exact shares without randomness (R43). The counts in tests 10, 13, 14, 16 and 18 were
  computed with a short script of that rule.
- IANA time-zone rules for America/Santo_Domingo (UTC−4, no daylight saving) and
  America/New_York (daylight saving from 2026-03-08 07:00 UTC) (tests 21 to 26).
