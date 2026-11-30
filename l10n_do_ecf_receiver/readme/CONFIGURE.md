In Accounting › Configuration › Settings, section "Dominican e-CF (DGII)" (accounting
managers):

1. Switch on e-CF issuing (`l10n_do_ecf`) with a valid signing certificate.
2. Switch on "Receive e-CF from suppliers", and check the journal for the bills (the
   first purchase journal by default), the user responsible for reviews, and the
   default expense type for the 606 (`02` by default).
3. Register the reception URL shown under "Services to register with DGII" in DGII's
   portal, next to the other inbound services.
4. Check the taxes of received e-CF (Accounting › Configuration › Taxes of received
   e-CF). They are filled from the `l10n_do` purchase taxes; ITBIS 0 % has no default.
5. Adjust the limits of the inbound services if needed. Behind a reverse proxy, run Odoo
   with `proxy_mode` so that the limits count the callers' addresses.
