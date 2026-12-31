# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from .figure import STATES


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_figure_ids = fields.One2many(
        "l10n_do.payroll.payslip.figure",
        "payslip_id",
        string="Figures used",
        readonly=True,
    )
    l10n_do_decision_ids = fields.One2many(
        "l10n_do.payroll.payslip.decision",
        "payslip_id",
        string="Decisions used",
        readonly=True,
    )

    l10n_do_credit_use_ids = fields.One2many(
        "l10n_do.payroll.payslip.credit",
        "payslip_id",
        string="ISR credits used",
        readonly=True,
    )

    @api.model
    def _l10n_do_stopped_by_decisions(self, company):
        """Count of the company's draft payslips stopped by each unanswered
        decision (R25): decision code -> count."""
        return {}


class HrPayslipFigure(models.Model):
    """A figure a payslip used, as it was then (R18)."""

    _name = "l10n_do.payroll.payslip.figure"
    _description = "Figure used by a payslip"
    _order = "payslip_id, code"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    version_id = fields.Many2one(
        "base.time.parameter.version", ondelete="set null", index=True
    )
    code = fields.Char(required=True)
    name = fields.Char()
    value = fields.Char()
    date_from = fields.Date(string="Version start")
    state = fields.Selection(STATES)
    source = fields.Char()
