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
   asked after 60 seconds, at most five in an hour. Five wrong entries lock a code;
   fifteen in a row block the verification until the responsible presses "Unblock the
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
