from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = "account.move"

    # R30.3: the registry lists the supplier RNC of a read draft that has no
    # supplier.
    l10n_do_bill_in_registry = fields.Boolean(
        string="Supplier in the DGII taxpayer list",
        compute="_compute_l10n_do_bill_in_registry",
    )

    @api.depends("state", "partner_id", "l10n_do_bill_reading_id.value_ids.value")
    def _compute_l10n_do_bill_in_registry(self):
        for move in self:
            move.l10n_do_bill_in_registry = bool(
                move.l10n_do_bill_is_read
                and move.state == "draft"
                and not move.partner_id
                and move.l10n_do_bill_reading_id._l10n_do_bill_registry_entry()
            )

    def action_l10n_do_bill_create_supplier_registry(self):
        """R30.3: "Create supplier from the registry"; never done
        automatically (as receiver R35)."""
        reading = self._l10n_do_bill_reading()
        entry = reading._l10n_do_bill_registry_entry()
        if not entry:
            raise UserError(
                self.env._("The DGII taxpayer list does not list the supplier RNC.")
            )
        return self._l10n_do_bill_create_supplier(entry.legal_name)
