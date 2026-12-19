This module adds the Banco Central de la República Dominicana (BCRD) as a source of
exchange rates for OCA's _Currency Rate Update_. Each day it reads the rates BCRD
publishes and stores them as currency rates of the company, for the US dollar, the euro
and the other currencies BCRD quotes (Australian, Canadian dollar, Brazilian real, Swiss
franc, Chinese yuan, Danish, Norwegian and Swedish krone, pound sterling and yen).

**Where the rates come from.** BCRD publishes two Excel workbooks on its
"Mercado cambiario" statistics page, with one row per market day. The first holds the
spot-market reference rate of the US dollar, with a buy and a sell rate. The second
holds one rate for each of the other convertible currencies. The module downloads only
the workbooks a run needs, reads their daily sheet and keeps nothing else. Their
addresses are the system parameters `currency_rate_update_bcrd.usd_url` and
`currency_rate_update_bcrd.other_url`, in case BCRD moves a file. Only HTTPS addresses
on `bancentral.gov.do` are ever requested.

**Two settings on the provider.**

- _Date rule._ BCRD lists a rate under the day its market set it, in the evening. DGII
  lists the same rate under the next market day, the day taxpayers use it. The default,
  _Day it is used_, follows DGII: a Friday rate applies from Monday, and weekends and
  holidays keep the rate of the market day before them. Until the next market day is
  known, the newest rate is dated the next weekday; if that day turns out to be a
  holiday, a later run moves the rate and removes the early record (unless someone
  edited it). _BCRD market date_ stores each rate on its market day instead, as in
  BCRD's files.
- _USD rate._ _Buy_ (the default, which DGII and the Junta Monetaria use) or _Sell_.
  It changes the US dollar only: BCRD gives a single rate for the other currencies.

The company currency may be the Dominican peso, or one of the supported foreign
currencies, in which case the rates are crossed through the peso.

**Schedule.** BCRD publishes on its business days by 7:00 p.m. Santo Domingo time. OCA's
daily update runs at 00:01 UTC (8:01 p.m. in Santo Domingo), so each day's rate is
stored the same evening. The module adds a second daily run, _BCRD rates: morning
retry_, at 10:30 UTC (6:30 a.m. in Santo Domingo), for BCRD providers only, in case the
files were late. Each run downloads at most the two files once.

**BCRD's terms of use.** The data belongs to BCRD. Its site terms allow free use for
information with mention of the source, and forbid redistributing the content without
its permission. This module ships no BCRD data: each database downloads the files
itself, a few times a day at most, and the provider form names BCRD as the source.
Check that your own use fits BCRD's terms
(<https://bancentral.gov.do/a/d/3894>).
