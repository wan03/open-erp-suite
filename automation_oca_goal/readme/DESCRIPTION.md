This module gives OCA automations a goal, and shows how many participants reached it
and how much revenue followed.

- **Goals.** An automation can have one goal: either its participants' own records match
  a filter (for example, a lead is won), or a record of another model, linked to the
  participant's record or to its contact, matches a filter (for example, a won
  opportunity of the contact). A date field gives the time the goal was reached, and an
  optional number or amount field gives the revenue.
- **Stop when reached.** When a participant reaches the goal, its remaining steps are
  cancelled. A participant whose record had already reached the goal when it entered the
  automation is marked _met at entry_, counted apart and sent nothing. The goal is also
  checked just before each step runs, so no message goes out after the goal is reached.
- **Attribution.** A goal reached within a window of days after a message of the
  automation (sent, opened or clicked, as configured) is a conversion credited to the
  last such message and its step.
- **Figures.** The automation form shows participants, met at entry, reached and
  converted participants with their rates, and, for automation managers, revenue and
  attributed revenue in the automation's currency. Email and SMS steps show their own
  conversions and revenue. A list of all goal hits can be filtered and grouped.

Automations without a goal behave exactly as before.
