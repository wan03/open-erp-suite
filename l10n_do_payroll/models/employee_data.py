# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Payroll lists on the employee (R33-R35): additional dependants, ISR
withholding agent and ISR credits."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PayrollDependant(models.Model):
    """An additional dependant whose SFS charge the employee pays (R33)."""

    _name = "l10n_do.payroll.dependant"
    _description = "Additional dependant"
    _order = "employee_id, date_start, id"
    _check_company_auto = True

    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="cascade", index=True, check_company=True
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, index=True
    )
    name = fields.Char(required=True)
    relationship = fields.Selection(
        [
            ("parent", "Parent"),
            ("parent_in_law", "Parent-in-law"),
            ("child", "Child over 21, or over 18 and not studying"),
            ("other", "Other"),
        ],
        required=True,
    )
    date_start = fields.Date(string="Start date", required=True)
    date_end = fields.Date(string="End date")

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for dependant in self:
            if dependant.date_end and dependant.date_end < dependant.date_start:
                raise ValidationError(
                    self.env._("A dependant cannot end before the day it starts.")
                )


class PayrollWithholdingAgent(models.Model):
    """Who withholds the employee's ISR, from a date (R34)."""

    _name = "l10n_do.payroll.withholding.agent"
    _description = "ISR withholding agent"
    _order = "employee_id, date_from desc, id desc"
    _check_company_auto = True

    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="cascade", index=True, check_company=True
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, index=True
    )
    date_from = fields.Date(string="From", required=True)
    kind = fields.Selection(
        [
            ("unico_empleador", "Only this employer"),
            ("esta_empresa", "This company is the single withholding agent"),
            ("otro_agente", "Another employer is the single withholding agent"),
        ],
        string="Situation",
        required=True,
        help="Regulation 139-98 art. 73: when the employee has several employers, "
        "one of them withholds the ISR on the sum of the pay.",
    )
    agent_rnc = fields.Char(
        string="RNC of the withholding agent",
        help="The employer that withholds the ISR, when it is another one.",
    )
    other_employer_ids = fields.One2many(
        "l10n_do.payroll.other.employer",
        "agent_id",
        string="Other employers",
        help="The other employers and their monthly pay, from the employee's IR-10.",
    )
    other_pay = fields.Float(
        string="Other employers' monthly pay",
        compute="_compute_other_pay",
        digits="Payroll",
    )

    @api.depends("other_employer_ids.monthly_pay")
    def _compute_other_pay(self):
        for row in self:
            row.other_pay = sum(row.other_employer_ids.mapped("monthly_pay"))

    @api.constrains("kind", "agent_rnc")
    def _check_agent_rnc(self):
        for row in self:
            if row.kind == "otro_agente" and not row.agent_rnc:
                raise ValidationError(
                    self.env._("Give the RNC of the employer that withholds the ISR.")
                )


class PayrollOtherEmployer(models.Model):
    """Another employer of the employee, with its monthly pay (R34)."""

    _name = "l10n_do.payroll.other.employer"
    _description = "Other employer of an employee"
    _order = "agent_id, id"

    agent_id = fields.Many2one(
        "l10n_do.payroll.withholding.agent",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="agent_id.company_id", store=True)
    rnc = fields.Char(string="RNC", required=True)
    name = fields.Char(required=True)
    monthly_pay = fields.Float(string="Monthly pay", digits="Payroll", required=True)


class PayrollIsrCredit(models.Model):
    """A credit against the employee's ISR notified by DGII (R35)."""

    _name = "l10n_do.payroll.isr.credit"
    _description = "ISR credit"
    _order = "employee_id, date_notified, id"
    _check_company_auto = True

    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="cascade", index=True, check_company=True
    )
    company_id = fields.Many2one(
        related="employee_id.company_id", store=True, index=True
    )
    credit_type = fields.Selection(
        [
            ("saldo_favor_ir13", "Balance in favour (IR-13)"),
            ("gastos_educativos_ir18", "Education expenses (IR-18)"),
        ],
        string="Type",
        required=True,
    )
    amount = fields.Float(digits="Payroll", required=True)
    date_notified = fields.Date(string="Notified on", required=True)
    dgii_reference = fields.Char(string="DGII reference")
    use_ids = fields.One2many(
        "l10n_do.payroll.payslip.credit", "credit_id", string="Uses", readonly=True
    )
    balance = fields.Float(
        compute="_compute_balance",
        digits="Payroll",
        help="The amount less what confirmed payslips used of it.",
    )

    @api.depends(
        "amount",
        "use_ids.amount",
        "use_ids.payslip_id.state",
        "use_ids.payslip_id.credit_note",
    )
    def _compute_balance(self):
        for credit in self:
            # A refund gives back what the payslip it reverses used (R79).
            used = sum(
                -use.amount if use.payslip_id.credit_note else use.amount
                for use in credit.use_ids
                if use.payslip_id.state == "done"
            )
            credit.balance = credit.amount - used

    @api.constrains("amount")
    def _check_amount(self):
        for credit in self:
            if credit.amount <= 0:
                raise ValidationError(self.env._("A credit is a positive amount."))

    @api.depends("credit_type", "dgii_reference", "date_notified")
    def _compute_display_name(self):
        types = dict(self._fields["credit_type"]._description_selection(self.env))
        for credit in self:
            credit.display_name = " ".join(
                part
                for part in (
                    types.get(credit.credit_type, ""),
                    credit.dgii_reference or "",
                )
                if part
            )


class HrPayslipCredit(models.Model):
    """What a payslip took from an ISR credit (R35, R52)."""

    _name = "l10n_do.payroll.payslip.credit"
    _description = "ISR credit used by a payslip"
    _order = "payslip_id, id"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    credit_id = fields.Many2one(
        "l10n_do.payroll.isr.credit", required=True, ondelete="restrict", index=True
    )
    credit_type = fields.Selection(related="credit_id.credit_type")
    use = fields.Selection(
        [("isr", "Reduces the ISR"), ("refund", "Refunded")],
        default="isr",
        required=True,
    )
    amount = fields.Float(digits="Payroll", required=True)
