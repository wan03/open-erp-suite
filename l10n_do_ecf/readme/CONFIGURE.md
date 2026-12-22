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
10. Revocation lists. A certificate that chains to a trusted root still counts only if
    its certification authority has not revoked it. Each trusted root has a
    *Revocation lists* tab. When a root is added, the module creates an entry for each
    revocation-list address the root certificate itself publishes. It learns the
    addresses of the issuing CAs from the certificates that buyers send with their
    responses. The scheduled action *Refresh e-CF revocation lists* runs every hour.
    It downloads each list at least once a day, again in the two hours before the
    list expires, and on every run after that until a newer list arrives.
    - The first response under an issuing CA that the module has not seen waits for
      review until that CA's list is downloaded, and is then applied automatically.
      To avoid that wait, a system administrator can pre-load the CA's list: use
      *Add a line* on the tab, upload the issuing CA's certificate (PEM or DER; it
      must be the root itself or a CA the root signs directly, and allowed to sign
      revocation lists), and type the list's addresses, one per line.
    - *Download now* fetches a list at once. Archiving a list makes the module ignore
      it. Certificates that only an archived list covers then wait for review.
    - When a list cannot be downloaded and none is usable, the module assigns one
      activity to the administrator who added the root, or else to the first system
      administrator of the root's company. The activity is closed after the next
      successful download.
    - The server must reach the authorities' list addresses over HTTP (port 80) and
      HTTPS (port 443), following redirects to other hosts.
    - Accounting managers can read the lists of the roots they can see under
      *Dominican e-CF > Revocation lists*. Only system administrators change them.
11. Down payments. The group *Down payments* of the e-CF settings holds four choices,
    kept per company; only accounting managers change them:
    - *Deduction mode*: "Discount entry" (default) writes the deductions of a balance
      invoice as discounts. "Advance payment" leaves the whole order in the e-CF's
      totals and writes the down payments in MontoAvancePago and the rest in
      ValorPagar. The ITBIS of the down payment is then declared twice, on the
      deposit's e-CF and on the balance's; the form says so. Credit notes on a
      balance invoice always follow the way its e-CF was written.
    - *Deposit and balance types*: what happens when a balance invoice of type 31 or
      32 deducts a deposit invoiced with the other of these types: nothing (default),
      a warning on the draft and in the chatter, or a refusal.
    - *Deposit line without product*: a deposit line without product is goods
      (default), or follows the order: a service when every line of its sales order
      is a service.
    - *Withholding on a deduction*: a down-payment deduction that carries a
      withholding tax is refused (default), or its withheld amount is spread over the
      items of the same ITBIS rate that carry the same kind of withholding.
