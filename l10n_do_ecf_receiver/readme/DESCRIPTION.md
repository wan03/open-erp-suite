Receive the electronic fiscal documents (e-CF) that suppliers issue to a Dominican
company, as DGII requires of every electronic issuer.

- Publishes the reception service (`/fe/recepcion/api/ecf`), checks every delivered e-CF
  (buyer, DGII's XSD, digital signature, duplicates) and answers at once with a signed
  receipt (ARECF).
- Protects the four public services (reception, and the authentication and
  commercial-approval services of `l10n_do_ecf`) with rate and size limits, fixed error
  answers that reveal nothing, and a request log.
- Asks DGII for the status of each received e-CF, with a progressive back-off.
- Turns each received e-CF into a draft vendor bill with the original XML attached:
  supplier matched by RNC, taxes through a configurable mapping, foreign currency,
  discounts, credit and debit notes. Anything that cannot be matched is flagged for
  review; a bill is posted only once DGII accepted the document. The bills carry what
  DGII's 606 purchase report (`l10n_do_dgii_formats`) reads: the e-NCF as fiscal number,
  the modified e-NCF of notes, a proposed expense type, and goods or services per line.
- Lets an accountant approve or reject the purchase commercially (ACECF), sent to the
  supplier and to DGII.
