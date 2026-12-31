1. Go to *Settings > General Settings*, block *Language models*.
2. Choose the *basis for sending personal data to the model*, and, to use a service in
   another country, the *sending of data to services in another country*. Choose
   according to your legal adviser's criteria: the application does not decide for
   you, and keeps who chose and when (*History of decisions*).
3. Turn on *Allow the use of language models* and set the monthly limits.
4. Press *Providers*, add a provider of one of the installed kinds, and press
   *Test connection*.

Notes:

- The Odoo server's `limit_time_real` must be above the providers' maximum waiting
  time, because requests are made while the user waits.
- The monthly limits are not locked across workers that send at the same moment: at
  most one request per worker may pass a limit.
- Masking does not catch local 7-digit numbers, names it was not told about, or
  addresses.
- Tell your customers, in your own privacy notice, that their data may be processed
  with language models (Ley 172-13, art. 5, numeral 3): this module does not write that
  notice for you.
