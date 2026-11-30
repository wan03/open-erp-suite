---
module: automation_oca_mass_mailing
status: ready
spec_session: 4d9da605-f5b2-48be-9caa-40fcaae3296f
date: 2026-11-30
---

# SMS steps, mailing statistics and CRM figures for OCA automations (automation_oca_mass_mailing)

## Purpose

Marketing and sales teams want multi-step follow-ups over leads and contacts: an email,
an SMS a day later, a different action for people who clicked, and figures showing what
was delivered, opened, clicked and replied, and which leads were won. On #3 the
maintainer chose **option (b)**: we do not build our own journey engine. We use OCA's
`automation_oca` (OCA/automation, AGPL-3) as the engine, help finish its 19.0 migration
upstream, and add one thin module of our own.

This spec has two parts:

- **Part 1, the migration.** This is our work on `automation_oca` for 19.0: which open
  pull request to build on, what breaks between 18.0 and 19.0, and what remains before
  it can merge. We will propose it to OCA. No code from it lives in this repository.
- **Part 2, `automation_oca_mass_mailing`.** This is our module on top. It does four
  things and nothing else:
  1. adds SMS steps, sent through Community's `sms` and `mass_mailing_sms`;
  2. records every automation email and SMS as a Community `mailing.trace`, under a UTM
     campaign, so Email Marketing, SMS Marketing and UTM reporting include them;
  3. shows CRM conversion figures for each automation;
  4. gives every automation email Community's unsubscribe header and opt-out link (R44);
  5. puts automation emails on Community's outgoing mail queue, in batches that survive
     a cut-off without duplicates (section G, R47 to R56).

Users are the people who already use `automation_oca`: its managers build automations,
and its users read them. Email Marketing users read the statistics, and CRM users read
the lead figures.

### Revision note

This file replaces the `marketing_journey` spec merged in #7. That spec followed option
(a), a standalone LGPL-3 engine. Its engine requirements are dropped: `automation_oca`
provides that engine. The section "Provided by automation_oca" lists what we rely on and
do not re-specify. The spec was renamed to match the new module
(`specs/automation_oca_mass_mailing.md`). No Odoo documentation page was used for this
revision; see the sources file.

**Revision of 2026-11-30 (issue #28).** Spec session
`36c5cd8f-d866-42c3-acae-4efef59b9e6b` revised the spec written on 2026-11-26 by spec
session `177efea8-4dd3-4e2c-a294-224c2976ed3c`. It records the maintainer's decisions of
2026-11-28 and 2026-11-29, and the results of the maintainer's own check of the
implementation (PR #23: Mailpit, replies through the real mail gateway):

- replies and lead creation depend on the email's Reply-To (R33, R33a; tests 6, 18);
- single-record emails are sent at once, which changes the expected figures (R30; tests
  4, 14, 15). Reversed by #34 (next note);
- archived documents are not enrolled (R45; test 19);
- phone numbers are normalised with `phonenumbers` 8.12.57 (2.1, R20; test 11);
- every email carries a one-click unsubscribe header and an opt-out link (R44; test 25);
- the CRM figures are fast and follow company rules (R42, R46; tests 26, 27).

Earlier requirement numbers are unchanged. New requirements are numbered after R43 (R33a
sits next to R33).

**Revision of 2026-11-30 (issue #34).** Spec session
`4d9da605-f5b2-48be-9caa-40fcaae3296f` revised the spec after the maintainer measured
the implementation at volume (PR #23): 2,000 participants in one run of the step job
took about 64 minutes, and a run killed with `kill -9` and run again delivered 2,000
emails plus one duplicate. The issue reverses the #28 decision recorded in R30: email
steps no longer send at once, they queue. This revision:

- rewrites R30 (emails are queued, the trace is `outgoing` until the mail queue sends
  it);
- adds section G, R47 to R56: queued sending, no commit inside a step, a failed step
  leaves nothing behind, batches with a commit after each, a time budget per run, one
  runner per participant step, throughput, and documentation;
- changes the meaning of "run the steps" in the acceptance tests (the mail queue is now
  processed as part of it), revises tests 4, 9, 14 and 15, and adds tests 28 to 33 and
  four integration tests I1 to I4 that run a real server.

The revision of 2026-11-30 for #28 was written by spec session
`36c5cd8f-d866-42c3-acae-4efef59b9e6b`.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
**"Provided by automation_oca"** marks behaviour that `automation_oca` already has and
that our module must not re-implement.

### Terms used in this spec

| Term                     | Meaning                                                                                                                                                                                                                |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Automation               | One `automation.configuration` of `automation_oca`: a target model, a filter and a tree of steps.                                                                                                                      |
| Step                     | One `automation.configuration.step`: its kind (`step_type`), its trigger, its delay and its content.                                                                                                                   |
| Participant              | One `automation.record`: a document of the target model that has entered an automation. A _test participant_ has `is_test` set.                                                                                        |
| Participant step         | One `automation.record.step`: one step for one participant. Its state is `scheduled`, `done`, `expired`, `rejected`, `error` or `cancel` (provided by automation_oca).                                                 |
| Waiting participant step | A participant step in state `scheduled` with no `scheduled_date`. It waits for an event (provided by automation_oca).                                                                                                  |
| Step mailing             | The `mailing.mailing` record our module attaches to each email or SMS step. It holds the step's traces, UTM source and statistics. Community never sends it.                                                           |
| Trace                    | Community's `mailing.trace`: one record per email or SMS sent. It holds status, sent, open, click and reply times, and failure type.                                                                                   |
| Automation campaign      | The `utm.campaign` our module attaches to each automation.                                                                                                                                                             |
| Event trigger            | A trigger whose participant step waits for an event: `mail_open`, `mail_reply`, `mail_click`, `mail_bounce`, `activity_done`, `activity_cancel` (provided by automation_oca); `sms_click`, `sms_bounce` (this module). |
| Step job                 | automation_oca's scheduled action `automation_oca.cron_step_execute` ("execute scheduled activities"), which calls `automation.record.step._cron_automation_steps()`. It runs hourly and on cron triggers.             |
| Mail queue job           | Community's scheduled action `mail.ir_cron_mail_scheduler_action`, which calls `mail.mail.process_email_queue()`. It runs hourly and on cron triggers, and hands `outgoing` emails to the mail server.                 |
| Batch                    | A group of due participant steps that the step job runs and commits together (R51).                                                                                                                                    |

---

## Part 1: `automation_oca` on 19.0 (the migration, for OCA)

### 1.1 State of the upstream work on 2026-11-26

OCA/automation has `automation_oca` on 16.0, 17.0 and 18.0. Its 19.0 branch holds only
the initial commit (`0d4629b`). Two migration pull requests are open:

| PR  | Head                 | Opened by                           | State on 2026-11-26                                                                                                                                                                                                                                                                                                                                     |
| --- | -------------------- | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| #54 | `052d252` (BogatovT) | Timofey Bogatov, 2026-07-08         | Open. Approved by three reviewers. CI green. Two requests are still unanswered: re-enable `TestAutomationDate` without `odoo-test-helper` (review of 2026-09-04), and apply the #57 fix (comment of 2026-11-02). The PR skips that test class.                                                                                                          |
| #58 | `050bdd1` (dixmit)   | Luis Rodriguez (Dixmit), 2026-11-12 | Open. Says it supersedes #54 and addresses its review. Same `[MIG]` commit message and author as #54, with the date test re-enabled and the #57 code fix applied. CI tests and pre-commit green. **The CLA check fails**: the bot lists the commit author emails of the `[MIG]` commit and of four 2024 commits in the module's history. No review yet. |

Dixmit is the module's author (manifest `author`). #57, merged into 18.0 on 2026-11-02,
fixed the "Sent" indicator of a bounced email step.

### 1.2 Which PR to build on

We build on **#58** (head `050bdd1dbf24dd07ba8b0382182dd88e3ad8e210`). It contains all
of #54, plus the two changes #54's reviewers asked for. It also comes from the module's
author. Its CI is green apart from the CLA check, which is a paperwork issue, not a code
issue. #54 needs the same two changes, and its author has not answered the review of
2026-09-04.

We do not open a third migration PR while #58 is open and active (our design; OCA
etiquette). Our remaining work (section 1.4) goes to the maintainer to propose as review
comments or as a pull request against #58's branch.

### 1.3 What breaks between 18.0 and 19.0

Each row is a change in Odoo 19.0 that affects the 18.0 module, and the fix that #58
applies. All of them are already in #58. "Fails" means the 18.0 code errors on 19.0
(install, run time or tests). "Deprecated" means 19.0 still accepts it with a warning,
and the OCA 19.0 template's lint or the migration guide asks for the new form. The last
column says what catches a regression.

| #   | Area                               | 18.0 code                                                                                                                | On 19.0                                                                                                            | Fix in #58                                                                                                                                                                                                                                                  | Caught by                                    |
| --- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| B1  | Security groups                    | Groups use `category_id` = `base.module_category_automation`.                                                            | Fails: that XML id no longer exists in 19.0 `base`; groups now hang from a privilege.                              | New `res.groups.privilege` "Automation" in `base.module_category_marketing`; groups set `privilege_id`. Visible change: the automation groups now appear under Marketing in the user form.                                                                  | Install                                      |
| B2  | Core field renames                 | `groups_id` on users and menus; `users` on groups.                                                                       | Fails: unknown field.                                                                                              | `group_ids`, `user_ids`.                                                                                                                                                                                                                                    | Install, `test_automation_security`          |
| B3  | Enrolment query                    | `BaseModel._where_calc(domain)`.                                                                                         | Fails: method removed.                                                                                             | `_search(domain, bypass_access=True)`.                                                                                                                                                                                                                      | `test_automation_base`                       |
| B4  | Raw SQL on queries                 | `query.select()` returned `(str, params)`; `query.group_by` was a string.                                                | Fails: `select()` returns an `SQL` object; the attribute is `groupby`.                                             | Executes the `SQL` object; `query.groupby = SQL.identifier(...)`.                                                                                                                                                                                           | `test_automation_base` (deduplication field) |
| B5  | `_search` override on participants | Signature without the new keyword-only arguments.                                                                        | Fails: core passes `active_test` and `bypass_access`, which the override rejects.                                  | Accepts and forwards `**kwargs`.                                                                                                                                                                                                                            | `test_automation_security`                   |
| B6  | Email composer                     | Passes `record_name` to `mail.compose.message`.                                                                          | Fails: field removed.                                                                                              | Value dropped.                                                                                                                                                                                                                                              | `test_automation_mail`                       |
| B7  | Test detection                     | `threading.current_thread().testing`.                                                                                    | Fails in tests: no longer set, so the composer commits inside a test.                                              | `not odoo.modules.module.current_test`, as core `mail` does.                                                                                                                                                                                                | `test_automation_mail`                       |
| B8  | Fake models in tests               | `odoo_test_helper.FakeModelLoader`.                                                                                      | Fails in tests: the helper does not work with the 19.0 registry.                                                   | Native registry API, as the OCA 19.0 migration guide shows (`add_to_registry`, `_setup_models__`, `init_models`, class clean-up).                                                                                                                           | `test_automation_date`                       |
| B9  | Link shortening in tests           | Real link tracker.                                                                                                       | Fails in tests: 19.0 fetches the page title over HTTP when shortening, which tests block.                          | Tests mix in core `MockLinkTracker`.                                                                                                                                                                                                                        | `test_automation_mail`                       |
| B10 | Web client                         | `owl` global; many2one values read as `value[0]`; `withParentId`; static `KanbanRecord.Compiler`; `.o_cp_buttons` xpath. | Fails: each is gone or renamed in 19.0, which breaks the step tree, the "add child" buttons and the upload button. | `@odoo/owl` imports; `value.id`; `isMany2Many`; the custom compiler passed through `rendererProps.Compiler`; `controls` passed to `openRecord`; the upload button injected on `.` of `web.KanbanView.Buttons`; tests skip the inline `o-kanban-button-new`. | hoot tests, except the upload button (R8)    |
| B11 | Field option                       | `auto_join=True`.                                                                                                        | Ignored with a warning (unknown field parameter), so the join bypass is lost.                                      | `bypass_search_access=True`.                                                                                                                                                                                                                                | Install log                                  |
| B12 | Grouped reads                      | `read_group(..., lazy=False)` returning dicts and day labels.                                                            | Deprecated. The replacement `_read_group` returns tuples, and its `:day` group is a timezone-aware `datetime`.     | `_read_group(domain, groupby, aggregates)`; the 15-day step graph buckets by `date` and formats labels at the end.                                                                                                                                          | `test_automation_base` (graph data)          |
| B13 | Domains                            | `odoo.osv.expression.AND`.                                                                                               | Deprecated ("use `odoo.fields.Domain`").                                                                           | `odoo.fields.Domain.AND`.                                                                                                                                                                                                                                   | `test_automation_base`                       |
| B14 | Environment shortcuts              | `self._cr`, `self._uid`, `cr.split_for_in_conditions`.                                                                   | Deprecated.                                                                                                        | `self.env.cr`, `self.env.uid`, `tools.split_every(cr.IN_MAX, ...)`.                                                                                                                                                                                         | `test_automation_security`                   |
| B15 | Archiving in tests                 | `toggle_active()`.                                                                                                       | Deprecated.                                                                                                        | `action_archive()`.                                                                                                                                                                                                                                         | Test set-up                                  |
| B16 | URL helper                         | `werkzeug.urls.url_join`.                                                                                                | Still works through Odoo 19.0's Werkzeug compatibility patch, but core now uses `odoo.tools.urls.urljoin`.         | `odoo.tools.urls.urljoin`. `werkzeug.urls.url_parse` stays, as in core `link_tracker` and `mass_mailing`.                                                                                                                                                   | `test_automation_mail`                       |
| B17 | Translations                       | Module-level `_()`.                                                                                                      | Lint in the 19.0 template (pylint-odoo).                                                                           | `self.env._()`.                                                                                                                                                                                                                                             | pre-commit                                   |

None of these changes touches a model, a field or an XML id that 18.0 data depends on.
The only new XML id is the privilege of B1.

### 1.4 What remains (requirements for the upstream work)

- **R1.** The 19.0 port MUST keep #58's `[MIG] automation_oca: Migration to 19.0` commit
  and its author, and every earlier commit with its own author. Check: `git log` of the
  merged 19.0 branch shows that commit with author Timofey Bogatov, and the 18.0 history
  under it with its original authors.
- **R2.** The 19.0 branch MUST end up with the content of every `automation_oca` commit
  of 18.0 up to `c2d94a9` (2026-11-02). Today
  `git log --cherry-pick --right-only --no-merges pr58...origin/18.0 -- automation_oca`
  lists three commits that #58 lacks:
  - `e3fbe0e` (#57, author Manh Nguyen). Its code line was copied by hand into the
    `[MIG]` commit, but half of its test was not (R3);
  - `294a5be` (Italian translation, by mymage). Without it, `it.po` goes back to an
    older translation of "Filter Domain";
  - `c2d94a9`, the bot's post-merge commit (18.0 version number and README only), which
    19.0 overrides anyway.

  Preferred route: #58's branch is rebuilt with `e3fbe0e` and `294a5be` cherry-picked
  before the `[MIG]` commit, keeping their authors, and the `[MIG]` commit no longer
  carries the hand-copied fix. If #58's author does not rebuild the branch, the two
  commits are forward-ported to 19.0 right after the merge, as their own commits with
  their authors. Check: `git diff origin/18.0 <19.0 head> -- automation_oca/i18n` is
  empty, and R3 holds.

- **R3.** `test_bounce` MUST hold both halves of #57's test: the "Sent" indicator is
  done before the bounce and not done after it. #58 has only the first half. This
  follows from R2.
- **R4.** The full Python test suite MUST run on 19.0 with no skipped test.
  `TestAutomationDate` runs through the native registry API (B8). `odoo-test-helper`
  appears in no requirements file of the 19.0 branch. #58 already meets this; it must
  stay so.
- **R5.** On the final head, OCA CI MUST be green: pre-commit, "test with Odoo", "test
  with OCB" and "Detect unreleased dependencies". The manifest version is `19.0.1.0.0`
  and `depends` stays `["mail", "link_tracker"]`.
- **R6.** No data migration script is added, because none is needed. The fields of the
  module's models on 19.0 MUST be the same set (model, name, type) as on 18.0. Check:
  compare `ir.model.fields` for the `automation.*` models on an 18.0 and a 19.0 install.
- **R7.** An automation exported to JSON on 18.0 MUST import on 19.0 with the same
  steps, parents, triggers, delays, templates and server actions. The export format is
  unchanged in #58. A test MUST import a fixture file produced by 18.0's export of the
  module's demo automation, and compare the step tree.
- **R8.** A JS (hoot) test SHOULD check that the import (upload) button renders in the
  automation list and kanban control panel. #58 moved its xpath (B10), and no test
  covers it.
- **R9.** The CLA check MUST pass before merge. It is not a code change: OCA and the
  authors the bot lists have to sort it out, through the maintainer. Anyone from our
  side who adds a commit MUST have signed OCA's CLA first. Check: the "CLA Signing"
  status on the PR head is green.

### 1.5 Optional follow-up upstream (not part of the migration)

OCA migrations add no features, so the following is a separate `[IMP]` to propose after
the merge. Our module works without it (R23 to R25).

`automation_oca` lists its event triggers in two hard-coded places:
`_get_record_activity_scheduled_date` (which triggers start without a date) and
`_check_to_execute` (which negative triggers are skipped). An extension cannot add a
trigger without overriding both methods. We propose two keys in the `_trigger_types()`
table: one meaning "waits for an event" and one naming a check method for negative
triggers. With them, adding a trigger becomes one table entry.

---

## Part 2: the module `automation_oca_mass_mailing`

### 2.0 Provided by automation_oca (relied on, not re-specified)

Everything below is **provided by automation_oca** on 19.0 (after Part 1). Our module
MUST NOT re-implement it, and our tests do not re-test it, except where a requirement
below changes it:

- automations on any `mail.thread` model, with a filter (editable or saved), an optional
  deduplication field, an optional company, and periodic (every 6 hours) or on-demand
  enrolment; states draft, periodic, on demand and done; start, back to draft, and "mark
  as done". Enrolment searches with Community's default active filter, so archived
  documents are never enrolled (R45);
- the step tree: parent steps and child steps; `step_type` email (`mail`), server action
  (`action`) and activity (`activity`); triggers `start`, `after_step`, `mail_open`,
  `mail_not_open`, `mail_reply`, `mail_not_reply`, `mail_click`, `mail_not_clicked`,
  `mail_bounce`, `activity_done`, `activity_cancel` and `activity_not_done`, with the
  parent-kind check;
- delays in hours or days; negative delays run at once; scheduling on a date field of
  the record; expiry on event triggers; a step filter, optionally combined with the
  parent's;
- participants and participant steps; an execution job every hour, plus cron triggers at
  each scheduled time; reject, expire, error with traceback, cancel and retry; orphan
  handling when the document is deleted;
- email steps sent from a `mail.template` through the mass-mail composer (automation_oca
  sends each one at once; this module queues them instead, R47). The automation adds its
  own open pixel (`/automation_oca/track/...`) and click redirect
  (`/r/<code>/au/<id>/<token>`), detects replies and bounces by Message-ID, and records
  `mail_status` and the open, click and reply times on the participant step;
- the test wizard (test participants send no email), JSON export and import, tags, saved
  filters, the 15-day graph per step, record and click counters, access rules that
  follow the document's own rights, and multi-company rules.

### 2.1 Module facts

- Technical name **`automation_oca_mass_mailing`**. It follows `standards/naming.md`: it
  is named after what it does (it bridges `automation_oca` with Community's
  `mass_mailing*` modules), and OCA names its `automation_oca` extensions
  `automation_oca_<what>`. It is not an Odoo Enterprise app name and contains no "Odoo".
  No OCA module of that name exists (see the sources file).
- Licence **AGPL-3**, as the issue requires (it depends on an AGPL-3 module). Author
  "open-erp-suite contributors". Development status Alpha (our design).
- Dependencies: `automation_oca` (OCA/automation 19.0, AGPL-3), `mass_mailing_sms`
  (brings `mass_mailing`, `sms`, `utm`, `link_tracker`) and `mass_mailing_crm` (brings
  `crm`). All except `automation_oca` are Odoo Community 19.0, LGPL-3. All these
  licences are on `standards/licences.md`.
- It copies no code from `automation_oca`. It extends it through inheritance.
- Python library **`phonenumbers`**, version **8.12.57** (Apache-2.0, on
  `standards/licences.md`). Community's `phone_validation` uses it to normalise numbers.
  Without it, Community keeps numbers as typed: a blocklisted number written another way
  is not matched, and no number is ever "badly formatted" (R20). Odoo 19.0 pins no
  version; 8.12.57 is the one Ubuntu 24.04 ships (`python3-phonenumbers` 8.12.57-4).
  Maintainer's decision (#28):
  - `test-requirements.txt` pins `phonenumbers==8.12.57`, and so will the distribution's
    requirements once `distribution/` exists;
  - the manifest declares it in `external_dependencies`
    (`{"python": ["phonenumbers"]}`), so the module cannot be installed where numbers
    would not be normalised (our design).

### A. Automation campaign and step mailings

- **R10.** Every automation has an automation campaign (required). When an automation is
  created without one, the module creates a new `utm.campaign` whose title is the
  automation's name. Duplicating an automation gives the copy a new campaign, titled
  after the copy (our design).
- **R11.** The campaign can be changed only while none of the automation's step mailings
  has a trace. Otherwise, saving a different campaign raises a user error that says the
  campaign is locked because messages were sent. A permitted change also sets the new
  campaign on every step mailing of the automation (our design).
- **R12.** When an email or SMS step is created, or a step's kind changes to email or
  SMS, the module creates its step mailing (our design). The mailing has:
  - `mailing_type` `mail` for an email step and `sms` for an SMS step;
  - the automation's model as `mailing_model_id`;
  - the automation campaign as `campaign_id`;
  - the step's name as subject and name. Community derives the mailing's UTM source from
    the name;
  - Community's default medium for its type;
  - a recipients filter that matches no record (`[("id", "=", 0)]`), so a manual send
    could reach no one;
  - state Sent (`done`), so that Community's form shows its statistics and the
    mass-mailing queue job never picks it up (R14).

  Server action and activity steps have no step mailing. Step mailings are created as
  superuser, so an automation manager does not need Email Marketing rights.

- **R13.** Changing a step's name updates its step mailing's subject. When a step's kind
  changes, or the step is deleted, its step mailing is deleted if it has no trace.
  Otherwise it is archived and detached from the step, so its traces and statistics stay
  in Community's reports. A new step mailing is then created if the new kind is email or
  SMS (our design).
- **R14.** Community never sends a step mailing (our design):
  - on a step mailing, `action_put_in_queue`, `action_launch`, `action_schedule`,
    `action_test`, `action_retry_failed`, `action_duplicate`, `action_send_mail` and
    `action_send_sms` raise a user error saying the mailing belongs to an automation
    step;
  - its state stays `done`. Community's SMS delivery reports move an SMS mailing to
    `sending` while SMS are being processed, and the queue job processes mailings in
    `in_queue` or `sending`. The module ignores any write that would change a step
    mailing's state, so the queue job never picks it up and never fails on it;
  - `kpi_mail_required` stays false, so no statistics digest email is sent for it.
- **R15.** Step mailings are hidden from the default mailing list, kanban and calendar
  views of Email Marketing and SMS Marketing. A search filter shows them. The step form
  has a button that opens the step mailing's form, with Community's statistics (our
  design).

### B. SMS steps

- **R16.** The module adds the step kind **SMS** (`step_type` `sms`). An SMS step has:
  - an SMS template (`sms.template`), limited to templates of the automation's model;
  - an "add an opt-out link" option, on by default.

  Starting an automation (automation_oca's Start button) raises a user error that names
  every SMS step without a template, and the automation stays in draft (our design).

- **R17.** SMS steps fit the step tree as follows:
  - an SMS step can be a root step (`start`) or a child under `after_step` of any kind
    (provided by automation_oca);
  - under an SMS parent, a child may use `after_step` (provided by automation_oca) or
    one of three new triggers: `sms_click` (a link in the SMS was clicked),
    `sms_not_clicked` (no link was clicked within the delay) and `sms_bounce` (the
    provider reported the number as unreachable);
  - the three new triggers are refused under a parent that is not an SMS step, and the
    email triggers are refused under an SMS parent. automation_oca's parent-kind check
    applies to them unchanged.
- **R18.** `sms_click` and `sms_bounce` allow an expiry. `sms_not_clicked` does not.
  Delays, record-date scheduling and immediate (negative-delay) execution work as for
  any step (provided by automation_oca).
- **R19.** **Running an SMS participant step** (not a test) sends one SMS to the
  participant's document through Community's mass SMS composer. It uses the step's
  template, the step mailing as `mailing_id`, the step's opt-out option, the exclusion
  list (on), and queued sending (not forced). Exactly one trace of type `sms` is
  created, linked to the participant step and to the step mailing. The participant step
  then becomes `done` and its children are created (provided by automation_oca). The
  step runs as superuser on the mailing side, so an automation manager without SMS
  Marketing rights can run it from the participant form.
- **R20.** Community's exclusions apply exactly as for an SMS mailing of the same model:
  - a blocklisted number (`phone.blacklist`) makes the trace `cancel` with failure type
    `sms_blacklist`;
  - a missing number gives `sms_number_missing`;
  - a badly formatted number gives `sms_number_format`.

  In all three cases, the participant step still becomes `done`, as automation_oca does
  for an email that Community cancels. Its `after_step` children are created as usual
  (our design).

  Numbers are compared in Community's normalised form (E.164, through `phone_validation`
  and `phonenumbers`, section 2.1), using the document's country, or the company's
  country when the document has none. So a blocklisted number is blocked whatever way it
  is written: with country United States, `+1 201 555 0103`, `+12015550103` and
  `(201) 555-0103` are all `+12015550103`. A number that `phonenumbers` 8.12.57 cannot
  parse, or finds impossible or invalid for its country (for example `(201) 555-01`, too
  short), is badly formatted. The module adds no normalisation of its own.

- **R21.** Community's "already sent by this mailing" check MUST NOT cancel an
  automation SMS. A retried participant step and a second document with the same number
  both get their SMS (our design; deduplication is automation_oca's job, through its
  deduplication field).
- **R22.** Test participants send no SMS and create no trace. Their SMS participant step
  becomes `done`, and children are created, as automation_oca does for emails.
- **R23.** **`sms_not_clicked`.** This child is scheduled when its parent finishes, at
  the parent's execution time plus the delay. When it comes due, it executes only if the
  parent's trace has no click and its status is not `bounce`, `error` or `cancel`.
  Otherwise it becomes `rejected` (our design: an SMS that never arrived was not "not
  clicked").
- **R24.** **SMS click.** The click comes through Community's SMS short link
  `/r/<code>/s/<sms id>`, which marks the trace clicked. The parent's waiting
  `sms_click` children are activated: scheduled at the click time plus the delay, or by
  record date (automation_oca's activation logic). Its waiting `sms_bounce` children
  become `rejected` (our design). A second click on the same trace changes no
  participant step.
- **R25.** **SMS bounce.** When the trace's status becomes `bounce` (Community sets it
  for bounce-class provider errors), the parent's waiting `sms_bounce` children are
  activated as in R24. Its waiting `sms_click` children become `rejected` (our design).
- **R26.** On the participant form, an SMS participant step shows three indicators,
  taken from its trace: Sent (the trace has a sent time and is not bounced), Clicked and
  Bounced. They use automation_oca's indicator row (`step_actions`).
- **R27.** JSON export and import (provided by automation_oca) carry SMS steps
  completely. The export holds the step's kind, its opt-out option and a reference to
  its SMS template. The template itself (name, model, body with its stored translations)
  goes in the export, as automation_oca does for mail templates. Import recreates a
  missing template and reuses an existing one with the same external id.

### C. Email traces

- **R28.** Every email sent by an email participant step (not a test) creates exactly
  one trace. The trace has:
  - type `mail`;
  - the participant's model and document id;
  - the normalized recipient address;
  - `message_id` equal to the email's Message-ID;
  - the step mailing as `mass_mailing_id` (so its campaign is the automation campaign);
  - a link to the participant step.

  A retry (provided by automation_oca) that sends again creates one more trace.

- **R29.** If Community's composer cancels the email when creating it, the trace is born
  with the same outcome and failure type:
  - a blocklisted address gives `cancel` with `mail_bl`;
  - a missing or invalid address gives `mail_email_missing` or `mail_email_invalid`. The
    trace status follows the email's state: `cancel` when the email is cancelled, and
    `error` when it is in exception. Community picks one or the other from the
    template's auto-delete settings.

  The participant step's own state is still decided by automation_oca.

- **R30.** (Revised for #34.) An email participant step puts its email on Community's
  outgoing queue (R47), so its trace is `outgoing`, with no sent time, when the step job
  returns. When the mail queue job hands the email to the mail server, the trace becomes
  `sent` with `sent_datetime`. If the outgoing mail server refuses it, the trace becomes
  `error` with Community's failure type.

  This replaces the #28 text, which kept automation_oca's immediate sending (Community's
  composer force-sends single-record emails). The maintainer reversed that decision in
  #34 after measuring about 1.9 s per email with immediate sending: at that rate the
  step job cannot finish 2,000 emails within Odoo's default time limit (R52).

- **R31.** **Opens.** When automation_oca records an open (its pixel, a click or a
  reply), the trace becomes `open` with `open_datetime`, the first time only. A replied
  trace stays `reply`.
- **R32.** **Clicks.** When automation_oca's redirect records a click, the trace gets
  `links_click_datetime`. The `link.tracker.click` record carries the trace, the step
  mailing and the automation campaign.
- **R33.** **Replies and bounces.** Community's mail gateway matches traces by
  Message-ID. So a reply makes the trace `reply` with `reply_datetime`, and a bounce
  makes it `bounce` with failure type `mail_bounce`. Both happen in the same message
  processing as automation_oca's own handling. A document created from a reply (for
  example a lead created through a sales team alias) gets the automation campaign, the
  step mailing's source and its medium, through Community's `message_new`.

  Where a reply goes depends on the email's Reply-To, which the module does not change
  (Community's composer decides it):
  - **Reply-To set on the template** (for example to a sales team alias that creates
    leads): the reply reaches that alias, which creates a new document. The trace is
    still matched by Message-ID and becomes `reply`;
  - **no Reply-To on the template**: Community uses the document's own reply address, or
    the catchall. The reply is posted on the participant's own document (its chatter)
    and creates nothing. On an automation over leads, the reply lands on the existing
    lead; on an automation over contacts, it lands on the contact.

  So a new lead is created from a reply only when the template's Reply-To is a sales
  team alias that creates leads (verified by the maintainer through the real gateway,
  #28).

- **R33a.** The module's `readme/USAGE.md` (and so its README) MUST say, in its own
  words, that a reply creates a lead only when the email template's Reply-To is set to a
  sales team's lead-creating alias, and that with the default reply address the reply
  goes to the participant's chatter (a lead's or a contact's) and creates no lead.
- **R34.** **Links.** Before automation_oca adds its click redirect, the module shortens
  the email body's links with the step mailing's UTM values: campaign, medium Email, and
  the step mailing's source. So each `link.tracker` carries them, and the landing URL
  gets `utm_campaign`, `utm_medium` and `utm_source` parameters (Community
  `link_tracker` behaviour). automation_oca's open pixel and click suffix still work.
  Community's own mailing pixel and `/m/<trace>` link suffix MUST NOT be added: the
  email carries exactly one tracking pixel, and each short link has exactly one suffix,
  `/au/<id>/<token>`. Adding both breaks the links. This is why the email keeps
  `mail.mail.mailing_id` empty (our design).
- **R44.** **Unsubscribe** (maintainer's decision, #28). Every email sent by an email
  participant step (not a test) lets its recipient opt out, in two ways, both through
  Community's mass-mailing unsubscribe pages and Community's email blocklist
  (`mail.blacklist`). Community adds these only to emails that have a `mailing_id`,
  which automation emails do not have (R34), so the module adds them itself:
  - **One-click header (RFC 8058).** The email carries `List-Unsubscribe: <URL>` with
    Community's one-click URL for the email's step mailing, document and recipient
    (`/mailing/<step mailing id>/unsubscribe_oneclick` with `document_id`, `email` and
    `hash_token`, as built by the mailing's `_get_unsubscribe_oneclick_url`), and
    `List-Unsubscribe-Post: List-Unsubscribe=One-Click`. The header holds exactly one
    URL, and no `mailto:` (our design). It is built on the recipient's base URL, and RFC
    8058 requires HTTPS, so USAGE.md says that production databases need an `https` base
    URL and DKIM signing by their mail server (RFC 8058, section 4).
  - **Opt-out link in the body.** The body holds a link to Community's unsubscribe
    confirmation page for the same step mailing, document and recipient
    (`/mailing/<step mailing id>/confirm_unsubscribe?...`, as built by the mailing's
    `_get_unsubscribe_url`). If the template's body has Community's placeholder link
    (`/unsubscribe_from_list`), that link is replaced, as Community does for mailings.
    Otherwise the module appends a short paragraph at the end of the body with the link,
    in our own words and translatable, for example "Don't want these emails any more?
    _Opt out here._" (our design).
  - The recipient is the email's first `To` address, normalised, as in Community. The
    step mailing is the one of the email's trace (R28), so links in emails sent before a
    step changed kind (R13) keep working.
  - The opt-out link and the header URL are not shortened, carry no `/au/` suffix and no
    UTM parameters, and opening them records no click and no open. (automation_oca
    shortens every link of the body with no skip list, so the module must keep these
    links out of it.)
  - The email also carries `Precedence: list` and `X-Auto-Response-Suppress: OOF`, as
    Community's mailings do. They stop most out-of-office replies, which would otherwise
    mark the trace `reply` (our design).

  Using either way blocklists the recipient's address, as for a Community mailing on the
  same model: the one-click POST answers HTTP 200 with no confirmation, and the body
  link asks for a confirmation, then blocklists. On automations over `mailing.contact`,
  Community would instead opt the address out of the mailing's contact lists, and a step
  mailing has none; there the module makes the step mailing blocklist the address too
  (our design). A wrong `hash_token` blocklists nothing (Community answers 401). From
  then on, Community's composer cancels the address's emails with `mail_bl` (R29), so
  the participant's next email step sends nothing. Test participants send no email
  (provided by automation_oca), so this does not apply to them.

### D. Mailing and UTM reporting

Definitions, over the traces of an automation's step mailings (archived ones included).
Test participants create no trace, so nothing has to be excluded:

- Email Sent: email traces with a sent time. Opened: status `open` or `reply`. Clicked:
  a click time. Replied: status `reply`. Bounced: status `bounce`.
- SMS Sent: SMS traces with a sent time. Clicked: a click time. Bounced: status
  `bounce`.
- Rates: opened, clicked and replied as a percentage of (Sent − Bounced); bounced as a
  percentage of Sent. Two decimals; a rate with a zero denominator shows 0.00 (our
  design).

- **R35.** The automation form shows these figures for emails and for SMS. Each figure
  opens Community's trace list (with graph and pivot), filtered to the automation's step
  mailings and the matching condition. These buttons are shown only to Email Marketing
  users (`mass_mailing.group_mass_mailing_user`), who are the only ones Community lets
  read traces. Other automation users see the numbers without buttons. Numbers are
  computed as superuser (our design).
- **R36.** The step form shows the same figures for that step alone (its current step
  mailing).
- **R37.** Community's reports include automation messages with no extra work:
  - Email Marketing's trace analysis (`mailing.trace.report`) lists them under the
    automation campaign and the step mailing's name;
  - the UTM campaign's statistics count them;
  - the step mailing's own form shows its delivered, opened, clicked and replied
    figures.
- **R38.** The automation form has a button to the automation campaign's form.

### E. CRM conversion figures

- **R39.** **Attributed leads**, for any target model:
  - Leads: the `crm.lead` records, archived included, whose campaign is the automation
    campaign;
  - Won: those of them whose `won_status` is `won`.

  Each figure opens the matching leads in a list.

- **R40.** **Participant conversions**, shown only when the automation's model is
  `crm.lead`:
  - Enrolled: non-test participants;
  - Converted: enrolled participants whose lead has a `date_conversion` at or after the
    participant's creation time (it became an opportunity after entering the
    automation);
  - Won: enrolled participants whose lead has `won_status` `won` and a `date_closed` at
    or after the participant's creation time;
  - conversion rate and win rate: Converted ÷ Enrolled and Won ÷ Enrolled, as
    percentages with two decimals, 0.00 when Enrolled is 0.

  Archived (lost) leads count in Enrolled. Participants whose lead was deleted count in
  Enrolled only. Each figure opens the matching leads (our design).

- **R41.** The step form of an email or SMS step shows Community's lead count of its
  step mailing (leads whose source is the step mailing's source), with Community's
  button to those leads.
- **R42.** The CRM figures and their buttons are shown only to users who can read leads
  (`sales_team.group_sale_salesman`). The counts of R39 and R40 ignore the user's
  per-salesperson lead rules, so that two salespeople see the same figures, but they
  respect company rules (maintainer's decision, #28). A lead counts only if it has no
  company or its company is one of the user's active companies (`self.env.companies`,
  the same set Community's lead multi-company rule uses). No count reads leads of other
  companies as superuser. For R40, a participant whose lead exists in a company outside
  the active ones is left out of all three figures; a participant whose lead was deleted
  still counts in Enrolled. The lists they open apply the user's own rights (our
  design).
- **R45.** **Archived documents are not enrolled** (provided by automation_oca, verified
  by the maintainer, #28). A document archived and saved before enrolment is not
  enrolled, whether the filter is empty, names the document, or is
  `[("active", "=", True)]`. The module MUST NOT change this. A document archived after
  it was enrolled stays a participant; R40 counts it in Enrolled.
- **R46.** **Performance.** Opening the form of an automation on `crm.lead` with 2,000
  participants computes its CRM figures (R39 and R40) in under 1 second. Today it takes
  12.6 seconds, because the participant figures match each participant to its lead in a
  Python loop over all leads, which grows with the square of the number of participants.
  The figures MUST be computed with a number of SQL queries that does not depend on the
  number of participants (grouped reads or one SQL query per figure, not a
  per-participant lookup), and with the company rule of R42.

### F. Installation

- **R43.** When the module is installed on a database that already has automations, the
  install hook creates the campaign of R10 for each automation, and the step mailing of
  R12 for each email step. Emails sent before installation get no trace (no backfill)
  (our design).

### G. Sending at volume (issue #34)

Background, from Community 19.0 and automation_oca (see the sources file, section 7):

- automation_oca runs each email participant step through a mass-mail composer for one
  document. Community's composer force-sends when it has a single record, and with
  auto-commit on it commits after each email it hands to the mail server. The
  participant step is marked `done` only after the composer returns. A cut-off between
  those two points leaves an email sent and committed, and its step still `scheduled`;
  the next run sends it again. That is the duplicate the maintainer measured.
- In multi-worker mode, Odoo's master process kills (SIGKILL) a cron worker whose pass
  over a database's ready jobs lasts longer than `limit_time_real_cron`. The default of
  that option, -1, means "use `limit_time_real`", whose default is 120 s. Each worker
  also has a CPU limit, `limit_time_cpu`, 60 s by default, after which the running code
  gets an exception. One pass runs every job that is ready on that database, one after
  the other, so the step job shares the 120 s with the jobs that follow it.
- Community's mail queue job only sends emails that are committed and `outgoing`.

Requirements:

- **R47.** **Queued sending.** Running an email participant step of a real participant
  creates its email as a Community `mail.mail` in state `outgoing` (or born cancelled or
  in exception, R29), and does not hand it to the mail server. The composer runs with
  force-send off and auto-commit off. Everything else about the run is unchanged: one
  trace (R28), born `outgoing`; the participant step becomes `done` with
  automation_oca's `mail_status` "sent"; its children are created. This holds however
  the step runs: the step job, the participant step's run button, and steps run at once
  (negative delays, activated event triggers). Test participants still create no email
  (provided by automation_oca).
- **R48.** **Waking the mail queue.** Whenever the step job's batch (R51), or any other
  transaction that runs participant steps, has queued at least one email, it calls
  Community's `ir.cron._trigger()` on the mail queue job for the current time, once per
  batch or transaction. The emails therefore leave at the queue job's next poll, not at
  its hourly run (our design).
- **R49.** **No commit inside a step.** Nothing commits the database between the start
  of a participant step's run and the write that gives the step its new state (`done`,
  `rejected` or `error`) together with its children. The email, its trace, the step's
  new state and its children are committed together, or not at all. A cut-off at any
  point therefore leaves each step either `scheduled` with no email and no trace from
  that run, or `done` with exactly one of each.
- **R50.** **A failing step leaves nothing behind.** Each participant step runs inside a
  database savepoint. If running it raises an `Exception`, everything the run created
  (email, trace, message, SMS, activity, children) is rolled back to that savepoint, and
  then the step becomes `error` with the traceback, as automation_oca records it. A
  later retry (provided by automation_oca) sends exactly one email. Only `Exception` is
  handled; an exception that is not an `Exception` (a `BaseException` such as
  `KeyboardInterrupt`) ends the run, as a kill would (our design; automation_oca writes
  the error but keeps what the step created before it failed).
- **R51.** **Batches.** The step job takes the participant steps that are due when it
  starts (state `scheduled`, scheduled date at or before now), in automation_oca's order
  (scheduled date, then id), and runs them in batches of at most N steps. N is the
  system parameter `automation_oca_mass_mailing.step_batch_size`, default 100; a
  missing, non-integer or non-positive value means 100. Within a batch, each step runs
  as in R49 and R50, and the children the batch creates get their cron triggers or run
  at once, as automation_oca's `_trigger_activities` does. After each batch the job
  commits through Community's
  `ir.cron._commit_progress(processed=<steps in the batch>)`. That call also records the
  progress on the cron run, so Odoo's cron runner does not count a run that was cut off
  after some batches as a failed run (in Community, after three cut-offs in a row with
  no recorded progress, the next run is skipped and counted as a failure). Children
  created by a batch are not run by the same call of the job unless they run at once;
  the next call takes them, as in automation_oca. Expiry of waiting steps (provided by
  automation_oca) runs once, after the last batch.

  In test mode (`odoo.modules.module.current_test` set) the job does not commit, as
  Community's composer and mail queue do. Every batch boundary goes through one method
  of the module, so a test can patch it to observe or interrupt the job at that point
  (Data).

- **R52.** **Time budget per call.** The job stops starting new batches once it has run
  for T seconds since the call began, measured with `time.monotonic()`. T is the system
  parameter `automation_oca_mass_mailing.step_time_budget`, default 50; 0 means no
  budget, and a missing or invalid value means 50. A call always runs at least one
  batch. If due steps remain when it stops, the job calls `ir.cron._trigger()` on the
  step job for the current time and returns, so the next poll continues with the steps
  still due. With the defaults, one call stays under the CPU limit (60 s) and leaves
  part of the 120 s pass to the jobs after it (our design).
- **R53.** **One runner per participant step.** A participant step is run by at most one
  transaction at a time:
  - before running a batch, the job locks the batch's participant steps with Community's
    `try_lock_for_update(allow_referencing=True)` (row lock, skipping rows another
    transaction holds) and keeps only the steps it locked that are still `scheduled`.
    The others are left for a later call;
  - if the database reports a concurrent update while the job locks or runs a batch
    (PostgreSQL serialization failure, which Odoo's repeatable-read transactions can
    raise), the batch is rolled back to a savepoint taken at its start, nothing of it is
    kept, the job triggers itself for the current time (R52) and the call ends;
  - the run button of a participant step locks the step with `lock_for_update()`. If
    another transaction holds it, the user gets Community's lock error (HTTP 409) and
    the step is not run. A step run at once from an event handler, or as a child of
    another step, is skipped silently when it is locked, and stays `scheduled` for the
    job.
- **R54.** **Throughput.** With the default batch size and budget, one call of the step
  job queues the emails of 2,000 due participant steps of one email step (template like
  MT1, 2,000 leads) in under 50 s on the CI runner, so no due step is left after that
  call. The module MAY render the emails of a batch's participant steps of the same
  email step with one composer for all their documents (Community's mass-mail composer
  renders many records at once), provided that:
  - each email is still linked to its own participant step (automation_oca's
    `automation_record_step_id` on the email) and has its own trace (R28);
  - test participants, and two participant steps on the same document, are never
    rendered in the same composer;
  - if rendering a group raises an `Exception`, the group's steps run again one by one,
    so that R50 applies to each and only the failing step becomes `error` (our design).
- **R55.** **Rerun after a cut-off.** If the process running the step job dies at any
  point (SIGKILL, or Odoo's time limit), then once the job has run again until no step
  is due and the mail queue holds no `outgoing` email, each participant step that sends
  has sent exactly one email: none twice and none missing. This follows from R47, R49
  and R51, and is what tests 32, I2 and I3 measure. Community's mail queue commits after
  each email it sends, so a kill of the mail queue job between the mail server accepting
  an email and that commit can send that one email again. That is Community's behaviour
  and outside this module; the tests cut only the step job.
- **R56.** **Documentation.** `readme/USAGE.md` says, in our own words:
  - that automation emails go through the outgoing mail queue, which the module wakes
    after each batch, so they leave within about a minute of their step running, and the
    participant form shows the step as done before the email has left;
  - what the two system parameters of R51 and R52 do, and their defaults;
  - that Community's mail queue job sends up to `mail.mail.queue.batch.size` emails
    (1,000 by default) per call, and that Odoo's cron runner, in one pass, calls again a
    job that reports remaining work until it has made ten calls and ten seconds have
    passed; with a slow mail server, an administrator should lower that parameter so
    that ten calls stay well within the cron time limit.

## Data

All new names are proposals (our design). The implementer may rename them within
`standards/naming.md`, keeping the meaning.

**`automation.configuration`** (extends automation_oca):

- `campaign_id`: many2one `utm.campaign`, required, `copy=False`, `ondelete="restrict"`
  (R10, R11);
- computed, not stored: the email and SMS figures of section D, and the CRM figures of
  R39 and R40 (computed in batch, with the company rule of R42, R46);
- extended JSON export and import for SMS templates (R27);
- an extended `start_automation` that refuses SMS steps without a template (R16).

**`automation.configuration.step`** (extends automation_oca):

- `step_type`: `selection_add` `("sms", "SMS")`, `ondelete={"sms": "cascade"}`;
- `sms_template_id`: many2one `sms.template`, domain on the automation's model;
- `sms_allow_unsubscribe`: boolean, default true;
- `mailing_id`: many2one `mailing.mailing`, the current step mailing, read-only,
  `copy=False`;
- extended `_trigger_types()` (three SMS triggers, `step_type` `["sms"]`),
  `_step_icons()` (an icon for SMS), `_get_record_activity_scheduled_date` (`sms_click`
  and `sms_bounce` start without a date), and the export and import of steps;
- computed figures of R36 and R41.

**`automation.record.step`** (extends automation_oca):

- `mailing_trace_ids`: one2many `mailing.trace` (`automation_record_step_id`);
- `_run_sms` (R19 to R22), an extended `_check_to_execute` (R23), an extended
  `_get_step_actions` (R26), event handlers for SMS click and bounce (R24, R25), and
  extensions of `_set_mail_open` and `_set_mail_clicked` that update the linked traces
  (R31, R32);
- sending at volume (section G): an override of `_cron_automation_steps` (due steps
  taken at the start, batches, row locks, time budget, self-trigger, expiry after the
  last batch; R51 to R53); an override of `run` (row lock, savepoint, rollback before
  `error`; R50, R53); a method for the run buttons of the participant step views, for
  example `action_run`, which locks the step with `lock_for_update()` before running it,
  so that the button raises the lock error while `run` called from code skips a locked
  step (R53); an override of `_run_mail` that queues instead of force-sending and never
  auto-commits (R47, R49), with optional grouped rendering (R54); and one batch-boundary
  method, for example `_commit_step_batch(processed)`, which calls
  `ir.cron._commit_progress` outside test mode and triggers the mail queue job when the
  batch queued an email (R48, R51). Tests patch that method.

**Extensions of Community models:**

- `mailing.mailing`: `automation_step_id` (many2one to the step, indexed). It is used to
  block Community's send actions, keep the state at `done` (an override of `write`),
  hide step mailings (R14, R15) and skip the "already sent" check (R21).
- `mailing.trace`: `automation_record_step_id` (many2one, indexed). When a linked SMS
  trace first gets a click time, or its status becomes `bounce`, the module calls the
  participant step's handlers (R24, R25). This hooks on writes, because Community's SMS
  delivery reports write the status directly rather than through `set_bounced`.
- `mail.compose.message`: in `_prepare_mail_values`, for composers that carry
  automation_oca's `automation_record_step_id`, add the trace values to each email
  (`mailing_trace_ids`, as Community does in mass-mailing mode) and shorten links with
  the step mailing's UTM values (R28, R29, R34). For grouped rendering (R54), a mapping
  from document id to participant step (for example in the context) replaces the single
  `automation_record_step_id`, for automation_oca's value on each email and for the
  trace.
- `mail.mail`: in `_postprocess_sent_message`, set the traces of automation emails to
  sent or failed (R30). Community does this only for emails that have a `mailing_id`. In
  `_prepare_outgoing_list` (after automation_oca's body processing), add the unsubscribe
  headers and the opt-out link to automation emails, using the step mailing of the
  email's trace (R44). Community does this only for emails that have a `mailing_id`.
- `mailing.mailing`: for step mailings on `mailing.contact`, the unsubscribe pages
  blocklist the address instead of updating list subscriptions (R44).
- `sms.composer`: a transient `automation_record_step_id`, copied onto the trace values,
  and used to skip the mailing's "already sent" list (R19, R21).
- `link.tracker.click`: when automation_oca records a click with
  `automation_record_step_id`, also fill `mailing_trace_id` and `mass_mailing_id` from
  that step's trace (R32).

**Hooks:** `post_init_hook` (R43).

**Manifest:** `external_dependencies` `{"python": ["phonenumbers"]}` (2.1, R20).

**System parameters** (`ir.config_parameter`, our design; not created by the module,
read with their defaults when missing): `automation_oca_mass_mailing.step_batch_size`
(100, R51) and `automation_oca_mass_mailing.step_time_budget` (seconds, 50, R52).

No new scheduled action. SMS leave through Community's SMS queue. Emails leave through
Community's mail queue, woken by a cron trigger (R48). Participant steps run through
automation_oca's step job, in batches (R51).

## Acceptance tests

### Part 1 (upstream, run on the OCA/automation 19.0 branch)

1. **(R1, R2, R3)** On the 19.0 branch with the migration merged:
   - `git log --format=%an --grep "Migration to 19.0"` includes Timofey Bogatov;
   - a commit by Manh Nguyen carries #57 ("bounced mail step not shown as sent");
   - `git diff origin/18.0 HEAD -- automation_oca/i18n` is empty;
   - `test_bounce` contains both "Sent" assertions, and it fails when
     `self.mail_status != "bounce"` is changed back to `"bounced"`.
2. **(R4, R5)** On a fresh Community 19.0 database, install `automation_oca` and run its
   tests. Expected: 0 failures, 0 errors, 0 skipped; `test_schedule_date_force` runs.
   The OCA CI checks named in R5 are green on the PR head.
3. **(R6)** Install the module on 18.0 and on 19.0, then list `(model, name, ttype)`
   from `ir.model.fields` for models starting with `automation.`. Expected: identical
   sets.
4. **(R7)** On 18.0, export the demo automation to JSON and commit it as a test fixture.
   On 19.0, import it. Expected: same number of steps, and the same names, parents,
   triggers, delays and step kinds.
5. **(R8)** hoot test: open the automation kanban and list. Expected: the upload button
   is present.

### Part 2 (`automation_oca_mass_mailing`)

All tests freeze time; T0 is 2026-03-02 09:00:00 UTC. Data is fictional: `example.com`
addresses, and US numbers in the `555-01xx` range kept for fiction. Use Community's
mocks and helpers: `mail.tests.common.MockEmail`, `MassMailCase` / `MassSMSCase`
(`gateway_sms_click`, `gateway_sms_bounce`), `sms.tests.common.MockSMS` and
`link_tracker.tests.common.MockLinkTracker`. "Run the step job" means
`env["automation.record.step"]._cron_automation_steps()`. "Process the mail queue" means
calling `env["mail.mail"].process_email_queue()` under the mock until no `outgoing`
email is due. **"Run the steps"** means: run the step job, then process the mail queue
(revised for #34: emails are queued, R30, R47). Tests that check the state in between
say "run the step job" and "process the mail queue" separately. "Enrol" means
`configuration.run_automation()` (provided by automation_oca, like the step job).
"Through the gateway" means Community's incoming mail gateway,
`env["mail.thread"].message_process()` on a raw RFC 5322 message (for example with
`MailCase.format_and_process`), not a direct call to a trace or participant method.

The `phonenumbers` library, version 8.12.57, is installed (2.1).

**Fixture F1.** Three leads (`crm.lead`, type lead, country United States):

- L1 "Ana Ruiz", `ana@example.com`, phone `+1 201 555 0101`;
- L2 "Ben Ortiz", `ben@example.com`, phone `+1 201 555 0102`;
- L3 "Cleo Marte", `cleo@example.com`, phone `+1 201 555 0103`.

Mail template MT1 on `crm.lead`, subject "Welcome", body
`<p>Hi <a href="https://example.com/offer">see the offer</a></p>`, no Reply-To. SMS
template ST1 on `crm.lead`, body "Hello, see https://example.com/sms-offer".

**Fixture F2 (contacts).** Sales team T1 "Direct sales" with leads enabled and an email
alias `direct-sales` on the test company's alias domain, which creates leads
(`crm.lead`) for T1. Two contacts (`res.partner`, country United States): P1 "Eva Soto",
`eva@example.com`; P2 "Fede Cruz", `fede@example.com`. Mail template MT2 on
`res.partner`, subject "Hello from our team", body as MT1, with Reply-To set to T1's
alias address. Mail template MT3: the same as MT2 but with no Reply-To.

- **Automation A6** "Contact outreach" on `res.partner`, filter
  `[("email", "=", "eva@example.com")]`, on demand, one root email step C1 "Hello",
  `start`, 0 hours, template MT2.
- **Automation A7** "Contact note" on `res.partner`, filter
  `[("email", "=", "fede@example.com")]`, on demand, one root email step C2 "Note",
  `start`, 0 hours, template MT3.

**Automation A1** "Spring follow-up" on `crm.lead`, filter `[("type", "=", "lead")]`, on
demand:

- S1 email "Welcome", root, `start`, 0 hours, template MT1;
- S2 SMS "Text nudge", child of S1, `after_step`, 1 day, template ST1, opt-out on;
- S3 server action "Mark hot", child of S2, `sms_click`, 0 hours. It sets `priority` to
  "3";
- S4 email "We could not reach you", child of S2, `sms_bounce`, 0 hours, template MT1;
- S5 server action "Flag cold", child of S2, `sms_not_clicked`, 2 days. It sets
  `priority` to "1".

1. **(R10, R12)** Create A1 as an automation manager who is not an Email Marketing user.
   Expected:
   - a UTM campaign titled "Spring follow-up" is set on A1;
   - S1's step mailing has type `mail`, model `crm.lead`, A1's campaign, subject
     "Welcome", and a filter matching no lead;
   - S2's step mailing has type `sms`;
   - S3, S4 and S5: S4 has a mail step mailing; S3 and S5 have none.

   Duplicate A1. Expected: the copy's campaign is a new record titled after the copy.

2. **(R16, R17, R18)**
   - Save a child of S1 (an email step) with trigger `sms_click`. Expected: validation
     error.
   - Save a child of S2 with trigger `mail_open`. Expected: validation error.
   - Set an expiry on S5. Expected: the step does not keep the expiry (expiry not
     allowed for `sms_not_clicked`).
   - Remove S2's template and start A1. Expected: user error naming S2.
3. **(R14, R15)**
   - Call `action_put_in_queue` on S1's step mailing, and `action_send_sms` on S2's.
     Expected: user error each time.
   - Run Community's mass-mailing queue job (`_process_mass_mailing_queue`). Expected:
     no email sent, no error, and both step mailings still in state `done` with
     `kpi_mail_required` false.
   - Search mailings with the Email Marketing default filters. Expected: S1's and S4's
     step mailings are not listed. With the module's search filter on, they are.
4. **(R28, R30, R34, R47, R48)** Start A1 and enrol at T0 (L1, L2, L3). Run the step job
   at T0, check the "between" bullet below, then process the mail queue. Expected:
   - three emails, one per lead, and three traces of type `mail` on S1's step mailing;
   - each trace's `message_id` equals its email's Message-ID and is linked to its
     participant step;
   - each email body has exactly one `<img` tracking pixel, whose URL starts with
     `/automation_oca/track/`;
   - the offer link has the form `/r/<code>/au/<participant step id>/<token>`, with no
     `/m/`;
   - the `link.tracker` for `https://example.com/offer` has A1's campaign, medium Email
     and S1's step mailing source. Its redirect URL contains `utm_campaign`,
     `utm_medium` and `utm_source`;
   - (R30, R47, R48) between the step job and the mail queue: three `mail.mail` records
     in state `outgoing`, one per lead; no email was handed to the (mock) mail server;
     the three traces are `outgoing`, with no sent time; the three S1 participant steps
     are `done`, each with its S2 child; and an `ir.cron.trigger` exists for
     `mail.ir_cron_mail_scheduler_action` with `call_at` T0;
   - after the mail queue: the three emails were handed to the mock server, and the
     three traces are `sent`, with sent time T0.

5. **(R31, R32)** Continue 4. Open L1's tracking pixel URL (`url_open`) at T0 + 1 h.
   Expected: L1's trace is `open`, opened at T0 + 1 h. Open L1's offer short link at
   T0 + 2 h. Expected:
   - the trace has click time T0 + 2 h;
   - the new `link.tracker.click` has `mailing_trace_id` = L1's trace, `mass_mailing_id`
     = S1's step mailing, and `campaign_id` = A1's campaign.
6. **(R33)** Continue 4. All replies go through the gateway.
   - **Reply on a campaign over leads.** Count the leads. Process an email from
     `ben@example.com`, sent to the Reply-To address of L2's S1 email, whose References
     header holds L2's S1 Message-ID. Expected: L2's trace is `reply`, with reply time;
     the reply is a message on L2's chatter; the number of leads is unchanged (no lead
     is created).
   - **Reply to a sales team alias, campaign over contacts (F2).** Start A6, enrol and
     run the steps at T0. Expected: P1's email has Reply-To T1's alias address. Process
     an email from `eva@example.com` to T1's alias address, whose References header
     holds P1's C1 Message-ID. Expected: P1's C1 trace is `reply`; a new lead N1 exists,
     in team T1, with A6's campaign, C1's step mailing source and medium Email.
   - **Reply with the default reply address, campaign over contacts (F2).** Start A7,
     enrol and run the steps at T0. Expected: P2's email's Reply-To is not T1's alias
     address. Count the leads. Process an email from `fede@example.com` to that Reply-To
     address, whose References header holds P2's C2 Message-ID. Expected: P2's C2 trace
     is `reply`; the reply is a message on P2's chatter; the number of leads is
     unchanged.
   - Process a bounce for L3's Message-ID through `_routing_handle_bounce`. Expected:
     L3's trace is `bounce`, with failure type `mail_bounce`.
7. **(R19)** Continue 4. Run the steps at T0 + 1 day. Expected:
   - three SMS are queued, one per lead, each with a trace of type `sms` on S2's step
     mailing, linked to its participant step;
   - each SMS body contains a short link ending in `/s/<sms id>` and Community's opt-out
     text.

   Send the SMS queue (mock). Expected: the three SMS traces have a sent time; S2's step
   mailing is still in state `done`, with `kpi_mail_required` false.

8. **(R24)** Continue 7. Simulate an SMS click for L1 (`gateway_sms_click`) at T0 + 1
   day 1 h. Expected:
   - L1's S3 participant step is scheduled at T0 + 1 day 1 h;
   - L1's waiting S4 participant step is `rejected`.

   Run the steps. Expected: L1's priority is "3". A second click changes nothing.

9. **(R25)** Continue 7. Simulate an SMS bounce for L2 with error code
   `invalid_destination` (`gateway_sms_bounce`) at T0 + 1 day 2 h. Expected:
   - L2's SMS trace is `bounce`;
   - L2's S4 participant step is scheduled at T0 + 1 day 2 h, and its S3 participant
     step is `rejected`.

   Run the step job. Expected: one queued email "Welcome" (MT1) to `ben@example.com`,
   whose trace (on S4's step mailing) is `outgoing`. Process the mail queue. Expected:
   the email was handed to the mock server and its trace is `sent`.

10. **(R23)** Continue 8 and 9. Run the steps at T0 + 3 days. Expected:
    - L1's S5 is `rejected` (clicked);
    - L2's S5 is `rejected` (bounced);
    - L3's S5 is `done`, and L3's priority is "1".
11. **(R20, R29)** A2: on `crm.lead`, one root SMS step and one `after_step` server
    action child, no deduplication field. Add these leads, all type lead and country
    United States: L6 "Gus Vidal", phone `+12015550103`; L7 "Hana Rios", phone
    `(201) 555-0103`; L8 "Ivan Sosa", phone `(201) 555-01`; L9 "Jade Ruiz", no phone.
    Create a `phone.blacklist` entry typed as `+1 201 555 0103`, and add
    `cleo@example.com` to `mail.blacklist`. Expected: the blocklist entry is stored as
    `+12015550103`. Enrol L3, L6, L7, L8 and L9, and run the steps. Expected:
    - no SMS is sent;
    - the SMS traces of L3 (`+1 201 555 0103`), L6 (`+12015550103`) and L7
      (`(201) 555-0103`) are `cancel` with failure type `sms_blacklist`;
    - L8's trace is `cancel` with failure type `sms_number_format`;
    - L9's trace is `cancel` with failure type `sms_number_missing`;
    - every SMS participant step is `done`; each server action child exists and runs.

    Separately, A3: on `crm.lead`, one root email step. Enrol L3 and run the steps.
    Expected: L3's trace is `cancel` with failure type `mail_bl`.

12. **(R21)** Lead L4 "Dana Peña", `dana@example.com`, has L1's phone. A2 (with no
    deduplication field) enrols L1 and L4. Run the steps. Expected: two SMS, neither
    trace cancelled as a duplicate. In the test, write state `error` on L1's SMS
    participant step, call its `retry()` (provided by automation_oca) and run the steps.
    Expected: one more SMS to L1, with a second trace that is not cancelled.
13. **(R22)** Use automation_oca's test wizard on A2 with L1, then run the steps.
    Expected: no SMS, no trace, and the SMS participant step is `done`.
14. **(R30)** A3 with L2. Run the step job. Expected: L2's email is `outgoing` and its
    trace is `outgoing`. Process the mail queue with the outgoing server failing for
    L2's email (`MailCase.mock_send_email_delivery_exception`, which matches the email's
    `To` header). Expected: L2's trace is `error` and has a failure type.
15. **(R35, R36, R37, R38)** After tests 4 to 10 on the same data, A1 has these traces
    (A6 and A7 of test 6 have their own campaigns and do not count). Email, S1: L1
    opened and clicked, L2 replied, L3 bounced, all three sent. Email, S4: L2's
    "Welcome" of test 9, sent when the mail queue ran, not opened. SMS: L1 clicked, L2
    bounced, L3 delivered, all three sent. Expected figures on A1 (confirmed by the
    maintainer, #28):
    - email: Sent 4, Opened 2 (66.67 % of Sent − Bounced = 3), Clicked 1 (33.33 %),
      Replied 1 (33.33 %), Bounced 1 (25.00 % of Sent);
    - SMS: Sent 3, Clicked 1 (50.00 %), Bounced 1 (33.33 %).

    S1's step form shows Sent 3, Opened 2 (100.00 %), Clicked 1 (50.00 %), Replied 1
    (50.00 %), Bounced 1 (33.33 %). S4's shows Sent 1, Opened 0 (0.00 %), Clicked 0
    (0.00 %), Replied 0 (0.00 %), Bounced 0 (0.00 %). S2's shows the SMS figures above.
    The Email Marketing trace analysis, grouped by campaign, shows A1's campaign with
    Sent 4 for email. As an Email Marketing user, the Opened button lists L1's and L2's
    S1 traces. The campaign button opens A1's campaign form.

16. **(R11)** Continue 4. Set another campaign on A1. Expected: user error. On a new
    automation with no traces, change the campaign. Expected: its step mailings follow.
17. **(R13)** A5: one root email step E1, never run. Rename E1 to "Hello". Expected: its
    step mailing's subject is "Hello". Delete E1. Expected: its step mailing is deleted.
    After test 15, change S1's kind to server action. Expected: S1's old step mailing is
    archived, still holds its 3 traces, and S1 has no step mailing. A1's email figures
    are unchanged (section D counts archived step mailings).
18. **(R39, R41)** After test 6 (N1 comes from the reply to A6, through T1's alias),
    also create lead N2 with A6's campaign, and set it won. Expected:
    - A6 shows Leads 2 and Won 1;
    - C1's step form shows a lead count of 1 (N1, through its source);
    - A1 and A7 show Leads 0 and Won 0 (their replies created no lead).
19. **(R40, R45)** A4: on `crm.lead`, filter `[]`, one root server action step. Lead L5
    is an opportunity converted on 2026-03-01. Archive L2 and L3 (`action_archive`) and
    save (flush) before any enrolment. Enrol at T0. Expected: the participants are
    exactly L1 and L5 (L2 and L3 stay out). Also, at T0, start and enrol two more
    automations with the same step: one with filter `[("name", "=", "Ben Ortiz")]` and
    one with filter `[("active", "=", True)]`. Expected: the first has no participant;
    the second has exactly L1 and L5.

    On A4: at T0 + 2 h, convert L1 to an opportunity. At T0 + 1 day, move L1 to a won
    stage. Expected:
    - Enrolled 2; Converted 1 (L1; L5 converted before enrolment); Won 1;
    - conversion rate 50.00 %, win rate 50.00 %.

    Then mark L5 lost (which archives it). Expected: Enrolled is still 2 (R40, archived
    after enrolment).

20. **(R42, R35)** Log in as an automation manager with neither CRM nor Email Marketing
    rights and open A1. Expected: email and SMS numbers are visible, with no buttons;
    the CRM figures are not shown.
21. **(R26)** After tests 8 and 9: L1's S2 participant step shows Sent and Clicked done;
    L2's shows Bounced done and Sent not done.
22. **(R27)** Export A1 to JSON and import it in the same database after deleting ST1.
    Expected: the new automation has an SMS step "Text nudge" with a recreated template
    whose body equals ST1's, and opt-out on.
23. **(R43)** Create an automation with an email step, then remove its campaign and step
    mailing with SQL, to simulate data from before installation. Call the module's
    install hook. Expected: the automation has a campaign titled after it, and the step
    has a step mailing.
24. **Tour (R12, R15, R16):** As an automation manager, create an automation on
    Lead/Opportunity. Add a root SMS step with template ST1, save, and click the step
    mailing button. Expected: the step mailing form opens, with type SMS.
25. **(R44)** `HttpCase`. A8 "Two notes" on `crm.lead`, filter
    `[("type", "=", "lead")]`, on demand: U1 email "First note", root, `start`, 0 hours,
    template MT1; U2 email "Second note", child of U1, `after_step`, 1 day, template
    MT1. Start A8, enrol L1, L2 and L3 and run the steps at T0. Expected, for each of
    the three emails, with `m` = U1's step mailing, `e` = the lead's address and `d` =
    the lead's id:
    - header `List-Unsubscribe` is `<` + `m._get_unsubscribe_oneclick_url(e, d)` + `>`,
      the URL's path is `/mailing/<m id>/unsubscribe_oneclick`, and there is no
      `mailto:`;
    - header `List-Unsubscribe-Post` is `List-Unsubscribe=One-Click`; header
      `Precedence` is `list`;
    - the body has exactly one link to `m._get_unsubscribe_url(e, d)` (path
      `/mailing/<m id>/confirm_unsubscribe`), not shortened and with no `/au/`; the
      offer link is still `/r/<code>/au/...`; the body has exactly one tracking pixel;
    - no `link.tracker` has an unsubscribe URL as its target.

    Then:
    - **Body link (L1).** Open L1's body link (GET) as a public visitor. Expected: HTTP
      200 and a page with a confirmation form; `ana@example.com` is not yet blocklisted.
      Submit that form as a browser would: POST its action with its fields, in the same
      session (the form carries a CSRF token). Expected: `ana@example.com` is in
      `mail.blacklist`, active. L1's U1 trace has no click time and is still `sent`.
    - **One-click (L2).** POST to L2's header URL with body `List-Unsubscribe=One-Click`
      and no session cookie. Expected: HTTP 200; `ben@example.com` is in
      `mail.blacklist`, active.
    - **Wrong token (L3).** POST to L3's header URL with its `hash_token` changed by one
      character. Expected: HTTP 401; `cleo@example.com` is not blocklisted.
    - Run the steps at T0 + 1 day. Expected: U2's traces for L1 and L2 are `cancel` with
      failure type `mail_bl` and no email goes to them; L3 receives U2's email, which
      carries the headers and link of U2's step mailing.
    - **Placeholder.** Template MT4 on `crm.lead`, body
      `<p>Hi</p><p><a href="/unsubscribe_from_list">Leave this list</a></p>`. A9: one
      root email step with MT4. Enrol L3 and run the steps. Expected: the "Leave this
      list" link points to `m9._get_unsubscribe_url("cleo@example.com", L3 id)` (`m9` =
      A9's step mailing); no `/unsubscribe_from_list` remains; the module's own opt-out
      paragraph is not added (one opt-out link in total).
    - **Contacts of mailing lists.** Mailing contact `mailing.contact` "Jo Diaz",
      `jo@example.com`. A10 on `mailing.contact`, one root email step (a template on
      `mailing.contact` with MT1's body). Enrol and run the steps; POST the one-click
      request. Expected: `jo@example.com` is in `mail.blacklist`.

26. **(R46)** A11 "Big list" on `crm.lead`, filter `[("name", "=like", "Perf %")]`, one
    root server action step. Create 2,000 leads in one `create` call, "Perf 0001" to
    "Perf 2000", `perf0001@example.com` and so on, type lead, no company. Enrol at T0.
    At T0 + 1 h, write `date_conversion` = T0 + 1 h and type opportunity on the first
    1,000; at T0 + 1 day, move the first 200 to a won stage. Expected figures: Enrolled
    2,000, Converted 1,000, Won 200, conversion rate 50.00 %, win rate 10.00 %.
    - Time (outside any frozen-time block): after `env.invalidate_all()`, `read()` of
      A11's R39 and R40 fields as a sales manager takes less than 1.0 s.
    - Query count: reading the same fields after `invalidate_all()` takes the same
      number of SQL queries for A11 as for an automation built the same way with 20
      leads.
27. **(R42)** Two companies: the test company C1 and C2 "Second Example Co". User U1:
    sales manager and automation user, with both companies allowed. A12 "Two companies"
    on `crm.lead`, no company, filter `[("name", "=like", "XC %")]`, one root server
    action step. Leads "XC One" (company C1) and "XC Two" (company C2), both with A12's
    campaign. As admin with both companies active, enrol at T0, then move "XC Two" to a
    won stage at T0 + 1 h. Expected:
    - as U1 with only C1 active (`allowed_company_ids` [C1]): Leads 1, Won 0; Enrolled
      1, Converted 0, Won 0;
    - as U1 with C1 and C2 active: Leads 2, Won 1; Enrolled 2, Converted 0, Won 1;
    - the leads list opened from Leads, with only C1 active, lists only "XC One".

### Sending at volume (section G, issue #34)

**Fixture F3.** n leads (`crm.lead`, type lead, country United States, no company),
created in one `create` call: "Vol 0001", "Vol 0002" and so on (four digits), with
`vol0001@example.com` and so on. **Automation A13** "Volume" on `crm.lead`, filter
`[("name", "=like", "Vol %")]`, on demand: V1 email "Volume note", root, `start`, 0
hours, template MT1; V2 server action "Mark reached", child of V1, `after_step`, 1 day,
which sets `priority` to "2". Start A13 and enrol at T0 unless the test says otherwise.

28. **(R47, R48)** Other ways a step runs. Automation A14 "Run now" on `crm.lead`,
    filter `[("email", "=", "ben@example.com")]`, on demand, one root email step W1
    "Now", `start`, 0 hours, template MT1. On a fresh F1, start A14 and enrol L2 at T0.
    As an automation manager, call the run-button method (Data) on L2's W1 participant
    step. Expected: one `mail.mail` to `ben@example.com` in state `outgoing`; no email
    handed to the mock server; the trace is `outgoing`; the step is `done`; a trigger
    exists for the mail queue job at T0. Process the mail queue. Expected: one email
    sent, trace `sent`.

    Automation A15 "At once": as A14 with filter `[("email", "=", "cleo@example.com")]`
    and step W2 with a delay of −1 hour. Start A15 and enrol at T0. Expected: L3's W2
    step is `done` when enrolment returns (it ran at once), its email is `outgoing`, and
    no email was handed to the mock server.

29. **(R50, R54)** A16 "Partial failure" on `crm.lead`, filter `[("type", "=", "lead")]`
    over a fresh F1: E1 email, root, `start`, 0 hours, template MT1; E2 server action,
    child of E1, `after_step`, 1 day. Make the rendering of emails raise `ValueError`
    for L2 only (for example by patching `mail.compose.message._prepare_mail_values` to
    raise when L2's id is in its `res_ids`). Run the steps at T0. Expected:
    - L1 and L3 each received one email, and their traces are `sent`;
    - L2's E1 step is `error`, and its traceback mentions `ValueError`;
    - L2 has no `mail.mail`, no trace on E1's step mailing, and no E2 participant step.

    Remove the patch, call `retry()` on L2's E1 step and run the steps. Expected: one
    email to `ben@example.com`, and L2 has exactly one trace on E1's step mailing.

30. **(R49, R51, R48)** F3 with n = 300; default parameters. Patch the batch-boundary
    method so that, before doing its normal work, it records: the number of V1 steps
    `done`, the number of traces on V1's step mailing, the number of `mail.mail` linked
    to V1 steps, and the number of V1 steps still `scheduled` that have a trace. Run the
    step job. Expected:
    - the method was called three times, each time for 100 steps;
    - the records are (100, 100, 100, 0), (200, 200, 200, 0), (300, 300, 300, 0);
    - no email was handed to the mock server during the job;
    - each V1 step has one V2 child scheduled at T0 + 1 day;
    - a trigger exists for the mail queue job at T0.

    With `automation_oca_mass_mailing.step_batch_size` set to `"abc"`, then to `"0"`, on
    a fresh F3 of 300: the method is again called for 100 steps each time.

31. **(R52)** Outside any frozen-time block, F3 with n = 300, enrolled at the current
    time. Set `step_batch_size` to `50` and `step_time_budget` to `0.001`. Run the step
    job once. Expected: exactly 50 V1 steps `done`, 250 `scheduled`, and a trigger for
    `automation_oca.cron_step_execute` with `call_at` at or before now. Run it once
    more. Expected: 100 `done`. Set `step_time_budget` to `0` and run it once more.
    Expected: 300 `done`, and that call created no trigger for the step job at or before
    now (the V2 children's triggers, one day later, do not count).

32. **(R49, R50, R55)** Emulated cut-off, in CI. F3 with n = 300; default parameters.
    Patch the batch-boundary method so that, after its normal work, it takes a savepoint
    and keeps the latest one (this stands for the commit). Patch the rendering so that
    it raises `SimulatedKill`, a subclass of `BaseException` defined in the test, when
    it renders "Vol 0150"'s email (in the second batch). Run the step job and catch
    `SimulatedKill`; roll back to the latest savepoint and invalidate the cache.
    Expected, at that point:
    - 100 V1 steps `done`, with 100 traces and 100 `mail.mail`;
    - 200 V1 steps `scheduled`, none with a trace or an email;
    - no step in `error`.

    Remove the patches and run the steps. Expected: 300 V1 steps `done`; the mock server
    received exactly 300 emails, one for each of `vol0001@example.com` to
    `vol0300@example.com`; 300 traces, all `sent`.

33. **(R54)** F3 with n = 2,000; default parameters; under the mail mock. Outside any
    frozen-time block (the real time is after T0), after `env.invalidate_all()`, time
    one call of the step job. Expected:
    - it takes less than 50 s;
    - no V1 step is `scheduled` after it, and it created no trigger for the step job at
      or before now (the V2 children's triggers, one day later, do not count);
    - 2,000 `mail.mail` in state `outgoing` and 2,000 traces `outgoing` on V1's step
      mailing; no email handed to the mock server.

    Process the mail queue. Expected: 2,000 emails, one for each address, and 2,000
    traces `sent`.

### Integration tests on a real server (I1 to I4)

These need commits, a separate server process and a kill, so they cannot run inside
Odoo's test transaction. They are a script committed with the module (our design; for
example `automation_oca_mass_mailing/tests/volume/run_volume_checks.py`, not imported by
`tests/__init__.py`, so Odoo's test runner does not load it). Each test:

- creates a fresh database with the module installed, F3 with n = 2,000 and A13 started
  and enrolled, all committed (A13 enrolled at the current time);
- points the outgoing mail server at a local SMTP catcher on `127.0.0.1` that records
  every message it accepts with its `To` address: `aiosmtpd` 1.4.6 (Apache-2.0) or
  Mailpit, which the maintainer used on PR #23;
- starts Odoo with `--workers=2 --max-cron-threads=1` and the default time limits,
  unless the test says otherwise, and starts the step job with `ir.cron._trigger()` on
  `automation_oca.cron_step_execute`, committed from a separate shell;
- reads the state through SQL from a separate connection.

"The queue drains" means: no participant step of A13 is due and no `mail.mail` is
`outgoing`, waited for up to 15 minutes.

- **I1. (R52, R54; issue #34, item 3, first part)** Default limits, mail queue job
  active. Expected: the server log has exactly one "starting" line and one "fully done"
  line for the step job ("Automation: Execute scheduled activities") between the trigger
  and the moment no V1 step is `scheduled`, and the "fully done" line gives a duration
  under 120 s; the log has no "timeout after", "virtual real time limit" or "CPU time
  limit" line. After the queue drains, the catcher holds exactly 2,000 messages, one for
  each of `vol0001@example.com` to `vol2000@example.com`.
- **I2. (R49, R51, R55; issue #34, item 3, second part)** Default limits. Deactivate the
  mail queue job before triggering the step job. While the step job runs, poll the
  number of V1 steps `done`; when it is between 500 and 1,500, send SIGKILL to every
  Odoo process (master and workers). Expected, right after the kill: the number of V1
  steps `done` equals the number of traces on V1's step mailing and the number of
  `mail.mail` linked to V1 steps; no `scheduled` V1 step has a trace; the catcher holds
  no message. Restart Odoo, reactivate the mail queue job, trigger the step job and the
  mail queue job, and wait until the queue drains. Expected: the catcher holds exactly
  2,000 messages, one for each address; 2,000 V1 steps `done`; 2,000 traces, all `sent`.
- **I3. (R51, R52, R55)** A cut by Odoo's own limit: start Odoo with
  `--limit-time-real-cron=20`, mail queue job deactivated, `step_time_budget` left at 50
  (longer than the limit, on purpose) and `step_batch_size` at 100. Expected: the log
  shows the master killing the cron worker ("WorkerCron (<pid>) timeout after 20s") at
  least once; the job keeps progressing on later polls until no V1 step is due. Then set
  the limit back to the default, restart, reactivate the mail queue job and wait until
  the queue drains. Expected: exactly 2,000 messages, one for each address.
- **I4. (R53)** Mail queue job deactivated. From a separate connection, lock the V1 step
  of "Vol 0007" (`SELECT ... FOR UPDATE`) and keep that transaction open. Trigger the
  step job and wait until it is fully done. Expected: 1,999 V1 steps `done`, "Vol
  0007"'s step `scheduled` with no trace and no email. While the lock is held, call that
  step's run-button method (Data) from an Odoo shell. Expected: a lock error, and the
  step unchanged. Release the lock, trigger the step job again. Expected: "Vol 0007"'s
  step `done` with one trace. Reactivate the mail queue job and wait until the queue
  drains. Expected: exactly 2,000 messages, one for each address.

## Integrations

- **Email:** Community's outgoing mail queue (the mail queue job, woken by a cron
  trigger, R48) and incoming gateway. Replies count only when they reach this database
  (References / In-Reply-To matching, RFC 5322). Opens depend on images loading and are
  approximate.
- **SMS:** Community's `sms` provider (IAP, or another provider module). Delivery
  reports and bounces depend on the provider's status callbacks. Clicks use Community's
  `/r/<code>/s/<sms id>` short links.
- **Links:** Community's `link_tracker` and automation_oca's click redirect.
- **Unsubscribe headers:** `List-Unsubscribe` (RFC 2369) with one-click unsubscribe (RFC
  8058): an HTTPS URI, a `List-Unsubscribe-Post: List-Unsubscribe=One-Click` header, a
  POST that needs no cookie or login and answers without a redirect. Community's
  one-click route already meets the last two. RFC 8058 also requires a DKIM signature
  covering both headers; that is the outgoing mail server's job, not this module's.
- **Phone numbers:** the `phonenumbers` library 8.12.57 (a Python port of Google's
  libphonenumber), through Community's `phone_validation`.
- **Odoo's server limits:** `limit_time_real_cron` (default −1, meaning
  `limit_time_real`, 120 s) and `limit_time_cpu` (60 s) for cron workers in multi-worker
  mode, and Community's cron runner (`ir.cron._commit_progress`, cron triggers). Section
  G is designed around them.
- **Tests only:** a local SMTP catcher (`aiosmtpd` 1.4.6, Apache-2.0, or Mailpit) for I1
  to I4.
- No new external protocol.

## Out of scope

- Any change to automation_oca's behaviour for emails, server actions and activities,
  except the trace and link handling of section C. For example, a bounced email still
  lets its `mail_not_open` children run, as automation_oca decides.
- Goals, a stop-on-goal rule, revenue totals, attribution windows, or conversion figures
  for models other than `crm.lead`.
- Triggers other than the three SMS triggers of R17. Channels other than email and SMS.
- A/B testing, send-time optimisation, templates of automations, and a visual editor
  beyond automation_oca's.
- Back-filling traces for messages sent before installation (R43).
- Community's mail queue job: its speed, its batch size, and the one email it can send
  twice when it is itself killed between the mail server's answer and its commit (R55).
  R56 only documents the setting.
- automation_oca's timing of negative triggers. A `mail_not_open` or `mail_not_reply`
  child still counts its delay from the moment its parent step ran, not from the moment
  the email left the queue; with R48 the difference is normally under a minute.
- Repairing data left by the earlier, immediate-sending version (a `scheduled` email
  step that already has a trace from a cut-off run). See Open question 14.
- Features in the migration PR (Part 1). The optional improvement of section 1.5 is a
  separate upstream proposal.

## Open questions

1. **(Answered: the maintainer pinned #58's commit in
   `test-requirements-unreleased.txt`.)** **Getting `automation_oca` 19.0 into our CI.**
   Implementation sessions can reach only PyPI, the OCA wheelhouse and npm.
   `automation_oca` 19.0 is not on PyPI (`odoo-addon-automation-oca` stops at 18.0.1.0.5
   on 2026-11-26), and #58 is not merged. Should the implementation wait for the merge
   and the release? Or will the maintainer pin #58's branch, or vendor it, in
   `distribution/`?
2. **Licence rule.** AGENTS.md rule 14 and `standards/licences.md` ("Our modules are
   LGPL-3") say LGPL-3. The issue sets AGPL-3 for this module. The implementer will
   follow the issue; should a `standards/` PR record the exception?
3. **Who proposes Part 1 upstream, and how?** It needs a GitHub account with a signed
   OCA CLA. Section 1.2 suggests review comments or a PR against #58's branch, not a new
   migration PR.
4. **One module or two?** `mass_mailing_crm` makes CRM a hard dependency. Section E
   could move to an auto-installed `automation_oca_mass_mailing_crm`, so that
   automations on contacts do not need CRM. Is one module acceptable?
5. **Emails cancelled at creation.** automation_oca marks an email participant step
   `done` with status "sent" even when Community's composer cancels the email (for
   example a blocklisted address). The trace (R29) shows the truth. Should we also
   propose an upstream fix?
6. **Visibility of step mailings.** R15 hides them from the default mailing views, to
   avoid confusion and manual sends. Would marketing users rather see them by default?
7. **Module name registry.** `docs/module-names.md` needs the entry
   `automation_oca_mass_mailing`: "SMS steps, mailing traces with UTM reporting, and CRM
   figures for OCA automation_oca". Spec sessions may only write `specs/`, so the
   implementation PR (or the maintainer) should add it.
8. **Community's per-mailing lead count across companies (R41).** The lead count on a
   step's form (R41) is Community's own `mass_mailing_crm` figure, which counts leads of
   every company as superuser. R42's company rule covers only our figures (R39, R40).
   Should the module also override Community's count for step mailings, or is
   Community's behaviour acceptable there?
9. **Which lead rules the CRM figures follow (R42).** The issue asks that the figures
   respect company rules. R42 reads that as: company rules apply, per-salesperson rules
   ("own leads only") do not, so the figures are the same for every salesperson of the
   company. Should a salesperson who sees only their own leads instead see figures for
   their own leads only?
10. **An opt-out link in every email (R44).** Some automations send service messages
    (for example a reminder about an order) where an unsubscribe link is unusual. Should
    a step be able to turn off the appended opt-out paragraph, keeping the header? The
    spec follows the decision as given: every automation email has both.
11. **A timing test in CI (test 26).** "Under 1 second" depends on the CI runner. The
    query-count check is stable; the timing check may be flaky on a busy runner. Should
    the timing bound stay in the test suite, or move to a separate benchmark, with the
    query-count check kept in CI?
12. **The "Sent" indicator of email steps (#34).** automation_oca sets `mail_status` to
    "sent" when the step runs, so with queued sending the participant form shows "Sent"
    while the email is still in the queue, or even if the mail server later refuses it.
    R26 already takes SMS indicators from the trace. Should email steps' "Sent"
    indicator also follow the trace's sent time? The spec leaves automation_oca's
    indicator unchanged, as the issue asks for nothing more.
13. **Where I1 to I4 run.** They need a real multi-worker server, a kill and up to ~15
    minutes each. Should CI run them (for example nightly, or on a label), or should the
    implementer run them by hand and report the results in the PR? Test 32 covers the
    same rule (R55) inside CI, by emulation. The timing bound of test 33 has the same
    caveat as Open question 11.
14. **Idempotency check on the trace, and old data.** The issue allows either one
    transaction or an idempotency check. This spec chooses the transaction (R49, R51),
    which needs no new field. It does not add a check on the trace as a second guard,
    because a retried step legitimately sends again (R28) and telling a retry from a
    cut-off would need a new per-attempt counter. A database that ran the earlier
    version may already hold a `scheduled` email step with a trace from a cut-off run,
    which the new version would send once more. The module is Alpha and not deployed; is
    it right to leave such data alone, or should an upgrade step reject those steps?
15. **Upstream.** R47 to R53 change how automation_oca's own step job works (queued
    email, batches, savepoints, locks). They would serve every automation_oca user, not
    only ours. Should they also be proposed to OCA as an `[IMP]` after the 19.0
    migration merges (like section 1.5)? Our module keeps them until then.
16. **Batched commits for all step kinds.** R51 commits after each batch whatever the
    steps' kinds. Before, a run without email steps committed once, at its end, so a
    crash rolled back every server action and activity of that run. With batches, a
    crash keeps the batches already committed (those steps are `done` and are not run
    again). That is what makes reruns safe, but a server action written to rely on "all
    or nothing" per run would see a change. Is that acceptable?
