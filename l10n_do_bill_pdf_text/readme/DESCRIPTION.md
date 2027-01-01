Reads Dominican vendor bills that arrive as PDF files with a text layer: series-B
invoices from suppliers that do not issue e-CF yet, the printed copy of an e-CF, and
consumer invoices. The file is read on the company's own server, in a separate process
with time and memory limits that can open no other file and no network connection.

Each file read gets a reading record. From its text the module proposes the supplier,
the fiscal number, the dates and the amounts of a draft vendor bill, says where each
value came from, and lists what is missing or does not add up. A value that was read is
only a suggestion until a person confirms it, and the module never posts a bill by
itself: not on upload, not in bulk and not from a scheduled action.

**Status: switched off by default.** The duplicate checks and the rule that an e-CF's
XML wins over its PDF come in a later step of this module. Until that step is merged,
leave the switch "Read vendor bills from PDF files" off on production companies.
