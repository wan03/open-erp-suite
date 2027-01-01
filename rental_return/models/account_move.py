# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    rental_charge_order_id = fields.Many2one(
        "sale.order",
        string="Rental order of the charges",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    rental_charge_ids = fields.Many2many(
        "rental.charge",
        string="Rental charges",
        compute="_compute_rental_charge_ids",
    )
    rental_charge_count = fields.Integer(compute="_compute_rental_charge_ids")

    @api.depends("invoice_line_ids", "reversed_entry_id")
    def _compute_rental_charge_ids(self):
        Charge = self.env["rental.charge"]
        for move in self:
            charges = Charge
            sources = move.invoice_line_ids | move.reversed_entry_id.invoice_line_ids
            if sources.ids:
                charges = Charge.search([("invoice_line_id", "in", sources.ids)])
            move.rental_charge_ids = charges
            move.rental_charge_count = len(charges)

    def _rental_charges(self):
        lines = self.line_ids
        if not lines.ids:
            return self.env["rental.charge"]
        return (
            self.env["rental.charge"]
            .sudo()
            .search([("invoice_line_id", "in", lines.ids)])
        )

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted._rental_charges()._rental_sync_invoice_state()
        return posted

    def button_draft(self):
        res = super().button_draft()
        self._rental_charges()._rental_sync_invoice_state()
        return res

    def button_cancel(self):
        res = super().button_cancel()
        self._rental_charges()._rental_sync_invoice_state()
        return res

    def unlink(self):
        charges = self._rental_charges()
        res = super().unlink()
        charges.exists()._rental_sync_invoice_state()
        return res

    def action_view_rental_charges(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "rental_return.rental_charge_action"
        )
        action["domain"] = [("id", "in", self.rental_charge_ids.ids)]
        action["context"] = {"create": False}
        return action

    def action_view_rental_order(self):
        self.ensure_one()
        order = self.rental_charge_order_id or (
            self.reversed_entry_id.rental_charge_order_id
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "view_mode": "form",
            "res_id": order.id,
        }
