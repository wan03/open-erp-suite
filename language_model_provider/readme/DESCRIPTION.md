A small layer to use language models that the business chooses and pays for itself:
a model on its own server or a paid service reached with its own key. Features of other
modules (for example suggestions on opportunities) build on it.

It adds:

- **providers**: how to reach one model (kind, address, model name, key, location,
  limits, prices), readable by every internal user, editable only by administrators;
- one **interface** for features, `provider._generate(request)`, that checks the
  company switch, the legal choices, the pause and the monthly limits before sending,
  and checks the answer after;
- per-company **settings**: a switch (off after installation), the legal choices on
  personal data and on sending data abroad (no default, every change kept with user
  and time), monthly limits and log retention;
- **contact exclusion and consent** on contacts;
- a **masker** that replaces names, e-mail addresses, phone numbers and identity
  numbers by placeholders before sending, and back after;
- a **request log** without any text sent or received, with figures per user, month
  and provider.

Nothing is sent until a person presses a button. Provider kinds come from other
modules; this module only has a test kind that works while automated tests run.
