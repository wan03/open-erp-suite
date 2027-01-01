# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""What a computation looked up: figures and decisions used, and the errors,
warnings and information it found (R11, R13, R21, R74)."""

from odoo.exceptions import UserError


class MissingItemsError(UserError):
    """A computation stopped by missing figures or decisions (R13); it carries
    the collector, so that callers can see what was missing."""

    def __init__(self, message, collector):
        super().__init__(message)
        self.collector = collector


class Collector:
    """Gathers every missing figure and decision of one computation, so that one
    message names all of them (R13), and what was used, for the payslip's
    snapshot (R18, R22)."""

    def __init__(self):
        self.errors = []
        # (code, message) of the checks of severity error (section I): they do not
        # stop the computation, they stop the confirmation
        self.check_errors = []
        # (code, message) of warnings (D-W1, D-W2) and information (D-I1...)
        self.warnings = []
        self.infos = []
        # code -> base.time.parameter.version used
        self.figures = {}
        # code -> l10n_do.payroll.decision.answer used
        self.decisions = {}
        # codes of the decisions the computation needed and found unanswered
        self.missing_decisions = []

    def error(self, message):
        if message not in self.errors:
            self.errors.append(message)

    def check_error(self, code, message):
        if (code, message) not in self.check_errors:
            self.check_errors.append((code, message))

    def warning(self, code, message):
        if (code, message) not in self.warnings:
            self.warnings.append((code, message))

    def info(self, code, message):
        if (code, message) not in self.infos:
            self.infos.append((code, message))

    def raise_if_errors(self):
        """Stop the computation with every error found, in one message."""
        if self.errors:
            raise MissingItemsError("\n".join(self.errors), self)
