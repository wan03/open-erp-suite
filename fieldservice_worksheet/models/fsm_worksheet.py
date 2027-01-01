# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import math
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_round
from odoo.tools.mimetypes import guess_mimetype

from .fsm_worksheet_template import QUESTION_KINDS, YES_NO

ANSWER_ORIGINS = [("office", "Office"), ("phone", "Phone")]
# The fields that hold an answer (R19); a change of any is a history row (R21).
ANSWER_FIELDS = {
    "value_yes_no",
    "value_number",
    "value_number_set",
    "value_text",
    "value_option_id",
    "photo_ids",
}
PHOTO_MIMETYPES = ("image/jpeg", "image/png", "image/webp")
PHOTO_MAX_BYTES = 8 * 1024 * 1024
# The question settings copied into each line (R13).
COPIED_FIELDS = (
    "sequence",
    "kind",
    "label",
    "help",
    "required",
    "number_min",
    "number_min_set",
    "number_max",
    "number_max_set",
    "number_digits",
    "unit",
    "text_max",
    "photo_min",
    "photo_max",
)


def format_limit(value):
    """A number limit as people write it: ``0``, ``600``, ``2.5``."""
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


class FsmWorksheetRetentionMixin(models.AbstractModel):
    """R30: records that belong to an order and are kept as long as its
    worksheet (lines, history; with ``fieldservice_worker_day`` also
    signatures and materials). Nobody deletes them before the worksheet's
    «Conservar hasta», except code that runs with ``sudo``."""

    _name = "fsm.worksheet.retention.mixin"
    _description = "Kept as long as the order's worksheet"

    def _fsm_retention_orders(self):
        return self.sudo().mapped("order_id")

    @api.ondelete(at_uninstall=False)
    def _unlink_except_retained(self):
        if self.env.su:
            return
        self._fsm_retention_orders().with_env(self.env)._fsm_check_worksheet_retention()


class FsmWorksheet(models.Model):
    """R12-R17, R29: the copy of a template attached to one order."""

    _name = "fsm.worksheet"
    _inherit = ["fsm.worksheet.retention.mixin"]
    _description = "Field Service Worksheet"
    _rec_name = "template_name"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    template_id = fields.Many2one(
        "fsm.worksheet.template", ondelete="set null", readonly=True
    )
    template_name = fields.Char(readonly=True)
    line_ids = fields.One2many("fsm.worksheet.line", "worksheet_id", string="Lines")
    retention_until = fields.Date(string="Keep Until", readonly=True, copy=False)
    required_count = fields.Integer(compute="_compute_progress")
    required_done_count = fields.Integer(compute="_compute_progress")
    progress_text = fields.Char(string="Progress", compute="_compute_progress")

    _order_uniq = models.Constraint(
        "UNIQUE(order_id)", "An order has at most one worksheet."
    )

    def write(self, vals):
        """R13, R29: a worksheet is written only by the module (copy,
        retention date), never directly by a user."""
        if not self.env.su:
            raise AccessError(
                self.env._("A worksheet changes only through its answers.")
            )
        return super().write(vals)

    @api.depends(
        "line_ids.visible",
        "line_ids.required",
        "line_ids.is_answered",
        "line_ids.photo_count",
    )
    def _compute_progress(self):
        """R18, R53: required answered of required visible."""
        for worksheet in self:
            required = worksheet.line_ids.filtered(
                lambda line: line.visible and line.required and line.kind != "section"
            )
            done = required.filtered(lambda line: not line._fsm_blocker())
            worksheet.required_count = len(required)
            worksheet.required_done_count = len(done)
            worksheet.progress_text = self.env._(
                "%(done)s of %(total)s required answered",
                done=len(done),
                total=len(required),
            )

    @api.model
    def _fsm_create_from_template(self, order, template):
        """R13: copy ``template``, as it is now, into a new worksheet of
        ``order``. Runs as superuser: the caller checked the order."""
        self = self.sudo()
        template = template.sudo()
        worksheet = self.create(
            {
                "order_id": order.id,
                "template_id": template.id,
                "template_name": template.name,
            }
        )
        questions = template.question_ids.sorted(lambda q: (q.sequence, q.id))
        lines = self.env["fsm.worksheet.line"].create(
            [
                dict(
                    {name: question[name] for name in COPIED_FIELDS},
                    worksheet_id=worksheet.id,
                    option_ids=[
                        (0, 0, {"sequence": option.sequence, "label": option.label})
                        for option in question.option_ids
                    ],
                )
                for question in questions
            ]
        )
        line_of = dict(zip(questions, lines, strict=True))
        option_of = {}
        for question, line in line_of.items():
            option_of.update(zip(question.option_ids, line.option_ids, strict=True))
        for question in questions.filtered("condition_question_id"):
            source = question.condition_question_id
            if source not in line_of:
                continue
            line_of[question].write(
                {
                    "condition_line_id": line_of[source].id,
                    "condition_yes_no": question.condition_yes_no,
                    "condition_option_id": option_of.get(
                        question.condition_option_id,
                        self.env["fsm.worksheet.line.option"],
                    ).id,
                }
            )
        if not template.used:
            template.used = True
        return worksheet


class FsmWorksheetLine(models.Model):
    """R13, R18-R22: one question copied into a worksheet, with its answer."""

    _name = "fsm.worksheet.line"
    _inherit = ["fsm.worksheet.retention.mixin"]
    _description = "Field Service Worksheet Line"
    _order = "sequence, id"
    _rec_name = "label"

    worksheet_id = fields.Many2one(
        "fsm.worksheet", required=True, ondelete="cascade", index=True
    )
    order_id = fields.Many2one(related="worksheet_id.order_id", store=True, index=True)
    company_id = fields.Many2one(related="worksheet_id.company_id", store=True)
    # The question, copied (R13)
    sequence = fields.Integer(readonly=True)
    kind = fields.Selection(QUESTION_KINDS, required=True, readonly=True)
    label = fields.Char(string="Question", readonly=True)
    help = fields.Char(readonly=True)
    required = fields.Boolean(readonly=True)
    number_min = fields.Float(string="Minimum", readonly=True)
    number_min_set = fields.Boolean(string="Has a Minimum", readonly=True)
    number_max = fields.Float(string="Maximum", readonly=True)
    number_max_set = fields.Boolean(string="Has a Maximum", readonly=True)
    number_digits = fields.Integer(string="Decimals", readonly=True)
    unit = fields.Char(readonly=True)
    text_max = fields.Integer(string="Maximum Length", readonly=True)
    photo_min = fields.Integer(string="Minimum Photos", readonly=True)
    photo_max = fields.Integer(string="Maximum Photos", readonly=True)
    option_ids = fields.One2many(
        "fsm.worksheet.line.option", "line_id", string="Options", readonly=True
    )
    condition_line_id = fields.Many2one(
        "fsm.worksheet.line", string="Show Only If", readonly=True, ondelete="set null"
    )
    condition_yes_no = fields.Selection(YES_NO, string="Expected Answer", readonly=True)
    condition_option_id = fields.Many2one(
        "fsm.worksheet.line.option",
        string="Expected Option",
        readonly=True,
        ondelete="set null",
    )
    # The answer (R19, R20)
    value_yes_no = fields.Selection(YES_NO, string="Yes / No Answer")
    value_number = fields.Float(string="Number Answer")
    value_number_set = fields.Boolean(string="Number Answered")
    number_input = fields.Char(
        string="Number",
        compute="_compute_number_input",
        inverse="_inverse_number_input",
        help="The number as typed in the office; empty means no answer.",
    )
    value_text = fields.Text(string="Text Answer")
    value_option_id = fields.Many2one(
        "fsm.worksheet.line.option",
        string="Chosen Option",
        ondelete="restrict",
        domain="[('line_id', '=', id)]",
    )
    photo_ids = fields.Many2many(
        "ir.attachment",
        "fsm_worksheet_line_photo_rel",
        "line_id",
        "attachment_id",
        string="Photos",
    )
    answered_by = fields.Many2one("res.users", readonly=True)
    answered_on = fields.Datetime(readonly=True)
    answer_origin = fields.Selection(ANSWER_ORIGINS, string="Origin", readonly=True)
    version = fields.Integer(readonly=True, default=0)
    visible = fields.Boolean(
        compute="_compute_visible", store=True, recursive=True, index=True
    )
    is_answered = fields.Boolean(compute="_compute_is_answered", store=True)
    photo_count = fields.Integer(compute="_compute_is_answered", store=True)
    required_label = fields.Char(
        string="Required Mark", compute="_compute_required_label"
    )

    # Computations ------------------------------------------------------------

    @api.depends(
        "condition_line_id",
        "condition_yes_no",
        "condition_option_id",
        "condition_line_id.visible",
        "condition_line_id.value_yes_no",
        "condition_line_id.value_option_id",
    )
    def _compute_visible(self):
        """R8: visible without a condition, or when the source is visible
        and answered with the expected value."""
        for line in self:
            source = line.condition_line_id
            if not source:
                line.visible = True
            elif not source.visible:
                line.visible = False
            elif source.kind == "yes_no":
                line.visible = bool(
                    source.value_yes_no and source.value_yes_no == line.condition_yes_no
                )
            else:
                line.visible = bool(
                    source.value_option_id
                    and source.value_option_id == line.condition_option_id
                )

    @api.depends(
        "kind",
        "value_yes_no",
        "value_number_set",
        "value_text",
        "value_option_id",
        "photo_ids",
    )
    def _compute_is_answered(self):
        for line in self:
            line.photo_count = len(line.photo_ids)
            line.is_answered = {
                "yes_no": bool(line.value_yes_no),
                "number": line.value_number_set,
                "text": bool(line.value_text),
                "choice": bool(line.value_option_id),
                "photo": bool(line.photo_ids),
            }.get(line.kind, False)

    @api.depends("required", "kind")
    def _compute_required_label(self):
        label = self.env._("Required")
        for line in self:
            line.required_label = (
                label if line.required and line.kind != "section" else ""
            )

    @api.depends("value_number", "value_number_set", "number_digits")
    def _compute_number_input(self):
        for line in self:
            line.number_input = (
                f"{line.value_number:.{line.number_digits}f}"
                if line.kind == "number" and line.value_number_set
                else False
            )

    def _inverse_number_input(self):
        for line in self:
            text = (line.number_input or "").strip()
            if not text:
                value = None
            else:
                try:
                    value = float(text)
                except ValueError as error:
                    raise ValidationError(
                        self.env._("The value must be a number.")
                    ) from error
            line._fsm_set_answer(value)

    # Answers -----------------------------------------------------------------

    def _fsm_answer_origin(self):
        origin = self.env.context.get("fsm_answer_origin") or "office"
        if origin not in dict(ANSWER_ORIGINS):
            raise ValidationError(self.env._("Unknown answer origin."))
        return origin

    def _fsm_check_answer_allowed(self):
        """R17: the answers of a closed order do not change."""
        for line in self:
            if line.sudo().order_id.is_closed:
                raise UserError(
                    self.env._("The order is closed; its answers cannot be changed.")
                )

    def _fsm_answer_text(self):
        """The answer as text, in the current language: «Sí», «245.5 psi»,
        the text, the option, «2 fotos»; empty without an answer. Used by
        the history (R21), the report (R27) and I2's conflict note (R101)."""
        self.ensure_one()
        kind = self.kind
        if kind == "yes_no" and self.value_yes_no:
            return self.env._("Yes") if self.value_yes_no == "yes" else self.env._("No")
        if kind == "number" and self.value_number_set:
            text = f"{self.value_number:.{self.number_digits}f}"
            return f"{text} {self.unit}" if self.unit else text
        if kind == "text":
            return self.value_text or ""
        if kind == "choice":
            return self.value_option_id.label or ""
        if kind == "photo" and self.photo_ids:
            count = len(self.photo_ids)
            return (
                self.env._("1 photo")
                if count == 1
                else self.env._("%(count)s photos", count=count)
            )
        return ""

    def _fsm_number_error(self):
        unit = f" {self.unit}" if self.unit else ""
        low, high = format_limit(self.number_min), format_limit(self.number_max)
        if self.number_min_set and self.number_max_set:
            return self.env._(
                "The value must be between %(min)s and %(max)s%(unit)s.",
                min=low,
                max=high,
                unit=unit,
            )
        if self.number_min_set:
            return self.env._(
                "The value must be at least %(min)s%(unit)s.", min=low, unit=unit
            )
        return self.env._(
            "The value must be at most %(max)s%(unit)s.", max=high, unit=unit
        )

    def _fsm_normalize_number(self, value):
        """R19: a finite number, rounded half-up to the decimals, then
        checked against the limits."""
        try:
            number = float(value)
        except (TypeError, ValueError) as error:
            raise ValidationError(self.env._("The value must be a number.")) from error
        if not math.isfinite(number):
            raise ValidationError(self.env._("The value must be a number."))
        number = float_round(
            number, precision_digits=self.number_digits, rounding_method="HALF-UP"
        )
        if (self.number_min_set and number < self.number_min) or (
            self.number_max_set and number > self.number_max
        ):
            raise ValidationError(self._fsm_number_error())
        return number

    def _fsm_prepare_answer_vals(self, vals):
        """R19: check and normalise the answer values of a write on this
        line."""
        self.ensure_one()
        vals = dict(vals)
        if "value_yes_no" in vals:
            if vals["value_yes_no"] not in (False, None, "yes", "no"):
                raise ValidationError(
                    self.env._("The answer must be yes, no or empty.")
                )
            vals["value_yes_no"] = vals["value_yes_no"] or False
        if "value_number" in vals or "value_number_set" in vals:
            value = vals.get("value_number")
            answered = vals.get(
                "value_number_set", value is not None and value is not False
            )
            if answered:
                vals["value_number"] = self._fsm_normalize_number(
                    value if "value_number" in vals else self.value_number
                )
                vals["value_number_set"] = True
            else:
                vals.update(value_number=0.0, value_number_set=False)
        if "value_text" in vals:
            text = (vals["value_text"] or "").strip()
            if len(text) > self.text_max:
                raise ValidationError(
                    self.env._(
                        "The text has %(count)s characters; the maximum is %(max)s.",
                        count=len(text),
                        max=self.text_max,
                    )
                )
            vals["value_text"] = text or False
        if vals.get("value_option_id"):
            option_id = vals["value_option_id"]
            option_id = (
                option_id.id if isinstance(option_id, models.BaseModel) else option_id
            )
            if option_id not in self.option_ids.ids:
                raise ValidationError(
                    self.env._("The chosen option does not belong to this question.")
                )
            vals["value_option_id"] = option_id
        return vals

    def _fsm_check_photo_content(self, raw):
        """R19: JPEG, PNG or WebP by content, at most 8 MB."""
        if guess_mimetype(raw or b"") not in PHOTO_MIMETYPES:
            raise ValidationError(
                self.env._("Only JPEG, PNG or WebP photos are accepted.")
            )
        if len(raw) > PHOTO_MAX_BYTES:
            raise ValidationError(self.env._("The photo is larger than 8 MB."))

    def _fsm_photo_limit_error(self):
        return ValidationError(
            self.env._(
                "This question accepts at most %(max)s photos.", max=self.photo_max
            )
        )

    def _fsm_after_photo_change(self, before):
        """R19: photos linked through the field are checked and become
        attachments of the line; photos taken off the line are deleted."""
        self.ensure_one()
        added = self.photo_ids - before
        removed = before - self.photo_ids
        if len(self.photo_ids) > self.photo_max:
            raise self._fsm_photo_limit_error()
        if added:
            # Only attachments the user may read, uploaded to this question,
            # can become photos: others belong to another record.
            added.check_access("read")
            if any(
                a.res_model != self._name or a.res_id not in (0, self.id)
                for a in added.sudo()
            ):
                raise ValidationError(
                    self.env._("The photo must be uploaded to this question.")
                )
            for attachment in added.sudo():
                self._fsm_check_photo_content(attachment.raw)
            added.sudo().write({"res_model": self._name, "res_id": self.id})
        owned = removed.sudo().filtered(
            lambda a: a.res_model == self._name and a.res_id == self.id
        )
        if owned:
            owned.with_env(self.env).unlink()

    def write(self, vals):
        if not self.env.su and set(vals) - ANSWER_FIELDS - {"number_input"}:
            # R13, R23: the copied question decides the blockers; only the
            # module changes it.
            raise AccessError(
                self.env._("Only the answer of a worksheet line can be changed.")
            )
        if not ANSWER_FIELDS & set(vals):
            return super().write(vals)
        origin = self._fsm_answer_origin()
        changed = defaultdict(lambda: self.browse())
        for line in self:
            line._fsm_check_answer_allowed()
            line_vals = line._fsm_prepare_answer_vals(vals)
            old_text = line._fsm_answer_text()
            photos_before = line.photo_ids
            super(FsmWorksheetLine, line).write(line_vals)
            if "photo_ids" in line_vals:
                line._fsm_after_photo_change(photos_before)
            new_text = line._fsm_answer_text()
            if new_text != old_text:
                line._fsm_record_answer_change(old_text, new_text, origin)
                changed[line.sudo().order_id] |= line
        for order, lines in changed.items():
            order.with_env(self.env)._fsm_worksheet_answers_changed(lines, origin)
        return True

    def _fsm_record_answer_change(self, old_text, new_text, origin):
        """R20, R21: who, when, from where, the version, and a history
        row."""
        self.ensure_one()
        now = fields.Datetime.now()
        result = super().write(
            {
                "answered_by": self.env.uid,
                "answered_on": now,
                "answer_origin": origin,
                "version": self.version + 1,
            }
        )
        self.env["fsm.worksheet.answer.log"].sudo().create(
            {
                "line_id": self.id,
                "order_id": self.sudo().order_id.id,
                "question": self.label,
                "old_value": old_text,
                "new_value": new_text,
                "user_id": self.env.uid,
                "date": now,
                "origin": origin,
            }
        )
        return result

    def _fsm_set_answer(self, value):
        """Set this line's answer from a plain value, with the checks of
        R19: ``"yes"``/``"no"`` for yes/no, a number, a text, an option id
        (or record) for single choice; ``None`` (or ``False``) clears it.
        For photos only ``None`` is accepted (removes them all); use
        :meth:`_fsm_add_photo` and :meth:`_fsm_remove_photo`. The origin is
        the context key ``fsm_answer_origin`` (``office`` by default)."""
        self.ensure_one()
        empty = value is None or value is False or value == ""
        kind = self.kind
        if kind == "yes_no":
            return self.write({"value_yes_no": False if empty else value})
        if kind == "number":
            if empty:
                return self.write({"value_number_set": False})
            return self.write({"value_number": value, "value_number_set": True})
        if kind == "text":
            return self.write({"value_text": False if empty else value})
        if kind == "choice":
            return self.write({"value_option_id": False if empty else value})
        if kind == "photo" and empty:
            return self.write({"photo_ids": [(5, 0, 0)]})
        raise ValidationError(self.env._("This question takes no such answer."))

    def _fsm_add_photo(self, name, raw, mimetype=None):
        """R19: add a photo (bytes) to this line; returns the attachment."""
        self.ensure_one()
        self._fsm_check_answer_allowed()
        self._fsm_check_photo_content(raw)
        if self.kind != "photo":
            raise ValidationError(self.env._("This question takes no such answer."))
        if len(self.photo_ids) + 1 > self.photo_max:
            raise self._fsm_photo_limit_error()
        attachment = self.env["ir.attachment"].create(
            {
                "name": name,
                "raw": raw,
                "mimetype": guess_mimetype(raw),
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        self.write({"photo_ids": [(4, attachment.id)]})
        return attachment

    def _fsm_remove_photo(self, attachment):
        """R19: take a photo off this line; the attachment is deleted."""
        self.ensure_one()
        return self.write({"photo_ids": [(3, attachment.id)]})

    def action_fsm_clear_answer(self):
        """R22: clear the answer (the office's «Borrar respuesta»)."""
        for line in self:
            line._fsm_set_answer(None)
        return True

    # Blockers ------------------------------------------------------------------

    def _fsm_blocker(self):
        """R23: the blocker of this line, ``(code, message)``, or None."""
        self.ensure_one()
        if not (self.visible and self.required) or self.kind == "section":
            return None
        if self.kind == "photo":
            if self.photo_count < self.photo_min:
                return (
                    "worksheet_photos",
                    self.env._(
                        "%(question)s: has %(count)s of %(min)s required photos.",
                        question=self.label,
                        count=self.photo_count,
                        min=self.photo_min,
                    ),
                )
            return None
        if not self.is_answered:
            return (
                "worksheet_missing",
                self.env._("Missing answer: %(question)s", question=self.label),
            )
        return None


class FsmWorksheetLineOption(models.Model):
    """R13: an option copied from the question into the line."""

    _name = "fsm.worksheet.line.option"
    _description = "Field Service Worksheet Line Option"
    _order = "sequence, id"
    _rec_name = "label"

    line_id = fields.Many2one(
        "fsm.worksheet.line", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer()
    label = fields.Char(required=True)


class FsmWorksheetAnswerLog(models.Model):
    """R21: one change of an answer. Read-only for everyone."""

    _name = "fsm.worksheet.answer.log"
    _inherit = ["fsm.worksheet.retention.mixin"]
    _description = "Field Service Worksheet Answer History"
    _order = "date desc, id desc"

    line_id = fields.Many2one(
        "fsm.worksheet.line", ondelete="set null", index=True, readonly=True
    )
    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    question = fields.Char(readonly=True)
    old_value = fields.Text(readonly=True)
    new_value = fields.Text(readonly=True)
    user_id = fields.Many2one("res.users", readonly=True)
    date = fields.Datetime(readonly=True)
    origin = fields.Selection(ANSWER_ORIGINS, readonly=True)
