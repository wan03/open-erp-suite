---
module: automation_oca_mass_mailing
status: ready
spec_session: 177efea8-4dd3-4e2c-a294-224c2976ed3c
date: 2026-11-26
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
- **Part 2, `automation_oca_mass_mailing`.** This is our module on top. It does three
  things and nothing else:
  1. adds SMS steps, sent through Community's `sms` and `mass_mailing_sms`;
  2. records every automation email and SMS as a Community `mailing.trace`, under a UTM
     campaign, so Email Marketing, SMS Marketing and UTM reporting include them;
  3. shows CRM conversion figures for each automation.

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
  as done";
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
- email steps sent from a `mail.template` through the mass-mail composer. The automation
  adds its own open pixel (`/automation_oca/track/...`) and click redirect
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

- **R30.** When the email leaves the outgoing queue, the trace becomes `sent` with
  `sent_datetime`. If the outgoing mail server refuses it, the trace becomes `error`
  with Community's failure type.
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
- **R34.** **Links.** Before automation_oca adds its click redirect, the module shortens
  the email body's links with the step mailing's UTM values: campaign, medium Email, and
  the step mailing's source. So each `link.tracker` carries them, and the landing URL
  gets `utm_campaign`, `utm_medium` and `utm_source` parameters (Community
  `link_tracker` behaviour). automation_oca's open pixel and click suffix still work.
  Community's own mailing pixel and `/m/<trace>` link suffix MUST NOT be added: the
  email carries exactly one tracking pixel, and each short link has exactly one suffix,
  `/au/<id>/<token>`. Adding both breaks the links. This is why the email keeps
  `mail.mail.mailing_id` empty (our design).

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
  (`sales_team.group_sale_salesman`). The counts are computed as superuser, as Community
  counts leads on a mailing. The lists they open apply the user's own rights (our
  design).

### F. Installation

- **R43.** When the module is installed on a database that already has automations, the
  install hook creates the campaign of R10 for each automation, and the step mailing of
  R12 for each email step. Emails sent before installation get no trace (no backfill)
  (our design).

## Data

All new names are proposals (our design). The implementer may rename them within
`standards/naming.md`, keeping the meaning.

**`automation.configuration`** (extends automation_oca):

- `campaign_id`: many2one `utm.campaign`, required, `copy=False`, `ondelete="restrict"`
  (R10, R11);
- computed, not stored: the email and SMS figures of section D, and the CRM figures of
  R39 and R40;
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
  (R31, R32).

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
  the step mailing's UTM values (R28, R29, R34).
- `mail.mail`: in `_postprocess_sent_message`, set the traces of automation emails to
  sent or failed (R30). Community does this only for emails that have a `mailing_id`.
- `sms.composer`: a transient `automation_record_step_id`, copied onto the trace values,
  and used to skip the mailing's "already sent" list (R19, R21).
- `link.tracker.click`: when automation_oca records a click with
  `automation_record_step_id`, also fill `mailing_trace_id` and `mass_mailing_id` from
  that step's trace (R32).

**Hooks:** `post_init_hook` (R43).

No new scheduled action. SMS leave through Community's SMS queue. Emails leave through
Community's mail queue. Participant steps run through automation_oca's jobs.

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
`link_tracker.tests.common.MockLinkTracker`. "Run the steps" means
`env["automation.record.step"]._cron_automation_steps()`. "Enrol" means
`configuration.run_automation()` (both provided by automation_oca). "Process the mail
queue" means `env["mail.mail"].process_email_queue()` under the mock.

**Fixture F1.** Three leads (`crm.lead`, type lead):

- L1 "Ana Ruiz", `ana@example.com`, phone `+1 201 555 0101`;
- L2 "Ben Ortiz", `ben@example.com`, phone `+1 201 555 0102`;
- L3 "Cleo Marte", `cleo@example.com`, phone `+1 201 555 0103`.

Mail template MT1 on `crm.lead`, subject "Welcome", body
`<p>Hi <a href="https://example.com/offer">see the offer</a></p>`. SMS template ST1 on
`crm.lead`, body "Hello, see https://example.com/sms-offer".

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
4. **(R28, R30, R34)** Start A1 and enrol at T0 (L1, L2, L3). Run the steps at T0.
   Expected:
   - three emails, one per lead, and three traces of type `mail` on S1's step mailing;
   - each trace's `message_id` equals its email's Message-ID and is linked to its
     participant step;
   - each email body has exactly one `<img` tracking pixel, whose URL starts with
     `/automation_oca/track/`;
   - the offer link has the form `/r/<code>/au/<participant step id>/<token>`, with no
     `/m/`;
   - the `link.tracker` for `https://example.com/offer` has A1's campaign, medium Email
     and S1's step mailing source. Its redirect URL contains `utm_campaign`,
     `utm_medium` and `utm_source`.

   Process the mail queue. Expected: the three traces are `sent`, with sent time T0.

5. **(R31, R32)** Continue 4. Open L1's tracking pixel URL (`url_open`) at T0 + 1 h.
   Expected: L1's trace is `open`, opened at T0 + 1 h. Open L1's offer short link at
   T0 + 2 h. Expected:
   - the trace has click time T0 + 2 h;
   - the new `link.tracker.click` has `mailing_trace_id` = L1's trace, `mass_mailing_id`
     = S1's step mailing, and `campaign_id` = A1's campaign.
6. **(R33)** Continue 4.
   - Process an incoming email from `ben@example.com`, sent to a sales team alias that
     creates leads, whose References header holds L2's S1 Message-ID. Expected: L2's
     trace is `reply`; a new lead N1 exists with A1's campaign, S1's step mailing source
     and medium Email.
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

   Run the steps. Expected: one email "Welcome" (MT1) to `ben@example.com`.

10. **(R23)** Continue 8 and 9. Run the steps at T0 + 3 days. Expected:
    - L1's S5 is `rejected` (clicked);
    - L2's S5 is `rejected` (bounced);
    - L3's S5 is `done`, and L3's priority is "1".
11. **(R20, R29)** A2: on `crm.lead`, one root SMS step and one `after_step` server
    action child. Add `+12015550103` to `phone.blacklist` and `cleo@example.com` to
    `mail.blacklist`. Enrol L3 and run the steps. Expected:
    - no SMS is sent; L3's SMS trace is `cancel` with failure type `sms_blacklist`;
    - the SMS participant step is `done`; the server action child exists and runs.

    Separately, A3: on `crm.lead`, one root email step. Enrol L3 and run the steps.
    Expected: L3's trace is `cancel` with failure type `mail_bl`.

12. **(R21)** Lead L4 "Dana Peña", `dana@example.com`, has L1's phone. A2 (with no
    deduplication field) enrols L1 and L4. Run the steps. Expected: two SMS, neither
    trace cancelled as a duplicate. In the test, write state `error` on L1's SMS
    participant step, call its `retry()` (provided by automation_oca) and run the steps.
    Expected: one more SMS to L1, with a second trace that is not cancelled.
13. **(R22)** Use automation_oca's test wizard on A2 with L1, then run the steps.
    Expected: no SMS, no trace, and the SMS participant step is `done`.
14. **(R30)** A3 with L2, with the outgoing server failing (`MockEmail` SMTP error
    simulation). Process the mail queue. Expected: L2's trace is `error` and has a
    failure type.
15. **(R35, R36, R37, R38)** After tests 4 to 10 on the same data, A1 has these traces.
    Email: L1 opened and clicked, L2 replied, L3 bounced, all three sent. SMS: L1
    clicked, L2 bounced, L3 delivered, all three sent. The mail queue is not processed
    after test 9, so S4's email to L2 has a trace with no sent time and is not in Sent.
    Expected figures on A1:
    - email: Sent 3, Opened 2 (100.00 % of Sent − Bounced = 2), Clicked 1 (50.00 %),
      Replied 1 (50.00 %), Bounced 1 (33.33 % of Sent);
    - SMS: Sent 3, Clicked 1 (50.00 %), Bounced 1 (33.33 %).

    S1's step form shows the email figures above. S2's shows the SMS figures. The Email
    Marketing trace analysis, grouped by campaign, shows A1's campaign with 3 email
    traces. As an Email Marketing user, the Opened button lists L1's and L2's traces.
    The campaign button opens A1's campaign form.

16. **(R11)** Continue 4. Set another campaign on A1. Expected: user error. On a new
    automation with no traces, change the campaign. Expected: its step mailings follow.
17. **(R13)** A5: one root email step E1, never run. Rename E1 to "Hello". Expected: its
    step mailing's subject is "Hello". Delete E1. Expected: its step mailing is deleted.
    After test 15, change S1's kind to server action. Expected: S1's old step mailing is
    archived, still holds its 3 traces, and S1 has no step mailing. A1's email figures
    are unchanged (section D counts archived step mailings).
18. **(R39, R41)** After test 6, also create lead N2 with A1's campaign, set it won.
    Expected:
    - A1 shows Leads 2 and Won 1;
    - S1's step form shows a lead count of 1 (N1, through its source).
19. **(R40)** A4: on `crm.lead`, filter `[]`, one root server action step. Lead L5 is an
    opportunity converted on 2026-03-01. Enrol L1 and L5 at T0. At T0 + 2 h, convert L1
    to an opportunity. At T0 + 1 day, move L1 to a won stage. Expected:
    - Enrolled 2; Converted 1 (L1; L5 converted before enrolment); Won 1;
    - conversion rate 50.00 %, win rate 50.00 %.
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

## Integrations

- **Email:** Community's outgoing mail queue and incoming gateway. Replies count only
  when they reach this database (References / In-Reply-To matching, RFC 5322). Opens
  depend on images loading and are approximate.
- **SMS:** Community's `sms` provider (IAP, or another provider module). Delivery
  reports and bounces depend on the provider's status callbacks. Clicks use Community's
  `/r/<code>/s/<sms id>` short links.
- **Links:** Community's `link_tracker` and automation_oca's click redirect.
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
- Features in the migration PR (Part 1). The optional improvement of section 1.5 is a
  separate upstream proposal.

## Open questions

1. **Getting `automation_oca` 19.0 into our CI.** Implementation sessions can reach only
   PyPI, the OCA wheelhouse and npm. `automation_oca` 19.0 is not on PyPI
   (`odoo-addon-automation-oca` stops at 18.0.1.0.5 on 2026-11-26), and #58 is not
   merged. Should the implementation wait for the merge and the release? Or will the
   maintainer pin #58's branch, or vendor it, in `distribution/`?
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
