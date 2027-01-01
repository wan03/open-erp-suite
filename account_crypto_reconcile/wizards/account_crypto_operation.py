# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""M1's operation wizards opened from a statement line (spec R85): the
movement they post carries the line's reference and is matched with it;
"Corregir" cancels the old movement just before posting the new one."""

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.account_crypto_ledger.models.account_crypto_movement import FEES


class AccountCryptoOperationMixin(models.AbstractModel):
    _inherit = "account.crypto.operation.mixin"

    def _crypto_statement_line(self):
        line_id = self.env.context.get("crypto_statement_line_id")
        Line = self.env["account.crypto.statement.line"]
        return Line.browse(line_id).exists() if line_id else Line

    def _crypto_corrected_movement(self):
        movement_id = self.env.context.get("crypto_correct_movement_id")
        Movement = self.env["account.crypto.movement"]
        return Movement.browse(movement_id).exists() if movement_id else Movement

    def _crypto_new_movement(self, new, **vals):
        line = self._crypto_statement_line()
        fee = vals.get("kind") in FEES and line.kind != "fee"
        if line and vals.get("place_id") == line.place_id.id and not fee:
            corrected = self._crypto_corrected_movement()
            refs = dict(vals.get("external_refs") or {})
            if corrected.external_refs:
                refs = dict(corrected.external_refs, **refs)
            elif line.reference:
                refs.setdefault("source", line.reference)
            if refs:
                vals["external_refs"] = refs
        return super()._crypto_new_movement(new, **vals)

    def action_post(self):
        line = self._crypto_statement_line()
        if not line:
            return super().action_post()
        line._crypto_check_open()
        if line.match_state not in ("missing_in_books", "quantity_differs"):
            raise UserError(self.env._("The statement line already has its movement."))
        # the defaults of the line's action are for the wizard only
        context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }
        this = self.with_context(context)  # pylint: disable=context-overridden
        corrected = this._crypto_corrected_movement()
        if corrected:
            if corrected != line.movement_id:
                raise UserError(
                    self.env._("The movement to correct is not the line's.")
                )
            if corrected.state == "posted":
                corrected._crypto_cancel()
        action = super(AccountCryptoOperationMixin, this).action_post()
        Movement = self.env["account.crypto.movement"]
        if action.get("res_id"):
            movements = Movement.browse(action["res_id"])
        else:
            movements = Movement.search(action.get("domain") or [("id", "=", 0)])
        line._crypto_link_created(movements)
        return action


class AccountCryptoExchangeFeeWizard(models.TransientModel):
    """A fee the exchange (or the network, or the processor) took from a
    place, found by reconciliation (R85, R27)."""

    _name = "account.crypto.exchange.fee.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Record exchange fee"

    quantity_text = fields.Char(string="Quantity", required=True)
    fee_kind = fields.Selection(
        [
            ("exchange_fee", "Exchange fee"),
            ("network_fee", "Network fee"),
            ("processor_fee", "Processor fee"),
        ],
        string="Kind of fee",
        required=True,
        default="exchange_fee",
    )

    @api.depends(
        "place_id",
        "time",
        "quantity_text",
        "fee_kind",
        "price_id",
        "price_text",
        "price_currency_id",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(
            self.place_id and self.quantity_text and (self.price_id or self.price_text)
        )

    def _crypto_groups(self, new):
        if self.coin_id._crypto_parse(self.quantity_text) <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        return self._crypto_fee_group(new, self.quantity_text, kind=self.fee_kind)
