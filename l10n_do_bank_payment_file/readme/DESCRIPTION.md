Dominican companies pay suppliers by bank transfer, and each bank's business portal
accepts one text file for a whole pay run. This module teaches OCA payment orders
(`account_payment_batch_oca`) to produce such a file for Dominican banks.

It adds:

- **A directory of Dominican banks and other financial institutions** (48 of them),
  each with its BIC, its ACH routing number and its code for instant payments through
  the central bank's LBTR system. Banks already in the database are completed, not
  duplicated. Routing numbers are checked with their check digit.
- **A Dominican account type** (savings or current) on bank accounts, which the files
  must state.
- **The Banesco payment file**: a payment method for payment orders that builds the
  fixed-width text file that Banesco Banco Múltiple's business portal loads as a batch.
  One file pays accounts at Banesco and, by ACH or by instant payment (LBTR), accounts
  at any other institution of the directory, in Dominican pesos. Payments in US dollars
  go to Banesco accounts only.

Before payments are created, and again before the file is built, every problem of the
order (missing account type, bank without routing number, missing tax ID, several
execution dates, and so on) is listed in one message.

**Banks without a file format**

On 30 November 2026, Banesco was the only Dominican bank that published the layout of
its supplier-payment file without a login. Banco Popular Dominicano, Banreservas, Banco
BHD, Scotiabank, Banco Santa Cruz, Banco Caribe, BDI, Promerica, Vimenca, López de
Haro, APAP, Asociación Cibao, LAFISE, Ademi, Qik and Citibank give their layouts only
to their customers, so this module has no format for them: it is built only from public
sources. Payments to accounts at these banks can still go through a Banesco file (by
ACH or LBTR) when the company banks with Banesco; otherwise they stay manual. A format
for another bank can be added as another payment method once its layout is public or
licensed for this use.
