This module adds worksheets to OCA field service orders: the same checks, readings and
photos for every job of a kind, answered in the back office (and, with
`fieldservice_worker_day`, on the technician's phone), with required answers that stop
the order from being completed until they are given.

- **Worksheet templates.** A template is a named, ordered list of questions of six fixed
  kinds: section heading, yes/no, number (limits, decimals, unit), text (maximum
  length), single choice and photos (minimum and maximum). A question can be shown only
  when an earlier yes/no or single-choice question has a given answer. Templates are not
  a form designer: no field, view or code is created or evaluated per question.
- **Which worksheet an order gets.** When an order is created, and when its order
  template, type or categories change while nothing is answered, it gets a copy of the
  order template's worksheet template, else of the first active template of its type,
  else of its categories. Later edits of the template do not change existing copies. A
  dispatcher can set, clear or copy again the template while nothing is answered.
- **Answers.** Each answer is checked (limits after rounding, text length, the option of
  the question, photo content and size), keeps who answered, when and from where, and
  every change is kept in the order's answer history. A hidden question keeps its
  answer.
- **Pending to complete.** Every visible required question without an answer is a reason
  the order cannot be completed. The order form lists the reasons, the order card shows
  their number, and completing the order is refused with one message listing them.
  Cancelling is never blocked.
- **Report.** The order report prints the worksheet's visible questions and answers,
  with the photos.
- **Retention.** A completed order's worksheet, photos and history cannot be deleted
  before a date set by the company's legal choice of retention period. The choice has no
  default; who chose what and when is kept in a read-only history.

Nothing in this module is legal advice.
