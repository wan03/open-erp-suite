---
module:
  automation_oca_goal, automation_oca_ab_test, automation_oca_send_time,
  automation_oca_template, automation_oca_whatsapp
status: ready
spec_session: 4809277a-9442-460e-ab47-8e3c08981001
date: 2026-12-29
---

# Campaign goals, conversions, A/B tests, send times, templates and WhatsApp steps for OCA automations (phase 2)

## Purpose

Phase 1 (`specs/automation_oca_mass_mailing.md`) gave marketing teams multi-step email
and SMS journeys on OCA's `automation_oca`, with traces, opt-out, CRM lead figures and
safe sending at volume. Phase 2 answers the questions those teams ask next: did the
journey reach its goal, and how much revenue followed it? Which of two messages works
better? Can messages arrive at a sensible hour in the customer's own time zone? Can a
proven journey be reused? Can a journey step send a WhatsApp template?

Users are the same as in phase 1: automation managers build automations, automation
users read them, Email Marketing and CRM users read the figures, and WhatsApp agents and
administrators run the WhatsApp gateway (`specs/mail_gateway_whatsapp_document.md`).

This spec covers issue #51. It adds five modules of ours. None changes `automation_oca`,
and none changes phase 1 behaviour (R1 to R3).

### Where phase 2 starts

The issue was blocked until three things were merged. All three are on `19.0` at
`b22a29b`:

- the phase 1 fixes of #32: commit `f9c0b08` (#57);
- the campaign email queue of #34: spec revision `b2105e0` (#53) and implementation
  `e736a2e` (#125), section G of the phase 1 spec (R47 to R56);
- WhatsApp phase 1 of #41: spec `efa75e3` (#62) and implementation `bd3ff6a` (#106),
  modules `mail_gateway_whatsapp_document` and `mail_gateway_whatsapp_crm`.

"Phase 1 R*n*" refers to a requirement of `specs/automation_oca_mass_mailing.md`. "WA
R*n*" refers to a requirement of `specs/mail_gateway_whatsapp_document.md`. Plain "R*n*"
refers to this spec.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"Provided by automation_oca" and "provided by phase 1" mark behaviour that already
exists and that the new modules rely on without re-implementing it.

### Terms used in this spec

The terms of the phase 1 spec (automation, step, participant, participant step, step
mailing, trace, step job, mail queue job, batch) keep their meaning. New terms:

| Term               | Meaning                                                                                                                                                                                  |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Goal               | What an automation wants its participants to do, written as a condition (section A). One per automation.                                                                                 |
| Goal record        | The record whose existence or state shows the goal: the participant's document itself (document goal), or a record of another model linked to it (related goal).                         |
| Goal time          | When a goal record reached the goal: the value of the goal's date field, or the time the module detected it when the goal has no date field.                                             |
| Goal hit           | A stored row saying "this participant reached the goal through this goal record at this goal time, for this amount". Our `automation.goal.hit`.                                          |
| Touch              | A message the automation sent to a participant: a trace (phase 1 R28, R19; R86 here) of one of the automation's step mailings, with its sent, open or click time.                        |
| Attribution window | The number of days after a touch during which a goal hit is credited to the automation (section B).                                                                                      |
| Reporting currency | The currency of the automation's company, or of the main company (`base.main_company`) when the automation has no company. All amounts of an automation are shown in it.                 |
| Variant            | One version of an A/B-tested email or SMS step: its own template and its own step mailing (section C). Variants are named A, B, C, D, E.                                                 |
| Held step          | A participant step of an A/B step in "pick a winner" mode that is kept back until the winner is known (R45).                                                                             |
| Sending window     | The days of the week and the hours of the day during which a step may run, in a time zone (section D).                                                                                   |
| Campaign template  | A stored, reusable description of an automation (steps, message templates, goal, A/B and timing settings) from which new automations are created (section E). Our `automation.template`. |
| WhatsApp send job  | The scheduled action of `automation_oca_whatsapp` that hands queued WhatsApp messages to Meta, after the step that queued them has been committed (R88).                                 |
| Fake Meta, G1, P1… | The test double and the common data of WhatsApp spec section 10.1, reused as is.                                                                                                         |

---

## 1. Modules

| Module                     | What it does                                                                     | `depends`                                                       |
| -------------------------- | -------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `automation_oca_goal`      | Goals, stop-on-goal, conversion and revenue figures, attribution windows (A, B). | `automation_oca_mass_mailing`                                   |
| `automation_oca_ab_test`   | A/B tests of email and SMS steps: split and winner selection (C).                | `automation_oca_goal`                                           |
| `automation_oca_send_time` | Sending windows and best-hour timing for steps (D).                              | `automation_oca_mass_mailing`                                   |
| `automation_oca_template`  | Campaign templates: save, share, create from, built-in examples (E).             | `automation_oca_ab_test`, `automation_oca_send_time`            |
| `automation_oca_whatsapp`  | The WhatsApp step kind, its traces, triggers, pacing and figures (F).            | `automation_oca_mass_mailing`, `mail_gateway_whatsapp_document` |

Common facts for all five (our design unless noted):

- Names follow `standards/naming.md`: OCA-style `automation_oca_<what>`, after what each
  does; none contains "Odoo" or equals an Odoo Enterprise app name. OCA/automation has
  only `automation_oca` on 16.0, 17.0 and 18.0 and nothing on 19.0 beyond PR #58, and
  PyPI has no `odoo-addon-automation-oca-<name>` package for any of these names (sources
  file, section 1). `automation_oca_whatsapp` is the name WA Q5 already chose.
- Licence **AGPL-3**: each extends AGPL-3 modules (`automation_oca`,
  `automation_oca_mass_mailing`, OCA's `mail_gateway*`), as phase 1 did (question Q19).
  Author "open-erp-suite contributors", development status Alpha, version `19.0.1.0.0`,
  `readme/` with DESCRIPTION.md, USAGE.md, CONTRIBUTORS.md (and CONFIGURE.md where
  named), tests in `tests/`, `CLEANROOM.md` naming this spec.
- No new Python library. No new external service: WhatsApp goes through phase 1 WA
  modules only.
- Every new user-visible string is ours, translatable, and gets a Spanish (`es`)
  translation, as the other modules of this repository have.
- Implementation order: goal, send time, A/B test, template, WhatsApp. The WhatsApp
  module needs none of the other four and may be done in parallel.
- `docs/module-names.md` needs one line per module (spec sessions may not write it; the
  implementation PRs add them, as for phase 1).

The dependency of `automation_oca_ab_test` on `automation_oca_goal` exists so that a
test can pick its winner by conversions or revenue (R50). The dependency of
`automation_oca_template` on the A/B and send-time modules exists so that built-in
templates can carry those settings (R74).

## 2. Rules for all phase 2 modules

- **R1.** **No change to `automation_oca`.** No file of `automation_oca` is changed or
  copied. All behaviour comes from inheritance of its models (and of phase 1's), as
  phase 1 does.
- **R2.** **No change to phase 1 behaviour.** An automation that uses no phase 2 feature
  (no goal, no A/B test, sending window "any time", no WhatsApp step) behaves exactly as
  under phase 1. Check: with all five modules installed, the whole test suite of
  `automation_oca_mass_mailing` passes unchanged, including tests 1 to 33 of the phase 1
  spec. Each module's own tests run with only that module (and its dependencies)
  installed, as `run-tests` does.
- **R3.** **Section G of phase 1 still holds.** Everything a phase 2 module does while a
  participant step runs (assigning a variant, checking a goal, moving a scheduled date,
  queueing a WhatsApp message, writing a trace) happens inside that step's savepoint
  (phase 1 R49, R50), in the batch that runs it (phase 1 R51). A cut-off or a failing
  step therefore leaves nothing half-done, and a rerun repeats nothing that was
  committed. No phase 2 code commits inside a step. Work that runs outside the step job
  (the goal job R16, the WhatsApp send job R88) commits through Community's
  `ir.cron._commit_progress` and never in test mode.
- **R4.** **Export and import.** automation_oca's JSON export (provided by
  automation_oca, extended for SMS by phase 1 R27) carries every phase 2 setting of the
  automation and its steps: goal (R18), A/B settings and variants with their templates
  (R58), sending window (R67) and WhatsApp steps (R97). An automation exported and
  imported into the same database gets the same settings. Imported A/B tests start fresh
  (no counts, no winner). An export file without phase 2 keys imports as phase 1 does.
- **R5.** **Rights.** Settings of goals, A/B tests, sending windows and WhatsApp steps
  are edited by automation managers (`automation_oca.group_automation_manager`), like
  the steps themselves. Figures follow R39. Campaign templates follow R78.
- **R6.** **Performance.** Every figure of this spec is computed with a number of SQL
  queries that does not depend on the number of participants, hits or traces (grouped
  reads or one SQL query per figure), as phase 1 R46 requires for its CRM figures.

---

## A. Goals and stop-on-goal (`automation_oca_goal`)

- **R10.** **Goal settings.** An automation has an optional goal. Its kind is:
  - **none** (default): no goal; nothing of sections A and B is shown or computed;
  - **document**: the participant's document reaches the goal when it matches a filter
    (domain) on the automation's model. Optional: a date or datetime field of that model
    that gives the goal time (for example `date_closed` on leads), and a numeric field
    that gives the amount (for example `expected_revenue`);
  - **related record**: a record of another model reaches the goal for the participant.
    Required: the model, a filter on it, a link field and a date or datetime field of
    that model (for example `date_order`). Optional: a numeric amount field (for example
    `amount_untaxed`).

  The link field is a many2one of the goal model. Its target is either the automation's
  model (the goal record points at the participant's document, for example
  `sale.order.opportunity_id` for an automation on leads), or `res.partner` when the
  automation's model is not `res.partner` and has a `partner_id` many2one to
  `res.partner` (the goal record points at the document's contact, for example
  `sale.order.partner_id` for an automation on leads). On an automation over
  `res.partner`, a link field to `res.partner` points at the participant itself. Other
  link fields are refused with a validation error. Matching is exact: a goal record of a
  company's contact person does not count for the company, and the reverse (our design).

  The goal also has: **stop when reached** (default on, R14), the attribution window in
  days (default 7, 0 to 365) and the attribution basis (default "sent") of R30.

- **R11.** **Hits.** A goal record gives a hit to a participant when:
  - the participant is not a test participant;
  - for a document goal: the document matches the goal filter. The search includes
    archived documents (`active_test=False`); the filter can exclude them;
  - for a related goal: the goal record matches the goal filter (archived included), its
    link field points at the participant's document (or the document's contact, R10),
    and its goal time is at or after the participant's creation time (enrolment);
  - for a document goal with a date field: the field is set and its value is at or after
    the enrolment. A document goal with a date field whose value is empty gives no hit;
  - the goal time is at or before the time of the check;
  - the participant is still tracked (R15).

  There is at most one hit per participant and goal record (a document goal gives at
  most one hit per participant; a related goal can give several, for example two
  orders). A hit, once created, is kept even if the goal record later stops matching,
  changes amount or is deleted (our design, Q5).

- **R12.** **Goal time.** A `datetime` field value is used as is (UTC). A `date` field
  value _d_ is taken as _d_ 23:59:59 UTC, so that a goal dated on the day of enrolment
  counts (our design). A document goal without date field has the time of the check that
  found it.
- **R13.** **Amount.** The hit's amount is the amount field's value on the goal record
  when the hit is created, in the reporting currency, rounded to that currency:
  - a `monetary` field is converted from the record's currency (its `currency_field`) to
    the reporting currency at the goal time's date, with Community's
    `res.currency._convert` (company of the automation, or the main company);
  - an `integer` or `float` field is taken as already in the reporting currency;
  - no amount field: amount 0.

- **R14.** **Stop when reached.** When a participant gets its first hit and the goal's
  "stop when reached" is on, all its participant steps in state `scheduled` (dated or
  waiting for an event) become `cancel` with automation_oca's `cancel()`, in the same
  transaction. Steps already `done`, `rejected`, `expired`, `error` or `cancel` keep
  their state. automation_oca then computes the participant as done. With "stop" off,
  hits are recorded and the journey goes on.

  In addition, a participant step whose participant has a hit (and whose automation has
  "stop" on) is never run: whatever path runs it (the step job, the run button, a step
  run at once, a child activated by an event), it becomes `cancel` instead, with no
  message, trace, activity or server action. The module checks hits before it runs a
  step: in the step job once per batch (one query per automation in the batch, R6),
  elsewhere once per step.

- **R15.** **Tracking period.** A participant is tracked while it is running (has a
  `scheduled` step), and after that until its latest participant step's `processed_on`
  plus the attribution window (R10) (our design, Q6). A participant whose journey ended
  more than that long ago is no longer checked and gets no new hit.
- **R16.** **When goals are checked.** Hits are looked for:
  - by a new scheduled action **"Automation: check goals"**, every hour, over the
    tracked participants of every automation that has a goal and is not in draft;
  - by a **"Check goals now"** button on the automation form (automation managers);
  - before a participant step runs (R14), for that step's participant only;
  - at enrolment (R17).

  The job processes one automation at a time and commits after each with
  `ir.cron._commit_progress(processed=<participants checked>)` (outside test mode). For
  one automation it uses a fixed number of queries, whatever the number of participants
  (R6): one search of the goal filter restricted to the tracked documents (document
  goal), or one search of the goal model restricted to the tracked documents or contacts
  and to goal times at or after the earliest tracked enrolment (related goal), then the
  per-participant rules of R11 in Python on the fetched values.

- **R17.** **Goal already met at enrolment.** For a document goal, a document that
  matches the goal filter when it is enrolled is marked **met at entry** (our design,
  Q7). Such a participant never gets a hit. If "stop when reached" is on, its steps are
  cancelled at enrolment, before any of them runs (so it gets no message). Met-at-entry
  participants are counted apart (R33). A related goal has no "met at entry": goal
  records dated before enrolment never count (R11).
- **R18.** **Export.** The goal kind, filters, model, link, date and amount fields (by
  `ir.model` and `ir.model.fields` external ids, as automation_oca exports `field_id`),
  "stop", window and basis are exported and imported (R4). Hits are not.
- **R19.** **Participant form.** The participant form shows whether the goal was
  reached, met at entry, the first goal time, and its hits (goal record, goal time,
  amount, attributed or not, credited step).

## B. Conversion and revenue figures, attribution

- **R30.** **Attribution.** A hit is **attributed** to the automation when the
  participant had a touch whose touch time is at or before the goal time and the goal
  time is at or before the touch time plus the attribution window (both ends included).
  The touch time depends on the basis (our design, Q3):
  - **sent** (default): the trace's sent time (`sent_datetime`), for traces whose status
    is not `bounce`, `error` or `cancel`;
  - **opened**: the trace's open time (`open_datetime`) for email and WhatsApp traces,
    and the click time for SMS traces (an SMS has no open);
  - **clicked**: the trace's click time (`links_click_datetime`, which Community keeps
    as the latest click).

  Touches are traces linked to the participant's own participant steps (phase 1
  `automation_record_step_id`) on step mailings of the automation (archived ones
  included). Test participants have no traces.

- **R31.** **Credit.** An attributed hit is credited to its **last touch**: the touch
  with the latest touch time that satisfies R30 (ties: the trace with the highest id).
  The hit stores the credited trace, participant step and step. Attribution and credit
  are computed when the hit is created and are not recomputed (our design, Q5).
- **R32.** **Revenue deduplication.** Within one automation, a goal record counts once
  in revenue figures, with the amount of its earliest hit (ties: lowest hit id), even if
  it gave hits to several participants (for example one order linked to two leads of the
  same contact).
- **R33.** **Automation figures** (shown on the automation form when it has a goal):
  - **Enrolled**: non-test participants;
  - **Met at entry**: participants marked so (R17);
  - **Reached**: participants with at least one hit; **reach rate** = Reached ÷
    (Enrolled − Met at entry);
  - **Attributed**: participants with at least one attributed hit; **conversion rate** =
    Attributed ÷ (Enrolled − Met at entry);
  - **Revenue**: sum of the amounts of all hits (R32); **attributed revenue**: the same
    over attributed hits only; both in the reporting currency.

  Rates are percentages with two decimals; a zero denominator gives 0.00 (as phase 1
  section D). Each figure opens the matching participants (or hits, for the revenue
  figures) in a list.

- **R34.** **Step figures** (step form of an email, SMS or WhatsApp step, when the
  automation has a goal): **Conversions** = participants with at least one attributed
  hit credited to this step; **Revenue** = attributed revenue of hits credited to this
  step (R32 applies within the step). A/B variants have their own (R53).
- **R35.** **Phase 1 figures stay.** The CRM figures of phase 1 (R39 to R42 there) and
  the mailing figures of phase 1 section D are unchanged and shown as before. Goal
  figures are shown in their own group, titled in our own words (for example "Goal and
  revenue").
- **R36.** **Hits list.** A menu entry under the automation menus lists all hits with
  filters (attributed, automation, step) and group by automation, step and month of goal
  time; it shows amounts in their reporting currency and sums them only when grouped by
  automation (our design; different automations may have different currencies).
- **R39.** **Who sees figures.** Counts and rates of R33 and R34 are shown to automation
  users. Revenue figures and the hit amounts are shown only to automation managers (our
  design, Q4). Hits are readable by automation users and writable by no one (the module
  writes them as superuser). A hit's goal record opens with the user's own rights.

## C. A/B tests of email and SMS steps (`automation_oca_ab_test`)

- **R40.** **Turning a test on.** An email or SMS step has an **A/B test** option (off
  by default). When it is turned on, the step gets variants:
  - **variant A** is the step itself: the step's template (`mail_template_id` or
    `sms_template_id`) and the step's step mailing (phase 1 R12) are variant A's;
  - variants **B** to **E** (at least one, at most four) each have their own template of
    the automation's model (mail templates for an email step, SMS templates for an SMS
    step) and their own step mailing, created as in phase 1 R12, with the same campaign
    and type, named and titled "<step name> [B]" and so on, and linked to the step.
  - every variant has a template; starting the automation (automation_oca's Start) with
    an A/B step whose variant has no template raises a user error naming the step and
    variant (our design, as phase 1 R16).

  The variants' step mailings follow phase 1 R13 to R15 (kept when they have traces,
  hidden, never sent by Community). WhatsApp, server action and activity steps have no
  A/B option (see "Out of scope").

- **R41.** **Modes.** An A/B step has a mode:
  - **split**: participants are shared among the variants at fixed percentages (each 1
    to 99, summing to 100; default equal shares, the remainder to A: 34/33/33 for three
    variants). No winner is picked automatically. This suits automations that enrol
    continuously;
  - **pick a winner** (default): a **test share** (default 20 %, 2 to 100) of the
    participants that reach the step during the test is shared equally among the
    variants; the others are held (R45) until a winner is chosen; then held and later
    participants all get the winner.

  In "pick a winner" mode the step also has a **decision**: **automatic after a test
  period** (default; period in hours or days, default 24 hours) or **manual**, and a
  **winner metric** (R50).

- **R42.** **Test start.** The test starts when the first participant step of a real
  participant of this step comes to run (R43). The step stores that time. In automatic
  mode the **decision time** is the start plus the test period.
- **R43.** **Assignment.** Each participant step of the step gets its variant (or is
  held) when it first comes to run, inside its savepoint (R3), and keeps it: a retry
  (provided by automation_oca) sends the same variant again. Test participants always
  get variant A and are not counted (our design). Assignment is deterministic (our
  design, Q8):
  - groups: the variants in order A, B, …, followed by "held" in "pick a winner" mode
    during the test. Shares: in split mode the variants' percentages; in "pick a winner"
    mode during the test, test share ÷ number of variants for each variant and 100 −
    test share for "held";
  - let _n_ be the number of participant steps of this step already assigned (variant or
    held, test participants excluded) plus one. The next participant step goes to the
    group with the largest value of _n_ × share ÷ 100 − (count already in that group);
    ties go to the earlier group in the order above;
  - participant steps that come to run together are assigned in the step job's order
    (scheduled date, then id; phase 1 R51);
  - after a winner is known, every participant step that comes to run gets the winner
    and is not counted in the groups.

  So with test share 20 and two variants (shares 10, 10, 80), the first ten participant
  steps go: held, held, held, A, held, held, B, held, held, held; after 100, exactly 10
  have A, 10 have B and 80 are held (acceptance test AB1). Two transactions never assign
  for the same step at the same time: the assigner locks the step's row first
  (`lock_for_update`), so a concurrent run waits (our design).

- **R44.** **Sending a variant.** A participant step assigned to a variant runs as phase
  1 runs an email or SMS step, with the variant's template and the variant's step
  mailing in place of the step's: the trace, its `mass_mailing_id`, the link trackers'
  UTM source, the unsubscribe links (phase 1 R44) and the SMS composer's `mailing_id`
  are the variant's. Grouped rendering (phase 1 R54) groups participant steps by step
  **and** variant: two variants never share a composer. Children, triggers and expiry
  are the step's, the same for every variant.
- **R45.** **Held steps.** A held participant step sends nothing and stays `scheduled`:
  - automatic decision: its scheduled date becomes the decision time, with a cron
    trigger for the step job at that time;
  - manual decision: its scheduled date is cleared, so it waits like a step waiting for
    an event (provided by automation_oca), until the winner is picked (R47).

  A held step's expiry (if any) is unchanged. Held steps are shown on the participant
  form with an indicator "Held for the A/B test" (our wording).

- **R46.** **Automatic decision.** The step job, before running due participant steps,
  decides every A/B step whose decision time has passed and which has no winner: it
  computes the winner metric for each variant over the traces of the variant's step
  mailing (test groups only: held steps have no traces) and picks the highest. Ties go
  to the earlier variant. If no variant has a sent message (every trace cancelled,
  bounced or in error, or none), variant A wins and the step records the reason "no
  results" (our design, Q9). The step stores the winner, the decision time and the
  metric values used. The held steps, due at the decision time, then run in the same
  call with the winner.
- **R47.** **Manual winner.** On an A/B step, an automation manager can pick any variant
  as winner ("Use this version" on the variant line), in both modes and at any time
  before a winner exists. This stores the winner and the time, sets the scheduled date
  of every held step to now, and triggers the step job for now. In split mode, picking a
  winner ends the split: later participant steps get the winner.
- **R48.** **Locking.** Once the test has started (R42), the variants (their number,
  order and templates' identity), the mode, the shares and the test share cannot be
  changed; trying raises a user error that says the A/B test has started. The test
  period and the metric can be changed until the decision; changing the period moves the
  decision time and the held steps' scheduled dates. Editing the _content_ of a
  variant's template is not prevented (it is a normal Community template) (our design,
  Q10). Turning the option off after the start is refused; a manager picks a winner
  instead.
- **R50.** **Winner metrics.** For each variant, over the traces of its step mailing,
  with phase 1 section D's definitions (Sent, Bounced, denominators Sent − Bounced):
  - email: **open rate** (default), **click rate**, **reply rate**;
  - SMS: **click rate** (default);
  - both, using `automation_oca_goal` (R30 to R32): **conversion rate** (participants
    with at least one attributed hit credited to a trace of this variant, ÷ (Sent −
    Bounced) of the variant) and **revenue** (attributed revenue credited to traces of
    this variant). These two are offered only when the automation has a goal.

  These follow Community's own A/B winner choices for mailings (open, click and reply
  ratio; leads, quotations, revenue in `mass_mailing_crm` and `mass_mailing_sale`)
  without reusing Community's per-mailing A/B fields, which belong to one-shot mailings.

- **R53.** **A/B figures.** The step form shows, per variant: participants assigned, the
  variant's mailing figures (phase 1 section D: sent, opened, clicked, replied, bounced
  and their rates for email; sent, clicked, bounced for SMS), its conversions and
  revenue (when the automation has a goal), and which variant currently leads on the
  chosen metric. It also shows the mode, test start, decision time, number of held steps
  and, once decided, the winner, how it was chosen (automatic, manual, no results) and
  when. Each figure opens the matching traces (Email Marketing users, as phase 1 R35).
- **R54.** **Step and automation figures.** Phase 1's step figures (phase 1 R36) for an
  A/B step count the traces of all its variants' step mailings. The automation figures
  (phase 1 R35) already count every step mailing of the automation, variants included.
  For steps without A/B, nothing changes (R2).
- **R58.** **Export.** The A/B option, mode, shares, test share, decision, period,
  metric and the variants with their templates (exported as phase 1 R27 and
  automation_oca do for templates) are exported and imported. Winner, test start and
  assignments are not (R4).

## D. Sending windows (`automation_oca_send_time`)

- **R60.** **Settings.** Every step (any kind; our design, Q20) has a **timing** option:
  - **any time** (default): phase 1 behaviour, nothing changes;
  - **within a sending window**: the step runs only on the chosen weekdays (default
    Monday to Friday) between a start hour and an end hour (default 09:00 and 17:00, in
    steps of 15 minutes, start before end, both within 00:00 to 24:00);
  - **best hour for the recipient**: as "within a sending window", but aiming at the
    hour of day at which the recipient has interacted most (R63).

  The time zone is the **recipient's** (default) or a **fixed** time zone chosen on the
  step. The recipient's time zone is the `tz` of the participant's document when the
  automation's model is `res.partner`, otherwise the `tz` of the document's `partner_id`
  when the model has one. When that is empty, the step's fixed time zone is used; its
  default is the time zone of the user who creates the step, else UTC (our design, Q11).

- **R61.** **Scheduling.** Whenever automation*oca computes a scheduled date for a
  participant step of a step with a window (at creation as a child or root, and at
  activation by an event; this includes record-date scheduling and negative "at once"
  delays), the date \_t* it computed is moved to the first moment at or after _t_ that
  is inside the window, in the time zone of R60: unchanged if _t_ is inside; otherwise
  the start hour of the next allowed day (today's start hour if _t_ is before it on an
  allowed day). Times are converted with the IANA time-zone database, so daylight saving
  changes are respected; a start hour that does not exist on a day (clocks jump forward)
  is taken as the first valid moment after it. A step moved into the future no longer
  runs "at once": it gets a cron trigger for its new date (automation_oca's own rule,
  `do_not_wait` only when the date is in the past).
- **R62.** **Check at run time.** When the step job, or a step run at once or activated
  by an event, is about to run a participant step of a step with a window, and the
  current time is outside the window, the step is not run: its scheduled date is moved
  as in R61 from now, and it gets a cron trigger (our design: covers late job runs and
  A/B held steps released outside the window). The run button of the participant form
  runs the step anyway: a person asked for it (our design, Q11). Waiting steps (no date)
  are not affected until they are activated.
- **R63.** **Best hour.** For "best hour for the recipient", the module looks at the
  recipient's interactions: the open times and click times of every Community trace
  (`mailing.trace`, any mailing, automation or not) of the participant's document (same
  model and id), in the 90 days before _t_. Each interaction is converted to the
  recipient's time zone; interactions in the same local hour of the same day count once
  (as Mautic's smart scheduling counts an interaction type once per hour). With at least
  3 counted interactions (our design, Q12), the best hour _h_ is the local hour that
  occurs most often (ties: the earliest hour). If _h_ lies within the window's hours,
  the date is moved to the first moment at or after _t_ that is inside the window and
  inside the hour _h_ (from _h_:00 to _h_:59:59) on an allowed day; that is, _t_
  unchanged when it already is, otherwise _h_:00 of the first allowed day where that is
  at or after _t_. Otherwise (fewer than 3 interactions, or _h_ outside the window), the
  window rule of R61 applies. R62 checks only the window, not the hour.
- **R64.** **What the user sees.** The step form shows the timing settings and a
  one-line summary in our own words, for example "Runs Monday to Friday, 09:00 to 17:00,
  in the recipient's time zone (fallback America/Santo_Domingo)". The participant step
  shows its scheduled date as before; a step moved by R61 or R62 shows "Moved to the
  sending window" (our wording) on the participant form.
- **R67.** **Export.** The timing settings are exported and imported (R4).

## E. Campaign templates (`automation_oca_template`)

- **R70.** **Templates.** A campaign template has: name, description (plain text,
  translatable), category (our own list: "Leads", "Contacts", "Customers", "Other"),
  target model (by technical name), the list of modules it needs (technical names), the
  content (the JSON of automation_oca's export as extended by the installed modules,
  R4), a "built-in" flag, an optional company, and active. Templates are shown in a
  gallery (kanban, grouped by category) and a list.
- **R71.** **Availability.** A template is offered only when its target model exists in
  the database and every module it needs is installed. Others are hidden from the
  gallery (they stay in the list, greyed, with the reason) (our design).
- **R72.** **Save as template.** On the automation form, "Save as template" (automation
  managers) asks for name, description and category, and stores the automation's export
  as a new template, with the modules that the content needs (the module of each step
  kind and setting used: for example `automation_oca_whatsapp` when it has a WhatsApp
  step). The automation is unchanged.
- **R73.** **New from template.** The automation menu's "New" offers "Start from a
  template" (the gallery) next to the usual blank form. Choosing a template asks for the
  automation's name (default: the template's name) and creates a new automation in
  **draft**, never started, with:
  - the template's filter, deduplication field, periodic flag, steps, triggers, delays,
    expiry, goal, A/B settings and timing settings;
  - **new copies** of every mail template, SMS template and server action the content
    describes, even if records with the same external id exist (our design: two
    automations made from one template never share a message to edit). Copies are named
    "<original name> (<automation name>)";
  - activity types reused by external id when they exist, else created (they are shared
    reference data, as automation_oca's import does);
  - WhatsApp templates found as R97 says; when none is found, the step keeps no template
    and the form shows which steps need one (starting is refused by R81);
  - a new automation campaign (phase 1 R10) and step mailings (phase 1 R12).

  The new automation's form opens.

- **R74.** **Built-in templates.** The module ships three templates (data, `noupdate`,
  built-in), written by us in English with Spanish translations, with their own mail and
  SMS templates (our wording; nothing taken from any other product):
  1. **"New lead follow-up"** (Leads; model `crm.lead`; needs no extra module). Filter
     `[("type", "=", "lead")]`, on demand. Steps:
     - N1 email "Thanks for your interest", `start`, 0 hours, sending window Monday to
       Friday 09:00 to 17:00 (recipient's time zone);
     - N2 SMS "Quick reminder", child of N1, `mail_not_open`, 3 days;
     - N3 server action "Raise priority", child of N1, `mail_click`, 0 hours, setting
       `priority` to "2";
     - goal: document, `[("won_status", "=", "won")]`, date field `date_closed`, amount
       `expected_revenue`, stop on, window 30 days, basis sent.
  2. **"Bring back quiet contacts"** (Contacts; model `res.partner`; no extra module).
     Filter `[("email", "!=", False)]`, on demand. Steps:
     - Q1 email "We miss you", `start`, 0 hours, A/B test, pick a winner, test share 20
       %, automatic after 2 days, metric click rate, variants A "We miss you" and B
       "Something new for you";
     - Q2 activity "Call the contact", child of Q1, `mail_reply`, 0 hours, type "Call";
     - no goal.
  3. **"Quotation follow-up"** (Customers; model `sale.order`; needs `sale`). Filter
     `[("state", "=", "sent")]`, on demand. Steps:
     - Q1 email "About your quotation", `start`, 2 days;
     - Q2 activity "Call about the quotation", child of Q1, `mail_not_reply`, 3 days;
     - goal: document, `[("state", "=", "sale")]`, no date field, amount
       `amount_untaxed`, stop on, window 14 days, basis sent.

  The texts of their messages are given in the "Data" section. Built-in templates cannot
  be edited or deleted (they can be archived and duplicated).

- **R75.** **Import and export of templates.** A template can be downloaded as a JSON
  file and uploaded into another database. The file is
  `{"format": "automation_template", "version": 1, "name": …, "description": …, "category": …, "model": …, "modules": […], "content": {…}}`.
  An upload with another `format` or `version` is refused with a user error (our
  design).
- **R78.** **Rights.** Automation users can see templates and create automations from
  them only if they can create automations (managers, in automation_oca). Managers
  create, edit, archive and delete non-built-in templates. Templates with a company are
  visible in that company only (multi-company record rule).

## F. WhatsApp steps (`automation_oca_whatsapp`)

This section makes WA spec section 12 (P2-R1 to P2-R7) precise. Where they differ, this
section wins; WA Q5 ("phase 2 as a separate module") is applied.

- **R80.** **The step kind.** The module adds the step kind **WhatsApp** (`step_type`
  `whatsapp`). A WhatsApp step has a **gateway** (a `mail.gateway` of type `whatsapp`)
  and a **template** (`mail.whatsapp.template`) of that gateway whose model is the
  automation's model, and an option **"create a contact for leads that have none"**
  (default off, R83). Only templates are sent: a WhatsApp step never sends free text, so
  the 24-hour window (WA R20 to R23) never blocks it.
- **R81.** **Starting.** Starting an automation raises a user error naming every
  WhatsApp step that has no gateway, no template, or a template whose state is not
  `approved`, and the automation stays in draft (our design, as phase 1 R16). A template
  that becomes paused, disabled or otherwise not approved later does not stop the
  automation: sends then fail as WA R29 and R51 say.
- **R82.** **Step mailing.** A WhatsApp step gets a step mailing as in phase 1 R12 to
  R15, with `mailing_type` **`whatsapp`** (added to Community's selection by this
  module) and the UTM medium named "WhatsApp", found or created by name with Community's
  `utm.mixin._find_or_create_record` (so that it is the same medium that
  `mail_gateway_whatsapp_crm` creates when both are installed). Mailings of type
  `whatsapp` are hidden from Email Marketing and SMS Marketing menus and views, and
  their form shows only their name, campaign, medium, source and the WhatsApp figures of
  R95 (our design, Q16). Phase 1 R14 (Community never sends a step mailing) applies to
  them unchanged.
- **R83.** **Running a WhatsApp participant step** (real participant). Inside the step's
  savepoint, and without any call to Meta:
  1. the contact and number are chosen as WA R11 chooses them for the document composer
     (the document itself for `res.partner`, else its contact; the contact's link on the
     gateway, else the document's phone fields, else the contact's phone; normalised to
     E.164). When the document is a lead with no contact and the step's option is on, a
     contact is created with Community's
     `crm.lead._handle_partner_assignment( create_missing=True)`, as WA R62 does; with
     the option off, the send is blocked (R84);
  2. the send is checked as WA R12 and R34 check it in the composer: valid number, a
     contact, consent under the gateway's policy (WA R32), marketing stopped, an
     authentication template to a BSUID-only user (WA R9);
  3. if it is not blocked: the contact link and conversation are created if missing (WA
     R13), the rendered template (WA R26, R27) is posted on the document as WA R10 posts
     it, as a document message and a conversation message with their two gateway
     notifications, authored by the step's author (`mail_author_id`, provided by
     automation_oca), and the conversation's document link is set (WA R41). Both
     notifications are in state **`ready`** and marked queued for the WhatsApp send job;
     one trace (R86) is created, status `outgoing`;
  4. the participant step becomes `done` and its children are created (provided by
     automation_oca), whether the send was queued or blocked.

  The step runs as superuser on the WhatsApp side, so an automation manager needs no
  WhatsApp agent rights (as phase 1 R19 does for SMS).

- **R84.** **Blocked sends.** A blocked send posts no message and calls no API. Its
  trace is born `cancel` with a failure type and the block reason as failure reason:
  `whatsapp_number_missing` (no number), `whatsapp_number_format` (number cannot be
  normalised), `whatsapp_no_contact` (no contact, R83), `whatsapp_no_consent` (no opt-in
  where needed), `whatsapp_opt_out`, `whatsapp_marketing_stopped`, `whatsapp_bsuid`
  (authentication template, BSUID only). The reasons are WA R34's and WA R9's texts. The
  participant step is `done` and its `after_step` children are created, as phase 1 R20
  does for blocked SMS (our design).
- **R85.** **Test participants** send nothing, post nothing and create no trace; their
  WhatsApp participant step becomes `done` and its children are created (as phase 1
  R22).
- **R86.** **Trace.** Each queued or blocked send creates exactly one `mailing.trace`
  with `trace_type` **`whatsapp`** (added by this module), the participant's model and
  document, the step mailing, the participant step (phase 1
  `automation_record_step_id`), the number in E.164 (`sms_number`, Community's number
  field on traces, or a field of our own with the same meaning), and a link to the
  conversation notification. When Meta accepts the message, the trace's `message_id`
  holds the wamid. A retry of the participant step (provided by automation_oca) creates
  one more trace.
- **R87.** **Exactly once.** No WhatsApp message is handed to Meta inside a participant
  step's transaction. A cut-off at any point of the step job therefore leaves each
  WhatsApp participant step either `scheduled` with no message, notification or trace,
  or `done` with exactly one of each (as phase 1 R49 for emails). The WhatsApp send job
  (R88) commits after each message it hands to Meta, so only a cut-off between Meta's
  answer and that commit can send one message twice, as with Community's mail queue
  (phase 1 R55); USAGE.md says so.
- **R88.** **The WhatsApp send job.** A new scheduled action **"Automation: send
  WhatsApp messages"** runs every minute and is triggered for now by any transaction
  that queued a WhatsApp message (once per batch, as phase 1 R48 does for the mail
  queue). It takes queued conversation notifications in queue order (oldest first, then
  id) and, for each, within the pacing of R89:
  - hands it to Meta through WA phase 1's delivery (the same request as WA R10, with WA
    R9's recipient field), which checks consent again at that moment (WA R34): if it is
    now blocked, the notification becomes an exception with that reason and the trace
    `cancel` with the failure type of R84;
  - on acceptance, both notifications become `sent` with the wamid (as WA R10), and the
    trace becomes `pending` (Community's label "Sent") with `sent_datetime`;
  - on a refusal, both notifications get WA R53 and R54's failure, temporary errors are
    retried by WA R55's retry job, and the trace is `error` (or `bounce` for error code
    131026, "not a WhatsApp user") with failure type `unknown` and Meta's reason; while
    a retry is planned the trace stays `outgoing`; R38 and R29 of the WA spec apply;
  - commits after each message (outside test mode), with
    `ir.cron._commit_progress(processed=1)`.

  It stops when no queued message is left, when pacing holds the rest (it then triggers
  itself for the moment the pacing frees up), or after a time budget of 50 seconds, then
  triggers itself for now (as phase 1 R52; our design).

- **R89.** **Pacing** (Meta's throughput and messaging limits, WA spec section 3.3).
  Each WhatsApp gateway gets two settings (on its "WhatsApp" page, WA R59a), used only
  by this job:
  - **automation messages per minute** (default 60, minimum 1): the job hands a message
    to Meta only while fewer than this many automation messages of the gateway were
    handed to Meta in the 60 seconds before now (a message handed exactly 60 seconds ago
    no longer counts);
  - **new recipients per 24 hours** (default 250, Meta's starting messaging limit; 0 =
    no limit): the job hands a message to a recipient whose service window is closed (WA
    R20) only while fewer than this number of distinct conversations received a
    window-closed automation message from this gateway in the 24 hours before now (same
    boundary rule). Others stay queued, not failed, and are retried when the count
    allows (our design).

  Messages blocked by pacing keep their queue position.

- **R90.** **Statuses.** WA R50's status updates also update the trace of a notification
  whose wamid they carry, never moving it backwards (`pending` < `sent` < `open` <
  `reply`; a failure moves any of them to `error` or `bounce`):
  - `sent`: no change (already `pending`);
  - `delivered`: `sent` (Community's label "Delivered");
  - `read`: `open`, with `open_datetime` = the status time, the first time only;
  - `failed`: `error` (or `bounce` for 131026) with Meta's reason, as R88.

- **R91.** **Replies.** An incoming WhatsApp message (WA R42 and R45) marks as `reply`,
  with `reply_datetime` = the message time, the trace of the automation message it
  quotes (`context.id` equals the trace's wamid, including template quick-reply
  buttons), or, when it quotes none, the most recent WhatsApp automation trace of the
  same conversation that Meta accepted in the 72 hours before the message (our design,
  Q14). A trace already `reply` is not changed. A reply also counts as a read: if the
  trace had no `open_datetime`, it gets the message time.
- **R92.** **Triggers** under a WhatsApp parent (and refused under any other parent, and
  email and SMS triggers refused under a WhatsApp parent, by automation_oca's parent
  check, as phase 1 R17):
  - `whatsapp_read` (the message was read, including by a reply), `whatsapp_replied`,
    `whatsapp_failed` (Meta refused the message, synchronously or by a failed status,
    after any planned retry; or it was blocked at send time): they wait for their event
    and are activated at the event time plus the delay (automation_oca's activation);
    they allow an expiry;
  - `whatsapp_not_read`, `whatsapp_not_replied`: scheduled at the parent's execution
    time plus the delay; when due, they execute only if the parent's trace has no read
    (respectively no reply) and its status is not `cancel`, `error` or `bounce`;
    otherwise they become `rejected` (as phase 1 R23); no expiry;
  - when the parent's message is read, its waiting `whatsapp_failed` children become
    `rejected`; when it fails or is blocked, its waiting `whatsapp_read` and
    `whatsapp_replied` children become `rejected` (as phase 1 R24, R25).

  A send blocked in the step itself (R84) activates `whatsapp_failed` children at once.

- **R93.** **Indicators.** The participant form shows, for a WhatsApp participant step,
  the indicators Sent, Delivered, Read, Replied and Failed, from its trace (as phase 1
  R26 for SMS).
- **R95.** **Figures.** The automation form and the step form show WhatsApp figures,
  over the traces of WhatsApp step mailings: **Sent** (traces with a sent time),
  **Delivered** (status `sent`, `open` or `reply`), **Read** (`open` or `reply`),
  **Replied** (`reply`), **Failed** (`error` or `bounce`), **Blocked** (`cancel`).
  Rates: delivered, read and replied as a percentage of (Sent − Failed); failed as a
  percentage of Sent; two decimals; 0.00 for a zero denominator (as phase 1 section D).
  Each figure opens the traces, for Email Marketing users (phase 1 R35). With
  `automation_oca_goal` installed, WhatsApp traces are touches like any other (R30;
  their open time is the read time).
- **R97.** **Export and import.** A WhatsApp step exports its gateway by its
  `whatsapp_account_id` and `whatsapp_from_phone`, its template by `template_name` and
  language, and its option. Import (and creation from a campaign template, R73) looks
  for a gateway with the same phone number ID, else the only WhatsApp gateway of the
  company if there is exactly one; and for an `approved` template of that gateway with
  the same name and language and the automation's model. Templates are never created by
  import (they must be approved by Meta). When nothing is found, the step is created
  without gateway or template, and R81 keeps the automation from starting (our design,
  following WA P2-R7).
- **R98.** **Documentation.** `readme/USAGE.md` says, in our own words, that WhatsApp
  steps send only approved templates, that consent rules of the gateway apply to every
  send, that messages leave through a send job paced per gateway (R89), and what the two
  pacing settings mean.

---

## Data

All new names are proposals (our design); the implementer may rename them within
`standards/naming.md`, keeping the meaning.

**`automation_oca_goal`**

- `automation.configuration` (extends): `goal_kind` selection (`none`, `document`,
  `related`), default `none`; `goal_domain` char (on the automation's model);
  `goal_model_id` many2one `ir.model`; `goal_related_domain` char; `goal_link_field_id`,
  `goal_date_field_id`, `goal_amount_field_id` many2one `ir.model.fields` (domains on
  the right model and types); `goal_stop` boolean, default true; `attribution_days`
  integer, default 7; `attribution_basis` selection (`sent`, `open`, `click`), default
  `sent`; `reporting_currency_id` (computed); the figures of R33 (computed, not stored);
  `action_check_goals()`.
- `automation.configuration.step` (extends): R34 figures (computed).
- `automation.record` (extends): `goal_met_at_entry` boolean; `goal_reached_date`
  datetime (first goal time); `goal_hit_ids` one2many.
- `automation.goal.hit` (new): `configuration_id` (indexed), `record_id` (participant,
  `ondelete="cascade"`, indexed), `res_model` char, `res_id` many2one_reference,
  `goal_date` datetime, `amount` monetary in `currency_id` (the reporting currency at
  creation), `attributed` boolean, `trace_id` many2one `mailing.trace` (the credited
  touch, `ondelete="set null"`), `record_step_id` many2one `automation.record.step`,
  `configuration_step_id` many2one `automation.configuration.step`. Unique (`record_id`,
  `res_model`, `res_id`).
- `automation.record.step` (extends): the goal check before running (R14), in `run` and
  in the batch of `_cron_automation_steps` (phase 1 `_run_step_batch`).
- `ir.cron` "Automation: check goals", hourly.

**`automation_oca_ab_test`**

- `automation.configuration.step` (extends): `ab_enabled` boolean; `ab_mode` selection
  (`split`, `winner`), default `winner`; `ab_test_share` integer, default 20;
  `ab_decision` selection (`auto`, `manual`), default `auto`; `ab_period` integer,
  default 24, and `ab_period_type` (`hours`, `days`), default `hours`; `ab_metric`
  selection (`open_rate`, `click_rate`, `reply_rate`, `conversion_rate`, `revenue`);
  `ab_started_on`, `ab_decision_date`, `ab_decided_on` datetimes; `ab_winner_id`
  many2one variant; `ab_decided_by` selection (`auto`, `manual`, `no_results`);
  `ab_variant_ids` one2many.
- `automation.step.variant` (new): `step_id`, `code` (A to E), `sequence`, `share`
  integer, `mail_template_id`, `sms_template_id`, `mailing_id` many2one
  `mailing.mailing` (variant A: the step's own fields, related), `metric_values` (JSON,
  stored at decision), figures (computed).
- `automation.record.step` (extends): `ab_variant_id` many2one (indexed); `ab_held`
  boolean.
- `mailing.mailing` (extends): `automation_variant_id` many2one (indexed), so that phase
  1's step-mailing rules apply to variant mailings.
- Grouped rendering (phase 1 R54) is extended to group by step and variant.

**`automation_oca_send_time`**

- `automation.configuration.step` (extends): `send_time_mode` selection (`any`,
  `window`, `best_hour`), default `any`; `send_monday` … `send_sunday` booleans (default
  Monday to Friday); `send_hour_from`, `send_hour_to` floats (default 9.0, 17.0);
  `send_tz_source` selection (`recipient`, `fixed`), default `recipient`; `send_tz`
  selection of time zones; `send_time_summary` char (computed).
- An override of `_get_record_activity_scheduled_date` (R61, R63) and a check before
  running (R62). `automation.record.step` (extends): `send_time_moved` boolean (R64).

**`automation_oca_template`**

- `automation.template` (new): `name` (translatable), `description` (text,
  translatable), `category` selection (`leads`, `contacts`, `customers`, `other`),
  `model` char, `module_names` char (comma separated), `content` JSON, `is_builtin`
  boolean, `company_id`, `active`, `available` boolean and `unavailable_reason` char
  (computed, R71).
- `automation.configuration` (extends): `action_save_as_template()`; the creation from
  template (wizard `automation.template.use` with the name).
- Built-in data: the three templates of R74 and their mail and SMS templates, with these
  texts (English source, Spanish translation in `i18n/es.po`):
  - N1 subject "Thanks for your interest", body
    `<p>Hello {{ object.contact_name or object.partner_name or '' }},</p><p>Thank you for getting in touch. Reply to this email if you would like us to call you.</p>`
    (rendered with Community's inline template syntax for `crm.lead`);
  - N2 SMS "Hello, we wrote to you a few days ago. Reply here or call us if you have any
    questions.";
  - Q1 A "We miss you":
    `<p>Hello {{ object.name }},</p><p>It has been a while. Here is what is new with us.</p>`;
    Q1 B "Something new for you":
    `<p>Hello {{ object.name }},</p><p>We have news we think you will like.</p>`;
  - quotation Q1 "About your quotation":
    `<p>Hello {{ object.partner_id.name }},</p><p>Do you have any questions about quotation {{ object.name }}? Just reply to this email.</p>`.

**`automation_oca_whatsapp`**

- `automation.configuration.step` (extends): `step_type` `selection_add`
  `("whatsapp", "WhatsApp")`, `ondelete={"whatsapp": "cascade"}`; `whatsapp_gateway_id`
  many2one `mail.gateway` (domain type `whatsapp`); `whatsapp_template_id` many2one
  `mail.whatsapp.template` (domain: gateway, model); `whatsapp_create_contact` boolean;
  the five triggers of R92 in `_trigger_types()` (`step_type` `["whatsapp"]`);
  `_step_icons()` (Font Awesome `fa-whatsapp`, which Community ships); WhatsApp figures
  (computed).
- `automation.record.step` (extends): `_run_whatsapp` (R83 to R85), event handlers for
  read, reply and failure (R90 to R92), `_check_to_execute` for the negative triggers,
  `_get_step_actions` (R93).
- `mailing.mailing` (extends): `mailing_type` `selection_add`
  `("whatsapp", "WhatsApp")`, `ondelete={"whatsapp": "set default"}`.
- `mailing.trace` (extends): `trace_type` `selection_add` `("whatsapp", "WhatsApp")`,
  `ondelete={"whatsapp": "set default"}`; `failure_type` `selection_add` with the values
  of R84; `whatsapp_notification_id` many2one `mail.notification` (indexed).
- `mail.notification` (extends): `whatsapp_queued_date` datetime (indexed; set while
  queued, cleared when handed to Meta or failed).
- `mail.gateway` (extends): `whatsapp_automation_rate` integer, default 60;
  `whatsapp_automation_daily_limit` integer, default 250.
- `mail.gateway.whatsapp` (extends): a way to post without sending (for example a
  context key read in `_send` that leaves both notifications `ready` and queued),
  status, reply and failure hooks that update traces.
- `ir.cron` "Automation: send WhatsApp messages", every minute.

## Acceptance tests

Common to all: time is frozen unless a test says otherwise. T0 is **2026-03-02 09:00:00
UTC** (a Monday), as in phase 1. Data is fictional. "Run the steps", "run the step job",
"process the mail queue", "enrol" and "through the gateway" mean what they mean in the
phase 1 spec. "Run the goal job" means
`env["automation.configuration"]._cron_check_goals()` (or the method the implementer
names in Data). "Open the pixel" and "click the link" mean `url_open` on the email's
tracking pixel or short link, as phase 1 test 5. Fixtures F1 (leads L1 to L3, MT1, ST1)
and F2 (contacts P1 "Eva Soto", P2 "Fede Cruz") are phase 1's. The test company C1 has
currency USD.

### A and B: goals (`automation_oca_goal`)

**Fixture FG.** F1, with `expected_revenue` 1,000 on L1, 500 on L2, 2,000 on L3. Lead L5
"Eli Mora", `eli@example.com`, type lead, `expected_revenue` 300, set won (Community's
`action_set_won`) at T0 − 1 day. **Automation G1** "Lead to win" on `crm.lead`, filter
`[("type", "=", "lead")]`, on demand: E1 email "First note", `start`, 0 hours, MT1; E2
email "Second note", child of E1, `after_step`, 2 days, MT1; E3 email "Third note",
child of E2, `after_step`, 3 days, MT1. Goal: document, `[("won_status", "=", "won")]`,
date field `date_closed`, amount `expected_revenue`, stop on, 7 days, basis sent.

1. **(R10, R11, R12, R14, R17, R30, R31, R33, R34)** Start G1 and enrol at T0. Expected:
   four participants; L5's is met at entry and its E1 step is `cancel`. Run the steps at
   T0: three emails (L1, L2, L3), none to `eli@example.com`.
   - At T0 + 1 day, set L1 won. At T0 + 1 day 1 h, run the goal job. Expected: one hit
     for L1, goal time T0 + 1 day, amount 1,000.00 USD, attributed, credited to L1's E1
     trace; L1's E2 step (scheduled T0 + 2 days) is `cancel`; L1's participant is done.
   - Run the steps at T0 + 3 days: E2 emails to L2 and L3 only. At T0 + 6 days: E3
     emails to L2 and L3.
   - At T0 + 11 days, set L2 won; run the goal job at T0 + 11 days 1 h. Expected: hit
     for L2, amount 500.00, attributed, credited to L2's E3 trace (sent T0 + 6 days; the
     E2 touch of T0 + 3 days is more than 7 days before the goal time).
   - At T0 + 14 days, set L3 won; run the goal job at T0 + 14 days 1 h. Expected: no hit
     for L3 (its last step ran at T0 + 6 days, so tracking ended at T0 + 13 days, R15).
   - Figures on G1: Enrolled 4, Met at entry 1, Reached 2, reach rate 66.67 %,
     Attributed 2, conversion rate 66.67 %, Revenue 1,500.00, attributed revenue
     1,500.00. Step figures: E1 conversions 1, revenue 1,000.00; E2 0 and 0.00; E3 1 and
     500.00. The mock mail server received exactly one email to `ana@example.com`.
2. **(R30, basis clicked)** As test 1 with a fresh FG and a copy G2 of G1 with basis
   "clicked", without L5. Enrol L1, L2 and L3 at T0 and run the steps. Click L1's E1
   link at T0 + 1 h. Set L1 and L2 won at T0 + 1 day; run the goal job at T0 + 1 day 1
   h. Expected: hits for L1 (attributed, credited to E1) and L2 (not attributed); both
   E2 steps `cancel`. Figures: Reached 2 (66.67 %), Attributed 1 (33.33 %), Revenue
   1,500.00, attributed revenue 1,000.00.
3. **(R14, stop off)** G1 with stop off, fresh FG without L5. Enrol, run the steps, set
   L1 won at T0 + 1 day, run the goal job. Expected: L1 has a hit; at T0 + 3 days L1
   still receives E2.
4. **(R10 related, R11, R13, R32)** **Automation G3** "Contacts to deals" on
   `res.partner` (F2), filter
   `[("email", "in", ["eva@example.com", "fede@example.com"])]`, one email step C1,
   `start`, 0 hours, MT2 of phase 1 F2. Goal: related, model `crm.lead`, filter
   `[("won_status", "=", "won")]`, link `partner_id`, date field `date_closed`, amount
   `expected_revenue`, stop on, 7 days, basis sent. Before enrolment, lead N0 for P2
   (`partner_id` P2), `expected_revenue` 700, won at T0 − 1 day. Start G3, enrol and run
   the steps at T0. Then lead N1 for P1, 400, won at T0 + 3 h; lead N2 for P1, 800, won
   at T0 + 1 day. Run the goal job at T0 + 1 day 1 h. Expected: P1 has two hits (N1,
   N2), both attributed to C1; P2 has none (N0 was won before enrolment). Figures:
   Enrolled 2, Reached 1, Attributed 1, Revenue 1,200.00, attributed revenue 1,200.00.
   - A link field that is neither a many2one to `res.partner` nor to the automation's
     model (for example `crm.lead.team_id`) is refused with a validation error.
5. **(R13 currency)** Company C2 "Second Example Co", currency EUR; for C1 (the main
   company), EUR rate 0.9 dated 2026-03-01 (1 USD = 0.90 EUR). G4 as G1, with no company
   (so it enrols leads of every company and its reporting currency is C1's USD), and
   lead L6 "Uma Gil", `uma@example.com`, company C2, `expected_revenue` 900 (EUR, its
   company currency). Enrol L6 at T0, run the steps, set L6 won at T0 + 1 day, run the
   goal job. Expected: the hit amount is 1,000.00 USD.
6. **(R14 run paths)** G5 as G1 but E2 is `mail_open`, 0 hours. Enrol L1 at T0, run the
   steps, set L1 won at T0 + 30 min (do not run the goal job), then open L1's E1 pixel
   at T0 + 1 h. Expected: E2 is activated, scheduled T0 + 1 h. Call its run button
   (phase 1 `action_run`). Expected: E2 becomes `cancel` (the goal is checked before it
   runs); no second email; L1 has a hit created by that check. Repeat with a fresh
   fixture, running the step job at T0 + 1 h instead of the button: same result.
7. **(R16, R6)** G6 "Many leads": 2,000 leads "Goal 0001" to "Goal 2000",
   `goal0001@example.com` and so on, type lead, one root server-action step, goal as G1.
   Enrol at T0 and run the steps. Set the first 300 won at T0 + 1 day. Run the goal job
   at T0 + 1 day 1 h. Expected: 300 hits. Query count: the job's queries for G6 equal
   those for the same automation built with 20 leads (3 won). The figures of R33 are
   read in a number of queries independent of the number of participants (same
   comparison).
8. **(R39)** As an automation user who is not a manager, open G1 after test 1. Expected:
   counts and rates visible; Revenue and attributed revenue not shown; the hits list
   shows no amount. Writing a hit raises an access error.
9. **(R18, R4)** Export G1 to JSON and import it. Expected: the copy has the same goal
   settings; no hits.

### C: A/B tests (`automation_oca_ab_test`)

**Fixture FAB.** 100 leads "AB 001" to "AB 100" (three digits), `ab001@example.com` and
so on, type lead, country United States, created in one call, in that order (so their
ids increase). Mail template MT5 on `crm.lead`, subject "Welcome, take two", body as
MT1. **Automation AB1** "Subject test" on `crm.lead`, filter
`[("name", "=like", "AB %")]`, on demand: X1 email "Welcome", `start`, 0 hours, MT1, A/B
on, pick a winner, test share 20 %, automatic after 24 hours, metric open rate, variant
B with MT5; X2 server action "Mark", child of X1, `after_step`, 1 day, setting
`priority` to "2".

10. **(R40, R42, R43, R44, R45)** Start AB1 and enrol at T0. Run the steps at T0.
    Expected:
    - X1 has a step mailing for B named "Welcome [B]";
    - test start T0, decision time T0 + 24 h;
    - 10 emails with subject "Welcome" whose traces are on X1's own step mailing, 10
      with "Welcome, take two" on B's step mailing; 80 X1 participant steps `scheduled`,
      held, at T0 + 24 h, with no email and no trace;
    - in lead order, the first ten participant steps are: held, held, held, A, held,
      held, B, held, held, held;
    - X2 participant steps exist for the 20 sent only.
11. **(R46, R50, R53)** Continue 10. Open the pixel of 3 of A's emails and 6 of B's at
    T0 + 2 h. Expected on X1's form: A open rate 30.00 %, B 60.00 %, B leads. Run the
    steps at T0 + 24 h. Expected: winner B, decided automatically at T0 + 24 h, with the
    stored values 30.00 and 60.00; 80 more emails "Welcome, take two" on B's step
    mailing (90 in total, A keeps 10); no held step left. Create lead "AB 101",
    `ab101@example.com`, enrol and run the steps at T0 + 25 h. Expected: it gets B.
    Phase 1 figures of AB1: email Sent 101. Step X1 figures count 101 traces.
12. **(R46 ties)** Fresh FAB and AB1; no opens. Run the steps at T0 and at T0 + 24 h.
    Expected: winner A (tie at 0.00, earlier variant), decided automatically.
13. **(R46 no results)** AB2 as AB1 but filter `[("name", "in", ["AB 001", "AB 002"])]`
    and test share 50. Add `ab002@example.com` to `mail.blacklist`. Run the steps at T0.
    Expected: AB 001 held (shares 25, 25, 50: first participant to "held"), AB 002 gets
    A and its trace is `cancel` (`mail_bl`). At T0 + 24 h, run the steps. Expected:
    winner A, reason "no results"; AB 001 receives "Welcome".
14. **(R41 split, R43, R44, R47, SMS)** SMS template ST2 on `crm.lead`, body "Hi again,
    see https://example.com/sms-offer-2". AB3 on `crm.lead`, filter
    `[("name", "in", ["AB 001", "AB 002", "AB 003", "AB 004"])]`, one root SMS step Y1,
    ST1, A/B on, split, shares A 50, B 50, B with ST2. Run the steps at T0. Expected: AB
    001 and AB 003 get ST1 (traces on Y1's mailing), AB 002 and AB 004 get ST2 (traces
    on B's SMS mailing); nothing held. "Use this version" on B at T0 + 1 h; enrol "AB
    005" and run the steps. Expected: it gets ST2.
15. **(R45, R47 manual)** AB4 as AB1 with decision manual. Run the steps at T0.
    Expected: 80 held steps with no scheduled date. At T0 + 3 h, "Use this version" on
    A. Expected: winner A, manual, at T0 + 3 h; the 80 held steps are scheduled at T0 +
    3 h; a trigger for the step job at T0 + 3 h exists. Run the steps: 80 emails
    "Welcome".
16. **(R50 conversion)** FG's goal on AB5: filter
    `[("name", "in", ["AB 001", "AB 002", "AB 003", "AB 004"])]`, X1 as AB1 with test
    share 100 and metric conversion rate, goal document won, `date_closed`,
    `expected_revenue`, stop on, 7 days, basis sent. Run the steps at T0. Expected: AB
    001 and AB 003 get A, AB 002 and AB 004 get B, nothing held. Set AB 002 won at T0 +
    2 h; run the goal job at T0 + 3 h. Run the steps at T0 + 24 h. Expected: winner B
    (conversion 50.00 % against 0.00 %).
17. **(R48)** After test 10: deleting variant B, adding a variant C, or changing the
    test share raises a user error. Changing the period to 48 hours moves the decision
    time and the 80 held steps to T0 + 48 h. Turning the A/B option off raises a user
    error.
18. **(R43 retry, R3)** In test 10's state, make "AB 004"'s X1 step `error` (write) and
    `retry()` it; run the steps. Expected: it sends "Welcome" (variant A) again, with a
    second trace on X1's mailing. Separately (fresh fixture), make rendering raise
    `ValueError` for "AB 007" (as phase 1 test 29) and run the steps at T0. Expected:
    its step is `error` and has no variant stored; "AB 008" gets B (it takes the place
    "AB 007" would have had); the 99 others are A 10, B 10, held 79.
19. **(R58, R4)** Export AB1 and import it. Expected: the copy has an A/B step with the
    same settings and a variant B using MT5, no test start, no winner.
20. **(R2)** With `automation_oca_ab_test` installed, a step without A/B runs exactly as
    phase 1 (phase 1 test 4 passes unchanged).

### D: sending windows (`automation_oca_send_time`)

**Fixture FS.** Contacts P3 "Gil Peña", `gil@example.com`, tz `America/Santo_Domingo`
(UTC−4, no daylight saving); P4 "Hal Rey", `hal@example.com`, tz `America/New_York`
(UTC−5 until 2026-03-08 07:00 UTC, then UTC−4); P5 "Ida Paz", `ida@example.com`, no tz.
Mail template MT6 on `res.partner`, subject "Hello", body as MT1. **Automation S1**
"Office hours" on `res.partner`, filter
`[("email", "in", ["gil@example.com", "hal@example.com", "ida@example.com"])]`, on
demand: Q1 email "Hello", `start`, 0 hours, MT6, within a sending window Monday to
Friday, 09:00 to 17:00, recipient's time zone, fixed time zone `UTC`.

21. **(R60, R61)** Enrol at T0 (Monday 09:00 UTC). Expected scheduled dates of Q1: P3
    2026-03-02 13:00 UTC (09:00 local); P4 14:00 UTC (09:00 EST); P5 09:00 UTC (T0,
    inside the window in UTC). Run the steps at T0: only P5's email is sent.
22. **(R61, weekend, daylight saving)** Fresh FS. Enrol P4 alone at 2026-03-06 23:00 UTC
    (Friday 18:00 EST). Expected: scheduled 2026-03-09 13:00 UTC (Monday 09:00 EDT).
23. **(R61, at once)** S2 as S1 with Q1's delay −1 hour (runs at once). Enrol P3 at T0.
    Expected: P3's Q1 step is not run at enrolment; scheduled 13:00 UTC with a cron
    trigger at that time.
24. **(R61, leads)** S3 on `crm.lead` (F1, leads have no contact), Q1 on MT1, same
    window, fixed time zone `America/Santo_Domingo`. Enrol L1 at T0. Expected: 13:00
    UTC.
25. **(R62)** S1, P5 enrolled at 2026-03-02 16:00 UTC with the window 09:00 to 17:00 and
    time zone fixed `UTC` (P5 has no tz), so scheduled 16:00. Do not run the steps until
    17:30 UTC. Expected: at 17:30 the step job does not run it; it is scheduled at
    2026-03-03 09:00 UTC, with a trigger, and shows "Moved to the sending window".
    Calling the participant step's run button at 17:30 instead sends it at once.
26. **(R63)** S4 as S1 with "best hour". Before enrolment, P3 has these traces of a
    Community mailing (not an automation) with open times: 2026-02-23 18:10, 2026-02-23
    18:20 (same hour, counts once), 2026-02-24 18:40, 2026-02-25 18:05 and 2026-02-26
    14:20 UTC (local 14:10, 14:20, 14:40, 14:05, 10:20). P4 has two opens: 2026-02-24
    15:00 and 2026-02-25 16:00 UTC. Enrol P3 and P4 at T0. Expected: P3 scheduled
    2026-03-02 18:00 UTC (14:00 local; best hour 14 with 3 interactions against 1); P4
    scheduled 14:00 UTC (fewer than 3 interactions: window start).
27. **(R2)** A step with timing "any time" is scheduled exactly as without the module
    (phase 1 tests 4 and 28 pass unchanged).
28. **(R67)** Export S1 and import it. Expected: same timing settings.

### E: campaign templates (`automation_oca_template`)

29. **(R74, R71)** On a fresh database with the module: the gallery offers "New lead
    follow-up" and "Bring back quiet contacts" (built-in); "Quotation follow-up" is
    listed but not offered, with the reason that `sale` is not installed (if `sale` is
    installed in the test database, the test instead checks that it is offered).
30. **(R73)** Create an automation from "New lead follow-up" named "Spring leads".
    Expected: a draft automation "Spring leads" on `crm.lead` with steps N1 (email,
    window Monday to Friday 09:00 to 17:00), N2 (SMS, `mail_not_open`, 3 days), N3
    (server action, `mail_click`), the goal of R74, a new campaign "Spring leads" and
    step mailings; N1's mail template is a new record named "Thanks for your interest
    (Spring leads)" with the built-in body; N2's SMS template likewise. Create a second
    automation "Autumn leads" from the same template. Expected: its mail template is
    another new record; changing the body of "Spring leads"' template changes neither
    the other automation's template nor the built-in template's content.
31. **(R72, R73, R4)** Save phase 1's A1 (with test 10's AB1-style A/B option added to
    S1 and a window on S2) as template "My follow-up", category Leads. Expected: the
    template's modules include `automation_oca_mass_mailing`, `automation_oca_ab_test`
    and `automation_oca_send_time`. Create "Copy of follow-up" from it. Expected: the
    same tree (5 steps, same kinds, triggers, delays), S2 is an SMS step with a new copy
    of ST1, the A/B variant B has a new copy of its template, and S2's window is kept.
32. **(R75)** Download "My follow-up" and upload it. Expected: a new template with the
    same content. Uploading a file with `"format": "other"` raises a user error.
33. **(R74 built-in, R78)** Editing the content of a built-in template, or deleting it,
    raises an error; archiving and duplicating it work. An automation user who is not a
    manager cannot create a template (access error).
34. **Tour (R73):** as an automation manager, open Automations, click New, choose "Start
    from a template", pick "Bring back quiet contacts", keep the name, confirm.
    Expected: the new automation's form opens, in draft, with step "We miss you" showing
    its A/B test with two variants.

### F: WhatsApp steps (`automation_oca_whatsapp`)

Data: WA spec section 10.1 (clock **2026-12-01 12:00:00 UTC**, users, gateway G1, P1
with consent K1 `opt_in`, P2 without consent, templates T1 utility `order_ready` and T2
marketing `december_offer`, fake Meta, webhook helpers M and S). "Run the WhatsApp send
job" means calling its method once. **Automation W1** "Order notice" on `res.partner`,
filter `[("id", "in", [P1, P2])]`, on demand: WS1 WhatsApp "Order ready", `start`, 0
hours, gateway G1, template T1; WS2 server action "Read", child of WS1, `whatsapp_read`,
0 hours, setting the contact's `comment` to "read"; WS3 server action "No reply", child
of WS1, `whatsapp_not_replied`, 1 day, setting `comment` to "no reply"; WS4 server
action "Failed", child of WS1, `whatsapp_failed`, 0 hours, setting `comment` to
"failed".

35. **(R80, R81, R82)** Start W1 with WS1's template cleared. Expected: user error
    naming WS1. Set T1 back; set T1's state to `paused`; start. Expected: user error.
    Set it `approved`; start. Expected: started; WS1's step mailing has type `whatsapp`
    and medium "WhatsApp"; it is not listed by Email Marketing's or SMS Marketing's
    default mailing actions.
36. **(R83, R84, R86, R87)** Enrol at 12:00 and run the step job. Expected:
    - the fake Meta received **no** call;
    - P1: a document message on P1 with body "Hola Ana Pérez, su pedido está listo.",
      `gateway_type` `whatsapp`, two gateway notifications in state `ready`, queued; one
      trace of type `whatsapp`, status `outgoing`, number `+18095550101`, on WS1's
      mailing, linked to P1's WS1 participant step;
    - P2: no message; one trace `cancel`, failure type `whatsapp_no_consent`, failure
      reason "This person has not opted in to WhatsApp messages from Demo Company.";
      P2's WS4 step is activated (scheduled 12:00), its WS2 step is `rejected`, and its
      WS3 step is scheduled for 2026-12-02 12:00 (it will be `rejected`, test 39);
    - both WS1 steps `done`; a trigger for the WhatsApp send job at 12:00 exists.
37. **(R88)** Continue 36. Run the WhatsApp send job. Expected: exactly one call to
    `/v27.0/100000000000001/messages`, a template message `order_ready`, language `es`,
    `"to": "+18095550101"`; both notifications `sent` with `gateway_message_id`
    `wamid.OUT1`; the trace `pending`, `sent_datetime` 12:00, `message_id` `wamid.OUT1`.
    Running the job again makes no call.
38. **(R90, R92, R93)** Continue 37. Move the clock to 12:10. Webhook S(`wamid.OUT1`,
    `delivered`) then S(`wamid.OUT1`, `read`), both with timestamp `"1796127000"`
    (2026-12-01 12:10:00 UTC). Expected: trace `sent` then `open`, `open_datetime`
    12:10; P1's WS2 step scheduled 12:10; P1's WS4 step `rejected`. Run the steps: P1's
    comment is "read". A second S(`delivered`) leaves the trace `open`. P1's WS1
    indicators: Sent, Delivered, Read done; Replied, Failed not done.
39. **(R91, R92)** Continue 38. Move the clock to 13:00. Webhook M(text "Gracias", id
    `wamid.IN9`, ts `"1796130000"`, 2026-12-01 13:00:00 UTC), quoting nothing. Expected:
    P1's trace is `reply`, `reply_datetime` 13:00. Run the steps at 2026-12-02 12:00.
    Expected: P1's WS3 `rejected`, P2's WS3 `rejected` (blocked send).
40. **(R88 failure)** Fresh W1 with only P1. Queue a Meta error 131026 for the next
    send. Enrol, run the step job and the send job. Expected: notifications in exception
    with reason starting `[131026]`; trace `bounce`, failure type `unknown`; P1's WS4
    activated and, after running the steps, P1's comment is "failed". With error 131056
    instead (temporary): the trace stays `outgoing`, a retry is planned (WA R55); when
    the retry succeeds (run WA's retry job at 12:01 with a success queued), the trace is
    `pending` with the new wamid.
41. **(R88 consent at send time)** Fresh W1 with only P1. Run the step job; before the
    send job, record an opt-out for P1 (WA R35). Run the send job. Expected: no call;
    notifications in exception with WA R34's opt-out reason; trace `cancel`, failure
    type `whatsapp_opt_out`; WS4 activated.
42. **(R87 cut-off)** Five contacts W01 to W05, "WA Uno" to "WA Cinco", phones
    `+1 809 555 0111` to `+1 809 555 0115`, country DO, each with an `opt_in` consent of
    C1; W2 as W1 over them. Patch the step job's batch boundary (phase 1 test 32's
    method) with batch size 2 so that the second batch raises `SimulatedKill`; roll back
    to the savepoint after the first batch. Expected: 2 steps `done` with one trace and
    one queued notification pair each; 3 `scheduled` with none; no call to Meta. Remove
    the patch, run the step job and the send job. Expected: exactly 5 calls, one per
    number; 5 traces `pending`.
43. **(R89)** W2 over W01 to W05, G1 with 2 messages per minute and a daily limit of 3
    (no conversation has an open window). Run the step job at 12:00 and the send job at
    12:00, 12:01, 12:02 and 12:03. Expected calls: 2 at 12:00, 1 at 12:01 (daily limit
    reached: 3), none at 12:02 and 12:03; 2 traces still `outgoing` and queued, none
    failed. At 2026-12-02 12:00:01, run the send job. Expected: 2 calls (the two
    messages of 12:00 are now more than 24 hours old, so one counts against the limit).
    Fresh data, where W01 wrote to G1 at 11:00 (webhook M from `18095550111`, so its
    window is open): the four runs make 2, 2, 0 and 0 calls (W01's message does not
    count against the limit; W02, W03 and W04 do; W05 waits).
44. **(R85)** automation_oca's test wizard on W1 with P1. Expected: no message, no
    trace, no call; WS1 step `done`.
45. **(R95)** After tests 36 to 39 on the same data: W1's WhatsApp figures are Sent 1,
    Delivered 1 (100.00 %), Read 1 (100.00 %), Replied 1 (100.00 %), Failed 0 (0.00 %),
    Blocked 1. As a user who is not an Email Marketing user, the numbers show without
    buttons.
46. **(R97)** Export W1 and import it. Expected: WS1 has gateway G1 and template T1.
    Change T1's language to `en` before importing. Expected: WS1 imported without
    template; starting raises R81's error.
47. **(R83 leads)** With `mail_gateway_whatsapp_crm` installed (skip otherwise): W3 on
    `crm.lead` over lead L7 "Rosa Díaz", phone `+1 809 555 0121`, no contact, with an
    `opt_in` consent for that number; WS1 with a template of `crm.lead`. With the option
    off: trace `cancel`, `whatsapp_no_contact`, no contact created. With the option on
    (fresh data): a contact "Rosa Díaz" is created and set on the lead; the message is
    queued.
48. **(R2)** With `automation_oca_whatsapp` installed, phase 1's email and SMS tests
    pass unchanged.

## Integrations

- **Meta WhatsApp Cloud API**, only through WA phase 1's delivery, webhooks and error
  classes (WA spec section 3: messages endpoint, statuses `sent`, `delivered`, `read`,
  `failed`, error 131026, 131050, temporary errors and their retries, throughput and
  messaging limits). R89 adds pacing on our side; it does not change Meta's own limits.
- **Community `mass_mailing`, `mass_mailing_sms`, `utm`, `link_tracker`**: traces, step
  mailings and UTM values, as phase 1.
- **Community `res.currency._convert`** (R13) and the IANA time-zone database through
  Python's standard library or `pytz`, both already used by Community (R61).
- **Odoo's cron runner** (`_commit_progress`, `_trigger`) for the goal job and the
  WhatsApp send job.
- No new external protocol, no new Python library.

## Out of scope

- Any change to `automation_oca` (OCA upstreaming of anything here is deferred) and any
  change to phase 1 behaviour for automations that do not use phase 2 features.
- More than one goal per automation, goal "scores" or points, and multi-touch
  attribution models (first touch, linear, time decay). Only last touch within a window.
- Revenue from sources that are not a numeric field of the goal record (for example
  payments matched to invoices).
- A/B tests of WhatsApp, server action or activity steps, of delays or of whole
  branches; statistical significance tests; more than five variants.
- Send-time options based on data other than trace opens and clicks (website visits,
  form submissions); per-recipient best day of week.
- A visual journey editor; a marketplace for templates.
- WhatsApp: free-form messages, media, interactive messages, the Marketing Messages API,
  and an SMS fall-back when WhatsApp fails (WA spec section 13).
- Back-filling goals, variants or WhatsApp traces for data created before installation.

## Open questions

The questions, each with the default this spec uses, are in `.fleet/questions.md`
(posted on issue #51). Implementation can start on the defaults.

- **Q1** five modules as in section 1: default yes.
- **Q2** one goal per automation: default yes.
- **Q3** attribution defaults: 7 days, basis sent: default yes.
- **Q4** revenue figures for automation managers only: default yes.
- **Q5** hits frozen once created (not removed when the record stops matching): default
  yes.
- **Q6** tracking period = running + attribution window: default yes.
- **Q7** met-at-entry participants stopped when "stop" is on: default yes.
- **Q8** deterministic (order-based) A/B assignment rather than random: default yes.
- **Q9** no results at decision time → variant A wins: default yes.
- **Q10** A/B settings locked after the test starts: default yes.
- **Q11** time-zone fallback and run-button bypass of the sending window: default as R60
  and R62.
- **Q12** best hour: 90 days, at least 3 interactions: default yes.
- **Q13** WhatsApp pacing defaults 60 per minute, 250 per day: default yes.
- **Q14** WhatsApp reply attribution within 72 hours: default yes.
- **Q15** no automatic contact creation for leads unless the step asks: default yes.
- **Q16** `mailing_type` `whatsapp` on step mailings, with a reduced form: default yes.
- **Q17** three built-in templates in English and Spanish: default yes.
- **Q18** module name registry lines added by the implementation PRs: default yes.
- **Q19** AGPL-3 for all five modules: default yes.
- **Q20** sending windows for every step kind, not only messages: default yes.
