# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .crypto_tools import format_quantity

PLACE_KINDS = [
    ("own_wallet", "Own wallet"),
    ("processor", "Payment processor balance"),
    ("exchange", "Exchange account"),
    ("swap", "Swap service"),
]

NETWORKS = [
    ("bitcoin", "Bitcoin"),
    ("lightning", "Lightning"),
    ("monero", "Monero"),
    ("tron", "Tron"),
    ("ethereum", "Ethereum"),
    ("bsc", "BNB Smart Chain"),
    ("solana", "Solana"),
    ("polygon", "Polygon"),
    ("liquid", "Liquid"),
    ("internal", "Internal (within the provider)"),
]


class AccountCryptoPlace(models.Model):
    """Where coins of one coin are held (spec R16)."""

    _name = "account.crypto.place"
    _description = "Crypto asset place"
    _order = "company_id, coin_id, name"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", required=True
    )
    kind = fields.Selection(PLACE_KINDS, required=True, default="own_wallet")
    network = fields.Selection(NETWORKS, required=True)
    public_reference = fields.Char(
        help="Address, account label or store id. Never a secret key."
    )
    account_id = fields.Many2one(
        "account.account",
        string="Holding account",
        required=True,
        check_company=True,
        domain="[('account_type', 'not in', ('asset_receivable', 'liability_payable', "
        "'off_balance'))]",
    )
    active = fields.Boolean(default=True)
    quantity_atomic = fields.Char(
        string="Quantity (atomic units)", compute="_compute_balance"
    )
    quantity_display = fields.Char(string="Quantity", compute="_compute_balance")
    carrying_amount = fields.Monetary(compute="_compute_balance")
    account_warning = fields.Char(compute="_compute_account_warning")
    movement_ids = fields.One2many("account.crypto.movement", "place_id")
    lot_ids = fields.One2many("account.crypto.lot", "place_id")

    @api.constrains("account_id")
    def _check_account_currency(self):
        """R6: the holding account carries no currency."""
        for place in self:
            place._crypto_check_account()

    def _crypto_check_account(self):
        self.ensure_one()
        account = self.account_id
        if account.currency_id and account.currency_id != self.company_id.currency_id:
            raise ValidationError(
                self.env._(
                    "A crypto holding account cannot have a currency: quantities "
                    "are kept in the sub-ledger."
                )
            )

    @api.depends("account_id.account_type")
    def _compute_account_warning(self):
        """R7: warn, without blocking, when the holding account is cash."""
        for place in self:
            place.account_warning = (
                self.env._(
                    "Under the IFRS Interpretations Committee's decision of June 2019, "
                    "a holding of crypto assets is not cash. Check this account's type "
                    "with your accountant."
                )
                if place.account_id.account_type == "asset_cash"
                else False
            )

    @api.onchange("account_id")
    def _onchange_account_id(self):
        if self.account_id.account_type == "asset_cash":
            return {
                "warning": {
                    "title": self.env._("Holding account"),
                    "message": self.account_warning,
                }
            }

    def _compute_balance(self):
        quantities = self._crypto_quantities()
        for place in self:
            atomic = quantities.get(place.id, 0)
            place.quantity_atomic = str(atomic)
            place.quantity_display = (
                f"{format_quantity(atomic, place.coin_id.decimals)} "
                f"{place.coin_id.code}"
                if place.coin_id
                else ""
            )
            place.carrying_amount = sum(
                place.lot_ids.filtered(lambda lot: lot.state == "open").mapped(
                    "carrying_amount"
                )
            )

    def _crypto_quantities(self, until=None):
        """Atomic quantity per place from its posted movements; exact, read
        from the text column, never from the float mirror (R9)."""
        ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not ids:
            return {}
        self.env["account.crypto.movement"].flush_model(
            ["place_id", "quantity_atomic", "state", "date"]
        )
        query = """
            SELECT place_id, SUM(quantity_atomic::numeric)
              FROM account_crypto_movement
             WHERE place_id IN %s AND state = 'posted'
        """
        params = [tuple(ids)]
        if until:
            query += " AND date <= %s"
            params.append(until)
        query += " GROUP BY place_id"
        self.env.cr.execute(query, params)
        return {pid: int(total or 0) for pid, total in self.env.cr.fetchall()}

    def _crypto_source_rows(self, since, until):
        """Hook for reconciliation (R82): rows the place's source reports
        between two UTC times. ``None`` means the place has no source;
        connector and provider modules override it."""
        return None

    def _crypto_open_wizard(self, model, title):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": model,
            "view_mode": "form",
            "target": "new",
            "context": {"default_place_id": self.id},
        }

    def action_purchase(self):
        return self._crypto_open_wizard(
            "account.crypto.purchase.wizard", self.env._("Record purchase")
        )

    def action_transfer(self):
        return self._crypto_open_wizard(
            "account.crypto.transfer.wizard", self.env._("Record transfer")
        )

    def action_sale(self):
        return self._crypto_open_wizard(
            "account.crypto.sale.wizard", self.env._("Record manual sale")
        )

    def action_other_out(self):
        return self._crypto_open_wizard(
            "account.crypto.other.out.wizard", self.env._("Record other out")
        )

    def action_opening(self):
        return self._crypto_open_wizard(
            "account.crypto.opening.wizard", self.env._("Opening balance")
        )
