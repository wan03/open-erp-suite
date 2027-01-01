Test-only module. It holds acceptance test 43 of `specs/payroll_payment_batch.md`: in a
Dominican company whose portal payslip format is the pay stub of `l10n_do_payroll`, an
employee downloads their March 2026 pay stub from the portal of `payroll_portal`. The
test needs both modules, which do not depend on each other.

Do not install it on a database in use: it adds nothing but tests.
