This module gives field service technicians their day on the phone: a page at `/mi-dia`
that shows their own orders and lets them answer the worksheet, add photos and materials,
count their time, collect the customer's signature and complete the order, with or
without signal.

- **The day.** Orders of today, overdue orders and the ones completed today, with time,
  place, role (responsible or support), progress and buttons to call the place or open
  directions.
- **The order.** Instructions, the worksheet of `fieldservice_worksheet` with the same
  checks as the back office, photos made smaller on the phone before they are sent,
  materials, closing notes, start and pause of the time, the customer's signature over a
  summary of the work, and the list of what is still missing before the order can be
  completed.
- **Without signal.** Every tap and every word typed is first kept on the phone, then
  sent in order and tried again until the server has it. Nothing is lost when the page
  is closed, the phone is restarted or the signal comes and goes. Changes the server
  could not apply are listed on the phone.
- **Installable page.** The page can be added to the phone's home screen and opens
  without signal once it has been opened with signal.

The screen is in Spanish. Nothing in this module is legal advice.
