# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models

from odoo.addons.payment_charge_request.models.payment_charge_request import (
    CLOSED_STATES,
)

# R1.3: the states of a quotation or order that can be charged.
CHARGEABLE_STATES = ("draft", "sent", "sale")


class SaleOrder(models.Model):
    _inherit = "sale.order"

    charge_request_ids = fields.One2many(
        "payment.charge.request",
        "sale_order_id",
        string="Charges of the order",
        readonly=True,
    )
    charge_request_count = fields.Integer(
        string="Charges", compute="_compute_charge_request_stats"
    )
    charge_amount_net = fields.Monetary(
        string="Net collected", compute="_compute_charge_request_stats"
    )
    can_charge = fields.Boolean(compute="_compute_can_charge")

    def _compute_charge_request_stats(self):
        """R95: the order's charges the user may read, and their net (in the
        order's currency, which is the charges' currency)."""
        charge_model = self.env["payment.charge.request"]
        if not charge_model.has_access("read"):
            self.charge_request_count = 0
            self.charge_amount_net = 0.0
            return
        groups = {
            order.id: (count, net)
            for order, count, net in charge_model._read_group(
                [("sale_order_id", "in", self.ids)],
                ["sale_order_id"],
                ["__count", "amount_net:sum"],
            )
        }
        for order in self:
            count, net = groups.get(order.id, (0, 0.0))
            order.charge_request_count = count
            order.charge_amount_net = net

    @api.depends("state", "amount_total", "transaction_ids.state")
    def _compute_can_charge(self):
        """R1.3: draft, sent or confirmed, and total - amount paid > 0."""
        for order in self:
            order.can_charge = bool(
                order.state in CHARGEABLE_STATES
                and order.currency_id.compare_amounts(
                    order.amount_total - order.amount_paid, 0
                )
                > 0
            )

    def _charge_document_label(self):
        """R3, R42.2: "Cotización S00010" or "Pedido S00010"."""
        self.ensure_one()
        if self.state in ("draft", "sent"):
            return self.env._("Quotation %(number)s", number=self.name)
        return self.env._("Order %(number)s", number=self.name)

    def action_open_charge_wizard(self):
        """R1.3: "Cobrar" on a quotation or an order."""
        self.ensure_one()
        return self.env["payment.charge.request.wizard"]._action_open(self)

    def action_view_charge_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_request"
        )
        action["domain"] = [("sale_order_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    def _charge_cancel_if_paid(self):
        """R87 for orders: when the order's amount paid reaches its total,
        its open charges with nothing paid or in progress are cancelled."""
        for order in self.sudo():
            if (
                order.currency_id.compare_amounts(order.amount_paid, order.amount_total)
                < 0
            ):
                continue
            charges = order.charge_request_ids.filtered(
                lambda c: not c.is_cancelled and c.state not in CLOSED_STATES
            )
            charges._cancel_paid_elsewhere()
