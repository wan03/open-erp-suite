"""Exit codes shared by every subcommand (specs/distribution.md R40)."""

OK = 0
ODOO_ERROR = 1
USAGE = 2
NOT_INSTALLED = 3
BACKUP_INTEGRITY = 4
BACKUP_VERSION = 5
BACKUP_MODULES = 6
DB_EXISTS = 7
DB_MISSING = 8
DB_UNREACHABLE = 9


class SuiteError(Exception):
    """An error that ends the command with `code` and prints `message`."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self):
        return self.message
