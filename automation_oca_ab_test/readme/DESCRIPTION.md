This module lets an email or SMS step of an OCA automation try several versions of its
message, and send the version that works best.

- **Versions.** Turning on the A/B test of a step gives it version A, which is the step's
  own template, and version B, with a template of its own. A step can have up to five
  versions, A to E. Each version records its messages on its own step mailing, under the
  automation's campaign, so its figures and link clicks stay apart.
- **Pick a winner.** A share of the participants that reach the step (20 % by default)
  is spread evenly over the versions. The others wait. When the test period is over (24
  hours by default), the version with the best open, click or reply rate wins, or, when
  the automation has a goal, the best conversion rate or revenue. The waiting
  participants and everyone after them then get the winner. A manager can also pick the
  winner by hand.
- **Fixed split.** Participants are spread over the versions at fixed percentages for as
  long as the step runs, which suits automations that enrol people continuously.
- **Figures.** The step shows, per version, its participants, its email or SMS figures,
  its conversions and revenue, and which version leads. The step's own figures count the
  messages of every version.

Who gets which version is decided in a fixed order, not at random, so the same
participants always give the same split. Steps without an A/B test behave exactly as
before.
