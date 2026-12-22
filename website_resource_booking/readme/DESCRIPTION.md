This module puts the booking types of OCA's `resource_booking` on the website, so that
customers can book a meeting themselves, without an account:

- **Booking pages.** `/booking` lists the published types of the website. Each type has
  its own page (`/booking/<page address>`) with a month calendar and the free times of
  the chosen day, in the visitor's time zone. The visitor can switch zone, and, when the
  type allows it, choose the person or resource to meet.
- **Booking form.** Name, email, an optional or required phone, the number of seats for
  group sessions, and the questions of `resource_booking_question`. A hidden field and
  the website's reCAPTCHA (when a key is configured) keep robots out, and a limit of
  future bookings per email stops one address from taking every free time.
- **Booking page for the customer.** A private link shows the booking and lets the
  customer add it to a calendar, move it to another free time, or cancel it, until the
  type's modification deadline.
- **Booking emails.** Confirmation, change, cancellation and reminder emails to the
  customer, each with a calendar file that updates the same calendar entry. They replace
  the calendar's own invitations for the customer; staff keep the calendar's
  notifications, and are told when a customer moves or cancels.

The free times follow the rules of `resource_booking_policy` (minimum notice, horizon,
buffers, seats).
