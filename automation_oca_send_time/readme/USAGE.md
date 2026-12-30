1. Open an automation and one of its steps.
2. On the **Timing** tab, choose **Within a sending window** or **Best hour for the
   recipient**.
3. Choose the days and the hours of the window, whether the hours are read in the
   recipient's time zone or in a fixed one, and the fixed time zone (used as well for
   recipients without a time zone). The step form then shows a one-line summary, for
   example "Runs Monday to Friday, 09:00 to 17:00, in the recipient's time zone
   (fallback UTC)".

When a participant's step is due outside its window, its scheduled date moves to the
next opening of the window, and the participant form shows "Moved to the sending
window" on that step. The step job checks the window again when it runs a step, so a
step due inside the window but run late (after the window closed) waits for the next
opening too.

The run button of a participant step runs it at once, even outside the window.

Timing settings are part of the automation's JSON export and import.
