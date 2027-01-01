# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Checks that stop a confirmation, and confirmed payslips (sections I and J of
specs/l10n_do_payroll.md): the checks of the payslip itself (R72, R73), the
lock of a confirmed payslip (R76, R77), its fingerprint (R78), its reversal and
the corrected payslip (R79-R81), and the pay run's view of the checks (R75)."""

import hashlib
import json

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from .accounting import OWN_POSTING
from .engine import money

PAYROLL_MANAGER = "payroll.group_payroll_manager"
# R76: what can still change on a confirmed payslip: the note, the paid flag,
# the links to its entry and to its refund, the chatter, and what the module
# records about it afterwards (reversal reason, integrity checks).
CHANGEABLE = {
    "note",
    "paid",
    "move_id",
    "date",
    "refunded_id",
    "message_main_attachment_id",
    "l10n_do_reversal_reason",
    "l10n_do_altered",
    "l10n_do_integrity_date",
}
# Context key of the module's own writes on a confirmed payslip: its seal at
# confirmation and a permitted cancellation.
SEALING = "l10n_do_payroll_sealing"
# Months the daily integrity check looks back (R78).
INTEGRITY_MONTHS = 13
# Issue #346: a run with more payslips to confirm than this is confirmed in the
# background, this many payslips per transaction; both are system parameters.
LIMIT_PARAMETER = "l10n_do_payroll.run_confirm_limit"
BATCH_PARAMETER = "l10n_do_payroll.run_confirm_batch"
DEFAULT_LIMIT = 40
DEFAULT_BATCH = 25


def locked_error(env):
    """D-E6."""
    return UserError(
        env._(
            "This payslip is confirmed and cannot be changed. To correct it, use "
            "«Reverse» and create a corrected payslip."
        )
    )


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_fingerprint = fields.Char(
        string="Fingerprint",
        readonly=True,
        copy=False,
        help="SHA-256 of the payslip's employee, dates, structure and lines, taken "
        "when it was confirmed.",
    )
    l10n_do_integrity_date = fields.Datetime(
        string="Last integrity check", readonly=True, copy=False
    )
    l10n_do_altered = fields.Boolean(
        string="Altered",
        readonly=True,
        copy=False,
        index=True,
        help="The content of the payslip changed after it was confirmed.",
    )
    l10n_do_reversal_reason = fields.Text(
        string="Reason for the reversal", readonly=True, copy=False
    )
    l10n_do_reversed = fields.Boolean(
        string="Reversed",
        compute="_compute_l10n_do_reversed",
        store=True,
        help="A confirmed refund reverses this payslip.",
    )
    l10n_do_corrects_id = fields.Many2one(
        "hr.payslip",
        string="Corrects",
        readonly=True,
        copy=False,
        index=True,
        help="The reversed payslip this one corrects.",
    )
    l10n_do_correction_ids = fields.One2many(
        "hr.payslip", "l10n_do_corrects_id", string="Corrected by", readonly=True
    )
    l10n_do_error_count = fields.Integer(
        string="Errors", compute="_compute_l10n_do_check_counts", store=True
    )
    l10n_do_warning_count = fields.Integer(
        string="Warnings", compute="_compute_l10n_do_check_counts", store=True
    )

    @api.depends("refunded_id.state")
    def _compute_l10n_do_reversed(self):
        for payslip in self:
            payslip.l10n_do_reversed = payslip.refunded_id.state == "done"

    @api.depends("l10n_do_check_ids.severity")
    def _compute_l10n_do_check_counts(self):
        for payslip in self:
            severities = payslip.l10n_do_check_ids.mapped("severity")
            payslip.l10n_do_error_count = severities.count("error")
            payslip.l10n_do_warning_count = severities.count("warning")

    def _l10n_do_label(self):
        """How messages name a payslip: its number."""
        self.ensure_one()
        return self.number or self.name or self.display_name

    def _l10n_do_locked(self):
        """The confirmed Dominican payslips of ``self`` (R76)."""
        return self.filtered(lambda p: p.state == "done" and p._l10n_do_applies())

    # Checks of the payslip itself (R72, R73) -------------------------------------

    def _l10n_do_payslip_checks(self):
        """The checks that need the payslip's lines or other payslips: negative
        net pay (D-C7) and a confirmed payslip of the same period (D-C8)."""
        self.ensure_one()
        return self._l10n_do_payslip_checks_all()[self]

    def _l10n_do_payslip_checks_all(self):
        """:meth:`_l10n_do_payslip_checks` of each payslip, with one search of
        the confirmed payslips for all of them (issue #346). A module with
        checks of its own extends this method, the only one a computation
        calls."""
        result = {payslip: [] for payslip in self}
        candidates = self.filtered(lambda p: not p.credit_note)
        if not candidates:
            return result
        confirmed = self.sudo().search(
            [
                ("employee_id", "in", candidates.employee_id.ids),
                ("state", "=", "done"),
                ("credit_note", "=", False),
                ("l10n_do_reversed", "=", False),
                ("date_from", "<=", max(candidates.mapped("date_to"))),
                ("date_to", ">=", min(candidates.mapped("date_from"))),
            ]
        )
        for payslip in candidates:
            checks = result[payslip]
            net = money(
                sum(
                    payslip.line_ids.filtered(lambda x: x.code == "DO_NETO").mapped(
                        "total"
                    )
                )
            )
            if net < 0:
                checks.append(
                    (
                        "D-C7",
                        self.env._(
                            "The net pay of %(employee)s is negative (%(amount)s). "
                            "Reduce the deductions.",
                            employee=payslip.employee_id.name,
                            amount=f"{net:,.2f}",
                        ),
                    )
                )
            kind = payslip.struct_id._l10n_do_kind()
            if kind == "offcycle":
                # R8, R29 of the statutory pay spec: a month can have several
                # off-cycle payslips; their own modules check repeats.
                continue
            others = confirmed.filtered(
                lambda p, payslip=payslip, kind=kind: p.id != payslip.id
                and p.employee_id == payslip.employee_id
                and p.date_from <= payslip.date_to
                and p.date_to >= payslip.date_from
                and p.struct_id._l10n_do_kind() == kind
            )
            if others:
                checks.append(
                    (
                        "D-C8",
                        self.env._(
                            "%(employee)s already has a confirmed payslip for this "
                            "period: %(number)s.",
                            employee=payslip.employee_id.name,
                            number=", ".join(
                                others.mapped(lambda p: p._l10n_do_label())
                            ),
                        ),
                    )
                )
        return result

    # Confirmation (R69, R72-R75, R78) ---------------------------------------------

    def action_payslip_done(self):
        dominican = self.filtered(lambda p: p._l10n_do_applies())
        res = True
        if self - dominican:
            res = super(HrPayslip, self - dominican).action_payslip_done()
        if not dominican:
            return res
        dominican._l10n_do_check_company()
        payslips = dominican.filtered(lambda p: not p.credit_note)
        if not self.env.context.get("without_compute_sheet"):
            payslips.filtered(
                lambda p: not p.prevent_compute_on_confirm
            ).compute_sheet()
        blocked = payslips.filtered("l10n_do_error_count")
        if blocked:
            raise UserError(
                "\n".join(
                    self.env._(
                        "The payslip %(payslip)s cannot be confirmed:",
                        payslip=payslip._l10n_do_label(),
                    )
                    + "".join(
                        f"\n- {check.code}: {check.message}"
                        for check in payslip.l10n_do_check_ids
                        if check.severity == "error"
                    )
                    for payslip in blocked
                )
            )
        # R82, D-E7: every line that posts has its accounts.
        dominican._l10n_do_check_accounts()
        # R92: a payroll officer confirms the payslips the record rules show
        # them; the entry is then made as the module (R83-R86), so that an
        # officer without accounting rights can confirm.
        dominican.check_access("write")
        res = super(
            HrPayslip,
            dominican.sudo().with_context(
                without_compute_sheet=True, **{OWN_POSTING: True}
            ),
        ).action_payslip_done()
        dominican._l10n_do_post()
        for payslip in dominican:
            payslip.with_context(**{SEALING: True}).write(
                {
                    "l10n_do_fingerprint": payslip._l10n_do_compute_fingerprint(),
                    "l10n_do_integrity_date": fields.Datetime.now(),
                }
            )
        return res

    def _l10n_do_confirm_each(self):
        """Compute and confirm the payslips that have no error, all together
        when they can be, else one by one, so that one payslip that cannot be
        computed or confirmed does not hold back the others (issue #346).
        Returns {payslip: reason} for those not confirmed."""
        failures = {}
        computed = self._l10n_do_try(lambda slips: slips.compute_sheet(), failures)
        blocked = computed.filtered("l10n_do_error_count")
        for payslip in blocked:
            failures[payslip] = "; ".join(
                f"{check.code}: {check.message}"
                for check in payslip.l10n_do_check_ids
                if check.severity == "error"
            )
        (computed - blocked)._l10n_do_try(
            lambda slips: slips.with_context(
                without_compute_sheet=True
            ).action_payslip_done(),
            failures,
        )
        return failures

    def _l10n_do_try(self, operation, failures):
        """Run ``operation`` on the payslips together; when it fails, on each
        payslip alone, recording in ``failures`` why those that fail do.
        Returns the payslips it succeeded on."""
        if not self:
            return self
        try:
            with self.env.cr.savepoint():
                operation(self)
            return self
        except UserError as error:
            if len(self) == 1:
                failures[self] = error.args[0] if error.args else str(error)
                return self.browse()
        succeeded = self.browse()
        for payslip in self:
            succeeded |= payslip._l10n_do_try(operation, failures)
        return succeeded

    # The lock of a confirmed payslip (R76, R77) -----------------------------------

    def write(self, vals):
        if not self.env.context.get(SEALING) and set(vals) - CHANGEABLE:
            if self._l10n_do_locked():
                raise locked_error(self.env)
        return super().write(vals)

    def compute_sheet(self):
        if self._l10n_do_locked():
            raise locked_error(self.env)
        return super().compute_sheet()

    def action_payslip_draft(self):
        if self._l10n_do_locked():
            raise locked_error(self.env)
        return super().action_payslip_draft()

    def action_payslip_cancel(self):
        """R77: a confirmed payslip is cancelled only when it is not paid and
        OCA's "allow cancelling payslips" is on; otherwise it is reversed."""
        locked = self._l10n_do_locked()
        for payslip in locked:
            if (
                not payslip.allow_cancel_payslips
                or payslip._l10n_do_is_paid()
                or payslip._l10n_do_shares_move()
            ):
                raise locked_error(self.env)
        return super(
            HrPayslip, self.with_context(**{SEALING: bool(locked)})
        ).action_payslip_cancel()

    def _l10n_do_is_paid(self):
        """Whether the net pay of the payslip has been paid: marked paid, or its
        net pay line reconciled (in a pay run's entry, the line of its
        employee, R86)."""
        self.ensure_one()
        if self.paid:
            return True
        net_accounts = (
            self.line_ids.filtered(lambda line: line.code == "DO_NETO")
            .salary_rule_id.with_company(self.company_id)
            .mapped("account_credit")
        )
        partner = self.employee_id.work_contact_id
        return any(
            line.reconciled or line.matched_debit_ids or line.matched_credit_ids
            for line in self.sudo().move_id.line_ids
            if line.account_id in net_accounts
            and (not line.partner_id or line.partner_id == partner)
        )

    def _l10n_do_shares_move(self):
        """Whether the payslip's entry is its pay run's (R86): cancelling it
        would delete the entry of the other payslips of the run."""
        self.ensure_one()
        return bool(
            self.move_id
            and self.sudo().search_count(
                [("move_id", "=", self.move_id.id), ("id", "!=", self.id)], limit=1
            )
        )

    # Fingerprint (R78) ------------------------------------------------------------

    def _l10n_do_compute_fingerprint(self):
        """SHA-256 of the employee, dates, structure and, for each line ordered by
        sequence and code, its code, quantity, rate, amount and total."""
        self.ensure_one()
        lines = self.sudo().line_ids.sorted(lambda x: (x.sequence, x.code or "", x.id))
        content = {
            "employee": self.employee_id.id,
            "date_from": str(self.date_from),
            "date_to": str(self.date_to),
            "structure": self.struct_id.id,
            "lines": [
                [
                    line.code,
                    f"{line.quantity:.4f}",
                    f"{line.rate:.4f}",
                    f"{line.amount:.4f}",
                    f"{line.total:.4f}",
                ]
                for line in lines
            ],
        }
        text = json.dumps(content, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()

    def action_l10n_do_verify_integrity(self):
        """R78, "Verify integrity": recompute the fingerprint; a mismatch adds
        D-C9, posts a message and lists the payslip among the altered ones."""
        Check = self.env["l10n_do.payroll.payslip.check"].sudo()
        for payslip in self.filtered(
            lambda p: p.state == "done" and p.l10n_do_fingerprint
        ):
            values = {"l10n_do_integrity_date": fields.Datetime.now()}
            if payslip._l10n_do_compute_fingerprint() != payslip.l10n_do_fingerprint:
                if not payslip.l10n_do_altered:
                    message = self.env._(
                        "The content of this payslip changed after it was confirmed."
                    )
                    Check.create(
                        {
                            "payslip_id": payslip.id,
                            "severity": "error",
                            "code": "D-C9",
                            "message": message,
                        }
                    )
                    payslip.message_post(body=message)
                values["l10n_do_altered"] = True
            payslip.sudo().write(values)
        return True

    @api.model
    def _cron_l10n_do_verify_integrity(self):
        """The daily check of the payslips confirmed in the last 13 months."""
        today = self.env.context.get("l10n_do_payroll_today") or fields.Date.today()
        payslips = self.sudo().search(
            [
                ("state", "=", "done"),
                ("l10n_do_fingerprint", "!=", False),
                ("date_to", ">=", today - relativedelta(months=INTEGRITY_MONTHS)),
            ]
        )
        payslips.action_l10n_do_verify_integrity()

    # Reversal and correction (R79-R81) --------------------------------------------

    def action_l10n_do_reverse(self):
        """ "Reverse": the form that asks for the reason."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reverse payslip"),
            "res_model": "l10n_do.payroll.payslip.reverse",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"active_model": self._name, "active_id": self.id},
        }

    def refund_sheet(self):
        """R79, R81: a Dominican payslip is refunded only by a payroll manager,
        with a reason."""
        dominican = self.filtered(lambda p: p._l10n_do_applies())
        if dominican:
            if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
                raise AccessError(
                    self.env._("Only payroll managers can reverse a payslip.")
                )
            reason = self.env.context.get("l10n_do_reversal_reason")
            if not reason:
                raise UserError(
                    self.env._("Give the reason for reversing the payslip.")
                )
            if dominican.filtered(lambda p: p.state != "done" or p.l10n_do_reversed):
                raise UserError(
                    self.env._(
                        "Only a confirmed payslip that is not reversed yet can be "
                        "reversed."
                    )
                )
        if not dominican:
            return super().refund_sheet()
        # The rights are checked above: the refund and its entry are made as the
        # module, so that a payroll manager without accounting rights can
        # reverse. Each company's refunds take that company's numbering.
        res = {}
        refunds = []
        for company in self.company_id:
            company._l10n_do_payroll_ensure_sequence()
            payslips = self.filtered(lambda p, company=company: p.company_id == company)
            res = super(HrPayslip, payslips.sudo().with_company(company)).refund_sheet()
            refunds += payslips.sudo().refunded_id.ids
        res["domain"] = [("id", "in", refunds)]
        dominican.write(
            {"l10n_do_reversal_reason": self.env.context["l10n_do_reversal_reason"]}
        )
        return res

    def copy(self, default=None):
        """The refund of a Dominican payslip carries its snapshot, checks and
        credit uses (R81) and the reason for the reversal."""
        default = dict(default or {})
        if default.get("credit_note") and self._l10n_do_applies():
            self.ensure_one()
            default.update(
                l10n_do_reversal_reason=self.env.context.get("l10n_do_reversal_reason"),
                l10n_do_figure_ids=[
                    Command.create(line.copy_data({"payslip_id": False})[0])
                    for line in self.l10n_do_figure_ids
                ],
                l10n_do_decision_ids=[
                    Command.create(line.copy_data({"payslip_id": False})[0])
                    for line in self.l10n_do_decision_ids
                ],
                l10n_do_check_ids=[
                    Command.create(line.copy_data({"payslip_id": False})[0])
                    for line in self.l10n_do_check_ids
                ],
                l10n_do_credit_use_ids=[
                    Command.create(line.copy_data({"payslip_id": False})[0])
                    for line in self.l10n_do_credit_use_ids
                ],
            )
        return super().copy(default)

    def action_l10n_do_create_correction(self):
        """R79, "Create corrected payslip": a draft payslip of the same employee,
        period and structure, linked to the reversed one; its inputs start from
        those typed on the original."""
        self.ensure_one()
        if not (self._l10n_do_applies() and self.l10n_do_reversed):
            raise UserError(self.env._("Only a reversed payslip can be corrected."))
        if self.l10n_do_correction_ids.filtered(lambda p: p.state != "cancel"):
            raise UserError(
                self.env._(
                    "This payslip already has a corrected payslip: %(number)s.",
                    number=", ".join(
                        self.l10n_do_correction_ids.mapped(lambda p: p._l10n_do_label())
                    ),
                )
            )
        values = self.get_payslip_vals(
            self.date_from, self.date_to, self.employee_id.id
        )["value"]
        typed = {line.code: line.amount for line in self.input_line_ids if line.amount}
        corrected = self.create(
            {
                "employee_id": self.employee_id.id,
                "company_id": self.company_id.id,
                "date_from": self.date_from,
                "date_to": self.date_to,
                "contract_id": values.get("contract_id") or self.contract_id.id,
                "struct_id": self.struct_id.id,
                "journal_id": self.journal_id.id,
                "l10n_do_corrects_id": self.id,
                "worked_days_line_ids": [
                    Command.create(line)
                    for line in values.get("worked_days_line_ids", [])
                    if isinstance(line, dict)
                ],
                "input_line_ids": [
                    Command.create(dict(line, amount=typed.get(line["code"], 0.0)))
                    for line in values.get("input_line_ids", [])
                    if isinstance(line, dict)
                ],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Corrected payslip"),
            "res_model": self._name,
            "res_id": corrected.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }


class HrPayslipLocked(models.AbstractModel):
    """The lines, inputs and worked days of a confirmed payslip cannot change
    (R76), whatever OCA's "allow editing payslip lines" says."""

    _name = "l10n_do.payroll.payslip.locked"
    _description = "Part of a payslip locked once confirmed"
    _l10n_do_payslip_field = "payslip_id"

    def _l10n_do_check_unlocked(self, payslips=None):
        if payslips is None:
            payslips = self.sudo()[self._l10n_do_payslip_field]
        if payslips._l10n_do_locked():
            raise locked_error(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        ids = {
            vals.get(self._l10n_do_payslip_field)
            for vals in vals_list
            if vals.get(self._l10n_do_payslip_field)
        }
        self._l10n_do_check_unlocked(self.env["hr.payslip"].sudo().browse(ids))
        return super().create(vals_list)

    def write(self, vals):
        self._l10n_do_check_unlocked()
        return super().write(vals)

    def unlink(self):
        self._l10n_do_check_unlocked()
        return super().unlink()


class HrPayslipLine(models.Model):
    _name = "hr.payslip.line"
    _inherit = ["hr.payslip.line", "l10n_do.payroll.payslip.locked"]
    _l10n_do_payslip_field = "slip_id"


class HrPayslipInput(models.Model):
    _name = "hr.payslip.input"
    _inherit = ["hr.payslip.input", "l10n_do.payroll.payslip.locked"]


class HrPayslipWorkedDays(models.Model):
    _name = "hr.payslip.worked_days"
    _inherit = ["hr.payslip.worked_days", "l10n_do.payroll.payslip.locked"]


class HrPayslipRun(models.Model):
    """R75: the pay run counts its payslips with errors and warnings, lists
    them, and confirms those without errors."""

    _inherit = "hr.payslip.run"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_error_count = fields.Integer(
        string="Payslips with errors", compute="_compute_l10n_do_check_counts"
    )
    l10n_do_warning_count = fields.Integer(
        string="Payslips with warnings", compute="_compute_l10n_do_check_counts"
    )
    # Issue #346: the confirmation of a run too large for one request.
    l10n_do_confirm_state = fields.Selection(
        [("queued", "Confirming in the background"), ("done", "Finished")],
        string="Background confirmation",
        readonly=True,
        copy=False,
    )
    l10n_do_confirm_user_id = fields.Many2one(
        "res.users", string="Confirmation asked by", readonly=True, copy=False
    )
    l10n_do_queued_slip_ids = fields.Many2many(
        "hr.payslip",
        "l10n_do_payslip_run_queued_rel",
        "run_id",
        "payslip_id",
        string="Payslips waiting",
        readonly=True,
        copy=False,
    )
    l10n_do_confirm_total = fields.Integer(
        string="Payslips to confirm", readonly=True, copy=False
    )
    l10n_do_confirm_done = fields.Integer(
        string="Payslips processed", compute="_compute_l10n_do_confirm_done"
    )
    l10n_do_confirm_progress = fields.Char(
        string="Progress", compute="_compute_l10n_do_confirm_done"
    )
    l10n_do_unconfirmed_ids = fields.Many2many(
        "hr.payslip",
        "l10n_do_payslip_run_unconfirmed_rel",
        "run_id",
        "payslip_id",
        string="Payslips not confirmed",
        readonly=True,
        copy=False,
    )
    l10n_do_confirm_report = fields.Text(
        string="Why they were not confirmed", readonly=True, copy=False
    )

    @api.depends("slip_ids.l10n_do_error_count", "slip_ids.l10n_do_warning_count")
    def _compute_l10n_do_check_counts(self):
        for run in self:
            slips = run._l10n_do_slips()
            run.l10n_do_error_count = len(slips.filtered("l10n_do_error_count"))
            run.l10n_do_warning_count = len(slips.filtered("l10n_do_warning_count"))

    @api.depends("l10n_do_confirm_total", "l10n_do_queued_slip_ids")
    def _compute_l10n_do_confirm_done(self):
        for run in self:
            run.l10n_do_confirm_done = run.l10n_do_confirm_total - len(
                run.sudo().l10n_do_queued_slip_ids
            )
            run.l10n_do_confirm_progress = self.env._(
                "%(done)s of %(total)s payslips processed. Reload the page to see "
                "the progress.",
                done=run.l10n_do_confirm_done,
                total=run.l10n_do_confirm_total,
            )

    def _l10n_do_slips(self, operation="read"):
        """The run's payslips the user may read (or write): a payroll officer
        works on those OCA's record rules show them (R92)."""
        return self.slip_ids._filtered_access(operation)

    def _l10n_do_list(self, payslips, name):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", payslips.ids)],
            "target": "current",
        }

    def action_l10n_do_checks(self):
        """The payslips of the run with errors or warnings."""
        self.ensure_one()
        return self._l10n_do_list(
            self._l10n_do_slips().filtered(
                lambda p: p.l10n_do_error_count or p.l10n_do_warning_count
            ),
            self.env._("Payslips to review"),
        )

    def _l10n_do_notification(self, kind, message, next_action=None):
        params = {"type": kind, "message": message}
        if next_action:
            params["next"] = next_action
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": params,
        }

    @api.model
    def _l10n_do_parameter(self, name, default):
        value = self.env["ir.config_parameter"].sudo().get_param(name)
        try:
            return max(int(value), 1) if value else default
        except ValueError:
            return default

    def action_l10n_do_confirm(self):
        """Compute and confirm the payslips of the run that have no error; list
        the others. A run with more payslips to confirm than one request can
        take is confirmed in the background (issue #346)."""
        self.ensure_one()
        if self.l10n_do_confirm_state == "queued":
            return self._l10n_do_notification(
                "info",
                self.env._(
                    "The payslips of this run are already being confirmed in the "
                    "background."
                ),
            )
        pending = self._l10n_do_slips("write").filtered(
            lambda p: p.state in ("draft", "verify")
        )
        if len(pending) > self._l10n_do_parameter(LIMIT_PARAMETER, DEFAULT_LIMIT):
            return self._l10n_do_queue(pending)
        pending.compute_sheet()
        ready = pending.filtered(lambda p: not p.l10n_do_error_count)
        ready.with_context(without_compute_sheet=True).action_payslip_done()
        # R86: with one entry per pay run, the run's confirmed payslips post
        # here.
        self._l10n_do_post()
        blocked = pending - ready
        if not blocked:
            return self._l10n_do_notification(
                "success",
                self.env._("%(count)s payslips confirmed.", count=len(ready)),
                {"type": "ir.actions.act_window_close"},
            )
        return self._l10n_do_list(
            blocked, self.env._("Payslips not confirmed because of errors")
        )

    # Confirmation in the background (issue #346) ----------------------------------

    def _l10n_do_queue(self, pending):
        """Queue the run's payslips to be confirmed by the scheduled job, with
        the rights of the user who asks."""
        self.ensure_one()
        self.check_access("write")
        self.sudo().write(
            {
                "l10n_do_confirm_state": "queued",
                "l10n_do_confirm_user_id": self.env.user.id,
                "l10n_do_queued_slip_ids": [Command.set(pending.ids)],
                "l10n_do_confirm_total": len(pending),
                "l10n_do_unconfirmed_ids": [Command.clear()],
                "l10n_do_confirm_report": False,
            }
        )
        self.env.ref("l10n_do_payroll.cron_confirm_runs").sudo()._trigger()
        return self._l10n_do_notification(
            "success",
            self.env._(
                "The %(count)s payslips will be confirmed in the background. The "
                "run shows the progress.",
                count=len(pending),
            ),
            {"type": "ir.actions.client", "tag": "soft_reload"},
        )

    @api.model
    def _cron_l10n_do_confirm_runs(self):
        """The scheduled job: confirm the queued runs, one batch of payslips
        per transaction. A batch is undone if the job stops in its middle; the
        payslips of the batches already done are not in the queue any more, so
        that none is confirmed twice."""
        Cron = self.env["ir.cron"]
        runs = self.sudo().search(
            [("l10n_do_confirm_state", "=", "queued")], order="id", limit=100
        )
        Cron._commit_progress(
            remaining=sum(len(run.l10n_do_queued_slip_ids) for run in runs)
        )
        for run in runs:
            while run.l10n_do_confirm_state == "queued":
                processed = run._l10n_do_confirm_next_batch()
                if not Cron._commit_progress(processed):
                    return

    def _l10n_do_confirm_next_batch(self):
        """Compute and confirm the next batch of the run's queued payslips as
        the user who asked, record those not confirmed and why, and finish the
        run after its last batch. Returns the number of payslips taken."""
        self.ensure_one()
        run = self.sudo()
        user = run.l10n_do_confirm_user_id or self.env.user
        size = self._l10n_do_parameter(BATCH_PARAMETER, DEFAULT_BATCH)
        batch = run.l10n_do_queued_slip_ids.sorted("id")[:size]
        slips = batch.with_user(user).with_company(run.company_id)
        slips = slips.with_context(lang=user.lang)
        # A payslip confirmed or cancelled since it was queued is left alone.
        failures = slips.filtered(
            lambda p: p.state in ("draft", "verify")
        )._l10n_do_confirm_each()
        lines = [
            slips.env._(
                "%(employee)s (%(payslip)s): %(reason)s",
                employee=payslip.employee_id.name,
                payslip=payslip._l10n_do_label(),
                reason=reason,
            )
            for payslip, reason in failures.items()
        ]
        values = {"l10n_do_queued_slip_ids": [Command.unlink(p.id) for p in batch]}
        if failures:
            values["l10n_do_unconfirmed_ids"] = [
                Command.link(payslip.id) for payslip in failures
            ]
            values["l10n_do_confirm_report"] = "\n".join(
                filter(None, [run.l10n_do_confirm_report, *lines])
            )
        run.write(values)
        if not run.l10n_do_queued_slip_ids:
            # R86: with one entry per pay run, the entry is posted once, with
            # the last batch.
            run.with_user(user).with_company(run.company_id)._l10n_do_post()
            run.l10n_do_confirm_state = "done"
        return len(batch)

    def action_l10n_do_unconfirmed(self):
        """The payslips the background confirmation did not confirm."""
        self.ensure_one()
        return self._l10n_do_list(
            self.l10n_do_unconfirmed_ids._filtered_access("read"),
            self.env._("Payslips not confirmed"),
        )
