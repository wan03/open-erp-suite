Upload PDF bills on a purchase journal, send them to the journal's e-mail alias, or
attach them in a draft bill's chatter. Each PDF that carries no XML document is read: a
few files while you wait, the rest a moment later by the scheduled action, which tells
you when they are done. Files that are not PDFs go through the usual import.

The menu Accounting › Vendors › Read documents lists every file read, with its state and
the reason when nothing could be read. "Read again" reads a file a second time.

A read bill stays a draft until a person has checked and confirmed its values, and it is
posted only by a person. On the bill, the tab "Document reading" lists each value with
where it came from, and the checks still open. Change a value there or on the bill
itself; an amount you change rebuilds the bill's lines unless someone has edited them by
hand, in which case the tab offers to rebuild them. "Confirm values" confirms what is
left once no error is open, after showing the warnings.

"Post" is refused, with every reason listed, while the values are not confirmed or a
legal setting the bill needs has not been chosen, and, depending on those settings,
until the e-CF XML arrives or a valid check on DGII's page has been recorded. "Check on
DGII's page" shows the link or the lookup hint and records what you saw; the record
cannot be changed afterwards. "Ask the supplier for the XML" opens an e-mail to the
supplier. Automatic posting and posting by a scheduled action never apply to a read
bill.

One document, one bill:

- the same file read again (by hand and by e-mail, or twice in one upload) is marked
  "Same file already read" and points to the first reading;
- a document whose supplier RNC and fiscal number are already on a bill (draft or
  posted) is attached to that bill, with a note when its amounts differ; when several
  bills have them, the file is refused and the bills are listed;
- when a person's correction makes a draft match a booked document, the draft shows the
  error "already booked" and offers "Attach to the existing bill and discard this
  draft";
- the XML of an e-CF wins: when it arrives after the PDF, the read draft is rebuilt from
  it (same bill, the PDF stays its main attachment, a note lists what a person had
  changed); a posted read bill is linked to the XML without changes, and "Rebuild from
  the XML" resets it to draft and rebuilds it. When the XML came first, the PDF is
  attached to its bill.
