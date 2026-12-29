Monthly recurring revenue (MRR) of customer contracts from OCA's `contract`, kept
month by month.

Each day, and when an accounting administrator asks for it, the module measures every
customer contract's MRR on the last day of each month (on the as-of date for the
current month). It stores one row per contract and month with the opening and closing
MRR and the kind of change: new, expansion, reactivation, contraction, churn or
unchanged. Amounts are kept in the contract's currency and in the company's currency;
the part of a change that comes only from exchange rates is shown apart as the currency
effect.

A month summary adds the rows up per company: opening MRR, each kind of movement,
closing MRR, ARR, contract counts, gross MRR churn, contract churn and net revenue
retention.

A line's MRR is the `monthly_recurring` value that OCA `contract` stores, so the report
and OCA's contract-line pivot always agree.
