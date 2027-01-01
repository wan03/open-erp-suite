1. On a signing request in draft, set the verification code of a signer to "By
   WhatsApp". The signer's contact needs a mobile phone number in the "Phone" field.
2. Send the request. Sending is refused, with the reason, when the code cannot go by
   WhatsApp to a signer.
3. On the signer page, after the consent, the signer presses "Send code". The page
   says to which number (masked) the code went and then shows what WhatsApp reports:
   sent and not yet confirmed, delivered, read, or not delivered.
4. If WhatsApp could not deliver the code, the page says so. When the company allows it,
   the signer can press "Send the code by e-mail" at once, without waiting, and use the
   code from the e-mail.
5. In the request form, the "Signers" list shows the delivery status of each signer's
   last code. The evidence record holds the code events (sent, delivery failed with
   Meta's error code, verified, channel changed), never the code. An event that comes
   from Meta's webhook has no address or browser: those would be Meta's, not the
   signer's.
