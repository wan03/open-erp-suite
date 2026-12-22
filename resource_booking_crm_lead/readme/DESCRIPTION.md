This module connects OCA's `resource_booking` to CRM: a booking type can make a lead or
an opportunity for each booking, so that sales can follow up on booked demos and
meetings.

- **Per type.** A booking type says whether its bookings make a lead, whether as a lead
  or an opportunity, for which sales team and salesperson, with which tags, and whether
  an open lead of the same customer is reused instead.
- **When.** The lead is made when the booking gets its time (its meeting). Moving the
  booking later makes no new lead.
- **What it holds.** The name of the type and of the customer; the customer and their
  contact data (as typed on the public booking page when `website_resource_booking` is
  installed); the time in the type's time zone, the duration, the seats, and every
  answer given when booking; the campaign, source and medium the visitor came from.
- **Salesperson.** The type's salesperson, otherwise the first person booked who is a
  salesperson, otherwise nobody, so that CRM's own team assignment can act.
- **Reuse.** The newest open (not won) lead or opportunity of the customer's company or
  its contacts is linked and gets a note, instead of a new one.
- **Links and notes.** The booking shows its lead, the lead counts its bookings, and the
  booking's meeting appears among the lead's meetings. Moving or cancelling the booking
  posts a note on the lead, which is otherwise left alone.
- **Safe.** When the lead cannot be made, the booking is kept, and a note on the booking
  says why.

A lead made from a booking carries no marketing consent, and nobody is added to a
mailing list by booking.
