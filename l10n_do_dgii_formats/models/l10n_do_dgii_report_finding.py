from odoo import fields, models

from ..const import SEVERITIES

RECORD_MODELS = [
    ("account.move", "Journal entry"),
    ("account.tax", "Tax"),
    ("res.partner", "Partner"),
    ("res.company", "Company"),
]


class L10nDoDgiiReportFinding(models.Model):
    """R55: one validation result, on a row or on the report."""

    _name = "l10n_do_dgii.report.finding"
    _description = "DGII report finding"
    _order = "report_id, line_id, id"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    line_id = fields.Many2one(
        "l10n_do_dgii.report.line", string="Row", ondelete="cascade", index=True
    )
    line_sequence = fields.Integer(related="line_id.sequence", string="Row number")
    severity = fields.Selection(
        [s for s in SEVERITIES if s[0] != "none"], required=True, default="error"
    )
    field_name = fields.Char(string="Field")
    field_label = fields.Char(string="DGII field", compute="_compute_field_label")
    message = fields.Char(required=True)
    record_ref = fields.Reference(RECORD_MODELS, string="Record to fix")

    def _compute_field_label(self):
        Line = self.env["l10n_do_dgii.report.line"]
        for finding in self:
            field = Line._fields.get(finding.field_name or "")
            finding.field_label = field.string if field else False

    def action_open_record(self):
        """R55: open the record to fix."""
        self.ensure_one()
        record = self.record_ref or self.line_id.move_id
        if not record:
            return False
        return record._get_records_action()
