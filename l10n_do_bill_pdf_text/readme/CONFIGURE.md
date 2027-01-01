Accounting managers switch reading on per company, in the company's accounting settings:
"Read vendor bills from PDF files". It is off by default and should stay off in
production until the duplicate checks of the next step are in (see the description).

Beside the switch are the default kind of purchase (services unless changed), the preset
values that come from published rules (ITBIS rates, fiscal types that do not expire),
and the legal settings, which have no default and record who chose them and when. They
are on Accounting › Configuration › Vendor bill reading, which also shows the rule each
option relies on and the history of changes. A bill that needs a setting nobody has
chosen yet cannot be posted, and the accounting managers get an activity to choose it.

Administrators can change the limits of the reading process in the system parameters
whose names start with `l10n_do_bill.`: files read while the user waits (5), seconds
spent on them (30), largest file in MiB (20), pages read (20), characters of text kept
(200,000), CPU seconds (30) and memory in MiB (1,024) of the reading process.
