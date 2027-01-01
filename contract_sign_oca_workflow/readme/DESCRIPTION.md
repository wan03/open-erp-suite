This module lets the person responsible for an OCA contract send it to be signed online
with the signing workflow of `sign_oca_workflow`, and records on the contract when it
was signed.

- **«Enviar a firmar» on contracts.** Active contracts get a button that opens the
  sending wizard. The customer is proposed at step 1, with the company's default
  verification code, and the contract's responsible signs for the company at step 2,
  without a code: contracts usually bind both parties.
- **The document.** The contract's own report is printed once, at sending, and one or
  more signature pages are added after it, with a block for each signer. The request is
  named «Contrato <name of the contract>».
- **One request at a time.** While a request waits for signatures, no second request can
  be sent for the contract.
- **Changes cancel.** Changing the name, reference, date, customer, invoicing address,
  lines, payment terms, fiscal position, currency, notes or end date of a contract while
  its request waits cancels the request, and the signers are told why. Changing the
  responsible does not. A line changed, added or removed on its own counts too,
  including a renewal that moves a line's end date. Invoicing, which only moves the
  invoicing dates of the lines, does not cancel.
- **On completion.** The contract records «Firmado el» (the time of the last signature)
  and the completed request, and gets a note with the signed document and the completion
  certificate. Nothing else on the contract changes. A contract that renews keeps its
  signing date until it is signed again.
- **On the form and in searches.** A «Firmas» smart button lists the contract's
  requests, and the filters «Firmados» and «Sin firmar» find signed and unsigned
  contracts.

It implements phase I7 of `specs/sign_oca_workflow.md` (requirements R129 to R132).
