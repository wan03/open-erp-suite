Reads Dominican vendor bills that arrive as PDF files with a text layer: series-B
invoices from suppliers that do not issue e-CF yet, the printed copy of an e-CF, and
consumer invoices. The file is read on the company's own server, in a separate process
with time and memory limits that can open no other file and no network connection.

Each file read gets a reading record. From its text the module proposes the supplier,
the fiscal number, the dates and the amounts of a draft vendor bill, says where each
value came from, and lists what is missing or does not add up. A value that was read is
only a suggestion until a person confirms it, and the module never posts a bill by
itself: not on upload, not in bulk and not from a scheduled action.

One document gives one bill. A file already read is not read twice; a document already
booked (the same supplier RNC and fiscal number) gets the file attached instead of a
second draft; and when the e-CF's XML arrives, before or after its PDF, there is still
one bill and the XML's data win.

The module is switched off by default: each company's accounting manager turns it on.
