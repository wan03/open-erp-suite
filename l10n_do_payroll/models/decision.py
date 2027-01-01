# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Legal and setup decisions (section C of specs/l10n_do_payroll.md): the
business answers each question the sources leave open; nothing is pre-selected
and no option is applied silently."""

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .lookup import shared


class PayrollDecision(models.Model):
    _name = "l10n_do.payroll.decision"
    _description = "Payroll legal decision"
    _order = "sequence, id"

    code = fields.Char(required=True, readonly=True)
    sequence = fields.Integer(default=10)
    question = fields.Text(required=True, translate=True)
    condition = fields.Text(
        string="Needed when",
        translate=True,
        help="When a payslip needs an answer to this decision.",
    )
    option_ids = fields.One2many(
        "l10n_do.payroll.decision.option", "decision_id", string="Options"
    )
    answer_ids = fields.One2many(
        "l10n_do.payroll.decision.answer", "decision_id", string="Answers"
    )
    answered = fields.Boolean(compute="_compute_in_force")
    option_in_force_id = fields.Many2one(
        "l10n_do.payroll.decision.option",
        string="Option in force",
        compute="_compute_in_force",
    )
    answer_in_force_id = fields.Many2one(
        "l10n_do.payroll.decision.answer",
        string="Answer in force",
        compute="_compute_in_force",
    )
    stopped_payslip_count = fields.Integer(
        string="Stopped draft payslips",
        compute="_compute_stopped_payslip_count",
        help="Draft payslips of the company that cannot be computed because this "
        "decision has no answer.",
    )

    _code_unique = models.Constraint("unique (code)", "Each decision has one code.")

    @api.depends("code")
    @api.depends_context("company", "l10n_do_date")
    def _compute_in_force(self):
        day = self.env.context.get("l10n_do_date") or fields.Date.context_today(self)
        for decision in self:
            answer = decision._answer_in_force(day, self.env.company)
            decision.answer_in_force_id = answer
            decision.option_in_force_id = answer.option_id
            decision.answered = bool(
                decision.answer_ids.filtered(lambda a: a.company_id == self.env.company)
            )

    @api.depends_context("company")
    def _compute_stopped_payslip_count(self):
        counts = self.env["hr.payslip"]._l10n_do_stopped_by_decisions(self.env.company)
        for decision in self:
            decision.stopped_payslip_count = counts.get(decision.code, 0)

    def _answer_in_force(self, day, company):
        self.ensure_one()
        return (
            self.env["l10n_do.payroll.decision.answer"]
            .sudo()
            .search(
                [
                    ("decision_id", "=", self.id),
                    ("company_id", "=", company.id),
                    ("date_from", "<=", day),
                ],
                order="date_from desc, id desc",
                limit=1,
            )
        )

    @api.model
    def l10n_do_get_decision(self, code, date, company=None, collector=None):
        """The option code that ``company`` chose for decision ``code`` in force
        on ``date`` (R21, R104).

        Without an answer: with a ``collector``, D-E4 is recorded and the result
        is None; without one, D-E4 is raised. No option is ever assumed."""
        company = company or self.env.company
        decision, answer = self._l10n_do_answer(code, date, company)
        if answer:
            if collector is not None:
                collector.decisions[code] = answer
            return answer.option_id.code
        message = self.env._(
            "This payslip needs a decision that the company has not made yet: "
            "%(code)s «%(question)s». A payroll administrator must record it, with "
            "its adviser, in Payroll › Configuration › Legal decisions.",
            code=code,
            question=decision.question or code,
        )
        if collector is None:
            raise UserError(message)
        collector.error(message)
        if code not in collector.missing_decisions:
            collector.missing_decisions.append(code)
        return None

    @api.model
    def _l10n_do_answer(self, code, date, company):
        """The decision ``code`` and the company's answer in force on ``date``;
        looked up once for the payslips computed together (issue #346)."""
        lookups = shared(self.env, "decision")
        key = (code, date, company.id)
        if lookups is not None and key in lookups:
            return lookups[key]
        decision = self.sudo().search([("code", "=", code)], limit=1)
        answer = decision._answer_in_force(date, company) if decision else False
        if lookups is not None:
            lookups[key] = (decision, answer)
        return decision, answer

    def action_answer(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Answer"),
            "res_model": "l10n_do.payroll.decision.answer",
            "view_mode": "form",
            "views": [
                (self.env.ref("l10n_do_payroll.decision_answer_view_form").id, "form")
            ],
            "target": "new",
            "context": {"default_decision_id": self.id},
        }


class PayrollDecisionOption(models.Model):
    _name = "l10n_do.payroll.decision.option"
    _description = "Option of a payroll decision"
    _order = "decision_id, sequence, id"

    decision_id = fields.Many2one(
        "l10n_do.payroll.decision", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    code = fields.Char(required=True, readonly=True)
    name = fields.Char(required=True, translate=True)
    basis = fields.Text(
        string="Source or basis",
        translate=True,
        help="The legal source or reasoning behind this option.",
    )

    @api.depends("code", "name")
    def _compute_display_name(self):
        for option in self:
            option.display_name = f"{option.code}: {option.name}"


class PayrollDecisionAnswer(models.Model):
    """A company's answer to a decision, from a date. Never edited: a new answer
    with a later date replaces it from then on (R20)."""

    _name = "l10n_do.payroll.decision.answer"
    _description = "Answer to a payroll decision"
    _order = "decision_id, date_from desc, id desc"
    _check_company_auto = True

    decision_id = fields.Many2one(
        "l10n_do.payroll.decision", required=True, ondelete="restrict", index=True
    )
    decision_code = fields.Char(related="decision_id.code", string="Decision code")
    decision_question = fields.Text(related="decision_id.question")
    decision_option_ids = fields.One2many(related="decision_id.option_ids")
    option_id = fields.Many2one(
        "l10n_do.payroll.decision.option",
        required=True,
        ondelete="restrict",
        domain="[('decision_id', '=', decision_id)]",
    )
    date_from = fields.Date(string="Applies from", required=True)
    adviser_name = fields.Char(
        string="Advised by", required=True, help="The person who advised this answer."
    )
    adviser_role = fields.Char(
        string="Adviser's role", help="For example: external accountant."
    )
    note = fields.Text(string="Notes")
    attachment_ids = fields.Many2many("ir.attachment", string="Attachments")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    user_id = fields.Many2one(
        "res.users",
        string="Recorded by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    affected_payslip_count = fields.Integer(
        string="Confirmed payslips with another answer",
        compute="_compute_affected_payslip_count",
    )

    @api.constrains("option_id", "decision_id")
    def _check_option(self):
        for answer in self:
            if answer.option_id.decision_id != answer.decision_id:
                raise ValidationError(
                    self.env._("The option must be one of the decision's options.")
                )

    def _affected_payslips(self):
        """R23: confirmed payslips of periods ending on or after this answer's
        date that used another option of the same decision."""
        self.ensure_one()
        if not self.decision_id or not self.date_from:
            return self.env["hr.payslip"]
        return (
            self.env["hr.payslip"]
            .sudo()
            .search(
                [
                    ("state", "=", "done"),
                    ("company_id", "=", self.company_id.id),
                    ("date_to", ">=", self.date_from),
                    ("l10n_do_decision_ids.code", "=", self.decision_id.code),
                ]
            )
            .filtered(
                lambda slip: slip.l10n_do_decision_ids.filtered(
                    lambda d: d.code == self.decision_id.code
                ).option_code
                != self.option_id.code
            )
        )

    @api.depends("decision_id", "option_id", "date_from", "company_id")
    def _compute_affected_payslip_count(self):
        for answer in self:
            answer.affected_payslip_count = len(answer._affected_payslips())

    def action_affected_payslips(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Confirmed payslips"),
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", self._affected_payslips().ids)],
        }

    def write(self, vals):
        if self:
            raise UserError(
                self.env._(
                    "Answers to legal decisions are not edited. Record a new answer "
                    "from the date it applies."
                )
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(
            self.env._(
                "Answers to legal decisions are kept as history and cannot be deleted."
            )
        )

    def _l10n_do_snapshot_values(self):
        """What a payslip keeps of an answer it used (R22)."""
        self.ensure_one()
        adviser = self.adviser_name
        if self.adviser_role:
            adviser = f"{adviser} ({self.adviser_role})"
        return {
            "answer_id": self.id,
            "code": self.decision_id.code,
            "option_code": self.option_id.code,
            "option_name": self.option_id.name,
            "date_from": self.date_from,
            "user_id": self.user_id.id,
            "adviser": adviser,
        }

    @api.depends("decision_id", "option_id", "date_from")
    def _compute_display_name(self):
        for answer in self:
            answer.display_name = (
                f"{answer.decision_id.code or ''} {answer.option_id.code or ''} "
                f"{answer.date_from or ''}"
            ).strip()


class HrPayslipDecision(models.Model):
    """An answer a payslip used, as it was then (R22)."""

    _name = "l10n_do.payroll.payslip.decision"
    _description = "Decision used by a payslip"
    _order = "payslip_id, code"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    answer_id = fields.Many2one(
        "l10n_do.payroll.decision.answer", ondelete="set null", index=True
    )
    code = fields.Char(required=True)
    option_code = fields.Char(string="Option")
    option_name = fields.Char(string="Option name")
    date_from = fields.Date(string="Applies from")
    user_id = fields.Many2one("res.users", string="Recorded by")
    adviser = fields.Char(string="Advised by")
