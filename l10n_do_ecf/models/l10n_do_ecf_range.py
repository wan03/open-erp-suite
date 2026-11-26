from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..const import ECF_TYPES, ENVIRONMENTS, MAX_SEQUENCE, NO_EXPIRY_TYPES

RANGE_WARNING_DAYS = 30
NUMBER_DIGITS = (16, 0)


def format_encf(type_code, number):
    """R16: E + two-digit type + ten-digit zero-padded sequence."""
    return f"E{type_code}{int(number):010d}"


class L10nDoEcfRange(models.Model):
    _name = "l10n_do_ecf.range"
    _description = "e-CF number range"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "company_id, environment, ecf_type, expiry_date, first_number, id"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    environment = fields.Selection(
        ENVIRONMENTS,
        required=True,
        default=lambda self: self.env.company.l10n_do_ecf_environment or "testecf",
        tracking=True,
    )
    document_type_id = fields.Many2one(
        "l10n_latam.document.type",
        string="e-CF type",
        required=True,
        domain=[("country_id.code", "=", "DO"), ("code", "in", ECF_TYPES)],
    )
    ecf_type = fields.Char(related="document_type_id.code", store=True, string="Type")
    first_number = fields.Float(digits=NUMBER_DIGITS, required=True, tracking=True)
    last_number = fields.Float(digits=NUMBER_DIGITS, required=True, tracking=True)
    next_number = fields.Float(
        digits=NUMBER_DIGITS,
        readonly=True,
        copy=False,
        help="Lowest number not yet assigned.",
    )
    expiry_date = fields.Date(tracking=True)
    authorization_date = fields.Date(default=fields.Date.context_today)
    void_ids = fields.One2many(
        "l10n_do_ecf.range.void", "range_id", string="Voided numbers"
    )
    remaining_count = fields.Float(
        digits=NUMBER_DIGITS, compute="_compute_remaining_count", string="Numbers left"
    )
    state = fields.Selection(
        [("active", "Active"), ("exhausted", "Exhausted"), ("expired", "Expired")],
        compute="_compute_state",
    )
    warning = fields.Char(compute="_compute_state")
    low_warning_sent = fields.Boolean(copy=False, readonly=True)

    @api.depends("ecf_type", "first_number", "last_number", "environment")
    def _compute_display_name(self):
        labels = dict(self._fields["environment"]._description_selection(self.env))
        for record in self:
            record.display_name = "E{} {}-{} ({})".format(
                record.ecf_type or "",
                int(record.first_number),
                int(record.last_number),
                labels.get(record.environment, ""),
            )

    @api.depends("first_number", "last_number", "next_number", "void_ids")
    def _compute_remaining_count(self):
        for record in self:
            start = int(
                max(record.next_number or record.first_number, record.first_number)
            )
            last = int(record.last_number)
            remaining = max(last - start + 1, 0)
            for void in record.void_ids:
                low, high = (
                    max(int(void.first_number), start),
                    min(int(void.last_number), last),
                )
                if high >= low:
                    remaining -= high - low + 1
            record.remaining_count = max(remaining, 0)

    @api.depends("remaining_count", "expiry_date")
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for record in self:
            if record.expiry_date and record.expiry_date < today:
                record.state = "expired"
            elif record.remaining_count <= 0:
                record.state = "exhausted"
            else:
                record.state = "active"
            record.warning = record._get_warning(today)

    def _get_warning(self, today):
        """R19: few numbers left or expiry within 30 days."""
        self.ensure_one()
        if self.state != "active":
            return False
        threshold = self.company_id.l10n_do_ecf_low_range_threshold or 100
        messages = []
        if self.remaining_count < threshold:
            messages.append(self.env._("%s numbers left", int(self.remaining_count)))
        if self.expiry_date and self.expiry_date <= today + timedelta(
            days=RANGE_WARNING_DAYS
        ):
            messages.append(self.env._("expires on %s", self.expiry_date))
        return ", ".join(messages) or False

    # ------------------------------------------------------------------
    # Constraints (R14)
    # ------------------------------------------------------------------

    @api.constrains(
        "first_number", "last_number", "expiry_date", "document_type_id", "environment"
    )
    def _check_bounds(self):
        for record in self:
            first, last = int(record.first_number), int(record.last_number)
            if first > last:
                raise ValidationError(
                    self.env._("The first number must not exceed the last number.")
                )
            if first < 1 or last > MAX_SEQUENCE:
                raise ValidationError(
                    self.env._("Range bounds must be between 1 and 9,999,999,999.")
                )
            if record.first_number != first or record.last_number != last:
                raise ValidationError(self.env._("Range bounds must be whole numbers."))
            if not record.expiry_date and record.ecf_type not in NO_EXPIRY_TYPES:
                raise ValidationError(
                    self.env._(
                        "A range of type %s needs an expiry date.", record.ecf_type
                    )
                )
            overlapping = self.search(
                [
                    ("id", "!=", record.id),
                    ("company_id", "=", record.company_id.id),
                    ("environment", "=", record.environment),
                    ("document_type_id", "=", record.document_type_id.id),
                    ("first_number", "<=", record.last_number),
                    ("last_number", ">=", record.first_number),
                ],
                limit=1,
            )
            if overlapping:
                raise ValidationError(
                    self.env._(
                        "The range overlaps %(other)s of the same type and "
                        "environment.",
                        other=overlapping.display_name,
                    )
                )

    @api.constrains("first_number", "last_number", "next_number")
    def _check_used_numbers(self):
        for record in self:
            if record.next_number and record.next_number > record.first_number:
                used_last = int(record.next_number) - 1
                if used_last > record.last_number:
                    raise ValidationError(
                        self.env._(
                            "The range cannot end before its last assigned number."
                        )
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault("next_number", vals.get("first_number"))
        return super().create(vals_list)

    def write(self, vals):
        if "first_number" in vals:
            for record in self:
                if record.next_number and record.next_number > record.first_number:
                    raise UserError(
                        self.env._(
                            "The first number of a range that has been used cannot "
                            "change."
                        )
                    )
        res = super().write(vals)
        if "first_number" in vals:
            for record in self:
                record.next_number = record.first_number
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used(self):
        for record in self:
            if record.next_number and record.next_number > record.first_number:
                raise UserError(
                    self.env._("A range with assigned numbers cannot be deleted.")
                )

    # ------------------------------------------------------------------
    # Numbering (R15, R17, R18)
    # ------------------------------------------------------------------

    def _next_free(self, candidate):
        """Smallest number >= candidate that is not inside a voided sub-range."""
        self.ensure_one()
        moved = True
        while moved:
            moved = False
            for void in self.void_ids:
                if void.first_number <= candidate <= void.last_number:
                    candidate = int(void.last_number) + 1
                    moved = True
        return candidate

    @api.model
    def _take_number(self, company, type_code, environment, issue_date):
        """Take the next e-NCF for a type under a row lock; return (range, e-NCF).

        Raises UserError when no usable range exists (R18) or the issue date is
        after the expiry of every usable range (R17).
        """
        today = fields.Date.context_today(self)
        domain = [
            ("company_id", "=", company.id),
            ("environment", "=", environment),
            ("ecf_type", "=", type_code),
        ]
        candidates = self.sudo().search(domain)
        if candidates:
            self.env.cr.execute(
                "SELECT id FROM l10n_do_ecf_range WHERE id IN %s "
                "ORDER BY id FOR UPDATE",
                [tuple(candidates.ids)],
                log_exceptions=False,
            )
            candidates.invalidate_recordset(["next_number"])
        env_label = dict(self._fields["environment"]._description_selection(self.env))[
            environment
        ]
        limit_date = max(today, issue_date or today)
        expired = candidates.filtered(
            lambda r: r.expiry_date and r.expiry_date < limit_date
        )
        usable = (candidates - expired).sorted(
            lambda r: (
                r.expiry_date or fields.Date.to_date("9999-12-31"),
                r.authorization_date or today,
                r.first_number,
                r.id,
            )
        )
        for record in usable:
            number = record._next_free(int(record.next_number or record.first_number))
            if number <= record.last_number:
                record.next_number = number + 1
                return record, format_encf(type_code, number)
        if expired:
            raise UserError(
                self.env._(
                    "The e-NCF range of type %(type)s in the %(env)s environment "
                    "expired "
                    "on %(date)s; it cannot number a document dated %(issue)s.",
                    type=type_code,
                    env=env_label,
                    date=expired[-1].expiry_date,
                    issue=issue_date or today,
                )
            )
        raise UserError(
            self.env._(
                "There is no usable e-NCF range of type %(type)s for the %(env)s "
                "environment. Record the range DGII authorised before posting.",
                type=type_code,
                env=env_label,
            )
        )

    def _contains(self, number):
        self.ensure_one()
        return self.first_number <= number <= self.last_number

    # ------------------------------------------------------------------
    # Warnings (R19)
    # ------------------------------------------------------------------

    @api.model
    def _cron_warn_low_ranges(self):
        for record in self.search([("low_warning_sent", "=", False)]):
            if record.state != "active" or not record.warning:
                continue
            record.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.env._("e-NCF range running out"),
                note=record.warning,
                user_id=record.company_id._l10n_do_ecf_manager().id,
            )
            record.low_warning_sent = True


class L10nDoEcfRangeVoid(models.Model):
    _name = "l10n_do_ecf.range.void"
    _description = "Voided e-NCF numbers of a range"
    _order = "range_id, first_number"

    range_id = fields.Many2one(
        "l10n_do_ecf.range", required=True, ondelete="cascade", index=True
    )
    first_number = fields.Float(digits=NUMBER_DIGITS, required=True)
    last_number = fields.Float(digits=NUMBER_DIGITS, required=True)
    annulment_id = fields.Many2one("l10n_do_ecf.annulment", readonly=True)
