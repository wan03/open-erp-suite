- **Invoicing ▸ Reporting ▸ Recurring revenue** lists one line per month (and per
  company), latest month first, with a line graph of closing MRR. The current month is
  marked "In progress". Accounting administrators see a **Recompute** button that
  computes the figures again as of today; otherwise they are computed once a day.
- **Invoicing ▸ Reporting ▸ Recurring revenue by contract** shows the rows per contract
  and month as a pivot (months by movement kind), a stacked bar graph and a list. They
  can be filtered and grouped by month, movement kind, customer, customer country,
  salesperson, contract template, contract and company.
- On a customer contract, the **Revenue history** button opens that contract's rows.

How the figures are made:

- Only customer contracts count, archived ones included. Sections, notes and cancelled
  lines do not count.
- A line counts from its start date through its end date, which is its last day of
  service. A contract whose lines end on 31 March still counts in March and is lost in
  April.
- Changes to contracts show after the next computation, not when the contract is
  saved.
- Without a freeze date, editing a line's price changes every month in which the line
  ran. Set a freeze date to keep closed months as they were.

Known limits:

- A contract that starts and ends between two month ends (for example from 3 to 20
  February) never shows: it has no MRR on any closing day.
- Churn is counted per contract. A customer with two contracts who ends one shows churn,
  not contraction.
- The rates (churn and retention) are shown only in the month summary, because they
  cannot be added across months or companies. They are left empty when a month opens
  with no MRR.
