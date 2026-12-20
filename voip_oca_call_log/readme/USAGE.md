Configure the PBX and each user's SIP account as `voip_oca` explains (Settings >
Technical > PBX Servers, and the VOIP tab of the user form). On the PBX, choose the
**Dial format** your provider expects and, if your PBX needs one to reach outside lines,
an **Outbound prefix**. In Settings > General Settings > Calls, **Digits to match** sets
how many final digits are compared when a caller's number cannot be read in full (0
turns this off).

To call, click a phone number on any saved record, or use the softphone's contacts,
activities, recent calls or keypad. The call is linked to the record, contact or
activity it was started from.

When a call ends, the wrap-up panel opens: pick what came of it, write a note, and
optionally mark the activity done or schedule a follow-up call, then **Save** (or
**Skip**). The linked record's chatter shows a note with the number, the user, the
duration and the outcome.

Calls are listed in Settings > Technical > Voip > Calls (and in CRM > Calls with
`voip_oca_crm`), with list, form, pivot and graph views. Contacts get a **Calls** button.
