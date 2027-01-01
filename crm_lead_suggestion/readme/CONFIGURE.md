1. Set up language models first, in *Settings > General Settings*, block *Language
   models* (module `language_model_provider`): the legal choices, the switch and a
   provider.
2. Go to *CRM > Configuration > Settings*, block *Suggestions with a language model*.
3. Choose the provider, the data of the opportunity and of the contact that may be sent,
   how much of the conversation is sent, and whether names, e-mail addresses, phone
   numbers and identity numbers are masked (always on when the company sends only
   dissociated data).
4. Choose whether draft replies carry a notice, and its text. Choose according to your
   legal adviser's criteria: the application keeps who chose and when.
5. Turn on *Suggestions on opportunities*.
6. Give the group *Suggestions on opportunities: user* to the salespeople who may use
   them. No user has it after installation.

Notes:

- The Odoo server's `limit_time_real` must be above the provider's maximum waiting
  time: suggestions are generated while the salesperson waits.
- Contacts excluded from language models, and, when the setting is on, contacts on the
  e-mail or phone opt-out lists, are never sent.
- A suggestion is reused, without a new request, while the data that would be sent does
  not change, for the number of days set (0: never reused).
- Suggestions are deleted after the number of days set (at least 7).
