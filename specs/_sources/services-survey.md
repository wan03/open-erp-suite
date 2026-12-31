# Sources: services-survey

Spec: `specs/services-survey.md`. Spec session `0cae0ad3-30ba-4b2e-b3ea-acb7da7a2f8e`,
2026-12-31. Every source below was read on 2026-12-31 (UTC).

Hashes are sha256 of the bytes fetched: for git files, the file at the stated commit;
for Community files, the file in the CI image; for web pages, the HTML as served (web
pages embed dynamic content, so their hashes will not reproduce). Nothing was copied
into the spec verbatim except module names, version numbers, PR numbers, GitHub logins,
one mail template name and two Odoo log lines quoted in §8 of the spec (which an
implementation must match).

**Clean-room notes.** No Odoo Enterprise source, package, instance, trial or screenshot
was opened or searched for. No Enterprise module technical name appears in the spec.
Odoo's documentation was read for what features do; no sentence, UI string or example
was reused, and the spec's examples are our own fictional data. Forbidden material
encountered: none.

## 1. Odoo public pages and documentation (allowed source §1.1)

### 1.1 Editions comparison page

| URL                                  | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                          |
| ------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://www.odoo.com/page/editions> | `db2ea35524f7d2dbe856639706dc2000cf93ecad3b4f23db1ca5e842c628bdd8` | Rows of the "Services" group: Project and Timesheet Community; the Timesheet sub-row (grid, timer, reminders, validation), Helpdesk, Planning and Appointments Enterprise-only; mobile apps Enterprise-only; Sign Enterprise-only; no Field Service row. Parsed from the table's check and cross icons. |

### 1.2 Odoo 19.0 user documentation

Read from the public documentation's source, `https://github.com/odoo/documentation`,
branch `19.0`, commit `2388a413179adbe2b36eebf8f63dd82d44a53a28` (2026-12-29), the same
content as `https://www.odoo.com/documentation/19.0/applications/…` (CC-BY-SA). Sparse
checkout of `content/applications/services/`,
`content/applications/sales/sales/invoicing/` and `content/applications/hr/`; only the
files below were relied on. Developer documentation was not read.

| File (under `content/applications/`)                            | sha256                                                             | What was taken (in our words)                                                                                                                                 |
| --------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `services/helpdesk.rst`                                         | `5c876a8d1c480a8d3883b0df67d1d0ef17f6aaf97b1f367f59f8fe9bcafc6876` | Teams, visibility, automatic assignment (balanced, by tag, skipping time off), merge, conversion to leads (H1, H6, H11, H12).                                 |
| `services/helpdesk/overview/receiving_tickets.rst`              | `a0833bf180c0945838a6511edddf107e82bacdfe037e7506ab45237f754542f8` | Channels: email alias, live chat command, website form, WhatsApp command; priorities (H2–H5).                                                                 |
| `services/helpdesk/overview/sla.rst`                            | `9411678e5a93e4fae37b5230ef88b37b95f5adfbdfc0eb14df2abae7e58864f4` | SLA criteria, target stage, excluded stages, working hours, status and report (H7).                                                                           |
| `services/helpdesk/overview/ratings.rst`                        | `9677f9c202abee8d4bb35d03c655148412c3ae8dc7a1d7c856ae5376073e9c7b` | Ratings requested on a closing stage (H9).                                                                                                                    |
| `services/helpdesk/overview/help_center.rst`                    | `a169f0cb08a05d70b28954c09000bd094e46d2aeb465c3b3217c82fc270f64ad` | Section headings only: knowledge, forum, eLearning links (H18).                                                                                               |
| `services/helpdesk/overview/reports.rst`                        | `bddc434e608712b1b9b890ea992314f9d57fb0e28eec56a3fe263f1ac0557b28` | Section headings only: ticket, SLA and rating reports.                                                                                                        |
| `services/helpdesk/advanced/close_tickets.rst`                  | `69a5a1e945fd48c5ae615714c708b107fbf7dbac82915a6d363ba232b10ca7a8` | Closing by stage, automatic closing after inactivity, closing by the customer (H10).                                                                          |
| `services/helpdesk/advanced/after_sales.rst`                    | `f8b80b0ca8be590381b9eb43389dfff1b3245edffd594e127f300734e1d3fb77` | Refunds, coupons, returns, repairs and field service from a ticket (H15–H17).                                                                                 |
| `services/helpdesk/advanced/track_and_bill.rst`                 | `76e107b17d1e7a50360f67b2602e7673629608648c3f233406590dacdc3601d2` | Section headings only: prepaid and post-paid support billed from tracked time (H13).                                                                          |
| `services/field_service/creating_tasks.rst`                     | `4a42ed90b5d6ff0b7cda62ae63447370e8965c07304dcd699b018951d1197148` | Jobs created by hand, from sales orders and from tickets (F1–F3).                                                                                             |
| `services/field_service/planning_itinerary.rst`                 | `6755bea53d26d9c854136fda47a28b2a8f4ca93af98ee5ad2d0ce23a2dce92d4` | Map of the day's jobs and an itinerary (F5).                                                                                                                  |
| `services/field_service/product_management.rst`                 | `f8791eff92764124754645533a5334381306ea221c9cd465f2807cdc0b21974a` | Products used on jobs, default warehouse per user, invoicing of materials (F7).                                                                               |
| `services/field_service/worksheets.rst`                         | `846cbe5857fc46e8d76309200bdd7ff9682904576b0bac647528d07cd9acb271` | Worksheet templates per job, filled on site, required fields (F8).                                                                                            |
| `services/planning.rst`                                         | `e25c966e705eba2cf5807ccf0581e66cde5bc88813a97ce34572b8de86db4cfb` | Shifts for employees and materials, roles, templates, recurring shifts, open shifts and auto-fill, conflicts, publishing, switching and unassignment (P1–P5). |
| `services/timesheets.rst`                                       | `d50037ccf4bbebd47e8a4e9d4ca811bfe60ba5ee8b82ca37e1393d5fb3c73439` | Grid entry, timer, logging from tasks and tickets, access levels with validation (T1–T3).                                                                     |
| `services/timesheets/billing_rates.rst`                         | `338a6c3cbdafdd2ef9fc0f2048981879fa3913093ac94f22fa05b15d0c0b8e51` | Billable-time targets and leaderboard (T8).                                                                                                                   |
| `services/timesheets/time_off.rst`                              | `56ac041cdf62963b2f0b94e482873be48961ba7d7dabb833533f8c230b8bc13f` | Time off written into timesheets (T9).                                                                                                                        |
| `services/project/project_management/project_profitability.rst` | `cecd2d1cd0d383d698702d305eaabb196196aec71e3c54fee2b90390669e1be8` | Profitability panel: revenues against costs (T7).                                                                                                             |
| `sales/sales/invoicing/time_materials.rst`                      | `cc0b490725330e8f8147d6e08e271b6af8ffd5478447662d7a6ec47bc6534f74` | Not relied on beyond confirming time-and-material invoicing exists (T5).                                                                                      |

## 2. Odoo Community 19.0 source (allowed source §1.3)

The CI image's Odoo (`/opt/odoo`, version 19.0, pip package; not a git checkout, so no
commit hash). LGPL-3.

| File                                                | sha256                                                             | What was taken                                                          |
| --------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| `addons/project/models/res_config_settings.py`      | `71c276b334400c3fe6d42d16fcd5560db97a7a7c427b99f4600176c7373f6e39` | Project settings name no Enterprise module; only `module_hr_timesheet`. |
| `addons/hr_timesheet/models/res_config_settings.py` | `4183f633d49e22b805b72c25430306fecc27e6ffcd69f07eed3503f4e88a5a6f` | Only the time-off toggle (`project_timesheet_holidays`).                |
| `addons/project/models/project_project.py`          | `11f1d29ab02f7acc63ee63632394c63513386d57555629712d1b140391b8b1f2` | Email alias on projects; profitability hooks.                           |
| `addons/sale_timesheet/models/project_project.py`   | `686f17503974e02ca0e8b2e790ac014ba6dd7292b8aeb40d9d0b9d5fd7b652a4` | Profitability items from timesheets and sales (T7).                     |
| `addons/resource/models/resource_resource.py`       | `ecc76d0baf719d8d9503a630945e2d57d53d08581f9cb8243c0e8f3421fb8739` | Resource types user and material (P2).                                  |
| `addons/project/controllers/portal.py`              | `7051d59beddbfc05266841ffbc6f2d37bf923f645a5ed52aba96c8fa333ec778` | Customer portal for projects and tasks.                                 |
| `addons/hr_holidays/data/hr_holidays_demo.xml`      | not hashed                                                         | Demo leaves dated relative to today (spec §8 finding 1).                |
| `addons/sale_stock/models/res_users.py`             | not hashed                                                         | Default warehouse per user (F7).                                        |

Also read, without a hash: the list of 650 addons in `/opt/odoo/addons` (no helpdesk,
field service or planning addon; presence of `project_timesheet_holidays`,
`sale_timesheet_margin`, `repair`, `im_livechat`, `website_livechat`, `hr_skills`,
`google_recaptcha`, `website_cf_turnstile`); every settings view using the
`upgrade_boolean` widget (none for a services app); the `view_mode` of project and
timesheet actions (no Gantt or map); a search for "timer", "validated" and billable-time
targets in `hr_timesheet`, `project` and `sale_timesheet` (none).

## 3. OCA source (allowed source §1.3)

Each repository `https://github.com/OCA/<repo>` was cloned (`--filter=blob:none`), its
`19.0` branch checked out and `18.0` checked out in a worktree. A script read every
`__manifest__.py` (version, `license`, `installable`, `development_status`,
`maintainers`, `depends`, `external_dependencies`) and `git log -1 -- <module>` for last
activity: 1,407 manifests. READMEs (`readme/DESCRIPTION.md`, `USAGE.md`, `CONFIGURE.md`)
were read for the modules the spec describes. Code read to confirm behaviour:
`helpdesk_mgmt` controllers (the ticket form needs a signed-in user; portal close) and
team fields; `helpdesk_mgmt_sla` models (criteria, calendar per team, deadline by
`plan_hours`); `fieldservice` order fields (signature, scheduled dates, workers);
`fieldservice_sign` (company option requiring a signature before completion);
`fieldservice_calendar` (`_prepare_calendar_event`: the worker's contact is an
attendee); `resource_booking` `models/resource_calendar.py`
(`_calendar_event_busy_intervals`: events of a user resource's contact are busy);
`fieldservice_recurring` frequency fields; `hr_timesheet_sheet` line lock
(`_check_state`); `hr_shift` (18.0) models and the absence of any mail code. The same
checkouts were the addons path of the install test (spec §8).

### 3.1 Commits read

| Repository        | `19.0` commit                              | Commit date | `18.0` commit                              |
| ----------------- | ------------------------------------------ | ----------- | ------------------------------------------ |
| account-analytic  | `42a23c21f4260fa5648077e666885640d86f674c` | 2026-12-29  | `51c0848d0c15357597170b77337cc12bfc9bb857` |
| agreement         | `5e9d21eed7cf2a5e9d97b8aeccbfb0588cf4239b` | 2026-12-29  | `7eb84c9d4f9e05464825c5ee71361c133cce91e3` |
| calendar          | `ce7e151a5494f4293b095ebe37729f9b1b3bda94` | 2026-12-06  | `21127d368237bc0589d8b07bf05efaa40e86e38e` |
| contract          | `e42aebe6c163a5329f3d43cd8c23e159683407d7` | 2026-12-26  | `348ca2d7e334c4c6a6adf504a40f3a3be38c5606` |
| crm               | `f3394be8a800b69be443fe8ef0968b4bb0b35676` | 2026-12-28  | `118281bd9c275d2b933ae2f2762eab46abfe60d9` |
| field-service     | `a24a071f83b13836d6a150d39c5ef873fa4099b2` | 2026-12-09  | `a51d15eb0a87e988869fd7278ac9688bd6b878a2` |
| geospatial        | `01b860bdfe18378fc923397a55d87faae4936774` | 2026-12-08  | `5bacf8c7a629d791aeaae3d38f1e363ff370d347` |
| helpdesk          | `8f86e2e38f6be385eda91988886b9ffb423623c4` | 2026-12-26  | `750950d52675ddcc9099b95f21c5d7d48cc0b2a2` |
| hr                | `db17ad11ba8e3446f75b9b63d08d6cf1b1d567fa` | 2026-12-29  | `c9a999e1d185b5cee3a6ac0dbae44d3d177682ec` |
| hr-attendance     | `e2ac93b48064f659f299b926d8051ffe230475f7` | 2026-12-11  | `ee4e92d9f69633b99e87d76c8eec6f0d616dd848` |
| hr-holidays       | `96aa55628e55ee2e161fc1d1f5190890c5cdb251` | 2026-12-29  | `c89b225b8145fc695f5e650d0968d8b31d2ee5fc` |
| knowledge         | `ac36841cddcdbdd75955886a1ab2618e8add62b1` | 2026-12-06  | `26dd4e254a6743ed98d45201b0c8718f01d7e417` |
| mail              | `16e7e80e1f3f7260613f961f54f3c62b0a3b7b41` | 2026-12-25  | `160bca2a5caa0d0cbec29c2d88ec34d0eb66082d` |
| maintenance       | `14a5a6be2273775ee2dcbde33de4d0c9004def4a` | 2026-12-04  | `5d1913f35c4135bd3e2ad7ade77c85e66aeaf229` |
| margin-analysis   | `b4baa1844c9d8710ac236029256f3f303b781ac2` | 2026-12-07  | `f918747c841385ea934f3025dc461b715d953a3c` |
| project           | `952aef703415aab54a655a6253fc24863ae0921e` | 2026-12-18  | `ce52558c835ed918f04e0df5f37bfab2e7606360` |
| project-agile     | `df78fbaf857ba95d0ef43862410791da1ee51c8d` | 2025-09-30  | `5bb1d6acaaec229fa1da64c990724ae232c202ba` |
| project-reporting | `3466c1f46c57dafb67f1c215938035a13c36c97b` | 2025-09-30  | `f2c221fdb2a92b6b50135803306437af5acf237a` |
| repair            | `7449852e19ef6e328aaa2a82c74c208960e0e19a` | 2026-12-17  | `4b9f3a53c8331dbd5a871d6866f985607d4bdbfe` |
| resource          | `53b0a602f7ca725d41eca597c542eb4e824f065e` | 2025-09-30  | `3220b346b5964b34cb41b81efc1f29eaac5c9428` |
| rma               | `1de57e9b9b9f54fb43068de88a3420eb29a07d68` | 2026-12-17  | `634d44658339c1c81dca0d68ba2d4ba1a9c047fb` |
| route-planning    | `9041f80fd3a0d682ce7edea596149fb8ea1aa13c` | 2026-05-04  | `c290068bd1a605265942a5767977a47ca67bb106` |
| sale-workflow     | `07afd3da44d24116ae10af68fedac14fcfc451b0` | 2026-12-29  | `f94d0761607f4bb415a2e0e2bd92b4d416c216e6` |
| server-ux         | `441550130ceac93e1f29ccf5e3919ae185b174e4` | 2026-12-26  | `2c17d7174236547a7ebed2b5eb43d4d26f1a996f` |
| shift-planning    | `b88345005ada8fe3bf6c04c4a437c512de287424` | 2025-09-30  | `6c445852cf057e55a725bdaf9bdbddb1be751dfe` |
| sign              | `924cb2052b81aa1c1832c54aedb1a51c425d8616` | 2026-12-26  | `e61556dbdfdac3170df6752cb5007a60bf31283f` |
| social            | `6b83090dbeced91c7ec804c582363daee0bdd429` | 2026-12-05  | `67c2c3e20a2219c3d8892338137b44db7306eb8f` |
| survey            | `781a4a8a49cd751829b895af7ca809ab1eaf8a2f` | 2026-11-18  | `08dda40e0b2c56e515a5bda6fbe486b25744feff` |
| tier-validation   | `197f80cd6b2c7b6dfc5e90436f4993333a3a21d0` | 2026-12-26  | no 18.0 branch                             |
| timesheet         | `24ded29877facc95bb5f8964c396eb83971d2310` | 2026-12-16  | `f577eb46d65955c29b04550e370705d4dd7886f8` |
| vertical-isp      | `d0fb45b7ec4d6589a0ac307c1939587bb46c411a` | 2025-09-30  | `151ce9d4e16162d2d9b46b73a79c7ba4e648a0e9` |
| web               | `76e8b597f85396f3d0cf83b46040ed7f5ae5cb04` | 2026-12-24  | `623fd5ea0a689eddef92721582d419ae9ffbfc05` |
| website           | `49a72532a264ee9e32278394012e4691508e2ab1` | 2026-12-16  | `f1b079d8b5cc1435f1abfbfeca6cf3dd3e188d3e` |

`project-agile`, `project-reporting`, `resource`, `route-planning`, `shift-planning` and
`vertical-isp` have no installable module on 19.0.

### 3.2 Older branches read (module lists and READMEs only)

| Repository    | Branch | Commit                                     | Why                                                                           |
| ------------- | ------ | ------------------------------------------ | ----------------------------------------------------------------------------- |
| helpdesk      | 16.0   | `35603c149ee9b8ac3db0e50592b0b94932788fbd` | `helpdesk_mgmt_account`, `helpdesk_mgmt_stock`; no RMA link.                  |
| helpdesk      | 17.0   | `af82767c48765147432b5537bc958d706d47cdcd` | `helpdesk_mgmt_assign_method`, `…_hr_holidays`, `helpdesk_mgmt_team_partner`. |
| rma           | 16.0   | `1536347d7d023aa2e1b37a93ab1e2e9f178e8323` | No helpdesk link.                                                             |
| rma           | 17.0   | `e657acab48f0084dc499c27d46ca0a7c47a33445` | No helpdesk link.                                                             |
| field-service | 12.0   | `f19304cb3d893f19ff1df5d0df68b00aa625a1a5` | Search for worksheet, mobile and signature modules.                           |
| field-service | 13.0   | `c2d7f63f28415791dc7a5b3c28049613d6606577` | Same.                                                                         |
| field-service | 14.0   | `883772efbf0b750278c8a40a7a9efa8809aa93d9` | `fieldservice_survey` (newest release 14.0).                                  |
| field-service | 15.0   | `a6191ba5f8033dd68a208387012ee7e635ad7314` | Same search.                                                                  |
| field-service | 16.0   | `3db48f6822a299d9517ae54eb6b82f6d01e5804c` | Same search (`fieldservice_digitized_signature`).                             |
| field-service | 17.0   | `849e6caf58d237a39da24fbbdb694fd55c8e6bd7` | Same search.                                                                  |

## 4. PyPI (OCA's published packages)

`https://pypi.org/pypi/odoo-addon-<module>/json` for every module of spec §6 and their
OCA dependencies. What was taken: the newest 19.0 release with files and its upload date
(the pins of spec §6). Dynamic JSON, no hash.

| Module                              | Newest 19.0 release | Uploaded   |
| ----------------------------------- | ------------------- | ---------- |
| `base_google_map`                   | 19.0.1.0.0.5        | 2026-08-12 |
| `base_territory`                    | 19.0.1.0.0.9        | 2026-11-12 |
| `crm_timesheet`                     | 19.0.1.1.1          | 2026-11-10 |
| `fieldservice`                      | 19.0.1.5.1.3        | 2026-12-10 |
| `fieldservice_account`              | 19.0.1.1.0          | 2026-12-08 |
| `fieldservice_activity`             | 19.0.1.0.1.2        | 2026-11-12 |
| `fieldservice_availability`         | 19.0.1.0.0.4        | 2026-07-30 |
| `fieldservice_calendar`             | 19.0.1.0.0.6        | 2026-07-30 |
| `fieldservice_equipment_stock`      | 19.0.1.0.2          | 2026-11-25 |
| `fieldservice_google_map`           | 19.0.1.0.1.6        | 2026-10-09 |
| `fieldservice_portal`               | 19.0.1.0.0.5        | 2026-09-24 |
| `fieldservice_project`              | 19.0.1.0.0.9        | 2026-11-12 |
| `fieldservice_recurring`            | 19.0.1.0.0.16       | 2026-10-02 |
| `fieldservice_repair`               | 19.0.1.0.1          | 2026-11-25 |
| `fieldservice_route`                | 19.0.1.0.0.4        | 2026-07-30 |
| `fieldservice_sale`                 | 19.0.1.0.0.8        | 2026-09-24 |
| `fieldservice_sale_recurring`       | 19.0.1.0.0.7        | 2026-09-24 |
| `fieldservice_sale_stock`           | 19.0.1.0.0.4        | 2026-10-09 |
| `fieldservice_sign`                 | 19.0.1.0.0.4        | 2026-08-19 |
| `fieldservice_skill`                | 19.0.1.0.0.7        | 2026-07-30 |
| `fieldservice_stage_validation`     | 19.0.1.0.0.2        | 2026-08-12 |
| `fieldservice_stock`                | 19.0.1.0.0.6        | 2026-07-30 |
| `fieldservice_timeline`             | 19.0.1.1.0.4        | 2026-09-24 |
| `fieldservice_timesheet`            | 19.0.1.0.0.3        | 2026-07-07 |
| `fieldservice_vehicle`              | 19.0.1.0.0.8        | 2026-07-30 |
| `helpdesk_mgmt`                     | 19.0.1.5.2          | 2026-12-09 |
| `helpdesk_mgmt_activity`            | 19.0.1.0.0.6        | 2026-07-29 |
| `helpdesk_mgmt_crm`                 | 19.0.1.0.0.2        | 2026-09-03 |
| `helpdesk_mgmt_fieldservice`        | 19.0.1.0.0.11       | 2026-11-16 |
| `helpdesk_mgmt_merge`               | 19.0.1.0.0.2        | 2026-10-19 |
| `helpdesk_mgmt_project`             | 19.0.1.0.0.10       | 2026-12-13 |
| `helpdesk_mgmt_rating`              | 19.0.1.1.0.2        | 2026-12-05 |
| `helpdesk_mgmt_sale`                | 19.0.1.0.0.6        | 2026-11-12 |
| `helpdesk_mgmt_sale_project`        | 19.0.1.0.0.2        | 2026-10-19 |
| `helpdesk_mgmt_sla`                 | 19.0.1.1.0          | 2026-12-04 |
| `helpdesk_mgmt_timesheet`           | 19.0.1.0.0.5        | 2026-11-16 |
| `helpdesk_mgmt_timesheet_sale`      | 19.0.1.0.0.3        | 2026-11-24 |
| `helpdesk_portal_priority`          | 19.0.1.0.0.2        | 2026-08-24 |
| `helpdesk_product`                  | 19.0.1.1.0.7        | 2026-11-16 |
| `helpdesk_ticket_close_inactive`    | 19.0.1.1.0          | 2026-12-04 |
| `helpdesk_ticket_partner_response`  | 19.0.1.5.2.2        | 2026-12-27 |
| `helpdesk_ticket_related`           | 19.0.1.0.0.5        | 2026-07-29 |
| `helpdesk_type`                     | 19.0.1.1.0.4        | 2026-11-16 |
| `hr_employee_calendar_planning`     | 19.0.1.4.3          | 2026-12-16 |
| `hr_holidays_public`                | 19.0.1.0.5          | 2026-12-04 |
| `hr_timesheet_begin_end`            | 19.0.1.0.0.2        | 2026-05-01 |
| `hr_timesheet_portal`               | 19.0.1.0.1          | 2026-12-07 |
| `hr_timesheet_sheet`                | 19.0.1.0.2          | 2026-11-18 |
| `hr_timesheet_sheet_autodraft`      | 19.0.1.0.0.2        | 2026-12-03 |
| `hr_timesheet_task_required`        | 19.0.1.0.0.2        | 2026-03-27 |
| `hr_timesheet_time_control`         | 19.0.1.0.5          | 2026-12-16 |
| `mail_gateway`                      | 19.0.1.2.3          | 2026-12-18 |
| `mail_gateway_whatsapp`             | 19.0.1.0.2          | 2026-12-18 |
| `project_forecast_line`             | 19.0.1.0.1.1        | 2026-11-12 |
| `project_timeline`                  | 19.0.1.0.1.3        | 2026-11-12 |
| `project_timeline_hr_timesheet`     | 19.0.1.0.0.2        | 2026-05-05 |
| `resource_booking`                  | 19.0.1.0.2          | 2026-11-11 |
| `rma`                               | 19.0.1.2.2          | 2026-12-16 |
| `rma_sale`                          | 19.0.1.1.1.1        | 2026-11-26 |
| `sale_order_update_timesheet_price` | 19.0.1.0.1          | 2026-11-10 |
| `sale_resource_booking`             | 19.0.1.0.0.3        | 2026-11-11 |
| `sale_timesheet_invoice_link`       | 19.0.0.2.1          | 2026-10-06 |
| `sale_timesheet_line_exclude`       | 19.0.1.0.1          | 2026-11-09 |
| `sale_timesheet_timeline`           | 19.0.1.0.0.2        | 2026-06-11 |
| `sign_oca`                          | 19.0.1.1.0.2        | 2026-12-27 |
| `web_timeline`                      | 19.0.1.0.1.2        | 2026-11-12 |
| `web_view_google_map`               | 19.0.1.0.2.1        | 2026-08-04 |
| `web_widget_x2many_2d_matrix`       | 19.0.1.0.0.2        | 2026-09-03 |

Name checks for §7 proposals: `odoo-addon-<name>` returned 404 on PyPI for
`mail_gateway_whatsapp_helpdesk`, `helpdesk_mgmt_rma`, `fieldservice_worksheet`,
`hr_shift_publish`, `resource_booking_fieldservice`, `hr_timesheet_billable_target` and
`fieldservice_worker_day`; none of them is in any OCA manifest scanned.
`helpdesk_mgmt_account` exists (16.0 releases only), which is how V6 was found.

## 5. GitHub public APIs (OCA repositories and pull requests)

- `https://api.github.com/orgs/OCA/repos?per_page=100&page=1..4`, unauthenticated: the
  list of 278 OCA repositories, used to choose which to clone.
- `https://api.github.com/search/issues?q=repo:OCA/<repo>+is:pr+is:open+base:19.0&per_page=100&page=<n>`,
  unauthenticated, for 26 repositories (27 response files; two repositories were
  re-queried after the rate limit). What was taken: PR number, title, `mod:` labels and
  last update for every "PR #n" in the spec. sha256 of the concatenated JSON responses:
  `d841e241203fe8ce519b1550bf22501b0951e8ea9834e59bf77d1e7d3f4872ea` (dynamic, will not
  reproduce). Each PR can be opened at `https://github.com/OCA/<repo>/pull/<n>`.

## 6. This repository (read, not changed)

`specs/oca-replacements.md` and its sources (method and conventions);
`distribution/modules.toml` and `distribution/profiles/*.toml` (existing profiles);
`checklog-odoo.cfg` (which warnings CI ignores); `test-requirements.txt`; manifests and
`readme/DESCRIPTION.md` of the booking, WhatsApp, contract, rental and VoIP modules;
`contract_payment_token/data/mail_templates.xml` and `sale_rental/demo/rental_demo.xml`
(spec §8 findings 2 and 3); `standards/naming.md`. Commit `eb9efda`.

## 7. Tools used for the install test (not dependencies of anything)

Installed in scratch directories outside the repository:

| Tool                                                | Version and file                                                                                                                                              | Source | Licence                              | Use                                                                             |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ------------------------------------ | ------------------------------------------------------------------------------- |
| `pgserver` wheel (bundles PostgreSQL 16.2 binaries) | 0.1.4, `pgserver-0.1.4-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`, sha256 `cb0e711e257dbfa2681d78c0bd789dd81753bc28c207889dcefa8f80706f3fed` | PyPI   | Apache-2.0 wheel; PostgreSQL licence | Only `initdb`, `pg_ctl` and `postgres`, for a scratch server on 127.0.0.1:5433. |
| `openupgradelib`                                    | 3.13.7, `openupgradelib-3.13.7-py2.py3-none-any.whl`, sha256 `86910f551cf949f062863eb1de3bf1582af77cd2b2bcc3031e1ee523c442e35c`                               | PyPI   | AGPL-3                               | External dependency of `calendar_public_holiday`.                               |
| `pre-commit`                                        | as installed in the image                                                                                                                                     | PyPI   | MIT                                  | Running the repository's hooks on the two spec files.                           |

## 8. General knowledge (allowed source §1.6)

The usage marks (H/M/L), the split between rostering and allocation (spec §3), the "one
record per kind of work" rule (§5.1), the profile split and the ranking (§7) are our own
judgement for small and medium Dominican service businesses. No external source was used
for them.
