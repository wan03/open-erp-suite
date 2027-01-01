# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Christmas payslips (R20-R30 of specs/l10n_do_payroll_statutory_pay.md):
their year, complement and what they keep of the computation; one Christmas
salary per employee and year, paid either by a Christmas payslip or by a
settlement, never both (R27, R29); and the differences after December (R30)."""

from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.models.engine import ZERO, money
from odoo.addons.l10n_do_payroll.models.ordinary_salary import month_end

from .christmas import CHRISTMAS_CODES, LEGAL
from .computation import ChristmasComputation

STASH = "l10n_do_payroll_computations"
# A Christmas payslip keeps these lines even at zero; the others only with an
# amount (test B1: "no SFS, AFP, ISR or INFOTEP line").
KEPT_LINES = (LEGAL, "DO_BRUTO", "DO_TOTAL_DESC", "DO_NETO")
DECEMBER = 12


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_christmas_year = fields.Integer(
        string="Year of the Christmas salary",
        index=True,
        help="The calendar year whose Christmas salary the payslip pays.",
    )
    l10n_do_christmas_complement = fields.Boolean(
        string="Christmas salary complement",
        readonly=True,
        help="Pays the difference found after December's payslip.",
    )
    l10n_do_christmas_origin_id = fields.Many2one(
        "hr.payslip",
        string="Complements",
        readonly=True,
        index="btree_not_null",
        help="The Christmas payslip whose difference this complement pays.",
    )
    l10n_do_christmas_uncapped = fields.Boolean(
        string="Pay one twelfth without the cap",
        compute="_compute_l10n_do_christmas_uncapped",
        store=True,
        readonly=False,
        help="When the cap of five minimum wages applies, the additional "
        "Christmas salary pays the rest of one twelfth of the year's ordinary "
        "salary.",
    )
    l10n_do_christmas_ordinary = fields.Float(
        string="Ordinary salary of the year", digits="Payroll", readonly=True
    )
    l10n_do_christmas_projected = fields.Char(string="Projected months", readonly=True)
    l10n_do_christmas_twelfth = fields.Float(
        string="One twelfth", digits="Payroll", readonly=True
    )
    l10n_do_christmas_cap = fields.Float(
        string="Cap of five minimum wages", digits="Payroll", readonly=True
    )
    l10n_do_christmas_cap_option = fields.Char(
        string="Minimum wage of the cap", readonly=True
    )
    l10n_do_christmas_amount = fields.Float(
        string="Legal Christmas salary", digits="Payroll", readonly=True
    )
    l10n_do_christmas_extra = fields.Float(
        string="Amount above the legal one", digits="Payroll", readonly=True
    )
    l10n_do_christmas_exempt = fields.Float(
        string="Exempt from ISR", digits="Payroll", readonly=True
    )
    l10n_do_christmas_taxable = fields.Float(
        string="Taxable for ISR", digits="Payroll", readonly=True
    )

    @api.depends("payslip_run_id.l10n_do_christmas_uncapped")
    def _compute_l10n_do_christmas_uncapped(self):
        for payslip in self:
            payslip.l10n_do_christmas_uncapped = (
                payslip.payslip_run_id.l10n_do_christmas_uncapped
            )

    def _l10n_do_is_christmas(self):
        """Whether the payslip is computed by the structure "Salario de Navidad
        RD" (R20)."""
        self.ensure_one()
        return (
            bool(self.struct_id)
            and self.struct_id._l10n_do_kind() == "offcycle"
            and self.struct_id.l10n_do_payslip_kind == "christmas"
        )

    def _l10n_do_christmas_year_paid(self):
        """The year whose Christmas salary the payslip pays: that of a
        Christmas payslip, or the year of the end of another payslip with a
        Christmas line (a settlement); None without one."""
        self.ensure_one()
        if self.credit_note or not any(
            line.code in CHRISTMAS_CODES and money(line.total) for line in self.line_ids
        ):
            return None
        return self.l10n_do_christmas_year or self.date_to.year

    # Creation ---------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        """A payslip made for a Christmas run (by the run or by OCA's "generate
        payslips") is a Christmas payslip of the run's year and pay date."""
        Run = self.env["hr.payslip.run"]
        for vals in vals_list:
            run = Run.browse(vals.get("payslip_run_id") or [])
            if not run or not run.l10n_do_christmas:
                continue
            company = self.env["res.company"].browse(
                vals.get("company_id") or run.company_id.id
            )
            vals.update(
                {
                    "struct_id": company.l10n_do_payroll_christmas_structure().id,
                    "l10n_do_christmas_year": run.l10n_do_christmas_year,
                    "l10n_do_pay_date": run.l10n_do_pay_date,
                    "date_from": run.l10n_do_pay_date,
                    "date_to": run.l10n_do_pay_date,
                }
            )
        payslips = super().create(vals_list)
        for payslip in payslips:
            if (
                not payslip.l10n_do_christmas_year
                and payslip.l10n_do_pay_date
                and payslip._l10n_do_is_christmas()
            ):
                payslip.l10n_do_christmas_year = payslip.l10n_do_pay_date.year
        return payslips

    @api.model
    def _l10n_do_christmas_new(
        self, employee, year, pay_date, run=None, origin=None, journal=None
    ):
        """A draft Christmas payslip of ``employee`` for ``year``, paid on
        ``pay_date``: of the run ``run``, or the complement of ``origin``."""
        source = run or origin
        company = source.company_id if source else employee.company_id
        version = employee.l10n_do_version_on(min(pay_date, date(year, 12, 31)))
        journal = journal or (source.journal_id if source else None)
        values = {
            "name": self.env._(
                "Christmas salary of %(employee)s for %(year)s",
                employee=employee.name,
                year=year,
            ),
            "employee_id": employee.id,
            "company_id": company.id,
            "contract_id": version.id if version else False,
            "struct_id": company.l10n_do_payroll_christmas_structure().id,
            "date_from": pay_date,
            "date_to": pay_date,
            "l10n_do_pay_date": pay_date,
            "l10n_do_christmas_year": year,
        }
        if journal:
            values["journal_id"] = journal.id
        if run:
            values["payslip_run_id"] = run.id
        if origin:
            values.update(
                {
                    "l10n_do_christmas_complement": True,
                    "l10n_do_christmas_origin_id": origin.id,
                }
            )
        return self.create(values)

    # Computation ------------------------------------------------------------------

    def _get_baselocaldict(self, contracts):
        localdict = super()._get_baselocaldict(contracts)
        if self._l10n_do_applies() and self._l10n_do_is_christmas():
            computation = ChristmasComputation(self, contracts)
            self.env.cr.cache.setdefault(STASH, {})[self.id] = computation
            localdict["do"] = computation
        return localdict

    def get_lines_dict(self):
        lines = super().get_lines_dict()
        christmas = self.filtered(
            lambda p: p._l10n_do_applies() and p._l10n_do_is_christmas()
        )
        if not christmas or christmas != self:
            return lines
        return {
            key: line
            for key, line in lines.items()
            if line["code"] in KEPT_LINES or money(line.get("total") or 0)
        }

    def _l10n_do_store(self, computation):
        res = super()._l10n_do_store(computation)
        if isinstance(computation, ChristmasComputation):
            values = computation.christmas_values()
            if not self.l10n_do_christmas_year:
                values["l10n_do_christmas_year"] = computation.salary.year
            self.sudo().write(values)
        return res

    @api.model
    def _l10n_do_confirmed_payslips(self, employee, date_from, date_to):
        """R1: the Christmas salary is not ordinary salary, and a Christmas
        payslip covers no month of it: the month of its pay date keeps its
        salary history (R2)."""
        payslips = super()._l10n_do_confirmed_payslips(employee, date_from, date_to)
        return payslips.filtered(lambda p: not p._l10n_do_is_christmas())

    @api.model
    def _l10n_do_regular_paid(self, employee, month):
        """R22: whether a confirmed regular payslip of ``employee`` covers a
        day of ``month``."""
        return bool(
            self.sudo().search_count(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "regular"),
                    ("date_from", "<=", month_end(month)),
                    ("date_to", ">=", month),
                ],
                limit=1,
            )
        )

    # R29: one Christmas salary per year ----------------------------------------------

    def _l10n_do_christmas_duplicate(self, exclude=None):
        """N-E1: the message when the employee's Christmas salary of the year
        this payslip pays was already paid by another confirmed payslip; a
        complement (R30) is not a second one."""
        self.ensure_one()
        year = self._l10n_do_christmas_year_paid()
        if not year or self.l10n_do_christmas_complement:
            return None
        others = self.employee_id._l10n_do_christmas_payslips(
            year, exclude=self | (exclude or self.browse())
        ).filtered(lambda p: not p.l10n_do_christmas_complement)
        if not others:
            return None
        return self._l10n_do_christmas_duplicate_message(year, others)

    def _l10n_do_christmas_duplicate_message(self, year, others):
        return self.env._(
            "%(employee)s already has a confirmed Christmas salary for %(year)s: "
            "%(number)s.",
            employee=self.employee_id.name,
            year=year,
            number=", ".join(others.mapped(lambda p: p._l10n_do_label())),
        )

    def _l10n_do_payslip_checks_all(self):
        checks = super()._l10n_do_payslip_checks_all()
        for payslip in self:
            message = payslip._l10n_do_christmas_duplicate()
            if message:
                checks[payslip].append(("N-E1", message))
        return checks

    def _l10n_do_check_christmas_once(self):
        """R27, R29: just before payslips become confirmed, none pays again a
        Christmas salary the employee already has for the year, whether it
        was paid by a Christmas payslip or by a settlement, and two payslips
        confirmed together do not both pay it. A complement pays no more than
        the difference left (R30)."""
        seen = {}
        extra = {}
        for payslip in self.sorted("id"):
            year = payslip._l10n_do_christmas_year_paid()
            if not year:
                if (
                    payslip.l10n_do_christmas_complement
                    and not payslip.credit_note
                    and payslip.l10n_do_christmas_year
                ):
                    # R30: a complement left with nothing to pay (computed
                    # again after the difference was paid) is refused as a
                    # second payment, whether or not something computed it
                    # again when it was confirmed.
                    year = payslip.l10n_do_christmas_year
                    raise UserError(
                        payslip._l10n_do_christmas_duplicate_message(
                            year,
                            payslip.employee_id._l10n_do_christmas_payslips(
                                year, exclude=self
                            ),
                        )
                    )
                continue
            key = (payslip.employee_id, year)
            if payslip.l10n_do_christmas_complement:
                paid = money(
                    sum(
                        payslip.line_ids.filtered(lambda x: x.code == LEGAL).mapped(
                            "total"
                        )
                    )
                )
                employee = payslip.employee_id
                origin = payslip.l10n_do_christmas_origin_id or payslip
                recomputed = employee.l10n_do_christmas_salary(
                    year,
                    lookup_day=(origin.l10n_do_pay_date or origin.date_to).replace(
                        day=1
                    ),
                ).amount
                before = employee._l10n_do_christmas_paid(year, exclude=self)[LEGAL]
                done = extra.get(key, ZERO) + paid
                if before + done > recomputed:
                    raise UserError(
                        payslip._l10n_do_christmas_duplicate_message(
                            year,
                            employee._l10n_do_christmas_payslips(year, exclude=self),
                        )
                    )
                extra[key] = done
                continue
            if key in seen:
                raise UserError(
                    payslip._l10n_do_christmas_duplicate_message(year, seen[key])
                )
            message = payslip._l10n_do_christmas_duplicate(exclude=self)
            if message:
                raise UserError(message)
            seen[key] = payslip

    def write(self, vals):
        if vals.get("state") == "done":
            self.filtered(
                lambda p: p._l10n_do_applies() and not p.credit_note
            )._l10n_do_check_christmas_once()
        return super().write(vals)

    # R30: the differences after December -------------------------------------------

    def action_payslip_done(self):
        res = super().action_payslip_done()
        pairs = set()
        for payslip in self.filtered(
            lambda p: p.state == "done" and not p.credit_note and p._l10n_do_applies()
        ):
            if payslip._l10n_do_is_christmas():
                pairs.add((payslip.employee_id, payslip.l10n_do_christmas_year))
            elif (
                payslip.l10n_do_payslip_kind == "regular"
                and payslip.date_to.month == DECEMBER
                and payslip.date_to == month_end(payslip.date_to)
            ):
                pairs.add((payslip.employee_id, payslip.date_to.year))
        Difference = self.env["l10n_do.payroll.christmas.difference"].sudo()
        for employee, year in pairs:
            Difference._l10n_do_refresh(employee, year)
        return res

    def _l10n_do_compute_each(self):
        """Compute each payslip on its own; return {payslip: message} of
        those whose computation stopped, which are left as they were."""
        failed = {}
        for payslip in self:
            try:
                with self.env.cr.savepoint():
                    payslip.compute_sheet()
            except UserError as error:
                failed[payslip] = str(error.args[0] if error.args else error)
        return failed
