from odoo import api, fields, models

from ..const import SEVERITIES
from ..tools import texts


class L10nDoBillReadingCheck(models.Model):
    """R44: a coded finding on a reading, with its severity. It closes by
    itself when its condition no longer holds."""

    _name = "l10n_do_bill.reading.check"
    _description = "Check of a read document"
    _order = "reading_id, is_open desc, severity_order, id"
    _rec_name = "code"

    reading_id = fields.Many2one(
        "l10n_do_bill.reading", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="reading_id.company_id", store=True)
    move_id = fields.Many2one(
        related="reading_id.bill_id", store=True, index="btree_not_null"
    )
    code = fields.Char(required=True, readonly=True)
    # Tells two checks of the same code apart (a rate, a field).
    check_key = fields.Char(readonly=True)
    severity = fields.Selection(SEVERITIES, required=True, readonly=True)
    severity_order = fields.Integer(compute="_compute_severity_order", store=True)
    params = fields.Json(readonly=True)
    message = fields.Char(compute="_compute_message")
    is_open = fields.Boolean(string="Open", default=True, readonly=True)
    closed_by_id = fields.Many2one("res.users", string="Closed by", readonly=True)
    closed_at = fields.Datetime(string="Closed at", readonly=True)

    @api.depends("severity")
    def _compute_severity_order(self):
        order = {"error": 0, "warning": 1, "info": 2}
        for check in self:
            check.severity_order = order.get(check.severity, 3)

    @api.depends("code", "params")
    @api.depends_context("lang")
    def _compute_message(self):
        for check in self:
            check.message = texts.check_text(self.env, check.code, check.params or {})

    def _l10n_do_bill_closed_by(self):
        """R44: the value keys whose confirmation by a person closes this
        error (its "closes when" column); none for most checks."""
        self.ensure_one()
        if self.code == "several_qr":
            return ["fiscal_number"]
        if self.code == "qr_text_mismatch":
            return [row[0] for row in (self.params or {}).get("fields") or []]
        return []
