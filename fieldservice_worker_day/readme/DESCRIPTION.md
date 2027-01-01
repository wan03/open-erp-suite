This module gives field technicians their day on a phone, at the address `/mi-dia`, and
gives the office what the phone did. This step holds the server side: the technician
group and the rules that show each technician only their own orders, the API the phone
screen talks to, time, materials, the on-site signature and the legal choices on
location and signer data. The phone screen itself comes in a later step against the
same API.

- **Technicians and their orders.** A user in the group _Field technician_ whose
  contact is a field service worker sees only the orders where that worker is the
  assignee or a support worker, in every company they may use. The worksheets, answers,
  photos and every record of this module that belongs to an order follow the same rule.
- **The day.** The API lists today's open orders in route order, late orders and orders
  completed today, with the worksheet, materials, time, signature, what still blocks
  completion, directions and call links (built as text; the server contacts no map
  service).
- **Changes sent once.** The phone sends each thing the technician did as a change with
  an id. The server applies each change once, in order, each on its own, and answers
  applied, duplicate or rejected with a Spanish message. Rejected changes are kept with
  what was sent, and the office sees and resolves them on the order. Clocks that are
  more than two minutes off are corrected.
- **Time.** Start, pause, resume and complete make time intervals, one running at a
  time per technician. A stopped interval becomes a timesheet line when the order has a
  project and the technician an employee; otherwise it waits for the office to review
  it.
- **Materials.** Goods marked _Used in field service_ or a free description, with a
  quantity. They are a record on the order and the report; they move no stock.
- **On-site signature.** The signer's name (and, if the company chose so, identity
  number), the drawing, and the SHA-256 of the summary the customer saw. A change made
  after signing voids the signature.
- **Legal choices.** Whether the technician's position is kept at start and completion,
  and what is asked of the signer. No default; every change is kept with who chose and
  when.

Nothing in this module is legal advice.
