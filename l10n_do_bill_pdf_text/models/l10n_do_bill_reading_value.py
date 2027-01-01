"""The values of a reading (spec R17-R19)."""

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..const import CONFIDENCES, KEY_TYPES, SOURCES, VALUE_STATES
from ..tools import texts, values


class L10nDoBillReadingValue(models.Model):
    """One value of R18 on a reading: the current value with its source,
    source detail and confidence, and the values of lower sources as
    alternatives."""

    _name = "l10n_do_bill.reading.value"
    _description = "Value read from a document"
    _order = "reading_id, sequence, id"
    _rec_name = "key"

    reading_id = fields.Many2one(
        "l10n_do_bill.reading", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="reading_id.company_id", store=True)
    move_id = fields.Many2one(
        related="reading_id.bill_id", store=True, index="btree_not_null"
    )
    sequence = fields.Integer(readonly=True)
    key = fields.Char(required=True, readonly=True)
    label = fields.Char(string="Field", compute="_compute_label")
    value = fields.Char(string="Stored value", readonly=True)
    display_value = fields.Char(string="Current value", compute="_compute_display")
    source = fields.Selection(SOURCES, readonly=True)
    detail_code = fields.Char(readonly=True)
    detail_params = fields.Json(readonly=True)
    detail = fields.Char(string="Source detail", compute="_compute_display")
    confidence = fields.Selection(CONFIDENCES, readonly=True)
    state = fields.Selection(
        VALUE_STATES, default="suggested", required=True, readonly=True
    )
    changed_by_id = fields.Many2one("res.users", string="Changed by", readonly=True)
    changed_at = fields.Datetime(string="Changed at", readonly=True)
    # [{value, source, confidence, detail_code, detail_params}], R17.
    alternatives = fields.Json(readonly=True)
    # R46.3: what a person types on the tab.
    edit_value = fields.Char(
        string="Value",
        compute="_compute_edit_value",
        inverse="_inverse_edit_value",
    )
    alternatives_text = fields.Char(
        string="Other values found", compute="_compute_display"
    )

    _key_unique = models.Constraint(
        "unique(reading_id, key)", "A reading has one value per field."
    )

    @api.depends("key")
    @api.depends_context("lang")
    def _compute_label(self):
        for record in self:
            record.label = texts.value_label(self.env, record.key or "")

    def _l10n_do_bill_kind(self):
        self.ensure_one()
        return values.key_type(self.key or "", KEY_TYPES)

    def _l10n_do_bill_show(self, value):
        """What the tab shows for a canonical value of this key."""
        kind = self._l10n_do_bill_kind()
        if kind == "kind" and value:
            field = self.env["res.company"]._fields["l10n_do_bill_purchase_kind"]
            return dict(field._description_selection(self.env)).get(value, value)
        return values.display(kind, value)

    @api.depends("key", "value", "detail_code", "detail_params", "alternatives")
    @api.depends_context("lang")
    def _compute_display(self):
        for record in self:
            record.display_value = record._l10n_do_bill_show(record.value)
            record.detail = (
                texts.source_detail(self.env, record.detail_code, record.detail_params)
                if record.detail_code
                else False
            )
            sources = dict(self._fields["source"]._description_selection(self.env))
            record.alternatives_text = "; ".join(
                f"{record._l10n_do_bill_show(item.get('value'))} "
                f"({sources.get(item.get('source'), item.get('source'))})"
                for item in record.alternatives or []
            )

    @api.depends("key", "value")
    @api.depends_context("lang")
    def _compute_edit_value(self):
        for record in self:
            record.edit_value = record._l10n_do_bill_show(record.value)

    def _inverse_edit_value(self):
        """R46.3: the typed text, checked against the type of the value."""
        for record in self:
            kind = record._l10n_do_bill_kind()
            text = record.edit_value or ""
            if kind == "kind":
                labels = {
                    label.lower(): code
                    for code, label in self.env["res.company"]
                    ._fields["l10n_do_bill_purchase_kind"]
                    ._description_selection(self.env)
                }
                text = labels.get(text.strip().lower(), text)
            try:
                value = values.parse(kind, text)
            except ValueError as error:
                raise UserError(texts.layout_error(self.env, text, None)) from error
            if value == (record.value or False) and record.source == "user":
                continue
            reading = record.reading_id
            reading.check_access("read")
            reading._l10n_do_bill_set_value(record.key, value)

    def write(self, vals):
        # R46: people change values only through edit_value and the Confirm
        # button; the module writes the rest as superuser.
        if not self.env.su and set(vals) - {"edit_value"}:
            raise AccessError(
                self.env._("Values read from a document are changed on the tab.")
            )
        if not self.env.su:
            self._l10n_do_bill_check_editable()
        return super().write(vals)

    def _l10n_do_bill_check_editable(self):
        for record in self:
            if not self.env.user.has_group("account.group_account_invoice"):
                raise AccessError(self.env._("Only invoicing users can change values."))
            if record.reading_id.state not in ("to_review", "confirmed"):
                raise UserError(
                    self.env._("The values of this document cannot change.")
                )
            if record.move_id and record.move_id.state != "draft":
                raise UserError(
                    self.env._("The values of a posted bill cannot change.")
                )

    def action_confirm(self):
        """R46: confirm one value."""
        self._l10n_do_bill_check_editable()
        for reading in self.reading_id:
            reading._l10n_do_bill_check_can_confirm(
                keys=[record.key for record in self if record.reading_id == reading]
            )
        self.sudo().filtered(lambda r: r.value and r.state == "suggested").write(
            {
                "state": "confirmed",
                "changed_by_id": self.env.uid,
                "changed_at": fields.Datetime.now(),
            }
        )
        self.reading_id._l10n_do_bill_refresh()
        return True
