This module lets a salesperson send a quotation to be signed online with the signing
workflow of `sign_oca_workflow`, and brings the signature back to the order.

- **«Enviar a firmar» on quotations.** Draft and sent quotations get a button that opens
  the sending wizard. The customer is proposed as signer at step 1, with the company's
  default verification code. When the company says so, the salesperson signs for the
  company at step 2, without a code. The deadline is the quotation's expiration date, or
  the company's default validity.
- **The document.** The quotation's own report is printed once, at sending, and one or
  more signature pages are added after it, with a block for each signer. The request is
  named «Presupuesto S00001». Sending a draft quotation marks it as sent.
- **One request at a time.** While a request waits for signatures, no second request can
  be sent for the quotation, and the portal does not offer Odoo Community's own
  quotation signature as well.
- **Changes cancel.** Changing the lines, customer, pricelist, payment terms, currency,
  terms and conditions, expiration date, customer reference, order date, invoicing or
  delivery address or fiscal position of a quotation while its request waits cancels the
  request. The signers are told why, and the user sees a notification. Changing the
  salesperson does not cancel, nor does the order date that the confirmation sets.
- **On completion.** The order keeps the customer's name, signing time and signature
  image, and gets a note with the signed document and the completion certificate. The
  quotation is confirmed when the company asks for it, unless it is past its expiration
  date (the salesperson then gets a to-do) or it must be paid first (the payment
  confirms it, as in Odoo Community).
- **On the form.** A «Firmas» smart button lists the quotation's requests, and the
  «Firma electrónica» field shows the reference and state of the latest one.

It implements phase I6 of `specs/sign_oca_workflow.md` (requirements R122 to R128).
