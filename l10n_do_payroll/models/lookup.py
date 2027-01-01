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


# Key of the lookups shared by the payslips of one computation, in the cursor's
# cache (issue #346).
LOOKUPS = "l10n_do_payroll_lookups"


class SharedLookups:
    """While several payslips are computed together, each figure, decision and
    snapshot is looked up once for all of them instead of once per payslip and
    rule (issue #346). Nothing a computation reads changes while it runs, and
    the lookups are dropped when it ends; what each payslip used, and the
    errors and warnings it found, are still recorded in its own collector."""

    def __init__(self, env):
        self.cache = env.cr.cache
        self.owner = False

    def __enter__(self):
        if LOOKUPS not in self.cache:
            self.cache[LOOKUPS] = {}
            self.owner = True
        return self.cache[LOOKUPS]

    def __exit__(self, *_exc):
        if self.owner:
            self.cache.pop(LOOKUPS, None)
        return False


def shared(env, *key):
    """The shared lookups of ``key`` while a computation runs (a dict), or None
    outside one."""
    lookups = env.cr.cache.get(LOOKUPS)
    if lookups is None:
        return None
    return lookups.setdefault(key, {})
