1. Install and configure `mail_gateway_whatsapp_document`: a WhatsApp gateway
   connected to Meta's Cloud API, with its webhook, so that delivery statuses arrive.
2. At Meta, create a message template of the category
   "Authentication" with the button that copies the code. Give the code a validity of
   10 minutes, the same as the signing code, and set the message's time to live to 10
   minutes or less, so that a late message is not delivered after the code expired.
   Wait until Meta approves it.
3. In Odoo, open the gateway and import its templates with the template
   synchronisation of OCA's `mail_gateway_whatsapp`. The template must show the state
   "Approved". The module fills the code itself: the field chosen for the template's
   placeholder is not used.
4. Go to Settings > Electronic signature, block "Code by WhatsApp": choose the
   WhatsApp account (a gateway of the company, or of no company) and the template.
5. Optionally allow signers to ask for the code by e-mail when WhatsApp fails.
6. To send codes by WhatsApp by default, set the default verification code to "By
   WhatsApp" in the same settings. Signers who are internal users of the company still
   get no code by default.
7. Record each signer's WhatsApp consent (opt-in) in the WhatsApp consents of
   `mail_gateway_whatsapp_document`. Without it, the request cannot be sent with a
   WhatsApp code for that signer.
