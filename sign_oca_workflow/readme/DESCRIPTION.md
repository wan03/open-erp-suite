This module adds a signing workflow to OCA's `sign_oca`. It is meant for a company that
sends contracts, quotations or other PDFs to be signed online, and that needs a record
it can show a third party later.

- **Setup gate.** A sign administrator makes four legal choices (how the parties agree
  to sign electronically, which technical data of the signer are kept, what signers see
  about each other in the certificate, and how long requests are kept). Each option
  shows its effect and its source. Every change is kept in a history of decisions.
  Requests cannot be sent until the choices are made and a Spanish consent text is
  active.
- **Reference and original.** A sent request gets a reference such as
  `FIRMA-2027-00001`. Its PDF is kept, byte for byte, as the original, with its
  SHA-256 fingerprint. The invitation e-mail carries that fingerprint.
- **Integrity.** Before each signature, the stored PDF must still match its last
  fingerprint. Each signature records the fingerprints before and after. Once a request
  is sent, its document, signers and fingerprints cannot be changed by hand.
- **Evidence record.** Every step (sending, invitation, viewing, signing, cancelling,
  completion, and so on) is an evidence event chained by SHA-256 hashes. Events cannot
  be changed or deleted, and the chain can be checked from the request form.
- **Safer signer links.** Unknown or wrong links get the same "link not valid" page.
  Repeated guessing from one address is blocked for a while. Users who are not the
  signer need the link's token. Signer pages are not cached or indexed, and they don't
  leak the token to other sites. A signer's page receives only their own data.
- **Signing order.** Each signer has a step. Signers of the same step sign in any
  order, and the next step is invited when they have all signed. Templates hold the
  step of each role.
- **Deadline and reminders.** A request can have a deadline, checked at every signer
  action. An hourly job closes expired requests and tells the people involved. It
  also sends reminders at a set interval, up to a set number.
- **Refusing, replacing and cancelling.** A signer can refuse with a reason, which
  closes the request. The responsible can replace a signer who has not signed, and
  can cancel a request with a reason. The people involved are told, and each step is
  recorded.
- **Retention.** Closed requests are kept for the period chosen in the legal settings
  and cannot be deleted before it ends.
- **Sending from a record.** An abstract mixin lets other modules offer "Send to sign"
  on their records. The document can be the record's report followed by generated
  signature pages, or a template. When a watched field of the record changes, its
  pending request is cancelled.

Requests sent before the module was installed keep `sign_oca`'s behaviour. This module
does not decide any legal question for the company, and it makes no outside call.
