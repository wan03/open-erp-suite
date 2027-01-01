"""Supplier layouts (spec R28, R29)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..const import (
    DATE_FORMATS,
    DECIMAL_SEPARATORS,
    FIXED_KEYS_AFTER,
    FIXED_KEYS_BEFORE,
    PURCHASE_KINDS,
)
from ..tools import layouts, normalise, texts


class L10nDoBillLayout(models.Model):
    _name = "l10n_do_bill.layout"
    _description = "Supplier layout for reading bills"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        index=True,
        default=lambda self: self._default_company(),
        help="Leave empty to use the layout in every company.",
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Supplier",
        required=True,
        check_company=True,
        domain="[('vat', '!=', False)]",
    )
    detection_text = fields.Char(
        help="The layout also applies to documents whose text contains these "
        "words, when the supplier's RNC is not found.",
    )
    purchase_kind = fields.Selection(PURCHASE_KINDS, string="Default kind of purchase")
    rule_ids = fields.One2many("l10n_do_bill.layout.rule", "layout_id", string="Rules")

    @api.model
    def _default_company(self):
        return self.env.company

    @api.constrains("partner_id")
    def _check_partner_rnc(self):
        for layout in self:
            if not layout._l10n_do_bill_rnc():
                raise ValidationError(
                    self.env._("The supplier of a layout must have an RNC.")
                )

    def _l10n_do_bill_rnc(self):
        self.ensure_one()
        return "".join(ch for ch in (self.partner_id.vat or "") if ch.isdigit())

    @api.model
    def _l10n_do_bill_find(self, company, supplier_rnc, pages):
        """R29: the layout that applies to a reading, or an empty recordset.
        Processing runs as superuser, so the company is filtered here."""
        candidates = (
            self.sudo()
            .with_context(active_test=True)
            .search(
                [("company_id", "in", [company.id, False])],
                order="write_date desc, id desc",
            )
        )
        folded = normalise.fold("\n".join(" ".join(page) for page in pages))

        def applies(layout):
            if supplier_rnc and layout._l10n_do_bill_rnc() == supplier_rnc:
                return True
            detection = normalise.fold(" ".join((layout.detection_text or "").split()))
            return bool(detection) and detection in folded

        matching = candidates.filtered(applies)
        own = matching.filtered("company_id")
        return (own or matching)[:1]

    def _l10n_do_bill_rules(self):
        self.ensure_one()
        return [
            {
                "key": rule.key,
                "expression": rule.expression,
                "date_format": rule.date_format,
                "decimal_separator": rule.decimal_separator,
            }
            for rule in self.rule_ids.sorted(lambda rule: (rule.sequence, rule.id))
        ]

    def action_test(self):
        """R29: the Test dialog."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "l10n_do_bill.layout.test",
            "name": self.env._("Test the layout"),
            "view_mode": "form",
            "target": "new",
            "context": {"default_layout_id": self.id},
        }


class L10nDoBillLayoutRule(models.Model):
    _name = "l10n_do_bill.layout.rule"
    _description = "Rule of a supplier layout"
    _order = "layout_id, sequence, id"

    layout_id = fields.Many2one(
        "l10n_do_bill.layout", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="layout_id.company_id", store=True)
    sequence = fields.Integer(default=10)
    key = fields.Selection(selection="_selection_key", string="Value", required=True)
    expression = fields.Char(
        required=True,
        help="A regular expression with exactly one group in parentheses: the "
        "text of the group is the value.",
    )
    date_format = fields.Selection(DATE_FORMATS)
    decimal_separator = fields.Selection(DECIMAL_SEPARATORS, default=".")

    @api.model
    def _selection_key(self):
        """R18: the values a rule can give; rate keys for every ITBIS rate of
        the user's companies."""
        rates = sorted(
            set(
                self.env["l10n_do_bill.itbis_rate"]
                .sudo()
                .search([("company_id", "in", self.env.companies.ids)])
                .mapped("rate")
            )
            | {18, 16},
            reverse=True,
        )
        keys = list(FIXED_KEYS_BEFORE)
        for rate in rates:
            keys += [f"taxable_{rate}", f"itbis_{rate}"]
        keys += list(FIXED_KEYS_AFTER)
        return [(key, texts.value_label(self.env, key)) for key in keys]

    @api.constrains("expression", "key")
    def _check_expression(self):
        """R28: layout_invalid."""
        for rule in self:
            if layouts.expression_error(rule.expression):
                raise ValidationError(
                    self.env._(
                        "The rule for %(field)s must be a valid regular expression "
                        "with exactly one group (at most 500 characters).",
                        field=texts.value_label(self.env, rule.key or ""),
                    )
                )
