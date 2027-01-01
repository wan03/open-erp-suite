"""R46.5: lines built from the values, and lines changed by a person."""

from odoo import api, fields, models

# Fields a person changes on a line; the others are Community's bookkeeping.
PERSON_FIELDS = {
    "account_id",
    "price_unit",
    "quantity",
    "tax_ids",
    "product_id",
    "discount",
    "name",
}


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # taxable_18, exempt or total: the value a line was built from (R41).
    l10n_do_bill_line_key = fields.Char(
        string="Line of a reading", readonly=True, copy=False
    )
    # R62.3: this line was changed by a person.
    l10n_do_bill_line_changed = fields.Boolean(
        string="Changed by a person", readonly=True, copy=False
    )

    def _l10n_do_bill_person_lines(self):
        """Product lines of draft read bills, outside the module's own building."""
        if self.env.context.get("l10n_do_bill_building"):
            return self.browse()
        return self.filtered(
            lambda line: line.display_type == "product"
            and line.move_id.state == "draft"
            and line.move_id.l10n_do_bill_is_read
        )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        person = lines._l10n_do_bill_person_lines()
        person._l10n_do_bill_mark_changed()
        person.move_id._l10n_do_bill_lines_touched()
        return lines

    def write(self, vals):
        person = self.browse()
        if PERSON_FIELDS & set(vals):
            person = self._l10n_do_bill_person_lines()
        res = super().write(vals)
        if person:
            person._l10n_do_bill_mark_changed()
            person.move_id._l10n_do_bill_lines_touched()
        return res

    def _l10n_do_bill_mark_changed(self):
        lines = self.filtered(lambda line: not line.l10n_do_bill_line_changed)
        if lines:
            lines.with_context(l10n_do_bill_building=True).sudo().write(
                {"l10n_do_bill_line_changed": True}
            )

    @api.ondelete(at_uninstall=False)
    def _l10n_do_bill_unlink_lines(self):
        self._l10n_do_bill_person_lines().move_id._l10n_do_bill_lines_touched()
