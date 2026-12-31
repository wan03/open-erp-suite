---
module: services-survey
status: ready
spec_session: 0cae0ad3-30ba-4b2e-b3ea-acb7da7a2f8e
date: 2026-12-31
---

# Survey: services (helpdesk, field service, planning, timesheets)

## Purpose

A business that sells its time (support contracts, installation and repair, consulting,
maintenance rounds) needs a support desk, jobs at customers' sites, a schedule for its
people and equipment, and time records that turn into invoices. Odoo sells most of this
only in Enterprise. This survey lists what Community 19.0 already has for those four
areas, maps each missing feature to OCA modules with their 19.0 readiness, explains how
the pieces fit with what this repository already ships, and proposes two new
distribution profiles and a ranked list of ports and new modules (V1, V2, …). The
maintainer uses it to plan work; an implementation session uses §6 to fill
`distribution/`; integrators use it to explain the migration.

It follows `specs/oca-replacements.md` (called "the OCA survey" below): same
conventions, same method, same kind of install test. It does not repeat that survey.
Online booking of appointments (its W4), subscriptions (S1) and rental (S2) are covered
there and already built in this repository; §5 only says how they meet the services
modules.

This is a survey, not a module spec. Sections 1–7 are findings. The numbered
requirements (R1–R14) cover what an implementation session builds from them: the profile
files, the checks on them, and the follow-up issues.

### Conventions

- **Usage** is our judgement of how widely a small or medium Dominican business that
  sells services uses the feature. It is labelled _(our judgement)_ in every table
  heading: **H** most such companies use it, **M** some, **L** few.
- **Community 19.0** says whether stock Community 19.0 has the feature: **yes**, **no**,
  or **partly** (with what is there).
- **19.0 status**, **Last activity**, **Maintainers** and **Licence** mean exactly what
  the OCA survey's conventions say (released = installable on OCA's `19.0` branch and
  published on PyPI; _PR #n_ = an open pull request against `19.0`; _18.0 only_; _older
  (n.0)_ = newest release older than 18.0). Last activity is the date of the last commit
  on `19.0` touching the module, or the PR's last update. "—" means none; a module with
  no `maintainers` key is maintained by its repository's OCA team.
- **Dev. status** is the manifest's `development_status`; "—" means the key is absent
  (OCA's tooling then treats the module as Beta).
- **Basis.** Every fact is **checked** against a source listed in
  `specs/_sources/services-survey.md`, unless it is marked _(inferred)_. Where a fact
  could not be confirmed, the text says "not confirmed".
- "(our design)" marks a choice no source prescribes.
- All data is as of **2026-12-31**.

### How "Enterprise-only" was established

As in the OCA survey: (1) Odoo's public editions comparison page, which marks Helpdesk,
Planning and Appointments as Enterprise-only, Project and Timesheet as Community, and,
under Timesheet, "grid view, timer, reminders, timesheet validation" as Enterprise-only;
(2) Odoo's public 19.0 user documentation, read only for _what a feature does_; (3)
Community 19.0's own source. **Field Service has no row on the editions page.** We count
it as Enterprise-only because the public documentation describes it as an app and no
Community 19.0 addon provides it (all 650 addons in the CI image were checked). Unlike
Accounting and Inventory, Community 19.0's settings screens offer **no** upgrade toggle
for any services app, so method (3) gives no signal here beyond "no addon exists".

No Enterprise source, instance, screenshot or remembered internal was used. Features are
described in our own words.

### What Community 19.0 already has for services (checked in its source)

Projects and tasks with stages, recurring tasks, sub-tasks, dependencies and milestones
(`project`); an email alias per project that turns incoming mail into tasks; customer
ratings on tasks (`rating`, `portal_rating`); a customer portal for projects and tasks;
time logged on tasks as analytic lines (`hr_timesheet`); invoicing of services on
ordered or delivered quantities, with delivered hours taken from timesheets
(`sale_timesheet`, `sale_project`); the project profitability panel fed by sales,
timesheets, purchases and expenses (`project_account`, `sale_timesheet` and others);
timesheet entries generated from approved time off (`project_timesheet_holidays`);
timesheets shown on the portal (`hr_timesheet` portal controller); employee working
schedules and material resources (`resource`, whose resources are of type user or
material); time off (`hr_holidays`); skills (`hr_skills`); live chat (`im_livechat`,
`website_livechat`); repairs (`repair`); a default warehouse per user (`sale_stock`);
calendar, kanban, list, pivot and graph views. **Not** in Community: Gantt and map
views, the timesheet timer, grid and validation, and every helpdesk, planning and field
service model.

## 1. Helpdesk

OCA's helpdesk family is built on `helpdesk_mgmt` (repository `helpdesk`): teams with an
email alias each, stages (with an email template, "unattended" and "closed" flags),
categories, tags, channels, priorities, a dashboard, and a portal where signed-in
customers open, follow, answer and close their tickets. Every add-on below depends on
it.

### 1.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                                                          | Usage | Community 19.0                                            | OCA module(s)                                                                                                       | Gaps against the feature                                                                                                                                                                                     |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------- | ----- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| H1  | Support teams, each with its own ticket pipeline (stages, tags, categories, priority, dashboard)                                             | H     | no (project tasks can stand in, without tickets)          | `helpdesk_mgmt`, `helpdesk_type` (ticket types)                                                                     | Covered.                                                                                                                                                                                                     |
| H2  | Tickets from email: one address per team, the subject becomes the title, replies thread on the ticket                                        | H     | no                                                        | `helpdesk_mgmt` (alias per team), `helpdesk_ticket_partner_response` (moves the stage when the customer answers)    | Covered.                                                                                                                                                                                                     |
| H3  | Tickets from a public website form, without signing in                                                                                       | M     | no                                                        | `helpdesk_mgmt` (form at `/new/ticket`, **signed-in users only**); `website_helpdesk_mgmt` (PR #1131)               | **No released public form**: anonymous visitors cannot open a ticket. Rank V2. Community's `google_recaptcha` and `website_cf_turnstile` can protect a public form.                                          |
| H4  | Tickets from WhatsApp conversations                                                                                                          | H     | no                                                        | none. OCA's connector `mail_gateway_whatsapp` (OCA/mail, released) and this repo's `mail_gateway_whatsapp_document` | **Nothing turns a WhatsApp conversation into a ticket or puts a WhatsApp button on tickets.** This repo's `mail_gateway_whatsapp_crm` does the same for leads, so the pattern exists. Rank V1.               |
| H5  | Tickets from a live-chat conversation (a command in the chat, or a chatbot step)                                                             | L     | no (live chat itself is Community)                        | `helpdesk_mgmt_livechat` (18.0 only)                                                                                | Not on 19.0. Rank V12.                                                                                                                                                                                       |
| H6  | Automatic assignment of new tickets to team members (balanced by open tickets, round robin), skipping people on leave                        | M     | no                                                        | `helpdesk_mgmt_assign_method` (PR #1040); `helpdesk_mgmt_assign_method_hr_holidays` (older, 17.0)                   | **No released auto-assignment.** Assignment by tag (expertise) is in neither. Rank V3.                                                                                                                       |
| H7  | Service level targets: deadline to reach a stage, counted in the team's working hours, paused in some stages, status per ticket and a report | M     | no                                                        | `helpdesk_mgmt_sla` (released); `helpdesk_type_sla` (PR #1166)                                                      | Covered: criteria by team, category, tag and a free filter (so priority and customer too); working calendar per team; ignored stages; one status per target; a report. SLA by ticket type waits on PR #1166. |
| H8  | Customer portal: list, read, answer and close one's tickets; restrict which teams a customer may use                                         | H     | no                                                        | `helpdesk_mgmt`; `helpdesk_portal_priority` (customer sets priority); `helpdesk_portal_restriction` (PR #997)       | Covered, except per-customer team restriction (PR).                                                                                                                                                          |
| H9  | Customer satisfaction ratings sent when a ticket closes                                                                                      | M     | partly (rating framework, used by tasks and chat)         | `helpdesk_mgmt_rating` (rating email template on a stage)                                                           | Covered.                                                                                                                                                                                                     |
| H10 | Close inactive tickets after N days; let customers close their own                                                                           | M     | no                                                        | `helpdesk_ticket_close_inactive` (Alpha); customer close is in `helpdesk_mgmt`                                      | Inactive closing is Alpha, so optional only (§6.3).                                                                                                                                                          |
| H11 | Merge duplicate tickets; link related tickets                                                                                                | L     | no                                                        | `helpdesk_mgmt_merge`, `helpdesk_ticket_related`                                                                    | Covered.                                                                                                                                                                                                     |
| H12 | Turn a ticket into a lead or opportunity                                                                                                     | L     | no                                                        | `helpdesk_mgmt_crm`                                                                                                 | Covered.                                                                                                                                                                                                     |
| H13 | Log time on tickets and bill it (prepaid hours or time and material) through a sales order line                                              | H     | no (timesheets and time billing exist for tasks only)     | `helpdesk_mgmt_timesheet`, `helpdesk_mgmt_timesheet_sale`, `helpdesk_mgmt_project`                                  | Covered. Rounding of billed time waits on `sale_timesheet_rounded` (T6).                                                                                                                                     |
| H14 | Link tickets to sales orders and products                                                                                                    | M     | no                                                        | `helpdesk_mgmt_sale`, `helpdesk_mgmt_sale_project`, `helpdesk_product`                                              | Covered.                                                                                                                                                                                                     |
| H15 | Link tickets to invoices; issue a credit note from a ticket                                                                                  | M     | no                                                        | `helpdesk_mgmt_account` (older, 16.0)                                                                               | **Not on 18.0 or 19.0.** Rank V6.                                                                                                                                                                            |
| H16 | Start a product return (and a repair) from a ticket                                                                                          | M     | no (Community has repairs; returns are reverse transfers) | `rma`, `rma_sale` (released) — no link to tickets in any OCA branch 16.0–19.0                                       | **No ticket ↔ return link.** Rank V7. Coupons from a ticket: Community has `loyalty`; no link, not ranked (L).                                                                                              |
| H17 | Send a technician from a ticket                                                                                                              | M     | no                                                        | `helpdesk_mgmt_fieldservice`                                                                                        | Covered once field service is installed (§2).                                                                                                                                                                |
| H18 | Help centre: knowledge articles, forum, courses linked to the team                                                                           | L     | partly (forum and eLearning apps are Community)           | none linking them to teams                                                                                          | Not ranked.                                                                                                                                                                                                  |

### 1.2 OCA module facts (Helpdesk)

| Module                                    | Repository | 19.0 status         | Dev. status       | Licence | Maintainers             | Last activity |
| ----------------------------------------- | ---------- | ------------------- | ----------------- | ------- | ----------------------- | ------------- |
| `helpdesk_mgmt`                           | helpdesk   | released 19.0.1.5.2 | Production/Stable | AGPL-3  | —                       | 2026-12-09    |
| `helpdesk_type`                           | helpdesk   | released 19.0.1.1.0 | Beta              | AGPL-3  | nelsonramirezs, max3903 | 2026-11-11    |
| `helpdesk_ticket_partner_response`        | helpdesk   | released 19.0.1.5.2 | —                 | AGPL-3  | peluko00                | 2026-12-26    |
| `website_helpdesk_mgmt`                   | helpdesk   | PR #1131            | —                 | AGPL-3  | victoralmau             | 2026-10-17    |
| `helpdesk_mgmt_livechat`                  | helpdesk   | 18.0 only           | —                 | AGPL-3  | marcelsavegnago         | —             |
| `helpdesk_mgmt_assign_method`             | helpdesk   | PR #1040            | —                 | AGPL-3  | not read (17.0)         | 2026-11-22    |
| `helpdesk_mgmt_assign_method_hr_holidays` | helpdesk   | older (17.0)        | —                 | AGPL-3  | not read                | —             |
| `helpdesk_mgmt_sla`                       | helpdesk   | released 19.0.1.1.0 | —                 | AGPL-3  | —                       | 2026-12-04    |
| `helpdesk_type_sla`                       | helpdesk   | PR #1166            | —                 | AGPL-3  | —                       | 2026-12-10    |
| `helpdesk_portal_priority`                | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | lbarry-apsl             | 2026-08-24    |
| `helpdesk_portal_restriction`             | helpdesk   | PR #997             | —                 | AGPL-3  | lbarry-apsl             | 2026-10-18    |
| `helpdesk_mgmt_rating`                    | helpdesk   | released 19.0.1.1.0 | —                 | AGPL-3  | —                       | 2026-12-04    |
| `helpdesk_ticket_close_inactive`          | helpdesk   | released 19.0.1.1.0 | Alpha             | AGPL-3  | miquelalzanillas        | 2026-12-04    |
| `helpdesk_mgmt_merge`                     | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-10-19    |
| `helpdesk_ticket_related`                 | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | peluko00                | 2026-07-28    |
| `helpdesk_mgmt_crm`                       | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | victoralmau             | 2026-09-03    |
| `helpdesk_mgmt_timesheet`                 | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-11-11    |
| `helpdesk_mgmt_timesheet_sale`            | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-11-24    |
| `helpdesk_mgmt_project`                   | helpdesk   | released 19.0.1.0.0 | Production/Stable | AGPL-3  | —                       | 2026-12-12    |
| `helpdesk_mgmt_sale`                      | helpdesk   | released 19.0.1.0.0 | Production/Stable | AGPL-3  | —                       | 2026-11-11    |
| `helpdesk_mgmt_sale_project`              | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-10-19    |
| `helpdesk_product`                        | helpdesk   | released 19.0.1.1.0 | Beta              | AGPL-3  | —                       | 2026-11-11    |
| `helpdesk_mgmt_activity`                  | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-07-28    |
| `helpdesk_mgmt_account`                   | helpdesk   | older (16.0)        | —                 | AGPL-3  | —                       | —             |
| `helpdesk_mgmt_fieldservice`              | helpdesk   | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-11-16    |
| `rma`                                     | rma        | released 19.0.1.2.2 | Production/Stable | AGPL-3  | pedrobaeza, chienandalu | 2026-12-16    |
| `rma_sale`                                | rma        | released 19.0.1.1.1 | Production/Stable | AGPL-3  | pedrobaeza              | 2026-11-25    |
| `mail_gateway_whatsapp`                   | mail       | released 19.0.1.0.2 | —                 | AGPL-3  | —                       | 2026-12-18    |

"Not read" means we did not open the 17.0 manifest's `maintainers` key. On 19.0 the
WhatsApp connector lives in OCA/mail; on 18.0 it was in OCA/social.

## 2. Field service

OCA's field service (repository `field-service`) is a separate application built on
`fieldservice`: service orders at a **location** (a place linked to a customer),
assigned to **workers** (contacts, which may be employees or subcontractors), with
teams, stages, order types, templates, categories, equipment, territories
(`base_territory`), planned start and end, and signature fields on the order. It does
**not** use project tasks; `fieldservice_project` links the two.

### 2.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                         | Usage | Community 19.0                                                                                                          | OCA module(s)                                                                                                                                                                          | Gaps against the feature                                                                                                                                                                                              |
| --- | ----------------------------------------------------------------------------------------------------------- | ----- | ----------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1  | Jobs at a customer's site: location, worker(s), stages, order types, templates with instructions, equipment | H     | no                                                                                                                      | `fieldservice`, `base_territory`                                                                                                                                                       | Covered.                                                                                                                                                                                                              |
| F2  | A job created by confirming a sale of a service product                                                     | H     | no (a sold service can create a **task**)                                                                               | `fieldservice_sale`                                                                                                                                                                    | Covered.                                                                                                                                                                                                              |
| F3  | A job created from a support ticket                                                                         | M     | no                                                                                                                      | `helpdesk_mgmt_fieldservice`                                                                                                                                                           | Covered.                                                                                                                                                                                                              |
| F4  | Scheduling and dispatch: jobs per worker on a timeline, in the calendar, daily routes, blackout days        | H     | no (no Gantt view)                                                                                                      | `fieldservice_timeline` (+ `web_timeline`), `fieldservice_calendar`, `fieldservice_route`, `fieldservice_availability`, `fieldservice_skill`                                           | Covered for dispatchers. No drag-and-drop by skill or distance (inferred from the module descriptions).                                                                                                               |
| F5  | Map of the day's jobs and an itinerary                                                                      | M     | no (no map view)                                                                                                        | `fieldservice_google_map` (released, needs a Google Maps API key); `fieldservice_geoengine` (PR #1680, needs PostGIS)                                                                  | Released option depends on a paid external service; the open one needs a PostGIS database. Optional only (§6.3); route optimisation not ranked.                                                                       |
| F6  | Technician's day on a phone: today's jobs, directions, start/stop, materials, notes, worksheet, signature   | H     | no native app (the editions page marks the mobile apps Enterprise); the web client runs in a phone browser _(inferred)_ | none dedicated; `fieldservice_portal` lets **customers** follow their orders                                                                                                           | **No screen made for technicians.** Everything is reachable from the standard order form, but it is a back-office form. Rank V5.                                                                                      |
| F7  | Materials used on the job, taken from the technician's van stock and added to the invoice                   | H     | partly (default warehouse per user exists in `sale_stock`)                                                              | `fieldservice_stock`, `fieldservice_sale_stock`; material lines that create deliveries in PR #1748                                                                                     | Deliveries are linked to orders and to sale orders. Recording materials **on the job** waits on PR #1748. Recheck when merged (R12).                                                                                  |
| F8  | Worksheets: a form per kind of job (checkboxes, measures, photos) filled on site and sent with the report   | M     | no                                                                                                                      | `fieldservice_activity` (a checklist); `fieldservice_survey` (older, 14.0)                                                                                                             | **No typed worksheet on 19.0.** Rank V4.                                                                                                                                                                              |
| F9  | Customer signature on site, required before closing                                                         | H     | no                                                                                                                      | `fieldservice` (signature fields; a stage can ask for one), `fieldservice_sign` (on-site capture per company, optionally required before completion; or a document through `sign_oca`) | Covered.                                                                                                                                                                                                              |
| F10 | Recurring visits (maintenance rounds) on a rule, sold or not                                                | M     | no                                                                                                                      | `fieldservice_recurring`, `fieldservice_sale_recurring`                                                                                                                                | Covered.                                                                                                                                                                                                              |
| F11 | Invoicing the job: time and materials, or the sold price                                                    | H     | no                                                                                                                      | `fieldservice_account` (invoices linked to orders; invoice on completion in PR #1750), `fieldservice_sale` (delivered quantity set when the order is done), `fieldservice_timesheet`   | Fixed-price jobs sold on a sale order are covered. **Invoicing the hours logged on an order** through a sale order line is not described by any released module (not confirmed). Folded into V5's spec as a question. |
| F12 | Installed equipment and repairs at the customer's site                                                      | L     | partly (`repair` in the workshop)                                                                                       | `fieldservice_equipment_stock`, `fieldservice_repair`                                                                                                                                  | Covered. Optional (§6.3).                                                                                                                                                                                             |
| F13 | Vehicles assigned to workers                                                                                | L     | partly (Fleet app)                                                                                                      | `fieldservice_vehicle`; `fieldservice_fleet` (18.0 only)                                                                                                                               | Covered without Fleet. Optional.                                                                                                                                                                                      |
| F14 | Customers book a visit online                                                                               | M     | no                                                                                                                      | none; this repo's `website_resource_booking` books meetings, not jobs                                                                                                                  | Rank V11 (§5).                                                                                                                                                                                                        |

### 2.2 OCA module facts (Field service)

| Module                          | Repository    | 19.0 status          | Dev. status       | Licence | Maintainers                   | Last activity |
| ------------------------------- | ------------- | -------------------- | ----------------- | ------- | ----------------------------- | ------------- |
| `fieldservice`                  | field-service | released 19.0.1.5.1  | Production/Stable | AGPL-3  | max3903, brian10048           | 2026-12-09    |
| `base_territory`                | field-service | released 19.0.1.0.0  | Production/Stable | AGPL-3  | max3903, brian10048           | 2026-11-11    |
| `fieldservice_account`          | field-service | released 19.0.1.1.0  | Beta              | AGPL-3  | max3903, brian10048           | 2026-12-08    |
| `fieldservice_sale`             | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903, brian10048           | 2026-09-23    |
| `fieldservice_recurring`        | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903, brian10048           | 2026-10-01    |
| `fieldservice_sale_recurring`   | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903, brian10048           | 2026-09-23    |
| `fieldservice_stock`            | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | brian10048, max3903           | 2026-07-30    |
| `fieldservice_sale_stock`       | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903, brian10048           | 2026-10-08    |
| `fieldservice_sign`             | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903                       | 2026-08-18    |
| `sign_oca`                      | sign          | released 19.0.1.1.0  | —                 | AGPL-3  | etobella                      | 2026-12-26    |
| `fieldservice_portal`           | field-service | released 19.0.1.0.0  | —                 | AGPL-3  | aleuffre, renda-dev           | 2026-09-23    |
| `fieldservice_route`            | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903                       | 2026-07-30    |
| `fieldservice_availability`     | field-service | released 19.0.1.0.0  | —                 | AGPL-3  | ppyczko                       | 2026-07-30    |
| `fieldservice_timeline`         | field-service | released 19.0.1.1.0  | Beta              | AGPL-3  | max3903                       | 2026-09-23    |
| `web_timeline`                  | web           | released 19.0.1.0.1  | Production/Stable | AGPL-3  | —                             | 2026-11-11    |
| `fieldservice_calendar`         | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | hparfr                        | 2026-07-30    |
| `fieldservice_project`          | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | —                             | 2026-11-11    |
| `fieldservice_timesheet`        | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903                       | 2026-07-07    |
| `fieldservice_activity`         | field-service | released 19.0.1.0.1  | Beta              | AGPL-3  | max3903                       | 2026-11-11    |
| `fieldservice_skill`            | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903                       | 2026-07-30    |
| `fieldservice_stage_validation` | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | brian10048, max3903           | 2026-08-12    |
| `fieldservice_vehicle`          | field-service | released 19.0.1.0.0  | Beta              | AGPL-3  | max3903                       | 2026-07-30    |
| `fieldservice_equipment_stock`  | field-service | released 19.0.1.0.2  | Beta              | AGPL-3  | brian10048, max3903           | 2026-11-25    |
| `fieldservice_repair`           | field-service | released 19.0.1.0.1  | Beta              | AGPL-3  | max3903                       | 2026-11-25    |
| `fieldservice_google_map`       | field-service | released 19.0.1.0.1  | Beta              | AGPL-3  | max3903                       | 2026-10-08    |
| `fieldservice_geoengine`        | field-service | PR #1680 (and #1682) | Beta              | AGPL-3  | max3903                       | 2026-12-14    |
| `fieldservice_fleet`            | field-service | 18.0 only            | Beta              | AGPL-3  | wolfhall, max3903, brian10048 | —             |
| `fieldservice_survey`           | field-service | older (14.0)         | not read          | AGPL-3  | not read                      | —             |

Eight open PRs against `field-service` 19.0 (#1746–#1753, all updated 2026-12-14) change
behaviour of released modules: external vs employee workers, material lines, invoice on
completion, portal access to signature requests. They are not released; R12 asks that
this survey's rows be rechecked when they are.

## 3. Planning

Two different needs hide under "planning" (our analysis):

- **rostering**: shifts of people (and machines) by day, published to staff, with time
  off and double bookings caught. Shops, clinics, security and cleaning companies need
  it.
- **allocation**: which people work on which project or sold service over the coming
  weeks, and whether there is capacity. Consultancies and installers need it.

### 3.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                   | Usage | Community 19.0                                 | OCA module(s)                                                                                     | Gaps against the feature                                                                                                                   |
| --- | ----------------------------------------------------------------------------------------------------- | ----- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| P1  | Shift templates and a weekly roster per employee                                                      | M     | no                                             | `hr_shift` (shift-planning, PR #38; released 18.0)                                                | **Not on 19.0.** Rank V8.                                                                                                                  |
| P2  | Shifts for equipment (machines, rooms, vehicles)                                                      | L     | partly (material resources with working hours) | none for shifts; `resource_booking` books combinations of resources                               | Not covered as shifts. Folded into V8 as a question (Q5).                                                                                  |
| P3  | Roles, open (unassigned) shifts and automatic filling by role                                         | L     | no                                             | none                                                                                              | Not ranked separately; part of V8's design.                                                                                                |
| P4  | Conflicts: no person or machine in two places at once; time off and holidays respected                | M     | partly (time off; calendar shows overlaps)     | `hr_shift` (marks shifts on leave), `resource_booking` (refuses busy slots), `hr_holidays_public` | No conflict check across shifts, field service orders and bookings together. §5 recommends calendar events as the shared busy-time signal. |
| P5  | Publish the schedule: email each person their shifts, a page to see them, ask to swap or drop a shift | M     | no                                             | none (`hr_shift` sends nothing: no mail code in it)                                               | Rank V8.                                                                                                                                   |
| P6  | Plan tasks and sold service lines on a timeline (Gantt-like)                                          | M     | no (no Gantt view)                             | `project_timeline`, `project_timeline_hr_timesheet`, `sale_timesheet_timeline` (+ `web_timeline`) | Covered for tasks and sale order lines.                                                                                                    |
| P7  | Capacity vs workload by person and period                                                             | L     | no                                             | `project_forecast_line` (Alpha)                                                                   | Alpha: optional only.                                                                                                                      |
| P8  | Working-time profiles that change by date (part-time from a date, seasonal hours)                     | L     | partly (one schedule per employee)             | `hr_employee_calendar_planning`                                                                   | Released, but it breaks Community's `hr_holidays` demo data (§8, finding 1), so it stays optional. Rank V9 for the fix.                    |

### 3.2 OCA module facts (Planning)

| Module                          | Repository     | 19.0 status         | Dev. status       | Licence | Maintainers             | Last activity |
| ------------------------------- | -------------- | ------------------- | ----------------- | ------- | ----------------------- | ------------- |
| `hr_shift`                      | shift-planning | PR #38              | —                 | AGPL-3  | —                       | 2026-11-03    |
| `hr_shift_holidays_public`      | shift-planning | 18.0 only           | —                 | AGPL-3  | —                       | —             |
| `project_timeline`              | project        | released 19.0.1.0.1 | —                 | AGPL-3  | —                       | 2026-11-11    |
| `project_timeline_hr_timesheet` | project        | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-05-05    |
| `sale_timesheet_timeline`       | timesheet      | released 19.0.1.0.0 | —                 | AGPL-3  | —                       | 2026-06-11    |
| `project_forecast_line`         | project        | released 19.0.1.0.1 | Alpha             | AGPL-3  | —                       | 2026-11-11    |
| `project_role`                  | project        | PR #1747            | —                 | AGPL-3  | alexey-pelykh           | 2026-11-09    |
| `hr_employee_calendar_planning` | hr             | released 19.0.1.4.3 | —                 | AGPL-3  | victoralmau, pedrobaeza | 2026-12-16    |
| `hr_holidays_public`            | hr-holidays    | released 19.0.1.0.5 | —                 | AGPL-3  | —                       | 2026-12-04    |
| `resource_booking`              | calendar       | released 19.0.1.0.2 | Production/Stable | AGPL-3  | pedrobaeza, ows-cloud   | 2026-11-11    |

The `resource` and `route-planning` repositories have no 19.0 module (`route_planning`
and its family are 18.0 only and are about deliveries, not services).

## 4. Timesheets

Community 19.0 already logs time on tasks and invoices delivered hours (see "What
Community 19.0 already has" above). The editions page lists the grid view, the timer,
reminders and validation as Enterprise-only.

### 4.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                       | Usage | Community 19.0                                            | OCA module(s)                                                                                                                     | Gaps against the feature                                                   |
| --- | ------------------------------------------------------------------------- | ----- | --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| T1  | Start/stop timer on a task, ticket or timesheet line                      | H     | no                                                        | `hr_timesheet_time_control` (19.0; replaces 18.0's `project_timesheet_time_control`)                                              | Covered.                                                                   |
| T2  | Weekly grid: one row per project/task, one column per day                 | H     | no (list entry only)                                      | `hr_timesheet_sheet` (grid inside a period sheet, via `web_widget_x2many_2d_matrix`)                                              | Covered inside sheets.                                                     |
| T3  | Approval: the employee submits a period, a reviewer approves or refuses   | M     | no                                                        | `hr_timesheet_sheet`; reviewer policies `hr_timesheet_sheet_policy_project_manager` (PR #921), `…_department_manager` (18.0 only) | Covered with HR officers as reviewers. Manager-based policies wait on PRs. |
| T4  | Reminders to fill in or approve timesheets                                | M     | no                                                        | `hr_timesheet_sheet_activity` (18.0 only); `hr_timesheet_sheet_warning` (PR #957)                                                 | **No released reminder.** Rank V10.                                        |
| T5  | Billable hours invoiced from timesheets (time and material, prepaid)      | H     | yes (`sale_timesheet`)                                    | extras: `sale_timesheet_line_exclude`, `sale_order_update_timesheet_price`, `sale_timesheet_invoice_link` (Alpha)                 | Covered by Community.                                                      |
| T6  | Rounding billed time (log 5 minutes, bill 15)                             | M     | no                                                        | `sale_timesheet_rounded` (PRs #950, #1026)                                                                                        | Not released. Taken as an upstream release to watch (R12), not ranked.     |
| T7  | Project profitability (revenue against cost of time, purchases, expenses) | M     | yes (profitability panel; checked in code, not exercised) | —                                                                                                                                 | Covered by Community.                                                      |
| T8  | Monthly billable-time target per employee, with a leaderboard             | L     | no                                                        | none                                                                                                                              | Rank V14.                                                                  |
| T9  | Time off written into timesheets                                          | M     | yes (`project_timesheet_holidays`)                        | —                                                                                                                                 | Covered by Community.                                                      |
| T10 | Begin and end hours on each line; task required on a line                 | L     | no                                                        | `hr_timesheet_begin_end` or `hr_timesheet_time_control_begin_end`; `hr_timesheet_task_required`                                   | Covered. The two begin/end modules overlap: pick one (R8).                 |
| T11 | Portal users (subcontractors) enter their own time                        | L     | partly (customers can read timesheets on the portal)      | `hr_timesheet_portal` (Alpha)                                                                                                     | Alpha: optional only.                                                      |

### 4.2 OCA module facts (Timesheets)

| Module                                      | Repository | 19.0 status         | Dev. status       | Licence | Maintainers                               | Last activity |
| ------------------------------------------- | ---------- | ------------------- | ----------------- | ------- | ----------------------------------------- | ------------- |
| `hr_timesheet_time_control`                 | timesheet  | released 19.0.1.0.5 | —                 | AGPL-3  | victoralmau                               | 2026-12-16    |
| `hr_timesheet_sheet`                        | timesheet  | released 19.0.1.0.2 | —                 | AGPL-3  | —                                         | 2026-11-18    |
| `web_widget_x2many_2d_matrix`               | web        | released 19.0.1.0.0 | Production/Stable | AGPL-3  | JasminSForgeFlow, DavidJForgeFlow, hbrunn | 2026-09-03    |
| `hr_timesheet_sheet_autodraft`              | timesheet  | released 19.0.1.0.0 | —                 | AGPL-3  | —                                         | 2026-12-03    |
| `hr_timesheet_sheet_policy_project_manager` | timesheet  | PR #921             | —                 | AGPL-3  | —                                         | 2026-11-19    |
| `hr_timesheet_sheet_activity`               | timesheet  | 18.0 only           | —                 | AGPL-3  | —                                         | —             |
| `hr_timesheet_sheet_warning`                | timesheet  | PR #957             | —                 | AGPL-3  | —                                         | 2026-11-24    |
| `sale_timesheet_line_exclude`               | timesheet  | released 19.0.1.0.1 | —                 | AGPL-3  | —                                         | 2026-11-09    |
| `sale_order_update_timesheet_price`         | timesheet  | released 19.0.1.0.1 | —                 | AGPL-3  | —                                         | 2026-11-10    |
| `sale_timesheet_invoice_link`               | timesheet  | released 19.0.0.2.1 | Alpha             | LGPL-3  | rafaelbn, yajo                            | 2026-10-06    |
| `sale_timesheet_rounded`                    | timesheet  | PR #950 / #1026     | —                 | AGPL-3  | —                                         | 2026-12-08    |
| `hr_timesheet_begin_end`                    | timesheet  | released 19.0.1.0.0 | —                 | AGPL-3  | —                                         | 2026-05-01    |
| `hr_timesheet_time_control_begin_end`       | timesheet  | released 19.0.1.1.2 | —                 | AGPL-3  | CRogos                                    | 2026-11-23    |
| `hr_timesheet_task_required`                | timesheet  | released 19.0.1.0.0 | —                 | AGPL-3  | —                                         | 2026-03-27    |
| `hr_timesheet_portal`                       | timesheet  | released 19.0.1.0.1 | Alpha             | AGPL-3  | —                                         | 2026-12-07    |
| `crm_timesheet`                             | timesheet  | released 19.0.1.1.1 | —                 | AGPL-3  | —                                         | 2026-11-10    |

## 5. How they fit together, and with this repository

### 5.1 One record per kind of work (our design)

| Work                                      | Record                                                               | Why                                                                                                        |
| ----------------------------------------- | -------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| A customer's question or problem          | helpdesk ticket (`helpdesk_mgmt`)                                    | Teams, SLAs, portal and ratings exist only there.                                                          |
| Work at the customer's site               | field service order (`fieldservice`)                                 | Locations, workers, routes, signatures and recurring visits exist only there.                              |
| Work at our desk (consulting, projects)   | project task (Community `project`)                                   | Community already bills it from timesheets and shows profitability.                                        |
| Time spent on any of the three            | timesheet line (Community `hr_timesheet`)                            | Tickets (`helpdesk_mgmt_timesheet`), orders (`fieldservice_timesheet`) and tasks all write analytic lines. |
| A meeting or appointment a customer books | booking (`resource_booking`, this repo's `website_resource_booking`) | Self-service slots, questions, policies and pre-payment are built.                                         |

A ticket may create an order (`helpdesk_mgmt_fieldservice`) or be linked to a project
(`helpdesk_mgmt_project`); an order may be linked to a task (`fieldservice_project`). No
work item is kept twice.

### 5.2 Overlap: field service and resource booking both manage calendars

Both decide when a person is busy. We checked the code of both:

- `resource_booking` (19.0) treats as busy every calendar event in which a **user**
  resource's contact is an attendee, as well as other bookings of the same resource;
- `fieldservice_calendar` (19.0) creates one calendar event per scheduled order with the
  assigned worker's contact as an attendee, and keeps it in step when the order moves.

So with both installed, a technician who is an Odoo user and part of a booking type's
resources cannot be booked online during a scheduled job. A worker who is not a user
(for example a subcontractor without an account) is not blocked _(inferred: the busy
check only looks up user resources)_.

**Recommendation (our design).** Field service orders are the source of truth for **work
at a site**; bookings are for **meetings and appointments** (sales demos, consultations,
visits to our office). Calendar events are the shared signal of busy time: install
`fieldservice_calendar` whenever both are present (R9), and make technicians users if
they also take bookings. When a customer must be able to book a **site visit** online,
the booking should create a field service order, not stand alone: V11
(`resource_booking_fieldservice`, our design). Do not build a second scheduling engine
for jobs.

### 5.3 What this repository already has, and what remains

| Built here                                                                                                                                       | Meets services how                                                                                                  | What remains                                                                                                                                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `resource_booking_policy`, `resource_booking_question`, `resource_booking_crm_lead`, `website_resource_booking`, `website_sale_resource_booking` | Online booking of meetings and paid sessions (OCA survey W4).                                                       | Booking that creates a site job: V11. Busy time from jobs already works through `fieldservice_calendar` (§5.2).                                                                                                                    |
| `mail_gateway_whatsapp_document`, `mail_gateway_whatsapp_crm`                                                                                    | WhatsApp button on contacts, leads, quotations and invoices; a gateway can route new conversations to a sales team. | Tickets: V1 (`mail_gateway_whatsapp_helpdesk`) on the same pattern. A gateway must route a new conversation to **either** sales **or** support, never both (V1's main risk).                                                       |
| `contract_payment_token`, `contract_revenue_report`, `website_sale_contract` (on OCA `contract`)                                                 | Recurring service agreements and their invoicing.                                                                   | Recurring **visits** come from `fieldservice_recurring`/`fieldservice_sale_recurring`, not from contracts; tying a contract line to a visit schedule is not ranked (L). Prepaid support hours are sold as a sale order line (H13). |
| `sale_rental`, `rental_base`, `rental_pricelist`                                                                                                 | Renting equipment.                                                                                                  | No overlap with services found.                                                                                                                                                                                                    |
| `voip_oca_call_log`, `voip_oca_crm`                                                                                                              | Calls linked to records.                                                                                            | A ticket is a record with a chatter, so calls can already be linked to it _(inferred from its description: "any document with a chatter")_.                                                                                        |

## 6. Recommended pinned sets

Two **new** profiles (our design), because a consultancy does not need stock and a
repair company may not need a support desk. They are designed to combine with each other
and with the existing `sales` and `crm-marketing` profiles. The pin is the newest 19.0
release on PyPI on 2026-12-31. Modules marked † fill a common need but do not replace an
Enterprise feature (our judgement).

### 6.1 `services` (22 modules): helpdesk, timesheets and planning, no Inventory

| Module                                | Pin (PyPI)    | Replaces   |
| ------------------------------------- | ------------- | ---------- |
| `helpdesk_mgmt`                       | 19.0.1.5.2    | H1, H2, H8 |
| `helpdesk_type`                       | 19.0.1.1.0.4  | H1         |
| `helpdesk_ticket_partner_response`    | 19.0.1.5.2.2  | H2         |
| `helpdesk_mgmt_sla`                   | 19.0.1.1.0    | H7         |
| `helpdesk_mgmt_rating`                | 19.0.1.1.0.2  | H9         |
| `helpdesk_mgmt_merge`                 | 19.0.1.0.0.2  | H11        |
| `helpdesk_ticket_related` †           | 19.0.1.0.0.5  | H11        |
| `helpdesk_mgmt_crm`                   | 19.0.1.0.0.2  | H12        |
| `helpdesk_mgmt_timesheet`             | 19.0.1.0.0.5  | H13        |
| `helpdesk_mgmt_timesheet_sale`        | 19.0.1.0.0.3  | H13        |
| `helpdesk_mgmt_project`               | 19.0.1.0.0.10 | H13        |
| `helpdesk_mgmt_sale`                  | 19.0.1.0.0.6  | H14        |
| `helpdesk_product`                    | 19.0.1.1.0.7  | H14        |
| `hr_timesheet_time_control`           | 19.0.1.0.5    | T1         |
| `hr_timesheet_sheet`                  | 19.0.1.0.2    | T2, T3     |
| `sale_timesheet_line_exclude` †       | 19.0.1.0.1    | T5         |
| `sale_order_update_timesheet_price` † | 19.0.1.0.1    | T5         |
| `hr_timesheet_task_required` †        | 19.0.1.0.0.2  | T10        |
| `project_timeline`                    | 19.0.1.0.1.3  | P6         |
| `project_timeline_hr_timesheet`       | 19.0.1.0.0.2  | P6         |
| `sale_timesheet_timeline`             | 19.0.1.0.0.2  | P6         |
| `hr_holidays_public` †                | 19.0.1.0.5    | P4         |

They bring in `web_timeline`, `web_widget_x2many_2d_matrix` and
`calendar_public_holiday`, and from Community `project`, `hr_timesheet`,
`sale_timesheet`, `hr_holidays`, `crm` and `calendar`. They do **not** install `stock`
or `website` (checked, §8). External Python dependency: `openupgradelib` (from
`calendar_public_holiday`, AGPL-3, already listed for `do-accounting`).

### 6.2 `field-service` (18 modules): jobs at customers' sites

| Module                          | Pin (PyPI)    | Replaces           |
| ------------------------------- | ------------- | ------------------ |
| `fieldservice`                  | 19.0.1.5.1.3  | F1, F9             |
| `fieldservice_sale`             | 19.0.1.0.0.8  | F2, F11            |
| `fieldservice_account`          | 19.0.1.1.0    | F11                |
| `helpdesk_mgmt_fieldservice`    | 19.0.1.0.0.11 | F3, H17            |
| `fieldservice_timeline`         | 19.0.1.1.0.4  | F4                 |
| `fieldservice_calendar`         | 19.0.1.0.0.6  | F4, §5.2           |
| `fieldservice_route`            | 19.0.1.0.0.4  | F4                 |
| `fieldservice_skill`            | 19.0.1.0.0.7  | F4                 |
| `fieldservice_stock`            | 19.0.1.0.0.6  | F7                 |
| `fieldservice_sale_stock`       | 19.0.1.0.0.4  | F7                 |
| `fieldservice_activity`         | 19.0.1.0.1.2  | F8 (checklist)     |
| `fieldservice_stage_validation` | 19.0.1.0.0.2  | F8, F9             |
| `fieldservice_sign`             | 19.0.1.0.0.4  | F9                 |
| `fieldservice_recurring`        | 19.0.1.0.0.16 | F10                |
| `fieldservice_sale_recurring`   | 19.0.1.0.0.7  | F10                |
| `fieldservice_project`          | 19.0.1.0.0.9  | §5.1               |
| `fieldservice_timesheet`        | 19.0.1.0.0.3  | F11, T5            |
| `fieldservice_portal`           | 19.0.1.0.0.5  | F6 (customer side) |

They bring in `base_territory`, `sign_oca`, `web_timeline` and `helpdesk_mgmt`, and from
Community `stock`, `sale_stock`, `hr_skills`, `hr_timesheet`, `calendar` and
`base_geolocalize`. They do not install `website`. No external Python dependency beyond
the image's.

### 6.3 Optional add-ons (catalogue only, in no profile)

| Module                                                                 | Pin (PyPI)               | Feature | Why not in a profile                                                          |
| ---------------------------------------------------------------------- | ------------------------ | ------- | ----------------------------------------------------------------------------- |
| `helpdesk_ticket_close_inactive`                                       | 19.0.1.1.0               | H10     | Alpha.                                                                        |
| `helpdesk_portal_priority`                                             | 19.0.1.0.0.2             | H8      | Lets customers raise their own priority, which changes SLAs; a policy choice. |
| `helpdesk_mgmt_activity`                                               | 19.0.1.0.0.6             | —       | Niche.                                                                        |
| `rma`, `rma_sale`                                                      | 19.0.1.2.2, 19.0.1.1.1.1 | H16     | Needs Inventory; no ticket link until V7.                                     |
| `hr_employee_calendar_planning`                                        | 19.0.1.4.3               | P8      | Breaks Community `hr_holidays` demo data (§8, finding 1).                     |
| `project_forecast_line`                                                | 19.0.1.0.1.1             | P7      | Alpha.                                                                        |
| `sale_timesheet_invoice_link`                                          | 19.0.0.2.1               | T5      | Alpha.                                                                        |
| `hr_timesheet_portal`                                                  | 19.0.1.0.1               | T11     | Alpha; also installs `website`.                                               |
| `crm_timesheet`                                                        | 19.0.1.1.1               | —       | Time on leads; niche.                                                         |
| `fieldservice_google_map` (+ `web_view_google_map`, `base_google_map`) | 19.0.1.0.1.6             | F5      | Needs a Google Maps API key (paid external service).                          |
| `fieldservice_vehicle`                                                 | 19.0.1.0.0.8             | F13     | L usage.                                                                      |
| `fieldservice_equipment_stock`, `fieldservice_repair`                  | 19.0.1.0.2, 19.0.1.0.1   | F12     | L usage; `fieldservice_repair` installs `repair`.                             |

All of these were installed together with both profiles without error (§8, run `opt`).

## 7. Ranked ports and new modules

Ranked by (usage × profiles affected) ÷ size, with WhatsApp first because it is the main
customer channel of Dominican SMBs and the repository already has its base (our
judgement). **S** is up to about 3 person-days, **M** up to about 2 weeks, **L** more.
"Port" means doing or finishing the 19.0 migration of an OCA module, kept in this
repository or pinned to the PR commit as the OCA survey's R15 says (upstreaming
deferred). "New" means a module in this repository. Names are proposals, checked on
2026-12-31 against the OCA module lists of §1–§4 (16.0–19.0 for `helpdesk`,
`field-service` and `rma`) and against PyPI; none exists. Each item can become its own
issue (R13).

| Rank | Item                                                                                                                                                                                                                                                          | Kind        | Size | Depends on                                                              | Why this rank                                                                        | Main risk                                                                                                                                      |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- | ---- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| V1   | `mail_gateway_whatsapp_helpdesk`: a WhatsApp button on tickets; a helpdesk team per WhatsApp gateway; a new conversation creates a ticket or joins the contact's open ticket; replies land on the ticket. User gets: support on WhatsApp.                     | New         | S–M  | `mail_gateway_whatsapp_document`, `helpdesk_mgmt`                       | H4 (H). Copies the proven pattern of `mail_gateway_whatsapp_crm`.                    | A gateway configured for both sales and support would create a lead **and** a ticket. The spec must make the routing exclusive per gateway.    |
| V2   | Port `website_helpdesk_mgmt` (PR #1131): public ticket form on the website, protected by Community's captcha modules. User gets: tickets from visitors without an account.                                                                                    | Port        | S    | —                                                                       | H3 (M). Small, a PR exists.                                                          | Spam; the form must not reveal internal teams.                                                                                                 |
| V3   | Port `helpdesk_mgmt_assign_method` (PR #1040) and `helpdesk_mgmt_assign_method_hr_holidays` (17.0). User gets: new tickets go to the least-loaded member who is not on leave.                                                                                 | Port        | S–M  | —                                                                       | H6 (M). Every team over three people needs it (our judgement).                       | The 17.0 holiday add-on has no 19.0 PR; Community 19.0 time-off API changes may need rework.                                                   |
| V4   | `fieldservice_worksheet`: worksheet templates per order type or category, with typed questions (yes/no, number, text, photo, choice) and required answers that block completion; answers on the order report. User gets: F8.                                  | New         | M    | — (V5 uses it)                                                          | F8 (M). Alternative: port `fieldservice_survey` (14.0) on Community's `survey` (Q3). | Building a form designer is open-ended; keep a fixed set of question types.                                                                    |
| V5   | `fieldservice_worker_day`: a phone-sized screen for technicians: today's orders in route order, directions link, start/stop timer, materials, worksheet (V4), signature, complete. User gets: F6.                                                             | New         | M–L  | V4; `fieldservice_route`, `fieldservice_sign`, `fieldservice_timesheet` | F6 (H) is the biggest field-service gap, but it is worth most once V4 exists.        | Offline work: a technician without signal. Our design must say what happens (Q4).                                                              |
| V6   | Port `helpdesk_mgmt_account` (16.0): link tickets to invoices and credit notes; create a credit note from a ticket. User gets: H15.                                                                                                                           | Port        | S–M  | —                                                                       | H15 (M).                                                                             | Two versions to port (16.0 → 19.0). A credit note in DR is an e-CF (type 34) under `l10n_do_ecf`: it must go through that flow, not around it. |
| V7   | `helpdesk_mgmt_rma`: start an RMA from a ticket, see the ticket's returns and the return's ticket. User gets: H16.                                                                                                                                            | New         | S    | `rma`, `rma_sale`                                                       | H16 (M).                                                                             | Pulls Inventory into helpdesk; it stays an add-on, not in `services`.                                                                          |
| V8   | Port `hr_shift` (PR #38), then `hr_shift_publish` (new): publish a week, email each person their shifts with a portal page, open shifts, swap and drop requests, and a conflict check against leaves, other shifts and calendar events. User gets: P1, P3–P5. | Port + New  | M    | —                                                                       | P1/P5 (M). The port is small; publishing is the part users ask for.                  | `hr_shift` plans employees only; equipment shifts (P2) need a different model (Q5).                                                            |
| V9   | Fix `hr_employee_calendar_planning` so Community `hr_holidays` demo data loads (§8 finding 1), then move it into `services`.                                                                                                                                  | Port (fix)  | S    | —                                                                       | P8 (L) but cheap, and it unblocks a profile module.                                  | The failure may depend on the date the database is created (not confirmed); the fix must be tested on several dates.                           |
| V10  | Port `hr_timesheet_sheet_activity` (18.0): activities reminding employees to submit and reviewers to approve sheets. User gets: T4.                                                                                                                           | Port        | S    | —                                                                       | T4 (M).                                                                              | Activities can flood managers; the spec should cap them per period.                                                                            |
| V11  | `resource_booking_fieldservice`: a booking type that creates a field service order at the customer's location when a customer books a site visit online, and cancels or moves it with the booking. User gets: F14.                                            | New         | M    | `website_resource_booking`, `fieldservice_calendar`                     | F14 (M). §5.2's recommendation.                                                      | Two records for one visit; the booking must stay the customer's view and the order the technician's, kept in step.                             |
| V12  | Port `helpdesk_mgmt_livechat` (18.0): tickets from live chat and chatbot steps. User gets: H5.                                                                                                                                                                | Port        | S    | —                                                                       | H5 (L).                                                                              | Community 19.0 live-chat command API changes.                                                                                                  |
| V13  | Map and itinerary without a paid key: port `fieldservice_geoengine` (PR #1680) or write a Leaflet/OpenStreetMap map view for orders.                                                                                                                          | Port or New | L    | —                                                                       | F5 (M), but L in size and needs PostGIS for the port.                                | PostGIS in the distribution's database image; OpenStreetMap tile usage policy.                                                                 |
| V14  | `hr_timesheet_billable_target`: monthly billable-hours target per employee, progress shown when entering time, and a ranking. User gets: T8.                                                                                                                  | New         | S    | —                                                                       | T8 (L).                                                                              | Rankings of staff can raise labour-law and privacy questions; make it opt-in.                                                                  |

**Not ranked:** coupons from tickets (H16, L), help-centre links (H18), equipment shifts
on their own (P2, see Q5), route optimisation (F5), rounding of billed time (T6, waiting
for OCA's PRs), linking contracts to visit schedules (§5.3). Each can become an issue if
a customer needs it.

**Defects found in existing modules (not part of this survey's scope).** §8 findings 2
and 3 concern modules already in this repository. They need their own bug issues (Q1).

## 8. Install test

**What ran.** On 2026-12-31, in this session's container (the CI image, Odoo 19.0 at
`/opt/odoo`, Python 3.10.12), we started a scratch PostgreSQL 16.2 server (no Postgres
sidecar in the spec role). The addons path was: Community addons; the OCA addons already
installed in the image's site-packages (pinned by this repository's
`test-requirements.txt`); the OCA repositories of sources §3 checked out at their `19.0`
heads; and this repository at `eb9efda`. Where a module was both in site-packages and in
a checkout, the site-packages copy came first. `openupgradelib` 3.13.7 was put on
`PYTHONPATH`. Each run was `odoo server -i <set> --stop-after-init` on a fresh database,
with `--with-demo` unless stated; we then read the log and `ir_module_module`.

| Run               | Modules requested                                                             | Demo | Requested installed | Installed in total | ERROR/CRITICAL (excl. `pg_trgm`) | Notable WARNING                            |
| ----------------- | ----------------------------------------------------------------------------- | ---- | ------------------- | ------------------ | -------------------------------- | ------------------------------------------ |
| `svc`             | first draft of §6.1 (23, with `hr_employee_calendar_planning`)                | yes  | 23/23               | 119                | 0                                | `hr_holidays` demo data failed (finding 1) |
| `svc2`            | §6.1 (22)                                                                     | yes  | 22/22               | 118                | 0                                | none                                       |
| `fsm`             | §6.2 (18)                                                                     | yes  | 18/18               | 121                | 0                                | none                                       |
| `all`             | §6.1 + §6.2 (40)                                                              | yes  | 40/40               | 150                | 0                                | none                                       |
| `svc_nodemo`      | §6.1 + §6.2 (40)                                                              | no   | 40/40               | 148                | 0                                | none                                       |
| `opt`             | §6.1 + §6.2 + §6.3 (53)                                                       | yes  | 53/53               | 178                | 0                                | `hr_holidays` demo data failed (finding 1) |
| `all_repo`        | §6.1 + §6.2 + this repo's booking, WhatsApp, contract and rental modules (53) | yes  | registry failed     | —                  | 4                                | finding 2                                  |
| `all_repo_nodemo` | same 53                                                                       | no   | 53/53               | 195                | 0                                | none                                       |
| `all_repo2`       | same, without `contract_payment_token` and `website_sale_contract` (51)       | yes  | 51/51               | 192                | 0                                | `sale_rental` demo data failed (finding 3) |

"Notable WARNING" leaves out the lines every run has: invalid addons directories (OCA
repositories with no 19.0 module), the `http_interface` default notice and the `pg_trgm`
extension notice of the scratch server. This repository's `checklog-odoo.cfg` ignores
the first; the other two come from the environment.

The repo modules of `all_repo*` were `website_resource_booking`,
`resource_booking_crm_lead`, `resource_booking_policy`, `resource_booking_question`,
`website_sale_resource_booking`, `mail_gateway_whatsapp_document`,
`mail_gateway_whatsapp_crm`, `contract_payment_token`, `contract_revenue_report`,
`website_sale_contract`, `sale_rental`, `rental_base` and `rental_pricelist`.

**Conflicts and findings.**

1. **`hr_employee_calendar_planning` × Community `hr_holidays` demo data.** With both
   installed with demo data, Odoo logs
   `WARNING … odoo.modules.loading: Module hr_holidays demo data failed to install, installed without demo data`
   (a demo time-off falls in a period where the employee is "not supposed to work").
   `hr_holidays` alone and `hr_holidays` + `hr_holidays_public` load their demo data
   (runs `hol_only`, `hol_pub`); `hr_holidays` + `hr_employee_calendar_planning` does
   not (`hol_ecp`). `checklog-odoo.cfg` does not ignore that warning, so any test run
   that installs both would fail. The module is therefore optional (§6.3) and V9 fixes
   it. Whether the failure depends on the creation date (Community's demo leaves are
   dated relative to today) is not confirmed.
2. **`contract_payment_token` (this repository) cannot be installed on a database that
   already holds a customer invoice.** On saving its mail template "Contract: charge
   declined, will retry", Odoo 19 renders the template against an existing invoice;
   `contract.access_url` is then `False` and
   `TypeError: can only concatenate str (not "bool") to str` aborts the install. It
   fails alone with demo data (`cpt_only`), with the repo set (`repo_only`), and on a
   demo-free database after creating one ordinary invoice (`cpt_inv`). It has nothing to
   do with the services modules. It blocks `website_sale_contract` too. A bug issue is
   needed (Q1).
3. **`sale_rental` (this repository) demo data never loads**: its demo file refers to
   `product.product_category_5`, which Community 19.0 does not define. It fails alone
   (`rental_only`) and in every combination; the module itself installs. A bug issue is
   needed (Q1).
4. **No conflict between field service and resource booking**: `fieldservice_calendar`
   and the booking modules install together (runs `all_repo_nodemo`, `all_repo2`). §5.2
   describes how they interact.
5. **Licences**: the OCA closure of §6.1 + §6.2 is 45 modules, all AGPL-3. With §6.3 and
   the repo modules the closure has 86 non-Community modules: 83 AGPL-3 and 3 LGPL-3
   (`sale_timesheet_invoice_link`, `web_calendar_slot_duration`,
   `web_ir_actions_act_multi`). Both licences are on `standards/licences.md`.
6. **What did not run**: no module's own tests; no browser check; the PyPI wheels
   themselves were not installed (the checkouts can be a few commits newer than the pins
   of §6); `fieldservice_geoengine` (needs PostGIS) and anything from open PRs were not
   installed. `fieldservice_google_map` installed, but no map was shown (no API key).

## Behaviour

These requirements are for the implementation session that turns §6 into `distribution/`
and its checks, in the distribution spec's format (`specs/distribution.md` R20–R26), as
the OCA survey's R1–R14 did.

### A. Profiles

- **R1.** Every module of §6.1, §6.2 and §6.3 gets an entry in
  `distribution/modules.toml` with its source (PyPI `odoo-addon-<module>`), a version
  equal to or newer than §6's 19.0 pin, its licence, and a comment naming the feature
  codes it covers (for example `# H13`).
- **R2.** A new profile `distribution/profiles/services.toml` lists exactly the 22
  modules of §6.1, and a new profile `distribution/profiles/field-service.toml` lists
  exactly the 18 modules of §6.2. Neither changes another profile.
- **R3.** A profile lists only modules released for 19.0 on PyPI and not marked Alpha. A
  module whose status here is a PR, "18.0 only" or "older" is never in a profile.
- **R4.** The §6.3 modules are in the catalogue but in no profile, grouped under a
  comment naming the feature code.
- **R5.** Installing `services` alone on a fresh database does not install `stock`,
  `website` or `mrp`. Installing `field-service` alone does not install `website` or
  `mrp`.
- **R6.** `services` declares the external Python dependency `openupgradelib`.

### B. Checks

- **R7.** Installing `services` and `field-service` together on a fresh 19.0 database
  ends with all 40 modules `installed`, and the log has no `ERROR` or `CRITICAL` line,
  and no `WARNING` line, other than those `checklog-odoo.cfg` ignores. This holds with
  and without demo data.
- **R8.** The mutual-exclusion check of the OCA survey (its R9) gains the pair
  `hr_timesheet_begin_end` / `hr_timesheet_time_control_begin_end` (both add begin and
  end hours to the same lines; our design).
- **R9.** If a profile set includes both `fieldservice` and `resource_booking`, it also
  includes `fieldservice_calendar` (§5.2). The check fails, naming the missing module,
  otherwise (our design).
- **R10.** The licence check of the OCA survey (its R12) covers both new profiles. On
  2026-12-31 it prints 45 OCA modules for the two together, all AGPL-3.
- **R11.** The checks of R7–R10 run in CI on every PR that changes `distribution/`, as
  the OCA survey's R14 does.

### C. Follow-up

- **R12.** When an OCA module listed here as a PR or "18.0 only" is released for 19.0
  (notably `website_helpdesk_mgmt`, `helpdesk_mgmt_assign_method`, `hr_shift`,
  `sale_timesheet_rounded`, and the field-service PRs #1746–#1753), the row in this
  survey and, if it closes a gap, the profile are updated in one PR.
- **R13.** Each row V1–V14 of §7 can become one issue. Its title starts with the rank;
  its body gives the kind, size, feature codes, dependencies and, for ports, the OCA PR
  or branch to start from. New modules start with a spec issue.
- **R14.** Findings 2 and 3 of §8 become bug issues against the modules named, separate
  from V1–V14.

## Data

No new models. The feature fills `distribution/modules.toml` and two new files in
`distribution/profiles/` (R1–R6). The checks read those files, the installed addons'
manifests and the Odoo log (R7–R10).

## Acceptance tests

Unless stated, the tests run on the database of R7 (both profiles, with demo data).
Company: fictional "Servicios Ficticios SRL", currency DOP. Customer: "Cliente Ficticio
SRL", email `soporte-cliente@example.com`. Employee and user: "Técnico Ficticio". All
dates are in 2026; all times are in UTC, and every working calendar named below is
Community's 40-hour Monday–Friday calendar (08:00–12:00 and 13:00–17:00) with time zone
UTC. Behaviour tests (5–14) check that the pinned replacement does what §1–§4 say; like
the OCA survey's, they are `TransactionCase` tests in a test-only module (Q2).

1. (R1, R2) Read the two new profiles and the catalogue: the profiles equal §6.1 (22)
   and §6.2 (18) exactly, and each module has a catalogue entry with a PyPI source, a
   19.0 version and a licence.
2. (R3) Adding `project_forecast_line` (Alpha) to `services` makes the check fail with a
   message naming the module and "Alpha"; adding `hr_shift` makes it fail with "not
   released for 19.0".
3. (R5) Fresh database, install `services` only: `stock`, `website` and `mrp` are not
   `installed`; all 22 profile modules are. Fresh database, `field-service` only:
   `website` and `mrp` are not `installed`; all 18 are.
4. (R7) Fresh database, both profiles with demo data: 40 of 40 `installed`, no log line
   outside `checklog-odoo.cfg`'s ignores at WARNING or above. Repeat without demo data:
   same. Add `hr_employee_calendar_planning` with demo data: the check fails and quotes
   the `hr_holidays` demo warning (until V9).
5. (R8) Put `hr_timesheet_begin_end` and `hr_timesheet_time_control_begin_end` in one
   profile: the check fails naming both.
6. (R9) A profile set with `fieldservice` and `resource_booking` but without
   `fieldservice_calendar` fails naming `fieldservice_calendar`.
7. (H2, `helpdesk_mgmt`) Team "Soporte" with an email alias. Process an incoming email
   from `soporte-cliente@example.com` to that alias, subject "Impresora no imprime". One
   ticket titled "Impresora no imprime" exists in team "Soporte", its contact is
   "Cliente Ficticio SRL", and the email is in its chatter.
8. (H7, `helpdesk_mgmt_sla`) Team "Soporte" uses SLAs with the 40-hour calendar. SLA
   "Respuesta 4 h": team "Soporte", 0 days, 4 hours, target stage "In Progress". A
   ticket created on Monday 2026-03-02 at 15:00 gets one SLA line with deadline Tuesday
   2026-03-03 at 10:00, state in progress.
9. (H9, `helpdesk_mgmt_rating`) Stage "Done" has the rating email template. Moving the
   ticket of test 7 to "Done" sends one rating request email to the customer.
10. (H13, `helpdesk_mgmt_timesheet_sale`) Service product "Soporte por hora", 1,500.00
    per hour, invoiced on timesheets. Sale order for "Cliente Ficticio SRL" with 10
    hours, confirmed. The ticket of test 7 is linked to that order line; "Técnico
    Ficticio" logs 2.5 hours on it. The order line's delivered quantity is 2.5, and
    invoicing it gives an untaxed amount of 3,750.00.
11. (F2, F11, `fieldservice_sale`) Product "Instalación de aire" (service, creates one
    field service order per sale order line), 4,000.00. Sale order at location "Oficina
    Cliente Ficticio", confirmed: one field service order is created. Moving it to the
    completed stage sets the line's delivered quantity to 1.
12. (F9, `fieldservice_sign`) The company option that requires a signature before
    completion is on. Completing an order with no signature is refused with an error;
    after a signature is captured with signer "Ana Ficticia", the order completes and
    keeps the signer's name and the signing time.
13. (F10, `fieldservice_recurring`) A recurring order, monthly on day 5, starting
    2026-01-05, with a template: generating orders up to 2026-03-31 gives orders
    scheduled on 2026-01-05, 2026-02-05 and 2026-03-05.
14. (T2, T3, `hr_timesheet_sheet`) Weekly sheets. "Técnico Ficticio" logs 8 hours on
    each of Monday 2026-03-02 to Friday 2026-03-06 on one project, submits the sheet; an
    HR officer approves it. The sheet total is 40.00 hours and its state is approved;
    while approved, the employee cannot change those lines.
15. (§5.2) Booking type with "Técnico Ficticio" (a user) as its only resource, slots of
    1 hour. A field service order assigned to him is scheduled Tuesday 2026-03-03
    09:00–11:00. The booking type offers no slot that overlaps 09:00–11:00 that day, and
    offers 11:00–12:00.

## Integrations

- PyPI JSON API, as in the OCA survey, for R3.
- No other external service. `fieldservice_google_map` (optional) uses Google's Maps
  JavaScript API with a key the customer supplies; it is outside the profiles.

## Out of scope

- Writing any item of §7 (each is its own issue, R13) and fixing the defects of §8
  findings 2–3 (R14).
- Editing `distribution/`, `docs/module-names.md` or any module (the issue forbids it;
  R1–R11 are for a later implementation session).
- Running OCA modules' own tests; browser tests; PostGIS.
- Things already covered by the OCA survey (online booking W4, subscriptions S1, rental
  S2), except where §5 relates them to services.
- Helpdesk knowledge base, forum and eLearning integration (H18); marketing, HR payroll
  and attendance features.

## Open questions

Each question has a default, so work can start without waiting. They are repeated in the
PR's questions file.

- **Q1. Bugs found in this repository's modules.** `contract_payment_token` does not
  install on a database with an existing invoice, and `sale_rental`'s demo data never
  loads (§8 findings 2 and 3). _Default: the maintainer opens two bug issues; this
  survey does not fix them._
- **Q2. Where acceptance tests 7–15 live.** _Default: in the test-only module the OCA
  survey proposed (its Q7), extended to the two new profiles._
- **Q3. Worksheets (V4).** Build our own small worksheet model, or port
  `fieldservice_survey` (14.0) on Community's `survey` app? _Default: our own model,
  because `survey` is designed for respondents outside the company and would make each
  worksheet a survey invitation._
- **Q4. Technician screen offline (V5).** Must the technician's day work without a
  connection? _Default: no; it needs a connection and keeps unsaved input in the page
  until it is sent. Offline sync is a later item._
- **Q5. Equipment shifts (P2).** Do customers need shifts for machines, rooms or
  vehicles, or are bookings (`resource_booking`) enough? _Default: bookings are enough;
  V8 plans employees only._
- **Q6. Profile split.** Two profiles (`services`, `field-service`) or one? _Default:
  two, as §6, so that a consultancy does not install Inventory._
- **Q7. WhatsApp routing (V1).** When one WhatsApp number serves both sales and support,
  which wins for a new conversation? _Default: each gateway is set to exactly one of
  "sales" or "support"; a company that wants both uses two numbers._
