from odoo import fields, models

from ..const import TAX_CATEGORIES


class L10nDoDgiiReportTotal(models.Model):
    """R48: sum of one amount column over the rows."""

    _name = "l10n_do_dgii.report.total"
    _description = "DGII report column total"
    _order = "report_id, sequence"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    sequence = fields.Integer()
    field_name = fields.Char(string="Field")
    name = fields.Char(string="Column", required=True)
    amount = fields.Monetary(string="Total")


class L10nDoDgiiReportLedger(models.Model):
    """R48: a DGII tax category in the rows against the ledger."""

    _name = "l10n_do_dgii.report.ledger"
    _description = "DGII report ledger comparison"
    _order = "report_id, id"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    category = fields.Selection(TAX_CATEGORIES, string="DGII category", required=True)
    reported_amount = fields.Monetary(string="In first-report rows")
    ledger_amount = fields.Monetary(string="In the ledger")
    difference = fields.Monetary()
    move_ids = fields.Many2many(
        "account.move",
        "l10n_do_dgii_report_ledger_move_rel",
        "ledger_id",
        "move_id",
        string="Documents without a row",
    )


class L10nDoDgiiReportEcf(models.Model):
    """R50: e-CF sales left out of 607, by e-CF type."""

    _name = "l10n_do_dgii.report.ecf"
    _description = "DGII report e-CF sales summary"
    _order = "report_id, ecf_type"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    ecf_type = fields.Char(string="e-CF type", required=True)
    document_count = fields.Integer(string="Documents")
    amount_invoiced = fields.Monetary(string="Invoiced amount")
    amount_itbis = fields.Monetary(string="ITBIS")


class L10nDoDgiiReportDifference(models.Model):
    """R53: a row added, removed or changed since the previous sent version."""

    _name = "l10n_do_dgii.report.difference"
    _description = "DGII report difference with the previous version"
    _order = "report_id, id"

    report_id = fields.Many2one(
        "l10n_do_dgii.report", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="report_id.company_id", store=True, string="Company"
    )
    change = fields.Selection(
        [("added", "Added"), ("removed", "Removed"), ("changed", "Changed")],
        required=True,
    )
    move_id = fields.Many2one("account.move", string="Document")
    ncf = fields.Char(string="NCF")
    previous_text = fields.Char(string="Previous line")
    new_text = fields.Char(string="New line")
