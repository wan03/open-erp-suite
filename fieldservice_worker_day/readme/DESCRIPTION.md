This module gives field service technicians their day on the phone, at the address
`/mi-dia`, and gives the office what the phone did. The phone screen and the server it
talks to are in this one module.

- **Technicians and their orders.** A user in the group _Field technician_ whose
  contact is a field service worker sees only the orders where that worker is the
  assignee or a support worker, in every company they may use. The worksheets, answers,
  photos and every record of this module that belongs to an order follow the same rule.
- **The day.** Orders of today in route order, late orders and the ones completed
  today, with time, place, role (responsible or support), progress and buttons to call
  the place or open directions. Directions and call links are built as text; the server
  contacts no map service.
- **The order.** Instructions, the worksheet of `fieldservice_worksheet` with the same
  checks and the same messages as the back office, photos made smaller on the phone
  before they are sent, materials, closing notes, start and pause of the time, the
  customer's signature over a summary of the work, and the list of what is still
  missing before the order can be completed.
- **Without signal.** Every tap and every word typed is first kept on the phone, then
  sent in order as a change with an id, and tried again until the server has it. The
  server applies each change once, in order, each on its own. Nothing is lost when the
  page is closed, the phone is restarted or the signal comes and goes. Clocks that are
  more than two minutes off are corrected.
- **Changes not applied.** A change the server cannot apply is kept with what was sent
  and a Spanish message. The phone lists it; the office sees it on the order and marks
  it as resolved.
- **Time.** Start, pause, resume and complete make time intervals, one running at a
  time per technician. A stopped interval becomes a timesheet line when the order has a
  project and the technician an employee; otherwise it waits for the office to review
  it.
- **Materials.** Goods marked _Used in field service_ or a free description, with a
  quantity. They are a record on the order and the report; they move no stock.
- **On-site signature.** The signer's name (and, if the company chose so, identity
  number), the drawing, and the SHA-256 of the summary the customer saw. A change to the
  order after signing voids the signature, whichever phone sends it.
- **Legal choices.** Whether the technician's position is kept at start and completion,
  and what is asked of the signer. No default; every change is kept with who chose and
  when.
- **Installable page.** The page can be added to the phone's home screen and opens
  without signal once it has been opened with signal.

The screen is in Spanish. Nothing in this module is legal advice.
