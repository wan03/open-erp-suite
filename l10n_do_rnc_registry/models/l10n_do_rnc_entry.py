from odoo import api, fields, models
from odoo.exceptions import AccessError

from ..tools.listfile import plain
from ..tools.numbers import normalize

# R15: DGII status -> group. Any other text is "other".
STATUS_GROUPS = {
    "ACTIVO": "active",
    "SUSPENDIDO": "inactive",
    "CESE TEMPORAL": "inactive",
    "DADO DE BAJA": "closed",
    "ANULADO": "closed",
    "RECHAZADO": "closed",
}
GROUPS = [
    ("active", "Active"),
    ("inactive", "Inactive"),
    ("closed", "Closed"),
    ("other", "Other"),
]


def status_group(status):
    """R15"""
    if not status:
        return "other"
    return STATUS_GROUPS.get(status.strip().upper(), "other")


def status_group_sql(column):
    """R15 as an SQL expression on ``column`` (the import writes by SQL)."""
    cases = " ".join(
        f"WHEN '{status}' THEN '{group}'" for status, group in STATUS_GROUPS.items()
    )
    return f"(CASE {column} {cases} ELSE 'other' END)"


class L10nDoRncEntry(models.Model):
    """R14: one number of DGII's taxpayer list. Global (R4), written only by
    the import (R17)."""

    _name = "l10n_do_rnc.entry"
    _description = "DGII taxpayer list entry"
    _order = "number"
    _rec_name = "number"
    _rec_names_search = ["number", "legal_name", "trade_name"]

    _number_unique = models.Constraint("UNIQUE(number)", "The number must be unique.")

    number = fields.Char(required=True, readonly=True, index=True)
    legal_name = fields.Char(readonly=True, index="trigram")
    trade_name = fields.Char(readonly=True, index="trigram")
    activity = fields.Char(string="Economic activity", readonly=True)
    start_date = fields.Date(string="Start of operations", readonly=True)
    status = fields.Char(readonly=True)
    status_group = fields.Selection(
        GROUPS, compute="_compute_status_group", store=True, index=True
    )
    regime = fields.Char(string="Payment regime", readonly=True)
    listed = fields.Boolean(
        readonly=True,
        index=True,
        help="In the most recent list applied to the registry.",
    )
    first_listed_on = fields.Date(readonly=True)
    unlisted_on = fields.Date(string="Not listed since", readonly=True)
    previous_status = fields.Char(readonly=True)
    status_since = fields.Date(readonly=True)
    last_import_id = fields.Many2one(
        "l10n_do_rnc.import", string="Last import", readonly=True, ondelete="set null"
    )

    @api.depends("status")
    def _compute_status_group(self):
        for entry in self:
            entry.status_group = status_group(entry.status)

    @api.depends("number", "legal_name")
    def _compute_display_name(self):
        for entry in self:
            entry.display_name = " ".join(
                filter(None, [entry.number, entry.legal_name])
            )

    # R17: nobody writes entries through the ORM without sudo.
    def _check_import_only(self):
        if not self.env.su:
            raise AccessError(
                self.env._(
                    "Entries of the DGII taxpayer list are written only by its import."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        self._check_import_only()
        return super().create(vals_list)

    def write(self, vals):
        self._check_import_only()
        return super().write(vals)

    def unlink(self):
        self._check_import_only()
        return super().unlink()

    @api.model
    def _search_display_name(self, operator, value):
        """R18: search by number (exact after R6) or by name (contains)."""
        if operator in ("ilike", "=ilike", "like", "=like") and isinstance(value, str):
            digits = normalize(value)
            domain = [("legal_name", "ilike", value)]
            domain = ["|", ("trade_name", "ilike", value)] + domain
            if digits and digits == value.replace("-", "").replace(" ", ""):
                domain = ["|", ("number", "=", digits)] + domain
            return domain
        return super()._search_display_name(operator, value)

    def _plain_names(self):
        self.ensure_one()
        return {
            plain(" ".join((n or "").split()))
            for n in (self.legal_name, self.trade_name)
            if n
        }
