1. As an administrator with accounting rights, open _Invoicing > Configuration >
   Currency Rates Providers_ and create a provider.
2. Choose the service _Banco Central de la República Dominicana_ and the currencies to
   update, for example USD and EUR. Leave _Date rule_ on _Day it is used_ and _USD
   rate_ on _Buy_ to follow DGII, or change them.
3. Keep the interval at one day. Automatic updates must be enabled in the Invoicing
   settings (_Automatic Currency Rates (OCA)_).
4. To load history, click _Update Rates Now_ on the provider and choose a start and an
   end date. The same wizard, run again over a past period, also picks up any
   correction BCRD made to its files.

If a run fails (BCRD's site is down, or a file has changed its layout), the provider's
chatter shows why, and the next scheduled run tries again. If some rows of a file could
not be read, a note on the chatter lists them.
