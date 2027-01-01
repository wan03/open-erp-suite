# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The termination record of specs/l10n_do_payroll_statutory_pay.md, section E,
step T1: R70 (the record), R71 (only a person chooses the reason), R72 (what
each reason pays and the fields a reason needs), R77 (payees) and R79 (the
checks before confirming).

R71 is enforced here, not only in the form:

- ``default_get`` never returns a reason, an art. 82 ordinal or a pension
  answer: not from the context (``default_reason``), not from a user default
  (``ir.default``), not from the field (it has none);
- a reason is written only by the save of the record's form (``web_save``),
  which the web client calls when a person saves it; a create or write from
  anywhere else (an import, a server action, a scheduled job, another module,
  a direct call) that sets or changes it is refused;
- the reason keeps who chose it and when; after confirmation it cannot change.
"""

import contextvars
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date

from .computation import DEADLINE_DAYS
from .tss_change import EXIT

# R72, in the order of the Labour Code: each reason by the first article of the
# Code that table R72 cites for it (see REASON_ARTICLES).
# Issue #345, question 1 (as built): the order of the Labour Code,
# not that of table R72.
REASONS = [
    ("mutuo_consentimiento", "Mutual consent"),
    ("fin_contrato", "End of a contract for a fixed time or for a work"),
    ("fuerza_mayor", "Fortuitous event or force majeure"),
    ("desahucio_empleador", "Termination with notice by the employer"),
    ("desahucio_trabajador", "Termination with notice by the worker (resignation)"),
    ("art82", "Termination of art. 82"),
    ("jubilacion", "Retirement"),
    ("despido", "Dismissal (art. 88)"),
    ("despido_injustificado", "Dismissal declared unjustified"),
    ("dimision", "Resignation for cause"),
    ("dimision_justificada", "Resignation for cause declared justified"),
]

# The first article of the Labour Code table R72 cites for each reason; the
# order of REASONS follows it.
REASON_ARTICLES = {
    "mutuo_consentimiento": 68,
    "fin_contrato": 72,
    "fuerza_mayor": 74,
    "desahucio_empleador": 75,
    "desahucio_trabajador": 75,
    "art82": 82,
    "jubilacion": 83,
    "despido": 87,
    "despido_injustificado": 95,
    "dimision": 96,
    "dimision_justificada": 101,
}

# Issue #345, question 2: the ordinals are shown by their number only; a spec
# session adds their descriptions.
ART82_ORDINALS = [(str(number), f"Ordinal {number}") for number in range(1, 6)]

YES_NO = [("si", "Yes"), ("no", "No")]

STATES = [
    ("borrador", "Draft"),
    ("confirmada", "Confirmed"),
    ("liquidada", "Settled"),
    ("pagada", "Paid"),
]

# R71: the person's choice. These fields have no default and are written only
# by the form's save.
CHOICE_FIELDS = ("reason", "art82_ordinal", "contributory_pension")
# Who chose and when: set by the module when the choice is saved, never typed.
CHOOSER_FIELDS = ("reason_user_id", "reason_date")
# What a confirmed record keeps (R71: a different reason needs a new record).
LOCKED_FIELDS = CHOICE_FIELDS + ("employee_id", "date_communicated", "date_end")

# R79 (c): the reasons the Ministry of Labour must be told of within 48 hours.
MINISTRY_REASONS = ("despido", "desahucio_empleador", "dimision")
# R72: the reasons whose record needs the judgment or agreement reference.
JUDGMENT_REASONS = ("despido_injustificado", "dimision_justificada")
# R79 (a), (b): the TSS change codes of vacation (R50) and of sick and
# maternity leave (H3 R64).
VACATION_CODES = ("VC",)
SUSPENSION_CODES = ("LD", "LM")

# Set while the form's save (web_save) runs; nothing else can set it.
_FORM_SAVE = contextvars.ContextVar("l10n_do_termination_form_save", default=False)


class L10nDoPayrollTermination(models.Model):
    _name = "l10n_do.payroll.termination"
    _description = "Termination of an employment contract"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_end desc, id desc"

    employee_id = fields.Many2one(
        "hr.employee",
        required=True,
        index=True,
        tracking=True,
        domain="[('company_id', 'in', allowed_company_ids)]",
    )
    company_id = fields.Many2one(
        "res.company",
        related="employee_id.company_id",
        store=True,
        index=True,
    )
    reason = fields.Selection(
        REASONS,
        copy=False,
        tracking=True,
        help="Chosen by the payroll officer or manager. Nothing chooses it for "
        "them: the list has no default and no suggestion.",
    )
    art82_ordinal = fields.Selection(
        ART82_ORDINALS,
        string="Ordinal of art. 82",
        copy=False,
        tracking=True,
    )
    contributory_pension = fields.Selection(
        YES_NO,
        string="Contributory pension?",
        copy=False,
        tracking=True,
        help="Whether the worker retires with a pension of the contributory "
        "scheme (Ley 87-01).",
    )
    reason_user_id = fields.Many2one(
        "res.users",
        string="Reason chosen by",
        readonly=True,
        copy=False,
    )
    reason_date = fields.Datetime(
        string="Reason chosen on",
        readonly=True,
        copy=False,
    )
    date_communicated = fields.Date(
        string="Communication date",
        required=True,
        tracking=True,
        help="The day the decision to end the contract was communicated.",
    )
    date_end = fields.Date(
        string="Termination date",
        required=True,
        index=True,
        tracking=True,
        help="The last day of the contract, a day of service.",
    )
    notice_days_given = fields.Integer(
        string="Notice days given",
        compute="_compute_notice_days_given",
        store=True,
        help="Termination date minus the communication date, at least 0.",
    )
    date_ministry = fields.Date(
        string="Communication to the Ministry of Labour",
        tracking=True,
        help="The day the Ministry of Labour was informed of the termination.",
    )
    document_reference = fields.Char(
        string="Supporting document",
        help="A reference of the letter, judgment or approval that supports "
        "the termination.",
    )
    resolution_reference = fields.Char(
        string="Judgment, agreement or approval reference",
        tracking=True,
        help="Needed for a dismissal declared unjustified, a resignation for "
        "cause declared justified, and a closure or reduction of staff "
        "(art. 82, ordinal 5).",
    )
    payee_ids = fields.One2many(
        "l10n_do.payroll.termination.payee",
        "termination_id",
        string="Payees",
        copy=False,
    )
    state = fields.Selection(
        STATES,
        string="Status",
        default="borrador",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    payslip_ids = fields.One2many(
        "hr.payslip",
        "l10n_do_termination_id",
        string="Payslips",
        readonly=True,
        help="The settlements made for the termination, and the complements "
        "of late days.",
    )
    settlement_id = fields.Many2one(
        "hr.payslip",
        compute="_compute_settlement",
        help="The settlement in force: not cancelled and not reversed.",
    )
    settlement_net = fields.Float(
        string="Net pay of the settlement",
        digits="Payroll",
        compute="_compute_settlement",
    )
    late_complement_ids = fields.Many2many(
        "hr.payslip",
        string="Complements of late days",
        compute="_compute_settlement",
    )
    pay_deadline = fields.Date(
        string="Payment deadline",
        compute="_compute_pay_deadline",
        help="The termination date plus ten days (CT art. 86).",
    )
    date_paid = fields.Date(
        string="Net pay paid on",
        readonly=True,
        copy=False,
        help="The date of the payment reconciled with the net pay of the "
        "settlement.",
    )
    late_days_further = fields.Integer(
        string="Further late days",
        compute="_compute_late_days_further",
        help="Days between the date the settlement used and the payment, "
        "not paid yet (CT art. 86).",
    )
    tss_change_ids = fields.One2many(
        "l10n_do.payroll.tss.change",
        "termination_id",
        string="TSS changes",
        readonly=True,
    )
    warning_text = fields.Text(
        string="Warnings",
        compute="_compute_messages",
    )
    information_text = fields.Text(
        string="Information",
        compute="_compute_messages",
    )

    # Display -------------------------------------------------------------------

    @api.depends("employee_id", "date_end")
    def _compute_display_name(self):
        """The employee and T; never the reason."""
        for record in self:
            if record.employee_id and record.date_end:
                record.display_name = self.env._(
                    "%(employee)s, %(date)s",
                    employee=record.employee_id.name,
                    date=format_date(self.env, record.date_end),
                )
            else:
                record.display_name = record.employee_id.name or self.env._(
                    "New termination"
                )

    @api.depends("date_communicated", "date_end")
    def _compute_notice_days_given(self):
        for record in self:
            if record.date_communicated and record.date_end:
                days = (record.date_end - record.date_communicated).days
                record.notice_days_given = max(days, 0)
            else:
                record.notice_days_given = 0

    @api.depends(
        "payslip_ids.state",
        "payslip_ids.l10n_do_reversed",
        "payslip_ids.line_ids.total",
    )
    def _compute_settlement(self):
        for record in self:
            active = record.payslip_ids.filtered(lambda p: p._l10n_do_counts())
            settlement = active.filtered(lambda p: p._l10n_do_is_settlement())
            record.settlement_id = settlement.sorted("id")[-1:]
            record.settlement_net = sum(
                record.settlement_id.line_ids.filtered(
                    lambda x: x.code == "DO_NETO"
                ).mapped("total")
            )
            record.late_complement_ids = active - settlement

    @api.depends("date_end")
    def _compute_pay_deadline(self):
        for record in self:
            record.pay_deadline = record.date_end and record.date_end + timedelta(
                days=DEADLINE_DAYS
            )

    @api.depends("date_paid", "settlement_id", "late_complement_ids")
    def _compute_late_days_further(self):
        """R76: the days from the date the settlement used (its pay date when
        later than the deadline, else the deadline) to the day its net pay
        was paid, less those the complements already pay. Only notice and
        severance carry late days."""
        for record in self:
            record.late_days_further = record._l10n_do_late_days_further()

    def _l10n_do_late_days_further(self):
        self.ensure_one()
        slip = self.settlement_id.sudo()
        if not (slip and self.date_paid and slip.state == "done"):
            return 0
        carries = slip.line_ids.filtered(
            lambda x: x.code in ("DO_PREAV", "DO_CES") and x.total
        )
        if not carries:
            return 0
        deadline = self.date_end + timedelta(days=DEADLINE_DAYS)
        used = max(deadline, slip.l10n_do_pay_date or self.date_end)
        paid = sum(self.late_complement_ids.sudo().mapped("l10n_do_late_days"))
        return max((self.date_paid - used).days - paid, 0)

    @api.depends(
        "reason",
        "art82_ordinal",
        "contributory_pension",
        "date_communicated",
        "date_ministry",
    )
    def _compute_messages(self):
        for record in self:
            checks = record._l10n_do_checks(blocking=False)
            record.warning_text = "\n".join(
                c["message"] for c in checks if c["severity"] == "warning"
            )
            record.information_text = "\n".join(
                c["message"] for c in checks if c["severity"] == "information"
            )

    # R71: only a person chooses the reason ----------------------------------------

    @api.model
    def default_get(self, fields_list):
        """R71: no default reason, ordinal or pension answer, from any source."""
        defaults = super().default_get(fields_list)
        for name in CHOICE_FIELDS + CHOOSER_FIELDS:
            defaults.pop(name, None)
        return defaults

    def web_save(self, vals, specification, next_id=None):
        """The form's save: the only way a person's choice reaches the record."""
        token = _FORM_SAVE.set(True)
        try:
            return super().web_save(vals, specification, next_id=next_id)
        finally:
            _FORM_SAVE.reset(token)

    def _l10n_do_refuse_choice(self):
        raise UserError(
            self.env._(
                "The reason of a termination is chosen by a person, in the "
                "termination's form. It cannot be set or changed by an import, "
                "an automated action or another program."
            )
        )

    def _l10n_do_choice_values(self, vals, changed):
        """Add who chose and when to ``vals`` when the choice ``changed``."""
        if not changed:
            return vals
        if not _FORM_SAVE.get():
            self._l10n_do_refuse_choice()
        vals = dict(vals)
        chosen = vals.get("reason", self[:1].reason if self else False)
        if chosen:
            vals["reason_user_id"] = self.env.uid
            vals["reason_date"] = fields.Datetime.now()
        else:
            vals["reason_user_id"] = False
            vals["reason_date"] = False
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for vals in vals_list:
            if any(name in vals for name in CHOOSER_FIELDS):
                self._l10n_do_refuse_choice()
            changed = any(vals.get(name) for name in CHOICE_FIELDS)
            prepared.append(self._l10n_do_choice_values(vals, changed))
        records = super().create(prepared)
        records.filtered("reason")._l10n_do_log_initial_choice()
        return records

    def _l10n_do_log_initial_choice(self):
        """R71: a reason chosen when the record is created is logged in the
        chatter like any later change (Odoo logs no tracking on creation)."""
        if not self or self.env.context.get("tracking_disable"):
            return
        tracked = self.fields_get(
            list(CHOICE_FIELDS), attributes=("string", "type", "selection")
        )
        for record in self:
            _changes, tracking_value_ids = record._mail_track(
                tracked, dict.fromkeys(CHOICE_FIELDS, False)
            )
            if tracking_value_ids:
                record._message_log(tracking_value_ids=tracking_value_ids)

    def write(self, vals):
        if any(name in vals for name in CHOOSER_FIELDS):
            self._l10n_do_refuse_choice()
        changed_locked = [
            name
            for name in LOCKED_FIELDS
            if name in vals
            and any(
                record._l10n_do_differs(name, vals[name])
                for record in self.filtered(lambda r: r.state != "borrador")
            )
        ]
        if changed_locked:
            raise UserError(
                self.env._(
                    "A confirmed termination cannot change its employee, dates "
                    "or reason. To use another reason, the settlement must be "
                    "refunded and a new termination created."
                )
            )
        new_state = vals.get("state")
        if new_state == "borrador" and any(r.state != "borrador" for r in self):
            # R71: a confirmed record keeps its reason; it never returns to
            # draft, where the reason could change.
            raise UserError(
                self.env._("A confirmed termination cannot return to draft.")
            )
        leaving_draft = (
            self.filtered(lambda r: r.state == "borrador")
            if new_state and new_state != "borrador"
            else self.browse()
        )
        changed = [
            name
            for name in CHOICE_FIELDS
            if name in vals
            and any(record._l10n_do_differs(name, vals[name]) for record in self)
        ]
        if not changed:
            result = super().write(vals)
        else:
            # Who chose is kept per record: write the records whose choice
            # changes on their own.
            result = True
            for record in self:
                record_changed = any(
                    record._l10n_do_differs(name, vals[name]) for name in changed
                )
                record_vals = record._l10n_do_choice_values(vals, record_changed)
                result = super(L10nDoPayrollTermination, record).write(record_vals)
        # R79: whatever confirms a record (the button or a direct write of its
        # state) passes the checks.
        for record in leaving_draft:
            record._l10n_do_raise_errors()
        return result

    def _l10n_do_raise_errors(self):
        self.ensure_one()
        errors = [
            check["message"]
            for check in self._l10n_do_checks()
            if check["severity"] == "error"
        ]
        if errors:
            raise UserError("\n".join(errors))

    def _l10n_do_differs(self, name, value):
        self.ensure_one()
        field = self._fields[name]
        current = self[name]
        if field.type == "many2one":
            current = current.id
        return (current or False) != (value or False)

    def _l10n_do_check_payees_editable(self):
        if any(record.state != "borrador" for record in self):
            raise UserError(
                self.env._("The payees of a confirmed termination cannot change.")
            )

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(record.state != "borrador" for record in self):
            raise UserError(self.env._("Only a termination in draft can be deleted."))

    # R79: checks ----------------------------------------------------------------

    def _l10n_do_leave_on(self, day, codes):
        """The employee's approved leave of a type with one of the TSS change
        ``codes`` that includes ``day``."""
        self.ensure_one()
        return (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", self.employee_id.id),
                    ("state", "=", "validate"),
                    ("holiday_status_id.l10n_do_tss_change_code", "in", list(codes)),
                    ("request_date_from", "<=", day),
                    ("request_date_to", ">=", day),
                ],
                order="request_date_from",
                limit=1,
            )
        )

    def _l10n_do_checks(self, blocking=True):
        """The checks of R71, R72, R77 and R79, each a dict with ``severity``
        (error, warning, information), ``code`` (or False) and ``message``.
        With ``blocking`` False, only what the form shows before confirming:
        warnings and information."""
        self.ensure_one()
        checks = []
        if blocking:
            checks += self._l10n_do_choice_checks()
            checks += self._l10n_do_leave_checks()
            checks += self._l10n_do_payee_checks()
        checks += self._l10n_do_notice_checks()
        return checks

    @staticmethod
    def _l10n_do_check(severity, code, message):
        return {"severity": severity, "code": code, "message": message}

    def _l10n_do_day(self, value):
        return format_date(self.env, value, date_format="dd/MM/yyyy")

    def _l10n_do_choice_checks(self):
        """T-E1, T-E4 and the fields a reason needs (R72), and a contract on T."""
        check = self._l10n_do_check
        reason = self.reason
        checks = []
        if not reason:
            checks.append(
                check(
                    "error", "T-E1", self.env._("Choose the reason of the termination.")
                )
            )
        if reason == "art82" and not self.art82_ordinal:
            checks.append(
                check("error", False, self.env._("Choose the ordinal of art. 82."))
            )
        if reason == "jubilacion" and not self.contributory_pension:
            checks.append(
                check(
                    "error",
                    False,
                    self.env._("Say whether the worker has a contributory pension."),
                )
            )
        if reason in JUDGMENT_REASONS and not self.resolution_reference:
            checks.append(
                check(
                    "error",
                    False,
                    self.env._(
                        "Enter the reference of the judgment or agreement that "
                        "declares the dismissal unjustified or the resignation "
                        "justified (CT arts. 95 and 101)."
                    ),
                )
            )
        if (
            reason == "art82"
            and self.art82_ordinal == "5"
            and not self.resolution_reference
        ):
            checks.append(
                check(
                    "error",
                    "T-E4",
                    self.env._(
                        "The reference of the approval of the closure or of the "
                        "reduction of staff is missing (CT art. 82, ordinal 5)."
                    ),
                )
            )
        if (
            self.employee_id
            and self.date_end
            and not self.employee_id.l10n_do_version_on(self.date_end)
        ):
            checks.append(
                check(
                    "error",
                    False,
                    self.env._(
                        "%(employee)s has no contract on %(date)s.",
                        employee=self.employee_id.name,
                        date=self._l10n_do_day(self.date_end),
                    ),
                )
            )
        return checks

    def _l10n_do_leave_checks(self):
        """R79 a, b: T-E2 and T-E3, for a termination with notice by the
        employer communicated during a vacation, sick or maternity leave."""
        if self.reason != "desahucio_empleador" or not self.date_communicated:
            return []
        day = self._l10n_do_day
        checks = []
        vacation = self._l10n_do_leave_on(self.date_communicated, VACATION_CODES)
        if vacation:
            checks.append(
                self._l10n_do_check(
                    "error",
                    "T-E2",
                    self.env._(
                        "Termination with notice has no effect during the "
                        "worker's vacation (CT art. 75, ordinal 3): vacation "
                        "from %(date_from)s to %(date_to)s.",
                        date_from=day(vacation.request_date_from),
                        date_to=day(vacation.request_date_to),
                    ),
                )
            )
        suspension = self._l10n_do_leave_on(self.date_communicated, SUSPENSION_CODES)
        if suspension:
            checks.append(
                self._l10n_do_check(
                    "error",
                    "T-E3",
                    self.env._(
                        "Termination with notice has no effect while the "
                        "contract is suspended for a cause of the worker (CT "
                        "art. 75, ordinal 2): %(leave)s from %(date_from)s to "
                        "%(date_to)s.",
                        leave=suspension.holiday_status_id.with_env(self.env).name,
                        date_from=day(suspension.request_date_from),
                        date_to=day(suspension.request_date_to),
                    ),
                )
            )
        return checks

    def _l10n_do_payee_checks(self):
        """R77: T-E5, the shares, and payees only for a worker's death."""
        check = self._l10n_do_check
        death = self.reason == "art82" and self.art82_ordinal == "2"
        if death and not self.payee_ids:
            return [
                check(
                    "error",
                    "T-E5",
                    self.env._(
                        "Say who receives the payments for the death of the "
                        "worker (CT art. 82, ordinal 2)."
                    ),
                )
            ]
        if death and round(sum(self.payee_ids.mapped("share")), 2) != 100.0:
            return [
                check(
                    "error",
                    False,
                    self.env._("The shares of the payees must add up to 100 %."),
                )
            ]
        if self.payee_ids and not death:
            return [
                check(
                    "error",
                    False,
                    self.env._(
                        "Payees are entered only for a termination by the death "
                        "of the worker (art. 82, ordinal 2)."
                    ),
                )
            ]
        return []

    def _l10n_do_notice_checks(self):
        """R79 c (T-W1) and the information T-I2 of table R72."""
        checks = []
        late = not self.date_ministry or (
            self.date_communicated
            and self.date_ministry > self.date_communicated + timedelta(days=2)
        )
        if self.reason in MINISTRY_REASONS and late:
            checks.append(
                self._l10n_do_check(
                    "warning",
                    "T-W1",
                    self.env._(
                        "The communication to the Ministry of Labour within 48 "
                        "hours is not recorded (CT arts. 77, 91 and 100). A "
                        "dismissal not communicated in that time is deemed "
                        "without just cause (CT art. 93)."
                    ),
                )
            )
        if self.reason == "jubilacion" and self.contributory_pension == "si":
            checks.append(
                self._l10n_do_check(
                    "information",
                    "T-I2",
                    self.env._(
                        "The pension of the contributory scheme frees the "
                        "employer from the severance for retirement (Ley 87-01 "
                        "art. 58)."
                    ),
                )
            )
        return checks

    @api.constrains("state", "reason")
    def _check_reason_when_confirmed(self):
        for record in self:
            if record.state != "borrador" and not record.reason:
                raise ValidationError(
                    self.env._("Choose the reason of the termination.")
                )

    def _l10n_do_superseded(self):
        """R71: a confirmed record whose settlement was reversed, and that has
        no other, leaves room for a new record (another reason)."""
        self.ensure_one()
        return (
            self.state == "confirmada"
            and not self.settlement_id
            and any(p.l10n_do_reversed for p in self.sudo().payslip_ids)
        )

    def _l10n_do_others_in_force(self):
        """The other records of the same employee and termination date that are
        not superseded."""
        self.ensure_one()
        return (
            self.sudo()
            .search(
                [
                    ("id", "!=", self.id),
                    ("employee_id", "=", self.employee_id.id),
                    ("date_end", "=", self.date_end),
                ]
            )
            .filtered(lambda r: not r._l10n_do_superseded())
        )

    @api.constrains("employee_id", "date_end")
    def _check_one_per_contract_end(self):
        for record in self:
            other = record._l10n_do_others_in_force()
            if other:
                raise ValidationError(
                    self.env._(
                        "%(employee)s already has a termination on %(date)s.",
                        employee=record.employee_id.name,
                        date=format_date(
                            self.env, record.date_end, date_format="dd/MM/yyyy"
                        ),
                    )
                )

    # Actions -----------------------------------------------------------------------

    def action_confirm(self):
        """R79: confirm after the checks; errors stop it, warnings do not.
        R80: confirming makes the draft settlement and computes it; when its
        computation stops (a decision without answer, a month without
        ordinary salary: R10, R79 e), the confirmation stops with it."""
        for record in self.filtered(lambda r: r.state == "borrador"):
            record._l10n_do_raise_errors()
            record.state = "confirmada"
            record._l10n_do_make_settlement()
        return True

    # R80: the settlement ---------------------------------------------------------

    def _l10n_do_journal(self, version):
        self.ensure_one()
        company = self.company_id
        return (
            company.l10n_do_payroll_journal_id
            or (version and version.sudo().journal_id)
            or self.env["account.journal"]
            .sudo()
            .search(
                [("type", "=", "general"), ("company_id", "=", company.id)], limit=1
            )
        )

    def _l10n_do_settlement_values(self):
        """R80: a settlement from the start of the employee's current regular
        period to T, paying the salary of those days (R9), paid on T unless
        the officer changes its pay date."""
        self.ensure_one()
        employee = self.employee_id.sudo()
        company = self.company_id.sudo()
        end = self.date_end
        Payslip = self.env["hr.payslip"]
        start, _end, _share = Payslip.new(
            {"employee_id": employee.id}
        )._l10n_do_regular_period(end)
        version = employee.l10n_do_version_on(end)
        values = {
            "name": self.env._(
                "Settlement of %(employee)s", employee=employee.name
            ),
            "employee_id": employee.id,
            "company_id": company.id,
            "contract_id": version.id if version else False,
            "struct_id": company.l10n_do_payroll_settlement_structure().id,
            "l10n_do_payslip_kind": "settlement",
            "date_from": start,
            "date_to": end,
            "l10n_do_pay_date": end,
            "l10n_do_advance_date_from": start,
            "l10n_do_advance_date_to": end,
            "l10n_do_termination_id": self.id,
        }
        journal = self._l10n_do_journal(version)
        if journal:
            values["journal_id"] = journal.id
        return values

    def _l10n_do_make_settlement(self):
        """The draft settlement of a confirmed record without one, computed."""
        self.ensure_one()
        if self.state != "confirmada":
            raise UserError(
                self.env._("A settlement is made for a confirmed termination.")
            )
        if self.settlement_id:
            raise UserError(
                self.env._(
                    "The termination already has its settlement: %(number)s.",
                    number=self.settlement_id._l10n_do_label(),
                )
            )
        if self._l10n_do_others_in_force():
            raise UserError(
                self.env._(
                    "%(employee)s has another termination on %(date)s.",
                    employee=self.employee_id.name,
                    date=self._l10n_do_day(self.date_end),
                )
            )
        payslip = self.env["hr.payslip"].create(self._l10n_do_settlement_values())
        payslip.compute_sheet()
        return payslip

    def action_create_settlement(self):
        """ "Create settlement": again, after the last one was cancelled or
        reversed, for the same reason."""
        self.ensure_one()
        return self._l10n_do_open(self._l10n_do_make_settlement())

    def action_open_settlement(self):
        self.ensure_one()
        return self._l10n_do_open(self.settlement_id)

    def _l10n_do_open(self, payslip):
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": payslip.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def _l10n_do_sync_settlement(self):
        """R70, R82: the record follows its settlement: "Liquidada" once it is
        confirmed, "Pagada" once its net pay is reconciled, "Confirmada" again
        when it is cancelled or reversed. A confirmed settlement ends the
        employee's version on T and records the TSS exit; a reversed one
        takes them back."""
        for record in self.sudo().filtered(lambda r: r.state != "borrador"):
            slip = record.settlement_id
            date_paid = False
            if slip and slip.state == "done":
                date_paid = slip._l10n_do_net_paid_date() or False
                state = "pagada" if date_paid else "liquidada"
            else:
                state = "confirmada"
            values = {}
            if record.state != state:
                values["state"] = state
            if record.date_paid != date_paid:
                values["date_paid"] = date_paid
            if values:
                record.write(values)
            if state == "confirmada":
                record._l10n_do_undo_exit()
            else:
                record._l10n_do_exit(slip)

    def _l10n_do_exit(self, payslip):
        """R82: the version in force on T ends on T (if open), and the TSS
        change ``SA`` dated T is recorded, once."""
        self.ensure_one()
        Change = self.env["l10n_do.payroll.tss.change"].sudo()
        if Change.search_count(
            [("termination_id", "=", self.id), ("code", "=", EXIT)], limit=1
        ):
            return
        employee = self.employee_id.sudo()
        version = employee.l10n_do_version_on(self.date_end)
        ended = bool(version) and not version.contract_date_end
        if ended:
            version.contract_date_end = self.date_end
        Change.create(
            {
                "employee_id": employee.id,
                "company_id": self.company_id.id,
                "code": EXIT,
                "date": self.date_end,
                "termination_id": self.id,
                "payslip_id": payslip.id,
                "version_id": version.id if version else False,
                "version_ended": ended,
            }
        )

    def _l10n_do_undo_exit(self):
        """A reversed or cancelled settlement archives the exit and gives the
        version back the end it had."""
        self.ensure_one()
        changes = self.env["l10n_do.payroll.tss.change"].sudo().search(
            [("termination_id", "=", self.id), ("code", "=", EXIT)]
        )
        for change in changes:
            version = change.version_id
            if (
                change.version_ended
                and version
                and version.contract_date_end == change.date
            ):
                version.contract_date_end = False
            change.active = False

    # R76: late days after the payment ------------------------------------------------

    def action_create_late_complement(self):
        """ "Create late-payment complement": an off-cycle payslip of the further
        late days, dated the payment date."""
        self.ensure_one()
        days = self.late_days_further
        if not days:
            raise UserError(
                self.env._("The settlement has no late days left to pay.")
            )
        settlement = self.settlement_id.sudo()
        version = self.employee_id.sudo().l10n_do_version_on(self.date_end)
        values = {
            "name": self.env._(
                "Late days of the settlement of %(employee)s",
                employee=self.employee_id.name,
            ),
            "employee_id": self.employee_id.id,
            "company_id": self.company_id.id,
            "contract_id": version.id if version else False,
            "struct_id": settlement.struct_id.id,
            "l10n_do_payslip_kind": "complement",
            "date_from": self.date_paid,
            "date_to": self.date_paid,
            "l10n_do_pay_date": self.date_paid,
            "l10n_do_termination_id": self.id,
            "l10n_do_late_days": days,
            "journal_id": settlement.journal_id.id,
        }
        payslip = self.env["hr.payslip"].create(values)
        payslip.compute_sheet()
        return self._l10n_do_open(payslip)

    # R81: documents ------------------------------------------------------------------

    def action_print_settlement(self):
        """R81: "Liquidación de prestaciones laborales"."""
        self.ensure_one()
        return self.env.ref(
            "l10n_do_payroll_termination.report_liquidacion"
        ).report_action(self)

    def action_print_christmas_statement(self):
        """R27, R81: the Christmas salary statement up to T."""
        self.ensure_one()
        return self.env.ref(
            "l10n_do_payroll_christmas.action_report_constancia_navidad"
        ).report_action(self.employee_id, data={"date_to": str(self.date_end)})

    def action_print_certificate(self):
        """R81: the work certificate of a confirmed termination."""
        self.ensure_one()
        return self.env.ref(
            "l10n_do_payroll_termination.report_certificado_trabajo"
        ).report_action(self)

    # R71: who may follow -----------------------------------------------------------

    def message_subscribe(self, partner_ids=None, subtype_ids=None):
        """Followers are people who may read the record: a follower is told
        of what is posted on it."""
        self._l10n_do_check_readers(partner_ids)
        return super().message_subscribe(
            partner_ids=partner_ids, subtype_ids=subtype_ids
        )

    def message_post(self, **kwargs):
        """A message is sent only to people who may read the record."""
        self._l10n_do_check_readers(kwargs.get("partner_ids"))
        return super().message_post(**kwargs)

    def _l10n_do_check_readers(self, partner_ids):
        if not partner_ids or not self:
            return
        partners = self.env["res.partner"].sudo().browse(partner_ids)
        for partner in partners:
            users = partner.user_ids.filtered(lambda u: not u.share)
            if not any(self._l10n_do_readable_by(user) for user in users):
                raise UserError(
                    self.env._(
                        "%(person)s cannot read this termination, so they "
                        "cannot follow it or receive its messages.",
                        person=partner.display_name,
                    )
                )

    def _l10n_do_readable_by(self, user):
        """Whether ``user`` may read every record of ``self``."""
        records = self.with_user(user).with_context(
            allowed_company_ids=user.company_ids.ids
        )
        return records.has_access("read")
