1. Open an automation and choose its **Goal**:
   - _The document itself_: set the filter that the participant's record must match
     (for example, won leads), and optionally its date field (for example, the closing
     date) and amount field (for example, the expected revenue);
   - _A related record_: choose the model (for example, leads or quotations), its
     filter, the link field that points at the participant's record or at its contact,
     its date field and, optionally, its amount field.
2. Keep or turn off **Stop When Reached**, and set the **Attribution Window** (7 days
   by default, up to 365) and the **Attribution Basis** (messages sent, opened or
   clicked).
3. Start the automation. A participant whose record already matches a goal on the
   document itself is _met at entry_; with Stop When Reached, it gets no message.
4. The scheduled action _Automation: check goals_ looks for goals every hour. Managers
   can also press **Check goals now**. Each step also checks its participant's goal just
   before it runs.
5. A participant is followed while its journey runs, and for the attribution window
   after its last step. Goals reached later are not counted.
6. The **Goal and revenue** group of the automation form shows the figures; click a
   figure to list its participants or goal hits. Revenue is shown to automation
   managers only. Each email or SMS step shows its conversions and revenue on its
   statistics page. _Automation > Goal Hits_ lists every hit; amounts are summed when
   the list is grouped by automation.

A goal hit is kept as it was found, even if the goal record changes later. A goal
record linked to several participants counts once in revenue.
