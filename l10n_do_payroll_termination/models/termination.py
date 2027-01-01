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

# R72, in the order of the Labour Code: each reason by the first article of the
# Code that table R72 cites for it (see REASON_ARTICLES).
# TODO: question 1 of issue #345 (this order or the order of table R72).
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

# TODO: question 2 of issue #345 (the spec describes ordinals 2 and 5 only).
ART82_ORDINALS = [
    ("1", "Ordinal 1"),
    ("2", "Ordinal 2 (death of the worker)"),
    ("3", "Ordinal 3"),
    ("4", "Ordinal 4"),
    ("5", "Ordinal 5 (closure or reduction of staff)"),
]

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

    @api.constrains("employee_id", "date_end")
    def _check_one_per_contract_end(self):
        for record in self:
            other = self.search_count(
                [
                    ("id", "!=", record.id),
                    ("employee_id", "=", record.employee_id.id),
                    ("date_end", "=", record.date_end),
                ],
                limit=1,
            )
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
        """R79: confirm after the checks; errors stop it, warnings do not."""
        for record in self.filtered(lambda r: r.state == "borrador"):
            record._l10n_do_raise_errors()
            record.state = "confirmada"
        return True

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
