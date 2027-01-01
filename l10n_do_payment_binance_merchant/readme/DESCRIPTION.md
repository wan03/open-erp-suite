Dominican setup for Binance Pay. It installs by itself when both "Binance Pay for
merchants" (`payment_binance_merchant`) and the DGII formats module
(`l10n_do_dgii_formats`) are installed.

- **How the journal is reported to DGII.** For a company whose country is the Dominican
  Republic, the administrator chooses how the Binance Pay provider's journal appears in
  the payment columns of DGII's 607 (and 606) formats: "Other forms of sale", "Barter"
  or "Cheque/transfer/deposit". The form shows each option with its sources, and none is
  chosen in advance. The choice sets the journal's DGII payment method and is kept as a
  setup decision (with the user, the time and the journal) that cannot be changed.
  Choosing again adds a new record; the new choice applies from then on, and reports
  already filed are not changed.
- **No enabling without that choice.** The provider of a Dominican company cannot be
  enabled until the choice is made for its current journal. A new journal asks again.
  Test state is not blocked. Companies in other countries are never asked.
- **Dominican notice.** Next to Binance's eligibility notice, the provider form shows,
  for Dominican companies, a short notice in our own words on what official sources say
  about crypto assets (legal tender, supervision, exchange regime, and DGII's view on
  the gain when crypto is converted into money), each fact with its source. The notice
  can be edited and blocks nothing; the business remains responsible for its own legal
  and tax treatment.

Electronic invoices (e-CF): `l10n_do_ecf` does not send the payment form (`FormaPago`)
in this version, so nothing changes there. If a later version sends it, it should reuse
this module's DGII choice for codes 6 (barter) or 8 (other forms of sale).
