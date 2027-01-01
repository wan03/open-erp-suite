# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    rental_charge_ids = fields.One2many(
        "rental.charge", "order_id", string="Rental charges"
    )
    rental_charge_count = fields.Integer(compute="_compute_rental_charge_figures")
    rental_charge_total = fields.Monetary(
        string="Charges total", compute="_compute_rental_charge_figures"
    )
    rental_has_pending = fields.Boolean(compute="_compute_rental_has_pending")
    rental_extension_covers_past = fields.Boolean(
        compute="_compute_rental_extension_covers_past"
    )

    @api.depends("rental_charge_ids.amount")
    def _compute_rental_charge_figures(self):
        for order in self:
            order.rental_charge_count = len(order.rental_charge_ids)
            order.rental_charge_total = sum(order.rental_charge_ids.mapped("amount"))

    def _rental_return_rentals(self):
        self.ensure_one()
        if not self.id:
            return self.env["sale.rental"]
        return self.env["sale.rental"].search(
            [("start_order_id", "=", self.id), ("state", "!=", "cancel")]
        )

    @api.depends("order_line", "state")
    def _compute_rental_has_pending(self):
        for order in self:
            order.rental_has_pending = bool(
                order.is_rental_order
                and order.state == "sale"
                and any(r.qty_delivered_rental for r in order._rental_return_rentals())
            )

    @api.depends("order_line.rental_type", "order_line.start_date", "state")
    def _compute_rental_extension_covers_past(self):
        for order in self:
            today = fields.Date.context_today(order)
            order.rental_extension_covers_past = order.state in (
                "draft",
                "sent",
            ) and any(
                line.rental_type == "rental_extension"
                and line.start_date
                and line.start_date < today
                for line in order.order_line
            )

    # ------------------------------------------------------------------
    # Return wizard (R14)
    # ------------------------------------------------------------------

    def _rental_wizard_rentals(self, mode):
        self.ensure_one()
        rentals = self._rental_return_rentals()
        only = self.env.context.get("rental_return_rental_ids")
        if only:
            rentals = rentals.filtered(lambda r: r.id in only)
        if mode == "return":
            return rentals.filtered(lambda r: r.qty_pending > 0)
        return rentals.filtered(lambda r: r.qty_delivered_rental > 0)

    def action_rental_return(self):
        self.ensure_one()
        rentals = self._rental_wizard_rentals("return")
        if not rentals:
            raise UserError(
                self.env._("No rented item of %(order)s is out.", order=self.name)
            )
        if all(rental.is_tracked for rental in rentals):
            # Items tracked by lot or serial number are returned in Inventory.
            return rentals._rental_action_open_returns()
        return self._rental_open_wizard("return", rentals)

    def action_rental_damage_loss(self):
        self.ensure_one()
        rentals = self._rental_wizard_rentals("damage_loss")
        if not rentals:
            raise UserError(
                self.env._(
                    "No rented item of %(order)s has been delivered.", order=self.name
                )
            )
        return self._rental_open_wizard("damage_loss", rentals)

    def _rental_open_wizard(self, mode, rentals):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Record return")
            if mode == "return"
            else self.env._("Record damage or loss"),
            "res_model": "rental.return.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_order_id": self.id,
                "default_mode": mode,
                "rental_return_rental_ids": rentals.ids,
            },
        }

    def action_view_rental_charges(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "rental_return.rental_charge_action"
        )
        action["domain"] = [("order_id", "=", self.id)]
        rentals = self._rental_return_rentals()
        action["context"] = {
            "default_kind": "other",
            "default_rental_id": rentals[:1].id,
        }
        return action

    # ------------------------------------------------------------------
    # Extensions (R18) and the due moment (R79 hook)
    # ------------------------------------------------------------------

    def action_confirm(self):
        res = super().action_confirm()
        rentals = self.order_line.filtered(
            lambda line: line.rental_type == "rental_extension"
        ).extension_rental_id
        if rentals:
            rentals._rental_return_on_due_moment_change()
        return res

    def _action_cancel(self):
        rentals = self.order_line.filtered(
            lambda line: line.rental_type == "rental_extension" and line.state == "sale"
        ).extension_rental_id
        res = super()._action_cancel()
        if rentals:
            rentals._rental_return_on_due_moment_change()
        return res

    # ------------------------------------------------------------------
    # Terms on documents (R34)
    # ------------------------------------------------------------------

    def _rental_terms_placeholders(self):
        """Values of the placeholders of the terms block. rental_late_fee
        and rental_deposit fill {late_fees} and {deposit}."""
        self.ensure_one()
        company = self.company_id
        minutes = min(int(round(company.rental_return_cutoff * 60)), 1439)
        return {
            "cutoff": f"{minutes // 60:02d}:{minutes % 60:02d}",
            "late_fees": self.env._("none"),
            "deposit": self.env._("none"),
        }

    def _rental_terms_text(self):
        self.ensure_one()
        text = self.company_id.rental_terms_text or ""
        for key, value in self._rental_terms_placeholders().items():
            text = text.replace("{" + key + "}", value)
        return text


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def update_start_end_date(self, date_start, date_end):
        res = super().update_start_end_date(date_start, date_end)
        rentals = self.env["sale.rental"].search(
            [("start_order_line_id", "in", self.ids)]
        )
        if rentals:
            rentals._rental_return_on_due_moment_change()
        return res
