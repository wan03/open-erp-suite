This module completes the OCA softphone (`voip_oca`) with a call log that is useful for
sales and support work:

- every call is linked to the record it was made from (a contact, or any document with a
  chatter) and keeps that record's name;
- phone numbers are normalised to the international E.164 form with Odoo Community's
  phone validation, so that `809-555-0100` and `+1 809 555 0100` find the same contact;
  when a number cannot be read in full, contacts are matched on its last digits; a
  contact whose stored number has no E.164 form (for example one saved without a
  country) is matched on the number as written;
- incoming callers are identified, and the softphone shows who is calling, or the list
  of contacts when several share the number, or "Unknown caller";
- each PBX gets a dial format (international with or without `+`, or as dialled from the
  company's country) and an optional outbound prefix;
- calls record their duration, final state (answered, aborted, missed, rejected with the
  SIP status code) and an outcome;
- when a call ends, a wrap-up panel asks for the outcome and a note, can mark the
  activity the call came from as done and can schedule a follow-up call;
- an internal note with the call's summary is logged in the linked record's chatter;
- salespeople see only their own calls; "All calls" users (administrators) see every
  call of their companies and may correct or delete them.

`voip_oca_crm` adds leads and opportunities on top of it.
