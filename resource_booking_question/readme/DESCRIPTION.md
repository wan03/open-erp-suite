This module lets a booking type of OCA's `resource_booking` ask questions, and keeps
the answers on each booking.

- **Questions.** Each type has an ordered list of questions. A question has a label,
  a hint shown under the field, a required flag, and a kind of answer: one line of
  text, several lines of text, one option, or any number of options. Questions
  answered with options have their own ordered list of options.
- **Answers.** Each booking keeps its answers. An answer remembers the question as it
  was asked and the answer as text, so renaming or deleting a question or an option
  later does not change what the customer answered.
- **In the meeting.** The description of the booking's meeting ends with the
  answers, one per line, so the people booked see them in their calendar.
- **Checking answers.** A method checks and cleans the answers that a booking page
  sends (required questions, length limits, single line, options of the question).
  The public booking pages of `website_resource_booking` use it.

Duplicating a type copies its questions; duplicating a booking does not copy its
answers.
