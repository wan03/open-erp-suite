This module adds a scheduling policy to the booking types of OCA's
`resource_booking`:

- **Minimum notice.** How many hours ahead a booking must be made. It is separate
  from the modification deadline, which still decides until when a booking can be
  changed or cancelled. A type can, for example, accept bookings two hours ahead but
  refuse changes in the last day.
- **Booking horizon.** How many days ahead a booking may start (0 means no limit).
- **Buffers.** Free time kept on the booked resources before and after each
  booking. Buffers may fall outside working time.
- **Seats.** Several bookings can share one time slot on the same resources, up to
  a number of seats per slot, with a limit of seats per booking. Each booking keeps
  its own meeting, so the people who book never see each other.
- **Simultaneous bookings.** Two requests that try to book the same resource at the
  same moment cannot both succeed: the second one is retried and then sees the slot
  taken.

The free times offered on `resource_booking`'s portal scheduling page follow the
policy too.
