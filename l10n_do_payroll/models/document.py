# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section M of specs/l10n_do_payroll.md: the payslip document "Volante de
pago" (R95-R97) and its email, for payroll officers and managers (R94)."""

from odoo import models
from odoo.exceptions import AccessError
from odoo.tools.misc import formatLang

PAYROLL_USER = "payroll.group_payroll_user"
# R95: the deductions, in this order; other deduction lines follow.
DEDUCTIONS = (
    "DO_SFS",
    "DO_AFP",
    "DO_DEP",
    "DO_ISR_BRUTO",
    "DO_CRED_IR13",
    "DO_CRED_IR18",
    "DO_ISR",
    "DO_ANT",
    "DO_DESC",
)
# Lines shown only when they have an amount.
OPTIONAL_DEDUCTIONS = ("DO_CRED_IR13", "DO_CRED_IR18", "DO_DEP")
EARNINGS = "DO_DEV"
DEDUCTION_CATEGORY = "DO_DED"


def _in_category(line, code):
    category = line.category_id
    while category:
        if category.code == code:
            return True
        category = category.parent_id
    return False


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    def _l10n_do_reversed_payslip(self):
        """For a refund, the payslip it reverses."""
        self.ensure_one()
        if not self.credit_note:
            return self.browse()
        return self.search([("refunded_id", "=", self.id)], limit=1)

    def _l10n_do_document(self):
        """What the document shows (R95, R96): its title, the fortnight, the
        payslip it corrects, the earnings and deductions with their amounts
        (opposite for a refund) and the net pay. Never the employer
        contributions, figures or decisions."""
        self.ensure_one()
        sign = -1 if self.credit_note else 1
        lines = self.line_ids.sorted(lambda x: (x.sequence, x.id))

        def amount(value):
            return formatLang(self.env, value, digits=2)

        def row(line):
            return {
                "name": line.salary_rule_id.name or line.name,
                "amount": amount(sign * line.total),
            }

        earnings = [row(line) for line in lines if _in_category(line, EARNINGS)]
        deductions = []
        for code in DEDUCTIONS:
            for line in lines.filtered(lambda x, code=code: x.code == code):
                if code in OPTIONAL_DEDUCTIONS and not line.total:
                    continue
                deductions.append(row(line))
        deductions += [
            row(line)
            for line in lines
            if line.code not in DEDUCTIONS and _in_category(line, DEDUCTION_CATEGORY)
        ]
        net = sum(lines.filtered(lambda x: x.code == "DO_NETO").mapped("total"))
        reversed_slip = self._l10n_do_reversed_payslip()
        if reversed_slip:
            title = self.env._(
                "Reversal of pay stub %(number)s",
                number=reversed_slip._l10n_do_label(),
            )
        else:
            title = self.env._("Pay stub")
        fortnight = False
        if self.struct_id and self.struct_id._l10n_do_kind() == "fortnightly":
            fortnight = (
                self.env._("First fortnight")
                if self.date_from.day == 1
                else self.env._("Second fortnight")
            )
        corrects = self.l10n_do_corrects_id
        version = self.contract_id
        employee = self.employee_id
        return {
            "title": title,
            "fortnight": fortnight,
            "corrects": corrects
            and self.env._(
                "Corrects pay stub %(number)s", number=corrects._l10n_do_label()
            ),
            "document": employee.identification_id or employee.passport_id or "",
            "document_label": self.env._("Cédula")
            if employee.identification_id
            else self.env._("Passport"),
            "hire_date": version.l10n_do_service_start() if version else False,
            "earnings": earnings,
            "deductions": deductions,
            "net": amount(sign * net),
        }

    def action_l10n_do_send(self):
        """R94: the email composer with the payslip document, for payroll
        officers and managers."""
        self.ensure_one()
        if not self.env.user.has_group(PAYROLL_USER):
            raise AccessError(
                self.env._("Only payroll officers and managers send payslips.")
            )
        self.check_access("read")
        template = self.env.ref("l10n_do_payroll.mail_template_volante_pago")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send pay stub"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_model": self._name,
                "default_res_ids": self.ids,
                "default_template_id": template.id,
                "default_partner_ids": self.employee_id.work_contact_id.ids,
                "default_composition_mode": "comment",
                "force_email": True,
            },
        }
