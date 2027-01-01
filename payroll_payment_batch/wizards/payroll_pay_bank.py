# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..models.common import PAYROLL_GROUPS


class PayrollPayBank(models.TransientModel):
    """R11: “Pay by bank” from a pay run or a selection of payslips."""

    _name = "payroll.pay.bank"
    _description = "Pay salaries by bank"

    run_id = fields.Many2one("hr.payslip.run", string="Pay run", readonly=True)
    payslip_ids = fields.Many2many("hr.payslip", string="Payslips", readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    allowed_method_line_ids = fields.Many2many(
        "account.payment.method.line",
        string="Usable payment methods",
        compute="_compute_allowed_method_line_ids",
        compute_sudo=True,
    )
    payment_method_line_id = fields.Many2one(
        "account.payment.method.line",
        string="Payment method",
        domain="[('id', 'in', allowed_method_line_ids)]",
    )
    journal_id = fields.Many2one(
        related="payment_method_line_id.journal_id", string="Bank journal"
    )
    date = fields.Date(string="Execution date")
    description = fields.Char()
    order_id = fields.Many2one(
        "account.payment.order",
        string="Add to order",
        domain="[('payroll_order', '=', True), ('state', '=', 'draft'), "
        "('journal_id', '=', journal_id)]",
        help="Optionally, a draft payroll order of the same journal to add the "
        "payslips to.",
    )
    date_warning = fields.Char(compute="_compute_date_warning")
    state = fields.Selection(
        [("form", "Form"), ("done", "Done")], default="form", readonly=True
    )
    result_order_id = fields.Many2one(
        "account.payment.order", string="Order", readonly=True
    )
    result_added = fields.Integer(string="Payslips added", readonly=True)
    result_skipped = fields.Text(string="Payslips skipped", readonly=True)

    @api.depends("company_id")
    def _compute_allowed_method_line_ids(self):
        """R11: outbound, usable in payment orders, of a bank journal of the
        company, with an outstanding payments account (R19). Payroll users need
        not read journals to choose one."""
        for wizard in self:
            wizard.allowed_method_line_ids = wizard._payroll_method_lines()

    def _payroll_method_lines(self):
        self.ensure_one()
        return (
            self.env["account.payment.method.line"]
            .sudo()
            .search(
                [
                    ("payment_type", "=", "outbound"),
                    ("payment_order_ok", "=", True),
                    ("journal_id.type", "=", "bank"),
                    ("company_id", "=", self.company_id.id),
                    ("payment_account_id", "!=", False),
                ]
            )
        )

    @api.onchange("company_id")
    def _onchange_company_id_method(self):
        lines = self._payroll_method_lines()
        if self.payment_method_line_id not in lines:
            self.payment_method_line_id = lines if len(lines) == 1 else False

    @api.depends("date", "company_id")
    def _compute_date_warning(self):
        for wizard in self:
            wizard.date_warning = (
                wizard.company_id._payroll_date_warning(wizard.date)
                if wizard.date
                else False
            )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        context = self.env.context
        model = context.get("active_model")
        ids = context.get("active_ids") or (
            [context["active_id"]] if context.get("active_id") else []
        )
        today = fields.Date.context_today(self)
        if model == "hr.payslip.run" and ids:
            run = self.env["hr.payslip.run"].browse(ids[:1])
            values["run_id"] = run.id
            values["company_id"] = run.company_id.id
            values["date"] = max(run.date_end, today)
            values["description"] = self.env._("Payroll %(period)s", period=run.name)
        elif model == "hr.payslip" and ids:
            slips = self.env["hr.payslip"].search([("id", "in", ids)])
            values["payslip_ids"] = [fields.Command.set(slips.ids)]
            first = slips.sorted(lambda slip: (slip.number or "", slip.id))[:1]
            values["company_id"] = first.company_id.id
            values["date"] = max(first.date_to, today)
            values["description"] = self.env._(
                "Payroll %(period)s", period=first._payroll_period_label()
            )
        return values

    def _payroll_slips(self):
        """R42: only the payslips the user can read."""
        self.ensure_one()
        Payslip = self.env["hr.payslip"]
        if self.run_id:
            domain = [("payslip_run_id", "=", self.run_id.id)]
        else:
            domain = [("id", "in", self.payslip_ids.ids)]
        return Payslip.search(domain).sorted(lambda slip: (slip.number or "", slip.id))

    def _payroll_check_before(self, slips):
        """Checks before anything is computed; localisations add theirs."""
        if not (self.env.su or self.env.user.has_group(PAYROLL_GROUPS)):
            raise AccessError(self.env._("Only payroll users can pay salaries."))
        if (
            not self.payment_method_line_id
            or not self.date
            or self.payment_method_line_id not in self._payroll_method_lines()
        ):
            raise UserError(
                self.env._("Choose the payment method and the execution date.")
            )
        self.env["account.payment.order"]._payroll_check_method(
            self.payment_method_line_id
        )

    def _payroll_pay(self):
        """Returns {"order": order or None, "added": payslips, "skipped":
        [(payslip, code, text)]}."""
        self.ensure_one()
        slips = self._payroll_slips()
        self._payroll_check_before(slips)
        journal = self.payment_method_line_id.sudo().journal_id
        slips._payroll_apply_corrections()
        plans = []
        skipped = []
        for slip in slips:
            code, result = slip._payroll_plan(journal, self.date)
            if code:
                skipped.append((slip, code, result))
            else:
                plans.append((slip, result))
        if not plans:
            raise UserError(
                "\n".join(
                    [self.env._("No payslip was added to the order:")]
                    + [text for _slip, _code, text in skipped]
                )
            )
        if self.order_id and (
            self.order_id.state != "draft"
            or not self.order_id.payroll_order
            or self.order_id.sudo().journal_id != journal
        ):
            raise UserError(
                self.env._(
                    "Payslips can be added only to a draft payroll order of the "
                    "same journal."
                )
            )
        order = self.order_id or self.env["account.payment.order"].create(
            self._payroll_order_values()
        )
        line_values = []
        for slip, plan in plans:
            item = slip._net_pay_item()
            communication = slip._payroll_communication(
                adjustment=slip._payroll_is_adjustment(item)
            )
            for account, amount in plan:
                line_values.append(
                    {
                        "order_id": order.id,
                        "move_line_id": item.id,
                        "payroll_payslip_id": slip.id,
                        "partner_id": slip.employee_id.work_contact_id.id,
                        "partner_bank_id": account.id,
                        "currency_id": slip.company_id.currency_id.id,
                        "amount_currency": amount,
                        "communication": communication,
                        "communication_type": "free",
                        "date": self.date,
                    }
                )
        self.env["account.payment.line"].create(line_values)
        return {
            "order": order,
            "added": self.env["hr.payslip"].union(*[slip for slip, _plan in plans]),
            "skipped": skipped,
        }

    def _payroll_order_values(self):
        return {
            "payroll_order": True,
            "payment_type": "outbound",
            "company_id": self.company_id.id,
            "payment_method_line_id": self.payment_method_line_id.id,
            "date_prefered": "fixed",
            "date_scheduled": self.date,
            "description": self.description,
        }

    def action_pay(self):
        self.ensure_one()
        result = self._payroll_pay()
        self.write(
            {
                "state": "done",
                "result_order_id": result["order"].id,
                "result_added": len(result["added"]),
                "result_skipped": "\n".join(text for _s, _c, text in result["skipped"]),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": self.env._("Pay by bank"),
        }

    def action_open_order(self):
        self.ensure_one()
        return self.result_order_id._payroll_form_action()
