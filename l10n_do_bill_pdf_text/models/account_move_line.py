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
        lines._l10n_do_bill_person_lines().move_id._l10n_do_bill_lines_touched()
        return lines

    def write(self, vals):
        moves = self.env["account.move"]
        if PERSON_FIELDS & set(vals):
            moves = self._l10n_do_bill_person_lines().move_id
        res = super().write(vals)
        if moves:
            moves._l10n_do_bill_lines_touched()
        return res

    @api.ondelete(at_uninstall=False)
    def _l10n_do_bill_unlink_lines(self):
        self._l10n_do_bill_person_lines().move_id._l10n_do_bill_lines_touched()
