1. Install the Dominican chart of accounts (`l10n_do`) on the company and set the
   company's RNC (or cédula), legal name, street and province.
2. Upload the company's signing certificate (PKCS#12 with its password) in
   *Settings > Technical > Certificates*. Its subject must carry the holder's RNC,
   cédula or passport as serialNumber.
3. In *Invoicing > Configuration > Settings > Dominican e-CF (DGII)*, select the
   certificate, the date from which the company is an electronic issuer, and switch
   *Issue e-CF* on. New companies start in the pre-certification environment; the
   *Create pre-certification ranges* button records DGII's test ranges.
4. Record the e-NCF ranges DGII authorised in *Invoicing > Configuration > Dominican
   e-CF > e-NCF ranges* (production ranges come from DGII's Oficina Virtual).
5. Sales journals without posted entries start using document types when e-CF is
   switched on. For bills the company documents itself (types 41, 43 and 47), create a
   purchase journal with *Use Documents* on.
6. Check the e-CF fields of taxes (billing indicator, additional-tax code, withholding);
   the module presets them for the `l10n_do` taxes whose meaning is clear.
7. Register the URLs shown in the settings with DGII for the commercial-approval and
   optional authentication services. They must be reachable over HTTPS on port 443.
8. Change environment only with *Change environment*, once no document waits for DGII.
9. Decide which certification authorities may vouch for your buyers. A system
   administrator uploads the root certificate (PEM or DER) of each Dominican
   accredited certification authority in *Invoicing > Configuration > Dominican e-CF >
   Trusted certification authorities*. A root can be limited to one company; a root
   left without a company is used for every company. The list starts empty, so until
   roots are added every commercial approval or receipt from a buyer waits for review
   unless its certificate is trusted on the buyer. System administrators and
   accounting managers see this menu item; only system administrators change the list.
