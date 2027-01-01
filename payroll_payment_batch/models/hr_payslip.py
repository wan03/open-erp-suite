# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from .common import PAYROLL_GROUPS, period_text


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    net_pay_item_ids = fields.One2many(
        "account.move.line",
        "payroll_payslip_id",
        string="Net-pay items",
        readonly=True,
        groups="account.group_account_readonly",
    )
    net_pay_currency_id = fields.Many2one(
        related="company_id.currency_id", string="Net pay currency"
    )
    net_pay_pending = fields.Monetary(
        string="Pending payment",
        compute="_compute_net_pay_amounts",
        currency_field="net_pay_currency_id",
        groups=PAYROLL_GROUPS,
    )
    net_pay_held = fields.Monetary(
        string="Held",
        compute="_compute_net_pay_amounts",
        currency_field="net_pay_currency_id",
        groups=PAYROLL_GROUPS,
    )
    payroll_payment_line_ids = fields.One2many(
        "account.payment.line",
        "payroll_payslip_id",
        string="Bank payment lines",
        readonly=True,
        groups=PAYROLL_GROUPS,
    )

    # Net-pay item (R7-R9) -------------------------------------------------------------

    def _net_pay_item(self):
        """The journal item of the payslip's net pay, or an empty recordset."""
        self.ensure_one()
        return (
            self.env["account.move.line"]
            .sudo()
            .search(
                [
                    ("payroll_payslip_id", "=", self.id),
                    ("parent_state", "=", "posted"),
                ],
                limit=1,
            )
        )

    def _compute_net_pay_amounts(self):
        for slip in self:
            item = slip._net_pay_item() if slip.id else False
            if item:
                slip.net_pay_pending = item._payroll_residual()
                slip.net_pay_held = item._payroll_held_amount()
            else:
                slip.net_pay_pending = 0.0
                slip.net_pay_held = 0.0

    def _payroll_refresh_paid(self):
        """R9: paid when the net-pay item is fully reconciled and at least one of
        its reconciliations is with a payment or with a refund's net-pay item."""
        for slip in self.sudo():
            item = slip._net_pay_item()
            if not item:
                continue
            currency = item.company_id.currency_id
            paid = False
            if currency.is_zero(item.amount_residual):
                counterparts = (
                    item.matched_debit_ids.debit_move_id
                    | item.matched_credit_ids.credit_move_id
                )
                paid = any(
                    line.move_id.origin_payment_id
                    or (
                        line.payroll_payslip_id
                        and (line.payroll_payslip_id.credit_note or slip.credit_note)
                    )
                    for line in counterparts
                )
            if slip.paid != paid:
                slip.paid = paid

    def _net_pay_rule_lines(self):
        """R5: the lines with an amount that come from a net-pay rule."""
        self.ensure_one()
        currency = self.company_id.currency_id
        return self.line_ids.filtered(
            lambda line: (
                line.salary_rule_id.is_net_pay and not currency.is_zero(line.total)
            )
        )

    def _prepare_credit_line(
        self, line, amount, date, credit_account_id, move_line_analytic_ids
    ):
        """R7: the item of the net-pay line gets the employee's work contact and
        the link to its payslip (the credit item; the debit item of a refund)."""
        values = super()._prepare_credit_line(
            line, amount, date, credit_account_id, move_line_analytic_ids
        )
        if line.salary_rule_id.is_net_pay:
            slip = line.slip_id
            contact = slip.employee_id.work_contact_id
            if not contact:
                raise UserError(slip._payroll_no_contact_message())
            values["partner_id"] = contact.id
            values["payroll_payslip_id"] = slip.id
        return values

    def _payroll_no_contact_message(self):
        return self.env._(
            "The employee %(employee)s has no work contact; the module cannot "
            "record to whom their net pay is owed.",
            employee=self.employee_id.name,
        )

    def action_payslip_done(self):
        for slip in self:
            if not slip.employee_id.work_contact_id:
                raise UserError(slip._payroll_no_contact_message())
        return super().action_payslip_done()

    # Blocks while a payroll order pays the payslip (R21)

    def _payroll_check_not_in_order(self):
        """R21, P-E2."""
        for slip in self:
            item = slip._net_pay_item()
            lines = item._payroll_live_lines() if item else False
            if lines:
                raise UserError(
                    self.env._(
                        "Payslip %(number)s is in payment order %(order)s. Remove "
                        "it from the order or cancel the order before refunding or "
                        "cancelling the payslip.",
                        number=slip.number or slip.name,
                        order=", ".join(lines.order_id.mapped("name")),
                    )
                )

    def refund_sheet(self):
        self._payroll_check_not_in_order()
        return super().refund_sheet()

    def action_payslip_cancel(self):
        self._payroll_check_not_in_order()
        return super().action_payslip_cancel()

    # Texts of payroll orders (R11, R13)

    def _payroll_period_label(self):
        """R13: ``AAAA-MM`` or ``AAAA-MM-DD a AAAA-MM-DD``."""
        self.ensure_one()
        start, end = period_text(self.date_from, self.date_to)
        if end is None:
            return start
        return self.env._("%(start)s to %(end)s", start=start, end=end)

    def _payroll_communication(self, adjustment=False):
        """R13: no amount, wage, job or pay item name."""
        self.ensure_one()
        lang = self.company_id.partner_id.lang or self.env.lang
        slip = self.with_context(lang=lang)
        period = slip._payroll_period_label()
        if adjustment:
            return slip.env._("Payroll adjustment %(period)s", period=period)
        return slip.env._("Payroll %(period)s", period=period)

    # Pay by bank (R11, R12)

    @api.model
    def _payroll_reason(self, code, slip, **values):
        """The text of a skip reason of Appendix A, after "number (employee): "."""
        texts = {
            "P-S1": self.env._(
                "is not a confirmed payslip that can be paid (draft, cancelled or "
                "refund)."
            ),
            "P-S2": self.env._("is already paid."),
            "P-S3": self.env._("is already in order %(order)s."),
            "P-S4": self.env._(
                "%(amount)s is held by order %(order)s: the file may have reached "
                "the bank."
            ),
            "P-S5": self.env._("the employee has no bank account for the salary."),
            "P-S6": self.env._("account %(account)s is not trusted to send money."),
            "P-S7": self.env._(
                "account %(account)s does not belong to the employee's work contact."
            ),
            "P-S8": self.env._(
                "owes %(amount)s for the correction of %(original)s; it is neither "
                "paid nor deducted automatically."
            ),
            "P-S9": self.env._("has no linked net-pay item."),
            "P-S10": self.env._(
                "its structure has %(count)s rules flagged as net pay."
            ),
            "P-S11": self.env._(
                "belongs to another company or currency than the journal."
            ),
            "P-S12": self.env._("the net-pay account %(account)s is not reconcilable."),
        }
        text = texts[code] % values if values else texts[code]
        return f"{slip.number or slip.name} ({slip.employee_id.name}): {text}"

    def _payroll_salary_accounts(self):
        """The employee's active salary accounts, in the sequence of Community's
        salary distribution."""
        self.ensure_one()
        employee = self.employee_id.sudo()
        distribution = employee.salary_distribution or {}
        return employee.bank_account_ids.sorted(
            lambda account: (
                distribution.get(str(account.id), {}).get("sequence", 10**6),
                account.id,
            )
        )

    def _payroll_split(self, amount, accounts):
        """R12 step 1: fixed amounts first in sequence order, then the remainder
        by the percentage accounts, each share rounded half up to the cent and
        the last one taking the difference; with no percentage account, what
        remains goes to the first account. Returns [(account, amount)]."""
        self.ensure_one()
        currency = self.company_id.currency_id
        if len(accounts) == 1:
            return [(accounts, amount)]
        distribution = self.employee_id.sudo().salary_distribution or {}

        def info(account):
            data = distribution.get(str(account.id), {})
            return data.get("amount_is_percentage", True), data.get("amount") or 0.0

        shares = {}
        remaining = amount
        for account in accounts:
            is_percentage, value = info(account)
            if not is_percentage:
                share = currency.round(min(value, remaining))
                shares[account] = share
                remaining = currency.round(remaining - share)
        percentage_accounts = accounts.filtered(lambda account: info(account)[0])
        if percentage_accounts:
            base = remaining
            for index, account in enumerate(percentage_accounts):
                if index == len(percentage_accounts) - 1:
                    share = remaining
                else:
                    share = currency.round(base * info(account)[1] / 100.0)
                shares[account] = share
                remaining = currency.round(remaining - share)
        elif not currency.is_zero(remaining):
            first = accounts[0]
            shares[first] = currency.round(shares.get(first, 0.0) + remaining)
        return [
            (account, shares[account])
            for account in accounts
            if account in shares and currency.compare_amounts(shares[account], 0) > 0
        ]

    def _payroll_account_reason(self, account):
        """R12 step 3 (P-S6, P-S7): why an account cannot receive the salary, or
        None. Localisations add their own checks (DO-S2)."""
        self.ensure_one()
        if account.partner_id != self.employee_id.work_contact_id:
            return "P-S7", self._payroll_reason(
                "P-S7", self, account=account.acc_number
            )
        if not account.allow_out_payment:
            return "P-S6", self._payroll_reason(
                "P-S6", self, account=account.acc_number
            )
        return None

    def _payroll_slip_reason(self, journal, date):
        """Reasons that depend on the payslip alone (P-S1, P-S11, P-S10, P-S12),
        or None. Localisations add their own (DO-S1)."""
        self.ensure_one()
        if self.state != "done" or self.credit_note:
            return "P-S1", self._payroll_reason("P-S1", self)
        company = self.company_id
        journal_currency = journal.currency_id or journal.company_id.currency_id
        if company != journal.company_id or journal_currency != company.currency_id:
            return "P-S11", self._payroll_reason("P-S11", self)
        rule_lines = self._net_pay_rule_lines()
        if len(rule_lines) != 1:
            return "P-S10", self._payroll_reason("P-S10", self, count=len(rule_lines))
        account = rule_lines.salary_rule_id.sudo().with_company(company).account_credit
        if account and not account.reconcile:
            return "P-S12", self._payroll_reason(
                "P-S12", self, account=f"{account.code} {account.name}"
            )
        return None

    def _payroll_plan(self, journal, date):
        """R12 for one payslip: ``(code, text)`` when it is skipped, else
        ``(None, [(account, amount)])``."""
        self.ensure_one()
        reason = self._payroll_slip_reason(journal, date)
        if reason:
            return reason
        item = self._net_pay_item()
        if not item:
            return "P-S9", self._payroll_reason("P-S9", self)
        currency = self.company_id.currency_id
        if currency.is_zero(item._payroll_residual()):
            return "P-S2", self._payroll_reason("P-S2", self)
        lines = item._payroll_live_lines()
        held = item._payroll_held_amount()
        available = item._payroll_available()
        if currency.compare_amounts(available, 0) <= 0:
            if lines:
                return "P-S3", self._payroll_reason(
                    "P-S3", self, order=lines.order_id[:1].name
                )
            return "P-S4", self._payroll_held_reason(item)
        accounts = self._payroll_salary_accounts()
        if not accounts:
            return "P-S5", self._payroll_reason("P-S5", self)
        untouched = (
            not lines
            and currency.is_zero(held)
            and not item.matched_debit_ids
            and not item.matched_credit_ids
        )
        if untouched:
            plan = self._payroll_split(available, accounts)
        else:
            plan = [(accounts[0], available)]
        for account, _amount in plan:
            reason = self._payroll_account_reason(account)
            if reason:
                return reason
        return None, plan

    def _payroll_held_reason(self, item):
        """P-S4 (held amounts arrive with step 2)."""
        return self._payroll_reason("P-S4", self, amount="", order="")

    def _payroll_payment_status(self, item):
        """R18: paid, in_order, held, partial or unpaid."""
        self.ensure_one()
        currency = self.company_id.currency_id
        if self.paid:
            return "paid"
        if item._payroll_live_lines():
            return "in_order"
        if not currency.is_zero(item._payroll_held_amount()):
            return "held"
        if currency.compare_amounts(item._payroll_residual(), abs(item.balance)) < 0:
            return "partial"
        return "unpaid"

    # Corrections (R20, step 2)

    def _payroll_apply_corrections(self):
        """R20: offsets refunds before lines are computed (step 2)."""
        return True

    def _payroll_is_adjustment(self, item):
        """R13: whether a line pays what remains of a corrected payslip after R20
        offset an original that had been paid (step 2)."""
        return False
