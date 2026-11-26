---
module: marketing_journey
status: ready
spec_session: 74a9ea57-4ee4-4d21-a738-a56b612c57c1
date: 2026-11-24
---

# Marketing journeys: multi-step automated campaigns over CRM records

## Purpose

Marketing and sales teams want to follow up on leads, opportunities and contacts
automatically over days or weeks. For example: send a welcome email, send a reminder two
days later to people who did not open it, text people who clicked, and mark leads that
replied as hot. This module lets an Email Marketing user build that sequence once, as a
**journey**. The journey picks its audience with a filter on a target model, and it
contains a tree of **steps** (email, SMS, server action or wait). Each step is triggered
by time or by how the person reacted to the step before it. The module enrols records,
tracks each one's progress, runs due work from scheduled jobs, and reports what was
sent, opened, clicked and replied, and what converted.

It builds on Odoo Community 19.0's Email Marketing (`mass_mailing`), its SMS bridge
(`mass_mailing_sms`), `utm` and CRM (`crm`, `mass_mailing_crm`). Messages are sent, and
opens, clicks, replies and bounces are tracked, by those modules' existing machinery
(`mailing.mailing`, `mailing.trace`, `link.tracker`). This module adds the journey
structure, the per-record state, the scheduling and the reporting.

The module name follows `standards/naming.md`. `marketing_journey` is the name that
standard gives as its example. It is not an Odoo Enterprise app name, and no module of
that name exists in Community 19.0 or in the OCA repositories checked (see the sources
file).

"(our design)" marks behaviour that no allowed source prescribes and that this spec
chose. The whole data model and UI are our design. The public user documentation was
used only to learn what kind of feature this is (a target and filter, a tree of
activities, time and email-reaction triggers, expiry, per-activity filter, test runs,
start and stop, per-activity statistics). No wording, labels or screen layout were taken
from it.

### Terms used in this spec

| Term                | Meaning                                                                                                                                                                                      |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Journey             | One automated campaign: a target model, an entry filter, a tree of steps, and its participants.                                                                                              |
| Target model        | The model whose records go through the journey, e.g. `crm.lead`, `res.partner`, `mailing.contact`.                                                                                           |
| Step                | One node of the journey's tree: what to do (email, SMS, server action, wait) and when (trigger, delay, expiry).                                                                              |
| Root step           | A step with no parent; it starts from the participant's enrolment.                                                                                                                           |
| Child / parent step | A child step's trigger refers to its parent step's outcome.                                                                                                                                  |
| Participant         | One record of the target model enrolled in one journey.                                                                                                                                      |
| Run                 | One step for one participant: its status, its planned and executed times, and the message trace it produced.                                                                                 |
| Trace               | Community's `mailing.trace` record for one sent email or SMS; it carries the sent, opened, clicked, replied and bounced information.                                                         |
| Positive trigger    | A trigger that fires when something happens: opened, clicked, replied, bounced.                                                                                                              |
| Negative trigger    | A trigger that fires when something did _not_ happen within the delay: not opened, not clicked, not replied.                                                                                 |
| Due                 | A run with status _Planned_ whose planned time is at or before now.                                                                                                                          |
| Test participant    | A participant created by the "Try on a record" action. Its runs are executed by hand, its messages are real but flagged as tests, and it is left out of all statistics and uniqueness rules. |

## Behaviour

### A. Journeys

- **R1.** The module adds a **Journeys** menu under the Email Marketing app's top menu.
  It opens a list and kanban of journeys, and the search panel filters by status.
  Members of `mass_mailing.group_mass_mailing_user` can create, edit, start, stop and
  archive journeys. Users without that group see neither the menu nor journey data (our
  design).
- **R2.** A journey has:
  - a name (required);
  - a target model (required). The choice is limited to models for which Email Marketing
    can send (`ir.model.is_mailing_enabled` is true; with CRM installed this includes
    `crm.lead`, `res.partner` and `mailing.contact`);
  - an entry filter, a domain on the target model, empty by default (all records);
  - an "include archived records" flag, off by default;
  - an optional "one participant per" field (deduplication field; see R22), a field of
    the target model. By default it is the target model's primary email field, if the
    model declares one (`email_from` for `crm.lead`, `email` for `res.partner` and
    `mailing.contact`);
  - a responsible user (default: the creator) and a company (default: the current
    company);
  - an optional goal filter, a domain on the target model, and a "stop the journey when
    the goal is reached" flag, on by default (section G);
  - a conversion window in days, an integer ≥ 0, default 30 (R50);
  - a UTM campaign (`utm.campaign`). It is created automatically when the journey is
    created, with the journey's name as its title, and it can be replaced by another
    existing campaign while the journey is a draft.
- **R3.** The journey form shows, next to the entry filter, how many records currently
  match it (with archived records included if the flag is set). A click opens the
  matching records in a list (our design).
- **R4.** Once a journey has at least one step, or has ever been started, its target
  model can no longer be changed. Trying to save such a change raises a user error
  saying the target model is locked (our design).
- **R5.** A journey has one of three statuses: **Draft**, **Running** and **Stopped**. A
  new journey is Draft. Only these transitions exist: Draft → Running (Start), Running →
  Stopped (Stop) and Stopped → Running (Start). A journey never goes back to Draft (our
  design).
- **R6.** **Duplicate** copies a journey's settings and its steps, including copies of
  their email and SMS content, into a new Draft journey named "<original name> (copy)",
  with a new UTM campaign named after the copy. It copies no participants, runs or
  statistics (our design).
- **R7.** A journey can be archived only when it is not Running. A journey can be
  deleted only if it has no participants other than test participants. Otherwise
  deletion raises a user error suggesting archiving instead (our design).

### B. Steps

- **R8.** A step has:
  - a name (required);
  - a kind: **Email**, **SMS**, **Server action** or **Wait**;
  - an optional parent step, which must belong to the same journey;
  - a trigger (R9);
  - a delay: a whole number ≥ 0 and a unit (hours, days, weeks or months);
  - an optional expiry: a whole number ≥ 1 and a unit from the same list;
  - an optional step filter, a domain on the target model;
  - a sequence and an active flag.

  A non-integer or negative delay, or an expiry below 1, is refused when the step is
  saved.

- **R9.** The allowed triggers depend on the parent's kind (our design for the keys and
  labels):

  | Parent             | Allowed triggers (key: meaning)                                                                                                                                           |
  | ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | none (root step)   | `journey_start`: delay after the participant is enrolled                                                                                                                  |
  | Email step         | `after_step`: delay after the parent ran; `email_opened`; `email_not_opened`; `email_clicked`; `email_not_clicked`; `email_replied`; `email_not_replied`; `email_bounced` |
  | SMS step           | `after_step`; `sms_clicked`; `sms_not_clicked`; `sms_bounced`                                                                                                             |
  | Server action/Wait | `after_step`                                                                                                                                                              |

  Saving a step whose trigger does not fit its parent (or its lack of one) raises a user
  error. A step whose parent is changed to one of its own descendants raises a user
  error (no cycles).

- **R10.** A step with a negative trigger (`email_not_opened`, `email_not_clicked`,
  `email_not_replied`, `sms_not_clicked`) must have a delay of at least 1 hour, because
  the delay is the window in which the reaction is awaited. A delay of 0 is refused with
  a user error (our design).
- **R11.** If a step has an expiry and a trigger other than a positive one, the expiry
  must be longer than the delay (both converted to hours, a month counting as 30 days
  for this check only). Otherwise every run would expire before it is due, so saving is
  refused with a user error (our design).
- **R12.** **Email step.** When an Email step is created, the module creates a
  `mailing.mailing` record that the step owns. That record has mailing type email, the
  journey's target model as its recipients model, the journey's UTM campaign as its
  campaign, and the reply-to mode "replies go to the record's thread" where the target
  model has a thread, so that replies can be tracked. The step form shows the subject
  and a button that opens Community's mailing editor for the body. Deleting the step
  deletes the owned mailing only if no trace refers to it (our design).
- **R13.** **SMS step.** When an SMS step is created, it owns a `mailing.mailing` record
  of type SMS, set up as in R12. The step form shows the SMS text and Community's
  "include opt-out link" option (`sms_allow_unsubscribe`).
- **R14.** **Server action step.** It refers to one `ir.actions.server` whose model is
  the target model; the selection is filtered to those. Only members of
  `base.group_system` can set or change it, which matches Community's access rights on
  server actions. Other journey users see the action's name, read-only (our design).
- **R15.** **Wait step.** It has no content. It does nothing when it runs and exists so
  that its children can be timed from it.
- **R16.** Mailings owned by steps are hidden from the Email Marketing app's mailing
  list, kanban and calendar by default (a search filter can show them). They are never
  put in Community's mailing queue, so the mailing-queue cron never sends them.
  Community's send and schedule actions on them raise a user error saying they are sent
  by their journey. No statistics digest email (`kpi_mail_required`) is sent for them
  (our design). Community's "send a test" action stays available from the step.
- **R17.** A step's kind cannot change once the step has runs. A step that has runs in
  any status except _Cancelled_, or test runs only, cannot be deleted. It can be
  archived instead. Archiving a step cancels its runs in _Planned_ or _Waiting_ status
  with reason "step archived", does the same for all its descendant steps, and stops new
  runs being created for them. A step with child steps cannot be deleted until the
  children are deleted or moved (our design).
- **R18.** The journey form lists the steps depth-first: each parent is followed by its
  children, ordered by sequence, with names indented by depth. Each row shows the kind,
  a readable trigger summary and the counters of R52. Each row has a button to add a
  child step, which opens the step form with the parent filled in and the first allowed
  trigger chosen. The trigger summary reads like "2 days after 'Welcome' was not
  opened", "at enrolment" for a root step with no delay, or "1 hour after enrolment"
  (our design and wording).

### C. Starting and stopping

- **R19.** **Start** first checks the journey. It needs at least one active root step;
  every active Email step needs a subject and a non-empty body; every active SMS step
  needs a text; every active Server action step needs an action. If anything is missing,
  Start raises one user error that lists every problem by step name, and nothing
  changes. If the checks pass, the status becomes Running and enrolment (R21) runs at
  once.
- **R20.** **Stop** sets the status to Stopped. A Stopped journey enrols no one and
  executes no runs. Tracking events that arrive while the journey is Stopped are still
  recorded and still plan or cancel child runs (section F), so nothing is lost. When the
  journey is started again, runs that became due while it was stopped are executed by
  the next execution job, unless they have expired (R28) (our design).

### D. Enrolment

- **R21.** Enrolment happens on Start, when a user clicks **Sync now** on a Running
  journey, and every hour through a scheduled action (`ir.cron`) for all Running
  journeys. It searches the target model with the entry filter (including archived
  records if the flag is set). It creates a participant in state _Running_, with
  enrolment time = now, for each matching record that is not already a non-test
  participant of this journey, subject to R22.
- **R22.** Deduplication: if the journey has a deduplication field, a matching record is
  skipped when its normalised value equals the value of the record of an existing
  non-test participant of the journey (in any state), or of a lower-id record enrolled
  in the same batch. Values are normalised as follows: email-type fields through
  Community's `email_normalize` (falling back to lower-cased, trimmed text when it
  returns nothing); other text fields lower-cased and trimmed; many2one fields by id;
  other fields as stored. Records whose value is empty are never treated as duplicates
  (our design).
- **R23.** A record is a non-test participant of a journey at most once, even after its
  participation completed or was cancelled. Records are not re-enrolled (our design; see
  Open question 3).
- **R24.** For each new participant, the module creates one run in status _Planned_ for
  each active root step, with planned time = enrolment time + the step's delay.
- **R25.** A root step added, or un-archived, while a journey has participants: at the
  next enrolment pass, every participant in state _Running_ that has no run for that
  step gets one, with planned time = the time of that pass + the step's delay.
  Participants already in state _Completed_ or _Cancelled_ are not reopened (our
  design). Child steps added later apply only to parent runs that finish after the child
  step was added.

### E. Executing runs

- **R26.** A scheduled action runs every 15 minutes (our design). It executes the due
  non-test runs of all Running journeys, oldest planned time first. Journey managers can
  also click **Run due steps now** on a Running journey to do the same for that journey
  only.
- **R27.** A run is executed at most once. If the execution job runs twice at the same
  time, or a user clicks Run due steps now while the job runs, no run is sent or acted
  on twice (our design; the implementation locks runs or claims them with a status
  update).
- **R28.** **Expiry.** A run's expiry time is set when the run is created, and only if
  its step has an expiry. It is the step's expiry counted from the run's _reference
  time_: the enrolment time for root steps, and the parent run's execution time for
  every other trigger, including positive ones. When the job finds a due run past its
  expiry time, it sets the run to _Cancelled_ with reason "expired" and does not execute
  it. A positive-trigger run whose event arrives after its expiry time is cancelled in
  the same way when the event arrives (our design).
- **R29.** **Deleted record.** If the participant's record no longer exists when a run
  is due, the run is cancelled with reason "record deleted". The participant becomes
  _Cancelled_ and all its other _Planned_ or _Waiting_ runs are cancelled with the same
  reason.
- **R30.** **Filters.** A run executes only if, at that moment, the participant's record
  matches all of these: the journey's entry filter, the step filters of all the step's
  ancestors, and the step's own filter. Archived records count only if the journey
  includes them. If the record does not match, the run's status becomes _Filtered out_
  and no child runs are created from it.
- **R31.** **Email.** The due runs of one Email step are sent together through the
  step's owned mailing, with Community's mass-mail sending for the participants'
  records. Each resulting trace is linked to its run. Once the email has been handed
  over (trace created and not cancelled or failed), the run becomes _Done_ with
  execution time = now. If Community cancels or fails the email when it is created
  (blocklisted address, opted out, missing or invalid email), the run becomes _Failed_,
  with the trace's failure type as its reason, and no child runs are created.
- **R32.** Community's exclusions apply to journey emails and SMS exactly as they do to
  an ordinary mailing of the same model: the blocklist, opt-outs and the mailing's
  exclusion-list setting. Community's "already sent by this mailing" check, though, MUST
  NOT cancel the message of a participant that has no earlier run of this step. Two
  participants sharing an address, which is possible when deduplication is off, both get
  the message (our design).
- **R33.** **SMS.** It works like R31, through the step's owned SMS mailing and
  Community's mass SMS sending. A missing or badly formatted number, a blocklisted
  number or an opt-out makes the run _Failed_, with the trace's failure type as its
  reason.
- **R34.** **Server action.** The step's server action runs once per participant record,
  with context `active_model` = target model, `active_id` = the record id and
  `active_ids` = [that id], under the scheduled action's user (the superuser). Each run
  executes inside its own savepoint. If the action raises an exception, its changes are
  rolled back, the run becomes _Failed_ with the exception message (truncated to 2000
  characters) as its reason, and the other runs in the batch still execute. Otherwise
  the run becomes _Done_.
- **R35.** **Wait.** The run becomes _Done_ immediately.
- **R36.** **Child runs.** When a run becomes _Done_, the module creates one run for
  each active child step:
  - `after_step` and negative triggers: status _Planned_, planned time = parent
    execution time + delay;
  - positive triggers: status _Waiting_ (for the event), no planned time.

  Children of _Failed_, _Filtered out_ or _Cancelled_ runs are never created.

- **R37.** **Completion.** A participant whose runs are all in a final status (_Done_,
  _Failed_, _Filtered out_ or _Cancelled_) becomes _Completed_, with a completion time.
  This is checked after every status change of its runs. A participant that still has a
  _Waiting_ run with no expiry stays _Running_ for as long as the journey runs (our
  design).
- **R38.** A participant can be removed by hand. **Remove from journey** on the
  participant cancels its _Planned_ and _Waiting_ runs with reason "removed by a user"
  and sets the participant to _Cancelled_. The record is not enrolled again (R23).

### F. Reactions (tracking events)

Events are detected by Community's existing tracking, which this module does not
re-implement: the open pixel and the click and reply handling that mark a trace opened,
the link-click redirect that records `links_click_datetime`, the incoming-mail
References matching that marks a trace replied, the bounce handling that marks it
bounced, and SMS delivery reports. Community counts a click or a reply as an open too.
The module reacts to these changes on traces linked to runs, in the same transaction as
the tracking update, not in a later job.

- **R39.** **Email opened** (trace first becomes opened or replied): the run's _Waiting_
  child runs with trigger `email_opened` become _Planned_, with planned time = event
  time
  - delay. Its _Planned_ child runs with trigger `email_not_opened` become _Cancelled_
    with reason "reaction received".
- **R40.** **Email clicked** (the trace's first recorded click): `email_clicked`
  children are planned as in R39 and `email_not_clicked` children are cancelled. Because
  Community also marks the trace opened, R39 applies too.
- **R41.** **Email replied** (trace first becomes replied): `email_replied` children are
  planned and `email_not_replied` children are cancelled. R39 applies too.
- **R42.** **Email bounced** (trace becomes bounced): `email_bounced` children are
  planned. All of the run's still-_Planned_ negative-trigger children, and all its
  still-_Waiting_ opened, clicked or replied children, become _Cancelled_ with reason
  "not delivered". The run's own status stays _Done_.
- **R43.** **Email failed after hand-over** (the trace becomes failed when the outgoing
  mail server refuses it): the run's _Planned_ negative-trigger children and _Waiting_
  positive-trigger children are cancelled with reason "not delivered". `after_step`
  children are not affected. The run stays _Done_, and its trace status shows the
  failure (our design).
- **R44.** **SMS clicked** (a click recorded on the SMS trace through Community's SMS
  short link): `sms_clicked` children are planned and `sms_not_clicked` children are
  cancelled.
- **R45.** **SMS bounced** (the SMS trace becomes bounced, which Community does for
  delivery errors of the bounce class, e.g. invalid destination): `sms_bounced` children
  are planned, and `sms_not_clicked` and `sms_clicked` children are cancelled with
  reason "not delivered".
- **R46.** **Negative triggers.** A `*_not_*` run that reaches its planned time while
  still _Planned_ means the reaction did not come. It executes like any other due run
  (R26 to R36).
- **R47.** Each kind of event acts on a run only once. A second open or click on the
  same trace plans no new runs and changes nothing.
- **R48.** Events on traces whose run is in a final status other than _Done_, or whose
  participant is _Cancelled_, are ignored by the journey. Community still records them
  on the trace.
- **R49.** Events on test traces (section H) act on the test participant's runs in the
  same way.

### G. Goals and conversions

- **R50.** If a journey has a goal filter, the hourly enrolment job also checks
  conversions. A non-test participant that is not yet converted, and that is either
  _Running_ or _Completed_ less than the journey's conversion window ago, is marked
  converted (conversion time = now) when its record matches the goal filter. Archived
  records count only if the journey includes them. **Sync now** runs the same check.
- **R51.** If "stop when the goal is reached" is set, converting a _Running_ participant
  cancels its _Planned_ and _Waiting_ runs with reason "goal reached" and sets the
  participant to _Completed_.
- **R52.** **Per-step counters.** Shown in the step rows of the journey form, these
  count non-test runs only:
  - _Planned_ (runs in Planned or Waiting status), _Done_, _Filtered out_, _Failed_ and
    _Cancelled_;
  - Email steps also show Sent, Opened, Clicked, Replied and Bounced; SMS steps also
    show Sent, Clicked and Bounced;
  - every step shows Conversions.

  Definitions, over the traces of the step's non-test runs:
  - Sent = traces with a sent time;
  - Opened = traces in status opened or replied;
  - Clicked = traces with a click time;
  - Replied = traces in status replied;
  - Bounced = traces in status bounced;
  - Conversions = converted participants whose run of this step is _Done_ with an
    execution time at or before their conversion time.

  Rates: opened, clicked and replied are shown as a percentage of (Sent − Bounced);
  bounced as a percentage of Sent. Rates have two decimals, and a rate whose denominator
  is 0 is shown as 0 (our design).

- **R53.** Clicking a counter opens the matching runs in a list view, which shows the
  record, status, planned and execution times, reason and trace status.
- **R54.** **Journey totals.** Buttons on the journey form (smart buttons) show:
  participants by state (Running, Completed, Cancelled); converted participants and the
  conversion rate (converted ÷ non-test participants, as a percentage); the link clicks
  of the journey's UTM campaign; the number of tests; and, when CRM is installed, the
  number of leads and opportunities whose UTM campaign is the journey's campaign,
  archived ones included. Leads created from replies to journey emails get that campaign
  through Community's reply handling. Each button opens the matching records.
- **R55.** A **Journeys › Reporting** menu offers a run analysis (pivot, graph and list
  over runs, grouped by journey, step, kind, status and execution date) and a
  participant analysis (pivot, graph and list, grouped by journey, state and converted).
  Both leave out test data by default, through a default filter.
- **R56.** The participant form shows the record (a link that opens it), the state, the
  enrolment, completion and conversion times, and every run in time order: step, kind,
  status, reason, planned, executed and expiry times, plus the trace status and the
  opened, clicked and replied times where there is a trace.

### H. Trying a journey on one record

- **R57.** **Try on a record**, available on journeys in any status, opens a wizard
  asking for one record of the target model. Confirming it creates a test participant
  for that record and one _Planned_ run, planned for now, for each active root step. The
  journey's form then shows the test participant (our design).
- **R58.** The execution job never executes test runs. On the test participant's form,
  each _Planned_ or _Waiting_ run has a **Run now** button. It executes the run
  immediately, ignoring its planned time and its expiry, but applying the filters (R30).
  Child runs are then created as in R36, and events on the test messages plan and cancel
  children as in section F (our design).
- **R59.** Test emails and SMS are really sent to the record's address or number. Their
  traces are flagged as tests (Community's `is_test_trace`). Test participants, their
  runs and their traces are left out of every counter and report in section G, of
  deduplication (R22) and of the at-most-once rule (R23). The same record can be tried
  several times.
- **R60.** **Stop test** on a test participant cancels its _Planned_ and _Waiting_ runs
  with reason "test stopped" and sets the participant to _Cancelled_. Deleting a journey
  deletes its test participants.

### I. Access and data safety

- **R61.** Members of `mass_mailing.group_mass_mailing_user` can read and write journeys
  and steps (except the server action field of R14), read participants and runs, and use
  Remove from journey, Try on a record, Run now and Stop test. Only the module's
  scheduled actions and its business methods create or change runs and participants; a
  user cannot edit a run's status by hand (our design).
- **R62.** The enrolment, conversion and execution jobs run as the superuser, as
  Community's scheduled actions do. Journeys therefore see every record that matches
  their filters, regardless of record rules (our design; see Open question 5).
- **R63.** Each journey email or SMS uses the mail server, sender and reply-to of its
  owned mailing, and Community's usual unsubscribe link and headers apply to it.

## Data

All model and field names here are proposals (our design). The implementer may rename
them within `standards/naming.md`, but must keep the meanings.

**`marketing.journey`** (inherits `mail.thread` for a change log):

- `name`; `active`; `state` (draft / running / stopped);
- `model_id` (m2o `ir.model`, limited to mailing-enabled models); `model_name`
  (related);
- `domain` (char, entry filter); `include_archived` (bool); `dedupe_field_id` (m2o
  `ir.model.fields` of the target model, optional);
- `user_id`; `company_id`; `utm_campaign_id` (m2o `utm.campaign`, required);
- `goal_domain` (char, optional); `stop_on_goal` (bool, default true);
  `conversion_window_days` (int, default 30);
- `step_ids` (o2m); `participant_ids` (o2m);
- `last_sync_at` (datetime); `started_at` (datetime, first start);
- computed counters for R3, R54.

**`marketing.journey.step`**:

- `journey_id` (required, cascade); `name`; `active`; `sequence`;
- `kind` (email / sms / server_action / wait);
- `parent_id` (m2o self, same journey); `child_ids`; `depth` or a materialised path for
  depth-first ordering;
- `trigger` (selection, keys in R9);
- `delay_number` (int ≥ 0), `delay_unit` (hours / days / weeks / months);
- `expiry_number` (int, optional), `expiry_unit`;
- `domain` (char, step filter);
- `mailing_id` (m2o `mailing.mailing`, for email and sms);
- `server_action_id` (m2o `ir.actions.server`, for server_action);
- computed counters for R52.

**`marketing.journey.participant`**:

- `journey_id` (required, cascade); `res_model` (char); `res_id` (many2one reference);
  `record_name` (char, stored at enrolment for display after the record is deleted);
- `state` (running / completed / cancelled); `is_test` (bool);
- `enrolled_at`, `completed_at`; `converted` (bool), `converted_at`;
- `run_ids` (o2m);
- a uniqueness rule: (`journey_id`, `res_model`, `res_id`) is unique among rows with
  `is_test` = false (R23).

**`marketing.journey.run`**:

- `participant_id` (required, cascade); `step_id` (required); `journey_id` (related,
  stored); `is_test` (related, stored);
- `parent_run_id` (m2o self);
- `status` (planned / waiting / done / failed / filtered_out / cancelled);
- `reason` (text: failure message or cancellation reason);
- `planned_at`, `expires_at`, `executed_at`;
- `trace_id` (m2o `mailing.trace`, for email and sms);
- flags recording that the opened, clicked, replied and bounced events have been handled
  for this run (R47).

**Extensions of Community models:**

- `mailing.mailing`: `journey_step_id` (m2o `marketing.journey.step`), used to hide
  owned mailings and block their manual sending (R16) and to skip the same-mailing
  duplicate check for journey sends (R32).
- `mailing.trace`: `journey_run_id` (m2o `marketing.journey.run`, indexed). The tracking
  setters (`set_opened`, `set_clicked`, `set_replied`, `set_bounced`, `set_failed`) and
  the SMS tracker updates hand off to the journey logic of section F.

**Scheduled actions** (`ir.cron`, active by default):

- journey enrolment and conversion check: every hour (R21, R25, R50);
- run execution: every 15 minutes (R26).

**Dependencies:** `mass_mailing`, `mass_mailing_sms`, `mass_mailing_crm` (which brings
`crm`) and `utm`, all from Odoo Community 19.0 under LGPL-3. No OCA dependency (see
Integrations and Open question 1). The module's licence is LGPL-3.

## Acceptance tests

All tests freeze time. "T0" is 2026-03-02 09:00:00 UTC. Records, names and addresses are
fictional (`example.com` addresses, `+1 555 01xx` numbers). Email and SMS sending use
Community's mocks (`mail.tests.common.MockEmail` /
`mass_mailing.tests.common.MassMailCase`, `sms.tests.common.MockSMS` /
`mass_mailing_sms.tests.common.MassSMSCase`). Events use Community's gateway helpers on
those classes (`gateway_mail_trace_open`, `gateway_mail_trace_click`,
`gateway_mail_trace_reply`, `gateway_mail_trace_bounce`, `gateway_sms_click`,
`gateway_sms_bounce`) or the trace setters. "Run the executor" and "run the enroller"
mean calling the business methods behind the two scheduled actions.

"Sent" counters assume the outgoing mail queue has been processed (Community sets a
trace's sent time when the mail actually leaves).

Common fixture **F1**: three leads (`crm.lead`, type lead), stage "New":

- L1 "Ana Ruiz", `email_from` `ana@example.com`, phone `+1 555 0101`;
- L2 "Ben Ortiz", `email_from` `ben@example.com`, phone `+1 555 0102`;
- L3 "Cleo Marte", `email_from` `ANA@example.com` (duplicate of L1 by email), phone
  `+1 555 0103`.

Journey **J1** "Spring follow-up": target `crm.lead`, entry filter
`[('type', '=', 'lead')]`, deduplication field `email_from`, steps:

- S1 Email "Welcome", root, `journey_start`, delay 1 hour;
- S2 Email "Reminder", parent S1, `email_not_opened`, delay 2 days;
- S3 Server action "Mark hot", parent S1, `email_clicked`, delay 0 hours. Its server
  action sets `priority` = '3' on the lead;
- S4 SMS "Text nudge", parent S2, `after_step`, delay 1 day.

1. **(R2, R3)** Create J1 at T0 as a mass-mailing user. Expected: a UTM campaign titled
   "Spring follow-up" exists and is set on J1; the matching-records count shows 3.
2. **(R9, R10, R11)**
   - On J1, save a step with no parent and trigger `email_opened`. Expected: user error.
   - Save a child of S3 (server action) with trigger `email_clicked`. Expected: user
     error.
   - Save S2 with delay 0. Expected: user error.
   - Save S4 with delay 2 days and expiry 1 day. Expected: user error.
   - Set S1's parent to S2. Expected: user error (cycle).
3. **(R19)** Create J2 with target `crm.lead` and one Email step without a subject, and
   one Server action step without an action, then click Start. Expected: one user error
   naming both steps; J2 stays Draft and has 0 participants.
4. **(R21, R22, R24)** Start J1 at T0 with F1. Expected:
   - J1 is Running;
   - two participants exist, for L1 and L2; L3 is skipped as a duplicate of L1 (lowest
     id kept);
   - each participant has exactly one run, for S1, _Planned_ at T0 + 1 h.
5. **(R23, R21)** Continuing 4, run the enroller again at T0 + 10 min. Expected: still 2
   participants. Then create lead L4 `dan@example.com` and run the enroller. Expected: a
   third participant for L4, with its S1 run planned at T0 + 1 h 10 min.
6. **(R26, R31, R36)** Continuing 4 (without L4), run the executor at T0 + 30 min.
   Expected: nothing is sent. Run it at T0 + 1 h. Expected:
   - two emails are sent, to `ana@example.com` and `ben@example.com`, with S1's subject;
   - each S1 run is _Done_ with execution time T0 + 1 h and a linked trace whose
     `journey_run_id` is that run;
   - each participant has a _Planned_ S2 run at T0 + 1 h + 2 days and a _Waiting_ S3 run
     with no planned time.
7. **(R27)** Continuing 6, call the executor twice more at T0 + 1 h. Expected: no
   additional emails, and still exactly one trace per S1 run.
8. **(R39, R40, R41, R46)** Continuing 6, simulate a click by L1 on S1's link at T0 + 3
   h. Expected:
   - L1's S1 trace is opened and has a click time;
   - L1's S3 run is _Planned_ at T0 + 3 h, and L1's S2 run is _Cancelled_ with reason
     "reaction received".

   Run the executor at T0 + 3 h. Expected: L1 has priority '3' and L1's S3 run is
   _Done_. Run it at T0 + 1 h + 2 days. Expected: one "Reminder" email, to
   `ben@example.com` only; L2's S2 run is _Done_; L2 has a _Planned_ S4 run at T0 + 1
   h + 3 days. L2's S3 run is still _Waiting_, so L2 stays _Running_ (R37).

9. **(R47)** Continuing 8, simulate a second click by L1 at T0 + 4 h. Expected: no new
   run for L1, and the S3 run is unchanged.
10. **(R33, R44, R45)** Continuing 8, run the executor at T0 + 1 h + 3 days. Expected:
    one SMS sent to `+1 555 0102` with S4's text; L2's S4 run is _Done_. Then build J3
    with target `crm.lead`:
    - X1 SMS, root, delay 0;
    - X2 Wait, child of X1, `sms_clicked`;
    - X3 Wait, child of X1, `sms_bounced`.

    Enrol L1 and L2, and run the executor. Then simulate an SMS click for L1 and an SMS
    bounce (error code `invalid_destination`) for L2. Expected:
    - L1's X2 run is _Planned_ and its X3 run is still _Waiting_;
    - L2's X3 run is _Planned_ and its X2 run is _Cancelled_ with reason "not
      delivered".

11. **(R42)** J4: target `crm.lead`. E1 Email, root, delay 0; E2 Wait, child
    `email_bounced`, delay 0; E3 Email, child `email_not_opened`, delay 1 day; E4 Wait,
    child `email_opened`. Enrol L2 and run the executor at T0. Simulate a bounce of L2's
    E1 email at T0 + 5 min. Expected:
    - E2's run is _Planned_ at T0 + 5 min;
    - E3's run is _Cancelled_ ("not delivered");
    - E4's run is _Cancelled_ ("not delivered");
    - after running the executor at T0 + 5 min, L2's participant is _Completed_.
12. **(R31, R32)** J8: target `crm.lead`, root Email step G1 (delay 0) with a child Wait
    step G2 (`after_step`, delay 0). Add `ben@example.com` to Community's blocklist
    (`mail.blacklist`), enrol L2 and run the executor at T0. Expected: no email is sent;
    L2's G1 run is _Failed_ with the blocklist failure type as its reason; no G2 run
    exists; the participant is _Completed_. Separately, J5: target `crm.lead`, one root
    Email step, deduplication field empty. Start it with F1 (L1, L2 and L3 enrolled) and
    run the executor. Expected: three emails are sent, including both `ana@example.com`
    and `ANA@example.com` (no duplicate cancellation).
13. **(R30)** Continuing 6, before T0 + 1 h + 2 days, change L2's `type` to opportunity.
    Run the executor at T0 + 1 h + 2 days. Expected: L2's S2 run is _Filtered out_, no
    email is sent to L2, and no S4 run is created for L2.
14. **(R28)** J6: root Email F1 delay 0; child Wait F2 `email_opened`, delay 0, expiry 1
    day. Enrol L1 and run the executor at T0. Expected: F2's run is _Waiting_ with
    expiry time T0 + 1 day. Simulate an open at T0 + 2 days. Expected: F2's run is
    _Cancelled_ with reason "expired", and L1's participant is _Completed_.
15. **(R29)** Continuing 4, delete L2 at T0 + 10 min, then run the executor at T0 + 1 h.
    Expected: L2's S1 run is _Cancelled_ ("record deleted"); L2's participant is
    _Cancelled_; one email is sent (to L1).
16. **(R34)** J7: one Server action root step whose Python code raises an exception when
    `record.email_from == 'ben@example.com'` and otherwise writes `priority = '2'`.
    Enrol L1 and L2 and run the executor. Expected:
    - L1's run is _Done_ and L1 has priority '2';
    - L2's run is _Failed_, and its reason contains the exception message;
    - L2's priority is unchanged.
17. **(R50, R51, R52)** J1 with goal filter `[('priority', '=', '3')]`, stop-on-goal
    set. After step 8's first executor run at T0 + 3 h, run the enroller at T0 + 3 h 30
    min. Expected:
    - L1's participant is converted at T0 + 3 h 30 min and _Completed_;
    - S1's Conversions = 1, S3's Conversions = 1, S2's Conversions = 0;
    - J1's conversion rate is 50.00 %.
18. **(R52)** In J1 after step 8, with traces: L1 opened and clicked, L2 sent and not
    opened. Expected counters for S1: Sent 2, Opened 1 (50.00 %), Clicked 1 (50.00 %),
    Replied 0, Bounced 0, Done 2. Then simulate a reply by L2 to S1's email through
    Community's gateway reply helper. Expected: Opened 2, Replied 1.
19. **(R20)** Stop J1 at T0 + 30 min (after step 4). Run the executor at T0 + 2 h.
    Expected: nothing is sent. Start J1 at T0 + 2 h 10 min and run the executor.
    Expected: both S1 emails are sent.
20. **(R57, R58, R59, R60)** On a newly created Draft copy of J1 (same steps, F1), click
    Try on a record with L1. Expected:
    - a test participant with an S1 run, _Planned_ at now;
    - the executor sends nothing for it;
    - clicking Run now sends one email to `ana@example.com`, whose trace has
      `is_test_trace` set; the S2 and S3 test runs appear;
    - J1's counters stay all 0.

    Click Stop test. Expected: the test runs are _Cancelled_ ("test stopped"). Start J1:
    L1 is still enrolled as a normal participant.

21. **(R16)** After step 6, open Email Marketing › Mailings with the default filters.
    Expected: S1's and S2's mailings are not listed. Calling `action_put_in_queue` on
    S1's mailing raises a user error. Running Community's mass-mailing queue cron sends
    nothing for it.
22. **(R17, R38)** Archive S2 after step 6. Expected: both S2 runs are _Cancelled_
    ("step archived"), and no S4 run is ever created. Separately, click Remove from
    journey on L2's participant. Expected: its _Planned_ and _Waiting_ runs are
    _Cancelled_ ("removed by a user"), the participant is _Cancelled_, and running the
    enroller does not re-enrol L2.
23. **(R4, R7)** After step 4, change J1's target model to `res.partner`. Expected: user
    error. Delete J1. Expected: user error. Stop J1 and archive it. Expected: success.
24. **(R43)** J4 from test 11, with L1 instead of L2. Run the executor at T0, then mark
    L1's E1 trace failed (`gateway_mail_trace_fail`, failure type `mail_smtp`).
    Expected: E3 and E4 runs are _Cancelled_ ("not delivered"); the E1 run stays _Done_;
    E2's run stays _Waiting_.
25. **(R25)** After step 6, add a root Wait step S5 (delay 2 hours) to J1 at T0 + 1 h 30
    min and run the enroller. Expected: L1 and L2 each get an S5 run _Planned_ at T0 + 3
    h 30 min.
26. **(R6)** Duplicate J1 after step 6. Expected: a Draft journey "Spring follow-up
    (copy)" with four steps of the same kinds, triggers and parents; its email and SMS
    steps own new mailings (different ids from J1's), with the same subject and body; a
    new UTM campaign; no participants.
27. **Tour (R1, R2, R8, R12, R18, R19):** As a mass-mailing user, open Email Marketing ›
    Journeys and create "Tour journey" on Lead/Opportunity. Add a root Email step
    "Hello", subject "Hello there", with a body set in the editor. On its row, add a
    child Wait step with trigger "not opened" and a 1-day delay. Click Start. Expected:
    the status shows Running, and the step list shows "Hello" with its child indented
    under it.
28. **Tour (R57, R58):** On a journey with one root Email step, click Try on a record,
    pick a lead, open the test participant and click Run now. Expected: the run shows
    _Done_.

## Integrations

- **Email:** Community's outgoing mail (SMTP through `ir.mail_server`) and incoming mail
  gateway (aliases and catch-all). Replies are detected only when they reach this
  database's mail gateway (RFC 5322 `References` / `In-Reply-To` matching against the
  trace's Message-ID, as Community already does). Opens are detected by Community's
  tracking pixel and are approximate: many mail clients block or pre-fetch images.
- **SMS:** Community's `sms` module and its configured provider (IAP or the Twilio
  bridge in 19.0). Delivery reports and bounces depend on the provider sending status
  callbacks.
- **Links:** Community's `link_tracker` short links (`/r/<code>/m/<trace>` for email,
  `/r/<code>/s/<sms>` for SMS).
- No new external protocol.

## Out of scope

- Ready-made journey templates (for example a double opt-in journey). They can be added
  later as data in a separate issue.
- WhatsApp, push, social or letter steps, or any channel other than email, SMS and
  server actions.
- Triggers other than those in R9: activity done, form submitted, page visited, record
  changed. (Record-change automation is Community's `base_automation`.)
- Branching on arbitrary conditions inside a step. Step filters (R30) are the only
  condition.
- A/B testing of journey emails. Community's A/B testing is not used for owned mailings.
- Re-enrolling a record that already went through a journey (R23).
- A visual drag-and-drop canvas editor. The step list of R18 is the editor.
- Per-recipient send-time optimisation, quiet hours and time zones. All times are server
  UTC.
- Migrating data from any other marketing automation product.

## Open questions

1. **Overlap with OCA `automation_oca` (OCA/automation, AGPL-3).** That module already
   gives multi-step workflows over any threaded model: email, server action and activity
   steps; timing; triggers on opened, not opened, replied, not replied, clicked, not
   clicked and bounced; filters; and a test wizard. Its 18.0 version is merged. For
   19.0, two migration pull requests (#54 and #58) were open and unmerged on 2026-11-24.
   It depends on `mail` and `link_tracker`, not on `mass_mailing`, and has no SMS steps.
   AGENTS.md says our own modules are "for what no open project covers yet". The
   maintainer should decide between:
   - (a) building `marketing_journey` as specified here: LGPL-3, on `mass_mailing`, with
     SMS and CRM conversions;
   - (b) helping finish the OCA 19.0 migration and writing a thin AGPL-3 bridge, e.g.
     SMS steps and `mailing.trace` reporting, on top of it.

   This spec assumes (a), because the issue asks for a module built on `mass_mailing`,
   `mass_mailing_sms` and `utm`.

2. **One module or two?** As specified, the module depends on CRM (`mass_mailing_crm`),
   so it cannot be installed without CRM even for journeys on contacts only. An
   alternative is a generic `marketing_journey` plus an auto-installed
   `marketing_journey_crm` for the lead counters of R54. Is the single module
   acceptable?
3. **Re-entry.** R23 never re-enrols a record. Should a journey have an option to let a
   record re-enter after its previous participation completed (e.g. "allow re-entry
   after N days")?
4. **Server action rights.** R34 runs server actions as the superuser, as Community's
   scheduled actions do, and R14 restricts choosing them to Settings administrators.
   Should they run as the journey's responsible user instead, so that record rules
   apply?
5. **Multi-company.** R62 enrols every matching record regardless of company. Should
   enrolment be limited to records of the journey's company (for models that have
   `company_id`)?
6. **Execution frequency.** 15 minutes (R26) is our choice. Hour-level delays therefore
   run up to 15 minutes late. Is that acceptable, or should "delay 0" runs be executed
   immediately (synchronously) when their parent finishes?
7. **Module name registry.** `standards/naming.md` asks for new names to be recorded in
   `docs/module-names.md`. That file does not exist yet, and spec sessions may only
   write `specs/`. The implementation PR (or the maintainer) should add the entry
   `marketing_journey`: "multi-step automated email/SMS/server-action journeys over CRM
   records".
