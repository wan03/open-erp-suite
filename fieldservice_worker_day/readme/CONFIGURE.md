1. As a field service manager who is also a settings administrator, open _Field
   Service > Configuration > Settings_. In the block on legal decisions, choose the
   retention of worksheets (from `fieldservice_worksheet`), whether the technician's
   location is kept, and what is asked of the person who signs on site. Until the
   three are chosen for a company, the technician's day shows only a message asking to
   tell the supervisor.
2. In the block _Technician's day_, choose the directions application and, if you
   want, the text shown to the customer above the signature.
3. To collect signatures, turn on on-site signature capture (from `fieldservice_sign`);
   to require one before completion, turn on its requirement too.
4. For each technician: give the user the group _Field technician_, make their contact a
   field service worker, and create an employee for the user in each company whose
   orders they work on, so that their time becomes timesheet lines. Give the orders a
   project that allows timesheets.
5. Mark the goods technicians may record as materials with _Used in field service_.
