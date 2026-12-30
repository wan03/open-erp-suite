This module lets each step of an OCA automation (`automation_oca`) run only at a
suitable time for the person it reaches.

A step has a **timing** option:

- **Any time** (the default): the step runs as soon as it is due, as before.
- **Within a sending window**: the step runs only on the chosen days of the week and
  between two hours (by default Monday to Friday, 09:00 to 17:00). A step that falls
  due outside the window waits for the next opening of the window.
- **Best hour for the recipient**: as with a window, but the step aims at the hour of
  the day at which the recipient opened or clicked most messages in the last 90 days,
  when there are at least three such interactions and that hour lies within the window.

The hours are read in the recipient's time zone (the contact's, or the contact of the
document) or in a fixed time zone chosen on the step, which also serves recipients who
have no time zone. Daylight saving changes are respected.

The module works for every kind of step: emails, SMS, server actions and activities.
