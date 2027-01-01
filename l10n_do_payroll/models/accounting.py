# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section K of specs/l10n_do_payroll.md: the accounts of Appendix C (R82),
the partner each rule names (R83), the analytic distribution of expense lines
(R84), the entry of a payslip (R85) and of a pay run (R86). The payroll of each
company also gets its own payslip numbering when it is set up."""

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .salary_rule import EARNINGS

# Appendix C: xml id of the shipped rule -> (debit code, credit code) of the
# l10n_do chart.
ACCOUNTS = {
    "rule_do_sal": ("61010100", None),
    "rule_do_sal_lm": ("61010100", None),
    # Appendix B of the statutory pay spec: a negative debit, i.e. a credit.
    "rule_do_sal_adel": ("61010100", None),
    "rule_do_com": ("61010600", None),
    "rule_do_inc": ("61011200", None),
    "rule_do_otr": ("61011200", None),
    "rule_do_hex": ("61011300", None),
    "rule_do_vac": ("61010400", None),
    "rule_do_bvac": ("61010400", None),
    "rule_do_viat": ("61010900", None),
    "rule_do_reemb": ("21030401", None),
    "rule_do_ant": (None, "61011500"),
    "rule_do_desc": (None, "21030309"),
    "rule_do_sfs": (None, "21030402"),
    "rule_do_afp": (None, "21030403"),
    "rule_do_dep": (None, "21030402"),
    "rule_do_isr": (None, "21030401"),
    "rule_do_sfs_pat": ("61010104", "21020700"),
    "rule_do_afp_pat": ("61010102", "21020800"),
    "rule_do_srl": ("61010103", "21020900"),
    "rule_do_infotep": ("61010205", "21021000"),
    "rule_do_neto": (None, "21010600"),
}
# Appendix C: the credit account of the salary advance is a placeholder that
# the company reviews.
ADVANCE_RULE = "rule_do_ant"
ADVANCE_PLACEHOLDER = "61011500"
# The categories whose lines post, and on which side (Appendix C).
CREDIT_CATEGORIES = ("DO_DED", "DO_NET")
EMPLOYER_CATEGORY = "DO_PAT"
# Context key under which OCA payroll_account's own entry of a Dominican
# payslip is not created: this module posts it (R83-R86).
OWN_POSTING = "l10n_do_payroll_own_posting"
SEQUENCE_CODE = "salary.slip"


def _category_codes(category):
    codes = set()
    while category:
        codes.add(category.code)
        category = category.parent_id
    return codes


class ResCompany(models.Model):
    _inherit = "res.company"  # pylint: disable=consider-merging-classes-inherited

    def _l10n_do_payroll_prepare(self):
        """What a company needs to run the Dominican payroll, made when its
        payroll is set up and kept when it exists: the TSS and DGII partners
        (R88), the structures (R6), its payslip numbering and the accounts of
        Appendix C (R82)."""
        for company in self:
            self.env["l10n_do.payroll.setup"]._ensure_partners(company)
            company.l10n_do_payroll_structure("monthly")
            company.l10n_do_payroll_structure("fortnightly")
            company.l10n_do_payroll_structure("offcycle")
            company._l10n_do_payroll_ensure_sequence()
            company._l10n_do_payroll_map_accounts()

    def _l10n_do_payroll_ensure_sequence(self):
        """OCA payroll numbers payslips with a sequence that belongs to the
        company that installed it. A company that has no payslip sequence of
        its own, and no shared one, gets a copy of it; existing sequences are
        left alone."""
        Sequence = self.env["ir.sequence"].sudo()
        template = self.env.ref("payroll.seq_salary_slip", raise_if_not_found=False)
        for company in self:
            if Sequence.search_count(
                [
                    ("code", "=", SEQUENCE_CODE),
                    ("company_id", "in", [company.id, False]),
                ],
                limit=1,
            ):
                continue
            Sequence.create(
                {
                    "name": template.name if template else "Salary Slip",
                    "code": SEQUENCE_CODE,
                    "prefix": template.prefix if template else "SLIP/",
                    "padding": template.padding if template else 3,
                    "company_id": company.id,
                }
            )

    def _l10n_do_payroll_account(self, code):
        """The account of the company's chart with this code."""
        self.ensure_one()
        return (
            self.env["account.account"]
            .sudo()
            .with_company(self)
            .search([("code", "=", code), ("company_ids", "in", self.ids)], limit=1)
        )

    def _l10n_do_payroll_map_accounts(self):
        """R82: give each shipped rule without an account for this company the
        account of Appendix C, found by its code in the company's chart. An
        account the company chose stays. Returns {rule: [missing codes]}."""
        self.ensure_one()
        missing = {}
        for xmlid, codes in ACCOUNTS.items():
            rule = self.env.ref(f"l10n_do_payroll.{xmlid}", raise_if_not_found=False)
            if not rule:
                continue
            rule = rule.sudo().with_company(self)
            for field, code in zip(
                ("account_debit", "account_credit"), codes, strict=False
            ):
                if not code or rule[field]:
                    continue
                account = self._l10n_do_payroll_account(code)
                if account:
                    rule[field] = account
                else:
                    missing.setdefault(rule, []).append(code)
        return missing

    def _l10n_do_payroll_accounts_to_review(self):
        """Appendix C: the shipped credit account of the salary advance is a
        placeholder; the setup page flags it until the company changes it."""
        self.ensure_one()
        rule = self.env.ref(f"l10n_do_payroll.{ADVANCE_RULE}", raise_if_not_found=False)
        if not rule:
            return []
        account = rule.sudo().with_company(self).account_credit
        if account and account.code != ADVANCE_PLACEHOLDER:
            return []
        return [
            self.env._(
                "%(rule)s (%(code)s): the credit account is the placeholder "
                "%(account)s; use the account where the company books advances.",
                rule=rule.name,
                code=rule.code,
                account=ADVANCE_PLACEHOLDER,
            )
        ]


class HrDepartment(models.Model):
    _inherit = "hr.department"

    l10n_do_analytic_account_id = fields.Many2one(
        "account.analytic.account",
        string="Payroll analytic account",
        groups="payroll.group_payroll_user",
        help="The expense lines of the payroll entries of the department's "
        "employees go to it when their version has no analytic account.",
    )


class HrSalaryRule(models.Model):
    _inherit = "hr.salary.rule"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_partner = fields.Selection(
        [
            ("employee", "Employee"),
            ("tss", "TSS"),
            ("dgii", "DGII"),
            ("none", "None"),
        ],
        string="Partner of the entry",
        help="The partner of the liability line this rule posts in a Dominican "
        "payroll entry: the employee's work contact, the TSS or the DGII "
        "partner of the payroll settings, or none. Expense lines never have a "
        "partner. Empty: the partner OCA payroll chooses by account type.",
    )

    def _l10n_do_sides(self):
        """The sides of the entry this rule's lines post on (Appendix C):
        earnings debit, deductions and net pay credit, employer contributions
        both."""
        self.ensure_one()
        codes = _category_codes(self.category_id)
        if EMPLOYER_CATEGORY in codes:
            return ("account_debit", "account_credit")
        if EARNINGS in codes:
            return ("account_debit",)
        if codes & set(CREDIT_CATEGORIES):
            return ("account_credit",)
        return ()


class HrPayslipLine(models.Model):
    _inherit = "hr.payslip.line"

    def _l10n_do_partner_id(self, account):
        """R83: the partner of the line on ``account``; None leaves it to OCA."""
        self.ensure_one()
        if account.internal_group == "expense":
            return False
        slip = self.slip_id
        source = self.salary_rule_id.l10n_do_partner
        if source == "employee":
            return slip.employee_id.work_contact_id.id
        if source == "tss":
            return slip.company_id.l10n_do_tss_partner_id.id
        if source == "dgii":
            return slip.company_id.l10n_do_dgii_partner_id.id
        if source == "none":
            return False
        return None

    def _l10n_do_analytic_distribution(self, account):
        """R84: expense lines only, from the version, then the department, then
        the rule."""
        self.ensure_one()
        if account.internal_group != "expense":
            return {}
        slip = self.slip_id
        analytic = (
            self.contract_id.analytic_account_id
            or slip.contract_id.analytic_account_id
            or slip.employee_id.department_id.sudo().l10n_do_analytic_account_id
            or self.salary_rule_id.analytic_account_id
        )
        return {str(analytic.id): 100} if analytic else {}


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(OWN_POSTING):
            # OCA payroll_account's entry of a Dominican payslip: this module
            # posts it (HrPayslip._l10n_do_post).
            return self.browse()
        return super().create(vals_list)


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    def _l10n_do_line_values(self, line, values, account):
        # Under OWN_POSTING, OCA payroll_account prepares an entry that is never
        # created: this module posts its own (issue #346).
        if not self.env.context.get(OWN_POSTING) and line.slip_id._l10n_do_applies():
            account = self.env["account.account"].browse(account)
            partner = line._l10n_do_partner_id(account)
            if partner is not None:
                values["partner_id"] = partner
            values["analytic_distribution"] = line._l10n_do_analytic_distribution(
                account
            )
        return values

    def _prepare_debit_line(
        self, line, amount, date, debit_account_id, move_line_analytic_ids
    ):
        values = super()._prepare_debit_line(
            line, amount, date, debit_account_id, move_line_analytic_ids
        )
        return self._l10n_do_line_values(line, values, debit_account_id)

    def _prepare_credit_line(
        self, line, amount, date, credit_account_id, move_line_analytic_ids
    ):
        values = super()._prepare_credit_line(
            line, amount, date, credit_account_id, move_line_analytic_ids
        )
        return self._l10n_do_line_values(line, values, credit_account_id)

    # Before confirmation (R82) ----------------------------------------------------

    def _l10n_do_check_accounts(self):
        """R82, D-E7: every line that posts has its accounts; the shipped rules
        take them from the company's chart, and a rule whose account is missing
        from it stops the confirmation."""
        errors = []
        for company in self.company_id:
            missing = company._l10n_do_payroll_map_accounts()
            slips = self.filtered(lambda p, company=company: p.company_id == company)
            currency = company.currency_id
            rules = slips.line_ids.filtered(
                lambda x, currency=currency: not currency.is_zero(x.total)
            ).salary_rule_id
            for rule in rules.sudo().with_company(company):
                for field in rule._l10n_do_sides():
                    if rule[field]:
                        continue
                    codes = missing.get(rule, [])
                    if codes:
                        message = self.env._(
                            "The rule «%(rule)s» has no account: the account "
                            "%(code)s is missing from the company's chart.",
                            rule=rule.name,
                            code=", ".join(codes),
                        )
                    else:
                        message = self.env._(
                            "The rule «%(rule)s» (%(code)s) has no %(side)s "
                            "account for %(company)s.",
                            rule=rule.name,
                            code=rule.code,
                            side=rule._fields[field].get_description(self.env)[
                                "string"
                            ],
                            company=company.name,
                        )
                    if message not in errors:
                        errors.append(message)
        if errors:
            raise UserError("\n".join(errors))

    # Posting (R83-R86) ------------------------------------------------------------

    def _l10n_do_entry_lines(self):
        """The lines of the payslip's entry, as OCA payroll_account prepares
        them, with the partners of R83 and the analytic accounts of R84."""
        self.ensure_one()
        slip = (
            self.sudo()
            .with_company(self.company_id)
            .with_context(**{OWN_POSTING: False})
        )
        currency = slip.company_id.currency_id
        date = slip.date or slip.date_to
        values = []
        for line in slip.line_ids:
            amount = currency.round(-line.total if slip.credit_note else line.total)
            if currency.is_zero(amount):
                continue
            rule = line.salary_rule_id
            if rule.account_debit:
                values.append(
                    slip._prepare_debit_line(
                        line, amount, date, rule.account_debit.id, {}
                    )
                )
            if rule.account_credit:
                values.append(
                    slip._prepare_credit_line(
                        line, amount, date, rule.account_credit.id, {}
                    )
                )
        return values

    def _l10n_do_check_balanced(self, lines, label):
        currency = self.company_id[:1].currency_id
        debit = currency.round(sum(line["debit"] for line in lines))
        credit = currency.round(sum(line["credit"] for line in lines))
        if currency.compare_amounts(debit, credit):
            raise UserError(
                self.env._(
                    "The entry of %(label)s does not balance: debit %(debit)s, "
                    "credit %(credit)s. Check the accounts of its rules.",
                    label=label,
                    debit=f"{debit:,.2f}",
                    credit=f"{credit:,.2f}",
                )
            )

    def _l10n_do_posted_by_run(self):
        """R86: with one entry per pay run, a payslip of a run is posted when
        the run is confirmed; a refund always posts its own entry."""
        self.ensure_one()
        return bool(
            self.company_id.l10n_do_payroll_posting == "run"
            and self.payslip_run_id
            and not self.credit_note
        )

    def _l10n_do_post(self):
        """R85: one entry per confirmed payslip, its reference the payslip's
        number; none for a payslip without amounts (R68). The entries of the
        payslips are created and posted together (issue #346)."""
        Move = self.env["account.move"].sudo()
        todo = {}
        for slip in self.sudo():
            if slip.move_id or slip._l10n_do_posted_by_run():
                continue
            lines = slip._l10n_do_entry_lines()
            if not lines:
                continue
            slip._l10n_do_check_balanced(lines, slip._l10n_do_label())
            date = slip.date or slip.date_to
            todo.setdefault(slip.company_id, []).append(
                (
                    slip,
                    date,
                    {
                        "narration": self.env._(
                            "Payslip of %(employee)s", employee=slip.employee_id.name
                        ),
                        "ref": slip.number,
                        "journal_id": slip.journal_id.id,
                        "date": date,
                        "line_ids": [Command.create(values) for values in lines],
                    },
                )
            )
        for company, entries in todo.items():
            moves = Move.with_company(company).create(
                [values for _slip, _date, values in entries]
            )
            moves.action_post()
            for (slip, date, _values), move in zip(entries, moves, strict=True):
                slip.write({"move_id": move.id, "date": date})


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"  # pylint: disable=consider-merging-classes-inherited

    def _l10n_do_post(self):
        """R86: one entry for the run's confirmed payslips that have none yet,
        dated the run's end, its lines grouped by account, partner and
        analytic distribution (net pay stays one line per employee, its
        partner)."""
        Move = self.env["account.move"].sudo()
        for run in self.sudo():
            slips = run.slip_ids.filtered(
                lambda p: p.state == "done"
                and not p.move_id
                and p._l10n_do_applies()
                and p._l10n_do_posted_by_run()
            )
            if not slips:
                continue
            company = slips.company_id[:1]
            currency = company.currency_id
            grouped = {}
            for slip in slips:
                for values in slip._l10n_do_entry_lines():
                    analytic = values.get("analytic_distribution") or {}
                    key = (
                        values["account_id"],
                        values.get("partner_id") or False,
                        tuple(sorted(analytic.items())),
                    )
                    group = grouped.setdefault(key, {"names": [], "balance": 0.0})
                    if values["name"] not in group["names"]:
                        group["names"].append(values["name"])
                    group["balance"] += values["debit"] - values["credit"]
            lines = []
            for (account, partner, analytic), group in grouped.items():
                balance = currency.round(group["balance"])
                if currency.is_zero(balance):
                    continue
                lines.append(
                    {
                        "name": ", ".join(group["names"]),
                        "account_id": account,
                        "partner_id": partner,
                        "analytic_distribution": dict(analytic),
                        "debit": balance if balance > 0 else 0.0,
                        "credit": -balance if balance < 0 else 0.0,
                    }
                )
            if not lines:
                continue
            slips._l10n_do_check_balanced(lines, run.name)
            journal = run.journal_id or slips.journal_id[:1]
            move = Move.with_company(company).create(
                {
                    "narration": self.env._("Pay run %(run)s", run=run.name),
                    "ref": run.name,
                    "journal_id": journal.id,
                    "date": run.date_end,
                    "line_ids": [Command.create(values) for values in lines],
                }
            )
            move.action_post()
            slips.write({"move_id": move.id, "date": run.date_end})

    def close_payslip_run(self):
        self._l10n_do_post()
        return super().close_payslip_run()
