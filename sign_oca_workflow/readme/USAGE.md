**Sending a document**

1. Create a signature request in Sign (from a template or a PDF), add the signers and
   their roles, and send it. The checks of the setup gate run at that moment: the legal
   choices, an active consent text, an e-mail address for each signer, no contact twice
   with the same role and, when required, a recorded prior agreement.
2. On records that offer it, press "Send to sign". Choose between the record's document
   with a signature page and a template, check the signers, and press "Send".
3. The request gets its reference. Each signer receives an e-mail with their personal
   link and the SHA-256 fingerprint of the document that was sent.

**Signing order, deadline and reminders**

- In a template, the "Signing order" tab gives the step of each role. Signers of
  step 1 are invited first. The next step is invited when everyone in the previous
  one has signed. A signer whose turn has not come sees a page that says so.
- The deadline, the reminder interval and the number of reminders come from the
  template, or else from the company's defaults. They can be changed on the draft.
  On a sent request, "Change the expiry date" sets a later date or removes it, and
  asks for a reason.
- After the deadline, nobody can sign. The hourly job "Signature: expiry and
  reminders" marks the request as expired. It e-mails the responsible and the
  invited signers, and gives the responsible an activity.
- "Send the invitation again", on a signer line, sends a reminder at once.

**What the signer does on the page**

1. The page first says for whom the request is, with a masked e-mail address, and
   asks anyone else to stop and tell the company.
2. The signer reads the active consent text of the company, ticks the box and accepts.
   The text is fixed the first time the signer opens the page, and exactly what was
   shown is kept with its fingerprint, the time, the address and the browser.
3. If the signer has a code channel, they ask for a 6-digit code and type it. The code
   lasts 10 minutes and works once, in the browser where it was typed. A new code can be
   asked after 60 seconds, at once if the last one could not be delivered, and at most
   five in an hour, undelivered ones included. Five wrong entries lock a code; fifteen
   in a row block the verification until the responsible presses "Unblock the
   verification" on the signer line.
4. Then the signer fills the fields and signs, or refuses with a reason.

Signers who are partners of internal users of the company get no code by default;
others get the company's default channel. The responsible can change the channel of a
signer until that signer verifies a code. The signer lines show where the code goes,
the last verification and whether it is blocked. The code itself is never stored: only
a keyed digest that no user can read.

**Refusing, replacing and cancelling**

- A signer can refuse with a reason. The request closes. The responsible gets an
  e-mail and an activity. Signers who were invited or had signed are told that the
  request is closed, without the reason.
- "Replace the signer", on a signer line, gives a waiting or invited signer's place
  to another contact. The old link stops working.
- "Cancel the request" asks for a reason, and whether to include it in the notice to
  the signers who were invited or had signed.

**Following a request**

- The request form shows the reference, the fingerprints of the original and of the
  current document, each signer's state, and the evidence events.
- "Check evidence" recomputes every hash of the evidence record and says whether it is
  complete or from which event it no longer matches.
- If the stored PDF changes outside the signing process, the next signature is refused.
  A red banner appears on the form and the responsible gets an activity. Cancel the
  request and send a new one.
- To cancel a request, give a reason. A closed request (signed, cancelled, refused or
  expired) cannot be cancelled or changed. It can be deleted only by a sign
  administrator, and only after its retention date.

**Checking a fingerprint**

Anyone can compute the SHA-256 fingerprint of a PDF and compare it with the one in the
invitation or on the request:

- Linux: `sha256sum documento.pdf`
- macOS: `shasum -a 256 documento.pdf`
- Windows: `certutil -hashfile documento.pdf SHA256`

**When everyone has signed**

- The request is stamped: every page gets a footer line with the reference, the address
  of the check page and a verification code (the company setting "Stamp the pages"
  turns this off). The fingerprint of this final document is kept.
- The request gets the evidence package (`Evidencia <reference>.json`) and the
  completion certificate (`Certificado <reference>.pdf`). Each signer and the
  responsible receive the signed document and the certificate by e-mail. Under the
  legal choice "masked", the certificate sent to a signer masks the other signers'
  e-mail and IP address and leaves out their browser and location.
- For the number of days set in the settings, the signer's link offers both files for
  download; afterwards it asks the signer to request a copy from the company.

**How a third party checks a signed document**

1. Compute the SHA-256 fingerprint of the signed PDF (see above) and compare it with
   "Signed document fingerprint" on the certificate, or open `/verificar-firma` on the
   company's server and enter the verification code, or choose the PDF: the browser
   computes its fingerprint and sends only that.
2. Ask the company for the evidence package and run the script shipped with the module:

   ```
   python3 tools/verificar_evidencia.py Evidencia-FIRMA-2027-00001.json documento.pdf
   ```

   It needs only Python 3. It recomputes the hash of every event and the last hash of
   the record and, when a PDF is given, compares its fingerprint with the signed and
   the original document. It ends with code 0 when everything matches and 1 otherwise.
   Anyone can also recompute the hashes with another SHA-256 tool: each event is the
   JSON object of its fields `seq`, `type`, `at`, `request`, `signer`, `actor`, `ip`,
   `user_agent`, `doc_sha256` and `data`, written with sorted keys, no spaces and
   UTF-8 characters as they are; its hash is the SHA-256 of the previous hash, a newline
   and that JSON. The first previous hash is 64 zeros.
3. Compare the last hash of the record in the package with the one printed on a copy of
   the certificate that the signers received by e-mail.

The fingerprints show whether a file is the one recorded. The chain of events shows
that the record was not changed after the certificate went out, as long as someone
outside the company keeps that certificate. Times come from the company's server clock,
and a code shows control of an e-mail box or phone number at that time, not who the
person is.
