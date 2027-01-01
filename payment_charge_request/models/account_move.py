# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    charge_request_ids = fields.Many2many(
        "payment.charge.request",
        "payment_charge_request_invoice_rel",
        "move_id",
        "charge_id",
        string="Charges",
        readonly=True,
        copy=False,
    )
    charge_request_count = fields.Integer(compute="_compute_charge_request_count")
    can_charge = fields.Boolean(compute="_compute_can_charge")

    def _compute_charge_request_count(self):
        charge_model = self.env["payment.charge.request"]
        for move in self:
            # An invoice that is not saved yet has no charges
            invoice = move._origin
            move.charge_request_count = (
                charge_model.search_count(
                    [
                        "|",
                        ("invoice_id", "=", invoice.id),
                        ("charge_invoice_ids", "in", invoice.ids),
                    ]
                )
                if invoice
                else 0
            )

    @api.depends("move_type", "state", "payment_state", "amount_residual")
    def _compute_can_charge(self):
        """R1.2: posted customer invoices with an amount due."""
        for move in self:
            move.can_charge = bool(
                move.move_type == "out_invoice"
                and move.state == "posted"
                and move.payment_state in ("not_paid", "partial")
                and move.currency_id.compare_amounts(move.amount_residual, 0) > 0
            )

    def action_open_charge_wizard(self):
        self.ensure_one()
        return self.env["payment.charge.request.wizard"]._action_open(self)

    def action_view_charge_requests(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_request"
        )
        action["domain"] = [
            "|",
            ("invoice_id", "=", self.id),
            ("charge_invoice_ids", "in", self.ids),
        ]
        action["context"] = {"create": False}
        return action

    def _post(self, soft=True):
        """R58: posting an invoice made by a charge reconciles it with that
        charge's unreconciled payments, oldest first."""
        posted = super()._post(soft=soft)
        if self.env.context.get("charge_skip_reconcile"):
            return posted
        for move in posted.filtered(lambda m: m.move_type == "out_invoice"):
            for charge in move.sudo().charge_request_ids:
                if charge.invoice_id == move:
                    continue
                payments = charge._unreconciled_payments()
                if payments:
                    charge._reconcile_invoice_payments(move, payments)
        return posted
