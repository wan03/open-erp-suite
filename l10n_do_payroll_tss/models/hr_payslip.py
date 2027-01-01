# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R23 of specs/l10n_do_payroll_filings.md: the ISR salary of each payslip,
stored with the payroll's other values for the TSS files."""

from odoo import fields, models

from odoo.addons.l10n_do_payroll.models.payslip_control import SEALING

from .tss_format import money


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_salary_isr = fields.Float(
        string="ISR salary of the period",
        digits="Payroll",
        readonly=True,
        copy=False,
        help="The payslip's earnings that go to the salary field of the TSS file "
        "and are taxable for ISR.",
    )

    def _l10n_do_tss_salary_isr(self):
        """R23: the sum of the payslip's pay items whose TSS-file field is the
        salary (D7 as the payslip resolved it) and whose ISR flag is taxable."""
        self.ensure_one()
        d7 = self.l10n_do_decision_ids.filtered(lambda d: d.code == "D7")[:1]
        total = money(0)
        for line in self.sudo().line_ids:
            rule = line.salary_rule_id
            if not rule or not rule._l10n_do_is_pay_item():
                continue
            field = rule.l10n_do_tss_field
            if field == "d7":
                field = "salary" if d7.option_code == "si" else "other"
            if field == "salary" and rule.l10n_do_isr == "taxable":
                total += money(line.total)
        return float(total)

    def _l10n_do_store(self, computation):
        """R23: written whenever the payroll stores its other values."""
        res = super()._l10n_do_store(computation)
        self.sudo().write({"l10n_do_salary_isr": self._l10n_do_tss_salary_isr()})
        return res

    def _l10n_do_tss_fill_salary_isr(self):
        """R23, at installation: the ISR salary of the Dominican payslips
        computed before, from their lines and the current flags of their pay
        items; each confirmed one says so in its chatter."""
        for payslip in self.sudo().filtered(lambda p: p._l10n_do_applies()):
            salary = payslip._l10n_do_tss_salary_isr()
            payslip.with_context(**{SEALING: True}).write(
                {"l10n_do_salary_isr": salary}
            )
            if payslip.state == "done":
                payslip.message_post(
                    body=self.env._(
                        "The ISR salary of the period (%(amount)s) was computed when "
                        "the TSS files were installed, from this payslip's lines and "
                        "the current flags of its pay items: the lines do not keep "
                        "the flags they were computed with.",
                        amount=f"{salary:,.2f}",
                    ),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
