# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models
from odoo.exceptions import UserError

from odoo.addons.contract_payment_token.models.contract_contract import OPEN_TX_STATES

ATTEMPT = "contract.charge.attempt"


class ContractContract(models.Model):
    _inherit = "contract.contract"

    # === Mode taken from the template (R120) ===

    @api.onchange("contract_template_id")
    def _onchange_contract_template_id(self):
        """R120: OCA copies only the template's options that are on; the mode
        of the template also turns the other mode off, so that a contract
        never ends with both."""
        res = super()._onchange_contract_template_id()
        template = self.contract_template_id
        if template.charge_by_link:
            self.charge_automatically = False
        elif template.charge_automatically:
            self.charge_by_link = False
        return res

    @api.model_create_multi
    def create(self, vals_list):
        """R120: a contract created with a link-paid template, outside the
        form, takes its mode too."""
        template_model = self.env["contract.template"]
        for vals in vals_list:
            if (
                vals.get("contract_template_id")
                and "charge_by_link" not in vals
                and not vals.get("charge_automatically")
                and template_model.browse(vals["contract_template_id"]).charge_by_link
            ):
                vals["charge_by_link"] = True
        return super().create(vals_list)

    # === Queue (R121, R128, R130) ===

    def _charge_queue_scheduled(self, moves):
        """R121: an attempt in link mode for each invoice of the scheduled
        invoicing of a contract paid by link."""
        res = super()._charge_queue_scheduled(moves)
        for move in moves.filtered(lambda m: m.move_type == "out_invoice"):
            contract = move.sudo().invoice_line_ids.contract_line_id.contract_id[:1]
            if (
                contract in self
                and contract.contract_type == "sale"
                and contract.charge_by_link
            ):
                contract._charge_queue(move, "scheduled", mode="link")
        return res

    def _charge_queue(self, invoice, origin, mode=None):
        """R130: each attempt keeps the mode it was queued with. Attempts of
        contract_payment_token (retries, new payment method, the invoice's
        charge button) charge the saved method. A resume keeps the mode of the
        invoice's previous attempt, or takes the contract's mode."""
        self.ensure_one()
        if mode is None and origin == "resume":
            previous = (
                self.env[ATTEMPT]
                .sudo()
                .search([("invoice_id", "=", invoice.id)], limit=1)
            )
            if previous:
                mode = previous.charge_mode
            elif self.charge_by_link:
                mode = "link"
        attempt = super()._charge_queue(invoice, origin)
        if mode == "link":
            attempt.charge_mode = "link"
        return attempt

    def _charge_open_invoices(self):
        """R127, R128: an invoice whose payment link is out and still followed
        is not queued again by a resume."""
        invoices = super()._charge_open_invoices()
        waiting = (
            self.env[ATTEMPT]
            .sudo()
            .search(
                [
                    ("invoice_id", "in", invoices.ids),
                    ("charge_mode", "=", "link"),
                    ("outcome", "=", "link_sent"),
                ]
            )
            .invoice_id
        )
        return invoices - waiting

    def _charge_link_invoices(self):
        """R128: posted customer invoices of the contract with an amount due,
        no payment under way and no attempt waiting to run."""
        self.ensure_one()
        invoices = (
            self.sudo()
            ._get_related_invoices()
            .filtered(
                lambda inv: inv.move_type == "out_invoice"
                and inv.state == "posted"
                and not inv.currency_id.is_zero(inv.amount_residual)
                and not inv.transaction_ids.filtered(
                    lambda tx: tx.state in OPEN_TX_STATES and tx.state != "draft"
                )
            )
        )
        queued = (
            self.env[ATTEMPT]
            .sudo()
            .search([("invoice_id", "in", invoices.ids), ("outcome", "=", "queued")])
            .invoice_id
        )
        return (invoices - queued).sorted(lambda inv: (inv.invoice_date, inv.id))

    def action_charge_send_link(self):
        """R128: send a payment link for each open invoice of the contract."""
        self.ensure_one()
        self._charge_check_billing_user()
        contract = self.sudo()
        invoices = contract._charge_link_invoices()
        if not invoices:
            raise UserError(
                self.env._(
                    "This contract has no posted invoice with an amount due and "
                    "no payment under way."
                )
            )
        for invoice in invoices:
            contract._charge_queue(invoice, "manual", mode="link")
        self.env.ref("contract_payment_token.ir_cron_contract_charge")._trigger()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "Payment links queued: %(count)s", count=len(invoices)
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    # === Portal (R129) ===

    def _charge_link_portal_invoices(self):
        """Open invoices listed on the contract's portal page."""
        self.ensure_one()
        return (
            self.sudo()
            ._get_related_invoices()
            .filtered(
                lambda inv: inv.move_type == "out_invoice"
                and inv.state == "posted"
                and not inv.currency_id.is_zero(inv.amount_residual)
            )
            .sorted(lambda inv: (inv.invoice_date, inv.id))
        )
