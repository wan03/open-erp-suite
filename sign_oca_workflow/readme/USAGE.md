**Sending a document**

1. Create a signature request in Sign (from a template or a PDF), add the signers and
   their roles, and send it. The checks of the setup gate run at that moment: the legal
   choices, an active consent text, an e-mail address for each signer, no contact twice
   with the same role and, when required, a recorded prior agreement.
2. On records that offer it, press "Send to sign". Choose between the record's document
   with a signature page and a template, check the signers, and press "Send".
3. The request gets its reference. Each signer receives an e-mail with their personal
   link and the SHA-256 fingerprint of the document that was sent.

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
