This module adds four things to OCA's `automation_oca`:

- **SMS steps.** An automation step can send an SMS from an SMS template, through
  Community's SMS and SMS Marketing apps. Three new triggers follow an SMS step: a link
  of the SMS was clicked, no link was clicked within the delay, and the SMS could not be
  delivered.
- **Mailing statistics.** Each automation has a UTM campaign. Each email or SMS step has
  a "step mailing" in Email Marketing or SMS Marketing that is never sent itself: every
  email and SMS that the step sends is recorded as a mailing trace on it. So Email
  Marketing, SMS Marketing and UTM reporting include automation messages, and the
  automation and step forms show sent, opened, clicked, replied and bounced figures.
- **CRM figures.** The automation form shows the leads attributed to the automation
  campaign and, for automations on leads, how many participants were converted to an
  opportunity or won after they entered the automation.
- **Unsubscribe.** Every automation email lets its recipient opt out, through a one-click
  header and a link in its body, with Email Marketing's unsubscribe pages and email
  blocklist.
