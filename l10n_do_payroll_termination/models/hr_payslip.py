# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Settlement payslips (R76, R77, R80-R83 of
specs/l10n_do_payroll_statutory_pay.md): the structure "Liquidación RD" and
its computation, what the settlement keeps for its document, the regular
payslip it replaces (T-E6), the partners of the net pay of a worker's death,
and what its confirmation, cancellation or reversal does to the termination
record."""

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.engine import money
from odoo.addons.l10n_do_payroll_christmas.models.christmas import CHRISTMAS_CODES

from .computation import SettlementComputation
from .res_company import SETTLEMENT_CODE

# The lines a settlement keeps only with an amount (R80: "no Christmas line"
# when D13 sends it to December).
DROPPED_AT_ZERO = ("DO_NAV",)


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_termination_id = fields.Many2one(
        "l10n_do.payroll.termination",
        string="Termination",
        readonly=True,
        copy=False,
        index="btree_not_null",
        help="The termination record whose settlement, or late days, this "
        "payslip pays.",
    )
    l10n_do_late_days = fields.Integer(
        string="Late days",
        readonly=True,
        copy=False,
        help="The days after the deadline of CT art. 86 that this complement pays.",
    )
    # R81: what the settlement document shows.
    l10n_do_term_service_years = fields.Integer(
        string="Years of service", readonly=True
    )
    l10n_do_term_service_months = fields.Integer(
        string="Months of service", readonly=True
    )
    l10n_do_term_service_days = fields.Integer(string="Days of service", readonly=True)
    l10n_do_term_window_from = fields.Date(string="Last year from", readonly=True)
    l10n_do_term_window_to = fields.Date(string="Last year to", readonly=True)
    l10n_do_term_ordinary = fields.Float(
        string="Ordinary salary of the last year", digits="Payroll", readonly=True
    )
    l10n_do_term_months = fields.Float(
        string="Months worked", digits=(16, 4), readonly=True
    )
    l10n_do_term_adw = fields.Char(string="Average daily wage", readonly=True)
    l10n_do_term_daily_rate = fields.Char(string="Daily rate", readonly=True)
    l10n_do_term_deadline = fields.Date(
        string="Payment deadline",
        readonly=True,
        help="The termination date plus ten days (CT art. 86).",
    )
    l10n_do_term_details = fields.Json(string="Detail of the lines", readonly=True)

    def _l10n_do_settlement_structure(self):
        """Whether the payslip is computed by this module's structure
        "Liquidación RD" (or a company's copy of it): a settlement, or the
        complement of its late days. Another structure for settlements keeps
        its own computation."""
        self.ensure_one()
        return (
            bool(self.struct_id)
            and self.struct_id.code == SETTLEMENT_CODE
            and self.struct_id._l10n_do_kind() == "offcycle"
            and self.struct_id.l10n_do_payslip_kind == "settlement"
        )

    def _l10n_do_is_settlement(self):
        self.ensure_one()
        return (
            self._l10n_do_settlement_structure()
            and self.l10n_do_payslip_kind == "settlement"
        )

    def _l10n_do_counts(self):
        """Not cancelled, not a refund and not reversed."""
        self.ensure_one()
        return (
            self.state != "cancel"
            and not self.credit_note
            and not self.l10n_do_reversed
        )

    # Computation ------------------------------------------------------------------

    def _l10n_do_computation(self, contracts):
        if self._l10n_do_settlement_structure():
            return SettlementComputation(self, contracts)
        return super()._l10n_do_computation(contracts)

    def get_lines_dict(self):
        lines = super().get_lines_dict()
        settlements = self.filtered(
            lambda p: p._l10n_do_applies() and p._l10n_do_settlement_structure()
        )
        if not settlements:
            return lines
        ids = set(settlements.mapped("employee_id").ids)
        return {
            key: line
            for key, line in lines.items()
            if not (
                line["code"] in DROPPED_AT_ZERO
                and line["employee_id"] in ids
                and not money(line.get("total") or 0)
            )
        }

    def _l10n_do_store(self, computation):
        res = super()._l10n_do_store(computation)
        if isinstance(computation, SettlementComputation):
            values = dict(computation.summary)
            values["l10n_do_term_details"] = computation.details or False
            self.sudo().write(values)
        return res

    # T-E6: the settlement replaces the regular payslip of its period ------------------

    def _l10n_do_replaced_message(self, date_from, date_to):
        self.ensure_one()
        return self.env._(
            "%(employee)s has a regular payslip from %(date_from)s to %(date_to)s "
            "that is not confirmed; the settlement replaces it.",
            employee=self.employee_id.name,
            date_from=date_from.strftime("%d/%m/%Y"),
            date_to=date_to.strftime("%d/%m/%Y"),
        )

    def _l10n_do_pending_regular(self):
        """For a settlement: the employee's regular payslips of its period that
        are not confirmed (T-E6)."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("id", "!=", self.id),
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "in", ("draft", "verify")),
                    ("credit_note", "=", False),
                    ("l10n_do_payslip_kind", "=", "regular"),
                    ("date_from", "<=", self.date_to),
                    ("date_to", ">=", self.date_from),
                ]
            )
            .filtered(lambda p: p._l10n_do_applies())
        )

    def _l10n_do_replacing_settlement(self):
        """For a regular payslip: a settlement of the employee, not cancelled or
        reversed, whose period touches its own (R80)."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("id", "!=", self.id),
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "!=", "cancel"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "settlement"),
                    ("l10n_do_termination_id", "!=", False),
                    ("date_from", "<=", self.date_to),
                    ("date_to", ">=", self.date_from),
                ],
                limit=1,
            )
            .filtered(lambda p: p._l10n_do_applies())
        )

    def _l10n_do_check_not_replaced(self):
        """T-E6: a regular payslip of a period that a settlement pays is
        refused while it is not confirmed."""
        for payslip in self:
            if (
                payslip.credit_note
                or payslip.state == "done"
                or not payslip._l10n_do_applies()
                or payslip._l10n_do_offcycle()
            ):
                continue
            if payslip._l10n_do_replacing_settlement():
                raise UserError(
                    payslip._l10n_do_replaced_message(
                        payslip.date_from, payslip.date_to
                    )
                )

    def compute_sheet(self):
        self._l10n_do_check_not_replaced()
        return super().compute_sheet()

    # Confirmation, cancellation, reversal ---------------------------------------------

    def _l10n_do_check_christmas_once(self):
        """R27, R29: a settlement pays the Christmas salary of the year less
        what was already paid of it (computation._christmas_salary): it is not
        a second one."""
        settlements = self.filtered(lambda p: p._l10n_do_is_settlement())
        for payslip in settlements:
            year = payslip._l10n_do_christmas_year_paid()
            if not year:
                continue
            employee = payslip.employee_id
            # The payslips confirmed together with this one that pay the same
            # Christmas salary count as paid.
            together = (self - payslip).filtered(
                lambda p, employee=employee, year=year: p.employee_id == employee
                and p._l10n_do_christmas_year_paid() == year
            )
            paid = employee._l10n_do_christmas_paid(year, exclude=self)
            for line in together.line_ids:
                if line.code in CHRISTMAS_CODES:
                    paid[line.code] += money(line.total)
            own = money(
                sum(
                    payslip.line_ids.filtered(lambda x: x.code == "DO_NAV").mapped(
                        "total"
                    )
                )
            )
            owed = employee.l10n_do_christmas_salary(
                year, date_to=payslip.date_to, payslip=payslip
            ).amount
            if own and own + sum(paid.values()) > owed:
                others = (
                    employee._l10n_do_christmas_payslips(year, exclude=self) | together
                )
                raise UserError(
                    payslip._l10n_do_christmas_duplicate_message(
                        year, others or payslip
                    )
                )
        return super(HrPayslip, self - settlements)._l10n_do_check_christmas_once()

    def _l10n_do_payslip_checks_all(self):
        checks = super()._l10n_do_payslip_checks_all()
        for payslip in self:
            if payslip._l10n_do_is_settlement():
                # The Christmas module's N-E1 compares whole Christmas salaries; a
                # settlement pays only what is left (checked on confirmation).
                checks[payslip] = [c for c in checks[payslip] if c[0] != "N-E1"]
        return checks

    def action_payslip_done(self):
        self.filtered(
            lambda p: p._l10n_do_applies() and not p.credit_note
        )._l10n_do_check_not_replaced()
        res = super().action_payslip_done()
        self._l10n_do_sync_terminations()
        return res

    def action_payslip_cancel(self):
        res = super().action_payslip_cancel()
        self._l10n_do_sync_terminations()
        return res

    def refund_sheet(self):
        """OCA links a payslip to its refund only once the refund is confirmed:
        the records of the payslips reversed follow them then (R80, R82)."""
        res = super().refund_sheet()
        self._l10n_do_sync_terminations()
        return res

    def _l10n_do_sync_terminations(self):
        """The termination records of these payslips, or of the payslips
        they refund, follow their settlement (R80, R82)."""
        payslips = self.sudo()
        originals = payslips.search([("refunded_id", "in", payslips.ids)])
        terminations = (payslips | originals).l10n_do_termination_id
        terminations._l10n_do_sync_settlement()

    # R77: the payees' share of the net pay --------------------------------------------

    def _l10n_do_payees(self):
        """The payees of a worker's death (R77) whose partners receive the net
        pay of this payslip, or none."""
        self.ensure_one()
        termination = self.sudo().l10n_do_termination_id
        if not termination or not (
            termination.reason == "art82" and termination.art82_ordinal == "2"
        ):
            return termination.payee_ids.browse()
        return termination.payee_ids

    def _l10n_do_entry_lines(self):
        """R77, R83: the net pay line of a settlement of a worker's death is
        split among the payees' partners, in their shares."""
        values = super()._l10n_do_entry_lines()
        payees = self._l10n_do_payees()
        if not payees:
            return values
        currency = self.company_id.currency_id
        net_accounts = set(
            self.line_ids.filtered(lambda x: x.code == "DO_NETO")
            .salary_rule_id.with_company(self.company_id)
            .mapped("account_credit")
            .ids
        )
        split = []
        for line in values:
            if line["account_id"] not in net_accounts or not (
                line["credit"] or line["debit"]
            ):
                split.append(line)
                continue
            for side in ("credit", "debit"):
                total = line[side]
                if not total:
                    continue
                left = total
                for index, payee in enumerate(payees):
                    if index == len(payees) - 1:
                        part = currency.round(left)
                    else:
                        part = currency.round(total * payee.share / 100.0)
                    left -= part
                    split.append(
                        dict(
                            line,
                            partner_id=payee.partner_id.id,
                            debit=part if side == "debit" else 0.0,
                            credit=part if side == "credit" else 0.0,
                        )
                    )
        return split

    def _l10n_do_is_paid(self):
        if super()._l10n_do_is_paid():
            return True
        payees = self._l10n_do_payees()
        if not payees:
            return False
        return bool(self._l10n_do_net_lines()) and all(
            line.reconciled for line in self._l10n_do_net_lines()
        )

    def _l10n_do_net_lines(self):
        """The lines of the payslip's entry that carry its net pay (R83): on
        the net pay account, with the employee, a payee or no partner."""
        self.ensure_one()
        slip = self.sudo()
        accounts = (
            slip.line_ids.filtered(lambda x: x.code == "DO_NETO")
            .salary_rule_id.with_company(slip.company_id)
            .mapped("account_credit")
        )
        partners = slip.employee_id.work_contact_id | slip._l10n_do_payees().partner_id
        return slip.move_id.line_ids.filtered(
            lambda line: line.account_id in accounts
            and (not line.partner_id or line.partner_id in partners)
        )

    def _l10n_do_net_paid_date(self):
        """The day the net pay was paid: the last date of the payments
        reconciled with its lines, once they are all reconciled; else None."""
        self.ensure_one()
        lines = self._l10n_do_net_lines()
        if not lines or not all(line.reconciled for line in lines):
            return None
        dates = [
            partial.debit_move_id.date
            for line in lines
            for partial in line.matched_debit_ids
        ] + [
            partial.credit_move_id.date
            for line in lines
            for partial in line.matched_credit_ids
        ]
        return max(dates) if dates else None

    @api.model
    def _l10n_do_from_moves(self, moves):
        return self.sudo().search([("move_id", "in", moves.ids)])
